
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
