# -*- coding: utf-8 -*-
{
    'name': 'Organization Chart PDF',
    'version': '19.0.1.0.0',
    'category': 'Human Resources/Employees',
    'summary': 'Print the full employee hierarchy as a single, server-rendered PDF org chart',
    'description': """
Organization Chart PDF
======================

Prints the whole ``hr.employee`` hierarchy — top to bottom — as one PDF.

* A "Print Full Org Chart" wizard under Employees, and a "Print Org Chart"
  button on the employee form that prints that person and everyone under them.
* The tree is built server-side in Python (recursive, cycle-safe) and rendered
  with plain QWeb/HTML/CSS. Odoo's lazy-loaded JavaScript org-chart widget is
  not involved, so the output is identical in the PDF and needs no browser.
* Laid out for A4 or Letter, portrait or landscape.

Designed against a real 711-employee hierarchy that is 15 levels deep with up
to 23 direct reports on a single node: the top levels print as a classic box
chart, and the deeper levels continue as an indented tree so a chart that would
otherwise be metres wide still fits on paper.
    """,
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'depends': ['hr'],
    'data': [
        'security/ir.model.access.csv',
        'data/paperformat.xml',
        'report/org_chart_report.xml',
        'report/org_chart_templates.xml',
        'wizard/org_chart_wizard_views.xml',
        'views/hr_employee_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
