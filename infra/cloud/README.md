# FarmTwin Cloud Backend

## Linux installation for one farm

Target a fresh Debian 12 or Ubuntu 24.04 system with systemd, local PostgreSQL,
a synchronized clock and Python 3.11 or 3.12. Run commands from the FarmTwin root.
The installer provisions a farmtwin account, virtual environment, database, role,
schema and three systemd jobs. Use dedicated names and paths. It replaces matching
unit files on upgrades. Back up existing installations before rerunning it.
No web server, domain or open PostgreSQL port is required.

```sh
sudo apt-get update
sudo apt-get install -y python3-venv postgresql postgresql-client tzdata ca-certificates
sudo sh infra/cloud/install.sh
```

Local connections use the matching OS and database account over a Unix socket
with [peer authentication](https://www.postgresql.org/docs/current/auth-peer.html).
The installer targets this configuration. For a separate central server, provision
a dedicated database and run `python -m FarmTwin.runtime migrate` there with
DATABASE_URL in the migration owner's environment. Grant the sync role schema
usage and INSERT/SELECT on farmtwin_events_v1. Put DATABASE_URL in root-only
/etc/farmtwin/database.env for sync, using a private route, sslmode=verify-full
and a trusted CA readable by the service. Back up the actual destination.

### Configure and start

1. Copy infra/cloud/site.example.json and infra/cloud/farm.example.json to a private
   working directory as site.json and farm.json. Replace the demo
   site, coordinates, crop, pump, zone values and timestamps. Both files must describe
   the same site. Use [the input guide](../../engine/docs/17-weather-data-integration.md).
   Write a complete farm.json atomically each morning before 00:35. Use real sensor
   timestamps within 30 minutes of local midnight. Example dates deliberately expire.
2. Set OPEN_METEO_API_KEY in /etc/farmtwin/weather.env (root-owned mode 0600)
   for commercial use. See [Open-Meteo terms](https://open-meteo.com/en/pricing).
   Do not copy the repository's template credentials into production.
3. Install the populated files and initialize the cache. The following assumes
   site.json and farm.json are in the current directory.

```sh
sudo install -m 0640 -o root -g farmtwin site.json /etc/farmtwin/site.json
sudo install -m 0600 -o farmtwin -g farmtwin farm.json /var/lib/farmtwin/farm.json
sudo systemctl start farmtwin-weather.service
sudo systemctl start farmtwin-sync.service
sudo -u farmtwin /opt/farmtwin/venv/bin/python -m FarmTwin.runtime status
```

Weather runs at 00:05 and planning at 00:35 Asia/Kolkata. Change both calendar
timezones if needed, then reload systemd. PostgreSQL sync runs every five minutes.
Keep SQLite on local disk. The two daily jobs retry failures at five-minute intervals
within their configured start limits. A missed window requires operator review.

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now farmtwin-weather.timer farmtwin-plan.timer farmtwin-sync.timer
systemctl list-timers 'farmtwin-*'
sudo journalctl -u 'farmtwin-*' --since today
```

During the valid morning window use `sudo systemctl start farmtwin-plan.service`
to generate a plan immediately. Inspect local and central history with

```sh
sudo -u farmtwin /opt/farmtwin/venv/bin/python -m FarmTwin.runtime latest
sudo -u farmtwin psql -d farmtwin -c "SELECT farm, kind, recorded_at, payload->'plan'->'days'->0->'date' AS day FROM farmtwin_events_v1 ORDER BY recorded_at DESC LIMIT 10"
```

Latest is historical. Check the first day and latest job success before use.
Monitor the status command for integrity and growing pending counts. Check free space.
An empty queue after sync and matching PostgreSQL rows confirm delivery. The service
never operates hardware. For a disconnected gateway, transfer a validated snapshot
securely and use `FarmTwin.runtime import --file forecast.json` instead of the weather
job. Run the plan on the host holding SQLite. Sync is one-way to PostgreSQL.

### Backup and recovery

Schedule daily, copy encrypted backups off-host, and protect configuration separately.
Run from a private backup directory. Use the [SQLite backup API](https://www.sqlite.org/backup.html)
through the command below so the WAL is included. Only retain successful backups.

```sh
set -eu
umask 077
stamp=$(date -u +%Y%m%dT%H%M%SZ)
sudo -u farmtwin /opt/farmtwin/venv/bin/python -m FarmTwin.runtime backup --file "/var/lib/farmtwin/$stamp.sqlite"
sudo install -m 0600 -o "$(id -u)" "/var/lib/farmtwin/$stamp.sqlite" "./$stamp.sqlite"
sudo -u farmtwin pg_dump -Fc farmtwin > "./$stamp.dump"
pg_restore --list "./$stamp.dump" >/dev/null
```

Test recovery into a fresh database using `pg_restore --exit-on-error --no-owner`
as its owner. Stop all FarmTwin timers and services before swapping state. Preserve
the current SQLite database and its -wal and -shm companions together outside the
active path. Install the restored SQLite file as edge.sqlite with owner farmtwin
and mode 0600. Run status, then `FarmTwin.runtime replay` as farmtwin to queue all
local records if PostgreSQL needs rebuilding. Start sync, verify counts, re-enable
timers and collect fresh measurements. Replay cannot recover events missing from
both backups. Retire local backup copies according to your retention policy.

## Planned backend

FastAPI (Python 3.11) + PostgreSQL/TimescaleDB.

## Endpoints (planned)
- `POST /api/v1/surveys`          — ingest FTS JSON
- `POST /api/v1/surveys/kobo-ingest` — KoboToolbox webhook
- `GET  /api/v1/farms/{id}/status`— farm live status (Farmer PWA)
- `POST /api/v1/twin/assimilate`  — trigger EKF/EnKF update

See `docs/requirements.md §14` for full spec.
