# -*- coding: utf-8 -*-
"""Net profit by shop: costs per order (a gateway fee as % + fixed or the
shop's actual amount, a courier per order), posted once on the shop's
analytic account and reversed on cancel; shop expenses; and the Net Profit
by Shop report adding it all up."""
from odoo import Command
from odoo.tests.common import tagged

from .common import WooAccountingCommon


@tagged('post_install', '-at_install')
class TestWooNetProfit(WooAccountingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        Account = cls.env['account.account']
        cls.expense = Account.search([('account_type', '=', 'expense'), ('company_ids', 'in', company.id)], limit=1)
        cls.accrued = Account.search([('account_type', '=', 'liability_current'),
                                      ('company_ids', 'in', company.id)], limit=1)
        cls.bank = cls.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', company.id)], limit=1)
        plan = cls.env['account.analytic.plan'].create({'name': 'Profit Shops'})
        cls.analytic = cls.env['account.analytic.account'].create({'name': 'Profit Shop', 'plan_id': plan.id})
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Profit Shop', 'platform': 'woocommerce', 'location': 'http://p.example',
            'analytic_account_id': cls.analytic.id})
        cls.env['dotbd.ecommerce.payment.map'].create([
            {'backend_id': cls.backend.id, 'woo_gateway_id': 'stripe', 'journal_id': cls.bank.id,
             'policy': 'confirm_invoice_paid'},
            {'backend_id': cls.backend.id, 'woo_gateway_id': 'cod', 'policy': 'confirm_invoice'}])
        cls.env['dotbd.ecommerce.cost.rule'].create([
            {'backend_id': cls.backend.id, 'name': 'Stripe fee', 'cost_type': 'gateway', 'woo_gateway_id': 'stripe',
             'percent': 2.9, 'fixed_amount': 0.30, 'meta_key': '_stripe_fee', 'account_id': cls.expense.id},
            {'backend_id': cls.backend.id, 'name': 'Courier', 'cost_type': 'shipping', 'fixed_amount': 5,
             'account_id': cls.expense.id, 'counterpart_account_id': cls.accrued.id}])
        cls.product = cls.env['product.product'].create({
            'name': 'Profit Lamp', 'type': 'consu', 'taxes_id': [Command.clear()], 'standard_price': 40})
        cls.env['dotbd.ecommerce.binding'].bind(cls.backend, cls.product.product_tmpl_id, 661)

    def _remote(self, order_id, gateway='stripe', status='processing', meta=None):
        return {
            'id': order_id, 'number': str(order_id), 'status': status, 'currency': 'USD', 'customer_id': 0,
            'payment_method': gateway, 'date_paid_gmt': '2026-11-30T10:00:00',
            'billing': {'first_name': 'Pro', 'last_name': 'Fit', 'email': 'profit.%s@example.com' % order_id},
            'line_items': [{'id': 1, 'product_id': 661, 'variation_id': 0, 'name': 'Profit Lamp',
                            'quantity': 1, 'total': '100', 'taxes': []}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [], 'total': '100',
            'meta_data': meta or [],
        }

    def _import(self, remote):
        self.backend._woo_import_order_record(remote)
        return self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'sale.order', remote['id'])

    def _costs(self, order):
        move = order.ecommerce_cost_move_id
        return {line.name.split(' — ')[0]: line.debit for line in move.line_ids if line.debit}

    def test_costs_posted_once_on_the_shop_account(self):
        order = self._import(self._remote(6701))
        move = order.ecommerce_cost_move_id
        self.assertEqual(move.state, 'posted')
        self.assertEqual(self._costs(order), {'Stripe fee': 3.2, 'Courier': 5.0})
        expense_lines = move.line_ids.filtered('debit')
        self.assertEqual(expense_lines.mapped('analytic_distribution'),
                         [{str(self.analytic.id): 100}] * 2)
        fee_credit = move.line_ids.filtered(lambda l: l.credit and l.name.startswith('Stripe'))
        self.assertEqual(fee_credit.account_id, self.bank.default_account_id,
                         'the gateway keeps its fee: out of the gateway journal')
        self._import(self._remote(6701))
        self.assertEqual(self.env['account.move'].search_count([('ref', 'ilike', order.name),
                                                                ('move_type', '=', 'entry')]), 1)

    def test_actual_fee_from_the_shop_wins(self):
        order = self._import(self._remote(6702, meta=[{'key': '_stripe_fee', 'value': '2.55'}]))
        self.assertEqual(self._costs(order)['Stripe fee'], 2.55)
        paypal = self.env['dotbd.ecommerce.cost.rule']._meta_amount(
            {'paypal_fee': {'value': '1.74', 'currency_code': 'USD'}})
        self.assertEqual(paypal, 1.74)

    def test_gateway_rule_only_for_its_gateway_and_not_before_processing(self):
        self.assertFalse(self._import(self._remote(6703, status='pending')).ecommerce_cost_move_id)
        order = self._import(self._remote(6704, gateway='cod'))
        self.assertEqual(self._costs(order), {'Courier': 5.0})

    def test_cancel_reverses_the_costs(self):
        order = self._import(self._remote(6705))
        move = order.ecommerce_cost_move_id
        order.invoice_ids.button_draft()
        order.invoice_ids.button_cancel()
        order.with_context(disable_cancel_warning=True).action_cancel()
        self.assertTrue(move.reversal_move_ids)

    def test_net_profit_report(self):
        order = self._import(self._remote(6706))
        context = self.backend.action_add_shop_expense()['context']
        bill = self.env['account.move'].with_context(**context).create({
            'partner_id': self.env['res.partner'].create({'name': 'Ads Network'}).id,
            'invoice_date': '2026-11-30',
        })
        bill.invoice_line_ids.write({'account_id': self.expense.id, 'price_unit': 20, 'tax_ids': [Command.clear()]})
        self.assertEqual(bill.invoice_line_ids.analytic_distribution, {str(self.analytic.id): 100})
        bill.action_post()
        self.env.flush_all()
        Report = self.env['dotbd.ecommerce.profit.report']
        self.assertEqual(order.order_line.ecommerce_unit_cost, 40, 'the cost when the order came in')
        self.product.standard_price = 55          # a later cost change does not rewrite history
        self.env.flush_all()
        rows = Report.search([('backend_id', '=', self.backend.id)])
        by_category = {}
        for row in rows:
            by_category[row.category] = round(by_category.get(row.category, 0) + row.amount, 2)
        self.assertEqual(by_category['1_revenue'], 100.0)
        self.assertEqual(by_category['2_cogs'], -40.0)
        self.assertEqual(by_category['3_cost'], -(3.2 + 5 + 20))
        self.assertEqual(round(sum(rows.mapped('amount')), 2), round(100 - 40 - 28.2, 2))
        self.assertEqual(order.invoice_ids.state, 'posted')
        self.assertEqual(self.backend.action_view_net_profit()['domain'], [('backend_id', '=', self.backend.id)])
