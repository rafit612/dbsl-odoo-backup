# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.dotbd_shopify_connector.tests.test_shopify_sync import FakeShopify


class FakeCheckouts(FakeShopify):
    checkouts = []

    def paginate(self, query, path, variables=None, page_size=100, limit=None):
        if path == ['abandonedCheckouts']:
            return iter(self.checkouts)
        return super().paginate(query, path, variables, page_size, limit)


@tagged('post_install', '-at_install')
class TestShopifyCrm(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = cls.env['dotbd.shopify.store'].create({'name': 'CRM Store', 'shop_domain': 'crm-store',
                                                           'client_id': 'c', 'client_secret': 's'})
        cls.store.state = 'connected'

    def setUp(self):
        super().setUp()
        self.fake = FakeCheckouts()
        self.patch(type(self.store), '_client', lambda s: self.fake)

    def _checkout(self, completed=None):
        return {'id': 'gid://shopify/AbandonedCheckout/1', 'name': '#C1', 'createdAt': '2026-12-01T00:00:00Z',
                'updatedAt': '2026-12-01T00:00:00Z', 'completedAt': completed,
                'abandonedCheckoutUrl': 'https://x.myshopify.com/recover/1',
                'customer': None, 'totalPriceSet': {'shopMoney': {'amount': '75.5', 'currencyCode': 'USD'}},
                'lineItems': {'nodes': [{'title': 'Board', 'variantTitle': '150 cm', 'quantity': 1, 'variant': None}]}}

    def test_checkout_becomes_lead_then_won(self):
        self.fake.checkouts = [self._checkout()]
        self.assertEqual(self.store._import_checkouts()['created_count'], 1)
        lead = self.env['dotbd.shopify.binding'].find(self.store, 'crm.lead', 'gid://shopify/AbandonedCheckout/1')
        self.assertEqual(lead.expected_revenue, 75.5)
        self.assertIn('recover/1', lead.description)
        self.fake.checkouts = [self._checkout(completed='2026-12-02T00:00:00Z')]
        self.store._import_checkouts()
        self.assertEqual(lead.probability, 100)

    def test_order_wins_the_customers_lead(self):
        partner = self.env['res.partner'].create({'name': 'Back Again', 'email': 'back@example.com'})
        self.fake.checkouts = [self._checkout()]
        self.store._import_checkouts()
        lead = self.env['dotbd.shopify.binding'].find(self.store, 'crm.lead', 'gid://shopify/AbandonedCheckout/1')
        lead.partner_id = partner
        order = self.env['sale.order'].create({'partner_id': partner.id, 'client_order_ref': '#77'})
        self.store._order_created(order, {})
        self.assertEqual(lead.probability, 100)
