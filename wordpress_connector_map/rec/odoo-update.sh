#!/bin/bash
# Rename old dotbd_ecommerce_* module rows (rename_modules.sql, idempotent) and
# update the connector modules in $DB (default woo_live_test). Odoo must be stopped.
set -e
R=/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec
C=/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626
DB=${DB:-woo_live_test}
/usr/lib/postgresql/18/bin/psql -q -h /tmp -p 5433 -U odoo -d $DB -f $R/rename_modules.sql >/dev/null
MODS=$(/usr/lib/postgresql/18/bin/psql -h /tmp -p 5433 -U odoo -d $DB -Atc \
  "select string_agg(name, ',') from ir_module_module where name like 'dotbd_wordpress_%' and state='installed'")
[ -z "$MODS" ] && { echo "$DB: nothing installed"; exit 0; }
rm -f $R/odoo19-update.log; cd $C
PYTHONPATH=odoo-19.0.post20260626 ./venv/bin/python -m odoo -c odoo.conf -d $DB --db_port=5433 \
  --addons-path=$R/addons19,$C/odoo-19.0.post20260626/odoo/addons --data-dir=$R/data19 \
  -u $MODS --stop-after-init --logfile=$R/odoo19-update.log
grep -E "ERROR|CRITICAL" $R/odoo19-update.log | tail -5 || true
echo "$DB updated: $MODS"
