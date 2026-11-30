#!/bin/bash
# Serve an Odoo 20 database on :8080 against the same local shops (live test of
# the Odoo 20 modules). Stop the Odoo 19 server first (odoo-down.sh).
R=/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec
C=/home/odoo-dbsl/Downloads/odoo/odoo_20.0.20260920
SRC=odoo-20.0.post20260920
DB=${DB:-woo_live_test20}
cd $C
AP=$R/addons20,$C/$SRC/odoo/addons; [ -d $C/$SRC/addons/sale ] && AP=$AP,$C/$SRC/addons
PYTHONPATH=$SRC exec ./venv/bin/python -m odoo -c odoo.conf -d $DB --db-filter="^$DB\$" \
  --db_port=5433 --addons-path=$AP --data-dir=$R/data20 \
  --http-port=8080 --gevent-port=8081 --max-cron-threads=2 --logfile=$R/odoo20.log "$@"
