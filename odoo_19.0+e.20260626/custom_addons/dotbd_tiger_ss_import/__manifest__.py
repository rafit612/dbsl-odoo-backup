{
    'name': 'Tiger SS - Temporary Data Import',
    'version': '19.0.1.0.0',
    'category': 'Tools',
    'summary': 'One-off tool to import Tiger SS Ltd employee, product/stock and Tally party CSV data. Uninstall after use.',
    'description': """
Temporary import tool
======================
Bundles the prepared CSV files (employees, departments, jobs, work
schedules, product categories, products, stock locations, lots,
opening quantities, and Tally customer/vendor names) and loads them
into Odoo through one wizard.

Go to Settings > Technical > Tiger SS Import (or search "Tiger SS
Import" in the top search bar), click Validate to dry-run check the
data, then Import to create the records.

The Tally partners stage only imports customer/vendor NAMES verified
clean in the Tally Data Assessment Report - no balances or accounting
figures, since the Tally trial balance does not reconcile yet.

This module has no purpose beyond this one-time import - uninstall it
once you're done. Uninstalling does NOT remove the records it created.
""",
    'depends': ['hr', 'stock', 'product', 'account', 'account_accountant', 'l10n_bd'],
    'data': [
        'security/ir.model.access.csv',
        'wizards/import_wizard_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
