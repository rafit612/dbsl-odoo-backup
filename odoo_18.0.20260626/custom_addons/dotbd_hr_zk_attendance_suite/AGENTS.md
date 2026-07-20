# AGENTS.md — dotbd_hr_zk_attendance_suite

Guidance for AI agents / developers working on this module. Applies to all five
version folders (15/16/17/18/19).

## What this module is
ZKTeco biometric HR attendance + payroll suite for Odoo. Reads raw device punches
(pull via pyzk, or push via ADMS/API), pairs them into `hr.attendance`, and adds
dashboards, anomaly detection, late-penalty, payroll, and (new) missing-punch HR
review.

## Golden rules
- **Keep the docs updated after every change**: this file, `PLAN.md`, `TODO.md`,
  `MISSING_PUNCH_PLAN.md`, and `README.md`. (Mirrors the installment module's
  doc discipline.)
- **Payroll is left untouched** by the missing-punch feature — client decision.
  Do NOT add payroll freeze/exclusion logic.
- **Additive & opt-in**: new behaviour must be behind a setting and default OFF,
  so existing installs are unaffected.
- **Same feature in all versions** — port changes to 15/16/17/18/19; adjust only
  for per-version API differences (see below).

## Multi-version layout
Each Odoo version has its own copy:
```
/home/odoo-dbsl/Downloads/odoo/odoo_<ver>/custom_addons/dotbd_hr_zk_attendance_suite
```
- 19.0 → `odoo_19.0.20260626`  (db `odoo19ce`) — module version 19.0.8.x (newest)
- 18.0 → `odoo_18.0.20260626`  (db `odoo18ce`) — 18.0.5.x ; also `odoo_18.0+e` (EE, separate)
- 17.0 → `odoo_17.0.20260626`  (db `odoo17ce`) — 17.0.5.x
- 16.0 → `odoo_16.0`           (db `odoo16ce`)
- 15.0 → `odoo_15.0`           (db `odoo15ce`)

Manifest `version` MUST start with the Odoo series (e.g. `19.0.x`), or Odoo marks
the module "incompatible / uninstallable".

## Dev / test commands
PostgreSQL: `pgdata` via `/usr/lib/postgresql/18/bin/pg_ctl`, socket `/tmp`,
user `odoo`. Start it (or use `run-odoo.sh`, option = version number).

One-shot install/upgrade + error scan (example v19):
```
cd odoo_19.0.20260626
PYTHONPATH=odoo-19.0.post20260626 ./venv/bin/python -m odoo -c odoo.conf \
  -d odoo19ce -u dotbd_hr_zk_attendance_suite --stop-after-init --no-http \
  --logfile=/dev/stdout
```
Runtime test (pipe a script into the shell):
```
PYTHONPATH=odoo-19.0.post20260626 ./venv/bin/python -m odoo shell -c odoo.conf \
  -d odoo19ce --no-http < /tmp/dotbd_plan2_test.py
```
Detailed view-validation errors: add `--log-handler odoo.tools.convert:DEBUG`.

## Per-version API gotchas (learned)
- **v19**: `res.groups.users` → `user_ids`; search `<group expand=>` invalid;
  `from odoo import registry` removed (use `odoo.modules.registry.Registry`);
  `employee_type` lives on `hr.version` (not `hr.employee`).
- **v18**: `<list>` view type OK; `employee_type` still on `hr.employee`;
  missing `hr.payslip`/`hr.contract` comodels are non-fatal warnings.
- **v17**: NO `<list>` type — use `<tree>` + `view_mode="tree,form"`; every field
  used in a `decoration-*`/`invisible` modifier MUST be present in the view
  (add `column_invisible="1"`/`invisible="1"`); base attendance form has no
  `<header>` — create one via `//sheet position="before"`.
- **≤16**: `<tree>`, and `attrs="{...}"` instead of `invisible=`/`column_invisible=`.
- `res.groups` field is `users` in ≤18 — digest falls back via
  `'user_ids' in group._fields`.

## Key files (missing-punch feature)
- `models/hr_attendance.py` — flag/review fields + actions + digest cron.
- `models/biometric_device_details.py` — pairing modes + flagging helpers.
- `models/res_config_settings.py` — `enable_hr_review` (+ future toggles).
- `views/hr_attendance_views.xml` — review page, list column, form header.
- `data/ir_cron_biometric.xml` — digest cron.

See `PLAN.md` for the roadmap and `MISSING_PUNCH_PLAN.md` for feature detail +
per-version test results.
