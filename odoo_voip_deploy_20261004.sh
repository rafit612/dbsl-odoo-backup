#!/usr/bin/env bash
# Run as root on the Odoo 20 server (167.99.73.66). Needs /tmp/dotbd_voip_20.0.2.18.0.tar.gz.
set -euo pipefail
TS=$(date -u +%Y%m%dT%H%M%SZ); A=/opt/odoo20/custom_addons; DEP=/opt/odoo20/deploy; DB=dbsl_odoo2
PKG=/tmp/dotbd_voip_20.0.2.18.0.tar.gz; LOG=/var/log/odoo20/voip-upgrade-$TS.log; DUMP=/var/backups/$DB-before-voip-2.18.0-$TS.dump
tar -tzf "$PKG" >/dev/null
SIZE=$(sudo -u postgres psql -Atc "select pg_database_size('$DB')/1024/1024"); FREE=$(df -m --output=avail / | tail -1)
echo "database $SIZE MB, free disk $FREE MB"
[ "$FREE" -gt $((SIZE + 2000)) ] || { echo "not enough disk for a backup; stopping"; exit 1; }
echo "1. database backup -> $DUMP"; sudo -u postgres pg_dump -Fc "$DB" > "$DUMP"; ls -la "$DUMP" | cut -c20-110
echo "2. stop Odoo"; systemctl stop odoo20
mkdir -p "$DEP"; cp -a "$A/dotbd_voip" "$DEP/dotbd_voip-old-$TS"
rm -rf "$A/dotbd_voip"; tar -xzf "$PKG" -C "$A"; chown -R odoo20:odoo20 "$A/dotbd_voip"
echo "3. upgrade (log: $LOG)"; RC=0
sudo -u odoo20 /opt/odoo20/venv/bin/python3 /opt/odoo20/odoo/odoo-bin -c /etc/odoo20.conf -d "$DB" -u dotbd_voip --stop-after-init --no-http --logfile="$LOG" || RC=$?
ERR=$(grep -cE " (ERROR|CRITICAL) " "$LOG" || true)
echo "upgrade exit=$RC, error lines=$ERR"
if [ "$RC" -ne 0 ] || [ "$ERR" -ne 0 ]; then
  grep -E " (ERROR|CRITICAL) " "$LOG" | head -8 | cut -c1-260
  echo "ROLLING BACK the module files"; rm -rf "$A/dotbd_voip"; cp -a "$DEP/dotbd_voip-old-$TS" "$A/dotbd_voip"
  systemctl start odoo20; echo "Odoo started with the previous module; database backup is $DUMP"; exit 2
fi
sudo -u postgres psql -d "$DB" -Atc "delete from ir_attachment where url like '/web/assets/%'" | tail -1
echo "4. start Odoo"; systemctl start odoo20; sleep 12
systemctl is-active odoo20
sudo -u postgres psql -d "$DB" -Atc "select name, state, latest_version from ir_module_module where name='dotbd_voip'"
sudo -u postgres psql -d "$DB" -Atc "select id, name, trunk_codecs from dotbd_voip_provider order by id"
curl -s -o /dev/null -w 'local http %{http_code}\n' http://127.0.0.1:8100/web/login
echo "old module kept at $DEP/dotbd_voip-old-$TS"
