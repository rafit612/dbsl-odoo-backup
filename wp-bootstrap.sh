#!/usr/bin/env bash
# One-time setup of the local WordPress + WooCommerce stack.
#
#   ./wp-bootstrap.sh            install packages if missing, then set everything up
#   ./wp-bootstrap.sh --reset    DESTROY the local WP database + wp-config.php and redo it
#   ./wp-bootstrap.sh --keys     only (re)generate WooCommerce REST keys for the connector
#
# This is the ONLY script that needs sudo, and only for `apt install`
# (PHP + MariaDB). Everything afterwards runs as your own user, exactly
# like pg-start.sh does for PostgreSQL.
set -uo pipefail
BASE=/home/odoo-dbsl/Downloads/odoo
. "$BASE/wp-env.sh"

RESET=0
KEYS_ONLY=0
for a in "$@"; do
  case "$a" in
    --reset) RESET=1 ;;
    --keys)  KEYS_ONLY=1 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "Unknown argument: $a" >&2; exit 1 ;;
  esac
done

say() { echo; echo "=== $* ==="; }

# ---------------------------------------------------------------- packages ---
APT_PKGS=(
  php-cli php-mysql php-xml php-curl php-gd php-mbstring
  php-zip php-intl php-bcmath php-soap
  mariadb-server mariadb-client
)

ensure_packages() {
  local missing=0
  command -v php >/dev/null 2>&1 || missing=1
  [ -x "$MYSQLD_BIN" ] || command -v mariadbd >/dev/null 2>&1 || missing=1
  if [ "$missing" -eq 0 ]; then
    echo "PHP $(php -r 'echo PHP_VERSION;') and MariaDB already installed."
  else
    say "Installing PHP + MariaDB (this is the only step that needs sudo)"
    echo "Packages: ${APT_PKGS[*]}"
    sudo apt-get update || return 1
    sudo apt-get install -y "${APT_PKGS[@]}" || return 1
  fi

  # We run our OWN mysqld (port 3307, own socket, own datadir) from
  # wp-start.sh, so the distro service on 3306 does not conflict — it only
  # costs RAM. Say so rather than demanding sudo for something optional.
  if systemctl is-active --quiet mariadb 2>/dev/null; then
    echo ">>> Note: the system-wide mariadb service is running on 3306."
    echo "    This stack is independent (port $MYSQL_PORT, socket $MYSQL_SOCKET),"
    echo "    so nothing will clash. To reclaim its RAM:  sudo systemctl disable --now mariadb"
  fi

  # Re-resolve binaries now that packages exist.
  PHP_BIN="$(command -v php)"
  MYSQLD_BIN="$(command -v mariadbd || command -v mysqld || echo /usr/sbin/mariadbd)"
  MYSQL_CLI="$(command -v mariadb || command -v mysql)"
  MYSQLADMIN_BIN="$(command -v mariadb-admin || command -v mysqladmin)"
  MYSQL_INSTALL_DB="$(command -v mariadb-install-db || command -v mysql_install_db)"

  for b in "$PHP_BIN" "$MYSQLD_BIN" "$MYSQL_CLI" "$MYSQL_INSTALL_DB"; do
    if [ -z "$b" ] || [ ! -x "$b" ]; then
      echo ">>> Required binary missing after install: '$b'" >&2
      return 1
    fi
  done

  for ext in mysqli curl gd mbstring xml zip intl bcmath; do
    "$PHP_BIN" -m | grep -qix "$ext" || echo ">>> WARNING: PHP extension '$ext' not loaded (WooCommerce may complain)."
  done
  return 0
}

# ------------------------------------------------------------- source files ---
ensure_sources() {
  mkdir -p "$WP_BIN" "$WP_RUN" "$WP_LOGS" "$SHOPIFY_DIR"

  if [ ! -f "$WP_DIR/wp-load.php" ]; then
    say "Downloading WordPress core"
    mkdir -p "$WP_DIR"
    curl -sSL -o "$WP_BIN/wordpress-latest.tar.gz" https://wordpress.org/latest.tar.gz || return 1
    tar -xzf "$WP_BIN/wordpress-latest.tar.gz" -C "$WP_BIN"
    cp -a "$WP_BIN/wordpress/." "$WP_DIR/"
    rm -rf "$WP_BIN/wordpress"
  fi
  echo "WordPress core: $(grep -oP "wp_version = '\K[^']+" "$WP_DIR/wp-includes/version.php")"

  if [ ! -f "$WP_DIR/wp-content/plugins/woocommerce/woocommerce.php" ]; then
    say "Downloading WooCommerce"
    local link
    link=$(curl -sS "https://api.wordpress.org/plugins/info/1.0/woocommerce.json" \
      | "$PHP_BIN" -r 'echo json_decode(stream_get_contents(STDIN), true)["download_link"];')
    curl -sSL -o "$WP_BIN/woocommerce.zip" "$link" || return 1
    unzip -q -o "$WP_BIN/woocommerce.zip" -d "$WP_DIR/wp-content/plugins"
  fi
  echo "WooCommerce:    $(grep -m1 -oP '^\s*\*\s*Version:\s*\K.*' "$WP_DIR/wp-content/plugins/woocommerce/woocommerce.php")"

  if [ ! -f "$WP_BIN/wp-cli.phar" ]; then
    say "Downloading wp-cli"
    curl -sSL -o "$WP_BIN/wp-cli.phar" \
      https://raw.githubusercontent.com/wp-cli/builds/gh-pages/phar/wp-cli.phar || return 1
    chmod +x "$WP_BIN/wp-cli.phar"
  fi
  echo "wp-cli:         $(wp_cli --version 2>/dev/null | head -1)"
  return 0
}

# ---------------------------------------------------------------- database ---
init_datadir() {
  if [ -d "$MYSQL_DATADIR/mysql" ] && [ "$RESET" -eq 0 ]; then
    echo "MariaDB datadir already initialised: $MYSQL_DATADIR"
    return 0
  fi
  if [ "$RESET" -eq 1 ] && [ -d "$MYSQL_DATADIR/mysql" ]; then
    say "RESET: destroying the local WordPress database"
    read -rp "Delete $MYSQL_DATADIR and $WP_DIR/wp-config.php? [y/N] " ans
    [ "${ans,,}" = "y" ] || { echo "Aborted."; exit 1; }
    "$BASE/wp-stop.sh" >/dev/null 2>&1
    rm -rf "$MYSQL_DATADIR" "$WP_DIR/wp-config.php" "$WC_KEYS_FILE"
  fi

  say "Initialising MariaDB datadir"
  mkdir -p "$MYSQL_DATADIR"
  "$MYSQL_INSTALL_DB" \
    --datadir="$MYSQL_DATADIR" \
    --auth-root-authentication-method=normal \
    --skip-test-db >"$WP_LOGS/mariadb-install-db.log" 2>&1 || {
      echo ">>> mariadb-install-db failed — see $WP_LOGS/mariadb-install-db.log" >&2
      tail -n 20 "$WP_LOGS/mariadb-install-db.log" >&2
      return 1
    }
  echo "Datadir ready: $MYSQL_DATADIR"
}

create_db() {
  say "Creating database '$DB_NAME' and user '$DB_USER'"
  mysql_root <<SQL
CREATE DATABASE IF NOT EXISTS \`$DB_NAME\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '$DB_USER'@'localhost' IDENTIFIED BY '$DB_PASS';
CREATE USER IF NOT EXISTS '$DB_USER'@'127.0.0.1' IDENTIFIED BY '$DB_PASS';
GRANT ALL PRIVILEGES ON \`$DB_NAME\`.* TO '$DB_USER'@'localhost';
GRANT ALL PRIVILEGES ON \`$DB_NAME\`.* TO '$DB_USER'@'127.0.0.1';
FLUSH PRIVILEGES;
SQL
}

# --------------------------------------------------------------- wordpress ---
install_wordpress() {
  if [ ! -f "$WP_DIR/wp-config.php" ]; then
    say "Writing wp-config.php"
    wp_cli config create \
      --dbname="$DB_NAME" --dbuser="$DB_USER" --dbpass="$DB_PASS" \
      --dbhost="127.0.0.1:$MYSQL_PORT" --dbcharset=utf8mb4 --force \
      --extra-php <<PHPEOF || return 1
define( 'WP_DEBUG', true );
define( 'WP_DEBUG_LOG', true );
define( 'WP_DEBUG_DISPLAY', false );
define( 'WP_HOME', '$WP_URL' );
define( 'WP_SITEURL', '$WP_URL' );
define( 'DISABLE_WP_CRON', false );
/* Local dev over plain HTTP: WooCommerce refuses to issue REST keys
   without this, and the Odoo connector talks to it over localhost. */
define( 'WP_ENVIRONMENT_TYPE', 'local' );
PHPEOF
  else
    echo "wp-config.php already present."
  fi

  if wp_cli core is-installed >/dev/null 2>&1; then
    echo "WordPress already installed."
  else
    say "Installing WordPress"
    wp_cli core install \
      --url="$WP_URL" --title="$WP_TITLE" \
      --admin_user="$WP_ADMIN_USER" --admin_password="$WP_ADMIN_PASS" \
      --admin_email="$WP_ADMIN_EMAIL" --skip-email || return 1
  fi

  wp_cli option update permalink_structure '/%postname%/' >/dev/null
  wp_cli rewrite flush --hard >/dev/null 2>&1
}

install_woocommerce() {
  say "Activating WooCommerce"
  wp_cli plugin activate woocommerce || return 1
  wp_cli plugin deactivate akismet hello >/dev/null 2>&1

  # Skip the onboarding wizard and give the store sane defaults so the
  # REST API returns usable data straight away.
  wp_cli option update woocommerce_store_address     "Dhaka"          >/dev/null
  wp_cli option update woocommerce_store_city        "Dhaka"          >/dev/null
  wp_cli option update woocommerce_default_country   "BD:BD-13"       >/dev/null
  wp_cli option update woocommerce_store_postcode    "1000"           >/dev/null
  wp_cli option update woocommerce_currency          "BDT"            >/dev/null
  wp_cli option update woocommerce_weight_unit       "kg"             >/dev/null
  wp_cli option update woocommerce_dimension_unit    "cm"             >/dev/null
  wp_cli option update woocommerce_calc_taxes        "yes"            >/dev/null
  wp_cli option update woocommerce_onboarding_profile \
    '{"skipped":true,"completed":true}' --format=json >/dev/null 2>&1
  wp_cli option update woocommerce_task_list_hidden  "yes"            >/dev/null 2>&1
  wp_cli option update woocommerce_allow_tracking    "no"             >/dev/null

  # Store pages (cart/checkout/my-account) + Cash-on-delivery so orders
  # can actually be created and pushed to Odoo.
  wp_cli wc tool run install_pages --user="$WP_ADMIN_USER" >/dev/null 2>&1
  echo "WooCommerce: $(wp_cli plugin get woocommerce --field=version)"
}

seed_demo_products() {
  local count
  count=$(wp_cli post list --post_type=product --format=count 2>/dev/null || echo 0)
  if [ "${count:-0}" -gt 0 ]; then
    echo "Demo products already present ($count)."
    return 0
  fi
  say "Creating demo products (something for the Odoo connector to sync)"
  wp_cli wc product create --user="$WP_ADMIN_USER" \
    --name="DotBD Test Mug" --type=simple --sku=DOTBD-MUG --regular_price=450 \
    --manage_stock=true --stock_quantity=100 --porcelain >/dev/null
  wp_cli wc product create --user="$WP_ADMIN_USER" \
    --name="DotBD Test T-Shirt" --type=simple --sku=DOTBD-TSHIRT --regular_price=1200 \
    --manage_stock=true --stock_quantity=50 --porcelain >/dev/null
  wp_cli wc product create --user="$WP_ADMIN_USER" \
    --name="DotBD Attendance Device" --type=simple --sku=DOTBD-ZK-01 --regular_price=18500 \
    --manage_stock=true --stock_quantity=10 --porcelain >/dev/null
  echo "3 demo products created."
}

# --------------------------------------------------------- connector creds ---
generate_keys() {
  say "Generating credentials for the Odoo 19 connector"

  # WooCommerce REST key pair (read_write) for user 'admin'.
  local out
  out=$(wp_cli eval-file "$WP_DATA/make-wc-key.php" 2>&1)
  if ! grep -q '^ck_' <<<"$out"; then
    echo ">>> Could not create the WooCommerce key:" >&2
    echo "$out" >&2
    return 1
  fi
  local ck cs
  ck=$(sed -n '1p' <<<"$out")
  cs=$(sed -n '2p' <<<"$out")

  # WordPress application password, for the core /wp-json/wp/v2 routes.
  local app_pass
  app_pass=$(wp_cli user application-password create "$WP_ADMIN_USER" odoo-connector --porcelain 2>/dev/null)

  umask 077
  cat > "$WC_KEYS_FILE" <<KEYS
# Credentials for the Odoo 19 connector -> local WordPress/WooCommerce
# Generated $(date '+%F %T') by wp-bootstrap.sh. Regenerate: ./wp-bootstrap.sh --keys
store_url            = $WP_URL
woocommerce_ck       = $ck
woocommerce_cs       = $cs
wp_admin_user        = $WP_ADMIN_USER
wp_application_pass  = ${app_pass:-<none>}
KEYS
  chmod 600 "$WC_KEYS_FILE"
  echo "Written to $WC_KEYS_FILE"
  sed 's/^/   /' "$WC_KEYS_FILE"
}

# ------------------------------------------------------------------- main ----
ensure_packages || exit 1
ensure_sources  || exit 1

if [ "$KEYS_ONLY" -eq 1 ]; then
  mysql_start || exit 1
  generate_keys || exit 1
  exit 0
fi

init_datadir || exit 1
mysql_start  || exit 1
create_db    || exit 1
install_wordpress   || exit 1
install_woocommerce || exit 1
seed_demo_products
generate_keys || exit 1

say "Done"
cat <<DONE
WordPress   $WP_URL           admin / $WP_ADMIN_PASS
WooCommerce $WP_URL/wp-admin/admin.php?page=wc-admin
REST base   $WP_URL/wp-json/wc/v3/
MariaDB     127.0.0.1:$MYSQL_PORT   db=$DB_NAME user=$DB_USER pass=$DB_PASS

Start it:   ./wp-start.sh        (also started automatically by ./run-odoo.sh)
Stop it:    ./wp-stop.sh
Status:     ./wp-status.sh
DONE
