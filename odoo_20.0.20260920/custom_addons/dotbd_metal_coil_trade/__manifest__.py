{
    'name': 'Metal Coil & Piece Trade: Stock by Weight, Slitting, Letter of Credit, Customer Due and Kiosks',
    'version': '20.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Sell and stock coils and pieces by kg, cut coils, track stock and profit per Letter of Credit, '
               'show customer due, source deliveries from other warehouses, adjust returns, sales and store kiosks',
    'description': """
Metal trade toolkit for importers and traders of coils, sheets and pieces sold by weight.

* Pieces / coils and kg on quotations, purchase orders, deliveries, receipts and invoices
* Stock by warehouse, location and lot in kg and in count
* Processing orders: cut a mother coil into coils and pieces, cost carried by weight
* Cutting wastage: scrap document, sellable scrap product in stock, or into the cost of the output
* Factory app: a simple cutting screen for the factory manager and workers
* Letters of Credit: purchase orders, lots named by LC, landed costs, LC stock and profit
* Quotations show where stock is, the customer's previous due and invoices
* Delivery helpers: bring stock from another warehouse or ship directly from it
* Return adjustment: exchange or credit note in one click
* Sales kiosk and inventory kiosk
""",
    'author': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'license': 'OPL-1',
    'price': 59.99,
    'currency': 'USD',
    'support': 'rafit@dotbdsolutions.com',
    'depends': ['sale_management', 'sale_stock', 'purchase_stock', 'stock_landed_costs'],
    'data': [
        'security/metal_security.xml',
        'data/uom_data.xml',
        'data/ir_sequence_data.xml',
        'views/product_views.xml',
        'views/metal_lc_views.xml',
        'views/metal_process_order_views.xml',
        'views/metal_stock_count_report_views.xml',
        'views/purchase_order_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/account_move_views.xml',
        'wizard/metal_source_wizard_views.xml',
        'wizard/metal_return_adjust_wizard_views.xml',
        'wizard/metal_demo_wizard_views.xml',
        'views/res_config_settings_views.xml',
        'report/metal_report_templates.xml',
        'views/metal_kiosk_actions.xml',
        'views/metal_menus.xml',
        'security/ir.access.csv',
    ],
    'assets': {
        'web.assets_backend': [
            'dotbd_metal_coil_trade/static/src/kiosk/**/*',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': True,
}
