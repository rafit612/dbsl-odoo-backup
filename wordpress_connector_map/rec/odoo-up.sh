#!/bin/bash
# Serve the live-test Odoo 19 database on :8080 (WooCommerce delivers webhooks
# to 80/443/8080 only — see memory woo-webhooks-local-delivery).
R=/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec
C=/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626
DB=${DB:-woo_live_test}
cd $C
PYTHONPATH=odoo-19.0.post20260626 exec ./venv/bin/python -m odoo -c odoo.conf -d $DB --db-filter="^$DB\$" \
  --db_port=5433 --addons-path=$R/addons19,$C/odoo-19.0.post20260626/odoo/addons --data-dir=$R/data19 \
  --http-port=8080 --gevent-port=8081 --max-cron-threads=2 --logfile=$R/odoo19.log $EXTRA
