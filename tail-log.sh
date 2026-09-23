#!/usr/bin/env bash
# Follow (tail -f) the log of an Odoo instance.
# Usage:  ./tail-log.sh <tag>      e.g.  ./tail-log.sh 19ce
#         ./tail-log.sh all        follow ALL logs at once
# Tags: 17ce 17ee 18ce 18ee 19ce 19ee 19.5ce 19.5ee 20ce 20ee
base=/home/odoo-dbsl/Downloads/odoo
declare -A LOG=(
  [17ce]="$base/odoo_17.0.20260626/odoo-server.log"
  [17ee]="$base/odoo_17.0+e.20260626/odoo-server.log"
  [18ce]="$base/odoo_18.0.20260626/odoo-server.log"
  [18ee]="$base/odoo_18.0+e.20260626/odoo-server.log"
  [19ce]="$base/odoo_19.0.20260626/odoo-server.log"
  [19ee]="$base/odoo_19.0+e.20260626/odoo-server.log"
  [19.5ce]="$base/odoo_19.5.20260831/odoo-server.log"
  [19.5ee]="$base/odoo_19.5+e.20260831/odoo-server.log"
  [20ce]="$base/odoo_20.0.20260920/odoo-server.log"
  [20ee]="$base/odoo_20.0+e.20260920/odoo-server.log"
)

if [ "${1:-}" = "all" ]; then
    # prefix each line with the file name so versions are distinguishable
    tail -n 20 -F "${LOG[@]}"
    exit 0
fi

f="${LOG[${1:-_none_}]:-}"
if [ -z "$f" ]; then
    echo "Usage: $0 <tag|all>   tags: ${!LOG[*]}"
    exit 1
fi
echo "Following $f  (Ctrl+C to stop)"
tail -n 50 -F "$f"
