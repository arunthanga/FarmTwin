"""FAO-56 chapters 2–4 and annexes 1–6. Diagnostic station calculations."""

import argparse
import json
import math
from pathlib import Path
from statistics import correlation, linear_regression

from .fao56 import (
    atm_pressure,
    delta_svp,
    et0_penman_monteith,
    psychrometric_constant,
)
from .fao56 import (
    saturation_vapour_pressure as vapour,
)
from .forecast import number


def solar(latitude, day):
    """Equations 21–25 and 34. Return MJ/m²/day and daylight hours."""
    phi = math.radians(number(latitude, -90, 90))
    angle = 2 * math.pi * number(day, 1, 366) / 365
    decl = 0.409 * math.sin(angle - 1.39)
    sunset = math.acos(max(-1, min(1, -math.tan(phi) * math.tan(decl))))
    ra = (
        1440
        / math.pi
        * 0.082
        * (1 + 0.033 * math.cos(angle))
        * (
            sunset * math.sin(phi) * math.sin(decl)
            + math.cos(phi) * math.cos(decl) * math.sin(sunset)
        )
    )
    return max(0, ra), 24 * sunset / math.pi


def wind_at_two(speed, height):
    return number(speed) * 4.87 / math.log(67.8 * number(height, 0.5, 100) - 5.42)


def daily(
    *,
    latitude,
    day,
    elevation,
    tmin,
    tmax,
    wind,
    height=2,
    rhmin=None,
    rhmax=None,
    dew=None,
    sunshine=None,
    rs=None,
    arid=None,
    heat=0,
):
    """Station diagnostic. Supply one humidity method and one radiation method."""
    number(tmin, -80, 65)
    number(tmax, tmin, 65)
    number(elevation, -500, 8000)
    number(heat, -100, 100)
    ra, hours = solar(latitude, day)
    clear = (0.75 + 2e-5 * elevation) * ra
    if clear <= 0 or (rs is None) == (sunshine is None):
        raise ValueError("Need daylight and exactly one of sunshine or solar radiation")
    if rs is None:
        rs = (0.25 + 0.5 * number(sunshine, 0, hours) / hours) * ra
    number(rs)
    flags = []
    if rs > clear:
        flags.append("check_radiation")
    if sum([rhmax is not None or rhmin is not None, dew is not None, arid is not None]) != 1:
        raise ValueError("Choose paired humidity, dew point or explicit dew estimate")
    if arid is not None:
        if not isinstance(arid, bool):
            raise ValueError("arid must be boolean")
        dew = tmin - (2 if arid else 0)
        flags.append("estimated_dew")
    es = (vapour(tmin) + vapour(tmax)) / 2
    if dew is None:
        ea = (vapour(tmin) * number(rhmax, 0, 100) + vapour(tmax) * number(rhmin, 0, rhmax)) / 200
    else:
        ea = vapour(number(dew, -100, tmax))
        if tmin - dew > 2:
            flags.append("review_station_exposure")
    if ea > es:
        raise ValueError("Actual vapour pressure exceeds daily saturation estimate")
    # Equations 35–40. Cap the clear-sky ratio, preserving the original reading.
    thermal = 4.903e-9 * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2
    longwave = thermal * (0.34 - 0.14 * math.sqrt(ea)) * (1.35 * min(1, rs / clear) - 0.35)
    rn = 0.77 * rs - longwave
    u2 = wind_at_two(wind, height) if height != 2 else number(wind)
    et = et0_penman_monteith(
        t_mean=(tmin + tmax) / 2,
        t_min=tmin,
        t_max=tmax,
        rh_mean=100 * ea / es,
        wind_2m=u2,
        rn=rn,
        elevation=elevation,
        g_soil=heat,
    )
    return {
        "et0_mm": et,
        "net_mj_m2": rn,
        "solar_mj_m2": rs,
        "ra_mj_m2": ra,
        "daylight_h": hours,
        "wind_2m": u2,
        "ea_kpa": ea,
        "flags": flags,
    }


def hourly(temp, rh, wind_2m, net_mj, heat_mj, elevation):
    """Eq. 53, mm/hour with supplied hourly net radiation and soil heat flux."""
    number(temp, -80, 65)
    number(wind_2m)
    gamma = psychrometric_constant(atm_pressure(number(elevation, -500, 8000)))
    deficit = vapour(temp) * (1 - number(rh, 0, 100) / 100)
    slope = delta_svp(temp)
    energy = number(net_mj, -20, 20) - number(heat_mj, -20, 20)
    return (0.408 * slope * energy + gamma * 37 / (temp + 273) * wind_2m * deficit) / (
        slope + gamma * (1 + 0.34 * wind_2m)
    )


def hargreaves(tmin, tmax, ra_mj):
    """Eq. 52 fallback. Compare with local PM before use."""
    number(tmin, -80, 65)
    number(tmax, tmin, 65)
    return max(
        0, 0.0023 * ((tmin + tmax) / 2 + 17.8) * math.sqrt(tmax - tmin) * 0.408 * number(ra_mj)
    )


def pan(evaporation_mm, kp):
    return number(evaporation_mm) * number(kp)


def compare_stations(neighbour, local):
    """Annex 4 screening only. Pair dates and check homogeneity before fitting."""
    if len(neighbour) != len(local) or len(local) < 3:
        raise ValueError("Need at least three matched observations")
    for x in (*neighbour, *local):
        number(x, -1e6, 1e6)
    slope, intercept = linear_regression(neighbour, local)
    return {"slope": slope, "intercept": intercept, "r2": correlation(neighbour, local) ** 2}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    data = json.loads(parser.parse_args().observations.read_text(encoding="utf-8"))
    print(json.dumps(daily(**data), indent=2, allow_nan=False))
