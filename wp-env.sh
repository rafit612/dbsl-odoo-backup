#!/usr/bin/env bash
# Shared configuration for the local WordPress + WooCommerce stack.
# Sourced by wp-bootstrap.sh / wp-start.sh / wp-stop.sh / wp-status.sh
# and by run-odoo.sh when it starts WordPress alongside Odoo.
#
# Everything here runs as your normal user — no sudo at runtime.
# The one-time package install (PHP + MariaDB) is done by wp-bootstrap.sh.

BASE=/home/odoo-dbsl/Downloads/odoo

WP_DIR="$BASE/wordpress"            # web root (WordPress core + wp-content)
SHOPIFY_DIR="$BASE/shopify"         # Shopify dev workspace (mock/app config)
WP_DATA="$BASE/wp-data"             # runtime data — NOT web served
WP_BIN="$WP_DATA/bin"               # wp-cli.phar + downloaded archives
WP_RUN="$WP_DATA/run"               # pid files + mysql socket
WP_LOGS="$WP_DATA/logs"

# ---- PHP built-in web server ----
WP_HOST=127.0.0.1
WP_PORT=8090                        # http://localhost:8090   (80 is taken by nginx)
WP_URL="http://localhost:$WP_PORT"
PHP_WORKERS=8                       # php -S is 1 request at a time without this

# ---- MariaDB instance owned by this project ----
MYSQL_DATADIR="$WP_DATA/mysql"
MYSQL_PORT=3307                     # not 3306, so a system MySQL never clashes
MYSQL_SOCKET="$WP_RUN/mysqld.sock"
MYSQL_PID="$WP_RUN/mysqld.pid"
MYSQL_LOG="$WP_LOGS/mysqld.log"

# ---- WordPress database + admin ----
DB_NAME=wordpress
DB_USER=wordpress
DB_PASS=wordpress
WP_ADMIN_USER=admin
WP_ADMIN_PASS=admin
WP_ADMIN_EMAIL=admin@localhost.test
WP_TITLE="DotBD Local WooCommerce"

# ---- WooCommerce REST keys generated for the Odoo connector ----
WC_KEYS_FILE="$WP_DATA/woocommerce-api-keys.txt"

PHP_PID="$WP_RUN/php-server.pid"
PHP_LOG="$WP_LOGS/php-server.log"

# Binaries (resolved lazily; bootstrap installs them if missing)
PHP_BIN="${PHP_BIN:-$(command -v php || true)}"
MYSQLD_BIN="${MYSQLD_BIN:-$(command -v mariadbd || command -v mysqld || echo /usr/sbin/mariadbd)}"
MYSQL_CLI="${MYSQL_CLI:-$(command -v mariadb || command -v mysql || true)}"
MYSQLADMIN_BIN="${MYSQLADMIN_BIN:-$(command -v mariadb-admin || command -v mysqladmin || true)}"
MYSQL_INSTALL_DB="${MYSQL_INSTALL_DB:-$(command -v mariadb-install-db || command -v mysql_install_db || true)}"

# wp-cli wrapper: always runs against $WP_DIR as the current user
wp_cli() {
  "$PHP_BIN" "$WP_BIN/wp-cli.phar" --path="$WP_DIR" --allow-root "$@"
}

mysql_is_running() {
  [ -S "$MYSQL_SOCKET" ] && [ -f "$MYSQL_PID" ] && kill -0 "$(cat "$MYSQL_PID" 2>/dev/null)" 2>/dev/null
}

php_is_running() {
  [ -f "$PHP_PID" ] && kill -0 "$(cat "$PHP_PID" 2>/dev/null)" 2>/dev/null
}

wp_is_installed() {
  [ -f "$WP_DIR/wp-config.php" ] && [ -d "$MYSQL_DATADIR/mysql" ]
}

# Start only MariaDB (bootstrap and wp-start.sh both use this).
mysql_start() {
  mkdir -p "$WP_RUN" "$WP_LOGS"
  if mysql_is_running; then
    echo "MariaDB: already running (pid $(cat "$MYSQL_PID")) on 127.0.0.1:$MYSQL_PORT"
    return 0
  fi
  rm -f "$MYSQL_PID" "$MYSQL_SOCKET"
  nohup "$MYSQLD_BIN" \
    --datadir="$MYSQL_DATADIR" \
    --socket="$MYSQL_SOCKET" \
    --pid-file="$MYSQL_PID" \
    --port="$MYSQL_PORT" \
    --bind-address=127.0.0.1 \
    --log-error="$MYSQL_LOG" \
    >>"$MYSQL_LOG" 2>&1 &
  local i
  for i in $(seq 1 60); do
    mysql_is_running && break
    sleep 0.5
  done
  if mysql_is_running; then
    echo "MariaDB: started (pid $(cat "$MYSQL_PID")) on 127.0.0.1:$MYSQL_PORT  socket=$MYSQL_SOCKET"
    return 0
  fi
  echo ">>> MariaDB failed to start — see $MYSQL_LOG" >&2
  tail -n 20 "$MYSQL_LOG" >&2
  return 1
}

# mysql client against our own instance, as root (no password, local socket only).
mysql_root() {
  "$MYSQL_CLI" --socket="$MYSQL_SOCKET" -u root "$@"
}
