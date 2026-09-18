#!/bin/bash
# shell.sh <db> < script.py — run a python script in the Odoo shell of this workspace
DB="$1"; shift
SRC=/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
cd "$SRC" || exit 1
../venv/bin/python -m odoo shell -c ../odoo.conf -d "$DB" --db_port=5433 --db-filter="$DB" \
  --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,$SRC/odoo/addons" \
  --data-dir=../data-dir --logfile=/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-server.log "$@"
