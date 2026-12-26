"""Independent checks against FAO Irrigation and Drainage Paper 56."""

from datetime import UTC, datetime

import pytest

from FarmTwin import crop_day as c
from FarmTwin import station as s
from FarmTwin.runtime import report
from FarmTwin.storage import edge, latest, make_plan, save_weather

pytestmark = pytest.mark.unit


def test_examples_18_19_21():
    values = s.daily(
        latitude=50.8,
        day=187,
        elevation=100,
        tmin=12.3,
        tmax=21.5,
        rhmax=84,
        rhmin=63,
        wind=10 / 3.6,
        height=10,
        sunshine=9.25,
    )
    assert values["wind_2m"] == pytest.approx(2.078, abs=0.001)
    assert values["net_mj_m2"] == pytest.approx(13.28, abs=0.01)
    assert values["et0_mm"] == pytest.approx(3.88, abs=0.01)
    assert s.hourly(38, 52, 3.3, 1.749, 0.175, 8) == pytest.approx(0.63, abs=0.01)
    assert s.pan(7.9, 0.85) == pytest.approx(6.7, abs=0.02)


def test_estimation_flags_and_limits():
    inputs = {
        "latitude": 10,
        "day": 100,
        "elevation": 50,
        "tmin": 15,
        "tmax": 27,
        "wind": 2,
        "rs": 45,
    }
    assert s.daily(**inputs, arid=True)["flags"] == ["check_radiation", "estimated_dew"]
    with pytest.raises(ValueError):
        s.daily(**inputs, rhmin=80, rhmax=60)
    with pytest.raises(ValueError):
        s.daily(**inputs, dew=12, arid=False)
    assert s.hargreaves(20, 30, 40) == pytest.approx(5.08, abs=0.01)
    assert s.compare_stations([1, 2, 3], [3, 5, 7])["slope"] == 2


def test_examples_29_30_41_46():
    assert 1.10 + c.climate(2.2, 30, 0.4) == pytest.approx(1.14, abs=0.005)
    assert c.curve(37, [25, 25, 30, 20], [0.15, 1.14, 0.25]) == pytest.approx(0.63, abs=0.005)
    assert c.curve(100, [25, 25, 30, 20], [0.15, 1.14, 0.25]) == pytest.approx(0.25)
    assert c.cover_coefficient(1.15, 0.3, 0.41, 2) == pytest.approx(0.75)
    assert c.strips([(0.3, 2, 1.2), (0.7, 0.3, 0.95)]) == pytest.approx(1.14, abs=0.005)
    assert c.sparse(1, 0) == 0.15
    assert c.initial_kc(3.5, 5, 15, 6) == pytest.approx(0.75, abs=0.01)


def test_example_31_and_residue():
    de = 0
    for expected in (4.73, 4.73, 4.53, 2.59, 1.47, 0.84, 0.48, 0.27, 0.16, 0.09):
        _, ke, de = c.drying(de, 20, 9, 0.15, 1.2, 1, 4.5)
        assert ke * 4.5 == pytest.approx(expected, abs=0.015)
    assert c.drying(0, 20, 9, 0.15, 1.2, 1, 4.5, 0.5)[1] == pytest.approx(1.05 * 0.75)


def test_dual_and_fallow():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    site = {"farm": "A", "timezone": "UTC", "latitude": 10, "longitude": 76}
    model = {
        "mode": "dual",
        "lengths": [1, 2, 3, 4],
        "kcb": [0.15, 1.1, 0.25],
        "ze_m": 0.1,
        "de_mm": 20,
        "rew_mm": 9,
        "wetted": 0.5,
        "height_m": 0.4,
        "wind_2m": 2,
        "rhmin": 45,
    }
    zone = {
        "id": "dry",
        "sown": "2026-01-01",
        "quality": "good",
        "measured_at": now.isoformat(),
        "fc": 0.3,
        "wp": 0.1,
        "theta": 0.15,
        "root_m": 0.5,
        "area_m2": 100,
        "flow_lph": 1000,
        "mad": 0.4,
        "efficiency": 0.8,
        "rain_fraction": 1,
        "fao56": model,
    }
    farm = dict(**site, zones=[zone], start_minute=600, end_minute=660, pump_lph=1000)
    wx = dict(
        **site,
        source="fixture",
        schema="forecast/v1",
        units="mm/day",
        fetched_at=now.isoformat(),
        days=[
            {"date": f"2026-01-0{i}", "et0_mm": 5, "rain_mm": r}
            for i, r in enumerate([0, 0, 120], 1)
        ],
    )
    with edge(":memory:") as db:
        save_weather(db, farm, wx, now)
        result = make_plan(db, farm, now)
        with pytest.raises(ValueError, match="today"):
            report(result, datetime(2026, 1, 2, tzinfo=UTC))
        assert "Unserved demand" in report(result, now)
        assert latest(db, "A", "plan")[1]["inputs"]["zones"][0]["fao56"] == model
        first, second, third = (day["balances"][0] for day in result["days"])
        assert first["ks"] < 1 and first["etc_mm"] < first["potential_mm"]
        assert first["reason"] == "window_limit"
        assert first["surface_closing_mm"] == pytest.approx(
            first["surface_before_irrigation_mm"] - 16
        )
        assert second["initial_mm"] == first["closing_mm"]
        assert third["drainage_mm"] > 0
        model["mode"] = "fallow"
        bare = make_plan(db, farm, now)
        assert all(not day["sequence"] for day in bare["days"])
        assert bare["days"][0]["balances"][0]["kcb"] == 0
        zone["fao56"] = {"mode": "single", "lengths": [1, 2, 3, 4], "kc": [0.4, 1, 0.7]}
        assert make_plan(db, farm, now)["days"][1]["balances"][0]["kc"] == pytest.approx(0.7)
