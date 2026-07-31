# Populated phase by phase — see TODO.md.

# Shared constants (must import before anything that references them)
from . import dotbd_attendance_constants

# Phase 1 — payroll engine (de-duplicated, module-qualified strings repointed
# to dotbd_hr_zkteco_hikvision; business logic unchanged from the source
# modules, confirmed identical/near-identical by diff before copying).
from . import hr_employee
from . import dotbd_employee_salary
from . import dotbd_festive_bonus
from . import dotbd_salary_template
from . import dotbd_payslip
from . import dotbd_salary_certificate
from . import dotbd_monthly_statement

# Phase 1 — roster, anomaly detection, attendance statement, wizards
from . import dotbd_roster
from . import dotbd_attendance_statement
from . import dotbd_contract_wizard
from . import attendance_summary_analysis
from . import late_check_in

# Phase 2 — unified device model (vendor field + full field schema + safe
# compute methods only; the ~250 vendor-specific action/cron/transport
# methods are NOT here yet — see the module docstring in
# biometric_device_details.py and TODO.md Phase 3 for the itemized list).
from . import biometric_device_details

# Phase 3 — vendor-specific device layer: raw punch storage + ZK's ADMS
# command queue/template store. Pure data models, no collisions, no
# dependency on the Phase-3 method-porting work in biometric_device_details.py.
from . import zk_machine_attendance
from . import hikvision_machine_attendance
from . import adms_device_command

# Phase 3 — SQL-view UNION across both vendor raw-punch tables, now that both
# exist. See its own module docstring for why this has to be a raw view.
from . import daily_attendance

# Phase 1 stragglers, unblocked now that biometric.device.details exists —
# these were commented out earlier in this same phase because of a hard
# Many2one/Many2many install-time dependency on it (see TODO.md Phase 1
# "two new classes of install-time blocker"). attendance_anomaly_analysis.py
# is a SQL view querying the raw 'biometric_device_details' table — also
# unblocked now that the table exists.
from . import employee_attendance_sheet_wizard
from . import attendance_report_wizard
from . import biometric_device_log
from . import biometric_log_cleanup_wizard
from . import attendance_anomaly_analysis
# (attendance_download_wizard.py is in wizard/__init__.py, same rule)

# NOTE: daily_attendance.py deliberately NOT imported yet — it's a SQL VIEW
# (_auto=False) that needs to UNION zk_machine_attendance and
# hikvision_machine_attendance, neither of which exists until Phase 3. See
# TODO.md. dotbd_attendance_constants.py above was extracted specifically to
# unblock its Python import once it lands.
