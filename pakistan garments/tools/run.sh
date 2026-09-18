#!/bin/bash
# run.sh <db> [odoo args...] — run this workspace's Odoo 19 EE against a database.
# Logs to the instance log that ../tail-log.sh 19ee follows.
DB="$1"; shift
SRC=/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
LOG=/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-server.log
cd "$SRC" || exit 1
echo "===== $(date '+%F %T') run.sh $DB $* =====" >> "$LOG"
../venv/bin/python -m odoo -c ../odoo.conf -d "$DB" \
  --db_port=5433 --db-filter="$DB" \
  --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,$SRC/odoo/addons" \
  --data-dir=../data-dir --logfile="$LOG" --stop-after-init "$@"
echo "EXIT $?"
