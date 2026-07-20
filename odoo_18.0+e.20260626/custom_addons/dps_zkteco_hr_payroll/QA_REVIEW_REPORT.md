# QA Review Report — `dps_zkteco_hr_payroll`

**Module:** ZKTeco Biometric Attendance Integration with Payroll
**Manifest version:** `18.0.3.2.1`
**Target platform:** Odoo 18.0 Enterprise (`hr_attendance`, `hr_holidays`)
**Reviewed by:** QA / Code Review
**Date:** 2026-06-27
**Scope:** Static code review of all Python (`.py`), XML, CSV and JS source files. No live installation/runtime test was performed (see *Note on installation* at the end).

---

## 1. Executive Summary

The module is functional in concept and feature-rich, but the codebase shows clear signs of rapid iterative development: large blocks of commented-out code, many leftover `print()` debug statements, hard-coded values, and several **correctness and security defects** that should be fixed before production use.

Findings are grouped by severity:

| Severity | Count | Meaning |
|----------|-------|---------|
| 🔴 Critical | 6 | Data corruption, security exposure, or feature broken |
| 🟠 High | 9 | Wrong results in real scenarios / API misuse |
| 🟡 Medium | 11 | Reliability, maintainability, deprecation |
| 🔵 Low | 8 | Cosmetic / cleanup |

The most urgent items are the **unauthenticated public web endpoints exposing employee & attendance data**, the **over-permissive access rights on biometric data**, the **hard-coded `Asia/Kolkata` timezone**, and the **`multiple.punch` relational model misdefinition**.

---

## 2. 🔴 Critical Issues

### C1. Unauthenticated (`auth='public'`) endpoints expose employee & attendance data
**Files:** `controllers/attendance_dashboard.py`, `controllers/portal.py`

Several JSON routes are declared `auth='public'` and internally use the superuser environment / `sudo()`:

- `/employee/attendance` (`attendance_dashboard.py:321`)
- `/get/attendance/tiles/data` (`:556`)
- `/attn/user_detail` (`:540`)
- `/attendance_dashboard_filter_apply` (`:623`)
- `/dashboard/attendance/<int:attendance_id>` (`portal.py:10`)

Any anonymous visitor can call these and read employee names, photos, job titles, attendance and leave summaries. Worse, `portal.py` browses `hr.employee` by raw ID with **no ownership/access check** (classic IDOR) and renders the overtime PDF of *any* employee:

```python
attendance_sudo = request.env['hr.employee'].sudo().browse(int(attendance_id))
...
return self._show_report(model=attendance_sudo, ...)
```

**Fix:** Change these routes to `auth='user'` and enforce that the requesting user may only see their own / their department's data (the dashboard already has a department-scoping helper — apply it consistently). For the portal report, verify the attendance belongs to the logged-in user.

---

### C2. Over-permissive access rights on biometric data
**File:** `security/ir.model.access.csv`

The following models are granted **full read/write/create/unlink to every internal user** (`base.group_user`):

- `device.stamp.logs`, `device.operation.stamplogs`
- `zkteco.device.fingerprints`, `zkteco.device.face`, `zkteco.device.card`
- `zkteco.dcmmand`, `zkteco.device.event.log`, `zkteco.device.states`
- `add.missing.logs.wizard`, `zkteco.multi.employee.transfer.wizard`

Fingerprint / face / card templates are sensitive biometric PII. Any salesperson or stock user could read or delete them.

**Fix:** Restrict these to `hr_attendance.group_hr_attendance_manager` (write/unlink) and at most `group_hr_attendance_own_reader` for read, mirroring how the device settings model is already secured in the same file.

---

### C3. ADMS device-registration endpoints accept spoofed data with no device authentication
**File:** `controllers/main.py`

`/iclock/cdata` (POST, `auth='none'`, `csrf=False`) and `/iclock/devicecmd` identify the device **only by the `SN` query parameter** and then write attendance logs under superuser. Anyone who knows (or guesses) a serial number can inject fake punches or mark a device "connected".

**Fix:** This is partly inherent to the ZKTeco ADMS protocol, but you should at minimum: validate the request against an expected per-device secret/token, restrict by source IP where possible, and rate-limit. Document the residual risk for the client.

---

### C4. Hard-coded `Asia/Kolkata` timezone in operation-log conversion
**File:** `models/zkteco_device_settings.py:770` (`create_oplog`)

```python
local_timezone = pytz.timezone('Asia/Kolkata')
```

Operation-log timestamps are always converted as if the device is in India, regardless of the device's configured `time_zone`. For any client outside IST this stores wrong times.

**Fix:** Use `pytz.timezone(rec.time_zone or 'UTC')`, consistent with `action_create_device_zkteco_logs`.

---

### C5. `multiple.punch` relational model is mis-defined (One2many ↔ Many2many mismatch)
**Files:** `wizard/zkteco_device_attendance_create.py:435`, `models/zkteco_device_punching_logs.py:501`

```python
# multiple.punch
attendance_id = fields.Many2many('hr.attendance', string='Attendance', ...)
employee_id   = fields.Many2one('hr.employee', related='attendance_id.employee_id', store=True)

# hr.attendance
multiple_checkin_ids = fields.One2many('multiple.punch', 'attendance_id', ...)
```

A `One2many` inverse **must** point to a `Many2one` field, but `attendance_id` here is a `Many2many`. This is an invalid ORM relationship. As a consequence:

- `related='attendance_id.employee_id'` reads `.employee_id` off a *multi* recordset (raises / undefined when more than one).
- In `calculate_attendance` the code does `self.env['multiple.punch'].create({'attendance_id': attendance.id, ...})` — assigning a bare integer to a Many2many field (should be `[(6, 0, [attendance.id])]`).
- `attendance.multiple_checkin_ids.unlink()` and the `_compute_ms_fields` aggregations operate on a broken relation.

**Fix:** Make `attendance_id` a `Many2one('hr.attendance', ondelete='cascade')`, and create punches with `'attendance_id': attendance.id` (then valid). Re-test the multi-shift worked-hours/overtime computation end to end.

---

### C6. Overtime PDF report logic is broken
**File:** `report/extrahour_pdf.py`

```python
class AttendanceReport(models.AbstractModel):
    _name = 'report.dps_zkteco_hr_payroll.overtime_pdf_template'

    def get_last_month_overtime(self):
        self.ensure_one()
        ...
        return self.env['hr.attendance'].search([
            ('employee_id', '=', self.id),          # self is the REPORT model, not an employee
            ...
            ('overtime', '>', 0)                    # field 'overtime' is not defined anywhere
        ])
```

Two problems:
1. `self.id` refers to the abstract report record, not an employee, so `employee_id = self.id` filters on the wrong id.
2. The domain filters on a field named `overtime`, which does not exist on `hr.attendance` in this module (only `overtime_hours_ms` / the enterprise `overtime_hours` exist). The search will raise a `KeyError`/`ValueError`.

`_get_report_values` also passes the bound method `get_last_month_overtime` to the template rather than per-employee data.

**Fix:** Make the helper take the employee record (e.g. `get_last_month_overtime(employee)`), filter by `employee.id`, and use the correct overtime field (`validated_overtime_hours` / `overtime_hours`). Verify against the QWeb template `report/extrahour_pdf_template.xml`.

---

## 3. 🟠 High Issues

### H1. "Download Existing Attendance" cron polls ADMS devices over a socket (wrong transport)
**Files:** `data/ir_cron.xml:17`, `models/zkteco_device_settings.py:693`

```python
def action_pull_attendance_logs_new(self):
    for zkteco_device in self.env["zkteco.device.setting"].search([]):
        if zkteco_device.is_adms:
            zkteco_device.action_pull_attendance_logs()   # opens a direct TCP socket via ZK()
```

ADMS devices push data and (per the manifest) require **no static IP**. Yet this cron only acts on `is_adms=True` devices and then calls `action_pull_attendance_logs`, which opens a direct `ZK(ip, port)` socket — exactly what ADMS avoids. For real ADMS devices there is usually no reachable IP, so every run fails. The `is_adms` condition looks inverted.

Additionally, `action_pull_attendance_logs` raises `UserError` on failure; raising inside a cron causes the whole cron transaction to roll back and log an error each run.

**Fix:** Decide the intended behavior (socket polling is for *non*-ADMS devices). Guard with `not zkteco_device.is_adms`, and inside a cron log+continue instead of raising `UserError`.

### H2. `check_in_check_out_diff` uses `.seconds` (truncates durations ≥ 24h) and raises inside a compute
**File:** `models/zkteco_device_punching_logs.py:263`

```python
duration_seconds = (end_time - start_time).seconds   # .seconds drops whole days
...
raise ValidationError("Check-out time cannot be earlier than check-in time.")
```

`timedelta.seconds` is the *intra-day* component only; an overnight shift of 25h reports 1h. Also, raising `ValidationError`/`UserError` from a (non-stored) compute means simply opening a list view with a bad record throws an error to the user.

**Fix:** Use `.total_seconds()` and do not raise from the compute — set `0.0` or compute defensively.

### H3. `_constraint_adms_setting` mutates data inside an `@api.constrains`
**File:** `models/zkteco_device_settings.py:304`

```python
@api.constrains('is_adms')
def _constraint_adms_setting(self):
    ...
    rec.zkteco_attendance_device_status_ids = default_states   # write inside constraint
```

Constraints are validation hooks and must not write to the record; doing so can trigger recompute/recursion and is order-dependent.

**Fix:** Move the default-state creation into `create`/`write` or an `@api.onchange`.

### H4. `_compute_multiple_shifts` depends on a config param it cannot react to
**File:** `models/zkteco_device_punching_logs.py:212`

```python
@api.depends()                       # empty depends -> only computed at create
def _compute_multiple_shifts(self):
    config_value = ...get_param('dps_zkteco_hr_payroll.multiple_shift')
```

A stored compute with empty `@api.depends()` is only recomputed on create. Toggling the "Multiple Shift" setting later will **not** update existing attendance records, so `is_multiple_shift` becomes stale and views/filters relying on it are wrong.

**Fix:** Either make it non-stored, or recompute on config change, or store the flag at creation time only and document it.

### H5. `hr.attendance.create` / `write` override wraps everything in `try/except → UserError`
**File:** `models/zkteco_device_punching_logs.py:229-259`

```python
@api.model
def create(self, values):
    try:
        ...
        return super().create(values)
    except Exception as e:
        raise UserError(f"Unable to create record. Reason: {str(e)}")
```

Problems:
1. Uses `@api.model` + manual list handling instead of the Odoo 17/18 idiom `@api.model_create_multi` / `def create(self, vals_list)`.
2. Catching **all** exceptions and re-raising as `UserError` swallows `ValidationError`, unique-constraint and concurrency (`SerializationFailure`) errors, breaking the ORM's retry logic and hiding the real cause.

**Fix:** Use `@api.model_create_multi`, drop the blanket try/except (or only catch what you can meaningfully handle).

### H6. Daily Summary report writes a recordset object into a spreadsheet cell
**File:** `wizard/attendance_reports.py:305`

```python
worksheet.write(row, 7, getattr(log, 'zketco_duser_id', ''), cell_format)
```

`zketco_duser_id` is a `Many2one` recordset; xlsxwriter cannot serialize it (will error or write a Python repr). Should be `log.zketco_duser_id.zkteco_device_attend_id` (or `.display_name`).

### H7. `device_user_check_in_out` pairs check-out with *any* open attendance regardless of date
**File:** `wizard/zkteco_device_attendance_create.py:30`

```python
attendances = self.env['hr.attendance'].search([
    ('employee_id', '=', emp_id),
    ('check_out', '=', False)
])
```

With no date scoping, a today's check-out can close an open check-in from days ago (e.g. employee forgot to punch out), producing a multi-day attendance and corrupting worked-hours/payroll. `time` argument is accepted but unused.

**Fix:** Scope by `punch_date` / same calendar day, and handle stale open records explicitly.

### H8. Multi-shift pairing assumes strict in/out alternation by index
**File:** `wizard/zkteco_device_attendance_create.py:419`

```python
for i in range(0, len(punch_times), 2):
    self.env['multiple.punch'].create({
        'check_in':  punch_times[i],
        'check_out': punch_times[i + 1] if i + 1 < len(punch_times) else None,
    })
```

This pairs raw timestamps positionally and **ignores each log's check-in/check-out status**. A missing or duplicated punch shifts every subsequent pair (an out becomes an in). The status-aware path (`based_on_status`) does this correctly — the non-status multi-shift path does not.

### H9. Silent blanket exception handling hides operational failures
**Files:** `models/zkteco_device_settings.py:273,441,1085` (`cron_fetch_missing_logs_for_all_devices`, `action_sync_employees_all_devices`, `action_create_device_user_fingerprint`), `controllers/main.py` (per-line)

`except Exception: continue` / `except: pass` patterns swallow all errors with no logging. Devices can silently stop syncing with no trace for support.

**Fix:** Log the exception (`_logger.exception(...)`) before continuing.

---

## 4. 🟡 Medium Issues

### M1. `cr.commit()` inside loop / cron
`wizard/add_missing_logs.py:59` commits the cursor explicitly; this method is invoked per-device by the 15-minute cron (`cron_fetch_missing_logs_for_all_devices`). Manual commits inside business logic break atomicity and can leave half-applied state on error. Prefer letting the framework manage the transaction.

### M2. Leftover `print()` debugging across production code
At least **47** `print()` calls remain (controllers/main.py, controllers/portal.py, models/zkteco_device_settings.py, wizards). These flood the server log and leak raw device payloads. Replace with `_logger.debug(...)` or remove.
Examples: `zkteco_device_settings.py:468` `print("USERS", existing_users)`, the many `print("DEBUG ▶ ...")` lines in `action_create_device_zkteco_logs`, and `portal.py:13-14`.

### M3. Large commented-out code blocks
`controllers/main.py` carries three fully commented-out alternative implementations of `zkteco_cdata` / `fetch_zketco_bid_datas` (~200 lines). `wizard/zkteco_device_attendance_create.py:39-91` has a commented `adjust_check_in_out_times`. Dead code should be removed (it is in version control history).

### M4. Invalid field kwargs `null=True, blank=True`
`models/zkteco_device_settings.py:82-86` (`zkteco_device_pass`):
```python
zkteco_device_pass = fields.Char(null=True, blank=True, ...)
```
`null`/`blank` are Django ORM kwargs, not Odoo. They are silently ignored at best and are misleading. Remove them.

### M5. Plaintext device password stored & echoed
`zkteco_device_pass` is a plain `Char`. Device passwords are stored in cleartext and the connect actions build them into responses/logs. Consider documenting and limiting exposure; do not `print()` connection strings.

### M6. `_datetime_to_float` redefined on every loop iteration
`models/zkteco_device_settings.py:896` defines a nested function inside the per-line loop in `action_create_device_zkteco_logs`. Define it once at module/class level. It also closes over `device`, which is assigned *after* the def (works only because it is called later, but it is fragile).

### M7. Duplicate / redundant imports
`models/zkteco_device_settings.py:13,17` import `datetime` twice; `models/hr_employee.py:8-12` imports `models, fields, _` and `UserError` twice. Clean up.

### M8. `category` declared twice in manifest
`__manifest__.py:11` and `:100` both set `category`. The second wins; remove the duplicate. Also note `'application': True` makes this a top-level app — confirm that is intended.

### M9. Non-deterministic `next_user_id` generation in `action_synchronize_employees`
`models/zkteco_device_settings.py:491-502`: the `while True` / nested `for ... continue` block does not reliably guarantee a unique, unused device user id (the inner `continue` only continues the `for`, and `max_uid` handling is brittle). Under concurrent syncs or non-numeric PINs this can collide. Recommend a single, well-tested next-id helper (similar to `create_export_command`).

### M10. `employee.biometric_device_ids.search(...)` anti-pattern
`models/zkteco_device_settings.py:505`: calling `.search()` on a One2many recordset searches the whole model globally, not within the employee's lines. Use `.filtered(...)` instead. Currently the explicit domain saves it, but the intent is misleading.

### M11. Report relies on enterprise-only fields without guarding the search domain
`extrahour_pdf.py` (see C6) and `wizard/zkteco_device_attendance_report.py:472,481` read `validated_overtime_hours`. The wizard uses `getattr(..., False)` (safe), but the PDF puts a non-existent field directly in a search **domain**, which is not safe. Standardize on fields known to exist in the target edition.

---

## 5. 🔵 Low / Cosmetic

- **L1.** `dict` is shadowed as a local variable name in `controllers/main.py:24,37`.
- **L2.** Inconsistent superuser access: `generate_zkteco_op_bid_logs` uses `env(user=1).create(...)` without `.sudo()` while `generate_zkteco_slogs` adds `.sudo()` redundantly. Pick one style.
- **L3.** `action_validate_zkteco_connection`, `action_synchronize_employees`, etc. loop over `self` and `return` inside the loop — effectively single-record actions without `self.ensure_one()`. Add `ensure_one()` for clarity/safety.
- **L4.** `view_type: 'form'` is passed in several `ir.actions.act_window` dicts (`zkteco_device_settings.py:530,675`, `wizard/zkteco_device_attendance_report.py`). `view_type` has been deprecated/removed; it is ignored in Odoo 18 and should be dropped.
- **L5.** Emoji and decorative ASCII banners in code/log strings (`🔥`, `▶`, `===`) — harmless but unprofessional in shipped logs.
- **L6.** `zk/` vendored library and a `controllers/main.py.backup` file are shipped inside the addon; remove the `.backup` file and the stray `static/src/image/wetransfer_...zip` from the package.
- **L7.** `working_hours` on `resource.calendar` is a manually-entered float used for overtime math; it duplicates the standard `hours_per_day`/calendar definition and can drift out of sync. Consider computing it.
- **L8.** Mixed naming `zketco_duser_id` / `zkteco_*` (typo "zketco") across models and fields is permanent technical debt once data exists; note for future major version.

---

## 6. Deprecated / Version-Compatibility Notes (Odoo 18)

| Item | Status | Action |
|------|--------|--------|
| `@api.model def create` (single) | Deprecated pattern | Use `@api.model_create_multi def create(self, vals_list)` (H5) |
| `view_type` in act_window | Removed/ignored | Drop the key (L4) |
| `null=/blank=` field kwargs | Never valid in Odoo | Remove (M4) |
| Direct `print()` logging | Discouraged | Use `logging` (M2) |
| `convertdate` dependency (`zkteco_device_punching_logs.py:11`) | External dep not in manifest | Add to `external_dependencies` in `__manifest__.py` or document install |

> Note: no `<tree>`, `attrs=`, or `states=` usages were found in the XML — those Odoo-17 deprecations have already been handled. Good.

> Note: `convertdate` and `xlsxwriter` (and `pytz`) are imported but **not declared** in the manifest's `external_dependencies['python']`. On a clean server the module will fail to load if `convertdate` is missing. Add:
> ```python
> 'external_dependencies': {'python': ['convertdate', 'xlsxwriter', 'pytz']},
> ```

---

## 7. Recommended Fix Priority

1. **Immediately (security):** C1, C2, C3.
2. **Before next payroll run (data integrity):** C4, C5, C6, H1, H2, H7, H8.
3. **Stability/maintainability:** H3, H4, H5, H6, H9, M1, M2, M3.
4. **Cleanup / future:** remaining Medium and all Low items.

---

## 8. Note on Installation Testing

This report is the result of a **static source review**. The task also asked to "add report after installing module." A live install test was **not** performed in this environment because:

- This is not a running Odoo instance (no server/DB configured here), and
- `convertdate` / `xlsxwriter` external Python dependencies are undeclared, so a clean install may fail until the manifest is updated (see §6).

**Recommended install-verification checklist to run on a staging server** (Odoo 18 Enterprise with `hr_attendance` + `hr_holidays`):

1. Confirm `pip install convertdate xlsxwriter pytz` and add them to the manifest.
2. Install the module on a fresh DB; watch the log for ORM warnings about the `multiple.punch` One2many/Many2many mismatch (C5) and the empty-`@api.depends` compute (H4).
3. Create a `zkteco.device.setting`, toggle ADMS, and verify the default check-in/out states are created without a constraint error (H3).
4. Point a test device (or simulate the ADMS POST to `/iclock/cdata`) and confirm punches land in `zkteco.device.logs` with correct timezone (C4).
5. Run **Run Attendance Calculation** and **Download Existing Attendance** crons manually; verify no `UserError` is raised and ADMS vs socket transport behaves as intended (H1).
6. Generate each of the four XLSX reports and the overtime PDF; the PDF and Daily-Summary will currently fail/garble (C6, H6).
7. As a non-admin user, hit the public dashboard URLs and the portal report URL to confirm the security fixes (C1) before go-live.

I can produce the corrected code (patches) for any of the above items on request.
