{
    'name': 'Metal Trade: Coil Cutting in Shop Floor',
    'version': '19.0.1.1.0',
    'summary': 'Cutting orders on the Shop Floor cards: the coil and its lot, what comes out, '
               'and one button to type the real coils, pieces and weights before closing the production',
    'description': """
Coil cutting in Shop Floor (Enterprise)
=======================================
* A cutting order's card shows the kind of cut, the input coil and lot, and what comes out
* "What came out" opens a short form at the machine: numbers, weights, wastage
* Close Production posts the stock, lots, counts and cost of the cutting order
Installs by itself when Shop Floor and the cutting bridge are both installed.
""",
    'category': 'Manufacturing/Manufacturing',
    'author': 'Dot BD Solutions Limited',
    'website': 'https://dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['dotbd_metal_trade_mrp', 'mrp_workorder'],
    'data': [
        'views/mrp_production_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dotbd_metal_trade_shop_floor/static/src/**/*',
        ],
    },
    'installable': True,
    'auto_install': True,
}
