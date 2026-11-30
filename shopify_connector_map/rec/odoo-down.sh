#!/bin/bash
# Stop the Shopify live-test Odoo by the PID that owns :8072 (never pkill -f).
pid=$(ss -ltnp 2>/dev/null | awk '/:8072 /{print $NF}' | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2)
[ -n "$pid" ] && kill $pid && echo "stopped Odoo pid $pid" || echo "Odoo not running"
