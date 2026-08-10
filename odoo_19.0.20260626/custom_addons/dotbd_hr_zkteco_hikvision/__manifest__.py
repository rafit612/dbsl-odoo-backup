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
    'version': '19.0.0.1.0',
    'category': 'Human Resources/Attendance',
    'sequence': 10,
    'summary': "Combined ZKTeco and Hikvision biometric attendance suite — "
               "both device vendors, one database, one payroll engine. "
               "Work in progress: see TODO.md.",
    'description': """
ZKTeco + Hikvision HR Attendance Management Suite (WORK IN PROGRESS)
======================================================================

Combines the ZKTeco (pyzk/TCP + ADMS push) and Hikvision (ISAPI/HTTP)
attendance suites into one installable module, so a single Odoo database can
run both vendors' devices at once — see PLAN.md for the architecture and
TODO.md for what is implemented so far.

This module is being built in phases (see TODO.md) and is not yet feature
complete. Do not price or list this module until Phase 9 is reached.

Requirements
------------
* Odoo 19.0 (Community or Enterprise)
* Python packages: xlsxwriter, requests
* Optional: hr_payroll_community (for payroll integration)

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

    # Not for sale yet — see PLAN.md/TODO.md. Price set only at Phase 9.
    'price': 0.0,
    'currency': 'USD',

    'depends': ['base_setup', 'hr_attendance', 'hr_holidays'],
    'external_dependencies': {
        'python': ['xlsxwriter', 'requests'],
    },

    'data': [
        'security/attendance_security.xml',
        'security/ir.model.access.csv',
        'data/late_check_in_data.xml',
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
        'wizard/hikvision_import_users_wizard_views.xml',
        # Phase 5 — device form/list/search/actions/menu. Must load AFTER
        # both transfer wizard view files above: it references
        # action_biometric_transfer_wizard / action_hikvision_biometric_transfer_wizard
        # by external ID (menuitem action= and a %(xmlid)d button), and
        # defines menu_biometric_device_root, which
        # views/biometric_device_log_views.xml (below) now needs too.
        'views/biometric_device_details_views.xml',
        'views/biometric_device_log_views.xml',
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
        # NOTE: still deliberately NOT brought in — these need a MENU that
        # only exists once the payroll menus land (blocked on their own
        # dependencies, see below):
        # - views/attendance_report_wizard_views.xml (parent
        #   "biometric_device_details_menu" — a ZK-only menu id that no
        #   longer exists in this module's Phase 5 menu structure; needs
        #   re-pointing to menu_biometric_device_root before it can land)
        # - views/dotbd_attendance_statement_views.xml (parent
        #   "menu_dotbd_payroll_payslips", in the deferred payroll menus file)
        # Both models ARE imported and installed now — just not
        # menu-reachable yet.
        #
        # Payroll — Phase 1: salary templates + assignments
        'data/dotbd_payroll_data.xml',
        'data/dotbd_bd_salary_templates.xml',
        'data/dotbd_intl_salary_templates.xml',
        'views/dotbd_salary_template_views.xml',
        'views/dotbd_employee_salary_views.xml',
        # Payroll — payslip engine
        'views/dotbd_payslip_views.xml',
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
        # NOTE: payroll menus (views/dotbd_payroll_menus.xml) deliberately not
        # brought in yet — it references action_dotbd_contract_wizard,
        # action_dotbd_payslip_generator_wizard and action_dotbd_payroll_dashboard,
        # none of which exist in this module yet (later Phase 1 / Phase 7 items,
        # see TODO.md). These payroll models are installed and usable via
        # Settings > Technical for now; menus land once their dependencies do.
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
