from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestWeighbridge(MetalTradeCommon):

    def _ticket(self, **vals):
        return self.env['metal.weighbridge.ticket'].create(dict({'vehicle': 'DHK-11-2233'}, **vals))

    def test_three_stages_goods_coming_in(self):
        """Coming in: heavy on arrival, light when leaving."""
        ticket = self._ticket(direction='in', weight_in=12450.0)
        self.assertEqual(ticket.state, 'in')
        self.assertTrue(ticket.time_in, "the first weighing is stamped")
        self.assertNotEqual(ticket.name, 'New', "the ticket takes its number from the sequence")
        self.assertEqual(ticket.net_weight, 0.0, "no net weight until the lorry is weighed out")
        ticket.action_weigh_out()
        self.assertEqual(ticket.state, 'out')
        ticket.weight_out = 11540.0
        self.assertTrue(ticket.time_out)
        self.assertEqual((ticket.gross_weight, ticket.tare_weight, ticket.net_weight), (12450.0, 11540.0, 910.0))
        self.assertEqual(ticket.gross_time, ticket.time_in)
        ticket.action_done()
        self.assertEqual(ticket.state, 'done')
        ticket.action_draft()
        self.assertEqual(ticket.state, 'out', "reopening goes back to the second weighing")

    def test_goods_going_out_swaps_gross_and_tare(self):
        """Going out: empty on arrival, loaded when leaving."""
        ticket = self._ticket(direction='out', weight_in=11200.0)
        ticket.action_weigh_out()
        ticket.weight_out = 14210.0
        self.assertEqual((ticket.gross_weight, ticket.tare_weight, ticket.net_weight), (14210.0, 11200.0, 3010.0))
        self.assertEqual(ticket.tare_time, ticket.time_in)

    def test_each_stage_needs_its_weight(self):
        with self.assertRaises(UserError):
            self._ticket().action_weigh_out()
        ticket = self._ticket(weight_in=12450.0)
        ticket.action_weigh_out()
        with self.assertRaises(UserError):
            ticket.action_done()
        ticket.weight_out = 13000.0  # heavier leaving, but the goods were said to come in
        with self.assertRaises(UserError):
            ticket.action_done()

    def test_scale_is_compared_with_the_delivery(self):
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        order = self._sale([(self.piece, 100.0, 20, 340.0, self.uom_piece)])
        delivery = order.picking_ids
        ticket = self._ticket(picking_id=delivery.id, direction='out', weight_in=11540.0)
        ticket.action_weigh_out()
        ticket.weight_out = 11642.0
        self.assertEqual(ticket.picking_weight, 100.0)
        self.assertEqual(ticket.difference, 2.0, "the scale read 102 kg for a 100 kg delivery")
        ticket.action_done()
        self.assertIn(ticket.name, delivery.message_ids[0].body)

    def test_ticket_prints_two_copies(self):
        ticket = self._ticket(weight_in=12450.0, weight_out=11540.0, partner_id=self.customer.id)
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
