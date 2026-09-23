from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestLcProfitAndClose(MetalTradeCommon):
    """Running profit per shipment while the LC is open, and the checks before closing it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lc = cls.env['metal.lc'].create({
            'name': 'LC-CLOSE-001', 'partner_id': cls.vendor.id, 'currency_id': cls.company.currency_id.id,
            'amount': 900000.0})
        cls.lc.action_open()
        cls.margin = cls.env.ref('dotbd_metal_trade.cost_type_lc_margin')
        cls.duty = cls.env.ref('dotbd_metal_trade.cost_type_customs_duty')

    def _received_shipment(self, qty=1000.0, price=300.0):
        shipment = self.env['metal.lc.shipment'].create({
            'lc_id': self.lc.id, 'bl_number': 'BL-P1', 'bl_date': '2026-09-01',
            'line_ids': [Command.create({'product_id': self.coil.id, 'qty': qty, 'price_unit': price})]})
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id,
            'order_line': [Command.create({'product_id': self.coil.id, 'product_qty': qty, 'price_unit': price})]})
        order.button_confirm()
        order.picking_ids.mt_shipment_id = shipment.id
        self._validate(order.picking_ids)
        shipment.state = 'received'
        return shipment

    def test_shipment_profit_is_visible_while_the_lc_is_open(self):
        shipment = self._received_shipment()
        order = self._sale([(self.coil, 400.0, 0, 380.0)])
        self._validate(order.picking_ids)
        shipment.invalidate_recordset()
        self.assertEqual(self.lc.state, 'open', 'the LC is still open')
        self.assertAlmostEqual(shipment.sold_qty, 400.0, places=2)
        self.assertAlmostEqual(shipment.revenue, 152000.0, places=0)
        self.assertAlmostEqual(shipment.cogs, 120000.0, places=0)
        self.assertAlmostEqual(shipment.gross_profit, 32000.0, places=0)
        self.assertAlmostEqual(shipment.remaining_qty, 600.0, places=2)

    def test_refund_is_margin_paid_minus_settled(self):
        self.env['metal.lc.cost.line'].create({
            'lc_id': self.lc.id, 'cost_type_id': self.margin.id, 'amount_fc': 100000.0}).action_confirm()
        self.lc.margin_settled = 90000.0
        self.lc.invalidate_recordset()
        self.assertAlmostEqual(self.lc.deposit_total, 100000.0, places=2)
        self.assertAlmostEqual(self.lc.refund_amount, 10000.0, places=2)
        self.assertEqual(self.lc.refund_state, 'not_checked')
        self.lc.action_mt_verify_refund()
        self.assertEqual(self.lc.refund_state, 'verified')
        self.assertEqual(self.lc.refund_checked_by, self.env.user)

    def test_close_is_blocked_while_a_shipment_is_not_costed(self):
        self._received_shipment()
        wizard = self.env['metal.lc.close'].create({'lc_id': self.lc.id})
        self.assertIn('not costed', wizard.blocking)
        with self.assertRaises(UserError):
            wizard.action_close()

    def test_close_needs_confirmation_when_the_refund_is_unchecked(self):
        self.env['metal.lc.cost.line'].create({
            'lc_id': self.lc.id, 'cost_type_id': self.margin.id, 'amount_fc': 50000.0}).action_confirm()
        wizard = self.env['metal.lc.close'].create({'lc_id': self.lc.id})
        self.assertFalse(wizard.blocking)
        self.assertIn('not been checked', wizard.warnings)
        with self.assertRaises(UserError):
            wizard.action_close()
        wizard.force = True
        wizard.action_close()
        self.assertEqual(self.lc.state, 'closed')

    def test_reconciliation_prints(self):
        self._received_shipment()
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_metal_trade.action_report_metal_lc_reconciliation', self.lc.ids)[0].decode()
        self.assertIn('LC-CLOSE-001', html)
        self.assertIn('Margin (security deposit)', html)
        self.assertIn('BL-P1', html)
