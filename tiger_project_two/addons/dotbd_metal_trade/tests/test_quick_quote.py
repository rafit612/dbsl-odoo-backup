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
        forms = {f['name']: f['weight'] for f in self.Quote.item_locations(self.sheet.id)['forms']}
        self.assertEqual(forms, {'Piece': 5.0, 'Coil': 100.0})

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

    def test_what_the_customer_asked_and_what_we_gave_is_kept_as_demand(self):
        self._add_stock(self.sheet, 300.0, self.store, count=60, lot_name='QQ-3', uom=self.uom_piece)
        line = {'product_id': self.sheet.id, 'location_id': self.store.id, 'qty': 500.0, 'price': 380.0,
                'count_qty': 100, 'count_uom_id': self.uom_piece.id}
        Shortage, Request = self.env['metal.demand.shortage'], self.env['metal.demand.request']
        # only what is free: 300 of 500 kg quoted, 200 kg not served
        result = self.Quote.create_quotation(self.customer.id, [line], '', False, 'quote_available')
        order, query = self.env['sale.order'].browse(result['id']), self.env['metal.order.query'].browse(result['query_id'])
        self.assertEqual((order.order_line.product_uom_qty, order.order_line.mt_count_qty), (300.0, 60.0))
        self.assertEqual((query.state, query.sale_order_id, query.line_ids.asked_qty), ('quoted', order, 500.0))
        shortage = Shortage.search([('query_id', '=', query.id)])
        self.assertEqual((shortage.asked_qty, shortage.served_qty, shortage.source, shortage.sale_order_id),
                         (500.0, 300.0, 'quote_available', order))
        self.assertEqual(Request.search([('query_id', '=', query.id)]).state, 'quoted')
        self.assertEqual(result['short'], 200.0)
        # the full demand: 500 quoted, still 200 kg not in stock
        result = self.Quote.create_quotation(self.customer.id, [line], '', False, 'full_demand')
        self.assertEqual(self.env['sale.order'].browse(result['id']).order_line.product_uom_qty, 500.0)
        self.assertEqual(Shortage.search([('query_id', '=', result['query_id'])]).served_qty, 300.0)
        # the usual save: 250 kg quoted, and the salesman says the customer wanted 400
        result = self.Quote.create_quotation(self.customer.id, [dict(line, qty=250.0, count_qty=50, asked=400.0)])
        order = self.env['sale.order'].browse(result['id'])
        self.assertEqual((order.order_line.product_uom_qty, order.order_line.mt_count_qty), (250.0, 50.0))
        shortage = Shortage.search([('query_id', '=', result['query_id'])])
        self.assertEqual((shortage.asked_qty, shortage.served_qty, shortage.source), (400.0, 250.0, 'quote_available'))
        self.assertEqual(Request.search([('query_id', '=', result['query_id'])]).quantity, 400.0)
        note = order.message_ids.filtered(lambda m: 'Quick Quotation' in (m.body or ''))[:1].body
        for text in ('Customer wanted (kg)', '400', '250', 'Free in stock then (kg)', '300', 'Partly: 100 kg short',
                     'Not served (kg)', '150'):
            self.assertIn(text, note)
        # nothing more wanted and all in stock: nothing is recorded as not served
        result = self.Quote.create_quotation(self.customer.id, [dict(line, qty=250.0, count_qty=50)])
        self.assertFalse(Shortage.search([('query_id', '=', result['query_id'])]))
        self.assertEqual(result['short'], 0.0)
        # a pre-order keeps the whole demand
        result = self.Quote.create_quotation(self.customer.id, [line], '', True, 'pre_order')
        self.assertEqual(self.env['sale.order'].browse(result['id']).state, 'draft')  # a pre-order is not confirmed
        self.assertEqual(Shortage.search([('query_id', '=', result['query_id'])]).served_qty, 0.0)
        # the customer left: no quotation, the whole demand lost
        result = self.Quote.create_quotation(self.customer.id, [line], '', False, 'cancelled')
        query = self.env['metal.order.query'].browse(result['query_id'])
        self.assertEqual((result['id'], query.state), (False, 'cancel'))
        self.assertEqual(Shortage.search([('query_id', '=', query.id)]).short_qty, 500.0)
        self.assertEqual(Request.search([('query_id', '=', query.id)]).state, 'lost')

    def test_the_saved_quotation_can_be_printed_mailed_and_texted(self):
        order_id = self.Quote.create_quotation(self.customer.id, [{'product_id': self.sheet.id, 'qty': 5.0}])['id']
        order = self.env['sale.order'].browse(order_id)
        printed = self.Quote.with_context(discard_logo_check=True).document_action(order_id, 'print')
        self.assertEqual((printed['report_name'], printed['context']['active_ids']), ('sale.report_saleorder', [order_id]))
        mail = self.Quote.document_action(order_id, 'email')
        self.assertEqual(mail['res_model'], 'mail.compose.message')
        if 'sms.composer' in self.env:
            self.customer.phone = False
            with self.assertRaises(UserError):
                self.Quote.document_action(order_id, 'sms')
            self.customer.phone = '+8801700000000'
            sms = self.Quote.document_action(order_id, 'sms')
            self.assertEqual((sms['res_model'], sms['context']['default_res_id']), ('sms.composer', order_id))
            self.assertIn(order.name, sms['context']['default_body'])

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
            const count = await wait('count box focused', () => document.activeElement && document.activeElement.getAttribute('aria-label') === 'Coils or pieces' && document.activeElement);
            const form = document.querySelector('.o_qq_edit_line select[aria-label="Form"]');
            if (!form || form.selectedOptions[0].text !== 'Piece') throw new Error('no Piece form in the dropdown');
            setValue(count, '20'); key('Enter');
            const qty = await wait('qty box focused', () => document.activeElement && document.activeElement.getAttribute('aria-label') === 'Quantity in kg' && document.activeElement);
            if (qty.value !== '400') throw new Error('20 pieces of 20 kg should offer 400 kg, got ' + qty.value);
            key('Enter');
            await wait('rate box focused', () => document.activeElement && document.activeElement.getAttribute('aria-label') === 'Rate per kg');
            key('Enter');
            await wait('line added', () => document.querySelectorAll('.o_qq_saved_line').length === 1);
            await sleep(300); key('s', {ctrlKey: true});
            const wanted = await wait('the question', () => document.querySelector('.o_qq_prompt input[aria-label="Customer wanted kg"]'));
            if (!document.querySelector('.o_qq_prompt').innerText.includes('want more')) throw new Error('no question');
            setValue(wanted, '600'); key('Enter');
            await wait('saved', () => document.querySelector('.o_qq_success'));
            if (!document.querySelector('.o_qq_success').innerText.includes('200')) throw new Error('200 kg not served not shown');
            if (!document.querySelector('.o_qq_success').innerText.includes('not confirmed yet')) throw new Error('the strip does not say it is a quotation');
        """
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_quote',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qq_customer')", login='admin')
        order = env['sale.order'].search([('partner_id.name', '=', 'Abbas Steel QQ')])
        self.assertEqual(len(order), 1)
        self.assertEqual((order.order_line.product_uom_qty, order.order_line.price_unit,
                          order.order_line.mt_source_location_id), (400.0, 380.0, store))
        self.assertEqual((order.order_line.mt_count_qty, order.order_line.mt_count_uom_id), (20.0, piece))
        shortage = env['metal.demand.shortage'].search([('sale_order_id', '=', order.id)])
        self.assertEqual((shortage.asked_qty, shortage.served_qty, shortage.source), (600.0, 400.0, 'quote_available'))

    def test_a_salesman_adds_and_deletes_lines_with_the_mouse(self):
        env = self.env
        product = env['product.product'].create({
            'name': 'QQ Mouse Sheet', 'default_code': 'QQMS', 'type': 'consu', 'is_storable': True,
            'uom_id': env.ref('uom.product_uom_kgm').id, 'list_price': 270.0})
        warehouse = env['stock.warehouse'].search([('company_id', '=', env.company.id)], limit=1)
        env['stock.quant']._update_available_quantity(product, warehouse.lot_stock_id, 5000.0)
        env['res.partner'].create({'name': 'Mouse Customer QQ'})
        code = """
            const row = (selector, text) => [...document.querySelectorAll(selector)].find((el) => el.innerText.includes(text));
            const total = () => document.querySelector('.o_qq_totals').innerText;
            const addItem = async (kg) => {
                const item = document.querySelector('.o_qq_edit_line input[aria-label="Item name"]');
                setValue(item, 'QQMS');
                click(await wait('item row', () => row('.o_qq_item_row', 'QQ Mouse Sheet')));
                click(await wait('location row', () => document.querySelector('.o_qq_location_row')));
                await sleep(300);
                setValue(document.querySelector('.o_qq_edit_line input[aria-label="Quantity in kg"]'), kg);
                await sleep(200);
            };
            setValue(await wait('customer box', () => document.querySelector('#qq_customer')), 'Mouse Customer QQ');
            click(await wait('customer row', () => row('.o_qq_panel_row', 'Mouse Customer QQ')));
            await wait('customer chosen', () => document.querySelector('.o_qq_customer_chip'));
            if (document.querySelector('.o_qq_edit_line .o_qq_delete')) throw new Error('the empty new line shows a delete button');
            await addItem('120');
            if (!total().includes('120 kg')) throw new Error('the line being typed is not in the total: ' + total());
            click(document.querySelector('.o_qq_add_line_button'));
            await wait('first line added', () => document.querySelectorAll('.o_qq_saved_line').length === 1);
            await addItem('80');
            click(document.querySelector('.o_qq_add_line_button'));
            await wait('second line added', () => document.querySelectorAll('.o_qq_saved_line').length === 2);
            if (!total().includes('200 kg')) throw new Error('wrong total: ' + total());
            click(document.querySelector('.o_qq_saved_line .o_qq_delete'));
            await wait('one line deleted', () => document.querySelectorAll('.o_qq_saved_line').length === 1);
            if (!total().includes('80 kg')) throw new Error('wrong total after delete: ' + total());
            await addItem('50');
            click(document.querySelector('.o_qq_edit_line .o_qq_delete'));
            await wait('typed line cleared', () => !document.querySelector('.o_qq_edit_line input[aria-label="Quantity in kg"]').value);
            if (!total().includes('80 kg')) throw new Error('wrong total after clearing the typed line: ' + total());
            // without a customer nothing is saved and the screen says why
            click(document.querySelector('.o_qq_customer_chip button'));
            await sleep(300);
            click(row('.o_qq_top_actions button', 'Save & Confirm'));
            await wait('the missing customer message', () => document.body.innerText.includes('Choose a customer before saving'));
            if (document.querySelector('.o_qq_prompt') || document.querySelector('.o_qq_success')) throw new Error('saved without a customer');
            setValue(document.querySelector('#qq_customer'), 'Mouse Customer QQ');
            click(await wait('customer row again', () => row('.o_qq_panel_row', 'Mouse Customer QQ')));
            await wait('customer chosen again', () => document.querySelector('.o_qq_customer_chip'));
            click(row('.o_qq_top_actions button', 'Save & Confirm'));
            click(await wait('the question', () => document.querySelector('.o_qq_prompt .o_qq_prompt_skip')));
            await wait('confirmed', () => document.querySelector('.o_qq_success') && document.querySelector('.o_qq_success').innerText.includes('confirmed'));
        """
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_quote',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qq_customer')", login='admin')
        order = env['sale.order'].search([('partner_id.name', '=', 'Mouse Customer QQ')])
        self.assertEqual((order.state, order.order_line.product_uom_qty), ('sale', 80.0))
        self.assertEqual(order.picking_ids.move_ids.product_uom_qty, 80.0)  # the delivery is made
