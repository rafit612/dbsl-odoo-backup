#!/bin/bash
# Stand-in for the server cron a live WordPress shop runs: WooCommerce sends
# webhooks from its Action Scheduler queue, which otherwise only runs when
# someone visits the site. Production: * * * * * wp action-scheduler run
. /home/odoo-dbsl/Downloads/odoo/wp-env.sh
while true; do
  php -d error_reporting=0 $WP_BIN/wp-cli.phar --path=$WP_DIR action-scheduler run --quiet >/dev/null 2>&1
  sleep ${INTERVAL:-10}
done
