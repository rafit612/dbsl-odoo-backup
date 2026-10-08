#!/bin/sh
# Prints the Asterisk configuration Odoo generates (pjsip or extensions).
# Called by Asterisk through "#exec" in pjsip.conf / extensions.conf.
# The link comes from Odoo: Phone > Configuration > PBX Providers > Asterisk
# Link > Configuration Link. Put it on the single line of odoo-link.conf.
# If Odoo cannot be reached, the last good copy is used, so a reload while
# Odoo restarts does not wipe the extensions.
DIR=$(dirname "$0")
KIND=$1
LINK=$(head -n1 "$DIR/odoo-link.conf" 2>/dev/null)
CACHE="$DIR/odoo-$KIND.cache"
URL=$(printf '%s' "$LINK" | sed "s#/pjsip?#/$KIND?#")
if [ -n "$LINK" ] && curl -sf --max-time 5 "$URL" -o "$CACHE.new"; then
  mv "$CACHE.new" "$CACHE"
fi
rm -f "$CACHE.new"
cat "$CACHE" 2>/dev/null
