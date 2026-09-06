# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'Journal Entry PDF Print',
    'version': '19.5.1.0.0',
    'category': 'Accounting',
    'sequence': 50,
    'summary': 'Print any Journal Entry as a professional PDF - works on Odoo 19 Community & Enterprise',
    'description': """
Journal Entry PDF Print
=======================

Print any Journal Entry (Miscellaneous, Bank, Cash, etc.) as a
professional PDF directly from the form view or list view.

Features
--------
* One-click PDF from the Print menu on any Journal Entry
* Shows: Entry number, Accounting Date, Journal, Company, Reference
* Journal Items table - Account, Partner, Label, Debit, Credit
* Alternating row shading for easy reading
* Total Debit / Credit footer row
* Status badge - Posted (green), Draft (amber), Cancelled (red)
* Signature block - Prepared By / Checked By / Approved By
* Respects company logo, header and footer (web.external_layout)
* Works on Odoo 19 Community and Odoo 19 Enterprise
* No dependency on any third-party module - only core account module
    """,
    'author': 'Dot BD Solutions Limited',
    'website': 'https://dotbdsolutions.com',
    'depends': ['account'],
    'data': [
        'report/journal_entry_report_template.xml',
        'report/journal_entry_overview_template.xml',
        'views/report_action_views.xml',
        'views/account_move_views.xml',
        # views/invoice_preview_fix.xml removed for 19.5: it patched an
        # account.report_invoice_document_preview crash (o.tax_totals False ->
        # AttributeError) that core has since fixed itself. Core now guards both
        # call sites (t-if="o.tax_totals" / "o.tax_totals and o.tax_totals.get(...)")
        # and moved the params onto the t-call, so 2 of the 3 xpaths no longer
        # matched and the module failed to install.
        'wizard/journal_entry_batch_wizard_views.xml',
        'security/ir.access.csv',
    ],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/dotbd_solutions_logo.png',
    ],
    'demo': [],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'OPL-1',
}
