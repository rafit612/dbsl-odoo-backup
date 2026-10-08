#!/bin/bash
# Step 2 (optional): load the six example employees, their punches and payslips.
. "$(dirname "$0")/common.sh"
cd "$ODOO_SRC"
$PYTHON -m odoo shell $ODOO_ARGS --log-level=error < $DEMO_DIR/load_scenario.py
