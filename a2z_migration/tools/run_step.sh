#!/bin/bash
# Run ONE migration step against the target database, on the server.
#   run_step.sh <script.py>
# Environment (all optional, defaults shown):
#   A2Z_COMMIT=NO        set to YES to keep the work; otherwise it rolls back
#   A2Z_BIZID=100        which company in the source dump to import
#   A2Z_COMPANY=         which company in ODOO to import INTO (name or id).
#                        Unset = the acting user's default company, which is
#                        what a single-company target wants. Set it whenever
#                        the target has more than one company, or the run
#                        lands wherever the admin's default happens to point.
#   A2Z_INV_LIMIT=0      step 18 only: stop after N invoices (0 = all)
#   A2Z_INV_CHUNK=300    step 18 only: rows per commit
#   A2Z_POST_CHUNK=500   step 20 only: entries per commit
set -uo pipefail
SCRIPT="$1"

export A2Z_COMMIT="${A2Z_COMMIT:-NO}"
export A2Z_OUT="${A2Z_OUT:-__REMOTE_HOME__/out}"
export A2Z_IMPORT_DIR="${A2Z_IMPORT_DIR:-__REMOTE_HOME__/import/x}"
export A2Z_REJECTS="${A2Z_REJECTS:-/tmp}"
export A2Z_BIZID="${A2Z_BIZID:-100}"
export A2Z_COMPANY="${A2Z_COMPANY:-}"
export A2Z_INV_LIMIT="${A2Z_INV_LIMIT:-0}"
export A2Z_INV_CHUNK="${A2Z_INV_CHUNK:-300}"
export A2Z_POST_CHUNK="${A2Z_POST_CHUNK:-500}"
export A2Z_INVEST_COUNT="${A2Z_INVEST_COUNT:-10}"
export A2Z_SNAPSHOT="${A2Z_SNAPSHOT:-YES}"
#   A2Z_PERSON=          person_report.py: who to report on
export A2Z_PERSON="${A2Z_PERSON:-}"
export PYTHONUNBUFFERED=1

: > /tmp/a2z_live.log
chmod 666 /tmp/a2z_live.log 2>/dev/null

# Which Odoo company do the steps write into? Fourteen of them read
# `env.company`, which is the acting user's default — fine while the target has
# exactly one company, and a silent mis-file the moment it has two. When
# A2Z_COMPANY is set, this prepends a line to the stdin stream that rebinds
# `env` to that company before the step's own code runs; because odoo-bin shell
# executes the whole stream in one namespace, every later `env.company` follows.
STDIN_FILE="__REMOTE_HOME__/import/$SCRIPT"
if [ -n "$A2Z_COMPANY" ]; then
  STDIN_FILE=/tmp/a2z_step_with_company.py
  cat > "$STDIN_FILE" <<'PREAMBLE'
import os as _os
_want = (_os.environ.get('A2Z_COMPANY') or '').strip()
if _want:
    _C = env['res.company'].sudo()
    _c = (_C.browse(int(_want)).exists() if _want.isdigit()
          else _C.search([('name', '=', _want)], limit=1))
    if not _c:
        raise SystemExit('A2Z_COMPANY=%r matches no company in this database' % _want)
    env = env(context=dict(env.context, allowed_company_ids=[_c.id]))
    print('target company: %s (id %s)' % (_c.name, _c.id))
PREAMBLE
  cat "__REMOTE_HOME__/import/$SCRIPT" >> "$STDIN_FILE"
  chmod 644 "$STDIN_FILE"
fi

# `odoo-bin shell` reads the script on stdin. It runs as the instance's own
# system user so it can read the config and the filestore.
sudo -u __ODOO_USER__ --preserve-env=A2Z_COMMIT,A2Z_OUT,A2Z_IMPORT_DIR,A2Z_REJECTS,A2Z_BIZID,A2Z_COMPANY,A2Z_INV_LIMIT,A2Z_INV_CHUNK,A2Z_POST_CHUNK,A2Z_INVEST_COUNT,A2Z_SNAPSHOT,A2Z_PERSON,PYTHONUNBUFFERED \
  __ODOO_VENV__ /opt/odoo-src/odoo-bin shell \
  -c __ODOO_CONF__ -d __ODOO_DB__ --no-http --log-level=error \
  < "$STDIN_FILE" 2>&1 \
  | grep -vE "^(odoo|Python|Type|>>>)" | tee -a /tmp/a2z_live.log
