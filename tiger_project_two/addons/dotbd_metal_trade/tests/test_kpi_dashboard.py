from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestKpiDashboard(MetalTradeCommon):

    def _request(self, partner, qty, party_type='customer', end_customer=None):
        return self.env['metal.demand.request'].create({
            'partner_id': partner.id, 'party_type': party_type, 'product_id': self.piece.id, 'quantity': qty,
            'end_customer_id': (end_customer or partner).id})

    def test_figures_follow_the_client_list(self):
        rival = self.env['res.partner'].create({'name': 'Rival Traders'})
        builder = self.env['res.partner'].create({'name': 'Tower Builder'})
        first = self._request(self.customer, 1000.0, end_customer=builder)
        echo = self._request(rival, 1000.0, party_type='competitor', end_customer=builder)
        self.assertEqual(echo.demand_id, first.demand_id, "same metal for the same end customer is one demand")

        board = self.env['metal.kpi.dashboard'].create({'product_id': self.piece.id})
        self.assertEqual(board.request_count, 2)
        self.assertEqual(board.asked_qty, 2000.0)
        self.assertEqual(board.demand_count, 1)
        self.assertEqual(board.demand_qty, 1000.0, "the echo is not counted twice")
        self.assertEqual(board.end_customer_count, 1)
        self.assertEqual(board.direct_qty, 1000.0)
        self.assertEqual(board.competitor_qty, 1000.0)
        self.assertEqual(board.duplicate_count, 2)
        self.assertEqual(board.unfulfilled_count, 1)

        action = board.action_view_competitor()
        self.assertEqual(self.env['metal.demand.request'].search(action['domain']), echo)

    def test_served_and_stock_figures(self):
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        order = self._sale([(self.piece, 50.0, 10, 340.0, self.uom_piece)])
        self._validate(order.picking_ids)
        self.env['metal.stock.alert'].create({'product_id': self.piece.id, 'min_weight': 500.0})._mt_check()
        board = self.env['metal.kpi.dashboard'].create({'product_id': self.piece.id})
        self.assertEqual(board.delivered_qty, 50.0)
        self.assertEqual(board.low_alert_count, 1)

    def test_menu_opens(self):
        action = self.env['metal.kpi.dashboard'].action_open()
        self.assertEqual(action['res_model'], 'metal.kpi.dashboard')
