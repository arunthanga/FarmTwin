#!/bin/sh
# Fresh Debian 12 / Ubuntu 24.04 host with local PostgreSQL and peer authentication.
set -eu
cd "$(dirname "$0")/../.."
test "$(id -u)" = 0 || { echo "Run with sudo" >&2; exit 1; }
test -d /run/systemd/system
python3 -c 'import sys; assert (3,11) <= sys.version_info[:2] <= (3,12)'
systemctl start postgresql
if ! id farmtwin >/dev/null 2>&1; then
    useradd --system --user-group --home-dir /var/lib/farmtwin --shell /usr/sbin/nologin farmtwin
fi
install -d -m 0755 /opt/farmtwin
install -d -m 0750 -g farmtwin /etc/farmtwin
install -d -m 0700 -o farmtwin -g farmtwin /var/lib/farmtwin
python3 -m venv /opt/farmtwin/venv
py=/opt/farmtwin/venv/bin/python
"$py" -m pip install '.[postgres]'
"$py" -m pip check
if [ "$(runuser -u postgres -- psql -XAtc "SELECT 1 FROM pg_roles WHERE rolname='farmtwin'")" != 1 ]; then
    runuser -u postgres -- createuser --no-superuser --no-createdb --no-createrole farmtwin
fi
if [ "$(runuser -u postgres -- psql -XAtc "SELECT 1 FROM pg_database WHERE datname='farmtwin'")" != 1 ]; then
    runuser -u postgres -- createdb -O farmtwin farmtwin
fi
(cd / && runuser -u farmtwin -- env DATABASE_URL=postgresql:///farmtwin "$py" -m FarmTwin.runtime migrate)
install -m 0644 infra/cloud/farmtwin-*.service infra/cloud/farmtwin-*.timer /etc/systemd/system/
systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/farmtwin-*.service /etc/systemd/system/farmtwin-*.timer
echo "Installed. Configure site, sensor inputs and weather credentials before enabling timers."
