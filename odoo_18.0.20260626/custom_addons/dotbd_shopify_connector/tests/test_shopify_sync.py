# -*- coding: utf-8 -*-
"""Shopify connector without Shopify: a fake GraphQL client answers with the
same shapes the 2026-10 API returns (checked against the live dev store)."""
import base64
import hashlib
import hmac

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

from ..controllers.main import valid_hmac


def money(amount, presentment=None, code='USD', pcode='EUR'):
    return {'shopMoney': {'amount': str(amount), 'currencyCode': code},
            'presentmentMoney': {'amount': str(presentment if presentment is not None else amount),
                                 'currencyCode': pcode}}


def variant(vid, price, sku=None, options=(), barcode=None, tracked=True):
    return {'id': 'gid://shopify/ProductVariant/%s' % vid, 'sku': sku, 'price': str(price), 'compareAtPrice': None,
            'barcodes': {'nodes': [{'value': barcode}] if barcode else []},
            'selectedOptions': [{'name': n, 'value': v} for n, v in options] or [{'name': 'Title', 'value': 'Default Title'}],
            'inventoryItem': {'id': 'gid://shopify/InventoryItem/%s' % vid, 'tracked': tracked,
                              'measurement': {'weight': {'value': 0.5, 'unit': 'KILOGRAMS'}}}}


def product(pid, title, variants, options=None, **extra):
    node = {'id': 'gid://shopify/Product/%s' % pid, 'legacyResourceId': str(pid), 'title': title,
            'handle': title.lower().replace(' ', '-'), 'status': 'ACTIVE', 'descriptionHtml': '<p>%s</p>' % title,
            'description': title, 'vendor': 'DBSL', 'productType': 'Mugs', 'tags': ['kitchen'],
            'updatedAt': '2026-12-01T10:00:00Z', 'hasOnlyDefaultVariant': not options,
            'seo': {'title': title + ' SEO', 'description': None}, 'featuredMedia': None,
            'options': options or [{'name': 'Title', 'position': 1, 'values': ['Default Title']}],
            'variants': {'nodes': variants}}
    node.update(extra)
    return node


class FakeShopify:
    def __init__(self):
        self.products, self.customers, self.orders, self.calls = {}, {}, {}, []

    def query(self, query, variables=None):
        variables = variables or {}
        if 'product(id' in query:
            return {'product': self.products.get(variables['id'])}
        if 'customer(id' in query:
            return {'customer': self.customers.get(variables['id'])}
        if 'order(id' in query:
            return {'order': self.orders.get(variables['id'])}
        if 'shopLocales' in query:
            return {'shopLocales': getattr(self, 'locales', [{'locale': 'en', 'primary': True, 'published': True}])}
        if 'translatableContent' in query:
            return {'translatableResource': {'translatableContent': [
                {'key': 'title', 'value': 'x', 'digest': 'd-title', 'locale': 'en'},
                {'key': 'body_html', 'value': '', 'digest': 'd-body', 'locale': 'en'}]}}
        if 'translations(locale' in query:
            return {'translatableResource': {'translations': getattr(self, 'translations', {}).get(variables['locale'], [])}}
        if 'publications' in query:
            return {'publications': {'nodes': [{'id': 'gid://shopify/Publication/1', 'name': 'Online Store'}]}}
        raise AssertionError('unexpected query %s' % query[:60])

    def paginate(self, query, path, variables=None, page_size=100, limit=None):
        source = {'products': self.products, 'customers': self.customers, 'orders': self.orders}[path[0]]
        return iter(list(source.values()))

    def mutate(self, mutation, variables, key):
        self.calls.append((key, variables))
        if key == 'productSet':
            inp = variables['input']
            pid = (variables.get('identifier') or {}).get('id') or 'gid://shopify/Product/900'
            variants = [variant(900 + i, v['price'], v.get('sku'),
                                [(o['optionName'], o['name']) for o in v['optionValues']])
                        for i, v in enumerate(inp['variants'])]
            opts = None if inp['productOptions'][0]['name'] == 'Title' else [
                {'name': o['name'], 'position': i + 1, 'values': [v['name'] for v in o['values']]}
                for i, o in enumerate(inp['productOptions'])]
            node = product(pid.rsplit('/', 1)[-1], inp['title'], variants, opts,
                           status=inp.get('status', 'ACTIVE'))
            node['id'] = pid
            return {'product': node}
        return {}


@tagged('post_install', '-at_install')
class TestShopifySync(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = cls.env['dotbd.shopify.store'].create({
            'name': 'Test Shopify', 'shop_domain': 'https://Test-Store.myshopify.com/admin',
            'client_id': 'cid', 'client_secret': 'secret', 'state': 'connected', 'import_test_orders': True})
        cls.store.state = 'connected'

    def setUp(self):
        super().setUp()
        self.fake = FakeShopify()
        self.patch(type(self.store), '_client', lambda s: self.fake)

    def test_store_domain_is_cleaned(self):
        self.assertEqual(self.store.shop_domain, 'test-store.myshopify.com')
        other = self.env['dotbd.shopify.store'].create({'name': 'x', 'shop_domain': 'my-shop'})
        self.assertEqual(other.shop_domain, 'my-shop.myshopify.com')

    def test_webhook_signature(self):
        body = b'{"id": 1}'
        good = base64.b64encode(hmac.new(b'secret', body, hashlib.sha256).digest()).decode()
        self.assertTrue(valid_hmac('secret', body, good))
        self.assertFalse(valid_hmac('secret', body + b' ', good))
        self.assertFalse(valid_hmac('secret', body, None))

    def test_import_simple_and_variable_products(self):
        self.fake.products = {
            'gid://shopify/Product/1': product(1, 'Plain Mug', [variant(11, 12, 'MUG-1', barcode='0123456789012')]),
            'gid://shopify/Product/2': product(2, 'Tee', [
                variant(21, 20, 'TEE-S', [('Size', 'S')]), variant(22, 24, 'TEE-L', [('Size', 'L')])],
                options=[{'name': 'Size', 'position': 1, 'values': ['S', 'L']}]),
        }
        counters = self.store.with_context(shopify_force_import=True)._import_products()
        self.assertEqual(counters['created_count'], 2)
        Binding = self.env['dotbd.shopify.binding']
        mug = Binding.find(self.store, 'product.template', 'gid://shopify/Product/1')
        self.assertEqual((mug.default_code, mug.barcode, mug.list_price), ('MUG-1', '0123456789012', 12))
        self.assertEqual(mug.categ_id.name, 'Mugs')
        self.assertEqual(mug.shopify_vendor, 'DBSL')
        self.assertEqual(mug.product_tag_ids.mapped('name'), ['kitchen'])
        tee = Binding.find(self.store, 'product.template', 'gid://shopify/Product/2')
        self.assertEqual(len(tee.product_variant_ids), 2)
        large = Binding.find(self.store, 'product.product', 'gid://shopify/ProductVariant/22')
        self.assertEqual((large.default_code, large.lst_price), ('TEE-L', 24))
        self.assertEqual(Binding.for_record(self.store, large).inventory_item_gid, 'gid://shopify/InventoryItem/22')
        # A second import updates, never duplicates.
        counters = self.store.with_context(shopify_force_import=True)._import_products()
        self.assertEqual((counters['created_count'], counters['updated_count']), (0, 2))

    def test_excluded_product_is_left_alone(self):
        self.fake.products = {'gid://shopify/Product/3': product(3, 'Kept', [variant(31, 5)])}
        self.store.with_context(shopify_force_import=True)._import_products()
        kept = self.env['dotbd.shopify.binding'].find(self.store, 'product.template', 'gid://shopify/Product/3')
        kept.shopify_exclude = True
        self.fake.products['gid://shopify/Product/3']['title'] = 'Renamed'
        self.store.with_context(shopify_force_import=True)._import_products()
        self.assertEqual(kept.name, 'Kept')

    def test_export_product_with_variants_and_publish(self):
        size = self.env['product.attribute'].create({'name': 'Cup Size', 'value_ids': [(0, 0, {'name': 'Small'}),
                                                                                    (0, 0, {'name': 'Large'})]})
        template = self.env['product.template'].create({
            'name': 'Export Cup', 'list_price': 9, 'attribute_line_ids': [
                (0, 0, {'attribute_id': size.id, 'value_ids': [(6, 0, size.value_ids.ids)]})]})
        self.store._export_product(template)
        key, variables = self.fake.calls[0]
        self.assertEqual(key, 'productSet')
        self.assertNotIn('identifier', variables, 'new on Shopify')
        self.assertEqual(variables['input']['status'], 'DRAFT')
        self.assertEqual(variables['input']['productOptions'][0]['name'], 'Cup Size')
        self.assertEqual(len(variables['input']['variants']), 2)
        self.assertEqual(self.fake.calls[1][0], 'publishablePublish')
        Binding = self.env['dotbd.shopify.binding']
        self.assertEqual(len(Binding.search([('model_name', '=', 'product.product'),
                                             ('res_id', 'in', template.product_variant_ids.ids)])), 2)
        self.fake.calls.clear()
        self.store._export_product(template)
        self.assertEqual(self.fake.calls[0][1]['identifier'], {'id': 'gid://shopify/Product/900'})
        self.assertNotIn('status', self.fake.calls[0][1]['input'], 'an update never changes the status')

    def test_change_queues_one_export(self):
        self.store.auto_export_products = True
        template = self.env['product.template'].create({'name': 'Queued Mug'})
        self.env['dotbd.shopify.binding'].bind(self.store, template, 'gid://shopify/Product/77')
        Queue = self.env['dotbd.shopify.queue.line']
        template.list_price = 10
        template.name = 'Queued Mug 2'
        self.assertEqual(Queue.search_count([('store_id', '=', self.store.id), ('resource', '=', 'product_export'),
                                             ('state', '=', 'pending')]), 1)

    def _order(self, oid=500, **extra):
        node = {
            'id': 'gid://shopify/Order/%s' % oid, 'legacyResourceId': str(oid), 'name': '#%s' % oid,
            'createdAt': '2026-12-01T09:00:00Z', 'processedAt': '2026-12-01T09:00:00Z',
            'updatedAt': '2026-12-01T09:05:00Z', 'cancelledAt': None, 'test': True, 'sourceName': 'web',
            'email': 'buyer.%s@example.com' % oid, 'phone': None, 'note': 'Ring twice', 'tags': [],
            'displayFinancialStatus': 'PAID', 'displayFulfillmentStatus': 'UNFULFILLED',
            'currencyCode': 'USD', 'presentmentCurrencyCode': 'EUR', 'taxesIncluded': False,
            'paymentGatewayNames': ['bogus'], 'discountCodes': ['SAVE10'], 'customer': None,
            'billingAddress': {'firstName': 'Rina', 'lastName': 'Das', 'company': None, 'address1': '1 Road',
                               'address2': None, 'city': 'Austin', 'zip': '73301', 'provinceCode': None,
                               'countryCodeV2': 'US', 'phone': None},
            'shippingAddress': {'firstName': 'Rina', 'lastName': 'Das', 'company': None, 'address1': '9 Other Rd',
                                'address2': None, 'city': 'Austin', 'zip': '73301', 'provinceCode': None,
                                'countryCodeV2': 'US', 'phone': None},
            'totalPriceSet': money(41, 38),
            'totalTaxSet': money(0),
            'lineItems': {'nodes': [{
                'id': 'gid://shopify/LineItem/1', 'name': 'Plain Mug', 'sku': 'MUG-1', 'quantity': 3,
                'currentQuantity': 3, 'variant': {'id': 'gid://shopify/ProductVariant/11'},
                'product': {'id': 'gid://shopify/Product/1'}, 'originalUnitPriceSet': money(12, 11),
                'discountAllocations': [{'allocatedAmountSet': money(3, 3)}], 'taxLines': []}]},
            'shippingLines': {'nodes': [{'id': 'gid://shopify/ShippingLine/1', 'title': 'Standard', 'code': 'STD',
                                         'isRemoved': False, 'discountedPriceSet': money(8, 8), 'taxLines': []}]},
        }
        node.update(extra)
        return node

    def test_import_order_with_discount_and_shipping(self):
        self.fake.products = {'gid://shopify/Product/1': product(1, 'Plain Mug', [variant(11, 12, 'MUG-1')])}
        self.fake.orders = {'gid://shopify/Order/500': self._order()}
        counters = self.store._import_orders()
        self.assertEqual(counters['created_count'], 1)
        order = self.env['dotbd.shopify.binding'].find(self.store, 'sale.order', 'gid://shopify/Order/500')
        self.assertEqual(order.state, 'sale')
        self.assertEqual(order.client_order_ref, '#500')
        mug_line = order.order_line.filtered(lambda l: l.product_id.default_code == 'MUG-1')
        self.assertEqual((mug_line.product_uom_qty, mug_line.price_unit), (3, 11.0), '36 - 3 discount = 33 / 3')
        self.assertEqual(order.amount_total, 41)
        self.assertFalse(order.shopify_total_mismatch)
        self.assertNotEqual(order.partner_shipping_id, order.partner_id, 'a separate delivery address')
        self.assertEqual(order.shopify_discount_codes, 'SAVE10')
        # Cancelled on Shopify later → cancelled in Odoo, not sent back.
        self.fake.orders['gid://shopify/Order/500']['cancelledAt'] = '2026-12-01T11:00:00Z'
        self.store._import_orders()
        self.assertEqual(order.state, 'cancel')
        self.assertFalse(self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'order_cancel')]))

    def test_order_filters_and_currency(self):
        self.fake.products = {'gid://shopify/Product/1': product(1, 'Plain Mug', [variant(11, 12, 'MUG-1')])}
        self.fake.orders = {'gid://shopify/Order/501': self._order(501, displayFinancialStatus='PENDING')}
        self.store.order_financial_status = 'paid, partially_paid'
        self.assertEqual(self.store._import_orders()['skipped_count'], 1)
        self.store.order_financial_status = False
        self.store.import_test_orders = False
        self.assertEqual(self.store._import_orders()['skipped_count'], 1, 'test orders off')
        self.store.import_test_orders = True
        eur = self.env.ref('base.EUR')
        self.env['product.pricelist'].search([('currency_id', '=', eur.id)]).active = False
        self.store.order_currency = 'presentment'
        self.store._import_orders()
        order = self.env['dotbd.shopify.binding'].find(self.store, 'sale.order', 'gid://shopify/Order/501')
        self.assertEqual(order.currency_id, eur, 'a pricelist in EUR is made when there is none')
        self.assertEqual(order.amount_total, 38)

    def test_cancel_in_odoo_queues_cancel_on_shopify(self):
        self.fake.products = {'gid://shopify/Product/1': product(1, 'Plain Mug', [variant(11, 12, 'MUG-1')])}
        self.fake.orders = {'gid://shopify/Order/502': self._order(502)}
        self.store._import_orders()
        order = self.env['dotbd.shopify.binding'].find(self.store, 'sale.order', 'gid://shopify/Order/502')
        order.with_context(disable_cancel_warning=True).action_cancel()
        line = self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'order_cancel')])
        self.assertEqual(line.resource_id, str(order.id))
        line._process_one()
        self.assertEqual(self.fake.calls[-1][0], 'orderCancel')
        self.assertEqual(self.fake.calls[-1][1]['id'], 'gid://shopify/Order/502')
        self.assertIs(self.fake.calls[-1][1]['refund'], False, 'cancelling keeps the money unless the store says so')
        self.store.cancel_refunds_payment = True
        line.write({'state': 'pending'})
        line._process_one()
        self.assertIs(self.fake.calls[-1][1]['refund'], True)

    def test_customer_matched_by_email(self):
        existing = self.env['res.partner'].create({'name': 'Known', 'email': 'known@example.com'})
        self.fake.customers = {'gid://shopify/Customer/9': {
            'id': 'gid://shopify/Customer/9', 'legacyResourceId': '9', 'firstName': 'Known', 'lastName': 'Buyer',
            'displayName': 'Known Buyer', 'note': None, 'tags': [], 'updatedAt': '2026-12-01T00:00:00Z',
            'taxExempt': False, 'defaultEmailAddress': {'emailAddress': 'KNOWN@example.com'},
            'defaultPhoneNumber': None,
            'defaultAddress': {'firstName': 'Known', 'lastName': 'Buyer', 'company': 'Acme Ltd',
                               'address1': '5 Lane', 'address2': None, 'city': 'Dhaka', 'zip': '1207',
                               'provinceCode': None, 'countryCodeV2': 'BD', 'phone': None}}}
        counters = self.store._import_customers()
        self.assertEqual(counters['updated_count'], 1)
        self.assertEqual(existing.name, 'Known Buyer')
        self.assertEqual(existing.parent_id.name, 'Acme Ltd')
        self.assertEqual(existing.country_id.code, 'BD')

    def test_webhook_address_needs_https(self):
        self.store.webhook_base_url = 'http://localhost:8069'
        with self.assertRaises(UserError):
            self.store._webhook_address()
        self.store.webhook_base_url = 'https://abc.ngrok.app/'
        self.assertEqual(self.store._webhook_address(),
                         'https://abc.ngrok.app/dotbd_shopify/webhook/%s' % self.store.id)

    def test_public_url_is_the_base_url(self):
        self.env['ir.config_parameter'].sudo().set_param('web.base.url', 'https://erp.example.com')
        self.store.webhook_base_url = False
        self.assertEqual(self.store.public_url, 'https://erp.example.com')
        self.assertEqual(self.store.setup_redirect_url, 'https://erp.example.com/dotbd_shopify/oauth/callback')

    def test_app_setup_values_to_copy(self):
        self.store.webhook_base_url = 'https://odoo.example.com/'
        self.assertEqual(self.store.setup_app_url, 'https://odoo.example.com/odoo')
        self.assertEqual(self.store.setup_redirect_url, 'https://odoo.example.com/dotbd_shopify/oauth/callback')
        self.assertIn('write_products', self.store.setup_scopes)
        self.assertNotIn(' ', self.store.setup_scopes)


class TestShopifyClientPaging(TransactionCase):
    """A page over Shopify's max query cost is asked for again, smaller."""

    def test_costly_page_is_halved(self):
        from ..tools.shopify_api import ShopifyAPI, ShopifyError
        client = ShopifyAPI('x.myshopify.com', lambda: 'token')
        asked = []

        def fake_query(query, variables=None):
            asked.append(variables['first'])
            if variables['first'] > 20:
                raise ShopifyError('Query cost is 1423, which exceeds the single query max cost limit (1000).')
            return {'orders': {'nodes': [{'id': i} for i in range(variables['first'])],
                               'pageInfo': {'hasNextPage': False}}}
        client.query = fake_query
        nodes = list(client.paginate('q', ['orders'], page_size=50))
        self.assertEqual(asked, [50, 25, 12])
        self.assertEqual(len(nodes), 12)
