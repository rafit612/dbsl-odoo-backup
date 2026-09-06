# PRIVATE client data; do not publish or distribute.
{
    'name': 'Tiger SS - Opening Data Pack (PRIVATE)',
    'version': '19.0.2.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Private customer, vendor, category and stock import with preview and tracked undo',
    'description': """Private Tiger SS client data.

Reads Customer List, Vendor List and New Version (2) from the bundled workbooks.
Cat-01 is the root category; Cat-02 through Cat-06 are nested subcategories.
New contacts receive unique Bangladeshi placeholder phone numbers, editable in Contacts.
Only customer receivables and vendor payables are posted. Bank account details
from the DOCX images are optional; bank balances and transaction history are excluded.
Fetch is a preview, Reset clears the preview, Import preserves existing records,
and Undo reverses a tracked unused import. Template example rows are excluded.
Existing imports from older versions cannot be undone automatically.

Contains real client data. Do not distribute. Uninstalling does not undo imports.
""",
    'author': 'Dot BD Solutions Limited',
    'website': 'https://dotbdsolutions.com',
    'depends': ['account', 'stock', 'contacts'],
    'external_dependencies': {'python': ['openpyxl']},
    'data': ['security/ir.model.access.csv', 'security/import_rules.xml',
             'views/tigerss_opening_import_wizard_views.xml'],
    'installable': True,
    'application': False,
    'license': 'OEEL-1',
}
