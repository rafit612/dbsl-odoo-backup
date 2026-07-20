# PLAN.md — Odoo 17 → 16 port of dotbd_hr_zk_attendance_suite

## Goal

Port the top-rated Odoo 17 store module to Odoo 16 with zero feature loss,
verify by fresh-db install + boot smoke test, install on `odoo16ce`,
update store page, price = 89 + 11 = **100 USD**.

## Status: ✅ COMPLETE (2026-07-16)

| # | Step | Status |
|---|------|--------|
| 1 | Read all py/xml/csv; cross-check against Odoo 16 source | ✅ |
| 2 | Hooks → version-agnostic `_as_env()` shim + `convert_file(cr, ...)` fallback | ✅ |
| 3 | Convert 244 new-style view expressions → `attrs=` via AST script (`scratchpad/convert_attrs.py`); `column_invisible` → `invisible` | ✅ |
| 4 | Settings view: `<block>/<setting>` → `o_setting_box` divs (anchor `//div[@name='overtime_settings']`) | ✅ |
| 5 | `group_hr_attendance_officer` → `group_hr_attendance_user` (7 files) | ✅ |
| 6 | Tree `<header>` buttons → Action-menu server actions/bindings | ✅ |
| 7 | `report_template_ids` → `report_template` in payslip email template | ✅ |
| 8 | 17-only `_read_group(aggregates=)` → `read_group(lazy=False)` | ✅ |
| 9 | Manifest: version `16.0.5.0.2`, price 100 USD | ✅ |
| 10 | Fresh-db install clean; `/web` 200 with compiled assets; installed on `odoo16ce` | ✅ |
| 11 | index.html store page: sanitizer-safe (entities, no inline gap/box-shadow, BOM stripped) + v16 strings | ✅ |
| 12 | AGENTS/CLAUDE/PLAN/TODO docs | ✅ |

## Feature parity vs 17

Full parity. OWL2 dashboards work unchanged (Odoo 16 web client is OWL2 with
identical `@odoo/owl` / `@web/core` module paths). The only UX difference:
the two tree-header button sets moved to the list Action menu.

## Manual QA recommended (needs a real ZKteco device)

See TODO.md.
