{
    'name': 'Metal Trade: Coil & Piece Stock by Weight, Slitting, LC and Delivery Kiosks',
    'version': '19.0.1.42.0',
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
* Order query: free stock per location for a customer, quote what is there, record the demand you could not serve
* Market demand: requests from customers and competitors joined into one real demand, LC planning, KPI dashboard
* LC shipments with their own receipts, lots and import costs; costs shared by invoice value; margin and refund check
* Packing list received coil by coil, the label becomes the coil's lot
* Piece weight range, weighbridge ticket, low-stock alerts per store or factory, delivery report
* Optional journal entries for LC charges
* Quick Quotation, Quick Invoice and Quick Inventory Delivery: keyboard screens that also work on the phone
* Customer-wise prices: each customer's last price per product, quotations start from it, below-cost warning
* Payments shared over invoices, advance and money in payment, discount at payment, cash / cheque / mobile wallets
* Labour, transport and other charges added to the order at delivery or invoicing
* Lot / serial number generator and one lot per coil
""",
    'author': 'Dot BD Solutions Limited',
    'website': 'https://dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['sale_management', 'sale_stock', 'purchase_stock', 'stock_landed_costs'],
    'data': [
        'data/metal_charge_data.xml',
        'security/metal_security.xml',
        'security/ir.model.access.csv',
        'data/uom_data.xml',
        'data/metal_lc_cost_data.xml',
        'data/ir_sequence_data.xml',
        'views/product_views.xml',
        'wizard/metal_lc_link_purchase_views.xml',
        'wizard/metal_shipping_wizard_views.xml',
        'wizard/metal_lc_payment_views.xml',
        'wizard/metal_cost_history_views.xml',
        'wizard/metal_lot_generator_views.xml',
        'wizard/metal_delivery_charge_views.xml',
        'views/account_payment_views.xml',
        'views/metal_board_views.xml',
        'views/metal_lc_cost_views.xml',
        'report/metal_shipping_documents.xml',
        'report/metal_due_statement.xml',
        'report/metal_delivery_day_report.xml',
        'wizard/metal_delivery_day_report_views.xml',
        'views/metal_lot_sales_report_views.xml',
        'views/metal_lc_shipment_views.xml',
        'report/metal_lc_reconciliation.xml',
        'report/metal_demand_planning_report.xml',
        'views/metal_lc_views.xml',
        'views/metal_lc_extra_views.xml',
        'views/metal_packing_list_views.xml',
        'report/metal_weighbridge_report.xml',
        'views/metal_weighbridge_views.xml',
        'views/metal_stock_alert_views.xml',
        'views/metal_process_order_views.xml',
        'views/metal_stock_count_report_views.xml',
        'views/metal_demand_views.xml',
        'views/metal_demand_request_views.xml',
        'views/metal_order_query_views.xml',
        'views/purchase_order_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/stock_backorder_confirmation_views.xml',
        'views/account_move_views.xml',
        'views/metal_customer_price_views.xml',
        'wizard/metal_source_wizard_views.xml',
        'wizard/metal_coil_picker_views.xml',
        'wizard/metal_query_customer_views.xml',
        'wizard/metal_demand_export_views.xml',
        'wizard/metal_demand_planning_views.xml',
        'wizard/metal_lc_close_views.xml',
        'report/metal_kpi_report.xml',
        'wizard/metal_kpi_dashboard_views.xml',
        'wizard/metal_lot_choice_wizard_views.xml',
        'wizard/metal_return_adjust_wizard_views.xml',
        'wizard/metal_demo_wizard_views.xml',
        'views/res_config_settings_views.xml',
        'report/metal_report_templates.xml',
        'views/metal_kiosk_actions.xml',
        'views/metal_workspace_views.xml',
        'views/metal_dashboard_views.xml',
        'report/metal_workspace_report.xml',
        'views/metal_menus.xml',
        'views/metal_payment_method_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dotbd_metal_trade/static/src/kiosk/**/*',
            'dotbd_metal_trade/static/src/workspace/**/*',
            'dotbd_metal_trade/static/src/dashboard/**/*',
            'dotbd_metal_trade/static/src/quick_quote/**/*',
            'dotbd_metal_trade/static/src/quick_invoice/**/*',
            'dotbd_metal_trade/static/src/quick_delivery/**/*',
            'dotbd_metal_trade/static/src/product_code/**/*',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': True,
}
