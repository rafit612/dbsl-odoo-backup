# ZKTeco HR Payroll Module — Client Technical Review

**Review date:** 29 June 2026  
**Target:** Odoo 18 Enterprise  
**Previous DPS version:** `18.0.3.2.2`  
**Modified DPS version:** `18.0.3.2.3`  
**Reference implementation:** `dotbd_hr_zk_attendance_suite` (stable internal module)

## 1. Purpose and review scope

The immediate task was to restore reliable attendance data and reports. During that work, the attendance synchronization and calculation flow also required correction because reports cannot be accurate when ZKTeco punch logs do not become complete `hr.attendance` records.

This review covered all Python and XML files in:

- the original `dps_zkteco_hr_payroll` v18.0.3.2.2;
- the modified `dps_zkteco_hr_payroll` v18.0.3.2.3;
- the stable `dotbd_hr_zk_attendance_suite` reference module;
- the relevant Odoo 18 Enterprise attendance source.

Static parsing succeeded for all reviewed source: 38 Python/29 XML files in the previous DPS version, 39 Python/30 XML files in the modified DPS version, and 56 Python/60 XML files in the reference module. This was a focused code review, not a full production installation, device-firmware, payroll, load, or end-to-end PyZK test. Findings outside the requested attendance/report flow should therefore be treated as additional review observations, not as a certification of the complete module.

## 2. Module data flow

The DPS module has three separate data levels:

1. The ZKTeco device sends or exposes raw punches.
2. Raw punches are stored in `zkteco.device.logs`.
3. The calculation process converts valid punch pairs into Odoo `hr.attendance` records.
4. Attendance reports and most dashboard values use `hr.attendance`.

This distinction is important. Receiving a device log does not by itself mean that Odoo attendance or payroll data is available. If calculation fails, the raw log can exist while reports remain missing or incorrect.

The dashboard is currently mixed: the “total attendance logs” counter uses raw `zkteco.device.logs`, while operational attendance rows, totals, exports, and reports mainly use `hr.attendance`. The original client concern is therefore valid as a consistency issue, although it is not correct to say that every dashboard value comes only from raw logs.

## 3. Main defects found in the previous DPS version

### 3.1 An open attendance could block later processing

If an employee checked in but never checked out, an incomplete `hr.attendance` remained open. A later check-in could conflict with that record and prevent new attendance creation. The raw punches remained in the ZKTeco log table, but the attendance/report layer was incomplete.

Impact:

- missing or delayed attendance reports;
- incorrect worked hours and overtime;
- downstream payroll cannot safely use the missing attendance;
- old open records can remain unresolved indefinitely.

### 3.2 ADMS was not delivering its expected real-time benefit

The original flow depended heavily on scheduled calculation. The main calculation cron runs once daily at 05:30. For an ADMS push integration, receiving a punch immediately but waiting for a daily conversion into `hr.attendance` creates stale dashboards and reports.

### 3.3 Missing attendance could remain missing after logs were marked processed

Normal calculation intentionally selects only logs where `user_punch_calculated = False`. This is good for performance, but if an earlier calculation partially failed after a log was flagged, the normal flow had no safe all-history recovery tool to detect a day that had logs but no attendance.

### 3.4 Report correctness depended on completed attendance

The reports primarily read `hr.attendance`, not raw ZKTeco logs. Therefore, fixing only report formatting could not solve the root problem. The conversion pipeline had to be repaired first.

### 3.5 Report rows could be incomplete or misleading

Earlier work initially edited `attendance_reports.py`, but the generated employee report under review came from `zkteco_device_attendance_report.py`. The report sample also showed overlapping or very short attendance rows on the same date. This demonstrates why report output must be traced back to the actual wizard and the underlying pairing logic.

### 3.6 Inefficient and repeated work

The module contains several record-by-record searches and loops. Dashboard generation performs repeated attendance/leave searches for each employee and day, and recovery of a large log history can be expensive. Incremental flags exist, but some manual and dashboard paths can still place significant load on a large database.

## 4. Work completed in the modified DPS module

### 4.1 Stale open attendance is closed automatically

Before calculation, `_auto_close_stale_open_attendance()` finds open attendance from earlier days and closes it at 23:59:59 on its check-in date. This unblocks later punches.

Example: if an employee checks in on 2 June and forgets to check out, calculation closes the 2 June record at 23:59:59 before processing a later-day check-in.

This is a recovery value, not a verified real punch. Consequently, worked time for that day can be inaccurate. The record should ideally be visibly marked as an automatic correction and reviewed by HR.

### 4.2 Real-time ADMS calculation was added

After an ADMS `ATTLOG` POST is stored, the controller now invokes attendance calculation immediately. This makes new attendance available without waiting for the daily cron, provided parsing and calculation succeed.

### 4.3 Incremental processing is retained

Normal calculation filters on `user_punch_calculated = False`, so already processed logs are not intentionally recalculated during every standard run. A 15-second de-duplication step also collapses likely repeated device scans.

### 4.4 Missing-day recalculation was added

The new “Recalculate Missing Attendance” wizard scans all device logs, including previously processed logs. It identifies employee/date combinations where logs exist but no `hr.attendance` exists, resets only those logs, and reuses the standard calculation method. Existing attendance is not deleted or globally rebuilt.

### 4.5 Multi-company processing was expanded

Calculation and recovery use elevated access so logs from companies outside the current company switcher are not silently omitted. This is operationally useful, although access to the actions must remain restricted to trusted attendance administrators.

### 4.6 Additional corrections

- The invalid `multiple.punch` inverse relation was changed to a proper `Many2one` to `hr.attendance`.
- Duration calculation now uses `total_seconds()` so periods longer than 24 hours are not truncated.
- The hard-coded `Asia/Kolkata` operation-log timezone was replaced by the configured device timezone.
- Per-device ADMS stamps and a full-day transfer window were added to improve missed-log recovery.
- Attendance reports were updated to expose absent/missing days instead of silently omitting every blank date in the affected report flow.

## 5. Remaining defects and risks in the modified DPS module

### Critical/high priority

1. **Public dashboard endpoints expose attendance information.** Several JSON routes use `auth='public'`, including employee attendance and dashboard tiles. They should require an authenticated user and enforce HR/department-level record access.

2. **Biometric data access is too broad.** Ordinary internal users receive full create/read/write/delete access to fingerprint, face, card, device log, and command models. Biometric PII and device administration should be restricted to attendance managers.

3. **ADMS device identity is based mainly on serial number.** The protocol routes run without an Odoo login and accept a supplied device serial. Where firmware permits, use a device secret, allowlisted source network, reverse-proxy controls, rate limiting, and request monitoring.

4. **Errors can be acknowledged as success.** ADMS parsing/calculation exceptions are caught and the device still receives `OK`. This prevents retry storms but can silently lose processing unless failures are stored in a retry queue and monitored.

5. **Raw biometric and command payloads are printed.** `print()` statements can write attendance bodies, command contents, and possibly biometric payload details into server output. Replace them with structured, sanitized logging.

### Attendance correctness

6. **Status-based pairing leaves unpaired logs pending.** A single check-in with no check-out produces no pair and is not necessarily marked processed. The stale attendance closer helps only after an `hr.attendance` was created; it does not manufacture an attendance from a lone raw check-in in every status-based path.

7. **Non-status multi-shift pairing is positional.** It pairs punch 1/2, 3/4, etc. A missed or duplicate punch can shift every later pair. Status-aware and shift-window-aware pairing is safer.

8. **Automatic 23:59:59 checkout is not shift-aware.** Night shifts and cross-midnight schedules may be split incorrectly. The stable reference module calculates a schedule/shift-aware end and runs an hourly stale-attendance sweeper. Odoo 18 also has native company-level automatic checkout using expected schedule and tolerance — see §8 below, which verifies this directly against the Odoo core source rather than relying on documentation.

9. **Timezone/date grouping needs more testing.** Some grouping uses the stored UTC-naive punch date before or separately from timezone normalization. A punch near midnight can be assigned to the wrong local workday.

10. **De-duplication can discard legitimate rapid punches.** Every same-employee punch within 15 seconds is treated as device noise, even if it is a legitimate opposite-status event. The threshold should be configurable and include device/status rules.

11. **The missing-day rescan checks existence, not quality.** If any attendance exists for a day—even an incorrect, partial, or overlapping record—the wizard considers the day present and does not repair it.

12. **Automatic corrections lack a clear audit marker.** Auto-closed records should store a correction reason/source so payroll and HR can distinguish device punches from inferred times. Odoo core already ships the exact field needed for this (`out_mode`, see §8) — the module simply does not set it.

### Performance and maintainability

13. **Dashboard logic has N×days queries.** Attendance and leave are searched inside employee/day loops. This will slow down as employee count and history grow. Aggregate relevant records once per selected period and build an in-memory map.

14. **Daily cron design remains confusing.** Both calculation and direct attendance download are scheduled daily, while ADMS now also calculates inline and missing-log recovery runs every 15 minutes. ADMS push and PyZK pull responsibilities should be explicitly separated.

15. **Direct-pull cron appears transport-inconsistent.** `action_pull_attendance_logs_new()` selects ADMS devices and then calls a direct socket/PyZK pull method. Cloud ADMS devices may not have a reachable device IP. Direct polling should normally target direct/hybrid devices, while ADMS should use push/recovery commands.

16. **Blanket exception handling hides root causes.** Several methods catch all exceptions or continue silently. Failures should be logged with device, employee, log ID, and retry state.

17. **Some Odoo ORM patterns remain unsafe.** `hr.attendance.create/write` catches all exceptions and converts them to `UserError`, which can hide validation/concurrency errors. Stored configuration-driven computed fields may also become stale when settings change.

18. **The overtime PDF implementation requires correction.** It uses the abstract report record ID as an employee ID and refers to an attendance field named `overtime` that is not defined by this module.

19. **The daily summary spreadsheet may write a Many2one record directly.** The device-user field should write a scalar name/PIN, not an Odoo recordset.

20. **Large legacy commented sections and debug code remain.** The report wizard and controllers contain substantial dead/commented code, increasing maintenance risk and making it easier to fix the wrong execution path.

## 6. Comparison with the stable reference module

| Area | Modified DPS module | Stable `dotbd_hr_zk_attendance_suite` reference |
|---|---|---|
| Raw punch tracking | Boolean calculated flag | `processed` plus direct link to created `hr.attendance` |
| ADMS processing | Inline calculation added | Push-oriented processing with clearer ADMS/direct/hybrid separation |
| Auto checkout | Previous-day close at 23:59:59 | Shift-aware close, hourly sweeper, and coexistence with Odoo native auto checkout |
| Recovery | Manual missing-day rescan | Raw-to-attendance linkage and broader device/command recovery mechanisms |
| Device modes | ADMS and direct behavior partly mixed | Explicit direct, ADMS, hybrid, and live-capture modes |
| Command handling | Basic pending command flow | Command queue with stale-command requeue cron |
| Reporting source | Mixed dashboard counter; reports mainly `hr.attendance` | Attendance analytics and reports centered on `hr.attendance`, with raw-log linkage |
| Configuration UX | Pairing/shift options mainly in Attendance settings | More device-specific configuration and operational feedback |
| Scale design | Many per-employee/per-day ORM searches | More aggregation/SQL-view-oriented analytics, though it is also a much larger module |

The stable module is a useful architectural reference, not a drop-in patch source. Its relevant strengths are explicit transport modes, raw-log-to-attendance traceability, shift-aware stale checkout, retryable command handling, and clearer device-level configuration.

## 7. ADMS limitations that software cannot fully remove

- Without network connectivity, a push cannot reach Odoo immediately. Recovery depends on the device retaining and later resending its logs.
- A forgotten or missed physical punch cannot be reconstructed with certainty. Any automatic checkout is an estimate and should be auditable.
- Firmware and ADMS protocol variations can change field formats and supported commands. The current implementation should be tested against every deployed device model/firmware; this review did not certify newer ADMS protocol variants.
- Device clock and timezone drift can make otherwise valid punches appear on the wrong day.

## 8. Verification against the Odoo 18 Enterprise core source

This addendum confirms item 8 and item 12 above by reading the actual Odoo 18 core source shipped in this environment (`odoo/addons/hr_attendance/models/hr_attendance.py` and `res_company.py`), not just from general Odoo knowledge.

**What Odoo core already provides, and the module does not use:**

- `res.company` already has `auto_check_out` (boolean) and `auto_check_out_tolerance` (float, default 2 hours) — `hr_attendance/models/res_company.py:38-39`.
- A daily cron, `hr_attendance_check_out_cron`, calls `hr.attendance._cron_auto_check_out()` — `hr_attendance/data/hr_attendance_data.xml`.
- That method (`hr_attendance.py:728-785`) only closes an attendance once the employee's worked time for that calendar day, plus tolerance, exceeds their **resource calendar's expected hours for that day** (`_get_expected_attendances`). It explicitly skips employees on `flexible_hours` calendars. This is schedule-aware in a way the module's flat "close at 23:59:59" is not.
- When it closes a record, it sets `out_mode = 'auto_check_out'` and calls `att.message_post(body=_('This attendance was automatically checked out because the employee exceeded the allowed time for their scheduled work hours.'))`. The `out_mode` field already exists on every `hr.attendance` record (`hr_attendance.py:70-76`, selection: `kiosk`/`systray`/`manual`/`technical`/`auto_check_out`) — it is not something the module would need to add.

**What the module's own fix does** (`wizard/zkteco_device_attendance_create.py:250-282`, `_auto_close_stale_open_attendance`): it finds any attendance with `check_out = False` and `check_in` before today, and unconditionally sets `check_out` to `23:59:59` on the check-in date. It does not consult the employee's calendar, does not apply a tolerance, and does not set `out_mode` or post a chatter message — so payroll/HR cannot later tell an auto-closed record apart from a genuine device punch by looking at the record itself.

**Recommendation:** keep the module's sweep as the recovery path for logs that predate any device/network gap (the native cron only looks at currently-open attendance, not stale ZKTeco logs), but bring it in line with core by: (a) setting `out_mode = 'auto_check_out'` and posting the same kind of chatter note when it auto-closes a record, and (b) considering whether to simply turn on the company's native `auto_check_out` + `auto_check_out_tolerance` instead of, or alongside, the custom sweep, since the native cron already handles the shift-aware case correctly and for free.

## 9. Conclusion

The original reporting problem was primarily a data-pipeline problem: ZKTeco logs existed, but incomplete/open attendance and delayed calculation prevented reliable `hr.attendance` records. The modified module addresses the immediate requested failures by closing stale attendance, calculating ADMS punches immediately, processing only unprocessed logs in normal operation, and adding a safe missing-day rescan.

These changes should substantially improve report availability. However, the module should not yet be described as fully audited or production-hardened. Security access, status/shift-aware pairing, timezone behavior, retry monitoring, dashboard performance, audit marking of inferred checkout times, and PyZK/device-firmware testing remain important follow-up work before payroll relies on the data without HR verification.

