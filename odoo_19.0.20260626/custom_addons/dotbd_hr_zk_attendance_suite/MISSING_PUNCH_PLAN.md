
### HR pack v3 — form details, over-max-late flag, history report, mode audit ✅ (v15–v19, tested)
User batch (2026-07-20), all opt-in, payroll untouched:
- **Review form details**: `view_attendance_form_review` now also injects into
  `//sheet`: warning alert with `dotbd_flag_note` when pending + a
  "Missing-Punch Review" group (reason, close type, note, original in/out,
  reviewed by/on). ≤16 uses attrs; v15 mr-1.
- **Over-max-late flag** (`flag_over_max_late`, default OFF, needs
  `enable_hr_review`): in `create_late_check_in_records`, a check-in later than
  Maximum Late Time still creates NO late.check.in (no money — unchanged), but
  is flagged reason `over_max_late` (new selection value) + employee chatter
  note. Only first punch of day, never re-flags handled records. Settings note
  added in the Attendance Review block.
- **Review History Report** (`wizard/dotbd_review_report.py` + views):
  `dotbd.review.report` wizard — date range, employees/departments, status
  filter (all/pending/approved/corrected), group by employee/department/date;
  **XLSX** (grouped, summary header) + **PDF** (`report_review_history`,
  landscape, AbstractModel) via menu Attendance → Review History Report
  (seq 92). Access rows for attendance admin+manager.
- **Mode-reset mystery SOLVED**: the "Assumed Check-In" flags are only produced
  by the TRADITIONAL processing paths → the device really was in traditional
  mode for a while. No code resets the mode on upgrade; the likely path is ADMS
  auto-registration (creates the device with default mode='traditional') after
  a serial re-handshake, or a manual change. Fix: `attendance_mode` now has
  **tracking=True** so every change is logged in the device chatter.
- Test `/tmp/dotbd_review_report_test.py` — PASS all 5 (300-min late → no
  penalty + flagged; toggle-off → not flagged; report groups/XLSX/PDF;
  v15 `_render_qweb_pdf(res_ids)` signature branch).

### Shift-as-Timetable redesign ✅ DONE (v15–v19, tested)
Client (restaurant/hotel/company): the Shift Template should BE the timetable and
OWN its employees; assigning employees creates ONE shared Working Schedule named
after the SHIFT (not per-employee "Roster: X"), auto-assigns it, and auto-rosters.
Confirmed reversal of the earlier per-employee "never touch shared calendar" design.
- `dotbd.shift.template.line` (NEW): weekly timetable block — dayofweek, day_period
  (morning/afternoon/**break**), hour_from/to. `is_break` lines are UNPAID GAPS
  (not written to the calendar → the gap between morning-end and afternoon-start).
  Line create/write/unlink call `template._sync_shift()` (guarded by ctx
  `dotbd_shift_sync` so template writes don't double-sync).
- `dotbd.shift.template` gains: `use_timetable`, `line_ids`, `employee_ids`
  (m2m), `resource_calendar_id` (the shared calendar it owns), `employee_count`,
  `horizon_days` (roster look-ahead, default 30), `auto_sync`. Smart button
  `action_view_employees`. `_active_weekdays()`/`_roster_hours_by_weekday()` now
  read the timetable when detailed.
- Sync engine `_sync_shift(previous_emp_ids)`: `_sync_calendar` (build/rename the
  shared resource.calendar from timetable, flexible-calendar where supported),
  assign it to every employee, revert REMOVED employees to the company default
  (`_default_company_calendar`) + delete their future roster lines (only if not on
  another shift), `_generate_roster` (today..+horizon on the shift weekdays).
  create/write override triggers it (write diffs employee_ids for removals).
  GOTCHA FIXED: create returned records still carrying ctx flag → later line edits
  skipped resync. Fix: `records = records.with_env(self.env)` before sync.
- hr.employee: computed `dotbd_shift_template_id` ("Current Shift", search-based)
  shown on employee form (after device_id_num). Smart button count on template.
- Test `/tmp/dotbd_shift_test.py` (all 5 PASS): timetable+break→2 calendar blocks,
  shared calendar named after shift, assign→schedule+roster, edit line→propagates
  to all employees, add emp, remove emp→revert to Standard 40h + drop future
  roster, current-shift compute, rename→calendar renamed. NOTE: v15 env has no
  `invalidate_all` (use `env.cache.invalidate()`); test branches on hasattr.
- Existing Generate Roster wizard + per-employee `_sync_roster_calendars` kept
  (secondary path); shift-template flow is now primary. Port: model+wizard
  version-agnostic; views <list>→<tree> ≤17, invisible→attrs + column_invisible→
  invisible="1" ≤16; employee view anchors on employee_type (≤18) vs
  identification_group (v19).
