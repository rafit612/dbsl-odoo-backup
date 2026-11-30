# -*- coding: utf-8 -*-
"""Taxes (excluded and included), gateway workflow, refunds both ways,
payouts and the profit report, against a fake Shopify."""
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.dotbd_shopify_connector.tests.test_shopify_sync import FakeShopify, money, product, variant


class FakeAccountShopify(FakeShopify):
    payouts = []

    transactions = []
    refunds = []

    def query(self, query, variables=None):
        if 'refunds { id note }' in query:
            return {'order': {'refunds': self.refunds}}
        if 'transactions {' in query:
            return {'order': {'transactions': self.transactions}}
        if query.strip() == '{ shopifyPaymentsAccount { id } }':
            return {'shopifyPaymentsAccount': {'id': 'gid://shopify/ShopifyPaymentsAccount/1'} if self.payouts else None}
        return super().query(query, variables)

    def paginate(self, query, path, variables=None, page_size=100, limit=None):
        if path == ['shopifyPaymentsAccount', 'payouts']:
            return iter(self.payouts)
        return super().paginate(query, path, variables, page_size, limit)

    def mutate(self, mutation, variables, key):
        if key == 'refundCreate':
            self.calls.append((key, variables))
            return {'refund': {'id': 'gid://shopify/Refund/77'}}
        return super().mutate(mutation, variables, key)


@tagged('post_install', '-at_install')
class TestShopifyAccount(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.company.chart_template:
            cls.env['account.chart.template'].try_loading('generic_coa', company=cls.env.company, install_demo=False)
        cls.store = cls.env['dotbd.shopify.store'].create({
            'name': 'Acc Store', 'shop_domain': 'acc-store', 'client_id': 'c', 'client_secret': 's',
            'import_test_orders': True})
        cls.store.state = 'connected'
        cls.bank = cls.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', cls.env.company.id)],
                                                     limit=1)
        plan = cls.env['account.analytic.plan'].create({'name': 'Shopify Stores'})
        cls.analytic = cls.env['account.analytic.account'].create({'name': 'Acc Store', 'plan_id': plan.id})
        cls.store.analytic_account_id = cls.analytic

    def setUp(self):
        super().setUp()
        self.fake = FakeAccountShopify()
        self.patch(type(self.store), '_client', lambda s: self.fake)
        self.fake.products = {'gid://shopify/Product/1': product(1, 'Tax Mug', [variant(11, 100, 'TAXMUG')])}

    def _order(self, oid, included=False, gst=9.0, status='PAID', gateway='bogus', refunds=None):
        price = 100.0
        tax = round(price * gst / (100 + gst), 2) if included else round(price * gst / 100, 2)
        total = price if included else price + tax
        return {
            'id': 'gid://shopify/Order/%s' % oid, 'legacyResourceId': str(oid), 'name': '#%s' % oid,
            'createdAt': '2026-12-01T09:00:00Z', 'processedAt': '2026-12-01T09:00:00Z',
            'updatedAt': '2026-12-01T09:05:00Z', 'cancelledAt': None, 'test': True, 'sourceName': 'web',
            'email': 'tax.%s@example.com' % oid, 'phone': None, 'note': None, 'tags': [],
            'displayFinancialStatus': status, 'displayFulfillmentStatus': 'UNFULFILLED',
            'currencyCode': 'USD', 'presentmentCurrencyCode': 'USD', 'taxesIncluded': included,
            'paymentGatewayNames': [gateway], 'discountCodes': [], 'customer': None,
            'billingAddress': {'firstName': 'Tax', 'lastName': 'Payer', 'company': None, 'address1': 'x',
                               'address2': None, 'city': 'Y', 'zip': '1', 'provinceCode': None,
                               'countryCodeV2': 'US', 'phone': None},
            'shippingAddress': None, 'fulfillments': [],
            'totalPriceSet': money(total), 'totalTaxSet': money(tax), 'totalReceivedSet': money(total),
            'refunds': refunds or [],
            'lineItems': {'nodes': [{
                'id': 'gid://shopify/LineItem/%s1' % oid, 'name': 'Tax Mug', 'sku': 'TAXMUG', 'quantity': 1,
                'currentQuantity': 1, 'variant': {'id': 'gid://shopify/ProductVariant/11'},
                'product': {'id': 'gid://shopify/Product/1'}, 'originalUnitPriceSet': money(price),
                'discountAllocations': [],
                'taxLines': [{'title': 'GST', 'rate': gst / 100, 'priceSet': money(tax)}]}]},
            'shippingLines': {'nodes': []},
        }

    def _import(self, node):
        self.fake.orders = {node['id']: node}
        self.store._import_orders()
        return self.env['dotbd.shopify.binding'].find(self.store, 'sale.order', node['id'])

    def test_tax_mapped_and_total_matches(self):
        order = self._import(self._order(801))
        tax = order.order_line.tax_ids
        self.assertEqual((tax.amount, tax.price_include), (9.0, False))
        self.assertEqual(order.amount_total, 109.0)
        self.assertFalse(order.shopify_total_mismatch)
        self.assertEqual(self.store.tax_map_ids.tax_id, tax)
        order2 = self._import(self._order(802))
        self.assertEqual(order2.order_line.tax_ids, tax, 'the mapping is reused')

    def test_tax_included(self):
        order = self._import(self._order(803, included=True))
        self.assertTrue(order.order_line.tax_ids.price_include)
        self.assertEqual(order.amount_total, 100.0)
        self.assertFalse(order.shopify_total_mismatch)

    def test_gateway_workflow_and_analytic(self):
        self.env['dotbd.shopify.payment.map'].create({'store_id': self.store.id, 'gateway': 'bogus',
                                                      'policy': 'paid', 'journal_id': self.bank.id})
        order = self._import(self._order(804))
        invoice = order.invoice_ids
        self.assertEqual(invoice.state, 'posted')
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))
        self.assertEqual(order.order_line.analytic_distribution, {str(self.analytic.id): 100})

    def test_unknown_gateway_is_invoiced_not_paid(self):
        order = self._import(self._order(805, gateway='Cash on Delivery (COD)', status='PENDING'))
        self.assertEqual(order.invoice_ids.payment_state, 'not_paid')
        self.assertEqual(self.store.payment_map_ids.mapped('gateway'), ['Cash on Delivery (COD)'])

    def test_shopify_refund_becomes_credit_note_once(self):
        self.env['dotbd.shopify.payment.map'].create({'store_id': self.store.id, 'gateway': 'bogus',
                                                      'policy': 'paid', 'journal_id': self.bank.id})
        node = self._order(806)
        order = self._import(node)
        node['refunds'] = [{'id': 'gid://shopify/Refund/1', 'createdAt': '2026-12-01T10:00:00Z', 'note': 'damaged',
                            'totalRefundedSet': money(109.0), 'refundShippingLines': {'nodes': []},
                            'refundLineItems': {'nodes': [{'quantity': 1, 'lineItem': {'id': 'gid://shopify/LineItem/8061'},
                                                           'subtotalSet': money(100)}]}}]
        node['displayFinancialStatus'] = 'REFUNDED'
        self._import(node)
        self._import(node)
        credits = order.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        self.assertEqual(len(credits), 1)
        self.assertEqual((credits.state, credits.amount_total), ('posted', 109.0))
        self.assertFalse(self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'refund_export')]),
                         'a refund from Shopify is not sent back')

    def test_odoo_credit_note_goes_to_shopify(self):
        order = self._import(self._order(807))
        invoice = order.invoice_ids
        wizard = self.env['account.move.reversal'].with_context(active_model='account.move', active_ids=invoice.ids)\
            .create({'reason': 'goodwill', 'journal_id': invoice.journal_id.id})
        credit = self.env['account.move'].browse(wizard.refund_moves()['res_id'])
        credit.action_post()
        line = self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'refund_export')])
        self.assertEqual(line.resource_id, str(credit.id))
        line._process_one()
        key, variables = self.fake.calls[-1]
        self.assertEqual(key, 'refundCreate')
        self.assertEqual(variables['input']['refundLineItems'],
                         [{'lineItemId': 'gid://shopify/LineItem/8071', 'quantity': 1, 'restockType': 'NO_RESTOCK'}])
        self.assertNotIn('transactions', variables['input'], 'money moves only when the store says so')
        self.assertTrue(variables['key'].startswith('odoo-refund-%s-%s-' % (self.env.cr.dbname, credit.id)))
        self.assertTrue(variables['input']['note'].startswith(credit.name))

    def test_refund_already_on_shopify_is_not_made_twice(self):
        order = self._import(self._order(809))
        invoice = order.invoice_ids
        wizard = self.env['account.move.reversal'].with_context(active_model='account.move', active_ids=invoice.ids)\
            .create({'reason': 'retry', 'journal_id': invoice.journal_id.id})
        credit = self.env['account.move'].browse(wizard.refund_moves()['res_id'])
        credit.action_post()
        self.fake.refunds = [{'id': 'gid://shopify/Refund/91', 'note': '%s: earlier attempt' % credit.name}]
        calls = len(self.fake.calls)
        self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'refund_export')])._process_one()
        self.assertEqual(len(self.fake.calls), calls, 'no second refundCreate')
        self.assertEqual(self.env['dotbd.shopify.binding'].for_record(self.store, credit).shopify_gid,
                         'gid://shopify/Refund/91')

    def test_money_refund_points_at_the_payment(self):
        order = self._import(self._order(808))
        self.store.refund_money_on_shopify = True
        self.fake.transactions = [
            {'id': 'gid://shopify/OrderTransaction/1', 'kind': 'AUTHORIZATION', 'status': 'SUCCESS', 'gateway': 'bogus',
             'amountSet': {'shopMoney': {'amount': '500.0'}}},
            {'id': 'gid://shopify/OrderTransaction/2', 'kind': 'SALE', 'status': 'SUCCESS', 'gateway': 'bogus',
             'amountSet': {'shopMoney': {'amount': '500.0'}}}]
        invoice = order.invoice_ids
        wizard = self.env['account.move.reversal'].with_context(active_model='account.move', active_ids=invoice.ids)\
            .create({'reason': 'scratched', 'journal_id': invoice.journal_id.id})
        credit = self.env['account.move'].browse(wizard.refund_moves()['res_id'])
        credit.action_post()
        self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'refund_export')])._process_one()
        transaction = self.fake.calls[-1][1]['input']['transactions'][0]
        self.assertEqual(transaction['parentId'], 'gid://shopify/OrderTransaction/2', 'refund the captured payment')
        self.assertEqual(transaction['gateway'], 'bogus')
        self.assertEqual(transaction['kind'], 'REFUND')
        self.assertEqual(float(transaction['amount']), credit.amount_total)

    def test_payout_entry_and_profit_report(self):
        order = self._import(self._order(808))
        clearing = self.env['account.account'].search([('account_type', '=', 'asset_current'),
                                                       ('company_ids', 'in', self.env.company.id)], limit=1)
        fees = self.env['account.account'].search([('account_type', '=', 'expense'),
                                                   ('company_ids', 'in', self.env.company.id)], limit=1)
        self.store.write({'payout_journal_id': self.bank.id, 'payout_clearing_account_id': clearing.id,
                          'payout_fee_account_id': fees.id})
        self.fake.payouts = [{'id': 'gid://shopify/ShopifyPaymentsPayout/5', 'legacyResourceId': '5',
                              'issuedAt': '2026-12-02T00:00:00Z', 'status': 'PAID',
                              'net': {'amount': '105.50', 'currencyCode': 'USD'},
                              'summary': {'chargesGross': {'amount': '109.00'}, 'chargesFee': {'amount': '3.50'},
                                          'refundsFeeGross': {'amount': '0'}, 'refundsFee': {'amount': '0'},
                                          'adjustmentsGross': {'amount': '0'}, 'adjustmentsFee': {'amount': '0'}}}]
        self.assertEqual(self.store._import_payouts()['created_count'], 1)
        saved, self.fake.payouts = self.fake.payouts, []
        with self.assertRaisesRegex(Exception, 'no Shopify Payments account'):
            self.store._import_payouts()
        self.fake.payouts = saved
        self.assertEqual(self.store._import_payouts()['created_count'], 0, 'once')
        self.env.flush_all()
        rows = self.env['dotbd.shopify.profit.report'].search([('store_id', '=', self.store.id)])
        revenue = sum(rows.filtered(lambda r: r.category == '1_revenue').mapped('amount'))
        costs = sum(rows.filtered(lambda r: r.category == '3_cost').mapped('amount'))
        self.assertEqual((round(revenue, 2), round(costs, 2)), (100.0, -3.5))
        self.assertEqual(set(rows.filtered(lambda r: r.category == '1_revenue').mapped('channel')), {'web'})
        self.assertTrue(order)
