#!/bin/bash
# Server-cron stand-in for the second shop (see wp-jobs.sh).
. /home/odoo-dbsl/Downloads/odoo/wp-env.sh
while true; do
  php -d error_reporting=0 $WP_BIN/wp-cli.phar --path=/home/odoo-dbsl/Downloads/odoo/wordpress2 action-scheduler run --quiet >/dev/null 2>&1
  sleep ${INTERVAL:-10}
done
