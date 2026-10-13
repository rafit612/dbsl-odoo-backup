{
    'name': 'Metal Trade: Coil Cutting on Manufacturing and Shop Floor',
    'version': '19.0.1.2.0',
    'summary': 'Cut mother coils into coils, pieces and crates with Manufacturing Orders and work centres: '
               'several forms out of one coil, the lot / Letter of Credit kept, cost shared by weight, one-click setup',
    'description': """
Coil cutting on Odoo Manufacturing
==================================
* A cutting order is a Manufacturing Order without a bill of materials: one input coil, a table of outputs
  (product, form, count, weight), wastage and the leftover of the coil
* Several forms of the same product out of one order (coils and pieces), other products as by-products
* Every output keeps the lot (Letter of Credit) of the input coil
* Cost shared by weight, work-centre time included
* Work orders per kind of cut, so the order shows at its machine in Shop Floor (Enterprise) or in Work Orders
* One click sets up the settings, forms, work centres and kinds of cut
""",
    'category': 'Manufacturing/Manufacturing',
    'author': 'Dot BD Solutions Limited',
    'website': 'https://dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['dotbd_metal_trade', 'mrp', 'mrp_account'],
    'data': [
        'security/ir.model.access.csv',
        'views/metal_cut_views.xml',
        'views/mrp_production_views.xml',
        'wizard/metal_mrp_setup_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
}
