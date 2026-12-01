# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.dotbd_shopify_connector.tests.test_shopify_sync import product, variant
from odoo.addons.dotbd_shopify_connector.tests.test_shopify_stock import FakeStockShopify, LOC_A


class FakeKits(FakeStockShopify):
    def query(self, query, variables=None):
        if 'bundleComponents' in query:
            return {'product': {'bundleComponents': {'nodes': [
                {'quantity': 2, 'componentProduct': {'id': 'gid://shopify/Product/21'},
                 'componentVariants': {'nodes': [{'id': 'gid://shopify/ProductVariant/211'}]}}]}}}
        return super().query(query, variables)


@tagged('post_install', '-at_install')
class TestShopifyKits(TransactionCase):

    def test_bundle_becomes_kit_and_sends_buildable_stock(self):
        store = self.env['dotbd.shopify.store'].create({'name': 'Kit Store', 'shop_domain': 'kit-store',
                                                        'client_id': 'c', 'client_secret': 's'})
        store.state = 'connected'
        fake = FakeKits()
        self.patch(type(store), '_client', lambda s: fake)
        fake.products = {
            'gid://shopify/Product/21': product(21, 'Wax Stick', [variant(211, 5, 'WAX')]),
            'gid://shopify/Product/20': product(20, 'Wax Kit', [variant(201, 15, 'WAXKIT')],
                                                hasVariantsThatRequiresComponents=True),
        }
        store.with_context(shopify_force_import=True)._import_products()
        Binding = self.env['dotbd.shopify.binding']
        kit = Binding.find(store, 'product.product', 'gid://shopify/ProductVariant/201')
        wax = Binding.find(store, 'product.product', 'gid://shopify/ProductVariant/211')
        bom = self.env['mrp.bom'].search([('product_tmpl_id', '=', kit.product_tmpl_id.id)])
        self.assertEqual((bom.type, bom.bom_line_ids.product_id, bom.bom_line_ids.product_qty), ('phantom', wax, 2))
        store._load_locations()
        warehouse = store.location_ids.filtered(lambda l: l.location_gid == LOC_A).warehouse_ids
        self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': wax.id, 'location_id': warehouse.lot_stock_id.id, 'inventory_quantity': 7}).action_apply_inventory()
        store._push_stock(products=kit)
        self.assertEqual(fake.sent()[-1]['quantity'], 3, '7 sticks make 3 kits of 2')
