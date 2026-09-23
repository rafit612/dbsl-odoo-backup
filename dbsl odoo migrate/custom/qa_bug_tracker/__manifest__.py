# -*- coding: utf-8 -*-
# Part of DBSL. See LICENSE file for full copyright and licensing details.

{
    'name': 'QA Bug Tracker',
    'version': '18.0.1.0.0',
    'category': 'Services/Project',
    'sequence': 44,
    'summary': 'Jira Alternative — Bug Tracking & QA Management for SQA, Functional QA & Dev Teams',
    'description': """
QA Bug Tracker — Jira Alternative for Odoo
============================================

A comprehensive bug tracking and quality assurance management module
that inherits the Project Management module. Designed for:

• **SQA Teams** — Structured bug reports, test case management
• **Functional QA Teams** — Test execution, environment profiles
• **Developer Teams** — Bug assignment, status tracking, resolution
• **QA Managers** — Dashboards, SLA tracking, sprint management

Key Features:
- Structured Bug Reports (severity, priority, environment, reproduction steps)
- Auto-sequenced Bug IDs (BUG-0001)
- Full Bug Lifecycle Workflow (New → Confirmed → In Progress → Fixed → Verified → Closed)
- Environment Profiles (OS, Browser, Device, Version)
- Smart Buttons on Project Tasks
- Role-based Security (QA Manager, SQA Tester, Functional QA, Developer)
- Mail Thread Integration (comments, activity scheduling)
- Kanban Sprint Board
    """,
    'author': 'DBSL',
    'website': 'https://www.dbsl.com.bd',
    'depends': [
        'project',
        'mail',
        'portal',
    ],
    'data': [
        # Security
        'security/qa_security.xml',
        'security/ir.model.access.csv',
        # Data
        'data/ir_sequence_data.xml',
        'data/qa_bug_stage_data.xml',
        'data/mail_template_data.xml',
        # Views
        'views/qa_environment_views.xml',
        'views/qa_bug_report_views.xml',
        'views/qa_test_case_views.xml',
        'views/qa_test_execution_views.xml',
        'views/qa_ticket_views.xml',
        'views/project_project_views.xml',
        'views/project_task_views.xml',
        'views/qa_menus.xml',
        # Reports
        'report/qa_reports.xml',
    ],
    'demo': [],
    'installable': True,
    'application': True,
    'auto_install': False,
    'price': 19.99,
    'currency': 'USD',
    'license': 'OPL-1',
}
