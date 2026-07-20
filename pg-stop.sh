#!/usr/bin/env bash
# Stop the self-contained PostgreSQL instance for Odoo (frees RAM).
PGBIN=/usr/lib/postgresql/18/bin
PGDATA=/home/odoo-dbsl/Downloads/odoo/pgdata

if ! "$PGBIN/pg_ctl" -D "$PGDATA" status >/dev/null 2>&1; then
    echo "PostgreSQL is not running."
    exit 0
fi

"$PGBIN/pg_ctl" -D "$PGDATA" -m fast stop
echo "PostgreSQL stopped."
