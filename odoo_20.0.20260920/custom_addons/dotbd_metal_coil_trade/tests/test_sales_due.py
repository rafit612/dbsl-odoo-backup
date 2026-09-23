from odoo import Command, fields
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestSalesDue(MetalTradeCommon):
    """SAL-02..06, DUE-01..03."""

    def test_previous_due_excludes_own_invoices(self):
        self._other_invoice(25000.0)
        self._add_stock(self.sheet, 100.0, self.stock, count=20)
        order = self._sale([(self.sheet, 100.0, 20, 370.0)])
        self.assertAlmostEqual(order.mt_previous_due, 25000.0)
        self.assertIn(order, self.env['sale.order'].search([('mt_previous_due', '>', 0)]))
        self._validate(order.picking_ids)
        invoice = self._invoice(order)
        order.invalidate_recordset()
        self.assertAlmostEqual(order.mt_previous_due, 25000.0, msg="the order's own invoice is not a previous due")
        self.assertAlmostEqual(invoice.mt_previous_due, 25000.0)
        self.assertAlmostEqual(invoice.mt_total_due, 25000.0 + 37000.0)
        self.assertEqual(order.mt_customer_invoice_count, 2)
        action = order.action_mt_customer_invoices()
        self.assertEqual(self.env['account.move'].search_count(action['domain']), 2)

    def test_unused_credit_shows_as_advance(self):
        journal = self.env['account.journal'].search([('type', '=', 'sale'), ('company_id', '=', self.company.id)], limit=1)
        refund = self.env['account.move'].create({
            'move_type': 'out_refund', 'partner_id': self.customer.id, 'journal_id': journal.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [Command.create({'name': 'Advance', 'quantity': 1, 'price_unit': 5000.0, 'tax_ids': [Command.clear()]})],
        })
        refund.action_post()
        order = self._sale([(self.sheet, 10.0, 2, 370.0)], confirm=False)
        self.assertAlmostEqual(order.mt_advance, 5000.0)
        self.assertAlmostEqual(order.mt_previous_due, 0.0)

    def test_payment_state_filters(self):
        self._add_stock(self.sheet, 100.0, self.stock, count=20)
        order = self._sale([(self.sheet, 100.0, 20, 370.0)])
        SaleOrder = self.env['sale.order']
        self.assertEqual(order.mt_payment_state, 'none')
        self._validate(order.picking_ids)
        invoice = self._invoice(order)
        order.invalidate_recordset()
        self.assertEqual(order.mt_payment_state, 'not_paid')
        self.assertIn(order, SaleOrder.search([('mt_payment_state', '=', 'not_paid')]))
        self.assertNotIn(order, SaleOrder.search([('mt_payment_state', '=', 'paid')]))
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create({
            'amount': 10000.0})._create_payments()
        order.invalidate_recordset()
        self.assertEqual(order.mt_payment_state, 'partial')
        self.assertIn(order, SaleOrder.search([('mt_payment_state', 'in', ['partial'])]))

    def test_customer_search_by_phone(self):
        order = self._sale([(self.sheet, 10.0, 2, 370.0)], confirm=False)
        found = self.env['sale.order'].search([('partner_id.phone', 'ilike', '555 123')])
        self.assertIn(order, found)

    def test_match_order_to_delivered(self):
        self._add_stock(self.sheet, 100.0, self.stock, count=20)
        order = self._sale([(self.sheet, 100.0, 20, 355.0)])  # below the 370 list price
        order.order_line.discount = 2.0
        self._validate(order.picking_ids, {self.sheet: 80.0}, backorder=False)
        self.assertFalse(order.mt_has_backorder)
        self.assertTrue(order.mt_can_match_delivered)
        result = order.action_mt_match_delivered()
        self.assertEqual(result['params']['type'], 'success')
        self.assertEqual(order.order_line.product_uom_qty, 80.0)
        self.assertEqual(order.order_line.mt_count_qty, 16)
        self.assertEqual((order.order_line.price_unit, order.order_line.discount), (355.0, 2.0), "agreed price is kept")
        self.assertFalse(order.mt_can_match_delivered)
        self.assertEqual(order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')), self.env['stock.picking'],
                         "no new delivery is created for the removed quantity")
