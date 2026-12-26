"""Offline daily irrigation prediction. Produces advice only, never valve commands."""

import argparse
from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from .crop_day import compute
from .fao56 import Soil, gross_irrigation_depth
from .forecast import check_age, number, validate

TRIGGER_RATIO = 1 - 1e-12  # Allow roundoff when converting volumetric fractions to mm.


def positive(x):
    if number(x) == 0:
        raise ValueError("Expected positive value")
    return x


def initialize(z, now):
    check_age(z["measured_at"], now, 6)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if abs(datetime.fromisoformat(z["measured_at"]) - midnight) > timedelta(minutes=30):
        raise ValueError("Daily balance requires a reading within 30 minutes of local midnight")
    if z["quality"] != "good":
        raise ValueError("Check root-zone sensor quality")
    soil = Soil(number(z["fc"], 0, 1), number(z["wp"], 0, 1))
    root = positive(z["root_m"])
    taw = positive(soil.taw(root))
    raw = taw * positive(number(z["mad"], 0, 1))
    theta = number(z["theta"], 0, 1)
    depletion = min(taw, max(0, 1000 * root * (soil.field_capacity - theta)))
    positive(z["area_m2"])
    positive(z["flow_lph"])
    number(z["efficiency"], 1e-6, 1)
    number(z["rain_fraction"], 0, 1)
    if ("stages" in z) == ("fao56" in z):
        raise ValueError("Choose either stages or fao56")
    for duration, kc in z.get("stages", []):
        if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
            raise ValueError("Expected positive integer stage length")
        number(kc)
    return taw, raw, depletion


def coefficient(z, day):
    age = (date.fromisoformat(day) - date.fromisoformat(z["sown"])).days
    if age >= 0:
        for duration, kc in z["stages"]:
            if age < duration:
                return kc
            age -= duration
    raise ValueError(f"Crop stages do not cover {day}")


def predict(farm, snapshot, now):
    """Project end-of-day refill on one shared pump, with daily capacity limits."""
    validate(snapshot, farm, now)
    start = number(farm["start_minute"], 0, 1439)
    end = number(farm["end_minute"], start, 1440)
    local = now.astimezone(ZoneInfo(farm["timezone"]))
    if end <= start or local.hour * 60 + local.minute >= start:
        raise ValueError("Today's planning window has closed")
    capacity = positive(farm["pump_lph"])
    zones = {z["id"]: z for z in farm["zones"]}
    if (
        not zones
        or len(zones) != len(farm["zones"])
        or any(not isinstance(k, str) or not k.strip() for k in zones)
    ):
        raise ValueError("Expected distinct zone names")
    states = {k: initialize(z, local) for k, z in zones.items()}
    surface = {k: z.get("fao56", {}).get("de_mm") for k, z in zones.items()}
    output = []
    for day in snapshot["days"]:
        rows = []
        for name, z in zones.items():
            taw, raw, dr = states[name]
            rain = day["rain_mm"] * z["rain_fraction"]
            if "fao56" in z:
                details = compute(z, day, taw, dr, surface[name], rain)
                raw = details.get("raw_mm", raw)
            else:
                kc = coefficient(z, day["date"])
                details = {"kc": kc, "etc_mm": kc * day["et0_mm"]}
            etc = details["etc_mm"]
            supply = rain + details.get("rise_mm", 0)
            demand = max(0, dr + etc - supply)
            projected = min(taw, demand)
            rows.append(
                {
                    "zone": name,
                    **details,
                    "drainage_mm": max(0, supply - dr - etc),
                    "effective_rain_mm": rain,
                    "verify_rain": rain > 0 and (dr + etc) / raw >= TRIGGER_RATIO,
                    "initial_mm": dr,
                    "projected_mm": projected,
                    "raw_mm": raw,
                    "beyond_taw_mm": max(0, demand - taw),
                    "urgency": projected / raw,
                }
            )
        cursor = start
        sequence = []
        for row in sorted(rows, key=lambda r: (-r["urgency"], r["zone"])):
            name = row["zone"]
            z = zones[name]
            flow = z["flow_lph"]
            fallow = row.get("mode") == "fallow"
            net = row["projected_mm"] if not fallow and row["urgency"] >= TRIGGER_RATIO else 0
            litres = gross_irrigation_depth(net, z["efficiency"]) * z["area_m2"]
            served = min(litres, (end - cursor) * flow / 60) if flow <= capacity else 0
            if served:
                finish = min(end, cursor + served * 60 / flow)
                sequence.append(
                    {
                        "zone": name,
                        "start_minute": cursor,
                        "end_minute": finish,
                        "gross_litres": served,
                    }
                )
                cursor = finish
            remaining = max(0, row["projected_mm"] - served * z["efficiency"] / z["area_m2"])
            if "surface_before_irrigation_mm" in row:
                applied = served * z["efficiency"] / z["area_m2"]
                surface[name] = max(
                    0, row["surface_before_irrigation_mm"] - applied / z["fao56"]["wetted"]
                )
                row["surface_closing_mm"] = surface[name]
            taw, raw, _ = states[name]
            states[name] = taw, raw, remaining
            reason = "below_threshold" if not net else "refill"
            if fallow:
                reason = "fallow"
            if served < litres:
                reason = "pump_limit" if flow > capacity else "window_limit"
            row.update(
                reason=reason,
                required_litres=litres,
                unserved_litres=litres - served,
                closing_mm=remaining,
            )
        output.append({"date": day["date"], "sequence": sequence, "balances": rows})
    return {
        "advisory": True,
        "farm": farm["farm"],
        "timezone": farm["timezone"],
        "source": snapshot["source"],
        "fetched_at": snapshot["fetched_at"],
        "days": output,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("farm", type=Path)
    parser.add_argument("forecast", type=Path)
    args = parser.parse_args()
    plan = predict(
        json.loads(args.farm.read_text(encoding="utf-8")),
        json.loads(args.forecast.read_text(encoding="utf-8")),
        datetime.now(UTC),
    )
    print(json.dumps(plan, indent=2, allow_nan=False))
