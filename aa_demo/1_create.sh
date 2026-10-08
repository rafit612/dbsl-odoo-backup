#!/bin/bash
# Step 1: build a fresh database with Odoo demo data + our module (takes ~2 minutes).
# WARNING: deletes the existing aa_demo database first.
. "$(dirname "$0")/common.sh"
cd "$ODOO_SRC"
$PG_BIN/dropdb $PG_ARGS --if-exists $DB
$PYTHON -m odoo $ODOO_ARGS --with-demo -i dotbd_hr_zk_attendance_suite \
    --stop-after-init --logfile=$DEMO_DIR/create.log --log-level=warn
echo "exit code: $?  (0 = ok, log: $DEMO_DIR/create.log)"
