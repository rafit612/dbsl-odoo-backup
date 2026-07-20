#!/usr/bin/env bash
# Odoo Companion (GNOME Shell) — local install helper.
set -euo pipefail

UUID="odoo-companion@dotbdsolutions.com"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST_DIR="$HOME/.local/share/gnome-shell/extensions/$UUID"

# Check for the GI typelibs this extension needs (Soup for HTTP, Secret for
# keyring storage). A GNOME Shell extension cannot install system packages
# itself — it runs unprivileged inside the gnome-shell process with no
# shell/root access — so this is done here, in the installer you're running
# yourself, with your own sudo rights, never silently.
MISSING_PKGS=()
gjs -c "imports.gi.Soup" 2>/dev/null || MISSING_PKGS+=("gir1.2-soup-3.0")
gjs -c "imports.gi.Secret" 2>/dev/null || MISSING_PKGS+=("gir1.2-secret-1")

if [ ${#MISSING_PKGS[@]} -gt 0 ] && command -v apt-get >/dev/null 2>&1; then
  echo "Missing required packages: ${MISSING_PKGS[*]}"
  read -r -p "Install them now with 'sudo apt install ${MISSING_PKGS[*]}'? [y/N] " REPLY
  if [[ "$REPLY" =~ ^[Yy]$ ]]; then
    sudo apt install "${MISSING_PKGS[@]}"
  else
    echo "Skipping. The extension will fail to load until these are installed."
  fi
elif [ ${#MISSING_PKGS[@]} -gt 0 ]; then
  echo "Missing required packages: ${MISSING_PKGS[*]} — install these via your distro's package manager before enabling the extension."
fi

echo "Installing to $DEST_DIR ..."
mkdir -p "$DEST_DIR"
cp -r "$SRC_DIR"/{extension.js,prefs.js,odooApi.js,secrets.js,metadata.json,schemas} "$DEST_DIR/"

if [ -f "$SRC_DIR/stylesheet.css" ]; then
  cp "$SRC_DIR/stylesheet.css" "$DEST_DIR/"
fi

echo "Compiling GSettings schema ..."
glib-compile-schemas "$DEST_DIR/schemas"

echo
echo "Done. Next steps:"
echo "  1. On X11: press Alt+F2, type 'r', press Enter to restart GNOME Shell."
echo "     On Wayland: log out and log back in instead (Shell can't restart in-place)."
echo "  2. Enable it: gnome-extensions enable $UUID"
echo "     (or open the 'Extensions' app and toggle 'Odoo Companion' on)."
echo "  3. Click the new top-bar icon -> Settings, enter your Odoo URL/database/"
echo "     username/password or API key, click 'Test login', then 'Save'."
