# Populated phase by phase — see TODO.md.

# Shared constants (must import before anything that references them)
from . import dotbd_attendance_constants

# Phase 1 — payroll engine (de-duplicated, module-qualified strings repointed
# to dotbd_hr_zkteco_hikvision; business logic unchanged from the source
# modules, confirmed identical/near-identical by diff before copying).
from . import employee_type_compat  # noqa: F401 (20.1 employee_type helper)
from . import hr_employee
from . import dotbd_employee_salary
from . import dotbd_festive_bonus
from . import dotbd_salary_template
from . import dotbd_payslip
from . import dotbd_payslip_wizard
from . import dotbd_salary_certificate
from . import dotbd_monthly_statement

# Phase 1 — roster, anomaly detection, attendance statement, wizards
from . import dotbd_roster
from . import dotbd_attendance_statement
from . import dotbd_contract_wizard
from . import attendance_summary_analysis
from . import late_check_in

# Phase 3 — vendor-specific device layer: raw punch storage + ZK's ADMS
# command queue/template store. Pure data models, no collisions. Imported
# before biometric_device_details.py, which now imports ZkMachineAttendance
# from the first of these directly (for its _sanitize_* classmethods).
# Per-device identity: what a device user ID means ON ONE DEVICE. Imported
# before biometric_device_details.py, whose attribution resolver consults it
# first (see _employee_for_device_user).
from . import biometric_device_enrollment

from . import zk_machine_attendance
from . import hikvision_machine_attendance
from . import adms_device_command

# Phase 2/3 — unified device model: vendor field, full field schema, safe
# compute methods (Phase 2), and the full ~250-method action/cron/transport
# layer with vendor dispatch (Phase 3) — see the module docstring in
# biometric_device_details.py and TODO.md for how each method was classified
# (byte-identical merge / config-repoint merge / inline-vendor-branch merge /
# true dispatch pair / vendor-only).
from . import biometric_device_details

# Phase 3 — SQL-view UNION across both vendor raw-punch tables.
from . import daily_attendance

# Phase 1 stragglers, unblocked once biometric.device.details existed (hard
# Many2one/Many2many install-time dependency — see TODO.md Phase 1 "two new
# classes of install-time blocker"). attendance_anomaly_analysis.py is a SQL
# view querying the raw 'biometric_device_details' table.
from . import employee_attendance_sheet_wizard
from . import attendance_report_wizard
from . import biometric_device_log
from . import biometric_log_cleanup_wizard
from . import attendance_anomaly_analysis
# (attendance_download_wizard.py is in wizard/__init__.py, same rule)

# Phase 6 gap, closed 2026-08-01: hr.attendance extension (late check-in
# tracking, HR review/flag workflow, zk_punch_ids/hikvision_punch_ids side
# by side) — a core model referenced by attendance_main_dashboard.py and
# attendance_anomaly_dashboard.py (zk_punch_count, late_check_in_id, etc.)
# and by late_check_in.py (Phase 1), but never actually ported in any
# earlier phase. Found while merging the Phase 6 controllers that read its
# fields. Needs zk.machine.attendance/hikvision.machine.attendance
# (Phase 3) and biometric.device.details (Phase 2/3) for its O2M fields and
# action_auto_close_at_shift_end, both already imported above.
from . import hr_attendance

# Phase 8 completion pass (2026-08-21) — core-model extensions and the
# settings/menu-visibility layer that no earlier phase had ported. All six
# were byte-identical (or module-string-only different) between the two
# source modules, so they are single de-duplicated copies with every
# module-qualified config key / XML ID repointed to this module.
#   hr_employee_public : device_id_num + late-check-in count on the public
#                        employee model (label de-branded: "ZK Device User
#                        ID"/"Hikvision Device User ID" -> "Device User ID")
#   hr_leave_type      : leave-code mapping used by the payroll engine
#   res_config_settings: every dotbd_hr_zkteco_hikvision.* config parameter
#                        the already-ported models/controllers read
#   res_users / ir_ui_menu: payroll-menu visibility gating
from . import hr_employee_public
from . import hr_leave_type
from . import res_config_settings
from . import res_users
from . import ir_ui_menu
