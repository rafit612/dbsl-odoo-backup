# -*- coding: utf-8 -*-
"""Sale / compare-at prices, markets (load, prices, orders), metafields both
ways, translations both ways."""
from odoo.tests.common import TransactionCase, tagged

from .test_shopify_sync import FakeShopify, money, product, variant


class FakeCatalog(FakeShopify):
    markets = [{'id': 'gid://shopify/Market/1', 'name': 'Canada', 'handle': 'canada', 'status': 'ACTIVE',
                'conditions': {'regionsCondition': {'regions': {'nodes': [{'code': 'CA'}]}}},
                'catalogs': {'nodes': [{'id': 'gid://shopify/MarketCatalog/1', 'title': 'Canada',
                                        'priceList': {'id': 'gid://shopify/PriceList/1', 'currency': 'CAD'}}]}}]

    def paginate(self, query, path, variables=None, page_size=100, limit=None):
        if path == ['markets']:
            return iter(self.markets)
        return super().paginate(query, path, variables, page_size, limit)

    def mutate(self, mutation, variables, key):
        if key in ('priceListFixedPricesAdd', 'metafieldsSet', 'translationsRegister', 'customerSet',
                   'customerAddressCreate'):
            self.calls.append((key, variables))
            return {'customer': {'id': 'gid://shopify/Customer/600'}} if key == 'customerSet' else {}
        return super().mutate(mutation, variables, key)


@tagged('post_install', '-at_install')
class TestShopifyCatalog(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = cls.env['dotbd.shopify.store'].create({'name': 'Cat Store', 'shop_domain': 'cat-store',
                                                           'client_id': 'c', 'client_secret': 's',
                                                           'import_test_orders': True})
        cls.store.state = 'connected'

    def setUp(self):
        super().setUp()
        self.fake = FakeCatalog()
        self.patch(type(self.store), '_client', lambda s: self.fake)
        self.Binding = self.env['dotbd.shopify.binding']

    def test_sale_pricelist_and_compare_at(self):
        Item = self.env['product.pricelist.item']
        rule = {'compute_price': 'percentage', 'percent_price': 20} if 'percent_price' in Item._fields \
            else {'compute_price': 'discount', 'price_discount': 20}     # Odoo 20
        pricelist = self.env['product.pricelist'].create({'name': 'Sale', 'item_ids': [
            (0, 0, dict(rule, applied_on='3_global'))]})
        self.store.sale_pricelist_id = pricelist
        template = self.env['product.template'].create({'name': 'Sale Board', 'list_price': 100})
        self.store._export_product(template)
        sent = self.fake.calls[0][1]['input']['variants'][0]
        self.assertEqual((sent['price'], sent['compareAtPrice']), ('80.00', '100.00'))
        node = product(5, 'Compared', [dict(variant(51, 70), compareAtPrice='90.00')])
        self.fake.products = {node['id']: node}
        self.store.with_context(shopify_force_import=True)._import_products()
        compared = self.Binding.find(self.store, 'product.product', 'gid://shopify/ProductVariant/51')
        self.assertEqual(compared.shopify_compare_at_price, 90.0)

    def test_markets_prices_and_orders(self):
        self.store._load_markets()
        market = self.store.market_ids
        self.assertEqual((market.name, market.country_ids.mapped('code'), market.currency_id.name),
                         ('Canada', ['CA'], 'CAD'))
        cad = self.env.ref('base.CAD')
        cad.active = True
        pricelist = self.env['product.pricelist'].create({'name': 'CAD', 'currency_id': cad.id})
        branch = self.env['res.company'].create({'name': 'Canada Branch', 'parent_id': self.env.company.id})
        market.write({'pricelist_id': pricelist.id, 'company_id': branch.id})
        board = self.env['product.product'].create({'name': 'Market Board', 'list_price': 50})
        self.Binding.bind(self.store, board, 'gid://shopify/ProductVariant/61')
        self.store._push_market_prices()
        key, variables = self.fake.calls[-1]
        self.assertEqual(key, 'priceListFixedPricesAdd')
        self.assertEqual(variables['prices'][0]['price']['currencyCode'], 'CAD')
        node = {'shippingAddress': {'countryCodeV2': 'CA'}, 'presentmentCurrencyCode': 'CAD', 'currencyCode': 'USD'}
        self.store.order_currency = 'presentment'
        self.assertEqual(self.store._order_pricelist(node), pricelist)
        self.assertEqual(self.store._order_market(node), market)

    def test_metafields_both_ways(self):
        field = self.env['ir.model.fields']._get('product.template', 'description_purchase')
        self.env['dotbd.shopify.metafield.map'].create({'store_id': self.store.id, 'applies_to': 'product',
                                                        'namespace': 'custom', 'key': 'supplier_note',
                                                        'metafield_type': 'multi_line_text_field',
                                                        'field_id': field.id, 'direction': 'both'})
        node = product(7, 'Meta Board', [variant(71, 30)])
        node['metafields'] = {'nodes': [{'namespace': 'custom', 'key': 'supplier_note', 'type': 'multi_line_text_field',
                                         'value': 'Fragile'},
                                        {'namespace': 'specs', 'key': 'length', 'type': 'number_integer', 'value': '155'}]}
        self.fake.products = {node['id']: node}
        self.store.with_context(shopify_force_import=True)._import_products()
        template = self.Binding.find(self.store, 'product.template', node['id'])
        self.assertEqual(template.description_purchase, 'Fragile')
        self.assertEqual(template.shopify_metafields, {'custom.supplier_note': 'Fragile', 'specs.length': '155'})
        template.description_purchase = 'Handle with care'
        payload = self.store._product_payload(template)
        self.assertEqual(payload['metafields'], [{'namespace': 'custom', 'key': 'supplier_note',
                                                  'type': 'multi_line_text_field', 'value': 'Handle with care'}])
        self.assertTrue(self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'product_export'),
                                                                     ('resource_id', '=', str(template.id))]),
                        'a mapped field change is sent')

    def test_translations_both_ways(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.env.cr.cache.pop('dotbd_shopify_locales', None)   # an earlier test may have cached "no locales"
        self.fake.locales = [{'locale': 'en', 'primary': True, 'published': True},
                             {'locale': 'fr', 'primary': False, 'published': True}]
        template = self.env['product.template'].create({'name': 'Snow Board'})
        template.with_context(lang='fr_FR').name = 'Planche à neige'
        self.store._export_product(template)
        key, variables = [c for c in self.fake.calls if c[0] == 'translationsRegister'][0]
        self.assertEqual(variables['t'], [{'locale': 'fr', 'key': 'title', 'value': 'Planche à neige',
                                           'translatableContentDigest': 'd-title'}])
        self.env.cr.cache.pop('dotbd_shopify_locales', None)
        self.fake.translations = {'fr': [{'key': 'title', 'value': 'Planche (Shopify)'}]}
        node = product(8, 'Imported Board', [variant(81, 10)])
        self.fake.products = {node['id']: node}
        self.store.with_context(shopify_force_import=True)._import_products()
        imported = self.Binding.find(self.store, 'product.template', node['id'])
        self.assertEqual(imported.with_context(lang='fr_FR').name, 'Planche (Shopify)')
        self.assertEqual(imported.with_context(lang='en_US').name, 'Imported Board')

    def test_customer_metafields_sent(self):
        field = self.env['ir.model.fields']._get('res.partner', 'ref')
        self.env['dotbd.shopify.metafield.map'].create({'store_id': self.store.id, 'applies_to': 'customer',
                                                        'namespace': 'custom', 'key': 'erp_ref', 'field_id': field.id})
        partner = self.env['res.partner'].create({'name': 'Meta Buyer', 'email': 'meta@example.com', 'ref': 'C-42'})
        self.store._export_customer(partner)
        key, variables = self.fake.calls[-1]
        self.assertEqual(key, 'metafieldsSet')
        self.assertEqual(variables['m'][0], {'namespace': 'custom', 'key': 'erp_ref', 'type': 'single_line_text_field',
                                             'value': 'C-42', 'ownerId': 'gid://shopify/Customer/600'})
