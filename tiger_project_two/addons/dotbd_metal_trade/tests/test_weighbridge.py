from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestWeighbridge(MetalTradeCommon):

    def _ticket(self, **vals):
        return self.env['metal.weighbridge.ticket'].create(dict({'vehicle': 'DHK-11-2233'}, **vals))

    def test_net_is_loaded_minus_empty(self):
        ticket = self._ticket(gross_weight=12450.0, tare_weight=11540.0)
        self.assertEqual(ticket.net_weight, 910.0)
        self.assertNotEqual(ticket.name, 'New', "the ticket takes its number from the sequence")
        self.assertEqual(self._ticket(gross_weight=12450.0).net_weight, 0.0, "no net weight until the lorry is empty")

    def test_closing_needs_both_weighings(self):
        with self.assertRaises(UserError):
            self._ticket(gross_weight=12450.0).action_done()
        with self.assertRaises(UserError):
            self._ticket(gross_weight=11000.0, tare_weight=11540.0).action_done()

    def test_scale_is_compared_with_the_delivery(self):
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        order = self._sale([(self.piece, 100.0, 20, 340.0, self.uom_piece)])
        delivery = order.picking_ids
        ticket = self._ticket(picking_id=delivery.id, gross_weight=11642.0, tare_weight=11540.0)
        self.assertEqual(ticket.picking_weight, 100.0)
        self.assertEqual(ticket.difference, 2.0, "the scale read 102 kg for a 100 kg delivery")
        ticket.action_done()
        self.assertEqual(ticket.state, 'done')
        self.assertIn(ticket.name, delivery.message_ids[0].body)

    def test_ticket_prints_two_copies(self):
        ticket = self._ticket(gross_weight=12450.0, tare_weight=11540.0, partner_id=self.customer.id)
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_metal_trade.action_report_metal_weighbridge', ticket.ids)[0].decode()
        self.assertIn('FOR KEEPING', html)
        self.assertIn('FOR SUBMISSION', html)
        self.assertIn('910', html)

    def test_feature_is_per_user(self):
        user = self.env['res.users'].create({
            'name': 'Gate Clerk', 'login': 'gate_clerk',
            'group_ids': [(6, 0, [self.env.ref('stock.group_stock_manager').id])]})
        with self.assertRaises(AccessError):
            self.env['metal.weighbridge.ticket'].with_user(user).create({'vehicle': 'X'})
