#!/bin/bash
# Fresh DB from tiger2_base, install dotbd_metal_trade; pass any argument to also run the test suite.
# A second argument limits the run to test classes: run_tests.sh tests TestClassA,TestClassB
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626 || exit 1
/usr/lib/postgresql/18/bin/pg_ctl -D /home/odoo-dbsl/Downloads/odoo/pgdata -l /home/odoo-dbsl/Downloads/odoo/pgdata/server.log -o "-p 5433 -k /tmp" start >/dev/null 2>&1
sleep 2
/usr/lib/postgresql/18/bin/psql -h /tmp -p 5433 -U odoo -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('tiger2_base','tiger2_test');" >/dev/null 2>&1
/usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --force --if-exists tiger2_test
/usr/lib/postgresql/18/bin/createdb -h /tmp -p 5433 -U odoo -T tiger2_base tiger2_test || exit 1
rm -rf ../data-dir/filestore/tiger2_test; cp -r ../data-dir/filestore/tiger2_base ../data-dir/filestore/tiger2_test 2>/dev/null
rm -f /tmp/t19.log
TAGS=/dotbd_metal_trade
[ -n "$2" ] && TAGS=$(echo "$2" | sed 's#\([^,]*\)#/dotbd_metal_trade:\1#g')
../venv/bin/python -m odoo -c ../odoo.conf -d tiger2_test --db_port=5433 --db-filter=tiger2_test \
  --addons-path=/home/odoo-dbsl/Downloads/odoo/tiger_project_two/addons,./odoo/addons -i dotbd_metal_trade \
  ${1:+--test-enable --test-tags $TAGS} --http-port=8181 --logfile=/tmp/t19.log --stop-after-init
echo "EXIT=$?"
grep -E "tests.stats|tests.result" /tmp/t19.log
echo "--- first errors:"
grep -nE "^[A-Za-z][A-Za-z.]*Error|ParseError|Element '|FAIL:|ERROR: Test" /tmp/t19.log | head -8
