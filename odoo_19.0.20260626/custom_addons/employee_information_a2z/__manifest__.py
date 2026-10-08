# -*- coding: utf-8 -*-
{
    'name': 'A2Z Employee Information (Client Edition)',
    'version': '19.0.1.12.0',
    'category': 'Human Resources/Employees',
    'summary': 'A2Z Employee Information Form | Legacy Agent Code | MLM Designation & Commission on PDF | Installment Integration',
    'description': """
        A2Z Employee Information - Client Edition
        ==========================================
        Client-specific extension of the universal Employee Information Form
        for A2Z Business Solution, integrated with the Installment EMI
        Management module (MLM commission system).

        KEY FEATURES:
        * Everything from the universal Employee Information Form module
        * Legacy Agent Code (AG-XXXXXX) from the previous A2Z system,
          searchable and shown on the employee form
        * Occupation field (migrated from the legacy agent register)
        * "A2Z Employee Information Form" PDF including:
          - MLM Designation & Hierarchy Level
          - Upline Manager (referrer)
          - Commission enabled flag, sales target & target period
        * Built for the legacy agent data migration
          (agent_a2z / designation_a2z CSV imports)

        REQUIRES:
        - employee_information_form (universal module)
        - installment_management (Installment EMI Management)
    """,
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'depends': [
        'employee_information_form',
        'installment_management',
    ],
    'data': [
        # Security
        'security/a2z_investment_delete_groups.xml',
        'security/ir.model.access.csv',

        # Data (A2Z endpoint config + 12-hourly fetch)
        'data/a2z_agent_sync_data.xml',

        # Data (withdrawal purposes: commission, event ticket, loan, ...)
        'data/a2z_withdrawal_purpose_data.xml',

        # Wizards
        'wizard/a2z_agent_import_views.xml',

        # Views
        'views/hr_employee_views.xml',
        'views/a2z_agent_sync_views.xml',
        'views/employee_query_views.xml',
        'views/withdrawal_purpose_views.xml',
        'views/commission_withdrawal_views.xml',
        'views/investment_delete_views.xml',

        # Reports
        'report/employee_info_a2z_report.xml',
        'report/employee_info_a2z_report_template.xml',
        'report/a2z_withdrawal_history_report.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'employee_information_a2z/static/src/a2z_fetch_agents/a2z_fetch_agents.js',
            'employee_information_a2z/static/src/a2z_fetch_agents/a2z_fetch_agents.xml',
            # web.assets_web includes web.assets_backend, so listing these here
            # alone reaches both bundles without registering anything twice.
            'employee_information_a2z/static/src/employee_query/employee_query.scss',
            'employee_information_a2z/static/src/employee_query/employee_query.js',
            'employee_information_a2z/static/src/employee_query/employee_query.xml',
        ],
        'web.assets_web_dark': [
            'employee_information_a2z/static/src/employee_query/employee_query_dark.scss',
        ],
    },
    'demo': [],
    'images': ['static/description/banner.png'],
    'tags': [
        'employee information', 'A2Z', 'agent code', 'legacy migration',
        'MLM employee', 'commission employee', 'employee pdf',
        'installment employee', 'agent information',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'OPL-1',
}
