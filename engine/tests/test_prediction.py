from datetime import UTC, datetime, timedelta

import pytest

from FarmTwin.cloud_weather import normalize
from FarmTwin.irrigation import predict
from FarmTwin.storage import edge, latest, make_plan, save_weather

pytestmark = pytest.mark.unit
now = datetime(2026, 11, 14, 19, tzinfo=UTC)


@pytest.fixture
def inputs():
    zone = {
        "fc": 0.30,
        "wp": 0.10,
        "root_m": 0.5,
        "mad": 0.4,
        "area_m2": 100,
        "flow_lph": 3000,
        "efficiency": 0.8,
        "rain_fraction": 0.5,
        "sown": "2026-11-01",
        "stages": [[15, 0.35], [30, 0.75]],
        "measured_at": now.isoformat(),
        "quality": "good",
    }
    farm = {
        "farm": "A",
        "latitude": 10,
        "longitude": 76,
        "timezone": "Asia/Kolkata",
        "pump_lph": 3000,
        "start_minute": 1080,
        "end_minute": 1380,
        "zones": [dict(**zone, id="a", theta=0.22), dict(**zone, id="b", theta=0.20)],
    }
    daily = {
        "time": ["2026-11-15", "2026-11-16"],
        "et0_fao_evapotranspiration": [4, 4],
        "rain_sum": [0, 3],
        "showers_sum": [0, 1],
    }
    raw = {"daily": daily, "daily_units": {k: "mm" for k in daily if k != "time"}}
    return farm, normalize(farm, raw, now, 2)


def test_sequence(inputs):
    first, second = predict(*inputs, now)["days"]
    b, a = first["sequence"]
    assert b["zone"] == "b"
    assert b["gross_litres"] == pytest.approx(51.4 * 100 / 0.8)
    assert b["end_minute"] == a["start_minute"] == pytest.approx(1208.5)
    assert not second["sequence"]
    assert second["balances"][0]["closing_mm"] == pytest.approx(1)


def test_capacity(inputs):
    farm, wx = inputs
    farm["end_minute"] = 1140
    farm["zones"][0]["flow_lph"] = 4000
    first, second = predict(farm, wx, now)["days"]
    a, b = first["balances"]
    assert a["reason"] == "pump_limit"
    assert b["reason"] == "window_limit"
    assert b["unserved_litres"] == pytest.approx(3425)
    assert second["balances"][1]["initial_mm"] == pytest.approx(27.4)


def test_rain(inputs):
    farm, wx = inputs
    wx["days"][0]["rain_mm"] = 110
    assert not predict(farm, wx, now)["days"][0]["sequence"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("quality", "bad"),
        ("theta", float("nan")),
        ("flow_lph", 0),
        ("id", "b"),
        ("stages", []),
        ("efficiency", 1.1),
        ("measured_at", (now - timedelta(hours=7)).isoformat()),
    ],
)
def test_invalid_zone(inputs, field, value):
    inputs[0]["zones"][0][field] = value
    with pytest.raises(ValueError):
        predict(*inputs, now)


@pytest.mark.parametrize(
    "field,value",
    [
        ("farm", "B"),
        ("units", "in"),
        ("fetched_at", (now - timedelta(hours=25)).isoformat()),
        ("fetched_at", (now + timedelta(hours=1)).isoformat()),
    ],
)
def test_invalid_snapshot(inputs, field, value):
    inputs[1][field] = value
    with pytest.raises(ValueError):
        predict(*inputs, now)


def test_gaps(inputs):
    inputs[1]["days"][1]["date"] = "2026-11-17"
    with pytest.raises(ValueError):
        predict(*inputs, now)


def test_midday_reading_rejected(inputs):
    midday = now + timedelta(hours=12)
    for zone in inputs[0]["zones"]:
        zone["measured_at"] = midday.isoformat()
    with pytest.raises(ValueError, match="midnight"):
        predict(*inputs, midday)


def test_threshold_and_rain_warning(inputs):
    farm, wx = inputs
    day = wx["days"][0]
    day["et0_mm"] = 0
    assert len(predict(farm, wx, now)["days"][0]["sequence"]) == 2
    day["rain_mm"] = 20
    row = predict(farm, wx, now)["days"][0]["balances"][0]
    assert row["verify_rain"] and row["reason"] == "below_threshold"


def test_wrong_provider_units(inputs):
    raw = {"daily": {}, "daily_units": {"et0_fao_evapotranspiration": "inch"}}
    with pytest.raises(ValueError, match="units"):
        normalize(inputs[0], raw, now, 2)


def test_edge_history(inputs):
    farm, wx = inputs
    farm["password"] = "ignore"
    with edge(":memory:") as db:
        key = save_weather(db, farm, wx, now)
        for _ in range(2):
            assert make_plan(db, farm, now) == predict(farm, wx, now)
        _, payload = latest(db, farm["farm"], "plan")
        assert payload["forecast_id"] == key
        assert "password" not in payload["inputs"]
        assert db.execute("SELECT count(*) FROM ft_events").fetchone()[0] == 2
        with pytest.raises(LookupError):
            latest(db, "other", "plan")
        with pytest.raises(ValueError):
            make_plan(db, farm, now + timedelta(days=2))
