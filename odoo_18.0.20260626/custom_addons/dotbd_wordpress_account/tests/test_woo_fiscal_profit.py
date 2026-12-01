# -*- coding: utf-8 -*-
"""Fiscal position on the shop's mapped taxes, the shop's analytic account
on every order line (profit by shop), and the account loaders in Run
Automatic Setup."""
from odoo import Command
from odoo.tests.common import tagged

from .common import WooAccountingCommon


@tagged('post_install', '-at_install')
class TestWooFiscalProfit(WooAccountingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Fiscal Shop', 'platform': 'woocommerce', 'location': 'http://f.example'})
        cls.product = cls.env['product.product'].create({
            'name': 'Fiscal Widget', 'type': 'consu', 'taxes_id': [Command.clear()]})
        cls.env['dotbd.ecommerce.binding'].bind(cls.backend, cls.product.product_tmpl_id, 651)
        Tax = cls.env['account.tax']
        cls.vat = Tax.create({'name': 'Shop VAT 20%', 'amount': 20, 'type_tax_use': 'sale'})
        cls.export_tax = Tax.create({'name': 'Export 0%', 'amount': 0, 'type_tax_use': 'sale'})
        cls.env['dotbd.ecommerce.tax.map'].create({
            'backend_id': cls.backend.id, 'woo_rate_id': '5', 'label': 'VAT', 'rate_percent': 20,
            'tax_id': cls.vat.id})
        cls.fpos = cls.env['account.fiscal.position'].create({'name': 'Export customers'})
        # Odoo 19: a fiscal position maps a tax through the replacement
        # tax's fiscal_position_ids / original_tax_ids.
        cls.fpos.write({'tax_ids': [Command.create({'tax_src_id': cls.vat.id,
                                                     'tax_dest_id': cls.export_tax.id})]})
        plan = cls.env['account.analytic.plan'].create({'name': 'Shops'})
        cls.analytic = cls.env['account.analytic.account'].create({'name': 'Fiscal Shop', 'plan_id': plan.id})

    def _remote(self, order_id):
        return {
            'id': order_id, 'number': str(order_id), 'status': 'pending', 'currency': 'USD', 'customer_id': 0,
            'billing': {'first_name': 'Fi', 'last_name': 'Scal', 'email': 'fiscal.%s@example.com' % order_id},
            'line_items': [{'id': 1, 'product_id': 651, 'variation_id': 0, 'name': 'Fiscal Widget',
                            'quantity': 1, 'total': '100', 'taxes': [{'id': 5, 'total': '20'}]}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [], 'total': '0', 'meta_data': [],
        }

    def _import(self, order_id):
        self.backend._woo_import_order_record(self._remote(order_id))
        return self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'sale.order', order_id)

    def test_shop_taxes_kept_by_default(self):
        self.assertEqual(self._import(6601).order_line.tax_id, self.vat)

    def test_fixed_fiscal_position_maps_the_shop_tax(self):
        self.backend.write({'fiscal_position_mode': 'fixed', 'fiscal_position_id': self.fpos.id})
        order = self._import(6602)
        self.assertEqual(order.fiscal_position_id, self.fpos)
        self.assertEqual(order.order_line.tax_id, self.export_tax)

    def test_analytic_account_on_every_line(self):
        self.backend.analytic_account_id = self.analytic
        order = self._import(6603)
        self.assertEqual(order.order_line.analytic_distribution, {str(self.analytic.id): 100})
        action = self.backend.action_view_shop_profit()
        self.assertEqual(action['res_model'], 'account.analytic.line')

    def test_automatic_setup_loads_taxes_and_gateways(self):
        labels = [label for label, _step in self.backend._auto_setup_steps()]
        self.assertIn('Load shop taxes', labels)
        self.assertIn('Load payment gateways', labels)
        self.assertLess(labels.index('Load shop taxes'), labels.index('Turn on automatic sync'))
