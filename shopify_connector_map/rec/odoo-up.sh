#!/bin/bash
# Serve the Shopify live-test Odoo 19 database on :8072 (reached by Shopify through ngrok).
R=/home/odoo-dbsl/Downloads/odoo/shopify_connector_map/rec
C=/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626
DB=${DB:-shopify_live_test}
cd $C
PYTHONPATH=odoo-19.0.post20260626 exec ./venv/bin/python -m odoo -c odoo.conf -d $DB --db-filter="^$DB\$" \
  --db_port=5433 --addons-path=$R/addons19,$C/odoo-19.0.post20260626/odoo/addons --data-dir=$R/data19 \
  --http-port=8072 --gevent-port=8073 --max-cron-threads=2 --proxy-mode --logfile=$R/odoo19.log $EXTRA
