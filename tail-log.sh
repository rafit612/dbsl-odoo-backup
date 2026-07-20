#!/usr/bin/env bash
# Follow (tail -f) the log of an Odoo instance.
# Usage:  ./tail-log.sh <tag>      e.g.  ./tail-log.sh 19ce
#         ./tail-log.sh all        follow ALL six logs at once
# Tags: 17ce 17ee 18ce 18ee 19ce 19ee
base=/home/odoo-dbsl/Downloads/odoo
declare -A LOG=(
  [17ce]="$base/odoo_17.0.20260626/odoo-server.log"
  [17ee]="$base/odoo_17.0+e.20260626/odoo-server.log"
  [18ce]="$base/odoo_18.0.20260626/odoo-server.log"
  [18ee]="$base/odoo_18.0+e.20260626/odoo-server.log"
  [19ce]="$base/odoo_19.0.20260626/odoo-server.log"
  [19ee]="$base/odoo_19.0+e.20260626/odoo-server.log"
)

if [ "$1" = "all" ]; then
    # prefix each line with the file name so versions are distinguishable
    tail -n 20 -F "${LOG[@]}"
    exit 0
fi

f="${LOG[$1]}"
if [ -z "$f" ]; then
    echo "Usage: $0 <tag|all>   tags: ${!LOG[*]}"
    exit 1
fi
echo "Following $f  (Ctrl+C to stop)"
tail -n 50 -F "$f"
