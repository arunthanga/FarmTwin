"""Set FARMTWIN_TEST_DSN to run against a disposable PostgreSQL database."""

from datetime import UTC, datetime
import json
import os
from pathlib import Path
import runpy
import sys
from uuid import uuid4

import pytest

from FarmTwin import runtime
from FarmTwin.storage import append, edge, latest, migrate, sync

pytestmark = pytest.mark.integration


def test_batch_workflow(tmp_path, monkeypatch, capsys):
    example = runpy.run_path(str(Path(__file__).parents[1] / "examples" / "predict_sequence.py"))
    snapshot = example["normalize"](example["site"], example["raw"], example["now"], 2)
    snapshot["token"] = "discard"

    class Clock:
        @staticmethod
        def now(tz):
            return example["now"]

    monkeypatch.setattr(runtime, "datetime", Clock)
    monkeypatch.setattr(runtime, "fetch", lambda site: snapshot)
    db = tmp_path / "test.sqlite"
    site = tmp_path / "site.json"
    farm = tmp_path / "farm.json"
    backup = tmp_path / "backup.sqlite"
    site.write_text(json.dumps(example["site"]))
    farm.write_text(json.dumps(example["farm"]))

    def cli(action, *args):
        monkeypatch.setattr(
            sys,
            "argv",
            ["runtime", action, "--site", str(site), "--farm", str(farm), "--db", str(db), *args],
        )
        old = os.umask(0o077)
        try:
            runtime.main()
        finally:
            os.umask(old)
        return capsys.readouterr().out

    cli("weather")
    cli("plan")
    assert "18:00  south  161.7 min  6,468.7" in cli("report")
    assert json.loads(cli("status"))["pending"] == 2
    assert json.loads(cli("latest"))["plan"]["days"][0]["sequence"][0]["zone"] == "south"
    cli("backup", "--file", str(backup))
    with edge(backup) as restored:
        assert "token" not in latest(restored, "demo", "forecast")[1]
        assert latest(restored, "demo", "plan")[1]["plan"]["advisory"]


def test_reopen(tmp_path):
    path = tmp_path / "edge.sqlite"
    with edge(path) as db:
        key = append(db, "A", "forecast", datetime.now(UTC), {"farm": "A"})
    with edge(path) as db:
        assert latest(db, "A", "forecast") == (key, {"farm": "A"})


@pytest.mark.skipif(not os.getenv("FARMTWIN_TEST_DSN"), reason="No test Postgres configured")
def test_replay_and_rollback(tmp_path):
    import psycopg

    schema = "test_" + uuid4().hex
    with (
        psycopg.connect(os.environ["FARMTWIN_TEST_DSN"], autocommit=True) as pg,
        edge(tmp_path / "test.sqlite") as db,
    ):
        pg.execute(f"CREATE SCHEMA {schema}")
        try:
            pg.execute(f"SET search_path TO {schema}")
            for kind in ("forecast", "plan"):
                append(db, "farmer's field", kind, datetime.now(UTC), {"kind": kind})
            with pytest.raises(psycopg.errors.UndefinedTable):
                sync(db, pg)
            migrate(pg)
            migrate(pg)
            assert sync(db, pg) == 2
            assert sync(db, pg) == 0
            db.execute("UPDATE ft_events SET synced_at=NULL")
            assert sync(db, pg) == 2
            assert pg.execute("SELECT count(*) FROM farmtwin_events_v1").fetchone() == (2,)
            assert pg.execute(
                "SELECT payload FROM farmtwin_events_v1 WHERE kind='plan'"
            ).fetchone()[0] == {"kind": "plan"}
        finally:
            pg.execute(f"DROP SCHEMA {schema} CASCADE")
