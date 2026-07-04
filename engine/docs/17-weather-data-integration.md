# 17 — Weather Data (on-farm sensors only, this phase)

> **Scope decision (current phase):** weather and climate inputs come **only from
> on-farm sensors** (the AWS in [13-...](13-sensors-and-instrumentation.md) §B4 plus the
> rain gauge and soil-moisture probes). **External cloud/API weather feeds are out of
> scope** — we do **not** pull from NASA POWER, Open-Meteo, IMD APIs, GEFS or ERA5. See
> §4 for what this defers.

## 1. FAO-56 inputs come from on-farm instruments

Every Penman-Monteith input ([12-...](12-solver-mathematics.md) §A5) is sourced from a
physical instrument on the farm:

| PM variable | On-farm instrument |
| --- | --- |
| T_mean, T_min, T_max | AWS thermometer |
| RH / e_a | hygrometer |
| u2 (wind @ 2 m) | anemometer + wind vane |
| Rn / Rs (radiation) | pyranometer |
| rainfall (effective P) | rain gauge |
| theta (soil water) | soil-moisture sensor |

**Radiation dominates ET**, so a pyranometer on the AWS is required for a reliable Rs; if
one is not installed, ET is flagged lower-confidence rather than gap-filled from an
external feed (see §4).

## 2. Source-precedence layer (sensors only)

```
for each variable, each timestep:
    pick first available, QC-passing source in priority order:
        on-farm sensor (B6 pass)  >  last-known-good  >  model estimate
    record { value, source, quality_flag, fetched_at }
```

All values pass the same B6 QC checks ([13-...](13-sensors-and-instrumentation.md)). With
no external feed in the cascade, a sensor gap falls back to last-known-good and then a
conservative model estimate, both tagged so downstream logic can lower confidence.

## 3. Module

A planned `weather/` provider layer maps each **on-farm source** to a **common schema**
(variable names, units) with a cache + offline mode for connectivity gaps. For this phase
the only adapters are on-farm sensor sources (`aws` / `on_farm_aws`). The layer feeds
[`fao56.py`](../FarmTwin/fao56.py) and the twin
([14-...](14-digital-twin-data-assimilation.md)).

## 4. Deferred (out of scope this phase)

The following external public feeds are intentionally **not** integrated now and may be
revisited in a later phase:

- **NASA POWER** — satellite/reanalysis daily (T, RH, wind, solar, precip); would have
  been the radiation gap-fill and historical climate source.
- **Open-Meteo** — free forecast + ERA5 archive; would have been the forecast feed.
- **IMD GKMS / Agromet-DSS** — official India agromet advisories/observations.
- **ECMWF/Copernicus ERA5, NOAA GEFS** — reanalysis / ensemble forecast.
- **OpenWeather + AgroMonitoring** — satellite NDVI + soil layer.

Because no forecast feed is available, look-ahead scheduling (e.g. skipping irrigation
ahead of predicted rain) is **not** part of this phase; irrigation decisions rely on
measured root-zone depletion and the on-farm rain gauge
([18-...](18-iot-control-architecture.md) §E2).
