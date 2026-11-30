#!/bin/bash
# Install all six WordPress Connector modules in a throw-away database and run
# their tests. Usage: run-tests.sh 19|19e|20   (log: /tmp/wpconn_tests_<v>.log)
V=${1:-19}
R=/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec
MODS=dotbd_wordpress_connector,dotbd_wordpress_stock,dotbd_wordpress_account,dotbd_wordpress_loyalty,dotbd_wordpress_delivery,dotbd_wordpress_mrp
TAGS=$(echo $MODS | sed 's/dotbd/\/dotbd/g')
EXTRA=
if [ "$V" = 19 ]; then C=/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626; SRC=odoo-19.0.post20260626; PORT=8277; A=19
elif [ "$V" = 19e ]; then   # Enterprise: same modules, with Enterprise accounting installed too
  C="/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626"; SRC=odoo-19.0+e.20260626; PORT=8297; A=19; EXTRA=,accountant
else C=/home/odoo-dbsl/Downloads/odoo/odoo_20.0.20260920; SRC=odoo-20.0.post20260920; PORT=8287; A=20; fi
AP=$R/addons$A,$C/$SRC/odoo/addons; [ -d $C/$SRC/addons/sale ] && AP=$AP,$C/$SRC/addons
DB=wpconn_test_$V; LOG=/tmp/wpconn_tests_$V.log; rm -f $LOG
cd "$C"
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --if-exists $DB
PYTHONPATH=$SRC timeout 2400 ./venv/bin/python -m odoo -c odoo.conf -d $DB --db-filter="^$DB\$" --db_port=5433 \
  --addons-path=$AP --data-dir=/tmp/wpconn_data$V --http-port=$PORT --gevent-port=$((PORT+1)) --max-cron-threads=0 \
  --logfile=$LOG -i $MODS$EXTRA --test-enable --test-tags $TAGS --stop-after-init
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --if-exists $DB
grep -E 'odoo.tests.result' $LOG | tail -1
grep -E 'FAIL:|ERROR: Test|ParseError|ERROR .*(odoo.modules|odoo.tools.convert)' $LOG | head -20
