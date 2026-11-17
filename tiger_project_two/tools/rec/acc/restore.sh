#!/bin/bash
# reset the tutorial DB to its seeded snapshot and serve it on 8188
DB=${1:-tiger2_acc}; SNAP=${DB}_snap
B=/usr/lib/postgresql/18/bin; cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
PID=$(ss -ltnp | grep ':8188 ' | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2); [ -n "$PID" ] && kill $PID && sleep 3
$B/dropdb -h /tmp -p 5433 -U odoo --if-exists ${DB} && $B/createdb -h /tmp -p 5433 -U odoo -T ${SNAP} ${DB}
rm -rf ../data-dir/filestore/${DB} && cp -r ../data-dir/filestore/${SNAP} ../data-dir/filestore/${DB}
setsid nohup ../venv/bin/python -m odoo -c ../odoo.conf -d ${DB} --db_port=5433 --db-filter="^${DB}\$" \
  --addons-path=$HOME/kb_addons_tiger,./odoo/addons --http-port=8188 --logfile=/tmp/tiger2_acc_server.log >/dev/null 2>&1 < /dev/null &
for i in $(seq 60); do curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8188/web/login | grep -q 200 && break; sleep 2; done
echo restored
