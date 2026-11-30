# Seed the live-test Odoo 19 database (run inside `odoo shell`, see seed.sh).
# Idempotent enough to re-run: it reuses the backend by name.
import re

KEYS = open('/home/odoo-dbsl/Downloads/odoo/wp-data/woocommerce-api-keys.txt').read()
CK = re.search(r'woocommerce_ck\s*=\s*(\S+)', KEYS).group(1)
CS = re.search(r'woocommerce_cs\s*=\s*(\S+)', KEYS).group(1)

company = env.company
usd = env.ref('base.USD')
company.write({'name': 'DBSL Demo Store'})
print('company currency', company.currency_id.name, '| default sale tax', company.account_sale_tax_id.display_name)

# Users see prices without being asked to set up a pricelist.
env['res.config.settings'].create({'group_product_pricelist': False}).execute()

Backend = env['dotbd.ecommerce.backend']
backend = Backend.search([('name', '=', 'DBSL Demo Store (WooCommerce)')], limit=1) or Backend.create({
    'name': 'DBSL Demo Store (WooCommerce)',
    'platform': 'woocommerce',
    'location': 'http://localhost:8090',
    'woo_consumer_key': CK,
    'woo_consumer_secret': CS,
    'webhook_base_url': 'http://localhost:8080',
})
backend.action_test_connection()
print('backend', backend.id, backend.state, '|', (backend.last_test_message or '').replace('\n', ' · '))

backend.action_import_products()
backend.action_import_customers()
env.cr.commit()

Binding = env['dotbd.ecommerce.binding']
def by_sku(sku):
    return env['product.product'].search([('default_code', '=', sku)], limit=1)

# Real stock in Odoo — the shop will be told these numbers.
stock = {
    'MUG-001': 25, 'WAL-001': 3, 'TOTE-001': 0,
    'TSH-001-RM': 4, 'TSH-001-RL': 2, 'TSH-001-BM': 6, 'TSH-001-BL': 1,
}
wh = env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
for sku, qty in stock.items():
    product = by_sku(sku)
    if not product:
        # Variants imported from Woo carry the variation SKU only if Odoo kept it.
        print('!! no product for', sku)
        continue
    env['stock.quant'].with_context(inventory_mode=True).create({
        'product_id': product.id, 'location_id': wh.lot_stock_id.id,
        'inventory_quantity': qty,
    }).action_apply_inventory()
env.cr.commit()

for p in env['product.product'].search([('default_code', 'in', list(stock))]):
    print('%-14s %-32s storable=%s on_hand=%s categ=%s' % (
        p.default_code, p.display_name, p.is_storable, p.qty_available, p.categ_id.display_name))

backend.action_push_stock()

# Payment methods: COD = confirm only (cash comes later); online = invoice + payment.
bank = env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', company.id)], limit=1)
PM = env['dotbd.ecommerce.payment.map']
if not PM.search([('backend_id', '=', backend.id), ('woo_gateway_id', '=', 'cod')]):
    PM.create({'backend_id': backend.id, 'woo_gateway_id': 'cod',
               'gateway_title': 'Cash on delivery', 'policy': 'confirm'})
if not PM.search([('backend_id', '=', backend.id), ('woo_gateway_id', '=', 'dbsl_online')]):
    PM.create({'backend_id': backend.id, 'woo_gateway_id': 'dbsl_online',
               'gateway_title': 'Online payment', 'journal_id': bank.id,
               'policy': 'confirm_invoice_paid'})

# Crons: queue worker every minute (and woken on every webhook), polling
# fallback every 2 minutes so a delivery missed while Odoo was down is caught.
q = env.ref('dotbd_wordpress_connector.ir_cron_ecommerce_process_queue')
q.write({'active': True, 'interval_number': 1, 'interval_type': 'minutes'})
s = env.ref('dotbd_wordpress_connector.ir_cron_ecommerce_sync')
s.write({'active': True, 'interval_number': 2, 'interval_type': 'minutes'})
h = env.ref('dotbd_wordpress_connector.ir_cron_ecommerce_check_webhooks')
h.write({'active': True})
env.cr.commit()

backend.action_register_webhooks()
env.cr.commit()
for w in backend.webhook_ids:
    print('webhook', w.topic, w.status, w.delivery_url)

# Admin login for the recording.
admin = env.ref('base.user_admin')
admin.write({'password': 'admin'})
env.cr.commit()
print('SEED DONE')
