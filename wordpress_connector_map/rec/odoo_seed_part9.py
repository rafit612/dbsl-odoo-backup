# Things a real company already has before using the new features (run in odoo shell).
env['res.config.settings'].create({'group_product_pricelist': True}).execute()
company = env.ref('base.main_company')
Product = env['product.product']
ship = Product.search([('name', '=', 'Standard Delivery')], limit=1) or Product.create(
    {'name': 'Standard Delivery', 'type': 'service', 'sale_ok': True, 'list_price': 0})
env['delivery.carrier'].search([('name', '=', 'Standard Delivery')], limit=1) or env['delivery.carrier'].create(
    {'name': 'Standard Delivery', 'product_id': ship.id, 'delivery_type': 'fixed', 'fixed_price': 5.0,
     'company_id': company.id})
pl = env['product.pricelist'].search([('name', '=', 'Wholesale')], limit=1) or env['product.pricelist'].create({
    'name': 'Wholesale', 'company_id': company.id,
    'item_ids': [(0, 0, {'compute_price': 'percentage', 'percent_price': 10, 'applied_on': '3_global'})]})
env.cr.commit()
print('carrier ok, pricelist', pl.name)
