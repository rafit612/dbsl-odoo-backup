# Second company + its own WooCommerce shop (run in `odoo shell` on woo_live_test).
lines = open('/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec/shop2_keys.txt').read().split()
ck, cs = lines[0], lines[1]

Company = env['res.company']
company_b = Company.search([('name', '=', 'Green Leaf Ltd')], limit=1) or Company.create({
    'name': 'Green Leaf Ltd', 'currency_id': env.ref('base.USD').id,
    'country_id': env.ref('base.us').id})
admin = env.ref('base.user_admin')
admin.write({'company_ids': [(4, company_b.id)]})
if not company_b.chart_template:
    env['account.chart.template'].try_loading('generic_coa', company=company_b, install_demo=False)
company_b.write({'has_received_warning_stock_sms': True})
env.cr.commit()

Backend = env['dotbd.ecommerce.backend'].with_company(company_b)
shop_b = Backend.search([('name', '=', 'Green Leaf Store (WooCommerce)')], limit=1) or Backend.create({
    'name': 'Green Leaf Store (WooCommerce)', 'platform': 'woocommerce',
    'location': 'http://localhost:8091', 'woo_consumer_key': ck, 'woo_consumer_secret': cs,
    'webhook_base_url': 'http://localhost:8080', 'company_id': company_b.id,
    'products_company_only': True,
})
shop_b.action_test_connection()
print('shop B', shop_b.state, shop_b.company_id.name)
bank_b = env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', company_b.id)], limit=1)
PM = env['dotbd.ecommerce.payment.map']
if not PM.search([('backend_id', '=', shop_b.id)]):
    PM.create([
        {'backend_id': shop_b.id, 'woo_gateway_id': 'cod', 'gateway_title': 'Cash on delivery', 'policy': 'confirm'},
        {'backend_id': shop_b.id, 'woo_gateway_id': 'dbsl_online', 'gateway_title': 'Online payment',
         'journal_id': bank_b.id, 'policy': 'confirm_invoice_paid'},
    ])
shop_b.action_import_products()
shop_b.action_import_customers()
env.cr.commit()

# Green Leaf's own stock, in its own warehouse.
wh_b = env['stock.warehouse'].search([('company_id', '=', company_b.id)], limit=1) or \
    env['stock.warehouse'].with_company(company_b).create({'name': 'Green Leaf Warehouse', 'code': 'GL', 'company_id': company_b.id})
for sku, qty in {'GL-POT': 40, 'GL-SEED': 25, 'GL-CAN-G': 8, 'GL-CAN-B': 6}.items():
    product = env['product.product'].with_company(company_b).search([('default_code', '=', sku)], limit=1)
    if product:
        env['stock.quant'].with_company(company_b).with_context(inventory_mode=True).create({
            'product_id': product.id, 'location_id': wh_b.lot_stock_id.id, 'inventory_quantity': qty,
        }).action_apply_inventory()
env.cr.commit()
shop_b.action_register_webhooks()
env.cr.commit()
for p in env['product.template'].with_company(company_b).search([('company_id', '=', company_b.id)]):
    print('  B product', p.default_code or '-', p.name, 'company', p.company_id.name)
print('webhooks', len(shop_b.webhook_ids), '| shops:', [(b.name, b.company_id.name) for b in env['dotbd.ecommerce.backend'].sudo().search([])])
