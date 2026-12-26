"""Offline synthetic example crossing a wheat stage boundary (paper Table 7)."""

from datetime import UTC, datetime
import json

from FarmTwin.cloud_weather import normalize
from FarmTwin.irrigation import predict

now = datetime(2026, 11, 14, 19, tzinfo=UTC)
site = {"farm": "demo", "latitude": 10.7, "longitude": 76.7, "timezone": "Asia/Kolkata"}
zone = {
    "fc": 0.30,
    "wp": 0.10,
    "root_m": 0.5,
    "mad": 0.4,
    "area_m2": 100,
    "flow_lph": 2400,
    "efficiency": 0.8,
    "rain_fraction": 0.7,
    "sown": "2026-11-01",
    "stages": [[15, 0.35], [30, 0.75], [65, 1.15], [30, 0.45]],
    "measured_at": "2026-11-15T00:00:00+05:30",
    "quality": "good",
}
farm = dict(
    **site,
    pump_lph=3000,
    start_minute=1080,
    end_minute=1380,
    zones=[dict(**zone, id="north", theta=0.22), dict(**zone, id="south", theta=0.20)],
)
daily = {
    "time": ["2026-11-15", "2026-11-16"],
    "et0_fao_evapotranspiration": [5, 5],
    "rain_sum": [0, 3],
    "showers_sum": [0, 1],
}
raw = {"daily": daily, "daily_units": {k: "mm" for k in daily if k != "time"}}
if __name__ == "__main__":
    print(json.dumps(predict(farm, normalize(site, raw, now, 2), now), indent=2))
