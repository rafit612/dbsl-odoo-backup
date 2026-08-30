#!/bin/bash
# Files present in either source module but not in the merged module.
# Compares basenames, so a file that moved between directories still counts
# as present. Run from the module root.
set -euo pipefail
export LC_ALL=C
ADDONS="$(cd "$(dirname "$0")/../.." && pwd)/.."
SRC_A="$ADDONS/dotbd_hr_zk_attendance_suite"
SRC_B="$ADDONS/dotbd_hr_hikvision_attendance_suite"
TGT="$(cd "$(dirname "$0")/../.." && pwd)"

names() {
    find "$1" -type f \( -name '*.py' -o -name '*.xml' -o -name '*.csv' \) \
        ! -path '*__pycache__*' ! -path '*/migrations/*' \
        | sed 's|.*/||' | sort -u
}

comm -23 <(cat <(names "$SRC_A") <(names "$SRC_B") | sort -u) <(names "$TGT")
