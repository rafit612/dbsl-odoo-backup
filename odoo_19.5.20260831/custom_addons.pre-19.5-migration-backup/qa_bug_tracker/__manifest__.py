# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'QA Commander — Bug Tracker, Test Runs & Quality Audits',
    'version': '19.0.2.0.0',
    'category': 'Services/Project',
    'sequence': 44,
    'summary': (
        'Jira Alternative for Odoo | Bug Tracker + Test Cases + QA Audit + PDF Reports | '
        'Sprint Tracking | Re-Test Workflow | Defect Leakage | 3x Cheaper Than Competitors'
    ),
    'tags': [
        'bug tracker', 'bug tracking', 'bug report', 'defect tracking',
        'qa management', 'quality assurance', 'qa audit', 'qa checklist',
        'test management', 'test case', 'test execution', 'test run',
        'software testing', 'functional testing', 'regression testing',
        'sprint testing', 'jira alternative', 'issue tracker', 'issue tracking',
        'project quality', 'kanban bugs', 'bug lifecycle', 're-test workflow',
        'defect leakage', 'sqa', 'sqa tester', 'uat testing', 'smoke testing',
        'pdf report', 'audit report', 'quality report', 'bug report pdf',
        'navigation path', 'sprint tracking', 'release tracking',
        'test case management', 'test plan', 'test suite',
    ],
    'description': """
QA Commander — The Complete QA Suite for Odoo
==============================================

Stop juggling spreadsheets and Jira. QA Commander brings every quality
assurance workflow your team needs directly into Odoo — from the first
bug report all the way to a signed-off test run and a formal audit.

Real-World QA Patterns Built In
--------------------------------
Modelled after how actual QA teams work (navigation paths like
"Settings → Account → Password", Re-Test workflows, separate
"Responsible QA" and "Reported By" fields, device model tracking for
mobile bugs, sprint/release cycles).

Key Features
-------------
* Bug / Issue Reports — severity, priority, type, auto-sequenced BUG-0001
* Navigation Path field — tracks exactly where the issue was found
* Re-Test Workflow — Fix → Re-Test → Pass / Fail buttons and stage
* Sprint & Release Tracking — group bugs by sprint, found-in and fixed-in version
* Detection Phase — measure defect leakage (Testing vs Production)
* Test Runs (RUN-0001) — group executions by sprint with live KPI dashboard
* Test Cases (TC-0001) — preconditions, steps, expected result, pass rate
* Test Executions — Pass/Fail/Blocked/Skipped with evidence attachments
* QA Audit (AUDIT-0001) — 1–5 scoring, major/minor concerns, sign-off workflow
* PDF Reports — printable Bug Report, Test Run Summary, QA Audit Report
* Environment Profiles — OS, Browser, Device, device model (Motorola Edge, etc.)
* Project & Task Smart Buttons — bug count, open bugs, critical bugs
* Role-Based Security — QA Manager → SQA Tester → Functional QA → Developer
* Works for any project — software, product, service, non-technical teams

Who It Is For
--------------
• SQA Engineers running structured regression and smoke test cycles
• Functional QA testers doing manual UAT across browsers and devices
• Automation testers who need to log and triage discovered defects
• QA Managers who need sign-off workflows and printable audit reports
• Project Managers who need sprint-level quality KPIs without Jira
• Any team that uses Odoo Project and wants to track quality issues
    """,
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'support': 'info@dotbdsolutions.com',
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
        # Views
        'views/qa_environment_views.xml',
        'views/qa_bug_report_views.xml',
        'views/qa_test_run_views.xml',
        'views/qa_test_case_views.xml',
        'views/qa_test_execution_views.xml',
        'views/qa_audit_views.xml',
        'views/project_project_views.xml',
        'views/project_task_views.xml',
        'views/qa_menus.xml',
        # Reports
        'report/qa_reports.xml',
    ],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/dotbd_solutions_logo.png',
        'static/description/screenshot/01_task_with_report_bug_button.png',
        'static/description/screenshot/02_bug_list_view.png',
        'static/description/screenshot/03_bug_form_classification.png',
        'static/description/screenshot/04_bug_form_reproduction_steps.png',
        'static/description/screenshot/05_bug_form_environment.png',
        'static/description/screenshot/06_test_case_steps.png',
        'static/description/screenshot/07_test_case_execution_history.png',
    ],
    'demo': [],
    'installable': True,
    'application': True,
    'auto_install': False,
    'price': 19.99,
    'currency': 'USD',
    'license': 'OPL-1',
}
