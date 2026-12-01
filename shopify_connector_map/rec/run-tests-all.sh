#!/bin/bash
# Odoo 18: install the WordPress + Shopify connector modules (and the hub) in a throw-away
# database and run their tests.   Usage: run-tests18.sh [module,...]   (log: /tmp/connector_tests_$V.log)
V=${V:-18}; C=$(ls -d /home/odoo-dbsl/Downloads/odoo/odoo_${V}.0.2026*/ | head -1); C=${C%/}; SRC=$(cd $C; ls -d odoo-${V}.0.post* | head -1)
ADD=/tmp/connector_addons$V; rm -rf $ADD; mkdir -p $ADD
for m in $C/custom_addons/dotbd_wordpress_* $C/custom_addons/dotbd_shopify_* $C/custom_addons/dotbd_ecommerce_hub; do ln -s $m $ADD/; done
MODS=${1:-$(ls $ADD | paste -sd,)}
TAGS=$(echo $MODS | tr ',' '\n' | sed 's/^/\//' | paste -sd,)
DB=connector_test_$V; LOG=/tmp/connector_tests_$V.log; rm -f $LOG
cd "$C"
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --if-exists $DB 2>/dev/null
PYTHONPATH=$SRC timeout 3000 ./venv/bin/python -m odoo -c odoo.conf -d $DB --db-filter="^$DB\$" --db_port=5433 \
  --addons-path=$ADD,$C/$SRC/odoo/addons$([ -d $C/$SRC/addons/sale ] && echo ,$C/$SRC/addons) --data-dir=/tmp/connector_data$V --http-port=$((8390+V)) --gevent-port=$((8360+V)) \
  --max-cron-threads=0 --logfile=$LOG -i $MODS --test-enable --test-tags $TAGS --stop-after-init
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --if-exists $DB
grep -E 'odoo.tests.result' $LOG | tail -1
grep -E 'FAIL:|ERROR: Test|ParseError|ERROR .*(odoo.modules|odoo.tools.convert|odoo.registry)' $LOG | head -20
