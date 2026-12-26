"""FAO-56 chapters 5–11. A daily canopy and shallow-soil model for the planner."""

from datetime import date
import math

from .fao56 import stress_coefficient
from .forecast import number


def curve(day, lengths, values):
    """Eq. 66. One-based day, four lengths, three Kc or Kcb anchors."""
    initial, development, middle, late = lengths
    if any(
        not isinstance(n, int) or isinstance(n, bool) or n <= 0 for n in lengths
    ) or not 1 <= day <= sum(lengths):
        raise ValueError("Check four positive stage lengths and coverage of each forecast day")
    start, peak, end = map(number, values)
    if day <= initial:
        return start
    if day <= initial + development:
        return start + (peak - start) * (day - initial) / development
    return peak + (end - peak) * max(0, day - initial - development - middle) / late


def climate(wind_2m, rhmin, height_m):
    """Increment for equations 62, 65, 70 and 72 in their calibration range."""
    return (0.04 * (number(wind_2m, 1, 6) - 2) - 0.004 * (number(rhmin, 20, 80) - 45)) * (
        number(height_m, 0.1, 10) / 3
    ) ** 0.3


def sparse(full, lai, minimum=0.15):
    """Eq. 97. Use the summed LAI for overlapping canopies with similar conductance."""
    number(minimum)
    return minimum + (number(full, minimum) - minimum) * (1 - math.exp(-0.7 * number(lai)))


def cover_coefficient(full, cover, effective, height_m, minimum=0.15):
    """Eq. 98. The effective cover includes shading."""
    number(minimum)
    factor = min(
        1, 2 * number(cover, 0, 1), number(effective, 0, 1) ** (1 / (1 + number(height_m)))
    )
    return minimum + (number(full, minimum) - minimum) * factor


def strips(crops):
    """Eq. 104. Each contiguous strip supplies area share, height and Kc."""
    weights = [(number(f, 0, 1) * number(h), number(k)) for f, h, k in crops]
    denominator = sum(w for w, _ in weights)
    if not denominator or not math.isclose(sum(f for f, _, _ in crops), 1):
        raise ValueError("Positive height and area shares summing to one required")
    return sum(w * k for w, k in weights) / denominator


def initial_kc(interval, et0, tew, rew):
    """Annex 7, equations 7-3 and 7-4 with user-selected corrected layer capacities."""
    number(interval, 1e-9)
    rate = 1.15 * number(et0, 1e-9)
    number(rew)
    number(tew, rew + 1e-9)
    elapsed = interval - rew / rate
    if elapsed <= 0:
        return 1.15
    return (tew - (tew - rew) * math.exp(-elapsed * rate / (tew - rew))) / (interval * et0)


def drying(de, tew, rew, kcb, kmax, exposed, et0, mulch=0):
    """Equations 71, 74 and 77, assuming negligible extraction from the skin by roots."""
    number(rew)
    number(tew, rew + 1e-9)
    number(de, 0, tew)
    number(exposed, 0, 1)
    number(kcb)
    number(kmax, kcb)
    number(et0)
    kr = min(1, (tew - de) / (tew - rew))
    ke = min(kr * (kmax - kcb), exposed * kmax) * (1 - 0.5 * number(mulch, 0, 1))
    if exposed and et0:
        ke = min(ke, (tew - de) * exposed / et0)
        de = min(tew, de + ke * et0 / exposed)
    return kr, ke, de


def compute(z, day, taw, dr, de, rain):
    """Rain before ET, irrigation after ET. State is in mm of depletion."""
    model = z["fao56"]
    mode = model["mode"]
    age = (date.fromisoformat(day["date"]) - date.fromisoformat(z["sown"])).days + 1
    et = day["et0_mm"]
    if mode not in ("single", "dual", "fallow"):
        raise ValueError("Select single, dual or fallow. Frozen/snow conditions require review")
    if mode == "single":
        start, peak, end = model["kc"]
        if any(k in model for k in ("wind_2m", "rhmin", "height_m")):
            adj = climate(model["wind_2m"], model["rhmin"], model["height_m"])
            peak = number(peak) + adj
            if number(end) > 0.45:
                end += adj
        kc = curve(age, model["lengths"], [start, peak, end])
        return {"kc": kc, "etc_mm": kc * et, "mode": mode}
    fallow = mode == "fallow"
    fw = number(model["wetted"], 1e-6, 1)
    tew = 1000 * (z["fc"] - 0.5 * z["wp"]) * number(model["ze_m"], 0.01, z["root_m"])
    de = number(de, 0, tew)
    adjust = climate(model["wind_2m"], model["rhmin"], model["height_m"])
    kcb = 0
    cover = 0
    if not fallow:
        start, peak, end = model["kcb"]
        peak = number(peak) + adjust if number(peak) > 0.45 else peak
        end = number(end) + adjust if number(end) > 0.45 else end
        if "lai_mid" in model:
            peak = sparse(peak, model["lai_mid"])
        kcb = curve(age, model["lengths"], [start, peak, end])
    kmax = max(1.2 + adjust, kcb + 0.05)
    if not fallow:
        cover = (max(0, kcb - 0.15) / (kmax - 0.15)) ** (1 + 0.5 * model["height_m"])
    exposed = min(1 - cover, 1 if rain > 0 else fw)
    kr, ke, dry = drying(
        max(0, de - rain),
        tew,
        model["rew_mm"],
        kcb,
        kmax,
        exposed,
        et,
        model.get("organic_cover", 0),
    )
    potential = (kcb + ke) * et
    p = max(0.1, min(0.8, z["mad"] + 0.04 * (5 - potential)))
    rise = number(model.get("rise_mm", 0))
    ks = stress_coefficient(max(0, dr - rain - rise), taw, p)
    return {
        "mode": mode,
        "kc": kcb + ke,
        "kcb": kcb,
        "ke": ke,
        "ks": ks,
        "kr": kr,
        "potential_mm": potential,
        "rise_mm": rise,
        "etc_mm": (ks * kcb + ke) * et,
        "raw_mm": p * taw,
        "surface_before_irrigation_mm": dry,
        "tew_mm": tew,
        "cover": cover,
    }
