from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestKioskData(MetalTradeCommon):
    """KSK-01..02 and the demo loader."""

    def test_sales_and_stock_kiosk_data(self):
        self._add_stock(self.sheet, 50.0, self.stock, count=10, lot_name='A')
        self._add_stock(self.sheet, 100.0, self.stock2, count=20, lot_name='B')
        late = self._sale([(self.sheet, 100.0, 20, 370.0)])
        late.picking_ids.scheduled_date = fields.Datetime.now() - timedelta(days=3)
        later = self._sale([(self.sheet, 10.0, 2, 370.0)])
        later.picking_ids.scheduled_date = fields.Datetime.now() + timedelta(days=5)

        data = self.env['metal.kiosk'].get_sales_data()
        self.assertIn(late.picking_ids.id, [card['id'] for card in data['late']])
        self.assertIn(later.picking_ids.id, [card['id'] for card in data['upcoming']])
        card = next(c for c in data['late'] if c['id'] == late.picking_ids.id)
        self.assertEqual(card['items'], '20 Piece')
        self.assertTrue(card['short'])

        stock = self.env['metal.kiosk'].get_stock_data(warehouse_id=self.wh.id)
        delivery = next(d for d in stock['deliveries'] if d['id'] == late.picking_ids.id)
        self.assertTrue(delivery['late'])
        self.assertEqual(delivery['lines'][0]['status'], 'elsewhere')
        self.assertIn('SEC', delivery['lines'][0]['elsewhere'])
        self.assertNotIn(later.picking_ids.id, [d['id'] for d in stock['deliveries']], "future deliveries are not due today")

    def test_demo_loader(self):
        wizard = self.env['metal.demo.wizard'].create({})
        wizard.action_load()
        self.assertIn('10 sales orders', wizard.summary)
        lcs = self.env['metal.lc'].search([('name', 'like', 'LC-DEMO-')])
        self.assertEqual(sorted(lcs.mapped('state')), ['draft', 'received', 'received', 'shipped'])
        lc1 = lcs.filtered(lambda l: l.name == 'LC-DEMO-001')
        self.assertEqual(lc1.received_qty, 3400.0)
        self.assertEqual(lc1.processed_qty, 920.0)
        self.assertTrue(lc1.sold_qty > 0)
        self.assertEqual(self.env['metal.process.order'].search_count([('state', '=', 'draft')]), 1)

        alu = self.env['product.product'].search([('name', '=', 'Aluminium Sheet 1.2 mm'), ('categ_id.name', '=', 'Metal Sheets (Demo)')])
        on_hand = alu.mt_stock_on_hand_text
        for form in ('Mother Coil', 'Coil', 'Piece'):
            self.assertIn(form, on_hand)
        mirror = self.env['product.product'].search([('name', '=', 'Mirror 1.20-4F-304-SS Sheet'), ('categ_id.name', '=', 'Metal Sheets (Demo)')])
        self.assertIn('MH: 0 kg', mirror._mt_stock_hint(), "MH mirror stock is reserved by the demo order")

        orders = self.env['sale.order'].search([('partner_id.name', 'like', '(Demo)')])
        self.assertEqual(len(orders), 10)
        states = set(orders.mapped('mt_payment_state'))
        self.assertTrue({'paid', 'partial', 'not_paid', 'none'} <= states, states)
        self.assertTrue(orders.filtered('mt_return_pending'))
        self.assertTrue(orders.filtered('mt_has_backorder'))
        self.assertTrue(orders.filtered('mt_can_match_delivered'))
        self.assertTrue(orders.filtered(lambda o: o.state == 'draft' and o.mt_previous_due))
        self.assertTrue(orders.filtered(lambda o: len(o.order_line.mt_count_uom_id) > 1
                                        and len(o.order_line.product_id) < len(o.order_line)),
                        "an order sells coils and pieces of the same product")

        sales = self.env['metal.kiosk'].get_sales_data()
        for column in ('late', 'today', 'upcoming', 'returns'):
            self.assertTrue(sales[column], column)
        stock = self.env['metal.kiosk'].get_stock_data()
        for column in ('deliveries', 'transfers', 'receipts', 'returns', 'processes'):
            self.assertTrue(stock[column], column)
        rahman = self.env['res.partner'].search([('name', '=', 'Rahman Steel House (Demo)')])
        self.assertAlmostEqual(rahman._mt_receivable_amounts(self.company)['due'], 25000.0 + 150 * 340.0)
        prime = self.env['res.partner'].search([('name', '=', 'Prime Elevators Ltd. (Demo)')])
        self.assertAlmostEqual(prime._mt_receivable_amounts(self.company)['advance'], 15000.0)
        with self.assertRaises(Exception):
            self.env['metal.demo.wizard'].create({}).action_load()


@tagged('post_install', '-at_install')
class TestKioskUi(HttpCase):

    def _open(self, xmlid):
        self.browser_js(
            '/odoo/action-%s' % xmlid,
            "console.log('test successful')",
            ready="!!document.querySelector('.o_metal_kiosk .o_metal_kiosk_header h2')",
            login='admin',
        )

    def test_sales_kiosk_renders(self):
        self._open('dotbd_metal_coil_trade.action_metal_sales_kiosk')

    def test_stock_kiosk_renders(self):
        self._open('dotbd_metal_coil_trade.action_metal_stock_kiosk')
