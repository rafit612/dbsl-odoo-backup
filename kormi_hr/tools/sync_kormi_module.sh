#!/usr/bin/env bash
# The ZKTeco / Hikvision suites depend on dotbd_kormi_hr, so each Odoo
# version's custom_addons carries a real copy next to them (the Apps Store
# only bundles dependencies from the same repository branch). The source of
# truth is kormi_hr/addons/dotbd_kormi_hr — run this after changing it.
#   bash kormi_hr/tools/sync_kormi_module.sh           # copy
#   bash kormi_hr/tools/sync_kormi_module.sh --check   # only compare
set -euo pipefail
cd "$(dirname "$0")/../.."
SRC=kormi_hr/addons/dotbd_kormi_hr/
ROOTS="odoo_18.0.20260626 odoo_18.0+e.20260626 odoo_19.0.20260626 odoo_19.0+e.20260626 odoo_19.5.20260831"
status=0
for root in $ROOTS; do
  dst="$root/custom_addons/dotbd_kormi_hr/"
  [ -d "$root/custom_addons" ] || continue
  if [ "${1:-}" = "--check" ]; then
    if diff -rq --exclude __pycache__ "$SRC" "$dst" >/dev/null; then echo "same:    $dst"; else echo "DIFFERS: $dst"; status=1; fi
  else
    rsync -a --delete --exclude '__pycache__' --exclude '*.pyc' "$SRC" "$dst"
    echo "synced:  $dst"
  fi
done
exit $status
