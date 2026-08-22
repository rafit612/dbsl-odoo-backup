#!/usr/bin/env bash
# Stop the local WordPress stack (PHP server first, then MariaDB).
set -uo pipefail
BASE=/home/odoo-dbsl/Downloads/odoo
. "$BASE/wp-env.sh"

if php_is_running; then
  pid=$(cat "$PHP_PID")
  kill "$pid" 2>/dev/null
  for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.25; done
  kill -9 "$pid" 2>/dev/null
  rm -f "$PHP_PID"
  echo "WordPress: stopped."
else
  rm -f "$PHP_PID"
  echo "WordPress: not running."
fi

if mysql_is_running; then
  pid=$(cat "$MYSQL_PID")
  if [ -n "${MYSQLADMIN_BIN:-}" ]; then
    "$MYSQLADMIN_BIN" --socket="$MYSQL_SOCKET" -u root shutdown >/dev/null 2>&1
  fi
  for _ in $(seq 1 40); do kill -0 "$pid" 2>/dev/null || break; sleep 0.25; done
  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null
    for _ in $(seq 1 40); do kill -0 "$pid" 2>/dev/null || break; sleep 0.25; done
  fi
  rm -f "$MYSQL_PID" "$MYSQL_SOCKET"
  echo "MariaDB: stopped."
else
  rm -f "$MYSQL_PID"
  echo "MariaDB: not running."
fi
