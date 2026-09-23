from odoo import Command
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestMarketDemand(MetalTradeCommon):
    """Requests become one underlying demand, and the planning report says what to buy."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.trader_a = cls.env['res.partner'].create({'name': 'Trader A'})
        cls.trader_b = cls.env['res.partner'].create({'name': 'Trader B'})
        cls.rival = cls.env['res.partner'].create({'name': 'Rival Steel'})
        cls.project = cls.env['res.partner'].create({'name': 'Metro Project Ltd'})
        cls.alu.default_code = 'K03'

    def _request(self, partner, qty, product=None, end_customer=None, party_type='customer', confidence='medium'):
        return self.env['metal.demand.request'].create({
            'partner_id': partner.id, 'party_type': party_type,
            'end_customer_id': end_customer.id if end_customer else False,
            'product_id': (product or self.alu).id, 'quantity': qty, 'confidence': confidence,
        })

    def test_requests_for_the_same_project_are_one_demand(self):
        first = self._request(self.trader_a, 1000.0, end_customer=self.project)
        second = self._request(self.trader_b, 1000.0, end_customer=self.project)
        third = self._request(self.rival, 800.0, end_customer=self.project, party_type='competitor')
        demand = first.demand_id
        self.assertTrue(demand)
        self.assertEqual(second.demand_id, demand, 'the second trader asks for the same metal')
        self.assertEqual(third.demand_id, demand)
        self.assertAlmostEqual(demand.quantity, 1000.0, places=2,
                               msg='the market needs 1,000 kg, not 2,800 kg of echoes')
        self.assertAlmostEqual(demand.asked_total, 2800.0, places=2, msg='the echoes are still counted separately')
        self.assertEqual(demand.request_count, 3)
        self.assertEqual(demand.party_count, 3)
        self.assertTrue(demand.has_competitor)
        self.assertEqual(second.state, 'duplicate')

    def test_the_bigger_ask_raises_the_underlying_demand(self):
        first = self._request(self.trader_a, 1000.0, end_customer=self.project)
        self._request(self.trader_b, 1500.0, end_customer=self.project)
        self.assertAlmostEqual(first.demand_id.quantity, 1500.0, places=2)

    def test_requests_without_an_end_customer_stay_separate(self):
        first = self._request(self.trader_a, 1000.0)
        second = self._request(self.trader_b, 1000.0)
        self.assertNotEqual(first.demand_id, second.demand_id,
                            'nothing proves these are the same metal, so they are two demands')

    def test_request_shows_whether_we_can_serve_it(self):
        self._add_stock(self.alu, 300.0, self.stock, count=3, uom=self.uom_coil)
        short = self._request(self.trader_a, 1000.0)
        self.assertEqual(short.coverage, 'partial')
        self.assertAlmostEqual(short.stock_available, 300.0, places=2)
        covered = self._request(self.trader_b, 200.0)
        self.assertEqual(covered.coverage, 'yes')

    def test_planning_report_says_what_to_buy(self):
        # K03: 1,000 kg confirmed, 500 kg potential, nothing in stock -> buy
        confirmed = self._request(self.trader_a, 1000.0, end_customer=self.project, confidence='high')
        confirmed.demand_id.confidence = 'high'
        maybe = self._request(self.trader_b, 500.0)
        maybe.demand_id.confidence = 'low'
        # a second product with stock to spare -> covered
        self.coil.default_code = 'BM12'
        self._add_stock(self.coil, 1200.0, self.stock, count=12, uom=self.uom_coil)
        rumour = self._request(self.trader_a, 800.0, product=self.coil, confidence='high')
        rumour.demand_id.confidence = 'high'

        planning = self.env['metal.demand.planning'].create({})
        planning.action_compute()
        lines = {line.product_id: line for line in planning.line_ids}
        alu_line = lines[self.alu]
        self.assertAlmostEqual(alu_line.confirmed_qty, 1000.0, places=2)
        self.assertAlmostEqual(alu_line.potential_qty, 500.0, places=2)
        self.assertAlmostEqual(alu_line.stock_qty, 0.0, places=2)
        self.assertAlmostEqual(alu_line.shortfall, 1000.0, places=2)
        self.assertEqual(alu_line.review, 'buy')

        coil_line = lines[self.coil]
        self.assertAlmostEqual(coil_line.stock_qty, 1200.0, places=2)
        self.assertEqual(coil_line.review, 'ok', '1,200 kg in stock covers the 800 kg asked')

    def test_planning_watches_when_only_the_potential_is_uncovered(self):
        confirmed = self._request(self.trader_a, 300.0, end_customer=self.project, confidence='high')
        confirmed.demand_id.confidence = 'high'
        maybe = self._request(self.trader_b, 900.0)
        maybe.demand_id.confidence = 'medium'
        self._add_stock(self.alu, 500.0, self.stock, count=5, uom=self.uom_coil)
        planning = self.env['metal.demand.planning'].create({})
        planning.action_compute()
        line = planning.line_ids.filtered(lambda l: l.product_id == self.alu)
        self.assertEqual(line.review, 'watch', 'the confirmed part is covered, the potential part is not')
        self.assertAlmostEqual(line.shortfall, 0.0, places=2)

    def test_planning_prints(self):
        self._request(self.trader_a, 1000.0, confidence='high').demand_id.confidence = 'high'
        planning = self.env['metal.demand.planning'].create({})
        planning.action_compute()
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_metal_trade.action_report_metal_demand_planning', planning.ids)[0].decode()
        self.assertIn('K03', html)
        self.assertIn('Suggested review', html)
