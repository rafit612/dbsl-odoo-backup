# -*- coding: utf-8 -*-
"""A real company has a default sales tax, and `account` puts it on every
new product (product.template.taxes_id default). The rest of this suite
clears `taxes_id` on its products to keep amounts round; this file keeps it,
because that default is exactly what used to leak onto shop lines that
WooCommerce reported as untaxed, and onto partial-refund credit notes.
"""
from odoo import Command
from odoo.tests.common import tagged

from .common import WooAccountingCommon


@tagged('post_install', '-at_install')
class TestWooDefaultTax(WooAccountingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.default_tax = cls.env['account.tax'].create({
            'name': 'Default Sales VAT 10%', 'amount': 10.0, 'amount_type': 'percent',
            'type_tax_use': 'sale', 'company_id': cls.env.company.id,
        })
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Default Tax Shop', 'platform': 'woocommerce',
            'location': 'http://localhost:8090',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Default Tax Widget', 'type': 'consu', 'list_price': 100.0,
            'default_code': 'DEFTAX', 'taxes_id': [Command.set(cls.default_tax.ids)],
        })
        cls.env['dotbd.ecommerce.binding'].bind(
            cls.backend, cls.product.product_tmpl_id, 1601, external_ref='DEFTAX')
        # Shipping, fee and refund products carry the default tax too, as
        # they would on a database whose chart was loaded before install.
        (cls.backend.shipping_product_id | cls.backend.fee_product_id
         | cls.backend.refund_product_id).write(
            {'taxes_id': [Command.set(cls.default_tax.ids)]})
        cls.bank_journal = cls.env['account.journal'].search(
            [('type', '=', 'bank'), ('company_id', '=', cls.env.company.id)], limit=1)
        cls.env['dotbd.ecommerce.payment.map'].create({
            'backend_id': cls.backend.id, 'woo_gateway_id': 'card',
            'journal_id': cls.bank_journal.id, 'policy': 'confirm_invoice_paid',
        })

    def _remote(self, order_id, **overrides):
        remote = {
            'id': order_id, 'number': str(order_id), 'status': 'processing',
            'currency': 'USD', 'date_created_gmt': '2026-09-01T10:00:00',
            'date_paid_gmt': '2026-09-01T10:05:00', 'customer_id': 0,
            'payment_method': 'card',
            'billing': {'first_name': 'Tax', 'last_name': 'Free',
                        'email': 'taxfree-%s@example.com' % order_id, 'country': 'US'},
            'line_items': [{'product_id': 1601, 'variation_id': 0, 'sku': 'DEFTAX',
                            'name': 'Default Tax Widget', 'quantity': 1,
                            'total': '100.00', 'taxes': []}],
            'shipping_lines': [{'method_title': 'Flat rate', 'total': '10.00', 'taxes': []}],
            'fee_lines': [{'name': 'Gift wrap', 'total': '5.00', 'taxes': []}],
            'coupon_lines': [], 'total': '115.00', 'refunds': [],
        }
        remote.update(overrides)
        return remote

    def test_untaxed_shop_lines_do_not_pick_up_the_default_tax(self):
        remote = self._remote(16001)
        order = self.env['sale.order'].create(self.backend._woo_order_values(remote))
        self.assertEqual(len(order.order_line), 3)
        for line in order.order_line:
            self.assertFalse(line.tax_ids, "%s got a tax WooCommerce never charged" % line.name)
        self.assertAlmostEqual(order.amount_total, 115.0, places=2)
        self.backend._woo_check_order_total(order, remote)
        self.assertFalse(order.ecommerce_total_mismatch)

    def test_unmapped_rate_imports_untaxed_not_with_the_default_tax(self):
        remote = self._remote(16002, total='126.50')
        remote['line_items'][0]['taxes'] = [{'id': 77, 'total': '11.50'}]
        order = self.env['sale.order'].create(self.backend._woo_order_values(remote))
        line = order.order_line.filtered(lambda l: l.product_id == self.product)
        self.assertFalse(line.tax_ids)
        self.backend._woo_check_order_total(order, remote)
        self.assertTrue(order.ecommerce_total_mismatch)

    def test_paid_untaxed_order_is_invoiced_at_the_shop_total(self):
        remote = self._remote(16003)
        self.backend._woo_import_order_record(remote)
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'sale.order', 16003)
        invoice = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        self.assertEqual(invoice.state, 'posted')
        self.assertAlmostEqual(invoice.amount_total, 115.0, places=2)
        self.assertFalse(invoice.invoice_line_ids.tax_ids)

    def test_partial_refund_credits_exactly_the_refunded_amount(self):
        remote = self._remote(16004)
        self.backend._woo_import_order_record(remote)
        remote['refunds'] = [{'id': 1604, 'total': '-30.00', 'reason': 'Partial'}]
        self.backend._woo_import_order_record(remote)
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'sale.order', 16004)
        credit_note = order.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        self.assertEqual(len(credit_note), 1)
        self.assertFalse(credit_note.invoice_line_ids.tax_ids)
        self.assertAlmostEqual(abs(credit_note.amount_total), 30.0, places=2)
