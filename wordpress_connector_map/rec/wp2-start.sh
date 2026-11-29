#!/bin/bash
# Second WooCommerce shop (Green Leaf Store, company 2) on :8091, same MariaDB.
. /home/odoo-dbsl/Downloads/odoo/wp-env.sh
W2=/home/odoo-dbsl/Downloads/odoo/wordpress2
pid=$(ss -ltnp 2>/dev/null | awk '/:8091 /{print $NF}' | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2)
[ -n "$pid" ] && { echo "already running ($pid)"; exit 0; }
cd $W2 && PHP_CLI_SERVER_WORKERS=4 nohup php -S 127.0.0.1:8091 -t $W2 $WP_DATA/router.php >> $WP_LOGS/php-server2.log 2>&1 &
sleep 2; curl -s -o /dev/null -w "Green Leaf Store: %{http_code}\n" http://localhost:8091/
