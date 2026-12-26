"""Linux batch entry point. Weather and planning remain independent of PostgreSQL."""

import argparse
from contextlib import closing
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import sqlite3

from .cloud_weather import fetch
from .forecast import site as check_site
from .storage import edge, latest, make_plan, migrate, save_weather, sync


def postgres():
    import psycopg

    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=8, autocommit=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=[
            "migrate",
            "weather",
            "import",
            "plan",
            "latest",
            "sync",
            "status",
            "backup",
            "replay",
        ],
    )
    parser.add_argument(
        "--db", default=os.getenv("FARMTWIN_SQLITE", "/var/lib/farmtwin/edge.sqlite")
    )
    parser.add_argument("--site", type=Path, default=Path("/etc/farmtwin/site.json"))
    parser.add_argument("--farm", type=Path, default=Path("/var/lib/farmtwin/farm.json"))
    parser.add_argument("--file", type=Path)
    args = parser.parse_args()
    if args.action in ("import", "backup") and not args.file:
        parser.error("--file required")
    if args.action == "migrate":
        with postgres() as pg:
            migrate(pg)
        return
    if (
        args.action in ("backup", "status", "replay", "latest", "sync", "plan")
        and not Path(args.db).is_file()
    ):
        parser.error("SQLite file missing. Run weather or import first.")
    with edge(args.db) as db:
        if args.action == "sync":
            with postgres() as pg:
                print(json.dumps({"synced": sync(db, pg)}))
        elif args.action == "status":
            check = db.execute("PRAGMA quick_check").fetchone()[0]
            if check != "ok":
                raise RuntimeError("SQLite integrity check failed")
            total, pending = db.execute(
                "SELECT count(*),count(*)-count(synced_at) FROM ft_events"
            ).fetchone()
            print(json.dumps({"integrity": check, "total": total, "pending": pending}))
        elif args.action == "backup":
            with args.file.open("xb"):
                pass
            with closing(sqlite3.connect(args.file)) as target:
                db.backup(target)
        elif args.action == "replay":
            with db:
                db.execute("UPDATE ft_events SET synced_at=NULL")
        else:
            site = json.loads(args.site.read_text(encoding="utf-8"))
            if args.action in ("weather", "import"):
                data = (
                    fetch(site)
                    if args.action == "weather"
                    else json.loads(args.file.read_text(encoding="utf-8"))
                )
                print(save_weather(db, site, data, datetime.now(UTC)))
            elif args.action == "plan":
                farm = json.loads(args.farm.read_text(encoding="utf-8"))
                if check_site(farm) != check_site(site):
                    raise ValueError("Farm mismatch")
                make_plan(db, farm, datetime.now(UTC))
            else:
                print(json.dumps(latest(db, site["farm"], "plan")[1], indent=2))


if __name__ == "__main__":
    main()
