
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

### Shift roster v2 — per-employee dates + Generate button + export ✅ (v15–v19, tested)
Client: from the shift, roster multiple employees with per-employee Start/End dates,
a Generate button, global date fallback, roster smart button, and PDF/XLSX from
the shift. Generation is now MANUAL (button), not auto-on-assign (user chose).
- NEW `dotbd.shift.assignment` through-model (template_id, employee_id, date_from,
  date_to, company_id related; unique(template,employee)). Template's
  `employee_ids` is now COMPUTED from `assignment_ids` (non-stored!). Assigned
  Employees tab = editable list of employee+start+end.
- Template gains `roster_date_from/to` (global), keeps `horizon_days` (last
  fallback), `roster_count` (compute), smart buttons Employees + Roster, header
  buttons Generate Roster / Print PDF / Export XLSX.
- `_assignment_range(a)` = a.dates or global or today..+horizon.
  `_generate_roster_for_assignments()` REFRESHES: deletes this shift's lines per
  employee then recreates in range (so date/time edits reflect; skips days the
  employee already has via unique employee+date). `action_generate_roster` button.
- `_sync_shift` no longer generates roster (calendar assign + revert-on-remove
  only). GOTCHA: `employee_ids` is non-stored → CANNOT be used in search domains;
  the revert "still on another shift?" check and hr.employee current-shift compute
  now search `dotbd.shift.assignment` instead (was ValueError: Cannot convert
  employee_ids to SQL because it is not stored).
- `action_shift_roster_pdf/xlsx` reuse the grid report/`action_export_xlsx` scoped
  to `shift_template_id in self`. Assignment create/unlink trigger parent
  `_sync_shift` (ctx-guarded).
- MIGRATION post-migrate (versions bumped: v19 19.0.8.11.4, v18 18.0.5.11.4,
  v17/16/15 *.5.0.3): SQL moves old `dotbd_shift_tpl_emp_rel` rows into
  `dotbd_shift_assignment` (guarded by to_regclass, dedup). Same file per version.
- Test `/tmp/dotbd_assign_test.py` (all 5 PASS): assign→schedule set + NO roster
  until Generate; per-employee vs global range line counts; add emp + regen (no
  dup of existing); shrink date + regen refreshes; shift XLSX + PDF (v15
  `_render_qweb_pdf(res_ids)` branch); remove emp→revert + drop future roster.

### Night-shift timetable (To-Day column) + "Duty Roster" synonym ✅ (v15–v19)
- Template `night_shift` bool: when on (and Detailed Timetable on), the timetable
  shows a "To Day" column. A crossing block is ONE line, e.g. Sunday 21:00 →
  Monday 06:00. Line gains `dayofweek_to` + computed `crosses_midnight`
  (dayofweek_to != dayofweek OR hour_to <= hour_from). `_check_hours` allows
  hour_to <= hour_from only when a different To-Day is set. name shows "→ Monday".
- `_timetable_calendar_lines`: a crossing line splits into TWO calendar
  attendances — eve (start day, from→24:00, afternoon) + tail (To-Day, 0:00→to,
  morning). Break lines still skipped (unpaid gap). Roster: `_roster_hours_by_
  weekday` already yields (from,to)=(21,6) for the lone night line → roster line
  on the START weekday with crosses_midnight auto True (Plan-3 `_window_utc`
  handles crossing). Edits propagate via the existing line→parent resync.
- View: `night_shift` checkbox (invisible unless use_timetable); `dayofweek_to`
  column between From/To, `column_invisible="not parent.night_shift"` (v17 keeps
  it; v16/v15 → attrs `{'column_invisible':[('parent.night_shift','=',False)]}`).
- "Duty Roster" synonym (some regions don't use "roster"): menus
  `menu_dotbd_roster_root`/`_lines` → "Roster / Duty Roster"; report "Roster /
  Duty Roster (Grid)"; XLSX server action + file "Duty_Roster_*.xlsx".
- Test /tmp/dotbd_night_shift_test.py (all 5 PASS): Sun 21→Mon 06 splits to
  Sun 21-24 + Mon 0-6 (periods set), Tue morning+afternoon (break=gap), roster
  Sunday line 21→6 crosses, edit end 6→7 propagates to Mon calendar.

### Roster auto-refresh on shift-shape change ✅ (v15–v19)
Problem: after changing a shift's timetable/time, the existing roster stayed STALE
(user chose manual Generate, so it never updated) — confusing, and contradicted
the earlier "update roster when shift time changes" requirement.
Fix: `_sync_shift(refresh_roster=...)` now calls `_refresh_rostered_employees()`
which regenerates roster ONLY for employees who ALREADY have roster lines for the
shift (`_generate_roster_for_assignments(only_employee_ids=...)`). New/unrostered
employees still wait for the Generate button. Triggered on SHAPE changes
(`_SHAPE_TRIGGER`: line_ids, hours, night_shift, weekdays, roster dates, horizon,
flexible) via write(), and on timetable line create/write/unlink (`_touch_parent`
/ line unlink pass refresh_roster=True). Assignment add/remove does NOT refresh
(new emp waits for button; removed emp handled by revert). Test:
/tmp/dotbd_refresh_test.py — day shift 9 lines 09-13 → switch to Sun-night
20:00→06:00 → roster auto-refreshes to 3 Sunday crossing lines.

### Generate = every day in range + wizard→assignment sync + dup warning ✅ (v15–v19)
User: a shift assigned 27–31 Jul must roster ALL 5 days per employee (not only the
timetable weekdays).
- `_generate_roster_for_assignments` now creates a roster line for EVERY day in
  [start,end] (per employee's dates → global → horizon). Hours per day = that
  weekday's timetable line if defined, else `_roster_default_hours()` (first
  non-break timetable line, or the simple Start/End). Night crossing preserved.
  Still skips a day the employee already has (unique employee+date).
- Duplicate assignment: new `@api.constrains('template_id','employee_id')` raises
  a friendly ValidationError ("… already created — change their dates from the
  Assigned Employees tab"), plus the SQL unique constraint message updated to
  match. (Fires on save/flush.)
- Generate-Roster WIZARD `_sync_assignments()`: on generate it adds the selected
  employees to each involved shift's Assigned Employees (with the wizard date
  range), created with dotbd_shift_sync ctx then one `_sync_shift()` per template;
  if any employee is already on a shift it raises a combined UserError warning
  (manage from the template). `_involved_templates()` = template_ids / weekly
  mon..sun / rotation_template_ids.
- Test /tmp/dotbd_everyday_test.py (all 5 PASS): Mon-only night timetable + range
  27–31 Jul → 5 lines all 20:00→06:00 crosses; dup assignment blocked; wizard
  creates assignment then warns on re-add. NOTE: dup fires on flush → test uses
  env.cr.savepoint() + flush.

### Archive roster on employee removal (keep history) ✅ (v15–v19)
User: removing a person from a shift should archive their roster (viewable logs),
not delete it, and revert their working schedule.
- roster.line gains `active` (default True). On removal, `_sync_shift` revert now
  ARCHIVES future lines (`write({'active': False})`) instead of unlink. Working
  schedule still reverts to company default.
- The plain unique(employee_id, date) constraint is REPLACED by a PARTIAL unique
  index (active only) via `DotbdRosterLine.init()` — drops the old constraint,
  creates `dotbd_roster_line_active_emp_date_uniq ... WHERE active`. So archived
  history may repeat (employee,date) and re-adding + regenerating never collides.
- Search view: new "Archived (Removed Employees)" filter (active=False). Version
  bumped (v19 19.0.8.11.6 etc.) — new `active` column = schema change.
- Test /tmp/dotbd_archive_test.py (all 5): remove emp → 0 active + 5 archived,
  reverted; e0 unaffected; re-add + regen → new active lines, old archived kept.

### ZK-ID in reports + bulk multi-select + UI polish + index.html ✅ (v15–v19)
- Roster grid XLSX + PDF now include the **ZK Device User ID** (`device_id_num`):
  XLSX adds a "ZK ID" column (col 1, dates shift to col 2, freeze at col 2);
  `_roster_matrix_data` rows carry `zk_id`; PDF template adds a ZK ID column.
- Shift template **bulk add**: `quick_employee_ids` Many2many (rel
  dotbd_shift_quickadd_rel) + `@api.onchange` drops the picked employees into
  assignment_ids (with global dates) then clears the box. Widget many2many_tags on
  the Assigned Employees tab.
- UI polish: shift form gets an oe_title name + a "Flexible" web_ribbon
  (bg_color text-bg-info; v15 → bg-info); Generate-Roster wizard restructured
  (title + Who&When / Options / Pattern groups).
- index.html: new full-width "Shift Templates run the Roster (v2)" card covering
  timetable/night/per-employee dates/generate/every-day/multi-select/archive/
  ZK-id/Duty-Roster. Copied to all 5.
- Test /tmp/dotbd_ui_test.py (all 5): quick-add onchange, ZK id in matrix/XLSX/PDF.
  v15 web_ribbon uses bg-info + me-2→mr-2; PDF render signature branch for v15.
### Night-shift-safe auto-close — no more 23:59 on overnight shifts ✅ (v15–v19)
User (Rafiur, night worker on "Ramadan IT Schedule" 21:00→06:00): checking out in
the morning wrongly closed the record at the PREVIOUS night's 23:59. Auto-close
must consult the employee's schedule; if the shift crosses midnight it must NOT
end-of-day it — check-out belongs to the NEXT day; and a forgotten check-out that
is only noticed at the next evening's check-in must auto-close at the real shift
end + flag for HR review. All four modes (auto, traditional, auto-per-day,
traditional-per-day) handled.

Root cause: the night-safe paths already existed but were gated behind the global
opt-in switches `enable_night_per_day` / `enable_auto_close`, which are OFF on the
live system — so the naive `_auto_close_stale_per_day` 23:59 sweeper ran.

Fix (models/biometric_device_details.py) — night handling is now AUTOMATIC, driven
by the employee's real schedule, independent of those switches:
- New `_definite_night_window(emp, ci)` — returns the (start,end) window ONLY when
  the punch belongs to a genuine crossing-midnight roster line OR fixed working
  schedule. Flexible / no-schedule employees always yield None, so day workers are
  never misdetected.
- `_perday_group_boundaries`: dropped the `enable_night_per_day` gate — night
  grouping now fires whenever a real overnight schedule exists (9 PM–6 AM = ONE
  record across two calendar days).
- `_auto_close_stale_per_day(..., now_ref)`: night guard — while an overnight shift
  is still running (or just ended, within grace) the record is LEFT OPEN so the
  morning punch closes it; once its real end passed unclosed, it closes at the
  next-day shift end + flags `missing_check_out`. Day workers keep classic 23:59.
- `_auto_close_stale_shift` (auto/traditional): a DEFINITE schedule (roster/fixed,
  incl. overnight) is now always closed at its real end automatically; the
  fabricated fallback (flexible/no-schedule, guessed from max_shift_hours) stays
  gated behind `enable_auto_close`.
- No new fields (logic only). Versions bumped (v19 19.0.8.11.7, v18 18.0.5.11.7,
  v17/16/15 *.0.6). Payroll untouched.

Test /tmp/.../night_test.py (v19, switches OFF, HR review ON, tz Asia/Dhaka):
- S1 night 21:05→06:10 = ONE record 27→28, NOT auto_eod. ✓
- S2 per-day forgot-checkout → d27 closed at next-day 00:00 UTC (06:00 local) +
  flagged missing_check_out; new d29 record. ✓
- S3 same in auto mode. ✓
- S4 regression: pure day shift still closes same calendar day. ✓---

## Overtime check-out fix (night shift crossing scheduled end)

Problem: a night-shift worker (e.g. Wed 20:00 → Thu 06:00) who leaves in
overtime — punching out at 08:00 — was auto-closed at 06:00 and flagged
`missing_check_out`, and the 08:00 punch became a stray new check-in. False
close.

Fix (`biometric_device_details.py`, all modes — auto, traditional, auto-per-day,
traditional-per-day):
- `_get_overtime_grace_hours()` — new; param
  `<module>.auto_close_overtime_grace_hours` (default 6h). No settings field.
- `_punch_begins_new_shift()` — is a punch at/near the START of a later DEFINITE
  shift? For roster-driven staff it consults the ROSTER ONLY, so a company-default
  day calendar can't make an 08:00 overtime punch look like a day-shift start.
- `_punch_is_overtime_checkout()` — punch after the scheduled end, within the
  grace, and NOT a new shift → treat as this shift's real check-out.
- `_auto_close_stale_shift` / `_perday_group_boundaries`: keep the record OPEN for
  an overtime punch so it pairs as the real check-out (no fabrication, no flag).
- `_close_open_record_at_shift_end`: real-punch search widened to shift_end +
  overtime_grace so a genuine late punch is used as the check-out.

Behaviour: overtime out (08:00) → one record 20:00→08:00, no flag. Forgot
check-out then next shift / another day → old record closed at scheduled end +
flagged `missing_check_out`, new punch starts fresh. Employees with no roster fall
back to the working schedule; only truly unscheduled staff keep the 23:59 close.

Same fix ported to dotbd_hr_hikvision_attendance_suite (attendance logic is now at
parity with ZK; only the device protocol differs).

Tested S1–S6 on ZK v15/v16/v17/v18 and Hikvision v19 (all shell-runtime PASS):
overtime (auto/per-day/traditional), forgot→next-night, forgot→later-day,
normal within-shift. No new fields. Payroll untouched.
