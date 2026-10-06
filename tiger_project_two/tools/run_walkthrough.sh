#!/bin/bash
# Rebuild a walkthrough database (default tiger2_walk) from tiger2_base and replay HOW_TO_USE through tools/walkthrough.py.
# The demo server shows tiger2_walk and this DROPS it: run WALK_DB=tiger2_walkcheck tools/run_walkthrough.sh to keep what you typed there.
WALK_DB=${WALK_DB:-tiger2_walk}
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626 || exit 1
/usr/lib/postgresql/18/bin/psql -h /tmp -p 5433 -U odoo -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('tiger2_base','$WALK_DB');" >/dev/null 2>&1
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --force --if-exists $WALK_DB
/usr/lib/postgresql/18/bin/createdb -h /tmp -p 5433 -U odoo -T tiger2_base $WALK_DB || exit 1
rm -rf ../data-dir/filestore/$WALK_DB; cp -r ../data-dir/filestore/tiger2_base ../data-dir/filestore/$WALK_DB 2>/dev/null
../venv/bin/python -m odoo -c ../odoo.conf -d $WALK_DB --db_port=5433 --db-filter=$WALK_DB \
  --addons-path=/home/odoo-dbsl/Downloads/odoo/tiger_project_two/addons,./odoo/addons -i dotbd_metal_trade \
  --http-port=8184 --logfile=/tmp/walk_inst.log --stop-after-init || exit 1
../venv/bin/python -m odoo shell -c ../odoo.conf -d $WALK_DB --db_port=5433 \
  --addons-path=/home/odoo-dbsl/Downloads/odoo/tiger_project_two/addons,./odoo/addons --no-http \
  --logfile=/tmp/walk_run.log < /home/odoo-dbsl/Downloads/odoo/tiger_project_two/tools/walkthrough.py \
  > /home/odoo-dbsl/Downloads/odoo/tiger_project_two/tools/walkthrough_last_run.txt 2>&1
echo "EXIT=$?"; tail -2 /home/odoo-dbsl/Downloads/odoo/tiger_project_two/tools/walkthrough_last_run.txt
