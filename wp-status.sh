#!/usr/bin/env bash
# Show the state of the local WordPress stack.
set -uo pipefail
BASE=/home/odoo-dbsl/Downloads/odoo
. "$BASE/wp-env.sh"

if mysql_is_running; then
  echo "MariaDB:   RUNNING (pid $(cat "$MYSQL_PID")) on 127.0.0.1:$MYSQL_PORT"
else
  echo "MariaDB:   STOPPED"
fi

if php_is_running; then
  echo "WordPress: RUNNING (pid $(cat "$PHP_PID")) at $WP_URL"
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$WP_URL" 2>/dev/null)
  echo "           HTTP $code"
else
  echo "WordPress: STOPPED"
fi

if [ -f "$WP_DIR/wp-config.php" ]; then
  echo "Install:   wp-config.php present  ($WP_DIR)"
  if mysql_is_running && [ -x "${PHP_BIN:-/nonexistent}" ]; then
    wp_cli core version 2>/dev/null | sed 's/^/           WordPress /'
    wp_cli plugin list --field=name --status=active 2>/dev/null | sed 's/^/           active: /'
  fi
else
  echo "Install:   NOT bootstrapped — run ./wp-bootstrap.sh"
fi
[ -f "$WC_KEYS_FILE" ] && { echo "REST keys: $WC_KEYS_FILE"; sed 's/^/           /' "$WC_KEYS_FILE"; }
