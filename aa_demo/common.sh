# Shared settings for the Advance Aggregate demo (Odoo 19 Community).
ODOO_SRC=/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/odoo-19.0.post20260626
PYTHON=/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/venv/bin/python
ADDONS=/home/odoo-dbsl/Downloads/odoo/client_advance_aggregate,$ODOO_SRC/odoo/addons
DEMO_DIR=/home/odoo-dbsl/Downloads/odoo/aa_demo
DB=aa_demo
PORT=8175
PG_BIN=/usr/lib/postgresql/18/bin
PG_ARGS="-h /tmp -p 5433 -U odoo"
ODOO_ARGS="--addons-path=$ADDONS --data-dir=$DEMO_DIR/filestore --db_host=/tmp --db_port=5433 --db_user=odoo -d $DB --db-filter=^$DB\$ --http-port=$PORT --http-interface=127.0.0.1"
