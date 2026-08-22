#!/usr/bin/env bash
# Start the local WordPress stack: MariaDB (own datadir) + PHP built-in server.
# No sudo. Run ./wp-bootstrap.sh once first.
set -uo pipefail
BASE=/home/odoo-dbsl/Downloads/odoo
. "$BASE/wp-env.sh"

mkdir -p "$WP_RUN" "$WP_LOGS"

if [ ! -x "${PHP_BIN:-/nonexistent}" ]; then
  echo ">>> PHP is not installed. Run: ./wp-bootstrap.sh" >&2
  exit 1
fi
if [ ! -d "$MYSQL_DATADIR/mysql" ]; then
  echo ">>> MariaDB datadir is not initialised. Run: ./wp-bootstrap.sh" >&2
  exit 1
fi

# ---- MariaDB ----
mysql_start || exit 1

# ---- PHP web server ----
if php_is_running; then
  echo "WordPress: already running (pid $(cat "$PHP_PID")) at $WP_URL"
  exit 0
fi

if ss -ltnH "sport = :$WP_PORT" 2>/dev/null | grep -q .; then
  echo ">>> Port $WP_PORT is already in use by another process. Change WP_PORT in wp-env.sh." >&2
  exit 1
fi

cd "$WP_DIR" || exit 1
PHP_CLI_SERVER_WORKERS="$PHP_WORKERS" nohup "$PHP_BIN" \
  -d display_errors=1 \
  -d error_reporting=E_ALL \
  -d memory_limit=512M \
  -d upload_max_filesize=64M \
  -d post_max_size=64M \
  -d max_execution_time=0 \
  -S "$WP_HOST:$WP_PORT" \
  -t "$WP_DIR" \
  "$WP_DATA/router.php" >>"$PHP_LOG" 2>&1 &
echo $! > "$PHP_PID"
sleep 1

if php_is_running; then
  echo "WordPress: started (pid $(cat "$PHP_PID")) at $WP_URL"
  echo "           admin  $WP_URL/wp-admin   login: $WP_ADMIN_USER / $WP_ADMIN_PASS"
  echo "           log    $PHP_LOG"
  [ -f "$WC_KEYS_FILE" ] && echo "           WooCommerce REST keys: $WC_KEYS_FILE"
else
  echo ">>> PHP server failed to start — see $PHP_LOG" >&2
  tail -n 20 "$PHP_LOG" >&2
  exit 1
fi
