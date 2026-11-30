# -*- coding: utf-8 -*-
"""Order changes on Shopify followed in Odoo, order edits from Odoo, customers
and orders sent to Shopify, POS filter, segments, B2B companies, import by
date / ID."""
import copy

from odoo.tests.common import TransactionCase, tagged

from .test_shopify_sync import FakeShopify, money, product, variant


class FakeAdvanced(FakeShopify):
    segments = [{'id': 'gid://shopify/Segment/1', 'name': 'VIP'}]
    members = {'gid://shopify/Segment/1': [{'id': 'gid://shopify/CustomerSegmentMember/9'}]}
    companies = []

    def paginate(self, query, path, variables=None, page_size=100, limit=None):
        if path == ['segments']:
            return iter(self.segments)
        if path == ['customerSegmentMembers']:
            return iter(self.members.get(variables['segment'], []))
        if path == ['companies']:
            return iter(self.companies)
        if path == ['orders'] and variables and variables.get('query'):
            self.calls.append(('orders.query', variables['query']))
        return super().paginate(query, path, variables, page_size, limit)

    def query(self, query, variables=None):
        if 'company(id' in query:
            return {'company': next((c for c in self.companies if c['id'] == variables['id']), None)}
        return super().query(query, variables)

    def mutate(self, mutation, variables, key):
        self.calls.append((key, variables))
        if key == 'orderEditBegin':
            order = self.orders[variables['id']]
            return {'calculatedOrder': {'id': 'gid://shopify/CalculatedOrder/1', 'lineItems': {'nodes': [
                {'id': 'gid://shopify/CalculatedLineItem/%s' % l['id'].rsplit('/', 1)[-1], 'quantity': l['quantity'],
                 'variant': l['variant']} for l in order['lineItems']['nodes']]}}}
        if key == 'orderEditCommit':
            return {'order': {'id': 'x', 'lineItems': {'nodes': [
                {'id': 'gid://shopify/LineItem/1', 'currentQuantity': 5, 'variant': {'id': 'gid://shopify/ProductVariant/11'}},
                {'id': 'gid://shopify/LineItem/2', 'currentQuantity': 1, 'variant': {'id': 'gid://shopify/ProductVariant/12'}}]}}}
        if key == 'customerSet':
            return {'customer': {'id': 'gid://shopify/Customer/500'}}
        if key == 'orderCreate':
            return {'order': {'id': 'gid://shopify/Order/9000', 'name': '#9000', 'lineItems': {'nodes': [
                {'id': 'gid://shopify/LineItem/90001', 'variant': {'id': 'gid://shopify/ProductVariant/11'}}]}}}
        return {}


@tagged('post_install', '-at_install')
class TestShopifyAdvanced(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = cls.env['dotbd.shopify.store'].create({
            'name': 'Adv Store', 'shop_domain': 'adv-store', 'client_id': 'c', 'client_secret': 's',
            'import_test_orders': True})
        cls.store.state = 'connected'

    def setUp(self):
        super().setUp()
        self.fake = FakeAdvanced()
        self.patch(type(self.store), '_client', lambda s: self.fake)
        self.fake.products = {'gid://shopify/Product/1': product(1, 'Adv Mug', [variant(11, 10, 'ADV-1')]),
                              'gid://shopify/Product/2': product(2, 'Adv Cup', [variant(12, 4, 'ADV-2')])}
        self.store.with_context(shopify_force_import=True)._import_products()
        self.Binding = self.env['dotbd.shopify.binding']

    def _line(self, lid, vid, qty, price):
        return {'id': 'gid://shopify/LineItem/%s' % lid, 'name': 'item %s' % lid, 'sku': None, 'quantity': qty,
                'currentQuantity': qty, 'variant': {'id': 'gid://shopify/ProductVariant/%s' % vid},
                'product': {'id': 'gid://shopify/Product/%s' % (vid - 10)}, 'originalUnitPriceSet': money(price),
                'discountAllocations': [], 'taxLines': []}

    def _order(self, oid=700, lines=None, **extra):
        node = {'id': 'gid://shopify/Order/%s' % oid, 'legacyResourceId': str(oid), 'name': '#%s' % oid,
                'createdAt': '2026-12-01T09:00:00Z', 'processedAt': '2026-12-01T09:00:00Z',
                'updatedAt': '2026-12-01T09:00:00Z', 'cancelledAt': None, 'test': True, 'sourceName': 'web',
                'email': 'adv@example.com', 'phone': None, 'note': None, 'tags': [],
                'displayFinancialStatus': 'PAID', 'displayFulfillmentStatus': 'UNFULFILLED',
                'currencyCode': 'USD', 'presentmentCurrencyCode': 'USD', 'taxesIncluded': False,
                'paymentGatewayNames': [], 'discountCodes': [], 'customer': None, 'purchasingEntity': None,
                'billingAddress': {'firstName': 'Adv', 'lastName': 'Buyer', 'company': None, 'address1': '1 Rd',
                                   'address2': None, 'city': 'A', 'zip': '1', 'provinceCode': None,
                                   'countryCodeV2': 'US', 'phone': None},
                'shippingAddress': None, 'fulfillments': [], 'refunds': [],
                'totalPriceSet': money(0), 'totalTaxSet': money(0), 'totalReceivedSet': money(0),
                'lineItems': {'nodes': lines or [self._line(1, 11, 2, 10)]}, 'shippingLines': {'nodes': []}}
        node.update(extra)
        return node

    def _import(self, node):
        self.fake.orders[node['id']] = node
        self.store._import_orders(ids=[node['id']])
        return self.Binding.find(self.store, 'sale.order', node['id'])

    def test_changes_on_shopify_are_followed(self):
        node = self._order(lines=[self._line(1, 11, 2, 10), self._line(2, 12, 1, 4)])
        order = self._import(node)
        changed = copy.deepcopy(node)
        changed['lineItems']['nodes'][0]['currentQuantity'] = 3
        changed['lineItems']['nodes'][1]['currentQuantity'] = 0
        changed['lineItems']['nodes'].append(self._line(3, 12, 2, 4))
        changed['shippingAddress'] = {'firstName': 'New', 'lastName': 'Place', 'company': None, 'address1': '9 New St',
                                      'address2': None, 'city': 'B', 'zip': '2', 'provinceCode': None,
                                      'countryCodeV2': 'US', 'phone': None}
        self._import(changed)
        qty = {l.shopify_line_gid: l.product_uom_qty for l in order.order_line}
        self.assertEqual(qty, {'gid://shopify/LineItem/1': 3, 'gid://shopify/LineItem/2': 0,
                               'gid://shopify/LineItem/3': 2})
        self.assertEqual(order.partner_shipping_id.street, '9 New St')
        self.assertFalse(self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'order_edit')]),
                         'a change from Shopify is not sent back')

    def test_edit_in_odoo_goes_to_shopify(self):
        node = self._order(701)
        order = self._import(node)
        line = order.order_line.filtered(lambda l: l.shopify_line_gid)
        line.product_uom_qty = 5
        cup = self.Binding.find(self.store, 'product.product', 'gid://shopify/ProductVariant/12')
        order.order_line = [(0, 0, {'product_id': cup.id, 'product_uom_qty': 1})]
        jobs = self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'order_edit')])
        self.assertEqual(len(jobs), 1)
        jobs._process_one()
        keys = [k for k, _v in self.fake.calls]
        self.assertEqual(keys[-4:], ['orderEditBegin', 'orderEditSetQuantity', 'orderEditAddVariant', 'orderEditCommit'])
        new_line = order.order_line.filtered(lambda l: l.product_id == cup)
        self.assertEqual(new_line.shopify_line_gid, 'gid://shopify/LineItem/2', 'linked to the Shopify line')

    def test_customer_and_order_sent_to_shopify(self):
        partner = self.env['res.partner'].create({'name': 'Out Going', 'email': 'out@example.com', 'street': '4 Lane',
                                                  'city': 'C', 'country_id': self.env.ref('base.us').id})
        self.store._export_customer(partner)
        self.assertEqual([k for k, _v in self.fake.calls], ['customerSet', 'customerAddressCreate'])
        self.assertEqual(self.Binding.for_record(self.store, partner).shopify_gid, 'gid://shopify/Customer/500')
        mug = self.Binding.find(self.store, 'product.product', 'gid://shopify/ProductVariant/11')
        order = self.env['sale.order'].create({'partner_id': partner.id, 'order_line': [
            (0, 0, {'product_id': mug.id, 'product_uom_qty': 2, 'price_unit': 10})]})
        order.action_confirm()
        self.store._export_order(order)
        key, variables = self.fake.calls[-1]
        self.assertEqual(key, 'orderCreate')
        self.assertEqual(variables['o']['customer'], {'toAssociate': {'id': 'gid://shopify/Customer/500'}})
        self.assertEqual(variables['o']['lineItems'][0]['variantId'], 'gid://shopify/ProductVariant/11')
        self.assertEqual(order.shopify_store_id, self.store)
        self.assertEqual(order.order_line.shopify_line_gid, 'gid://shopify/LineItem/90001')

    def test_pos_orders_can_be_left_out(self):
        self.store.import_pos_orders = False
        self.assertFalse(self._import(self._order(702, sourceName='pos')))
        self.store.import_pos_orders = True
        self.assertTrue(self._import(self._order(703, sourceName='pos')))

    def test_segments_become_tags(self):
        partner = self.env['res.partner'].create({'name': 'VIP Buyer'})
        self.Binding.bind(self.store, partner, 'gid://shopify/Customer/9')
        self.store._import_segments()
        self.assertIn('Shopify: VIP', partner.category_id.mapped('name'))

    def test_b2b_company_and_order(self):
        self.fake.customers['gid://shopify/Customer/31'] = {
            'id': 'gid://shopify/Customer/31', 'legacyResourceId': '31', 'firstName': 'Buyer', 'lastName': 'B2B',
            'displayName': 'Buyer B2B', 'note': None, 'tags': [], 'updatedAt': '2026-12-01T00:00:00Z',
            'taxExempt': False, 'defaultEmailAddress': {'emailAddress': 'b2b@example.com'}, 'defaultPhoneNumber': None,
            'defaultAddress': None}
        self.fake.companies = [{'id': 'gid://shopify/Company/1', 'name': 'Snow Corp', 'externalId': 'SC-1',
                                'note': None, 'updatedAt': '2026-12-01T00:00:00Z',
                                'contacts': {'nodes': [{'customer': {'id': 'gid://shopify/Customer/31'}}]},
                                'locations': {'nodes': [{'id': 'gid://shopify/CompanyLocation/5', 'name': 'Snow Corp HQ',
                                                         'billingAddress': {'address1': '1 Peak', 'city': 'Alps',
                                                                            'zip': '100', 'countryCode': 'US'},
                                                         'shippingAddress': None}]}}]
        self.store._import_companies()
        company = self.Binding.find(self.store, 'res.partner', 'gid://shopify/Company/1')
        # Odoo 20 computes is_company (it needs a VAT number): check the structure.
        self.assertFalse(company.parent_id)
        self.assertEqual(company.ref, 'SC-1')
        buyer = self.Binding.find(self.store, 'res.partner', 'gid://shopify/Customer/31')
        self.assertEqual(buyer.parent_id, company)
        self.assertIn('Snow Corp HQ', company.child_ids.mapped('name'))
        self.store.b2b_mode = True
        order = self._import(self._order(704, customer={'id': 'gid://shopify/Customer/31'}, purchasingEntity={
            'company': {'id': 'gid://shopify/Company/1'}, 'location': {'id': 'gid://shopify/CompanyLocation/5'}}))
        self.assertEqual(order.partner_invoice_id, company)
        self.assertEqual(order.partner_shipping_id.name, 'Snow Corp HQ')

    def test_import_wizard_by_date_and_by_id(self):
        Wizard = self.env['dotbd.shopify.import.wizard']
        wizard = Wizard.create({'store_id': self.store.id, 'what': 'order', 'mode': 'date',
                                'date_from': '2026-01-01', 'date_to': '2026-01-31'})
        self.assertEqual(wizard._query(), "created_at:>='2026-01-01' AND created_at:<='2026-01-31T23:59:59'")
        wizard.action_import()
        self.assertIn(('orders.query', wizard._query()), self.fake.calls)
        wizard = Wizard.create({'store_id': self.store.id, 'what': 'order', 'mode': 'ids', 'shopify_ids': '705, #1004'})
        self.assertEqual(wizard._gids(), (['gid://shopify/Order/705'], ['#1004']))
