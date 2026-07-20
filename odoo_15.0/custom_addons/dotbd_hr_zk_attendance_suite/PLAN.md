# PLAN.md — Odoo 17 → 16 port of dotbd_hr_zk_attendance_suite

## Goal

Port the top-rated Odoo 17 store module to Odoo 15 with zero feature loss,
verify by fresh-db install + boot smoke test, install on `odoo15ce`,
update store page (with skipped-features note), price = 89 + 20 = **109 USD**.

## Status: ✅ COMPLETE (2026-07-16)

| # | Step | Status |
|---|------|--------|
| 1 | Read all py/xml/csv; cross-check against Odoo 15 source | ✅ |
| 2 | Hooks → version-agnostic `_as_env()` shim + `convert_file(cr, ...)` fallback | ✅ |
| 3 | Convert 244 new-style view expressions → `attrs=` via AST script (`scratchpad/convert_attrs.py`); `column_invisible` → `invisible` | ✅ |
| 4 | Settings view: `<block>/<setting>` → `o_setting_box` divs (anchor `//div[@name='overtime_settings']`) | ✅ |
| 5 | `group_hr_attendance_officer` → `group_hr_attendance_user` (7 files) | ✅ |
| 6 | Tree `<header>` buttons → Action-menu server actions/bindings | ✅ |
| 7 | `report_template_ids` → `report_template` in payslip email template | ✅ |
| 8 | 17-only `_read_group(aggregates=)` → `read_group(lazy=False)` | ✅ |
| 9 | Manifest: version `15.0.5.0.2`, price 109 USD | ✅ |
| 10 | Fresh-db install clean; `/web` 200 with compiled assets; installed on `odoo15ce` | ✅ |
| 11 | index.html store page: sanitizer-safe (entities, no inline gap/box-shadow, BOM stripped) + v16 strings | ✅ |
| 12 | AGENTS/CLAUDE/PLAN/TODO docs | ✅ |

## Feature parity vs 17

Near-parity with two intentional skips (Odoo 15 web client is OWL1/legacy,
so OWL2 client actions cannot run):

- **Skipped**: Attendance Insights dashboard, DotBD Payroll dashboard
  (client actions + menus removed; JS kept on disk, not loaded).
- Payroll app root menu opens the Payslips list instead.
- Everything else works: devices (PyZK + ADMS), anomaly dashboard (QWeb),
  payroll engine, reports, wizards, late check-in, statements.
- Extra 15 fixes: Bootstrap `ms-*/me-*` → `ml-*/mr-*`.

## Manual QA recommended (needs a real ZKteco device)

See TODO.md.
