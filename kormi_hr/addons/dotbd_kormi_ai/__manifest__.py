# -*- coding: utf-8 -*-
{
    'name': 'kormiDotHRM AI Assistant',
    'version': '1.4.4',
    'summary': 'Ask HR questions in the kormiDotHRM app — attendance, time off, payroll, people',
    'description': """
An assistant for administrators, HR and managers in the kormiDotHRM app. It
answers HR questions only — attendance, lateness, time off and balances,
payroll, employee details, headcount and KPIs — by calling server-side tools
that read Odoo with the asking person's own rights, so it never shows more
than Odoo would show them.

* Several AI model lines (Google Gemini, Groq, OpenAI, Anthropic, any
  OpenAI-compatible service), each for chat, listening, speaking or images;
  when one is at its limit the next answers, when all are out it stops.
  "Add models from an API key" sets the recommended ones up by itself.
* Answers only from this app's data and the company's own rules, skills,
  policies and documents (PDF), each for everyone, managers or HR only;
  answers name the documents and data they came from.
* Voice: ask by voice message or talk live, in any language (detected by
  itself); the reply is spoken back in the same language.
* Remembers: conversations continue on any phone; personal preferences the
  person asks it to remember; a daily company summary. Fewer tokens: only
  the tools a question needs, short history, compact tool results, cached
  answers, per-person and company token budgets.
* Acts in Odoo — always as a proposal the person confirms: new employees
  (from attached CVs / ID photos), time off and allocations, approving or
  refusing, public holidays and mandatory days, payslips (full preview
  first), manual check-ins, expenses, calls and department meetings,
  approval requests. Portal managers: check-ins and time off only.
* AI features in the app, each hidden when it cannot run: receipt reading,
  approval helper, daily insights, plain-words search, attendance anomalies,
  notification digest, payslip explainer, CV brief, monthly report.
* Off until an administrator turns it on; limited per person per hour.
* Every question, the tools used and the answer are logged.
""",
    'category': 'Human Resources',
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'OPL-1',
    'depends': ['dotbd_kormi_hr'],
    'data': [
        'views/ai_knowledge_views.xml',
        'views/ai_views.xml',
        'data/ai_discuss_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dotbd_kormi_ai/static/src/js/kormi_ai_no_calls.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': True,
}
