# Missing-Punch Handling — Roadmap (Plans 1–3)

Handling of forgotten check-in / check-out punches for ZKTeco devices, which
only log raw punches and never pair them. Split into three plans.

## Plan 2 — HR Review of fabricated attendance ✅ (v19 done + runtime-tested)

**Goal:** never silently fabricate a check-in/out into payroll. Use real data
where possible, otherwise flag for HR.

### What it does
- **Missing check-out** (Scenario A): auto-close first tries the employee's
  **last real device punch** (`_find_last_real_punch`); only if none exists does
  it fall back to shift-end / 23:59 and flag the record.
- **Missing check-in** (Scenario B, a lonely check-out in traditional modes):
  creates the record with a **placeholder check-in**
  (`_guess_check_in_for_orphan_checkout`) and flags it.
- **Attendance Review page** with Approve / Correct (edit) / Re-open, reason
  filters, grouping. **Bulk approve** server action. **Daily HR digest email**.
- **Audit trail**: `dotbd_original_check_in/out`, `dotbd_reviewed_by/on`.
- **Employee chatter note** on flag + correction (not on hr.attendance — keeps
  the high-volume table lean).
- **Opt-in** via Settings → *Attendance Review (Missing Punches)*
  (`enable_hr_review`). Off ⇒ legacy behaviour. **Payroll untouched.**

### Runtime test results (odoo19ce, shell)
| Case | Result |
|---|---|
| A: forgot checkout, no punch | `auto_shift_end` / `missing_check_out` / pending ✅ |
| A2: forgot checkout, real punch exists | `auto_last_punch`, check_out = real punch, NOT flagged ✅ |
| B: orphan checkout | placeholder check-in < check-out, `assumed_check_in` / `missing_check_in` ✅ |
| Approve | flag cleared, state approved, auditor stamped ✅ |
| Correct via HR edit | state corrected, auditor stamped ✅ |
| Digest cron | runs OK ✅ |

Module upgrades clean on odoo19ce (exit 0); review menu + digest cron created.

### Key code (v19)
- `models/hr_attendance.py` — fields (`dotbd_close_type`, `dotbd_flag_reason`,
  `dotbd_needs_review`, `dotbd_review_state`, `dotbd_flag_note`,
  `dotbd_original_check_in/out`, `dotbd_reviewed_by/on`, `dotbd_flag_badge`);
  `action_dotbd_approve`, `action_dotbd_reset_review`, `write` (auto "corrected"),
  `_dotbd_post_employee_note`, `_cron_dotbd_review_digest`.
- `models/biometric_device_details.py` — `_is_hr_review_enabled`,
  `_flag_attendance`, `_find_last_real_punch`,
  `_guess_check_in_for_orphan_checkout`, `_create_orphan_checkout_record`; wired
  into `_close_open_record_at_shift_end`, `_auto_close_stale_per_day`,
  `_process_traditional_attendance`, `_process_traditional_per_day_attendance`.
- `models/res_config_settings.py` — `enable_hr_review`.
- `views/hr_attendance_views.xml` — review list/search/form, menu, bulk action,
  flag column.
- `views/res_config_settings_views.xml` — settings block.
- `data/ir_cron_biometric.xml` — digest cron.

### v19-specific gotchas found & fixed
- `res.groups.users` → **`user_ids`** in v19 (digest recipients).
- Search-view `<group expand="0">` invalid in v19 — use bare `<filter>`s.
- Context flags `dotbd_sync` / `dotbd_reviewing` prevent the sync engine and the
  approve path from being mis-tagged as HR corrections.
- Auto mode can't tell a lonely check-out from a check-in (no punch type), so
  Scenario B placeholder logic only applies to the **traditional** modes.

## Feature A/B + digest mail ✅ DONE (v19/18/17, E2E-tested)
- **Feature A** (`flag_suspect_direction`, default OFF): in auto modes, if a lone
  punch becomes a check-in but the RAW device `punch_type` says check-out,
  soft-flag `suspect_direction` (hint via `_raw_punch_type_at`, no re-pairing).
- **Feature B** (`flag_no_schedule`, default OFF): flag employees with no
  PERSONAL work schedule (`_employee_has_own_schedule`, ignores company fallback),
  reason `no_schedule`, one open reminder per employee (deduped).
- **Digest email**: `enable_review_digest` (default ON) toggles the daily mail;
  `review_digest_subject` (supports `{count}`) + `review_digest_intro` customize it.
- **Large E2E**: ~2.5k punches, 8 companies + 12 branches, 15 devices, all 4 modes,
  pyzk/adms/hybrid, static/flex/no schedules, multi-company employees — all PASS,
  incl. dedup, OdooBot chatter notes, and mail enable/disable + custom subject.

## Feature A — Auto-mode missing-check-in soft flag ✅ (done — see above)
Auto modes ignore the device In/Out button when pairing (employees mispress it).
But the RAW punch in `zk.machine.attendance` still carries `punch_type`. When a
lone punch becomes a NEW check-in yet its raw `punch_type` says check-out, it is
probably a forgotten check-in → **soft-flag** it (reason `suspect_direction`) for
HR, without changing the pairing. Off by default; never fires where the device
sends no meaningful punch_type (safe). Wire into `_process_auto_attendance` and
`_process_auto_per_day_attendance`.

## Feature B — No-schedule soft flag ⏳ (next)
Working schedule is optional. When an employee with no `resource.calendar` (and no
roster) is processed/auto-closed and the toggle is on, soft-flag (reason
`no_schedule`) so HR adds a schedule. Non-blocking. Gated behind `enable_hr_review`
+ a sub-toggle, default OFF.

## Night-Shift Safe Per-Day pairing ✅ DONE (v15–v19, tested)
Problem: in the two Per-Day modes a 10 PM–5 AM shift split at midnight (first
record closed at 23:59, exit started a second record). Fix: opt-in setting
`enable_night_per_day`. When on, Per-Day modes group by the employee's NIGHT
shift window (crosses midnight) taken from the **Roster OR the fixed Working
Schedule** (stitches the evening `…–24:00` + next-day `00:00–…` calendar lines,
see `_calendar_night_window`), via `_get_definite_shift_window` /
`_perday_group_boundaries`. Flexible/no-schedule employees are left on
calendar-day grouping (no false night detection). Auto & Traditional modes were
already night-safe. Default OFF = unchanged. Test: `/tmp/dotbd_night_test.py`
(roster + working-schedule paths, all 5 versions → one record closing at 05:00).
Device form has a "Which mode?" note; settings note explains the toggle.

## Plan 1 + Plan 3 — Roster ✅ DONE (v15–v19, runtime-tested)
- Models: `dotbd.shift.template` (night-shift aware), `dotbd.roster.line`
  (employee+date+shift, unique/day, history kept), `dotbd.roster.generate`
  wizard (weekly pattern + rotating A/B cycle, skip weekends, overwrite).
- Views: templates, roster list + **calendar** + form, generator, menus under
  Attendance → Roster, employee **Roster smart button**, **XLSX export**
  (server action; avoids PDF batch/wkhtmltopdf limit).
- Settings: `enable_roster`, `roster_sync_calendar` (per-employee calendar,
  never shared), `flag_off_schedule` + `off_schedule_margin_hours`.
- **Plan 3 integration** (`biometric_device_details.py`): `_get_roster_window`
  consulted FIRST in `_get_employee_shift_window` (then Enterprise
  `planning.slot`, then resource.calendar). Orphan placeholder uses rostered
  start. New `off_schedule` flag reason via `_maybe_flag_off_schedule` wired
  into all 4 check-in creates. `_sync_roster_calendars` builds per-employee
  calendars.
- Tested (`/tmp/dotbd_roster_test.py`) on all 5: shift window from roster,
  auto-close at rostered end, off-schedule flag, night-shift midnight crossing,
  weekly + rotating generation, XLSX export, calendar sync. All PASS.
- Port notes: view_mode `list`→`tree` and `<list>`→`<tree>` for ≤17; `attrs=`
  for ≤16; settings `o_setting_box` divs for ≤16; roster models are
  version-agnostic. index.html "What's New" section added (all versions).

## Plan 1 — Roster / shift schedule page ✅ (done — see above)
- Assign employees to shift templates with date ranges and rotating cycles.
- Safe working-schedule sync: **per-employee** resource.calendar (never
  overwrite shared calendars).
- List/calendar views, PDF + xlsx export, history, employee smart button.

## Plan 3 — Roster-driven auto-close ⏳ (depends on Plan 1)
- `_get_employee_shift_window` consults roster (and Enterprise `planning.slot`)
  before resource.calendar. Auto-close at rostered end + flag. Flexible/hourly
  employees close on last real punch. No-schedule fallback + admin affordance.

## Version port status (Plan 2 + Feature A/B + mail toggle/customization)
| Version | Status | DB tested |
|---|---|---|
| 19.0 (odoo_19.0.20260626) | ✅ done + E2E-tested | odoo19ce |
| 18.0 (odoo_18.0.20260626) | ✅ done + E2E-tested | odoo18ce |
| 17.0 (odoo_17.0.20260626) | ✅ done + E2E-tested | odoo17ce |
| 16.0 (odoo_16.0) | ✅ done + E2E-tested | odoo16ce |
| 15.0 (odoo_15.0) | ✅ done + E2E-tested | odoo15ce |

Large E2E (`/tmp/dotbd_e2e_test.py`) PASS on all 5: ~2.5k punches, 8 companies +
12 branches, 15 devices, all 4 modes, pyzk/adms/hybrid, static/flex schedules,
multi-company employees, dedup, OdooBot chatter, mail enable/disable + custom
subject. On ≤16 `resource_resource.calendar_id` is NOT NULL, so "no-schedule"
employees can't exist — Feature B is a correct no-op there (test shows N/A).

Note: odoo_18.0+e (EE) is a SEPARATE copy of the v18 module — not yet ported.

### v15/v16 port specifics (from their own CLAUDE.md)
- Use `attrs="{'invisible': [...]}"` not `invisible="expr"`; `<tree>` not `<list>`.
- No `column_invisible` — hide columns with `invisible="1"`.
- No `<tree>`-header buttons — row buttons + form-header (via `//sheet` before).
- Settings use `o_setting_box` div layout, not `<setting>`/`<block>` tags.
- v15 backend is Bootstrap 4 (`ml-*`/`mr-*`, not `ms-*`/`me-*`).
- Both keep their own CLAUDE.md/AGENTS.md — do not overwrite.

### Per-version gotchas found while porting
- **v19**: `res.groups.users`→`user_ids`; search `<group expand=>` invalid;
  `from odoo import registry` gone; `employee_type` moved to hr.version. The v19
  module in the folder was the newer 8.x codebase (already fixed the registry
  import). v19 base installs on Community without payroll.
- **v18**: base installs clean on Odoo 18. `hr.payslip`/`hr.contract` missing
  comodels are non-fatal WARNINGS in v18 (fatal in v19). `employee_type` still on
  hr.employee. Uses `<list>` view type (introduced in Odoo 18).
- **v17**: **NO `<list>` view type** — must use `<tree>` and `view_mode="tree,form"`.
  v17 also REQUIRES every field referenced in `decoration-*` / `invisible`
  modifiers to be explicitly present in the view (add them `column_invisible="1"`
  / `invisible="1"`). v17 base attendance form has **no `<header>`** — create one
  via `//sheet position="before"` (v18/v19 have a header, use `//header inside`).
- `res.groups` field is `users` (not `user_ids`) in ≤18 — digest falls back via
  `'user_ids' in group._fields`. Works on 17/18/19.

### Porting notes (v15–v16, still pending)
- Views: `<list>`→`<tree>`; `invisible=`/`column_invisible=` modifiers → `attrs="{...}"`.
- Same "fields must be present for modifiers" rule as v17.
- Verify `group_hr_manager` / `group_hr_attendance_manager` xml ids per version.

## Roster v2 — Template weekdays + duty-roster grid export ✅ DONE (v15–v19, tested)
Follow-up to Plan 1 (user request 2026-07-19):
- **Shift templates now declare their weekdays.** New fields on
  `dotbd.shift.template`: `is_flexible` (on-demand/hourly — no fixed days/times,
  excluded from the Working-Schedule sync) and 7 booleans `work_mon..work_sun`
  (+ computed `weekday_label`, helper `_active_weekdays()`). Static shifts tick
  the days they cover; flexible shifts skip days entirely.
- **New generator mode `template`** (now the default): "By Shift Template Days".
  Pick one/more static templates; each is applied on the weekdays ticked on the
  template itself (`_template_for` → `_active_weekdays()`). Weekly-pattern &
  rotation modes unchanged.
- **Working-Schedule sync fixed** (`_sync_roster_calendars`): lines are now named
  after the **shift template** (was "Roster 0/1/2…"), the day period is derived
  (morning if start < 13:00 else afternoon), **night shifts are stitched**
  (evening →24:00 line + next-weekday 00:00→end tail) instead of truncating, and
  **flexible shifts are skipped** (no fixed hours to push). Every rostered weekday
  now appears — "missing days" earlier were simply days that were never rostered.
- **Duty-roster GRID export** (like classic staff-duty-roster templates):
  `_roster_matrix` / `_roster_matrix_data` build employees-as-rows ×
  dates-as-columns; `action_export_xlsx` rewritten to that grid (freeze panes,
  header band, night "+1" marker); NEW **PDF** report
  `action_report_dotbd_roster` (QWeb `report_roster_grid`, landscape paperformat,
  AbstractModel `report.dotbd_hr_zk_attendance_suite.report_roster_grid`) bound to
  the list Print menu; `action_print_pdf()` helper.
- Test `/tmp/dotbd_roster_grid_test.py` — PASS on all 5 (14 lines Mon-Fri Day /
  Sat-Sun Night, 9 stitched calendar lines named by template, grid XLSX + ~14 KB
  PDF). v15 `_render_qweb_pdf` takes `(res_ids)` not `(ref, res_ids)`.
- Port notes: model + wizard are version-agnostic (wizard view_mode list→tree for
  ≤17). Views: `<list>`→`<tree>` for ≤17; `invisible="…"`→`attrs="{…}"` for ≤16.

### Roster v2.1 — Flexible = days + total hours (no fixed clock) ✅ (v15–v19)
Refinement of the Flexible flag (user: flexible must still have WEEKDAYS and a
TOTAL HOURS target, just no fixed start/end):
- `dotbd.shift.template`: new `flex_hours` ("Total Hours / Day"); `is_flexible`
  now KEEPS the weekdays (form hides start/end, shows Total Hours + Days).
  `_active_weekdays()` returns ticked days for flexible too; `weekday_label`
  shows "Mon…Fri · flexible 8h".
- `dotbd.roster.line`: new `is_flexible` + `flex_hours` (set from template in the
  onchange & generator; flexible lines store hour_from/to = 0). `crosses_midnight`
  forced False for flexible. Grid cell shows "Flexible 8h". `_find_for_checkin`
  skips flexible lines (no fixed window → close on last real punch).
- Generator: flexible templates are now allowed in "By Shift Template Days"
  (domain filter removed); they generate flexible lines on their weekdays.
- `_sync_roster_calendars`: purely-flexible worker → a FLEXIBLE resource.calendar
  (flexible_hours=True, hours_per_day = avg target) — ONLY where the field exists
  (v18/v19; v17 has only hours_per_day; v16/v15 have neither → schedule left as-is
  and auto-close still uses last punch). Mixed static+flexible → normal calendar,
  flexible days carry no clock line. Guarded via `'flexible_hours' in Cal._fields`.
- Tests: /tmp/dotbd_flex_test.py (all 5 PASS) + grid test still PASS.

### Dashboard Roster KPIs + Review button ✅ DONE (v15–v19, tested)
User: show roster on the Attendance dashboard as KPIs; add an Attendance Review
button + KPI.
- Controller `controllers/attendance_main_dashboard.py`, route
  `/attendance/main/dashboard/data`: new helpers `_roster_kpis(today, dept_filter,
  employee_id, user_tz)` → {rostered, on_shift, present, missing, off_schedule,
  night, flexible} (gated by `enable_roster`; on_shift checks today+yesterday
  windows for night roll-over, skips flexible; present = rostered emps punched-in
  today; off_schedule = punched-but-not-rostered) and `_review_kpi(dept_filter,
  employee_id)` → {pending} (gated by `enable_hr_review`, counts
  `dotbd_needs_review=True`). Both return {'enabled': False} when their feature is
  off so the client hides the row. Added `'roster'` + `'review'` to the response.
- OWL component `static/src/components/attendance_dashboard/*`: new **Today's
  Roster** stat row (7 cards, `state.roster.enabled`), **Needs Review** card +
  **Attendance Review** button (`state.review.enabled`); `openRoster()` opens the
  roster list filtered to today, `openReview()` opens
  `action_hr_attendance_review`. SCSS: new icon colours + clickable card hover.
- Additive & version-safe: controllers are line-identical across versions (only
  route type json vs jsonrpc, untouched); JS/XML/SCSS edits reuse existing
  patterns (`o_att_stat_card`, `useService("action")`, `_t`). Test:
  /tmp/dotbd_roster_kpi_test.py (unit-tests both helpers via a patched request) —
  PASS on all 5 (rostered 3 / on_shift 1 / present 1 / missing 2 / off 1 / night 1
  / flexible 1; review pending 1). NOTE: the controller module does
  `from odoo.http import request`, so in shell tests patch
  `<module>.request`, not `odoo.http.request`.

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
---

## Night-shift "late" false positive fix (huge false late minutes)

Problem: an employee with a night shift (e.g. 21:00->06:00) who checked in
exactly ON TIME still showed enormous "late" minutes (e.g. 1320 min = 22h) and
wrong Late/Extra numbers on Biometric Attendance Insights. Root cause:
`_compute_late_check_in` picked the schedule line with the globally smallest
`hour_from` for the weekday — but a night-shift weekday also carries an
early-morning "tail" line (00:00->06:00, the roll-over of the PREVIOUS night's
shift), so `min(hour_from)` always grabbed 00:00 as "the start" instead of the
real 21:00/22:00 start, making every on-time night check-in look ~21h late.

Fix (`hr_attendance.py`): new `_dotbd_select_shift_line(day_schedules,
check_in_hour)` — picks the line whose window actually CONTAINS the check-in
(preferring the latest-starting match, i.e. the current shift, not the
roll-over tail); falls back to the next upcoming line (early arrival -> not
late) or the latest-starting line. `_compute_late_check_in` now calls this
instead of `min(...)`.

Verified (odoo shell, Asia/Dhaka calendar w/ both an evening-start line and a
00:00-06:00 tail line on the same weekday, matching the client's "Ramadan IT
Schedule"):
- On-time night check-in (21:00 vs 21:00 start) -> late = 0 (was 1320+).
- +7 min late -> late = 7. -30 min early -> late = 0. +60 min late -> late = 60.
- Regular day-shift check-in (unaffected) -> still correct (5 min late test).

Also confirmed separately: "Worked Hours" (native Odoo duration) was already
correct; "Extra Hours" / overtime badges in the Insights screen are Odoo's
native overtime engine — the module's own payroll `worked_hours` figure (what
actually drives pay) is unaffected either way. Payroll untouched.

Ported to dotbd_hr_hikvision_attendance_suite (same fix, same test, verified
on installed v19). Versions bumped: ZK v19 19.0.8.11.9, v18 18.0.5.11.9,
v17/16/15 *.0.8; Hikvision all versions *.2.1.6.
---

## Crescent Syndicate feedback batch (Dashboard + Report Wizard + Raw Log)

Five client-reported issues, fixed and ported to ZK + Hikvision, all 5 versions:

1. **Work Location cascading filter** (Dashboard): new Work Location dropdown
   above Department. Picking a location narrows Department to only depts with
   employees there, and Employee to only that location's staff — same cascade
   pattern as the existing "Others (No Department)" sentinel. Backend: new
   `work_location_id` param threaded through every domain in
   `/attendance/main/dashboard/data` (today counts, monthly calendar, late,
   leave, roster KPIs, review KPI). Uses core `hr.work.location` +
   `hr.employee.work_location_id` (present on all 5 Odoo versions; v19 exposes
   it as a related field through `version_id`, same field name works
   identically in `search_read`/domains on every version).
2. **Employee search box** (Dashboard): the plain `<select>` (hundreds of
   names, unusable) replaced with a type-to-filter combobox (matches name OR
   device ID), built in OWL — no external library. Respects the
   Location→Department cascade already applied.
3. **Device Source filter silently ignored** (Report Wizard, Anomaly + Late
   Check-in report types only — Summary/Detailed already filtered correctly):
   both now call `_build_device_map()` and drop rows whose day has no punch
   from the selected device(s), matching Summary/Detailed behaviour.
4. **Regenerate report without closing the window**: "Generate Report" is now
   always visible (was `invisible` once a report existed, forcing Close +
   reopen to change filters). Added a second "Regenerate Report" button label
   for state=='done' and a hint line. Same handler both times — safe to call
   repeatedly.
5. **Raw Biometric Data log split columns**: `zk.machine.attendance` /
   `hikvision.machine.attendance` gained computed+stored `punch_date` (Date)
   and `punch_time` (Char HH:MM:SS), split from `punching_time` using the
   punch's own device timezone (falls back to company/user tz). List + search
   views updated: Punch Date, Punch Time, "Employee Code" (existing
   `device_id_num`, relabelled — no schema change there) and Employee Name are
   now separate columns instead of one combined Employee cell.

**Bug caught during porting:** a blind `cp` of the v19 controller to v18 would
have shipped `type='jsonrpc'` routes to servers that only understand the older
`type='json'` dispatcher (crashes every request) — caught by running a real
`-u` upgrade on `odoo18ce` (AssertionError at boot) before it went anywhere
near a client. Fixed by restoring the correct `type='json'` per version
(v19 only uses `'jsonrpc'`) and re-verified with a clean `-u` on all 5.

New stored fields → manifest versions bumped, both modules, all 5 versions.
Runtime-verified: punch_date/punch_time compute, device-map building, and
work_location_id field access all confirmed on a real installed DB (odoo18ce
for ZK, odoo19ce for Hikvision) via `odoo shell`; all 10 manifests re-checked
BOM-free/literal_eval-safe; full `-u` upgrade green on every ZK version
(odoo15ce/16ce/17ce/18ce) and Hikvision v19 (odoo19ce). Payroll untouched.
---

## Dashboard filter corrected: Device (not hr.work.location)

Client clarified requirement 1 ("Work Location" cascading filter): they meant
each biometric **Device**'s own location (Working Address field on
`biometric.device.details`), not the generic `hr.employee.work_location_id`
(hr.work.location) concept — "filter device wise". Replaced accordingly:

- Dashboard filter renamed **Device** (was Work Location). Dropdown lists each
  device, labelled `"<name> — <Working Address>"` when an address is set.
- Cascade: Device -> Department -> Employee. Since a device isn't a static
  employee attribute (an employee's assigned department never changes, but
  which device they punch at can vary day to day), the cascade is built from
  actual punch history: `SELECT DISTINCT employee_id, device_id FROM
  zk_machine_attendance` (one grouped query in `get_filters`, not per
  employee) gives each employee's `device_ids` list, used client-side to
  narrow Department/Employee options.
- Two-tier server-side filtering in `get_dashboard_data` (`device_id` param,
  replacing `work_location_id`):
  1. `loc_filter`/`emp_loc_filter` — employees who have EVER punched at the
     selected device — reuses all the existing dept_filter-shaped plumbing
     (today counts, monthly domain, late/leave domains, roster/review KPIs)
     unchanged, since it's still a domain leaf in the same shape.
  2. `device_allowed_keys` — {(employee_id, date)} pairs where THAT SPECIFIC
     DAY's punch came from the selected device, scoped to the requested month
     + today. An employee who normally uses Device A but happened to punch at
     Device B one day is correctly NOT shown "Present" for Device A that day
     (falls through to Absent) — without this, filtering by device would
     wrongly show every day as present for anyone who ever used the device.

Verified (odoo shell, 2 employees / 2 devices / 2 days, one employee
switching devices mid-test): device->employee scoping and day-level
allowed-keys both produced the expected sets, including the "wrong day"
case correctly falling out of the allowed set. Ported to Hikvision (same
logic, `hikvision_machine_attendance` table). No new stored fields — no
migration needed for this change. Payroll untouched.
---

## Work Location filter added back (independent of Device) — Dashboard + Report

Client wanted BOTH options available, not one replacing the other: "if the
user wants to filter by odoo location, he may use it also." Device and
Odoo Work Location are now two SEPARATE, combinable filters everywhere:

**Dashboard:** added a second dropdown, "Work Location" (hr.work.location),
alongside "Device". Either or both can be active — Department/Employee
options narrow under whichever is selected (AND, not OR). Picking one does
NOT reset the other (they're siblings); only Department/Employee reset when
a broader filter changes. Backend: `work_location_id` param, resolved into
`wl_filter`/`emp_wl_filter` domain leaves alongside the existing device-based
`loc_filter`/`emp_loc_filter` — both get appended to every domain (today
counts, monthly calendar, late/leave domains, roster/review KPIs) so they
combine correctly. `_review_kpi`/`_roster_kpis` signatures extended to accept
both.

**Report Wizard (`attendance.report.wizard`):** new `work_location_ids`
Many2many field, independent of `device_ids`. Wired into the single shared
`_get_filtered_employee_ids()` helper — Department and Work Location now
combine with AND when both set — so it automatically applies to all four
report types (Summary/Detailed/Anomaly/Late Check-in) with no per-report
changes needed.

Caught and fixed my own regex-patch bug mid-work: an automated find/replace
inserted `if wl_filter: dom.append(wl_filter)` into `_review_kpi`/
`_roster_kpis` before those methods actually accepted a `wl_filter` parameter
— would have been a `NameError` on every dashboard load. Caught immediately
via `ast.parse`/full audit before any upgrade ran, fixed by adding the missing
parameter to both signatures and their call sites.

Verified (odoo shell): device+department count, device+work-location combined
count (2 employees at different locations, one shared device — combined
domain correctly isolated 1 each), and the wizard's
`_get_filtered_employee_ids()` with a Work Location filter (returned only the
matching employee) and with no filter (returned None = all). Ported to
Hikvision, all 5 versions both modules. No new stored fields on hr.attendance
side — `hr.work.location` is core Odoo, `work_location_ids` is a plain m2m on
the transient wizard. Payroll untouched.
---

## Device-to-device biometric transfer (v17/18/19) + a fresh-install bug it exposed

**Feature.** Copy enrolled users + fingerprint templates from one ZKTeco device
to another, inside Odoo. Flow is Source device -> Odoo DB -> Target device (DB
in the middle so both devices need not be online together, and a dead unit can
be restored later).

- `action_pull_templates_to_db()` on the device — reads templates via pyzk
  `get_templates()` and stores them in `biometric.fp.template`, matched to
  employees on `device_id_num`. Idempotent (re-pull updates, no duplicates).
- `dotbd.biometric.transfer.wizard` — source/target device, optional employee
  picker, create-if-missing, overwrite options.
- Direct/Hybrid target -> pyzk TCP write; ADMS target -> queues `sync_user`
  then `sync_template` commands (user record MUST exist before templates).
- Docs: `BIOMETRIC_TRANSFER.md`, plus an index.html card and a manifest
  description section — both written to state the limitations plainly rather
  than oversell.

**The `uid` != `PIN` trap.** A ZKTeco device stores templates against an
internal uid that is often NOT the user's PIN. We resolve the real uid from
`get_users()` first, and re-read it after creating a new user (the device picks
the uid itself). Getting this wrong writes fingerprints onto the WRONG employee,
so it is covered by an explicit regression test.

**Honest limitation, surfaced in the UI.** Fingerprint templates belong to the
reader's matching algorithm — a ZKFinger v10 template is normally unreadable by
a v9 device, and the device typically ACCEPTS the upload then silently never
matches. The wizard compares `fp_version`/model/firmware and shows red
("not recommended") / amber / green before writing, and always tells the user to
test on the device afterwards. Face + palm templates are NOT transferable at all
and are excluded, stated in the wizard, index.html, manifest and MD.

**Bug this work exposed — fresh installs were broken.** The "Raw Punch Log"
menuitem added earlier in this session lived in `zk_machine_attendance_views.xml`,
which the manifest loads BEFORE `biometric_device_attendance_menus.xml` where its
parent `biometric_device_details_menu` is defined. `-u` never caught it because
the menu already existed in those databases; a `-i` on a clean database failed
with `External ID not found: ...biometric_device_details_menu`. That means EVERY
NEW CUSTOMER install would have failed, on all 5 versions, in BOTH modules
(hikvision had the identical problem). Fixed by moving both menuitems into the
menus file, which loads after the actions are defined. Lesson recorded: menu
additions must be verified with `-i` on a scratch DB, not `-u`.

Also fixed: `alert-heading` tripped Odoo's accessibility validator (the
`alert-*` prefix makes it demand a role) — swapped for `fw-bold mb-2`. And
`action_pull_templates_to_db` now raises a friendly UserError when pyzk is
absent instead of a raw `NameError`.

**Tested.** Fresh `-i` on clean DBs (v18 ZK, v17 ZK, v18 Hikvision) all green,
plus `-u` regression on odoo15ce/16ce/17ce/18ce. Three suites pass on v17 and
v18 (and on a freshly-created DB): compatibility verdicts (mismatch->danger,
match->ok, unknown->warn, same-device->blocked), ADMS queues 6 commands in the
right order for 2 employees, employees without a device ID are skipped AND named,
face templates excluded from a fingerprint transfer, uid!=PIN resolved for both
existing and newly-created users, device re-enabled + disconnected even when a
write raises, pull idempotency, and the missing-pyzk guard.

**v19 could not be runtime-tested** — the v19 Odoo source tree
(`odoo_19.0.20260626/odoo-19.0.post20260626/`) is missing from this machine.
The v19 code is the same as the verified v17/v18 code apart from view styling.
Payroll untouched.
