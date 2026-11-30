#!/bin/bash
# Install the Shopify connector modules in a throw-away database and run their tests.
# Usage: run-tests.sh 19|20   (log: /tmp/shopify_tests_<v>.log)
V=${1:-19}
R=/home/odoo-dbsl/Downloads/odoo/shopify_connector_map/rec
MODS=${MODS:-dotbd_shopify_connector}
TAGS=$(echo $MODS | sed 's/dotbd/\/dotbd/g')
if [ "$V" = 19 ]; then C=/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626; SRC=odoo-19.0.post20260626; PORT=8377; A=19
else C=/home/odoo-dbsl/Downloads/odoo/odoo_20.0.20260920; SRC=odoo-20.0.post20260920; PORT=8387; A=20; fi
AP=$R/addons$A,$C/$SRC/odoo/addons; [ -d $C/$SRC/addons/sale ] && AP=$AP,$C/$SRC/addons
DB=shopify_test_$V; LOG=/tmp/shopify_tests_$V.log; rm -f $LOG
cd "$C"
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --if-exists $DB
PYTHONPATH=$SRC timeout 2400 ./venv/bin/python -m odoo -c odoo.conf -d $DB --db-filter="^$DB\$" --db_port=5433 \
  --addons-path=$AP --data-dir=/tmp/shopify_data$V --http-port=$PORT --gevent-port=$((PORT+1)) --max-cron-threads=0 \
  --logfile=$LOG -i $MODS --test-enable --test-tags $TAGS --stop-after-init
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --if-exists $DB
grep -E 'odoo.tests.result' $LOG | tail -1
grep -E 'FAIL:|ERROR: Test|ParseError|ERROR .*(odoo.modules|odoo.tools.convert)' $LOG | head -20
