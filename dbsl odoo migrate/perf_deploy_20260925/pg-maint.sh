#!/bin/bash
# Weekly PostgreSQL maintenance for the Odoo databases on this server.
#
# Why each part:
#   REINDEX (CONCURRENTLY)  Odoo churns indexes hard — every write to a big
#                           table like account_move_line or commission_record
#                           bloats them. CONCURRENTLY rebuilds without an
#                           exclusive lock, so this can run while Odoo serves.
#   VACUUM ANALYZE          reclaims dead tuples and refreshes the statistics
#                           the planner uses. Autovacuum handles the routine
#                           case; this is the catch-up pass for tables it has
#                           been deprioritising.
#   no VACUUM FULL          it takes an ACCESS EXCLUSIVE lock and rewrites the
#                           whole table. It is not maintenance, it is an
#                           outage. Never put it in a cron job.
#
# Installed as /usr/local/sbin/pg-maint.sh, run by a systemd timer Sunday 03:20.
set -uo pipefail
LOG=/var/log/pg-maint.log
DBS="${1:-dbsl_odoo2 odoo19version}"

exec >>"$LOG" 2>&1
echo "=========================================================="
echo "$(date '+%F %T')  pg maintenance start   databases: $DBS"

for db in $DBS; do
  if ! psql -tAc "SELECT 1 FROM pg_database WHERE datname = '$db'" | grep -q 1; then
    echo "  $db: not present, skipped"
    continue
  fi
  before=$(psql -tAc "SELECT pg_size_pretty(pg_database_size('$db'))")
  start=$(date +%s)

  echo "  $db: reindex (concurrently)"
  psql -d "$db" -qc "REINDEX DATABASE CONCURRENTLY $db" \
    || echo "  $db: concurrent reindex reported an issue; indexes left usable, see above"

  echo "  $db: vacuum analyze"
  psql -d "$db" -qc "VACUUM (ANALYZE, SKIP_LOCKED)"

  after=$(psql -tAc "SELECT pg_size_pretty(pg_database_size('$db'))")
  echo "  $db: done in $(( $(date +%s) - start ))s   size $before -> $after"

  # anything still badly bloated is worth a human looking at, not an automatic
  # VACUUM FULL
  psql -d "$db" -qc "
    SELECT relname,
           n_dead_tup,
           round(n_dead_tup * 100.0 / greatest(n_live_tup, 1), 1) AS dead_pct
      FROM pg_stat_user_tables
     WHERE n_dead_tup > 50000
       AND n_dead_tup * 100.0 / greatest(n_live_tup, 1) > 20
     ORDER BY n_dead_tup DESC
     LIMIT 10"
done

echo "$(date '+%F %T')  pg maintenance end"
