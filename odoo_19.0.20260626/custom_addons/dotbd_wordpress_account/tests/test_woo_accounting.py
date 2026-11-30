# -*- coding: utf-8 -*-
"""Tax mapping (order lines get the right account.tax, or none rather than
failing the whole order) and the automatic invoice/payment workflow
(confirm / +invoice / +invoice+payment policies, each step idempotent).

Fixture dicts shaped like real WooCommerce REST v3 payloads, no HTTP call —
same approach as dotbd_wordpress_connector's own order-import tests.
"""
from odoo import Command
from odoo.tests.common import tagged

from .common import WooAccountingCommon


@tagged('post_install', '-at_install')
class TestWooAccounting(WooAccountingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Accounting Test Shop',
            'platform': 'woocommerce',
            'location': 'http://localhost:8090',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Taxable Widget', 'type': 'consu', 'list_price': 100.0,
            'default_code': 'TAXWIDGET', 'taxes_id': [Command.clear()],
        })
        cls.env['dotbd.ecommerce.binding'].bind(
            cls.backend, cls.product.product_tmpl_id, 601, external_ref='TAXWIDGET')
        (cls.backend.shipping_product_id | cls.backend.fee_product_id).write(
            {'taxes_id': [Command.clear()]})

        cls.tax = cls.env['account.tax'].create({
            'name': 'Test VAT 15%', 'amount': 15.0, 'amount_type': 'percent',
            'type_tax_use': 'sale', 'company_id': cls.env.company.id,
        })
        cls.env['dotbd.ecommerce.tax.map'].create({
            'backend_id': cls.backend.id, 'woo_rate_id': '3',
            'label': 'VAT 15%', 'rate_percent': 15.0, 'tax_id': cls.tax.id,
        })

        cls.bank_journal = cls.env['account.journal'].search(
            [('type', '=', 'bank'), ('company_id', '=', cls.env.company.id)], limit=1)
        cls.env['dotbd.ecommerce.payment.map'].create({
            'backend_id': cls.backend.id, 'woo_gateway_id': 'bkash',
            'gateway_title': 'bKash', 'journal_id': cls.bank_journal.id,
            'policy': 'confirm_invoice_paid',
        })
        cls.env['dotbd.ecommerce.payment.map'].create({
            'backend_id': cls.backend.id, 'woo_gateway_id': 'cod',
            'gateway_title': 'Cash on Delivery', 'policy': 'confirm',
        })

    def _remote_order(self, **overrides):
        remote = {
            'id': 7001, 'number': '7001', 'status': 'processing', 'currency': 'USD',
            'date_created_gmt': '2026-09-01T10:00:00',
            'date_paid_gmt': '2026-09-01T10:05:00',
            'customer_id': 0, 'payment_method': 'bkash', 'transaction_id': 'TXN-123',
            'billing': {'first_name': 'Jane', 'last_name': 'Doe',
                        'email': 'tax-jane@example.com', 'country': 'US'},
            'line_items': [{
                'product_id': 601, 'variation_id': 0, 'sku': 'TAXWIDGET',
                'name': 'Taxable Widget', 'quantity': 1, 'total': '100.00',
                'taxes': [{'id': 3, 'total': '15.00'}],
            }],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [],
            'total': '115.00',
        }
        remote.update(overrides)
        return remote

    # ------------------------------------------------------------- tax map --
    def test_mapped_tax_is_applied_to_the_line(self):
        remote = self._remote_order()
        order = self.env['sale.order'].create(self.backend._woo_order_values(remote))
        line = order.order_line.filtered(lambda l: l.product_id == self.product)
        self.assertEqual(line.tax_ids, self.tax)
        self.backend._woo_check_order_total(order, remote)
        self.assertFalse(order.ecommerce_total_mismatch)

    def test_unmapped_tax_rate_imports_without_tax_and_trips_the_mismatch_guard(self):
        remote = self._remote_order()
        remote['line_items'][0]['taxes'] = [{'id': 999, 'total': '15.00'}]
        order = self.env['sale.order'].create(self.backend._woo_order_values(remote))
        line = order.order_line.filtered(lambda l: l.product_id == self.product)
        self.assertFalse(line.tax_ids)
        self.backend._woo_check_order_total(order, remote)
        self.assertTrue(
            order.ecommerce_total_mismatch,
            "an unmapped tax rate must surface as a mismatch, not a silently wrong total")

    def test_no_taxes_array_is_not_an_error(self):
        remote = self._remote_order()
        remote['line_items'][0].pop('taxes')
        values = self.backend._woo_order_values(remote)  # must not raise
        self.assertTrue(values)

    # ------------------------------------------------------------- workflow -
    def test_bkash_paid_order_gets_invoiced_and_paid(self):
        remote = self._remote_order()
        outcome = self.backend._woo_import_order_record(remote)
        self.assertEqual(outcome, 'created')

        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'sale.order', 7001)
        self.assertEqual(order.state, 'sale')
        invoice = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        self.assertEqual(len(invoice), 1)
        self.assertEqual(invoice.state, 'posted')
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))

    def test_cod_order_is_confirmed_only_no_invoice(self):
        remote = self._remote_order(id=7002, number='7002', payment_method='cod')
        self.backend._woo_import_order_record(remote)
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'sale.order', 7002)
        self.assertEqual(order.state, 'sale')
        self.assertFalse(order.invoice_ids)

    def test_unmapped_gateway_defaults_to_confirm_invoice_paid(self):
        remote = self._remote_order(id=7003, number='7003', payment_method='unknown_gateway')
        self.backend._woo_import_order_record(remote)
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'sale.order', 7003)
        # No journal mapped for this gateway -> invoiced, but no payment.
        invoice = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        self.assertEqual(len(invoice), 1)
        self.assertEqual(invoice.state, 'posted')
        self.assertNotIn(invoice.payment_state, ('paid', 'in_payment'))

    def test_not_yet_paid_status_does_not_trigger_payment(self):
        remote = self._remote_order(id=7004, number='7004', status='on-hold')
        self.backend._woo_import_order_record(remote)
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'sale.order', 7004)
        # on-hold -> WOO_ORDER_STATE keeps it a draft quotation; no invoice yet.
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.invoice_ids)

    def test_replaying_the_same_order_does_not_duplicate_invoice_or_payment(self):
        remote = self._remote_order(id=7005, number='7005')
        self.backend._woo_import_order_record(remote)
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'sale.order', 7005)
        first_invoice = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')

        # Re-processing the same order (webhook replay / polling overlap).
        self.backend._woo_import_order_record(remote)
        second_invoice = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        self.assertEqual(first_invoice, second_invoice)
        self.assertEqual(len(second_invoice), 1)

    # ------------------------------------------------------------ loaders --
    def test_load_shop_taxes_maps_and_creates_with_tax_groups(self):
        class Client:
            def get_all(self, path, params=None):
                return [{'id': 41, 'rate': '15.0000', 'name': 'VAT', 'class': 'standard'},
                        {'id': 42, 'rate': '7.5000', 'name': 'Reduced VAT', 'class': 'reduced-rate'}]

            def get(self, path, params=None):
                if path == 'taxes/classes':
                    return [{'slug': 'standard', 'name': 'Standard'}, {'slug': 'reduced-rate', 'name': 'Reduced rate'}]
                return {'value': 'no'}
        self.patch(type(self.backend), '_get_woo_client', lambda b: Client())
        self.backend.state = 'connected'
        self.backend.action_load_shop_taxes()
        maps = self.env['dotbd.ecommerce.tax.map'].search([('backend_id', '=', self.backend.id),
                                                           ('woo_rate_id', 'in', ['41', '42'])])
        self.assertEqual(len(maps), 2)
        reduced = maps.filtered(lambda m: m.woo_rate_id == '42').tax_id
        self.assertEqual(reduced.amount, 7.5)
        self.assertEqual(reduced.tax_group_id.name, 'WooCommerce: Reduced rate')
        self.assertFalse(reduced.price_include)
        # Loading again updates, never duplicates.
        self.backend.action_load_shop_taxes()
        self.assertEqual(self.env['dotbd.ecommerce.tax.map'].search_count(
            [('backend_id', '=', self.backend.id), ('woo_rate_id', 'in', ['41', '42'])]), 2)

    def test_load_payment_gateways(self):
        class Client:
            def get(self, path, params=None):
                return [{'id': 'cod', 'title': 'Cash on delivery', 'enabled': True},
                        {'id': 'stripe', 'title': 'Card', 'enabled': True},
                        {'id': 'paypal', 'title': 'PayPal', 'enabled': False}]
        self.patch(type(self.backend), '_get_woo_client', lambda b: Client())
        self.backend.action_load_payment_gateways()
        maps = self.env['dotbd.ecommerce.payment.map'].search([('backend_id', '=', self.backend.id)])
        self.assertIn('stripe', maps.mapped('woo_gateway_id'))
        self.assertNotIn('paypal', maps.mapped('woo_gateway_id'), 'disabled gateways are skipped')
        stripe = maps.filtered(lambda m: m.woo_gateway_id == 'stripe')
        self.assertEqual(stripe.policy, 'confirm_invoice_paid')
        self.assertEqual(stripe.journal_id.type, 'bank', 'paid right after setup: the bank journal is set')
        self.assertFalse(maps.filtered(lambda m: m.woo_gateway_id == 'cod').journal_id)
