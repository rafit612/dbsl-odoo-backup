#!/usr/bin/env bash
# DBSL server: move Odoo 20 Community from the 20 Sep commit to 20.0 @ 87a1773b
# (267 upstream commits: 210 fixes, 42 improvements, 5 perf), then -u all.
# Rehearsed 2026-09-25 on a copy of dbsl_odoo2 with all 16 production custom
# modules: -u all passed with 0 errors after fix_exclusive_groups.sql.
#
# Run ON the server:  sudo bash apply.sh      Downtime for dbsl_odoo2: ~6-10 min.
# odoo19 (eLearning) is not touched.
set -euo pipefail
cd "$(dirname "$0")"
TARGET=87a1773bda6c87bd4a1fc276bbe4bc8fe8f81a11
SRC=/opt/odoo20/odoo
G="git -c safe.directory=$SRC -C $SRC"
TS=$(date +%Y%m%d-%H%M); B=/var/backups/core-update-$TS; mkdir -p $B

# 0. backup + rollback point
OLD=$($G rev-parse HEAD); echo "$OLD" > $B/previous_commit.txt
sudo -u postgres pg_dump -Fc dbsl_odoo2 > $B/dbsl_odoo2.dump
echo "backup in $B  (previous commit $OLD)"

# 1. fetch the new code while Odoo is still serving
sudo -u odoo20 git -c safe.directory=$SRC -C $SRC fetch --depth 1 origin $TARGET
sudo -u odoo20 git -c safe.directory=$SRC -C $SRC checkout --detach -q $TARGET 2>/dev/null || true
# (checkout happens while running; Python is already loaded, so nothing changes until restart)
echo "source now at $($G log -1 --format='%h %cI %s' | cut -c1-100)"

# 2. data fix: 4 internal users also in Portal/Public (Odoo 20 exclusive groups)
sudo -u postgres psql -d dbsl_odoo2 -At -f fix_exclusive_groups.sql | sort -u | tr '\n' ' '; echo

# 3. update all modules
systemctl stop odoo20
if sudo -u odoo20 /opt/odoo20/venv/bin/python3 $SRC/odoo-bin -c /etc/odoo20.conf -d dbsl_odoo2 \
      -u all --stop-after-init --no-http --logfile=$B/update.log; then
  echo "update OK"
else
  echo "UPDATE FAILED - rolling back source to $OLD"
  sudo -u odoo20 git -c safe.directory=$SRC -C $SRC checkout --detach -q $OLD
  echo "restore the database if needed: sudo -u postgres pg_restore -c -d dbsl_odoo2 $B/dbsl_odoo2.dump"
fi
systemctl start odoo20
sleep 15

# 4. verify
echo "errors in update log: $(grep -cE ' (ERROR|CRITICAL) ' $B/update.log || true)"
grep -E ' (ERROR|CRITICAL) ' $B/update.log | grep -v pyzk | cut -c1-200 | head -5 || true
systemctl is-active odoo20
curl -s -o /dev/null -w "local login %{http_code}\n" http://127.0.0.1:8100/web/login
curl -s -o /dev/null -w "public login %{http_code}\n" https://admin.dotbdsolutions.com/web/login
$G log -1 --format='running %h %cI'
