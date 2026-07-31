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
        # NOTE: still deliberately NOT brought in — these need a MENU that
        # only exists once the device form view lands (Phase 5) or the
        # payroll menus land (blocked on their own dependencies, see below):
        # - views/attendance_report_wizard_views.xml (parent
        #   "biometric_device_details_menu")
        # - views/biometric_device_log_views.xml (parent
        #   "menu_biometric_device_root")
        # - views/dotbd_attendance_statement_views.xml (parent
        #   "menu_dotbd_payroll_payslips", in the deferred payroll menus file)
        # All three models ARE imported and installed now (Phase 2 unblocked
        # them) — just not menu-reachable yet.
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

    'post_init_hook': 'post_init_hook',
    'pre_init_hook': 'pre_init_hook',

    'license': 'OPL-1',
    'installable': True,
    'auto_install': False,
    'application': True,
    'web': True,
}
