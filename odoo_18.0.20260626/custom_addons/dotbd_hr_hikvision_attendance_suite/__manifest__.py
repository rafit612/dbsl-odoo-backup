# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#

#
################################################################################
{
    'name': 'Hikvision Biometric HR Attendance Suite and Payroll',
    'version': '18.0.2.1.0',
    'category': 'Human Resources/Attendance',
    'sequence': 10,
    'summary': "Complete HR Attendance Solution with Hikvision Biometric Integration, "
               "ISAPI Direct & Real-Time Event Push, "
               "Device Health Monitoring, Door Control "
               "& Hybrid Connection Mode",
    'description': """
Hikvision HR Attendance Management Suite
========================================

A comprehensive attendance management solution for Odoo 18, dedicated to Hikvision
access-control and face/fingerprint terminals, with an analytics dashboard,
anomaly detection, roster management and a full native payroll engine.

Advanced Biometric Integration
------------------------------
* Multi-Device Support: connect unlimited Hikvision terminals
* Face, Fingerprint & Card Recognition, with in-app enrolment
* Real-Time Event Push: attendance events reach Odoo the instant they happen,
  no polling delay
* Auto Check-in/Check-out Mode: determines direction automatically,
  ignoring the device punch type
* Duplicate Punch Prevention within a configurable time window
* Device Health Monitoring: firmware, capacity, storage, network info
* Automatic User Enrollment: sync employees from Odoo to the device
* Door Access Control: unlock doors remotely with configurable duration
* Automatic Sync with configurable intervals
* Employee Mapping: auto-link device users with Odoo employees

Real-time Analytics Dashboard
-----------------------------
* Interactive charts, smart date filters, live KPIs
* Department analytics and export capabilities

Intelligent Anomaly Detection
-----------------------------
* Missing check-in/check-out detection
* Duplicate punch detection, policy violations
* Anomaly reports and a built-in resolution workflow

Late Check-in Management
------------------------
* Configurable grace periods and automatic penalty calculation
* Approval workflow (Draft / Approved / Refused / Deducted)
* Late analytics by employee and department

Attendance Sheets & Reporting
-----------------------------
* Calendar-style monthly attendance sheets (PDF and Excel)
* Colour-coded Present / Absent / Late / Leave / Weekend / Holiday
* Summary, daily, late check-in and anomaly reports
* Time Off and public holiday integration

Native Payroll Engine
---------------------
* Salary templates and employee salary assignments
* Payslip generation, PDF payslips and email delivery
* Festive bonus, salary certificates, monthly statements
* Optional bridge to hr_payroll_community

Requirements
------------
* Odoo 18.0 (Community or Enterprise)
* Python packages: xlsxwriter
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

    # Pricing Information (Odoo Apps Store)
    'price': 69.99,
    'currency': 'USD',

    # Technical Information
    'depends': ['base_setup', 'hr_attendance', 'hr_holidays'],
    # Pure ISAPI over HTTP — no vendor SDK or binary dependency of any kind.
    'external_dependencies': {
        'python': ['xlsxwriter', 'requests'],
    },

    # Assets (CSS, JS)
    'assets': {
        'web.assets_backend': [
            'dotbd_hr_hikvision_attendance_suite/static/src/css/list_view_scroll_fix.css',
            'dotbd_hr_hikvision_attendance_suite/static/src/components/attendance_dashboard/attendance_dashboard.scss',
            'dotbd_hr_hikvision_attendance_suite/static/src/components/attendance_dashboard/attendance_dashboard.xml',
            'dotbd_hr_hikvision_attendance_suite/static/src/components/attendance_dashboard/attendance_dashboard.js',
            'dotbd_hr_hikvision_attendance_suite/static/src/components/payroll_dashboard/payroll_dashboard.scss',
            'dotbd_hr_hikvision_attendance_suite/static/src/components/payroll_dashboard/payroll_dashboard.xml',
            'dotbd_hr_hikvision_attendance_suite/static/src/components/payroll_dashboard/payroll_dashboard.js',
        ],
    },

    # Data Files
    'data': [
        'security/attendance_security.xml',
        'security/ir.model.access.csv',
        'data/ir_cron_biometric.xml',
        'data/late_check_in_data.xml',
        'data/hr_leave_type_default_codes.xml',
        'wizard/hikvision_import_users_wizard_views.xml',
        'wizard/hikvision_card_enroll_wizard_views.xml',
        'wizard/hikvision_face_upload_wizard_views.xml',
        'wizard/attendance_download_wizard_views.xml',
        'wizard/batch_pdf_generation_wizard_views.xml',
        'views/biometric_device_details_views.xml',
        'views/biometric_device_log_views.xml',
        'views/hikvision_machine_attendance_views.xml',
        'views/hr_employee_views.xml',
        'views/res_users_views.xml',
        'views/hr_leave_type_views.xml',
        'views/hr_attendance_views.xml',
        'views/dotbd_roster_views.xml',
        'wizard/dotbd_review_report_views.xml',
        'views/daily_attendance_views.xml',
        'views/attendance_anomaly_analysis_views.xml',
        'views/device_map_views.xml',
        'views/attendance_map_views.xml',
        'views/biometric_device_attendance_menus.xml',  # Menu definitions must come before widgets that reference them
        'views/attendance_report_wizard_views.xml',
        'views/late_check_in_views.xml',
        'views/res_config_settings_views.xml',
        'views/templates/device_map_template.xml',
        'views/templates/attendance_anomaly_dashboard.xml',
        'views/attendance_anomaly_dashboard_menu.xml',
        'views/employee_attendance_sheet_wizard_views.xml',
        'views/templates/employee_attendance_sheet_report.xml',
        'views/biometric_log_cleanup_wizard_views.xml',
        'views/attendance_main_dashboard_views.xml',
        # Monthly Employee Statement (Attendance + Financial Summary PDF)
        'views/dotbd_monthly_statement_views.xml',
        'views/templates/dotbd_monthly_statement_pdf_template.xml',
        # Payroll â€” Festive bonus seed data
        'data/dotbd_festive_bonus_data.xml',
        # Payroll â€” Phase 1: salary templates + assignments
        'data/dotbd_payroll_data.xml',
        'data/dotbd_bd_salary_templates.xml',
        'data/dotbd_intl_salary_templates.xml',
        'views/dotbd_salary_template_views.xml',
        'views/dotbd_employee_salary_views.xml',
        # Payroll â€” Phase 2: payslip engine
        'views/dotbd_payslip_views.xml',
        'views/dotbd_payslip_wizard_views.xml',
        'views/templates/dotbd_payslip_pdf_template.xml',
        # Payroll â€” Phase 3-6: email template + contract wizard
        'data/dotbd_payslip_email_template.xml',
        'views/dotbd_contract_wizard_views.xml',
        # Payroll â€” Dashboard
        'views/dotbd_payroll_dashboard_views.xml',
        # Payroll â€” Festive bonus views
        'views/dotbd_festive_bonus_views.xml',
        # Payroll â€” Salary Certificate
        'data/dotbd_salary_certificate_sequence.xml',
        'views/dotbd_salary_certificate_views.xml',
        'views/templates/dotbd_salary_certificate_pdf_template.xml',
        # Payroll â€” Menus (must come after all actions)
        'views/dotbd_payroll_menus.xml',
        # Attendance Statement â€” native payroll bridge
        # QWeb template + report action consolidated into views file
        'views/dotbd_attendance_statement_views.xml',
    ],

    # Payroll integration: loaded conditionally via post_init_hook if hr_payroll_community is installed
    'post_init_hook': 'post_init_hook',

    # Images and Screenshots
    'images': [
        'static/description/banner.png',
        'static/description/device_hybrid_mode.png',
        'static/description/device_hybrid_warning.png',
        'static/description/device_config_tabs.png',
        'static/description/device_overview_full.png',
        'static/description/demo.gif',
        'static/description/icon.png',
        'static/description/dotbd_solutions_logo.png',
        'static/description/img.png',
        'static/description/attendance_map_feature.png',
        'static/description/feature_overview.png',
        'static/description/connection_modes.png',
        'static/description/attendance_modes.png',
        'static/description/whats_new.png',
        'static/description/screenshot/img_2.png',
        'static/description/screenshot/img_3.png',
        'static/description/screenshot/img_4.png',
        'static/description/screenshot/img_5.png',
        'static/description/screenshot/img_6.png',
        'static/description/screenshot/img_7.png',
        'static/description/screenshot/img_8.png',
        'static/description/screenshot/img_9.png',
        'static/description/screenshot/img_10.png',
        'static/description/screenshot/img_11.png',
        'static/description/screenshot/img_12.png',
        'static/description/screenshot/img_13.png',
        'static/description/screenshot/img_14.png',
        'static/description/screenshot/img_15.png',
        'static/description/screenshot/img_16.png',
        'static/description/screenshot/img_17.png',
        'static/description/screenshot/img_18.png',
        'static/description/screenshot/img_19.png',
        'static/description/screenshot/img_20.png',
        'static/description/screenshot/img_21.png',
        'static/description/screenshot/img_22.png',
        'static/description/screenshot/img_23.png',
        'static/description/screenshot/img_24.png',
        'static/description/screenshot/img_25.png',
        'static/description/screenshot/img_26.png',
        'static/description/screenshot/img_27.png',
        'static/description/screenshot/img_28.png',
        'static/description/screenshot/img_29.png',
        'static/description/screenshot/img_30.png',
        'static/description/screenshot/img_31.png',
        'static/description/screenshot/img_32.png',
        'static/description/screenshot/img_33.png',
        'static/description/screenshot/img_34.png',
        'static/description/screenshot/img_35.png',
        'static/description/screenshot/Screenshot from 2025-11-12 12-30-01.png',
        'static/description/screenshot/Screenshot from 2025-11-12 12-30-20.png',
        'static/description/screenshot/Screenshot from 2025-11-12 12-30-34.png',
        'static/description/screenshot/Screenshot from 2025-11-12 12-31-02.png',
        'static/description/screenshot/Screenshot from 2025-11-12 12-31-10.png',
        'static/description/screenshot/Screenshot from 2025-11-12 12-31-15.png',
        'static/description/screenshot/Screenshot from 2025-11-12 12-31-31.png',
        'static/description/screenshot/Screenshot from 2025-11-12 12-32-06.png',
        'static/description/screenshot/Screenshot from 2025-11-12 12-32-56.png',
    ],

    # Tags for Odoo Apps Store
    'tags': [
        'attendance', 'biometric', 'hikvision', 'hr', 'human resources',
        'isapi', 'event push', 'cloud attendance', 'real-time sync',
        'no middleware', 'live capture',
        'hikvision device', 'hikvision attendance', 'hikvision biometric',
        'hikvision integration', 'hikvision odoo', 'hikvision access control',
        'hikvision terminal', 'hikvision face recognition',
        'hikvision ds-k1t', 'ds-k1t', 'hikvision ds-k1t331', 'ds-k1t331',
        'hikvision ds-k1t342', 'ds-k1t342', 'hikvision ds-k1t343', 'ds-k1t343',
        'hikvision ds-k1t606', 'ds-k1t606', 'hikvision ds-k1t671', 'ds-k1t671',
        'hikvision ds-k1t672', 'ds-k1t672', 'hikvision ds-k1t673', 'ds-k1t673',
        'hikvision ds-k1t804', 'ds-k1t804', 'hikvision ds-k1a802', 'ds-k1a802',
        'hikvision ds-k1t8003', 'ds-k1t8003', 'hikvision ds-k1t320', 'ds-k1t320',
        'hikvision minmoe', 'minmoe', 'hikvision face terminal',
        'hikvision ds-k2601', 'ds-k2601', 'hikvision ds-k2602', 'ds-k2602',
        'hikvision ds-k2604', 'ds-k2604', 'hikvision access controller',
        'hikcentral', 'ivms-4200', 'ivms',
        'late penalty', 'overtime calculation', 'anomaly detection',
        'door control', 'access control', 'hr dashboard', 'analytics',
        'attendance report', 'excel export', 'pdf report',
        'attendance tracking', 'employee attendance', 'time tracking',
        'shift management', 'leave management', 'payroll integration',
        'bangladesh', 'dubai', 'uae', 'gcc', 'asia', 'fingerprint scanner',
        'face recognition', 'biometric attendance', 'tcp/ip',
        'attendance machine', 'punch machine',
    ],

    # Classification
    'license': 'OPL-1',
    'installable': True,
    'auto_install': False,
    'application': True,
    'web': True,

    'pre_init_hook': 'pre_init_hook',
}
