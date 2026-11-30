#!/bin/bash
# Save (snapshot.sh save) or restore (snapshot.sh restore) BOTH sides of the
# live test: Odoo db woo_live_test + filestore, and the WordPress MariaDB.
# Odoo must be stopped for restore (dropdb needs no open connections).
set -e
R=/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec
. /home/odoo-dbsl/Downloads/odoo/wp-env.sh
PG=/usr/lib/postgresql/18/bin; PGA="-h /tmp -p 5433 -U odoo"
TAG=${TAG:-snap}
DB=woo_live_test; SNAP=${DB}_${TAG}
MY="--socket=$MYSQL_SOCKET -u $DB_USER -p$DB_PASS"
case "$1" in
  save)
    $PG/dropdb $PGA --if-exists $SNAP
    $PG/createdb $PGA -T $DB $SNAP
    rm -rf $R/${TAG}_filestore && cp -a $R/data19/filestore/$DB $R/${TAG}_filestore
    mariadb-dump $MY --single-transaction $DB_NAME > $R/${TAG}_wordpress.sql
    # second shop (multi-company), when it exists
    mariadb $MY -e "use wordpress2" 2>/dev/null && mariadb-dump $MY --single-transaction wordpress2 > $R/${TAG}_wordpress2.sql || true
    echo "saved: $SNAP, filestore, $(du -h $R/${TAG}_wordpress.sql | cut -f1) wordpress dump" ;;
  restore)
    $R/odoo-down.sh || true; sleep 2
    $PG/dropdb $PGA --if-exists $DB
    $PG/createdb $PGA -T $SNAP $DB
    rm -rf $R/data19/filestore/$DB && cp -a $R/${TAG}_filestore $R/data19/filestore/$DB
    mariadb $MY $DB_NAME < $R/${TAG}_wordpress.sql
    [ -f $R/${TAG}_wordpress2.sql ] && mariadb $MY wordpress2 < $R/${TAG}_wordpress2.sql || true
    DB=$DB $R/odoo-update.sh   # old snapshots still carry dotbd_ecommerce_* module names
    echo "restored both sides (start Odoo again with odoo-up.sh)" ;;
  *) echo "usage: $0 save|restore"; exit 1 ;;
esac
