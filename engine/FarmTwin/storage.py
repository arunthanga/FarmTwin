"""Append-only forecast and advisory history with a durable SQLite outbox."""

from contextlib import closing, contextmanager
from datetime import UTC, datetime
from hashlib import sha256
import json
import sqlite3

from .forecast import site, validate
from .irrigation import predict


@contextmanager
def edge(path):
    """Use a local filesystem. Commit each append before returning to the caller."""
    with closing(sqlite3.connect(path, timeout=10)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
            raise RuntimeError("Unsupported SQLite schema")
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        with db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS ft_events (
                    id TEXT PRIMARY KEY NOT NULL,
                    farm TEXT NOT NULL,
                    kind TEXT NOT NULL CHECK(kind IN ('forecast','plan')),
                    recorded_at TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    synced_at TEXT
                );
                CREATE INDEX IF NOT EXISTS ft_lookup ON ft_events(farm,kind,recorded_at DESC);
                CREATE INDEX IF NOT EXISTS ft_pending ON ft_events(recorded_at)
                    WHERE synced_at IS NULL;
                PRAGMA user_version=1;
            """)
        yield db


def append(db, farm, kind, at, payload):
    data = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":"))
    key = sha256(data.encode()).hexdigest()
    with db:
        db.execute(
            """INSERT INTO ft_events(id,farm,kind,recorded_at,payload)
                    VALUES(?,?,?,?,?) ON CONFLICT(id) DO NOTHING""",
            (key, farm, kind, at.astimezone(UTC).isoformat(), data),
        )
    return key


def save_weather(db, farm, snapshot, now):
    validate(snapshot, farm, now)
    if not isinstance(snapshot["source"], str):
        raise ValueError("Expected a provider name")
    clean = site(snapshot)
    clean.update({k: snapshot[k] for k in ("schema", "source", "units", "fetched_at")})
    clean["days"] = [{k: day[k] for k in ("date", "et0_mm", "rain_mm")} for day in snapshot["days"]]
    return append(
        db, farm["farm"], "forecast", datetime.fromisoformat(snapshot["fetched_at"]), clean
    )


def latest(db, farm, kind):
    row = db.execute(
        """SELECT id,payload FROM ft_events WHERE farm=? AND kind=?
                       ORDER BY recorded_at DESC,rowid DESC LIMIT 1""",
        (farm, kind),
    ).fetchone()
    if not row:
        raise LookupError(f"No local {kind} for this farm")
    return row[0], json.loads(row[1])


def make_plan(db, farm, now):
    forecast_id, snapshot = latest(db, farm["farm"], "forecast")
    plan = predict(farm, snapshot, now)
    # Only persist the agronomic contract. Discard unrelated configuration and secrets.
    fields = "farm latitude longitude timezone start_minute end_minute pump_lph".split()
    zone_fields = (
        "id fc wp root_m mad area_m2 flow_lph efficiency rain_fraction "
        "sown stages measured_at quality theta"
    ).split()
    inputs = {k: farm[k] for k in fields}
    model_fields = (
        "mode lengths kc kcb wetted ze_m de_mm rew_mm wind_2m rhmin "
        "height_m lai_mid organic_cover rise_mm"
    ).split()
    inputs["zones"] = []
    for z in farm["zones"]:
        record = {k: z[k] for k in zone_fields if k in z}
        if "fao56" in z:
            record["fao56"] = {k: z["fao56"][k] for k in model_fields if k in z["fao56"]}
        inputs["zones"].append(record)
    append(
        db, farm["farm"], "plan", now, {"forecast_id": forecast_id, "inputs": inputs, "plan": plan}
    )
    return plan


def migrate(pg):
    """Initial PostgreSQL migration. Run under the schema owner."""
    with pg.transaction():
        pg.execute("""CREATE TABLE IF NOT EXISTS farmtwin_events_v1 (
            id text PRIMARY KEY,
            farm text NOT NULL,
            kind text NOT NULL CHECK(kind IN ('forecast','plan')),
            recorded_at timestamptz NOT NULL,
            payload jsonb NOT NULL,
            received_at timestamptz NOT NULL DEFAULT now()
        )""")
        pg.execute("""CREATE INDEX IF NOT EXISTS farmtwin_history_v1
                      ON farmtwin_events_v1(farm,kind,recorded_at DESC)""")


def sync(db, pg):
    """Replay at most 100 events. A crash between commits can safely repeat the batch."""
    if not pg.autocommit:
        raise ValueError("Sync needs an autocommit connection for independent commits")
    rows = db.execute("""SELECT id,farm,kind,recorded_at,payload FROM ft_events
                         WHERE synced_at IS NULL ORDER BY recorded_at,rowid LIMIT 100""").fetchall()
    with pg.transaction(), pg.cursor() as cur:
        cur.executemany(
            """INSERT INTO farmtwin_events_v1(id,farm,kind,recorded_at,payload)
                VALUES(%s,%s,%s,%s,%s::jsonb) ON CONFLICT(id) DO NOTHING""",
            rows,
        )
    with db:
        stamp = datetime.now(UTC).isoformat()
        db.executemany("UPDATE ft_events SET synced_at=? WHERE id=?", [(stamp, r[0]) for r in rows])
    return len(rows)
