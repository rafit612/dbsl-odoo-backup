# TODO.md — dotbd_hr_zk_attendance_suite

Task board. Keep in sync with `PLAN.md`. Check items off as done.

## Done
- [x] Plan 2 (missing-punch HR review) — v19, installed + runtime-tested (odoo19ce)
- [x] Plan 2 — v18 (odoo18ce), runtime-tested
- [x] Plan 2 — v17 (odoo17ce), runtime-tested
- [x] Docs: README, MISSING_PUNCH_PLAN, AGENTS, CLAUDE, PLAN, TODO

## Done (cont.)
- [x] Feature A — auto-mode suspected wrong-direction soft flag (`suspect_direction`)
      — v19/18/17, opt-in `flag_suspect_direction`, E2E-tested
- [x] Feature B — no-schedule soft flag (`no_schedule`, own-schedule check, deduped)
      — v19/18/17, opt-in `flag_no_schedule`, E2E-tested
- [x] Digest email: enable/disable toggle (`enable_review_digest`) + customizable
      subject/intro (`review_digest_subject` / `review_digest_intro`) — v19/18/17
- [x] Large E2E harness (all modes, multi-company + branches, static/flex/no
      schedule, pyzk/adms/hybrid, ~2.5k punches, chatter, mail) — PASS on v19/18/17
      (script: /tmp/dotbd_e2e_test.py)

## Backlog
- [ ] Plan 2 port to v16 (odoo16ce) and v15 (odoo15ce)  — use `<tree>`, `attrs=`
- [ ] Plan 2 port to odoo_18.0+e (Enterprise copy)
- [ ] Plan 1 — roster/shift schedule page
- [ ] Plan 3 — roster-driven auto-close + off-schedule flag

## Notes
- Runtime test script: `/tmp/dotbd_plan2_test.py` (pipe into `odoo shell`).
- Per-version gotchas + commands: see `AGENTS.md`.

## Done (Roster v2 — 2026-07-19)
- [x] Roster v2 — shift-template weekdays + Flexible flag, "By Shift Template Days" generator, template-named Working Schedule (night stitched), duty-roster GRID export (XLSX + PDF) — v15–v19, runtime-tested (/tmp/dotbd_roster_grid_test.py)

## Done (HR pack v3 — 2026-07-20)
- [x] Review-form flag details + over-max-late flag (`flag_over_max_late`) + Review History Report (XLSX/PDF) + attendance_mode tracking — v15–v19, tested
