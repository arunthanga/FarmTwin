"""FarmTwin daily forecast contract. No provider or irrigation dependencies."""

from datetime import date, datetime, timedelta
from math import isfinite
from zoneinfo import ZoneInfo


def number(value, low=0, high=float("inf")):
    if type(value) not in (int, float) or not isfinite(value) or not low <= value <= high:
        raise ValueError(f"Expected finite number in [{low}, {high}]")
    return value


def site(data):
    if not isinstance(data["farm"], str) or not data["farm"].strip():
        raise ValueError("Missing farm identifier")
    return {
        "farm": data["farm"],
        "timezone": ZoneInfo(data["timezone"]).key,
        "latitude": number(data["latitude"], -90, 90),
        "longitude": number(data["longitude"], -180, 180),
    }


def check_age(timestamp, now, hours):
    at = datetime.fromisoformat(timestamp)
    if at.utcoffset() is None or now.utcoffset() is None:
        raise ValueError("Timezone offset required")
    if not 0 <= now.timestamp() - at.timestamp() <= hours * 3600:
        raise ValueError("Stale or future input")


def validate(snapshot, farm, now):
    if snapshot["schema"] != "forecast/v1" or site(snapshot) != site(farm):
        raise ValueError("Wrong forecast version or site")
    if not snapshot["source"] or snapshot["units"] != "mm/day":
        raise ValueError("Expected source and mm/day")
    check_age(snapshot["fetched_at"], now, 24)
    today = now.astimezone(ZoneInfo(farm["timezone"])).date()
    days = snapshot["days"]
    if not 1 <= len(days) <= 7:
        raise ValueError("Expected 1-7 days")
    for i, day in enumerate(days):
        if date.fromisoformat(day["date"]) != today + timedelta(days=i):
            raise ValueError("Forecast must start today with consecutive local dates")
        number(day["et0_mm"])
        number(day["rain_mm"])
