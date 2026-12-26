# FarmTwin user manual

Use FarmTwin to decide which irrigation zones need attention today, how long each run might take and where available time falls short. The program issues advice. A person checks current field conditions and operates the equipment. No command here opens a valve.

## 1. Try the example first

Ask the installer to open a terminal in the extracted FarmTwin folder. After installation on Linux, run this command. It uses fixed sample dates, makes no network request and leaves the operational database untouched.

```
/opt/farmtwin/venv/bin/python engine/examples/predict_sequence.py
```

Find the first sequence. South starts at 18:00 and needs about 6,469 litres. North follows around 20:42 and needs about 5,219 litres. The first day ends near 22:52. The second day has no run. This exercise teaches how to read the result. Its settings are unsuitable as field recommendations.

## 2. Prepare a Linux installation

The installer needs a fresh Debian 12 or Ubuntu 24.04 host with systemd, administrative access and the correct time. Back up any previous installation first. Extract the supplied archive, then run these commands from the folder containing it.

```
tar -xzf FarmTwin-linux.tar.gz
cd FarmTwin
sudo apt-get update
sudo apt-get install -y python3-venv postgresql postgresql-client tzdata ca-certificates
sudo sh infra/cloud/install.sh
```

The installer sets up the farmtwin service account, Python, local PostgreSQL and scheduled job definitions. It leaves initial activation to the installer. Read infra/cloud/README.md for remote database configuration, backups and recovery. Keep actual credentials and operating files outside the software folder.

The examples below use a local PostgreSQL installation. The administrative commands require an authorized operator. A grower without server access can ask that operator to provide the daily report.

## 3. Describe the farm and zones

Use the example files in infra/cloud as templates. Edit copies with a plain text editor in a private directory. JSON files need double quotes around field names, commas between entries and no trailing comma. Save as UTF-8. Copy site.example.json to site.json and farm.example.json to farm.json.

- farm is a stable site name. latitude and longitude use decimal degrees. timezone is the local calendar name, for example Asia/Kolkata. All four values must match in both files.
- pump_lph is the sustainable shared flow in litres per hour. start_minute and end_minute count minutes since local midnight. For 18:00 to 23:00 use 1080 and 1380. The window ends on the same day.
- zones contains one record per irrigated area. Give each id a unique name. Enter area_m2 in square metres and flow_lph measured for that zone under normal operating pressure.
- efficiency is the useful fraction reaching the root zone. rain_fraction is the fraction of forecast rain credited. Enter 0.80 for 80%. Base both on local evidence.
- fc is the water fraction at field capacity after drainage. wp is the fraction at wilting point. theta is the measured water fraction across the root zone. Use compatible volumetric measurements. A raw sensor voltage or percentage displayed as 22 needs conversion.
- root_m is current rooting depth in metres. mad is the permitted fraction of usable water depleted before refill. In dual mode it is the base fraction at 5 mm/day of crop demand. Ask an agronomist for crop and soil values.
- measured_at includes the actual date, time and UTC offset, for example 2026-11-15T00:00:00+05:30. Set quality to good only after checking the sensor. Never change the timestamp to make an old reading pass.
- sown uses year-month-day. The sowing date is day one. Cover every forecast date with a valid crop calendar. Use a new file when a new crop starts.

## 4. Choose one crop method per zone

For the simplest method retain stages. Each pair gives days and a combined coefficient. For example, [[15,0.35],[30,0.75]] uses 0.35 for the first 15 days and 0.75 for the next 30. Extend it to cover the forecast. This method preserves the previous FarmTwin behaviour.

For gradual changes, remove stages and add the following field inside the zone. Use the correct comma before or after neighbouring fields. The four durations describe establishment, development, mid-season and late season. The three numbers are starting, peak and ending coefficients.

```
"fao56": {
  "mode": "single",
  "lengths": [15, 30, 65, 30],
  "kc": [0.35, 1.15, 0.45]
}
```

For separate plant and soil calculations replace stages with a field named fao56 whose value is the complete object from infra/cloud/dual.example.json. Do not paste a file path as the value. Keep the zone’s soil, sensor and equipment entries.

- kcb contains the three basal coefficients for the plant. Combined kc values already include typical evaporation and are unsuitable here.
- wind_2m is representative wind in m/s at 2 m, rhmin is minimum humidity as a percentage, and height_m is crop height. The supported adjustment ranges are 1–6 m/s, 20–80% and 0.1–10 m. Supply all three together in single mode only if climate adjustment is needed.
- ze_m is the depth of the evaporating surface layer in metres. rew_mm is the amount readily evaporated. de_mm is its starting shortage in millimetres. Estimate it from a calibrated shallow layer or a verified balance. It must be between zero and TEW, calculated as 1000 × (fc − 0.5 × wp) × ze_m. Update the estimate daily.
- wetted is the fraction of ground wet by the irrigation system. organic_cover is the fraction protected by plant residue. Set it to zero for no residue. For sparse crops, optional lai_mid is the measured mid-season leaf area per ground area.
- rise_mm is optional daily water entering from below. Leave it at zero unless measured or independently estimated. The planner applies one value throughout the forecast.

For bare ground change dual to fallow. Retain the surface inputs, soil profile, site and zone identifiers and a valid date in sown. This mode tracks evaporation without scheduling water. A living cover crop needs its own crop settings. Suspend these models in snowy or frozen conditions.

## 5. Start daily operation

Have the installer set OPEN_METEO_API_KEY in the root-only file /etc/farmtwin/weather.env for commercial use. Never put a key in a farm file. The included timers assume Asia/Kolkata. Change both weather and planning timers to the farm timezone if different.

Run these commands from the private directory holding your validated site.json and farm.json. The first service fetches the forecast and creates the SQLite cache. The second copies pending records to PostgreSQL.

```
sudo install -m 0640 -o root -g farmtwin site.json /etc/farmtwin/site.json
sudo install -m 0600 -o farmtwin -g farmtwin farm.json /var/lib/farmtwin/farm.json
sudo systemctl start farmtwin-weather.service
sudo systemctl start farmtwin-sync.service
sudo systemctl enable --now farmtwin-weather.timer farmtwin-plan.timer farmtwin-sync.timer
```

Each morning collect a good reading within 30 minutes of local midnight. Finish updating the farm file before 00:35. The reading must also be no more than six hours old and cannot be in the future. Publish the whole file at once. For a manual update, copy the new version to a temporary name first.

```
sudo install -m 0600 -o farmtwin -g farmtwin farm.json /var/lib/farmtwin/next.json
sudo mv /var/lib/farmtwin/next.json /var/lib/farmtwin/farm.json
```

Weather normally runs at 00:05 and the plan at 00:35. Sync runs every five minutes. For a manual run after correcting inputs, start the planning service during the permitted morning window. Do not apply a replacement schedule on top of water already delivered.

```
sudo systemctl start farmtwin-plan.service
sudo -u farmtwin /opt/farmtwin/venv/bin/python -m FarmTwin.runtime report
```

## 6. Read the report before operating

Check the farm name, local date, forecast retrieval time and job success. report shows today’s saved plan with rounded start times, durations and gross litres. It does not know whether anyone already irrigated. Use latest for the complete saved inputs and multi-day output, including fractional minutes. That history can be old.

- refill means the proposed amount fit the time and flow constraints. Check the source level, pump, pressure, valves and wetness before accepting it.
- below_threshold means the model expects sufficient available water. Check forecast rain against the gauge, especially when the report asks for confirmation.
- window_limit means there was insufficient time. Note the unserved litres and inspect the affected zone. Reassess available time before planning another run.
- pump_limit means the configured zone flow exceeds pump capacity. Check the measurements and hydraulic design. A longer window alone will not fix this.
- fallow excludes that zone from irrigation. A blank sequence can also mean capacity problems. Check every reason before concluding no irrigation is needed.

In the detailed output initial_mm is the opening deficit. projected_mm is the deficit before planned irrigation. raw_mm is the trigger. closing_mm assumes delivery. A lower ks than one indicates modelled stress. beyond_taw_mm signals demand beyond the store. Review either warning in the field. Tiny values such as 7e-15 mm are rounding residue.

## 7. Check observations and delivery

To check the weather arithmetic independently, run the supplied station example from the extracted FarmTwin folder. Expect et0_mm near 3.88. For a local test, replace the example with a separate observation file. Day is the day number in the year. Wind uses m/s at the specified measurement height. Sunshine uses hours and elevation uses metres.

```
/opt/farmtwin/venv/bin/python -m FarmTwin.station infra/cloud/station.example.json
```

Use rs in MJ/m²/day instead of sunshine when radiation is measured. Use either paired rhmin and rhmax, or dew in °C. Use arid set to true or false only when deliberately estimating dew point. Investigate flags. This comparison does not change the saved forecast.

After watering, record the zone, actual start and finish, meter readings before and after, rain and any missed time. Compare the metered difference with planned litres. Keep these records separately. FarmTwin has no automatic confirmation from equipment. Tomorrow’s fresh readings correct the starting balance.

## 8. Resolve common problems

If there is no current report, check the service log. A failed run can leave a previous record intact. Do not rely on that record for today. Use your established field procedure until the cause is resolved.

```
sudo systemctl list-timers 'farmtwin-*'
sudo journalctl -u 'farmtwin-*' --since today
sudo -u farmtwin /opt/farmtwin/venv/bin/python -m FarmTwin.runtime status
```

- A stale reading or date mismatch calls for checking clocks, timezone and the actual observation. A new reading taken at midday cannot initialize a full day.
- A crop coverage error means a forecast day falls outside the supplied season. Confirm sowing and harvest. Do not extend a season just to silence an error.
- If the network fails, the planner can still use a valid cached forecast beginning today. Forecasts older than 24 hours are rejected. The previous day’s file cannot substitute for today’s.
- A growing pending count means uploads are waiting. Check the database job, available disk space and connectivity. Preserve the SQLite file. After recovery, check that the count falls.
- If the integrity check fails, stop scheduled writes and ask the administrator to follow the recovery guide in infra/cloud/README.md. Keep a copy of the affected state.

Before relying on the system, complete a supervised comparison with field checks and metered delivery over both wet and dry periods. Review unexpected results with the installer and agronomist.
