# 17 — Station observations and cloud forecasts

Station measurements and predictions have independent paths. Sections 1–2 describe
the observation design. Section 3 runs the advisory workflow.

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
external feed.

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

## 3. Daily prediction runbook

For database-backed operation use the [Linux deployment guide](../../infra/cloud/README.md).
The standalone CLI below remains available for file exchange and diagnostics.

From the repository root in a Python 3.12 environment with IANA timezone data, run

```sh
python -m pip install .
python engine/examples/predict_sequence.py
```

The example uses fixed synthetic dates, weather and two wheat zones. Copy the
example's expanded `site` and `farm` objects as JSON for real use. Replace all
illustrative values. Never refresh timestamps on old readings.

### Cloud

Schedule once daily just after farm-local midnight on a Linux worker.

```sh
python -m FarmTwin.cloud_weather site.json forecast.json --days 5
```

Example site.json

```json
{"farm":"demo","latitude":10.7,"longitude":76.7,"timezone":"Asia/Kolkata"}
```

Use the [Open-Meteo commercial endpoint](https://open-meteo.com/en/pricing) for
business use. Inject OPEN_METEO_API_KEY from a cloud secret store. Without it the
job uses the public endpoint for eligible non-commercial evaluation. Attribute
[Open-Meteo](https://open-meteo.com/) in products displaying the data. Keep URLs
with query parameters out of logs. Fetch time records retrieval, not model issue time.
On failure retry with backoff using the job scheduler. The previous file survives.
Transfer the completed file to the matching gateway via authenticated, encrypted
sync. Scheduling, sync and infrastructure provisioning are operator responsibilities.

### Edge

```sh
python -m FarmTwin.irrigation farm.json forecast.json
```

Run before the evening window and within six hours of a good reading taken within
30 minutes of local midnight. Daily weather totals assume a start-of-day balance.
Use the same site keys plus pump_lph, start_minute and end_minute (local minutes
since midnight, one same-day window) and zones as shown in the example.
Each zone needs a unique ID, calibrated root-zone volumetric theta, fc and wp,
ISO measured_at with offset, quality "good", root_m, mad (allowable fraction),
area_m2, flow_lph, efficiency and rain_fraction (fraction credited), ISO sown date
and ordered stages of [duration in days, single Kc] covering the entire forecast.

Read sequence in order. Times may include fractional minutes. Check balances for
verify_rain, beyond_taw_mm and unserved_litres. Forecast rain can suppress a refill.
Confirm it arrived before accepting that decision. Future days assume delivery.
On nonzero exit discard the advisory and review current measurements manually.
This model does not resolve intraday rain timing, pump curves or valve safety.
See [§4.14](../../requirements.md) for validation gates.
