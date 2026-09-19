# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'Tally Accounting to Odoo',
    'version': '19.0.1.0.0',
    'category': 'Accounting/Accounting',
    'sequence': 10,
    'summary': "Migrate a Tally ERP 9 / TallyPrime export into Odoo - chart of "
               "accounts, customers, vendors, bank journals, open bills and "
               "opening entries - with a row-by-row preview before anything "
               "is written.",
    'description': """
Tally Accounting to Odoo
=========================

Upload your Tally export, see exactly what will happen, then import.

The problem this solves
-----------------------
Moving a Tally company into Odoo by hand - through the standard CSV import
screen, one model at a time - means resolving every foreign key yourself and
discovering the mistakes only after the records exist. This module does the
resolution for you and, crucially, shows you the result *before* it writes
anything.

How it works
------------
1. **Upload** your export - drop the CSV files in, or a single .zip of the
   whole set. Files are matched on their leading number, so renamed downloads
   still resolve.
2. **Validate** - a dry run over the files alone. Every cross-reference is
   checked (does this job's department exist? is this SKU duplicated? does the
   trial balance actually balance?) and every problem is reported at once.
3. **Preview** - each source row is resolved against what is already in the
   database, using the same matching rules the import uses, and listed as
   Create / Update / Unchanged / Warning. Nothing is written.
4. **Import** - applies exactly what the preview showed.
5. **Reconcile vs Source** - recomputes each figure from Odoo's own records
   and compares it back to the source, so you can prove what transferred.

What it imports
---------------
* Chart of accounts, in code blocks that do not collide with a localisation
  chart, with matching account groups so the Balance Sheet rolls up properly
* Customers and vendors, with country and Tally's own create/alter audit trail
* One Odoo bank/cash journal per real bank ledger, linked to its GL account
* Opening entries: Trial Balance, Bank & Cash detail, Profit & Loss and
  per-ledger opening balances
* Open customer invoices and vendor bills, one document per bill
* Optionally employees, departments, jobs and work schedules
* Optionally product categories, products, locations, lots and opening stock

Built to be honest about bad data
---------------------------------
Tally exports are frequently unbalanced. Where the source trial balance does
not balance, the difference is imported as its own explicitly labelled line
rather than silently absorbed, so the gap is visible in Odoo and can be taken
up with whoever maintains the books. Every stage is idempotent: re-running
matches existing records and leaves them alone, and each row is written in its
own savepoint so one bad row cannot abort the batch.

This module ships no data of its own.
""",
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': "https://dotbdsolutions.com",
    'support': 'info@dotbdsolutions.com',
    'depends': ['account', 'hr', 'stock'],
    'data': [
        'security/ir.model.access.csv',
        'wizards/tally_import_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
    'currency': 'USD',
    'price': 29.00,
}
