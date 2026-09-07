#!/usr/bin/env bash
# Start the self-contained PostgreSQL instance for Odoo (no sudo, manual).
set -e
PGBIN=/usr/lib/postgresql/18/bin
PGDATA=/home/odoo-dbsl/Downloads/odoo/pgdata

if "$PGBIN/pg_ctl" -D "$PGDATA" status >/dev/null 2>&1; then
    echo "PostgreSQL is already running."
    exit 0
fi

"$PGBIN/pg_ctl" -D "$PGDATA" -l "$PGDATA/server.log" -o "-p 5433" start
echo "PostgreSQL started on 127.0.0.1:5433  (log: $PGDATA/server.log)"
echo "(port 5433, not 5432 -- the system's own postgresql@18 service now squats on 5432)"
