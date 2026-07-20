#!/usr/bin/env bash
# Show status of the self-contained PostgreSQL instance for Odoo.
PGBIN=/usr/lib/postgresql/18/bin
PGDATA=/home/odoo-dbsl/Downloads/odoo/pgdata
"$PGBIN/pg_ctl" -D "$PGDATA" status
