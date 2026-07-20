# CLAUDE.md — dotbd_hr_zk_attendance_suite (Odoo 16)

Read AGENTS.md first — full environment, port-change table, architecture.

## Quick facts

- **Target: Odoo 16.0**, version `16.0.5.0.2`, ported from 17 on 2026-07-16.
- Store price for this version: **100 USD** (17 base 89 + 11).
- Installed and verified on `odoo16ce` and a scratch db; web client boots
  with assets compiled (OWL dashboards included — 16 is OWL2, same imports).
- Deps: `base_setup, hr_attendance, hr_holidays`; external: `xlsxwriter`;
  optional: `pyzk2`/`pyzk`, `hr_payroll_community`.

## Critical do-nots

- Do NOT use new-style view expressions (`invisible="not x"`) — 16 needs
  `attrs="{'invisible': [...]}"`. Same for readonly/required.
- Do NOT use `column_invisible` (17+) or `<tree><header>` buttons (17+) —
  tree-header replacements live as server actions / Action-menu bindings in
  `adms_device_command_views.xml` and `biometric_device_log_views.xml`.
- Do NOT change hooks back to the `(env)` signature — `hooks._as_env()`
  handles 15/16/17 argument shapes.
- Do NOT reference `hr_attendance.group_hr_attendance_officer` (17-only);
  this port maps it to `group_hr_attendance_user`.
- mail.template attachments: use `report_template` (m2o), not
  `report_template_ids`.
- The "unknown comodel_name hr.payslip/hr.contract/account.*" warnings at
  install are EXPECTED (optional-module bridge fields) — not a bug.

## Workflow

After every change: update PLAN.md / TODO.md, reinstall on a scratch db
(`-i` on fresh db catches data-file errors that `-u` misses), then upgrade
`odoo16ce`.
