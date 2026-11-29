backend = env['dotbd.ecommerce.backend'].search([], limit=1)
cat = env['product.category'].create({'name': 'Outdoor'})
tag = env['product.tag'].search([('name', '=', 'Eco')]) or env['product.tag'].create({'name': 'Eco'})
t = env['product.template'].create({'name': 'Bamboo Water Bottle', 'default_code': 'BOT-001', 'list_price': 24.0,
    'type': 'consu', 'is_storable': True, 'categ_id': cat.id, 'product_tag_ids': [(6, 0, tag.ids)],
    'description_sale': 'Leak-proof, 750 ml.'})
wh = env['stock.warehouse'].search([], limit=1)
env['stock.quant'].with_context(inventory_mode=True).create({'product_id': t.product_variant_id.id,
    'location_id': wh.lot_stock_id.id, 'inventory_quantity': 15}).action_apply_inventory()
w = env['dotbd.ecommerce.product.export.wizard'].with_context(active_ids=t.ids).create({'backend_id': backend.id, 'status': 'publish'})
print(w.action_export()['params']['message'])
mug = env['product.product'].search([('default_code', '=', 'MUG-001')])
env['stock.quant'].with_context(inventory_mode=True).create({'product_id': mug.id,
    'location_id': wh.lot_stock_id.id, 'inventory_quantity': 40}).action_apply_inventory()
backend.action_push_stock()
env.cr.commit()
shirt = env['product.template'].search([('default_code', '=', 'TSH-001')])
try:
    backend._woo_export_product(shirt)
except Exception as e:
    print('variable export:', e)
print('bindings', [(b.model_name, b.external_id) for b in env['dotbd.ecommerce.binding'].search([('model_name','in',('product.category','product.template'))])][-4:])
