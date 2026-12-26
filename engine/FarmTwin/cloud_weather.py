"""Scheduled cloud job. Publish one validated forecast atomically per farm."""

import argparse
from datetime import UTC, datetime
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from urllib.request import urlopen

from .forecast import number, site, validate


def fetch(farm, days=5):
    location = site(farm)
    if not 1 <= days <= 7:
        raise ValueError("Expected 1-7 days")
    params = {k: location[k] for k in ("latitude", "longitude", "timezone")}
    params.update(
        daily="et0_fao_evapotranspiration,rain_sum,showers_sum",
        precipitation_unit="mm",
        forecast_days=days,
    )
    host = "api.open-meteo.com"
    if key := os.getenv("OPEN_METEO_API_KEY"):
        host = "customer-api.open-meteo.com"
        params["apikey"] = key
    with urlopen(f"https://{host}/v1/forecast?{urlencode(params)}", timeout=15) as response:
        raw = json.load(response)
    return normalize(location, raw, datetime.now(UTC), days)


def normalize(location, raw, now, days):
    daily = raw["daily"]
    et = "et0_fao_evapotranspiration"
    if any(raw["daily_units"][k] != "mm" for k in (et, "rain_sum", "showers_sum")):
        raise ValueError("Unexpected provider units")
    rows = []
    for day, et0, rain, showers in zip(
        daily["time"], daily[et], daily["rain_sum"], daily["showers_sum"], strict=True
    ):
        rows.append({"date": day, "et0_mm": et0, "rain_mm": number(rain) + number(showers)})
    if len(rows) != days:
        raise ValueError("Incomplete provider response")
    snapshot = dict(
        **site(location),
        schema="forecast/v1",
        source="Open-Meteo",
        fetched_at=now.isoformat(),
        units="mm/day",
        days=rows,
    )
    validate(snapshot, location, now)
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--days", type=int, default=5)
    args = parser.parse_args()
    snapshot = fetch(json.loads(args.site.read_text(encoding="utf-8")), args.days)
    with NamedTemporaryFile(dir=args.output.parent, delete=False, mode="w") as tmp:
        json.dump(snapshot, tmp, allow_nan=False)
    os.replace(tmp.name, args.output)


if __name__ == "__main__":
    main()
