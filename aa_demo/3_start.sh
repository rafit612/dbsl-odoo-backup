#!/bin/bash
# Step 3: start Odoo. Open http://localhost:8175  (login: admin / admin). Stop with Ctrl+C.
. "$(dirname "$0")/common.sh"
cd "$ODOO_SRC"
exec $PYTHON -m odoo $ODOO_ARGS --logfile=$DEMO_DIR/server.log "$@"
