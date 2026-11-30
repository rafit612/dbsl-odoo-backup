#!/bin/bash
# Reset the install demo: fresh Odoo db without the connector, WordPress without the plugin/key.
set -e
R=/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec
. /home/odoo-dbsl/Downloads/odoo/wp-env.sh
PG=/usr/lib/postgresql/18/bin; A="-h /tmp -p 5433 -U odoo"
$R/odoo-down.sh || true; sleep 2
$PG/dropdb $A --if-exists woo_install_demo
$PG/createdb $A -T woo_install_demo_snap woo_install_demo
$PG/psql $A -q -d woo_install_demo -f $R/rename_modules.sql >/dev/null   # old module names
rm -rf $R/data19/filestore/woo_install_demo && cp -a $R/predemo_filestore $R/data19/filestore/woo_install_demo
mariadb --socket=$MYSQL_SOCKET -u $DB_USER -p$DB_PASS $DB_NAME < $R/predemo_wordpress.sql
rm -rf /home/odoo-dbsl/Downloads/odoo/wordpress/wp-content/plugins/dbsl-odoo-connector
echo "demo reset"
