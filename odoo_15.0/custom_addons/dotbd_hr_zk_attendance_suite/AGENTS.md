# AGENTS.md — dotbd_hr_zk_attendance_suite (Odoo 15 port)

Guidance for AI agents / developers. Keep this file, PLAN.md and TODO.md
updated after every change.

## What this module is

ZKteco biometric attendance + payroll suite (top-rated store module), ported
from Odoo 17 (`17.0.5.0.2`) to **Odoo 15** (`15.0.5.0.2`). ~35k lines:
device integration (PyZK direct TCP + ADMS cloud push), attendance analytics,
anomaly detection, late check-in penalties, a full standalone payroll engine
(salary templates/assignments/payslips/festive bonus/salary certificate),
OWL dashboards, PDF/XLSX reports.

## Environment / test loop

- Instance dir: `/home/odoo-dbsl/Downloads/odoo/odoo_15.0/` (source in
  `odoo-15.0/`, odoo NOT pip-installed — always `PYTHONPATH=odoo-15.0
  ./venv/bin/python -m odoo -c odoo.conf ...` from the instance dir).
- PostgreSQL via `/home/odoo-dbsl/Downloads/odoo/pg-start.sh`.
- Scratch install check:
  `PYTHONPATH=odoo-15.0 ./venv/bin/python -m odoo -c odoo.conf -d zk15_test
   --db-filter=zk15_test -i dotbd_hr_zk_attendance_suite --stop-after-init
   --logfile= --log-level=warn` (drop the db afterwards).
- Real dev db: `odoo15ce` (module installed there).
- Optional deps: `pyzk2` (or `pyzk`) for direct-TCP features, `xlsxwriter`
  (hard dep). `hr_payroll_community` optional — its data loads via
  post_init_hook only when installed.

## Odoo 17 → 16 changes made in this port (do not revert)

| Area | 17 original | 16 port |
|---|---|---|
| Hooks | `pre/post_init_hook(env)` | `*args` shim `_as_env()` — 16 passes `(cr,)` / `(cr, registry)`; `convert_file(cr, ...)` fallback |
| View modifiers | `invisible="expr"` / `readonly=` / `required=` python expressions (244 of them) | `attrs="{'invisible': [domain]}"` — converted mechanically by an AST script |
| Tree columns | `column_invisible="1"` | `invisible="1"` |
| Tree `<header>` buttons | fp-template list + device-log list | **Unsupported in ≤16** — replaced by Action-menu bindings: `action_server_sync_fp_templates`, `action_server_delete_all_device_logs`, plus `binding_model_id` on the ADMS template upload/download wizard actions |
| Settings view | `<block>/<setting>` tags | old `o_setting_box` divs anchored at `//div[@name='overtime_settings']` |
| Security group | `hr_attendance.group_hr_attendance_officer` | `hr_attendance.group_hr_attendance_user` (officer group is 17+) |
| mail.template | `report_template_ids` m2m | `report_template` m2o |
| ORM | `_read_group(domain, groupby=…, aggregates=…)` (17 API) in `_compute_log_summary` | classic `read_group(..., lazy=False)` |

**Odoo 15 EXTRA changes on top of the 16 port** (15 web client is OWL1/legacy —
the OWL2 dashboards are SKIPPED):

- Removed from manifest `assets` + `data`: attendance_dashboard and
  payroll_dashboard components, `views/attendance_main_dashboard_views.xml`,
  `views/dotbd_payroll_dashboard_views.xml` (files kept on disk, not loaded).
- `dotbd_payroll_menus.xml`: root app menu opens `action_dotbd_payslip`
  (Payslips list) instead of the dashboard client action; the Dashboard
  menuitem is removed. `res_config_settings` landing-page logic is wrapped
  in try/except, so the missing dashboard menu is harmless.
- Bootstrap 4 backend: `ms-*`/`me-*` classes → `ml-*`/`mr-*` in views.
- The Anomaly dashboard (QWeb + controller) and device map still work — they
  don't use OWL.

Verified-unchanged: inline `{{ }}` mail template syntax
(introduced in 15), cron data, controllers, SQL-view models, chatter divs,
`_visible_menu_ids` override, selection `ondelete=` dicts.

## Architecture map (quick)

- `models/biometric_device_details*.py` — device model, PyZK + ADMS hybrid.
- `controllers/adms_controller.py` — ADMS push protocol endpoints.
- `models/dotbd_*` — standalone payroll engine (guarded refs to hr.payslip /
  hr.contract / account.* so it works without those modules; the "unknown
  comodel_name" install warnings are expected).
- `static/src/components/*` — OWL2 client-action dashboards.
- `hooks.py` — pre_init (legacy view cleanup + ir_model seed), post_init
  (conditional hr_payroll_community data).
- `views/` — one file per model + QWeb PDF templates under `views/templates/`.

## Conventions

- `*_BACKUP_ORIGINAL.*` and `*.txt` files in models/views are inert archives —
  not imported/loaded. Leave them alone.
- Never list pyzk/pyzk2 in `external_dependencies` (import-name mismatch —
  see the note in `__manifest__.py`).
