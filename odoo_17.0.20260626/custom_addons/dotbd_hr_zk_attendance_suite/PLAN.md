# PLAN.md — dotbd_hr_zk_attendance_suite roadmap

Master plan. Detail for the missing-punch work is in `MISSING_PUNCH_PLAN.md`.
Task board is in `TODO.md`.

## Context: how attendance is built
Raw device punches (pyzk pull or ADMS/API push) are stored first in
`zk.machine.attendance` (with `punching_time` + device `punch_type`), then paired
into `hr.attendance` by one of four modes (`attendance_mode` on the device):
`auto`, `auto_per_day`, `traditional`, `traditional_per_day`.
- **auto** modes: decide check-in vs check-out by open-record STATE (ignore the
  device In/Out button, which employees press wrong).
- **traditional** modes: use the device In/Out button (`punch_type`).

## Plan 2 — Missing-punch HR review ✅ DONE (v19/18/17, runtime-tested)
Never silently fabricate a time into payroll. Use real data when possible, else
flag for HR. Opt-in via `enable_hr_review`. Details + test matrix in
`MISSING_PUNCH_PLAN.md`. Payroll untouched.

## Feature A — Auto-mode missing-check-in soft flag ⏳ NEXT
In auto/auto_per_day, when a lone punch becomes a new check-in but the RAW punch's
device `punch_type` says "check-out", it is probably a forgotten check-in. Create
it as normal but **soft-flag** ⚠️ (reason `suspect_direction`) for HR — a hint,
not a decision (auto mode still doesn't trust punch_type to pair). Off by default
(some devices send meaningless punch_type). Works only where the device sends a
real In/Out marker; otherwise it simply never fires (safe).

## Feature B — No-schedule soft flag ⏳ NEXT
Working schedule is not mandatory. If enabled, when an employee with NO
`resource.calendar` (and no roster) is processed/auto-closed, soft-flag ⚠️
(reason `no_schedule`) so HR adds a schedule. Non-blocking. Gated behind
`enable_hr_review` + a sub-toggle, default OFF.

## Plan 1 — Roster / shift schedule page ⏳ later
Assign employees to shift templates with date ranges + rotating cycles. Generate
a PER-EMPLOYEE resource.calendar (never overwrite shared calendars). List/calendar
views, PDF+xlsx export, history, employee smart button.

## Plan 3 — Roster-driven auto-close & off-schedule flag ⏳ later (needs Plan 1)
`_get_employee_shift_window` consults the roster (and Enterprise `planning.slot`)
before resource.calendar. Auto-close at rostered end + flag. Flexible/hourly close
on last real punch. Reliable missing-check-in detection (a lone punch near the
rostered shift END = probable forgotten check-in). Optional "off-schedule punch"
flag: a check-in far outside the expected window → ⚠️ for HR (the "checks in at
7 PM for a 9 AM shift" case).

## Version port status (Plan 2)
19.0 ✅ | 18.0 ✅ | 17.0 ✅ | 16.0 ⏳ | 15.0 ⏳ | 18.0+e (EE copy) ⏳
