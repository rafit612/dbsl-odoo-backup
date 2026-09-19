# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'ZKTeco + Hikvision Biometric HR Attendance Suite and Payroll',
    'version': '18.0.1.0.1',
    'category': 'Human Resources/Attendance',
    'sequence': 10,
    'summary': "ZKTeco and Hikvision biometric devices in one Odoo database — "
               "one attendance pipeline, one payroll engine, one dashboard. "
               "pyzk/ADMS and ISAPI/Event Push side by side.",
    'description': """
ZKTeco + Hikvision HR Attendance Management Suite
==================================================

Runs **both** device vendors from a single Odoo database, a single attendance
pipeline and a single payroll run. Sites with mixed hardware no longer need
two databases and a manual reconciliation between them.

Device layer
------------

* **ZKTeco** — Direct (pyzk over TCP 4370) and Cloud (ADMS push, ``/iclock/*``).
  Fingerprint templates stored in Odoo, LCD/voice messages, live capture,
  device-to-device user + template copy.
* **Hikvision** — Direct (ISAPI over HTTP/HTTPS) and Event Push (HTTP Host
  Notification, so the device dials Odoo — works on Odoo.sh and behind NAT).
  Face photo upload, RFID card enrolment, interactive fingerprint capture,
  door control, device-to-device user + face copy.
* Each device record carries a ``vendor`` field; every action, cron and
  transport method dispatches on it. Connection modes, ports and enrolment
  buttons follow the vendor, and are enforced server-side, not only in the UI.
* **No cross-vendor transfer.** A ZKTeco fingerprint template and a Hikvision
  face image are different data on different transports — each vendor's copy
  wizard only lists its own devices and refuses a cross-vendor pair with a
  real constraint. See docs/BIOMETRIC_TRANSFER.md.

Shared across both vendors
--------------------------

* One attendance stream — a SQL UNION view over both vendors' raw punch
  tables feeds the same pairing, night-shift, roster and anomaly logic.
* Late check-in tolerance, penalties and an approval workflow.
* HR review/flag workflow, auto-close of stale open attendance, review digest.
* Roster / shift templates with schedule comparison.
* Full native payroll engine — salary templates, payslips, batches, festive
  bonus, salary certificates, monthly statements — plus an
  ``hr_payroll_community`` bridge when that module is installed.
* OWL dashboards (attendance and payroll), device/attendance maps, Excel and
  PDF reports.

Requirements
------------

* Odoo 19.0 (Community or Enterprise)
* Python packages: xlsxwriter, pytz, requests
* pyzk2 — ZKTeco Direct (TCP 4370) transport. Optional in the sense that
  ADMS/cloud mode and the whole Hikvision side work without it; required if
  you connect to a ZKTeco device directly.
* Optional: hr_payroll_community — wired up by post_init_hook if present

Documentation
-------------

* docs/BIOMETRIC_TRANSFER.md — copying users between devices, both vendors
* docs/ISAPI_REFERENCE.md — Hikvision endpoints verified against real hardware
* tools/configure_push.py — standalone script for setting Hikvision event push
  when Odoo cannot reach the device (Odoo.sh, NAT)

Support
-------

* Email: info@dotbdsolutions.com
* Website: https://dotbdsolutions.com
    """,
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': "https://dotbdsolutions.com",
    'support': 'info@dotbdsolutions.com',

    # Repriced 2026-08-21 (user decision): flat $299 for the combined suite,
    # reflecting both vendors' device layers, the per-device identity mapping
    # (biometric.device.enrollment) that resolves cross-vendor ID collisions,
    # and one payroll engine spanning mixed hardware — not a +$X delta over
    # the two standalone modules (dotbd_hr_zk_attendance_suite $69.99,
    # dotbd_hr_hikvision_attendance_suite $54.99, both still sold separately).
    'price': 299.00,
    'currency': 'USD',

    'depends': ['base_setup', 'hr_attendance', 'hr_holidays', 'dotbd_kormi_hr'],
    'external_dependencies': {
        'python': ['xlsxwriter', 'pytz', 'requests'],
    },

    'images': ['static/description/banner.png'],

    'data': [
        'security/attendance_security.xml',
        'security/ir.model.access.csv',
        'data/late_check_in_data.xml',
        # Phase 8 completion pass — cron jobs (download, auto-close, health
        # check, HR review digest, ADMS stale-command sweeper) and the
        # default leave-type codes the payroll engine maps against. The cron
        # file is the ZK source's superset: every job targets a
        # vendor-dispatching method on biometric.device.details, plus the
        # ADMS-only sweeper which is a no-op on a Hikvision-only site.
        'data/ir_cron_biometric.xml',
        'data/hr_leave_type_default_codes.xml',
        'wizard/batch_pdf_generation_wizard_views.xml',
        'wizard/attendance_download_wizard_views.xml',
        # Roster
        'views/dotbd_roster_views.xml',
        # Review report
        'wizard/dotbd_review_report_views.xml',
        # Anomaly detection (model unblocked by Phase 2's biometric.device.details)
        'views/attendance_anomaly_analysis_views.xml',
        'views/templates/attendance_anomaly_dashboard.xml',
        'views/attendance_anomaly_dashboard_menu.xml',
        # Late check-in
        'views/late_check_in_views.xml',
        # Employee attendance sheet (unblocked by Phase 2)
        'views/employee_attendance_sheet_wizard_views.xml',
        'views/templates/employee_attendance_sheet_report.xml',
        # Log cleanup (unblocked by Phase 2)
        'views/biometric_log_cleanup_wizard_views.xml',
        # Contract wizard
        'views/dotbd_contract_wizard_views.xml',
        # Phase 4 — device-to-device transfer wizards (same-vendor-only)
        'wizard/biometric_transfer_wizard_views.xml',
        'wizard/hikvision_biometric_transfer_wizard_views.xml',
        # Phase 3/4 gap, closed 2026-08-01 — import-employees-from-device
        # preview wizards (used by action_import_employees_from_device)
        'wizard/zk_import_users_wizard_views.xml',
        # Phase 8 completion pass — ZKTeco fingerprint-template wizards. The
        # device form's template download/upload buttons (Phase 5) create
        # records in these; without them those buttons raised KeyError.
        'wizard/biometric_template_wizard_view.xml',
        'wizard/bulk_template_wizard_view.xml',
        'wizard/adms_template_wizard_views.xml',
        'wizard/hikvision_import_users_wizard_views.xml',
        # Phase 8 completion pass — Hikvision ISAPI enrolment/push wizards,
        # opened from the employee form's enrolment buttons and the device
        # form's "Configure Push" button.
        'wizard/hikvision_card_enroll_wizard_views.xml',
        'wizard/hikvision_face_upload_wizard_views.xml',
        'wizard/hikvision_push_config_wizard_views.xml',
        # Phase 5 — device form/list/search/actions/menu. Must load AFTER
        # both transfer wizard view files above: it references
        # action_biometric_transfer_wizard / action_hikvision_biometric_transfer_wizard
        # by external ID (menuitem action= and a %(xmlid)d button), and
        # defines menu_biometric_device_root, which
        # views/biometric_device_log_views.xml (below) now needs too.
        'views/biometric_device_details_views.xml',
        'views/biometric_device_log_views.xml',
        # Phase 8 completion pass — attendance data views + their menus. The
        # two raw-punch-log views and daily.attendance's list view existed as
        # models since Phases 1-3 but were only reachable via Settings >
        # Technical. adms_device_command_views.xml also brings the ADMS
        # command queue / stored-biometrics (biometric.fp.template) views,
        # whose menu parent is repointed to menu_biometric_device_root.
        'views/daily_attendance_views.xml',
        'views/zk_machine_attendance_views.xml',
        'views/hikvision_machine_attendance_views.xml',
        'views/adms_device_command_views.xml',
        'views/biometric_device_attendance_menus.xml',
        # Per-device user-ID → employee mapping. Loads after
        # biometric_device_details_views.xml, which defines its parent menu.
        'views/biometric_device_enrollment_views.xml',
        # Phase 8 completion pass — employee form: device user ID, roster
        # smart button, and both vendors' enrolment blocks (each gated on
        # whether a device of that vendor exists).
        'views/hr_employee_views.xml',
        # Phase 6/7 gap, closed 2026-08-01 — hr.attendance review UI (list/
        # search/form additions, "Open Attendance"/"Attendance Review" menus,
        # server actions) for the models/hr_attendance.py brought in during
        # Phase 6. Needed by the attendance dashboard's "Review" button.
        'views/hr_attendance_views.xml',
        # Phase 7 — dashboard client actions + menu, and the device/attendance
        # map (merged into one controller under new vendor-neutral routes —
        # see controllers/device_map.py's own docstring for why).
        'views/attendance_main_dashboard_views.xml',
        'views/dotbd_payroll_dashboard_views.xml',
        'views/templates/device_map_template.xml',
        # Phase 8 completion pass — attendance report wizard, now that its
        # parent menu id is repointed from the ZK-only
        # "biometric_device_details_menu" to this module's
        # menu_biometric_device_root (Phase 5).
        'views/attendance_report_wizard_views.xml',
        # Phase 8 completion pass — settings/user/leave-type view layer for
        # the newly ported res.config.settings, res.users and
        # hr.leave.type extensions.
        'views/res_config_settings_views.xml',
        'views/res_users_views.xml',
        'views/hr_leave_type_views.xml',
        # Payroll — Phase 1: salary templates + assignments
        'data/dotbd_payroll_data.xml',
        'data/dotbd_bd_salary_templates.xml',
        'data/dotbd_intl_salary_templates.xml',
        'views/dotbd_salary_template_views.xml',
        'views/dotbd_employee_salary_views.xml',
        # Payroll — payslip engine
        'views/dotbd_payslip_views.xml',
        'views/dotbd_payslip_wizard_views.xml',
        'views/templates/dotbd_payslip_pdf_template.xml',
        'data/dotbd_payslip_email_template.xml',
        # Payroll — Festive bonus
        'data/dotbd_festive_bonus_data.xml',
        'views/dotbd_festive_bonus_views.xml',
        # Payroll — Salary Certificate
        'data/dotbd_salary_certificate_sequence.xml',
        'views/dotbd_salary_certificate_views.xml',
        'views/templates/dotbd_salary_certificate_pdf_template.xml',
        # Monthly Employee Statement (Attendance + Financial Summary PDF)
        'views/dotbd_monthly_statement_views.xml',
        'views/templates/dotbd_monthly_statement_pdf_template.xml',
        # Payroll — menus. Must load AFTER every payroll action above: it
        # references action_dotbd_payroll_dashboard, action_dotbd_payslip*,
        # action_dotbd_employee_salary, action_dotbd_contract_wizard,
        # action_dotbd_salary_template/_certificate and
        # action_dotbd_festive_bonus by external ID. All nine now exist.
        'views/dotbd_payroll_menus.xml',
        # Attendance statement (native payroll bridge) — parent menu
        # menu_dotbd_payroll_payslips comes from the file above.
        'views/dotbd_attendance_statement_views.xml',
    ],

    # Phase 7 — frontend assets. One copy each of the attendance/payroll
    # dashboard OWL components (rescoped t-name/template to this module),
    # list_view_scroll_fix.css, and the vendored Leaflet lib for the device
    # map — all copied unchanged except the module-qualified t-name/template
    # strings (2 lines each in the dashboard .js/.xml files).
    'assets': {
        'web.assets_backend': [
            'dotbd_hr_zkteco_hikvision/static/src/css/list_view_scroll_fix.css',
            'dotbd_hr_zkteco_hikvision/static/src/components/attendance_dashboard/attendance_dashboard.scss',
            'dotbd_hr_zkteco_hikvision/static/src/components/attendance_dashboard/attendance_dashboard.xml',
            'dotbd_hr_zkteco_hikvision/static/src/components/attendance_dashboard/attendance_dashboard.js',
            'dotbd_hr_zkteco_hikvision/static/src/components/payroll_dashboard/payroll_dashboard.scss',
            'dotbd_hr_zkteco_hikvision/static/src/components/payroll_dashboard/payroll_dashboard.xml',
            'dotbd_hr_zkteco_hikvision/static/src/components/payroll_dashboard/payroll_dashboard.js',
        ],
    },

    'post_init_hook': 'post_init_hook',
    'pre_init_hook': 'pre_init_hook',

    'license': 'OPL-1',
    'installable': True,
    'auto_install': False,
    'application': True,
    'web': True,
}
