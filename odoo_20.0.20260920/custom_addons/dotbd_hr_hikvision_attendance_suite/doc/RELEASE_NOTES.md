## Module <dotbd_hr_hikvision_attendance_suite>

#### 19.09.2026
#### Version 19.0.2.1.12
##### FIX

- Employee Payslips no longer crash with `"hr.payslip"."late_check_in_ids" field is
  undefined` on databases using `hr_payroll_community`. The hr.payslip form
  inheritance that referenced that never-defined field has been removed
  (the payroll bridge works through payslip input lines). Migration
  19.0.2.1.12 deletes the view from databases where it was already installed —
  both when it carries its xml id and when it is an orphan row with no xml id.
- `post_init_hook` now loads each conditional payroll data file inside its own
  SAVEPOINT. Without one, a file that failed half-way left the rows it had
  already inserted behind even though the error was caught and logged — which
  is how the broken hr.payslip view reached databases with no xml id at all.
- Settings: "Use Native Odoo Payroll for Attendance Statements", "Enable Late
  Check-in Penalties" and "Send Daily Attendance-Review Digest Email" can now be
  switched off. They are booleans that default to ON, and Odoo deletes the
  `ir.config_parameter` row when such a field is unticked, so the setting fell
  back to its default and re-enabled itself on the next reload. They are now
  stored explicitly as 'True'/'False'.
- Settings: "Native Safety Net After (Hours)" can now be set to 0 (documented as
  "disable the safety net") without reverting to 36 for the same reason.
- Fixed the install aborting with `External ID not found in the system:
  dotbd_hr_hikvision_attendance_suite.biometric_device_details_menu`. The Raw Punch Log
  views file ends with a menuitem whose parent is defined in the menus file,
  but the manifest loaded it first, so a fresh install of this module failed.
