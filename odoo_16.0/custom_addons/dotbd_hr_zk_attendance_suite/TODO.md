# TODO.md — dotbd_hr_zk_attendance_suite (Odoo 16)

## Done (2026-07-16 — 17 → 16 port)

- [x] Hooks signature shim (`_as_env`), convert_file fallback
- [x] 244 view expressions → `attrs=`; `column_invisible` → `invisible`
- [x] Settings view rewritten old-style
- [x] `group_hr_attendance_officer` → `group_hr_attendance_user`
- [x] Tree-header buttons → Action-menu server actions
      (`action_server_sync_fp_templates`, `action_server_delete_all_device_logs`,
      bindings on ADMS upload/download wizard actions)
- [x] `report_template_ids` → `report_template` (mail.template)
- [x] `_read_group(aggregates=)` → `read_group(lazy=False)`
- [x] Manifest `16.0.5.0.2`, price 100 USD
- [x] Fresh-db install clean + web client boots (assets/OWL compiled)
- [x] Installed on `odoo16ce`
- [x] index.html: store-guide compliant + v16 strings
- [x] AGENTS/CLAUDE/PLAN/TODO docs

## Open — manual QA (needs real hardware / setup)

- [ ] Real ZKteco device: PyZK connect, sync, live capture on 16.
- [ ] ADMS push: point a device at `/iclock/cdata` endpoints, verify punches.
- [ ] OWL dashboards: click through Attendance Insights + DotBD Payroll
      dashboard in the browser (charts, filters, exports).
- [ ] Payroll cycle: salary template → assignment → payslip → confirm →
      auto-email PDF; with and without hr_payroll_community installed.
- [ ] Action-menu replacements: Stored Biometrics list → Action → Sync
      Selected / Upload / Download; Device Logs list → Action → Delete All.
- [ ] Reports: attendance sheet XLSX/PDF, monthly statement, salary
      certificate PDFs render correctly on 16 (wkhtmltopdf).

## Ideas

- [ ] Prune `*_BACKUP_ORIGINAL*` / `biometric_device_details_part2.txt`
      before store upload to slim the package.

## Done (Roster v2 — 2026-07-19)
- [x] Roster v2 — shift-template weekdays + Flexible flag, "By Shift Template Days" generator, template-named Working Schedule (night stitched), duty-roster GRID export (XLSX + PDF) — v15–v19, runtime-tested (/tmp/dotbd_roster_grid_test.py)

## Done (HR pack v3 — 2026-07-20)
- [x] Review-form flag details + over-max-late flag (`flag_over_max_late`) + Review History Report (XLSX/PDF) + attendance_mode tracking — v15–v19, tested
