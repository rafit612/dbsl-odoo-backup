#!/usr/bin/env bash
# Interactive launcher for the Odoo multi-version setup.
# Upgraded behavior:
# - prompts which Odoo to run, or pass the number: ./run-odoo.sh 5
# - makes sure PostgreSQL is running FIRST
# - scans every custom addon path for every module-level requirements.txt
# - creates a final merged requirements file per Odoo instance
# - installs dependencies into that instance's own venv only when requirements changed
# - starts the chosen Odoo and streams its log live
#
# Useful options:
#   ./run-odoo.sh 5                 Run Odoo 19 Community
#   ./run-odoo.sh 12                Run Odoo 20.0 Stable Enterprise
#   ./run-odoo.sh 5 --reqs-only     Only install requirements for selected instance
#   ./run-odoo.sh --all-reqs        Install requirements for all Odoo instances, then choose/run
#   ./run-odoo.sh --all-reqs --reqs-only   Only install requirements for all instances and exit
#   ./run-odoo.sh 5 --no-pip        Generate final requirements file but do not pip install
#   ./run-odoo.sh 5 --no-wp         Do not start the local WordPress/WooCommerce stack
#
# Notes:
# - Put module dependency files here: custom_addons/<module_name>/requirements.txt
# - This script scans only custom addon paths. It intentionally skips Odoo core addons.
# - If pip install fails, Odoo will NOT start unless CONTINUE_ON_REQUIREMENTS_FAIL=1 is set.
set -uo pipefail

BASE=/home/odoo-dbsl/Downloads/odoo
PGBIN=/usr/lib/postgresql/18/bin
PGDATA="$BASE/pgdata"
PG_PORT=5433

REQ_MODE="selected"      # selected | all
REQ_ONLY=0
NO_PIP=0
choice=""

# ---- local WordPress + WooCommerce stack (for the Odoo e-commerce connector) ----
# Started alongside Odoo whenever it has been bootstrapped (./wp-bootstrap.sh),
# and stopped again with Odoo. Use --no-wp to leave it out of this run.
WP_ENV="$BASE/wp-env.sh"
WITH_WP=1
WP_STARTED_BY_US=0

usage() {
  cat <<USAGE
Usage:
  $0 [1-12|q] [--all-reqs] [--reqs-only] [--no-pip] [--no-wp]

Examples:
  $0 5
  $0 5 --reqs-only
  $0 --all-reqs
  $0 --all-reqs --reqs-only

Options:
  --all-reqs    Scan/install requirements for all configured Odoo instances.
  --reqs-only   Install requirements then exit without starting Odoo.
  --no-pip      Generate the final requirements file only; do not install.
  --no-wp       Skip the local WordPress/WooCommerce stack for this run.
  -h, --help    Show this help.
USAGE
}

# ---- CLI arguments ----
while [ $# -gt 0 ]; do
  case "$1" in
    --all-reqs)
      REQ_MODE="all"
      ;;
    --reqs-only)
      REQ_ONLY=1
      ;;
    --no-pip)
      NO_PIP=1
      ;;
    --no-wp)
      WITH_WP=0
      ;;
    --wp)
      WITH_WP=1
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    q|[1-9]|10|11|12)
      choice="$1"
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 1
      ;;
  esac
  shift
done

# ---- PostgreSQL helpers ----
pg_is_running() {
  "$PGBIN/pg_ctl" -D "$PGDATA" status >/dev/null 2>&1
}

pg_status() {
  if pg_is_running; then
    local pid
    pid=$("$PGBIN/pg_ctl" -D "$PGDATA" status 2>/dev/null | grep -oP 'PID: \K[0-9]+' | head -1)
    echo "PostgreSQL: RUNNING (pid ${pid:-?}) on 127.0.0.1:$PG_PORT"
  else
    echo "PostgreSQL: STOPPED"
  fi
}

# If port 5432 is already held by a DIFFERENT PostgreSQL instance, free known conflicts.
pg_free_conflicting_port() {
  local pid
  pid=$(ss -ltnpH "sport = :$PG_PORT" 2>/dev/null | grep -oP 'pid=\K[0-9]+' | head -1)
  [ -z "$pid" ] && return 1

  local cmd
  cmd=$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)
  echo ">>> Port $PG_PORT is held by PID $pid ($cmd) — not our own pgdata instance."

  if command -v pg_lsclusters >/dev/null 2>&1 \
      && pg_lsclusters 2>/dev/null | awk '$1=="18" && $2=="main" && $4=="online"{found=1} END{exit !found}'; then
    echo ">>> Stopping the conflicting system PostgreSQL cluster (18/main)..."
    if sudo -n pg_ctlcluster 18 main stop 2>/dev/null; then
      sleep 1
      return 0
    fi
    echo ">>> Could not stop it without a password (sudo -n failed)."
    echo ">>> Run this once, then re-run this script:"
    echo "      sudo pg_ctlcluster 18 main stop"
    return 1
  fi

  echo ">>> Unrecognized process is holding port $PG_PORT — stop it manually, then re-run this script."
  return 1
}

pg_ensure_started() {
  echo "Checking PostgreSQL..."
  pg_status
  if ! pg_is_running; then
    echo "Starting PostgreSQL..."
    "$PGBIN/pg_ctl" -D "$PGDATA" -l "$PGDATA/server.log" -o "-p $PG_PORT" start >/dev/null 2>&1
    sleep 1

    if ! pg_is_running; then
      echo ">>> First start attempt failed — checking for a port conflict..."
      if pg_free_conflicting_port; then
        echo "Retrying PostgreSQL start..."
        "$PGBIN/pg_ctl" -D "$PGDATA" -l "$PGDATA/server.log" -o "-p $PG_PORT" start >/dev/null 2>&1
        sleep 1
      fi
    fi

    pg_status
    if ! pg_is_running; then
      echo
      echo "================================================================"
      echo ">>> PostgreSQL could not be started. Examine $PGDATA/server.log"
      echo ">>> Odoo will NOT be launched against a stopped database."
      echo "================================================================"
      return 1
    fi
  fi
  return 0
}

# ---- local WordPress + WooCommerce helpers ----
wp_available() {
  [ "$WITH_WP" -eq 1 ] && [ -f "$WP_ENV" ] && [ -x "$BASE/wp-start.sh" ]
}

wp_ensure_started() {
  wp_available || return 0

  # shellcheck source=/dev/null
  . "$WP_ENV"

  if ! wp_is_installed; then
    echo "WordPress: not bootstrapped yet — skipping (run ./wp-bootstrap.sh once)."
    return 0
  fi

  echo
  echo "Checking local WordPress/WooCommerce..."
  if php_is_running && mysql_is_running; then
    echo "WordPress: already running at $WP_URL"
    return 0
  fi

  if "$BASE/wp-start.sh"; then
    WP_STARTED_BY_US=1
  else
    echo ">>> WordPress stack failed to start — continuing with Odoo anyway."
  fi
  return 0
}

wp_stop_if_started() {
  [ "$WP_STARTED_BY_US" -eq 1 ] || return 0
  echo
  echo ">>> Stopping the local WordPress stack..."
  "$BASE/wp-stop.sh"
}

# num | label | outer folder | inner folder | db | http port
INSTANCES=(
  "1|Odoo 17 Community |odoo_17.0.20260626|odoo-17.0.post20260626|odoo17ce|8069"
  "2|Odoo 17 Enterprise|odoo_17.0+e.20260626|odoo-17.0+e.20260626|odoo17ee|8069"
  "3|Odoo 18 Community |odoo_18.0.20260626|odoo-18.0.post20260626|odoo18ce|8069"
  "4|Odoo 18 Enterprise|odoo_18.0+e.20260626|odoo-18.0+e.20260626|odoo18ee|8069"
  "5|Odoo 19 Community |odoo_19.0.20260626|odoo-19.0.post20260626|odoo19ce|8069"
  "6|Odoo 19 Enterprise|odoo_19.0+e.20260626|odoo-19.0+e.20260626|odoo19ee|8069"
  "7|Odoo 15 Community |odoo_15.0|odoo-15.0|odoo15ce|8069"
  "8|Odoo 16 Community |odoo_16.0|odoo-16.0|odoo16ce|8069"
  "9|Odoo 20 Preview CE|odoo_19.5.20260831|odoo-19.5.post20260831|odoo195ce|8069"
  "10|Odoo 20 Preview EE|odoo_19.5+e.20260831|odoo-19.5+e.20260831|odoo195ee|8069"
  "11|Odoo 20.0 Stable CE|odoo_20.0.20260920|odoo-20.0.post20260920|odoo200ce|8069"
  "12|Odoo 20.0 Stable EE|odoo_20.0+e.20260920|odoo-20.0+e.20260920|odoo200ee|8069"
)

# ---- custom addon requirements helpers ----
normalize_path() {
  local outer="$1"
  local path="$2"
  # trim spaces
  path="${path#${path%%[![:space:]]*}}"
  path="${path%${path##*[![:space:]]}}"
  [ -z "$path" ] && return 1

  if [[ "$path" = /* ]]; then
    printf '%s\n' "$path"
  else
    printf '%s/%s/%s\n' "$BASE" "$outer" "$path"
  fi
}

is_core_addons_path() {
  local outer="$1"
  local inner="$2"
  local path="$3"
  [[ "$path" == "$BASE/$outer/$inner"* ]]
}

get_custom_addon_paths() {
  local outer="$1"
  local inner="$2"
  local conf="$BASE/$outer/odoo.conf"
  local candidates=()

  # Always include the standard custom_addons folder.
  candidates+=("$BASE/$outer/custom_addons")

  # Also parse addons_path from odoo.conf, so extra custom folders are covered.
  if [ -f "$conf" ]; then
    local raw
    raw=$(awk -F= '/^[[:space:]]*addons_path[[:space:]]*=/{sub(/^[^=]*=/,""); print; exit}' "$conf" 2>/dev/null)
    raw=${raw//\"/}
    raw=${raw//\'/}
    IFS=',' read -r -a conf_paths <<< "$raw"
    local p normalized
    for p in "${conf_paths[@]}"; do
      normalized=$(normalize_path "$outer" "$p" 2>/dev/null || true)
      [ -n "$normalized" ] && candidates+=("$normalized")
    done
  fi

  # Deduplicate, keep only existing dirs, skip Odoo core source paths.
  local seen=""
  local p
  for p in "${candidates[@]}"; do
    [ -d "$p" ] || continue
    is_core_addons_path "$outer" "$inner" "$p" && continue
    case ",$seen," in
      *,"$p",*) ;;
      *)
        seen="$seen,$p"
        printf '%s\0' "$p"
        ;;
    esac
  done
}

collect_requirement_files() {
  local outer="$1"
  local inner="$2"
  local addon_path module_dir req

  while IFS= read -r -d '' addon_path; do
    # Only immediate module directories: custom_addons/<module>/requirements.txt
    while IFS= read -r -d '' module_dir; do
      [ -f "$module_dir/__manifest__.py" ] || [ -f "$module_dir/__openerp__.py" ] || continue
      req="$module_dir/requirements.txt"
      [ -f "$req" ] && printf '%s\0' "$req"
    done < <(find "$addon_path" -mindepth 1 -maxdepth 1 -type d -print0 2>/dev/null | sort -z)
  done < <(get_custom_addon_paths "$outer" "$inner")
}

ensure_custom_module_requirements() {
  local outer="$1"
  local inner="$2"
  local label="$3"
  local instance_dir="$BASE/$outer"
  local venv_python="$instance_dir/venv/bin/python"
  local final_req="$instance_dir/.custom-module-requirements.generated.txt"
  local cache_file="$instance_dir/.custom-module-requirements.hash"

  echo
  echo "================================================================"
  echo ">>> Checking Python requirements for: $label"
  echo "================================================================"

  if [ ! -x "$venv_python" ]; then
    echo ">>> No Python found at $venv_python — skipping dependency check."
    return 0
  fi

  local addon_paths=()
  while IFS= read -r -d '' p; do addon_paths+=("$p"); done < <(get_custom_addon_paths "$outer" "$inner")
  if [ ${#addon_paths[@]} -eq 0 ]; then
    echo "  No custom addon paths found."
    return 0
  fi

  echo "Custom addon paths scanned:"
  local p
  for p in "${addon_paths[@]}"; do
    echo "  - $p"
  done

  local reqs=()
  while IFS= read -r -d '' f; do reqs+=("$f"); done < <(collect_requirement_files "$outer" "$inner" | sort -z)

  if [ ${#reqs[@]} -eq 0 ]; then
    echo "  No module-level requirements.txt found."
    : > "$final_req"
    return 0
  fi

  echo "Module requirements found:"
  local f
  for f in "${reqs[@]}"; do
    echo "  - ${f#"$instance_dir/"}"
  done

  # Generate final merged requirements file. This is useful for audit/copy/debug.
  {
    echo "# Auto-generated by run-odoo.sh"
    echo "# Instance: $label"
    echo "# Generated: $(date '+%F %T')"
    echo "# Source files:"
    for f in "${reqs[@]}"; do echo "# - $f"; done
    echo
    for f in "${reqs[@]}"; do
      echo
      echo "# =============================="
      echo "# Source: ${f#"$instance_dir/"}"
      echo "# =============================="
      cat "$f"
      echo
    done
  } > "$final_req"

  echo "Final merged requirements file: $final_req"

  local combined_hash
  combined_hash=$(
    for f in "${reqs[@]}"; do
      printf '### %s\n' "$f"
      cat "$f"
      printf '\n'
    done | sha256sum | awk '{print $1}'
  )

  if [ -f "$cache_file" ] && [ "$(cat "$cache_file" 2>/dev/null)" = "$combined_hash" ]; then
    echo "  Requirements unchanged since last successful install — skipping pip."
    return 0
  fi

  if [ "$NO_PIP" -eq 1 ]; then
    echo "  --no-pip selected. Generated final requirements only; pip install skipped."
    return 0
  fi

  echo "Installing/updating dependencies into this instance venv..."
  local out
  if out=$("$venv_python" -m pip install -r "$final_req" 2>&1); then
    echo "$combined_hash" > "$cache_file"
    echo "  Dependencies installed/verified successfully."
    return 0
  fi

  echo ">>> ERROR: pip install failed. Last output:"
  echo "$out" | tail -30
  echo
  if [ "${CONTINUE_ON_REQUIREMENTS_FAIL:-0}" = "1" ]; then
    echo ">>> CONTINUE_ON_REQUIREMENTS_FAIL=1 set, so Odoo will continue starting."
    return 0
  fi

  echo ">>> Odoo will NOT start because a module dependency failed to install."
  echo ">>> Fix the requirements.txt or run manually:"
  echo "    $venv_python -m pip install -r $final_req"
  return 1
}

ensure_requirements_for_all_instances() {
  local row num label outer inner db port
  for row in "${INSTANCES[@]}"; do
    IFS='|' read -r num label outer inner db port <<< "$row"
    [ -d "$BASE/$outer" ] || { echo ">>> Skipping missing instance folder: $BASE/$outer"; continue; }
    ensure_custom_module_requirements "$outer" "$inner" "$label" || return 1
  done
}

# ---- detect an already-running Odoo (on ANY port) ----
detect_running_odoo() {
  local pids
  pids=$(pgrep -f "[-]m odoo " 2>/dev/null | tr '\n' ' ')
  [ -z "$pids" ] && return 0

  local ports
  ports=$(lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | awk '/[Pp]ython/{sub(/.*:/,"",$9); print $9}' | sort -un | tr '\n' ' ')
  echo
  echo "================================================================"
  echo ">>> An Odoo server is ALREADY running."
  echo ">>> PIDs : $pids"
  echo ">>> Ports: ${ports:-unknown}"
  echo "================================================================"
  echo "   [k] Kill it and continue"
  echo "   [s] Skip — leave it running and exit"
  read -rp "Choose [k/s]: " ans
  case "$ans" in
    k|K)
      echo ">>> Stopping running Odoo (PIDs: $pids)..."
      kill $pids 2>/dev/null
      sleep 3
      local left
      left=$(pgrep -f "[-]m odoo " 2>/dev/null | tr '\n' ' ')
      if [ -n "$left" ]; then
        echo ">>> Force-killing survivors: $left"
        kill -9 $left 2>/dev/null
        sleep 1
      fi
      echo ">>> Done."
      ;;
    *)
      echo ">>> Skipped. Existing Odoo left running. Bye."
      exit 0
      ;;
  esac
}

select_instance() {
  if [ -z "$choice" ]; then
    echo "Which Odoo do you want to run?"
    echo
    local row num label outer inner db port
    for row in "${INSTANCES[@]}"; do
      IFS='|' read -r num label outer inner db port <<< "$row"
      printf "   %s) %s   db=%-9s  http://localhost:%s\n" "$num" "$label" "$db" "$port"
    done
    echo "   q) quit"
    echo
    read -rp "Enter choice [1-12]: " choice
  fi

  [ "$choice" = "q" ] && { echo "Bye."; exit 0; }

  sel=""
  local row num label outer inner db port
  for row in "${INSTANCES[@]}"; do
    IFS='|' read -r num label outer inner db port <<< "$row"
    [ "$choice" = "$num" ] && { sel="$row"; break; }
  done
  if [ -z "${sel:-}" ]; then
    echo "Invalid choice: '$choice'. Pick 1-12." >&2
    exit 1
  fi
}

# ---- detect already-running Odoo first ----
detect_running_odoo

# ---- PostgreSQL first, then dependency scan, then Odoo start ----
pg_ensure_started || exit 1
wp_ensure_started

if [ "$REQ_MODE" = "all" ]; then
  ensure_requirements_for_all_instances || exit 1
fi

if [ "$REQ_ONLY" -eq 1 ] && [ "$REQ_MODE" = "all" ]; then
  echo
  echo ">>> Requirements check/install completed for all instances. Not starting Odoo because --reqs-only was used."
  exit 0
fi

# ---- selection ----
select_instance
IFS='|' read -r num label outer inner db port <<< "$sel"

if [ "$REQ_MODE" = "selected" ]; then
  ensure_custom_module_requirements "$outer" "$inner" "$label" || exit 1
fi

if [ "$REQ_ONLY" -eq 1 ]; then
  echo
  echo ">>> Requirements check/install completed for selected instance. Not starting Odoo because --reqs-only was used."
  exit 0
fi

# ---- launch + live log ----
cd "$BASE/$outer" || exit 1
LOG="$BASE/$outer/odoo-server.log"
touch "$LOG"

LOGDIR="$BASE/logs"
mkdir -p "$LOGDIR"
ODOO_ERR="$LOGDIR/odoo-warn-error.txt"
PG_ERR="$LOGDIR/postgres-warn-error.txt"
printf '# Odoo WARN/ERROR — %s — %s\n# (overwritten each run; empty below = clean run)\n\n' \
  "$label" "$(date '+%F %T')" > "$ODOO_ERR"
printf '# PostgreSQL WARN/ERROR — during %s — %s\n# (overwritten each run; empty below = clean run)\n\n' \
  "$label" "$(date '+%F %T')" > "$PG_ERR"

echo
echo "================================================================"
echo ">>> $label"
echo ">>> URL:        http://localhost:$port      login: admin / admin"
if wp_available && wp_is_installed && php_is_running; then
  echo ">>> WordPress:  $WP_URL      login: $WP_ADMIN_USER / $WP_ADMIN_PASS"
fi
echo ">>> Full log:   $LOG"
echo ">>> WARN/ERROR: $ODOO_ERR"
echo ">>>             $PG_ERR"
echo ">>> Press Ctrl+C to stop Odoo."
echo "================================================================"
echo

tail -n 0 -F "$LOG" | awk -v errf="$ODOO_ERR" '
  /^[0-9][0-9][0-9][0-9]-/ { cap = ($0 ~ / (WARNING|ERROR|CRITICAL) /) }
  { print; fflush() }
  cap { print >> errf; fflush(errf) }
' &

tail -n 0 -F "$PGDATA/server.log" | awk -v errf="$PG_ERR" '
  /^[0-9][0-9][0-9][0-9]-/ { cap = ($0 ~ /(WARNING|ERROR|FATAL|PANIC)/) }
  cap { print >> errf; fflush(errf) }
' &

cleanup() {
  kill $(jobs -p) 2>/dev/null
  wp_stop_if_started
  if pg_is_running; then
    echo
    echo ">>> Stopping PostgreSQL to free RAM..."
    "$PGBIN/pg_ctl" -D "$PGDATA" -m fast stop >/dev/null 2>&1
    pg_status
  fi
}
trap cleanup EXIT

PYTHONPATH="$inner" ./venv/bin/python -m odoo -c odoo.conf \
  --limit-time-real=0 --limit-time-cpu=0 --limit-time-real-cron=0

echo
echo ">>> Odoo stopped."