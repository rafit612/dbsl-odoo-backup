from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user

from .common import MetalTradeCommon
from .test_ui_flow import PRELUDE


def _variant_product(env, name='QQ Grid Mirror', code_prefix='QGM'):
    """A product made in Grade 201 / 304 x Size 03 / 05 / 10 (one combination, 304-10, not made)."""
    grade = env['product.attribute'].create({'name': 'QQ Grade', 'value_ids': [
        Command.create({'name': '201'}), Command.create({'name': '304'})]})
    size = env['product.attribute'].create({'name': 'QQ Size', 'value_ids': [
        Command.create({'name': '03'}), Command.create({'name': '05'}), Command.create({'name': '10'})]})
    template = env['product.template'].create({
        'name': name, 'type': 'consu', 'is_storable': True, 'sale_ok': True, 'list_price': 370.0,
        'uom_id': env.ref('uom.product_uom_kgm').id,
        'mt_form_ids': [Command.create({'count_uom_id': env.ref('dotbd_metal_trade.uom_piece').id, 'weight': 5.0})],
        'attribute_line_ids': [Command.create({'attribute_id': grade.id, 'value_ids': [Command.set(grade.value_ids.ids)]}),
                               Command.create({'attribute_id': size.id, 'value_ids': [Command.set(size.value_ids.ids)]})]})
    variants = {}
    for variant in template.product_variant_ids:
        key = '-'.join(variant.product_template_attribute_value_ids.sorted('attribute_id').mapped('name'))
        variant.default_code = '%s-%s' % (code_prefix, key)
        variants[key] = variant
    variants.pop('304-10').action_archive()
    return template, variants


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

    def test_the_seller_picks_kg_from_several_coils_in_several_places(self):
        lot_a = self._add_stock(self.sheet, 50.0, self.store, lot_name='QQ-A')
        lot_b = self._add_stock(self.sheet, 60.0, self.store, lot_name='QQ-B')
        lot_c = self._add_stock(self.sheet, 70.0, self.wh2.lot_stock_id, lot_name='QQ-C')
        lots = {row['name']: row for row in self.Quote.item_locations(self.sheet.id)['lots']}
        self.assertEqual({n: (r['free'], r['location_id']) for n, r in lots.items() if n.startswith('QQ-')},
                         {'QQ-A': (50.0, self.store.id), 'QQ-B': (60.0, self.store.id),
                          'QQ-C': (70.0, self.wh2.lot_stock_id.id)})
        result = self.Quote.create_quotation(self.customer.id, [
            {'product_id': self.sheet.id, 'location_id': self.store.id, 'qty': 110.0, 'price': 380.0,
             'lots': [{'lot_id': lot_a.id, 'qty': 50.0}, {'lot_id': lot_b.id, 'qty': 60.0}]},
            {'product_id': self.sheet.id, 'location_id': self.wh2.lot_stock_id.id, 'qty': 70.0, 'price': 380.0,
             'lots': [{'lot_id': lot_c.id, 'qty': 70.0}]},
        ], '', True)
        order = self.env['sale.order'].browse(result['id'])
        first, second = order.order_line.sorted('id')
        self.assertEqual(first.mt_lot_text, 'QQ-A: 50 kg, QQ-B: 60 kg')
        note = order.message_ids.filtered(lambda m: 'Products and lots chosen by the seller' in (m.body or ''))[:1].body or ''
        self.assertTrue(all(name in note for name in ('QQ-A', 'QQ-B', 'QQ-C', 'Letter of Credit', 'Shipping List')))
        reserved = {(ml.lot_id.name, ml.location_id, ml.quantity) for ml in order.picking_ids.move_line_ids}
        self.assertEqual(reserved, {('QQ-A', self.store, 50.0), ('QQ-B', self.store, 60.0),
                                    ('QQ-C', self.wh2.lot_stock_id, 70.0)})
        self.assertEqual(len(order.picking_ids), 2)  # one delivery from each warehouse
        # the lots chosen go out without the "which coil?" question
        for picking in order.picking_ids:
            self._validate(picking)
        self.assertEqual(set(order.picking_ids.mapped('state')), {'done'})
        sold = self.env['metal.lot.sales.report'].search([('sale_order_id', '=', order.id)])
        self.assertEqual(dict((r.lot_id.name, r.qty) for r in sold), {'QQ-A': 50.0, 'QQ-B': 60.0, 'QQ-C': 70.0})

    def test_a_quotation_needs_a_customer_and_a_line(self):
        with self.assertRaises(UserError):
            self.Quote.create_quotation(False, [{'product_id': self.sheet.id, 'qty': 5.0}])
        with self.assertRaises(UserError):
            self.Quote.create_quotation(self.customer.id, [{'product_id': self.sheet.id, 'qty': 0.0}])
        order = self.env['sale.order'].browse(
            self.Quote.create_quotation(self.customer.id, [{'product_id': self.sheet.id, 'qty': 5.0}])['id'])
        self.assertEqual((order.state, order.order_line.price_unit), ('draft', self.sheet.lst_price))


    def test_a_product_with_variants_is_one_row_and_its_variants_are_picked(self):
        template, variants = _variant_product(self.env)
        self._add_stock(variants['201-05'], 300.0, self.store, lot_name='QGM-A')
        self._add_stock(variants['304-03'], 120.0, self.store, lot_name='QGM-B')
        rows = [row for row in self.Quote.search_items('Grid Mirror', False)['items'] if row.get('template_id') == template.id]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['variant_count'], rows[0]['free'], rows[0]['id']), (5, 420.0, variants['201-05'].id))
        # an attribute value narrows the search; in stock only drops the empty variants
        narrowed = self.Quote.search_items('Grid 304', False)['items']
        self.assertEqual(next(r for r in narrowed if r.get('template_id') == template.id)['variant_count'], 2)
        single = self.Quote.search_items('Grid 304', True)['items']
        self.assertEqual([(r['id'], r['variant_count']) for r in single], [(variants['304-03'].id, 1)])
        picker = self.Quote.item_variants(template.id)
        self.assertEqual([(a['name'], [v['name'] for v in a['values']]) for a in picker['attributes']],
                         [('QQ Grade', ['201', '304']), ('QQ Size', ['03', '05', '10'])])
        by_id = {v['id']: v for v in picker['variants']}
        self.assertEqual(len(by_id), 5)  # the archived 304-10 is not offered
        self.assertEqual(by_id[variants['201-05'].id]['free'], 300.0)
        self.assertEqual(set(by_id[variants['201-05'].id]['values']),
                         set(variants['201-05'].product_template_attribute_value_ids.ids))

    def test_a_customer_not_in_the_list_is_added_from_the_screen(self):
        user = new_test_user(self.env, login='qq_new_customer', groups='base.group_user')
        user.group_ids = [Command.set((self.env.ref('base.group_user')
                                       | self.env.ref('dotbd_metal_trade.group_quick_quote')).ids)]
        quote = self.Quote.with_user(user)
        found = quote.create_customer('  Walk-in Rahim  ', '01811-222 333', 'Market Road')
        partner = self.env['res.partner'].browse(found['id'])
        self.assertEqual((partner.name, partner.phone, partner.street, partner.customer_rank),
                         ('Walk-in Rahim', '01811-222 333', 'Market Road', 1))
        self.assertIn('Added on the Quick Quotation screen', partner.message_ids[:1].body)
        self.assertIn(partner.id, [c['id'] for c in quote.search_customers('01811')])
        # the same mobile written another way is the same customer
        with self.assertRaisesRegex(UserError, 'Walk-in Rahim'):
            quote.create_customer('Rahim Again', '01811222333')
        with self.assertRaises(UserError):
            quote.create_customer('   ', '01900000000')
        with self.assertRaises(UserError):
            quote.create_customer('Short Number', '123')
        # a name alone is enough; without the Quick Quotation right nothing is made
        self.assertTrue(quote.create_customer('No Phone Buyer')['id'])
        user.group_ids = [Command.set(self.env.ref('base.group_user').ids)]
        with self.assertRaises(AccessError):
            self.Quote.with_user(user).create_customer('Not Allowed')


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
            await wait('customer in the list', () => !document.querySelector('.o_qq_panel_empty') && (document.querySelector('.o_qq_panel_row.is-highlighted') || {innerText: ''}).innerText.includes('01700000000'));
            await sleep(300); key('Enter');
            await wait('customer chosen', () => document.querySelector('.o_qq_customer_chip'));
            const item = await wait('item box', () => document.querySelector('.o_qq_edit_line input[aria-label="Item name"]'));
            setValue(item, 'QQM1');
            await wait('item in the list', () => document.body.innerText.includes('QQ Mirror Sheet'));
            await sleep(300); item.focus(); key('Enter');
            await wait('locations', () => document.body.innerText.includes('QQ Shop'));
            await sleep(300); key('Enter');
            const size = await wait('size box focused', () => document.activeElement && document.activeElement.getAttribute('aria-label') === 'Size' && document.activeElement);
            setValue(size, '4 x 8 ft'); key('Enter');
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
            // pressing Save again must not make another quotation (client 2026-11-14)
            await sleep(400); key('s', {ctrlKey: true}); await sleep(600); key('s', {ctrlKey: true}); await sleep(600);
            const saveButton = [...document.querySelectorAll('button')].find((b) => b.innerText.includes('Save Quotation'));
            if (!saveButton.disabled) throw new Error('Save Quotation still active after saving');
            if (document.querySelector('.o_qq_prompt')) throw new Error('the question came back');
            // Save & Confirm now confirms the saved one
            const confirm = [...document.querySelectorAll('button')].find((b) => b.innerText.includes('Confirm S'));
            if (!confirm) throw new Error('no Confirm of the saved quotation');
            click(confirm);
            await wait('confirmed', () => document.querySelector('.o_qq_success') && document.querySelector('.o_qq_success').innerText.includes('confirmed'));
        """
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_quote',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qq_customer')", login='admin')
        order = env['sale.order'].search([('partner_id.name', '=', 'Abbas Steel QQ')])
        self.assertEqual(len(order), 1)
        self.assertEqual(order.state, 'sale')  # the saved one confirmed, no second quotation
        self.assertEqual((order.order_line.product_uom_qty, order.order_line.price_unit,
                          order.order_line.mt_source_location_id), (400.0, 380.0, store))
        self.assertEqual((order.order_line.mt_count_qty, order.order_line.mt_count_uom_id), (20.0, piece))
        self.assertEqual(order.order_line.mt_size, '4 x 8 ft')
        shortage = env['metal.demand.shortage'].search([('sale_order_id', '=', order.id)])
        self.assertEqual((shortage.asked_qty, shortage.served_qty, shortage.source), (600.0, 400.0, 'quote_available'))

    def test_a_customer_not_in_the_list_is_added_with_the_keyboard(self):
        code = """
            const key = (k, extra = {}) => document.activeElement.dispatchEvent(
                new KeyboardEvent('keydown', Object.assign({key: k, bubbles: true, cancelable: true}, extra)));
            const customer = await wait('customer box', () => document.querySelector('#qq_customer'));
            setValue(customer, 'Nobody By This Name QQ');
            await wait('nothing found', () => document.body.innerText.includes('No customers found'));
            await sleep(300); customer.focus(); key('Enter');
            const phone = await wait('mobile box focused', () => document.activeElement && document.activeElement.id === 'qq_new_phone' && document.activeElement);
            if (document.querySelector('#qq_new_name').value !== 'Nobody By This Name QQ') throw new Error('the typed name was not carried over');
            setValue(phone, '01922 000 111'); key('Enter');
            await wait('address box focused', () => document.activeElement && document.activeElement.id === 'qq_new_street');
            key('Enter');
            await wait('customer chosen', () => document.querySelector('.o_qq_customer_chip'));
            if (!document.querySelector('.o_qq_customer_chip').innerText.includes('Nobody By This Name QQ')) throw new Error('the new customer is not chosen');
            await wait('item box focused', () => document.activeElement && document.activeElement.getAttribute('aria-label') === 'Item name');
        """
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_quote',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qq_customer')", login='admin')
        partner = self.env['res.partner'].search([('name', '=', 'Nobody By This Name QQ')])
        self.assertEqual(partner.phone, '01922 000 111')

    def test_a_salesman_picks_grade_and_size_with_the_arrow_keys(self):
        template, variants = _variant_product(self.env, 'QQ Arrow Mirror', 'QAM')
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        for key in ('201-03', '304-05'):
            self.env['stock.quant']._update_available_quantity(variants[key], warehouse.lot_stock_id, 100.0)
        self.env['res.partner'].create({'name': 'Arrow Buyer QQ', 'phone': '01700000099'})
        code = """
            const key = (k, extra = {}) => document.activeElement.dispatchEvent(
                new KeyboardEvent('keydown', Object.assign({key: k, bubbles: true, cancelable: true}, extra)));
            const customer = await wait('customer box', () => document.querySelector('#qq_customer'));
            setValue(customer, 'Arrow Buyer QQ');
            await wait('customer in the list', () => !document.querySelector('.o_qq_panel_empty') && (document.querySelector('.o_qq_panel_row.is-highlighted') || {innerText: ''}).innerText.includes('01700000099'));
            await sleep(300); key('Enter');
            const item = await wait('item box', () => document.querySelector('.o_qq_edit_line input[aria-label="Item name"]'));
            setValue(item, 'QQ Arrow Mirror');
            await wait('one row with its variants', () => document.body.innerText.includes('variants · choose'));
            await sleep(300); item.focus(); key('Enter');
            await wait('the picker', () => document.querySelectorAll('.o_qq_attribute').length === 2);
            const chosen = () => [...document.querySelectorAll('.o_qq_value.is-chosen')].map((b) => b.innerText.split('\\n')[0].trim()).join('-');
            await wait('starts on the best stocked variant', () => chosen() === '201-03');
            key('ArrowRight');                       // grade 304: 304-03 is made, kept
            await wait('grade 304', () => chosen() === '304-03');
            key('ArrowDown'); key('ArrowRight');      // size 05
            await wait('size 05', () => chosen() === '304-05');
            if (!document.querySelector('.o_qq_configure_footer').innerText.includes('QAM-304-05')) throw new Error('the footer does not show the chosen variant');
            key('ArrowRight');                       // size 10: 304-10 is not made
            await wait('not made shown', () => document.querySelector('.o_qq_configure_footer').innerText.includes('not made'));
            key('ArrowLeft');
            await wait('back on 05', () => chosen() === '304-05');
            key('Enter');
            await wait('its locations', () => document.querySelector('.o_qq_location_row'));
            const name = document.querySelector('.o_qq_edit_line input[aria-label="Item name"]').value;
            if (!name.includes('304') || !name.includes('05')) throw new Error('the item box shows ' + name);
        """
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_quote',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qq_customer')", login='admin')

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

    def test_a_salesman_takes_kg_from_three_coils_in_two_places(self):
        env = self.env
        product = env['product.product'].create({
            'name': 'QQ Lot Sheet', 'default_code': 'QQLOT', 'type': 'consu', 'is_storable': True, 'tracking': 'lot',
            'uom_id': env.ref('uom.product_uom_kgm').id, 'list_price': 300.0})
        warehouse = env['stock.warehouse'].search([('company_id', '=', env.company.id)], limit=1)
        store = env['stock.location'].create({'name': 'QQ Lot Store', 'location_id': warehouse.lot_stock_id.id})
        other = env['stock.warehouse'].create({'name': 'QQ Lot Field', 'code': 'QQLF'})
        for name, qty, location in (('LOT-A', 50.0, store), ('LOT-B', 60.0, store), ('LOT-C', 70.0, other.lot_stock_id)):
            lot = env['stock.lot'].create({'name': name, 'product_id': product.id, 'company_id': env.company.id})
            env['stock.quant']._update_available_quantity(product, location, qty, lot_id=lot)
        env['res.partner'].create({'name': 'Lot Customer QQ'})
        code = """
            const row = (selector, text) => [...document.querySelectorAll(selector)].find((el) => el.innerText.includes(text));
            setValue(await wait('customer box', () => document.querySelector('#qq_customer')), 'Lot Customer QQ');
            click(await wait('customer row', () => row('.o_qq_panel_row', 'Lot Customer QQ')));
            await wait('customer chosen', () => document.querySelector('.o_qq_customer_chip'));
            setValue(document.querySelector('.o_qq_edit_line input[aria-label="Item name"]'), 'QQLOT');
            click(await wait('item row', () => row('.o_qq_item_row', 'QQ Lot Sheet')));
            await wait('the coils', () => document.querySelectorAll('.o_qq_lot_row').length === 3);
            for (const [name, kg] of [['LOT-A', '50'], ['LOT-B', '60'], ['LOT-C', '70']]) {
                setValue(row('.o_qq_lot_row', name).querySelector('input.o_qq_lot_qty'), kg);
            }
            await sleep(200);
            click(document.querySelector('.o_qq_use_lots'));
            const qty = await wait('qty filled with 180', () => {
                const input = document.querySelector('.o_qq_edit_line input[aria-label="Quantity in kg"]');
                return input && input.value === '180' && input;
            });
            click(document.querySelector('.o_qq_add_line_button'));
            await wait('split into two lines', () => document.querySelectorAll('.o_qq_saved_line').length === 2);
            const notes = document.querySelector('.o_qq_grid').innerText;
            if (!notes.includes('LOT-A') || !notes.includes('LOT-C')) throw new Error('the coils are not shown under the lines');
            click(row('.o_qq_top_actions button', 'Save Quotation'));
            click(await wait('the question', () => document.querySelector('.o_qq_prompt .o_qq_prompt_skip')));
            await wait('saved', () => document.querySelector('.o_qq_success'));
        """
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_quote',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qq_customer')", login='admin')
        order = env['sale.order'].search([('partner_id.name', '=', 'Lot Customer QQ')])
        lines = {line.mt_source_location_id: line for line in order.order_line}
        self.assertEqual((lines[store].product_uom_qty, lines[store].mt_lot_text), (110.0, 'LOT-A: 50 kg, LOT-B: 60 kg'))
        self.assertEqual((lines[other.lot_stock_id].product_uom_qty, lines[other.lot_stock_id].mt_lot_text),
                         (70.0, 'LOT-C: 70 kg'))


@tagged('post_install', '-at_install')
class TestQuickQuoteConfirmSaved(MetalTradeCommon):

    def test_confirm_after_saving_confirms_the_same_quotation(self):
        self._add_stock(self.coil, 200.0, self.stock, lot_name='QQC-1')
        Quick = self.env['metal.quick.quote']
        saved = Quick.create_quotation(self.customer.id, [{'product_id': self.coil.id, 'qty': 50.0, 'price': 330.0}])
        before = self.env['sale.order'].search_count([])
        done = Quick.confirm_quotation(saved['id'])
        self.assertEqual((done['id'], done['state']), (saved['id'], 'sale'))
        self.assertEqual(self.env['sale.order'].search_count([]), before)
        self.assertEqual(Quick.confirm_quotation(saved['id'])['state'], 'sale')  # twice does nothing more

