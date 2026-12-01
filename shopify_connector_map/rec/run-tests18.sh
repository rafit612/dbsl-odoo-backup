#!/bin/bash
# Odoo 18: install the WordPress + Shopify connector modules (and the hub) in a throw-away
# database and run their tests.   Usage: run-tests18.sh [module,...]   (log: /tmp/connector_tests_18.log)
C=/home/odoo-dbsl/Downloads/odoo/odoo_18.0.20260626; SRC=odoo-18.0.post20260626
ADD=/tmp/connector_addons18; rm -rf $ADD; mkdir -p $ADD
for m in $C/custom_addons/dotbd_wordpress_* $C/custom_addons/dotbd_shopify_* $C/custom_addons/dotbd_ecommerce_hub; do ln -s $m $ADD/; done
MODS=${1:-$(ls $ADD | paste -sd,)}
TAGS=$(echo $MODS | tr ',' '\n' | sed 's/^/\//' | paste -sd,)
DB=connector_test_18; LOG=/tmp/connector_tests_18.log; rm -f $LOG
cd "$C"
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --if-exists $DB 2>/dev/null
PYTHONPATH=$SRC timeout 3000 ./venv/bin/python -m odoo -c odoo.conf -d $DB --db-filter="^$DB\$" --db_port=5433 \
  --addons-path=$ADD,$C/$SRC/odoo/addons --data-dir=/tmp/connector_data18 --http-port=8397 --gevent-port=8398 \
  --max-cron-threads=0 --logfile=$LOG -i $MODS --test-enable --test-tags $TAGS --stop-after-init
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --if-exists $DB
grep -E 'odoo.tests.result' $LOG | tail -1
grep -E 'FAIL:|ERROR: Test|ParseError|ERROR .*(odoo.modules|odoo.tools.convert|odoo.registry)' $LOG | head -20
