# -*- coding: utf-8 -*-
{
    'name': 'Employee Information Form & PDF Report',
    'version': '19.0.1.0.0',
    'category': 'Human Resources/Employees',
    'summary': 'Employee Information Form | Father & Mother Name | Nominee | Education | Previous Employment | References | Printable PDF',
    'description': """
        Employee Information Form - Complete Employee Data & Printable PDF
        ===================================================================
        Capture the full employee information form used by companies and
        government offices (South Asia style) directly on the Employee record,
        and print it as a professional PDF form.

        KEY FEATURES:
        * Father's Name, Mother's Name, Spouse Name & Religion
        * National ID (NID) / TIN number tracking
        * Present & Permanent address (Upazilla / District / Post Code)
        * Service information (first joining date, designation at first
          appointment, present posting, appointment nature, pay scale,
          basic pay, increment date, provident fund account)
        * Emergency contact with relation & address
        * Nominee management (relation, NID, share percentage)
        * Educational background table
        * Previous employment history table
        * Personal references table
        * One-click "Employee Information Form" PDF report (admin / HR manager)
        * Photo, signature blocks and structured Part I / II / III layout

        PERFECT FOR:
        - Any company that keeps a paper "Employee Information Form"
        - Government & semi-government offices
        - Group of industries / conglomerates
        - HR departments migrating from paper files to Odoo
    """,
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'depends': [
        'hr',
    ],
    'data': [
        # Security
        'security/ir.model.access.csv',

        # Views
        'views/hr_employee_views.xml',

        # Reports
        'report/employee_info_report.xml',
        'report/employee_info_report_template.xml',
    ],
    'demo': [],
    'images': ['static/description/banner.png'],
    'tags': [
        'employee information', 'employee information form', 'employee form',
        'employee pdf', 'employee report', 'employee profile',
        'father name', 'mother name', 'nominee', 'employee nominee',
        'education history', 'previous employment', 'employee references',
        'employee bio data', 'bio data', 'employee CV', 'HR form',
        'government employee information', 'NID', 'TIN',
        'permanent address', 'present address', 'emergency contact',
    ],
    'price': 15.00,
    'currency': 'USD',
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'OPL-1',
}
