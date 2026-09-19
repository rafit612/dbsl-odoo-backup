#!/usr/bin/env bash
# Let mariadbd use this project's datadir.
#
# Ubuntu confines mariadbd with AppArmor (/etc/apparmor.d/mariadbd), which only
# permits /var/lib/mysql/**. Our instance keeps its data in wp-data/mysql, so
# without this override every write is refused with Errcode 13 "Permission
# denied" even though the files are owned by you.
#
# This is the one command in the stack that needs root. Run it once:
#     ./wp-apparmor-fix.sh
# then re-run ./wp-bootstrap.sh
set -euo pipefail
BASE=/home/odoo-dbsl/Downloads/odoo
. "$BASE/wp-env.sh"

PROFILE=/etc/apparmor.d/mariadbd
LOCAL=/etc/apparmor.d/local/mariadbd
MARKER="# --- dotbd local WooCommerce stack ---"

if [ ! -f "$PROFILE" ]; then
  echo "No AppArmor profile at $PROFILE — nothing to do."
  exit 0
fi

if ! grep -q "include if exists <local/mariadbd>" "$PROFILE"; then
  echo ">>> $PROFILE does not include <local/mariadbd>."
  echo ">>> Add these rules to $PROFILE by hand instead:"
  echo "      $MYSQL_DATADIR/ r,"
  echo "      $MYSQL_DATADIR/** rwk,"
  echo "      $WP_RUN/** rw,"
  exit 1
fi

if sudo grep -qF "$MARKER" "$LOCAL" 2>/dev/null; then
  echo "Override already present in $LOCAL."
else
  echo ">>> Appending the datadir rules to $LOCAL (needs sudo)..."
  sudo tee -a "$LOCAL" >/dev/null <<RULES

$MARKER
# Private MariaDB instance for the local WooCommerce dev shop.
$MYSQL_DATADIR/ r,
$MYSQL_DATADIR/** rwk,
$WP_RUN/ r,
$WP_RUN/** rw,
$WP_LOGS/** rw,
RULES
fi

echo ">>> Reloading the profile..."
sudo apparmor_parser -r "$PROFILE"
echo
echo "Done. Now run:  ./wp-bootstrap.sh"
