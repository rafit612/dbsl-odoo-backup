from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from .common import MetalTradeCommon
from .test_ui_flow import PRELUDE


@tagged('post_install', '-at_install')
class TestQuickQuote(MetalTradeCommon):
    """The quick quotation screen: item list with stock, stock per location, and a quotation that delivers from there."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = cls.env['stock.location'].create({'name': 'QQ Store', 'location_id': cls.stock.id})
        cls.wh2 = cls.env['stock.warehouse'].create({'name': 'QQ Field', 'code': 'QQF'})
        cls.Quote = cls.env['metal.quick.quote']

    def test_the_item_list_shows_the_free_kg_and_the_locations_where_it_is(self):
        self._add_stock(self.sheet, 425.7, self.store, count=18, lot_name='QQ-1', uom=self.uom_piece)
        self._add_stock(self.sheet, 300.0, self.wh2.lot_stock_id, count=3, lot_name='QQ-2', uom=self.uom_coil)
        items = self.Quote.search_items('Mirror 1.20', True)['items']
        item = next(i for i in items if i['id'] == self.sheet.id)
        self.assertAlmostEqual(item['free'], 725.7)
        self.assertEqual(item['price'], self.sheet.lst_price)
        self.assertNotIn(self.piece.id, [i['id'] for i in self.Quote.search_items('', True)['items']])
        locations = {row['id']: row for row in self.Quote.item_locations(self.sheet.id)['locations']}
        self.assertAlmostEqual(locations[self.store.id]['free'], 425.7)
        self.assertEqual((locations[self.store.id]['counts'], locations[self.store.id]['count_uom_id']),
                         ('18 Piece', self.uom_piece.id))
        self.assertEqual(locations[self.wh2.lot_stock_id.id]['warehouse'], 'QQ Field')

    def test_each_line_is_delivered_from_its_own_location(self):
        self._add_stock(self.sheet, 425.7, self.store, count=18, lot_name='QQ-1', uom=self.uom_piece)
        self._add_stock(self.sheet, 300.0, self.wh2.lot_stock_id, count=3, lot_name='QQ-2', uom=self.uom_coil)
        result = self.Quote.create_quotation(self.customer.id, [
            {'product_id': self.sheet.id, 'location_id': self.store.id, 'qty': 400.0, 'price': 380.0,
             'count_qty': 18, 'count_uom_id': self.uom_piece.id},
            {'product_id': self.sheet.id, 'location_id': self.wh2.lot_stock_id.id, 'qty': 100.0, 'price': 375.0},
            {'product_id': self.sheet.id, 'qty': 0.0},  # an empty row is skipped
        ], 'by phone', True)
        order = self.env['sale.order'].browse(result['id'])
        self.assertEqual((order.state, len(order.order_line)), ('sale', 2))
        first, second = order.order_line.sorted('id')
        self.assertEqual((first.price_unit, first.mt_count_qty, first.mt_source_location_id), (380.0, 18, self.store))
        self.assertEqual((first.warehouse_id, second.warehouse_id), (self.wh, self.wh2))
        self.assertEqual(first.move_ids.location_id, self.store)  # straight from the store, not the whole stock
        self.assertEqual(second.move_ids.picking_id.picking_type_id.warehouse_id, self.wh2)
        self.assertEqual(len(order.picking_ids), 2)
        self.assertEqual(result['amount'], order.amount_total)

    def test_a_quotation_needs_a_customer_and_a_line(self):
        with self.assertRaises(UserError):
            self.Quote.create_quotation(False, [{'product_id': self.sheet.id, 'qty': 5.0}])
        with self.assertRaises(UserError):
            self.Quote.create_quotation(self.customer.id, [{'product_id': self.sheet.id, 'qty': 0.0}])
        order = self.env['sale.order'].browse(
            self.Quote.create_quotation(self.customer.id, [{'product_id': self.sheet.id, 'qty': 5.0}])['id'])
        self.assertEqual((order.state, order.order_line.price_unit), ('draft', self.sheet.lst_price))


@tagged('post_install', '-at_install')
class TestQuickQuoteScreen(HttpCase):
    """The screen driven with the keyboard only, like the salesmen do."""

    def test_a_salesman_quotes_with_the_keyboard(self):
        env = self.env
        piece = env.ref('dotbd_metal_trade.uom_piece')
        product = env['product.product'].create({
            'name': 'QQ Mirror Sheet', 'default_code': 'QQM1', 'type': 'consu', 'is_storable': True,
            'uom_id': env.ref('uom.product_uom_kgm').id, 'list_price': 380.0,
            'mt_form_ids': [(0, 0, {'count_uom_id': piece.id, 'weight': 20.0})]})
        warehouse = env['stock.warehouse'].search([('company_id', '=', env.company.id)], limit=1)
        store = env['stock.location'].create({'name': 'QQ Shop', 'location_id': warehouse.lot_stock_id.id})
        env['stock.quant']._update_available_quantity(product, store, 425.7)
        env['res.partner'].create({'name': 'Abbas Steel QQ', 'phone': '01700000000'})
        code = """
            const key = (k, extra = {}) => document.activeElement.dispatchEvent(
                new KeyboardEvent('keydown', Object.assign({key: k, bubbles: true, cancelable: true}, extra)));
            const active = async (label) => { await sleep(250); return document.activeElement; };
            const customer = await wait('customer box', () => document.querySelector('#qq_customer'));
            setValue(customer, 'Abbas Steel QQ');
            await wait('customer in the list', () => document.body.innerText.includes('01700000000'));
            await sleep(300); key('Enter');
            await wait('customer chosen', () => document.querySelector('.o_qq_customer_chip'));
            const item = await wait('item box', () => document.querySelector('.o_qq_edit_line input[aria-label="Item name"]'));
            setValue(item, 'QQM1');
            await wait('item in the list', () => document.body.innerText.includes('QQ Mirror Sheet'));
            await sleep(300); item.focus(); key('Enter');
            await wait('locations', () => document.body.innerText.includes('QQ Shop'));
            await sleep(300); key('Enter');
            await active('count'); key('Enter');
            const qty = await wait('qty box focused', () => document.activeElement && document.activeElement.getAttribute('aria-label') === 'Quantity in kg' && document.activeElement);
            setValue(qty, '400'); key('Enter');
            await wait('rate box focused', () => document.activeElement && document.activeElement.getAttribute('aria-label') === 'Rate per kg');
            key('Enter');
            await wait('line added', () => document.querySelectorAll('.o_qq_saved_line').length === 1);
            await sleep(300); key('s', {ctrlKey: true});
            await wait('saved', () => document.querySelector('.o_qq_success'));
        """
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_quote',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qq_customer')", login='admin')
        order = env['sale.order'].search([('partner_id.name', '=', 'Abbas Steel QQ')])
        self.assertEqual(len(order), 1)
        self.assertEqual((order.order_line.product_uom_qty, order.order_line.price_unit,
                          order.order_line.mt_source_location_id), (400.0, 380.0, store))
