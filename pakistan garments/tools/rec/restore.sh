#!/bin/bash
# garment_t69d back to the seeded snapshot, served on 8179
P=$(ss -ltnp | grep ':8179 ' | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u); [ -n "$P" ] && kill $P; sleep 3
D=/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/data-dir/filestore
dropdb -h /tmp -p 5433 -U odoo garment_t69d && createdb -h /tmp -p 5433 -U odoo -T garment_t69snap garment_t69d || exit 1
rm -rf $D/garment_t69d && cp -r $D/garment_t69snap $D/garment_t69d
cd "/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626"
nohup ../venv/bin/python -m odoo -c ../odoo.conf -d garment_t69d --db_port=5433 --db-filter='^garment_t69d$' --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,./odoo/addons" --data-dir=../data-dir --logfile=/tmp/gp_rec_srv.log --http-port=8179 > /dev/null 2>&1 &
for i in $(seq 1 40); do curl -s -o /dev/null -w "%{http_code}" localhost:8179/web/login | grep -q 200 && break; sleep 2; done; echo restored
