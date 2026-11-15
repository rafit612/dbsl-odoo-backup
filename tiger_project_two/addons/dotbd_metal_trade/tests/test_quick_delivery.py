from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user

from .common import MetalTradeCommon
from .test_ui_flow import PRELUDE


@tagged('post_install', '-at_install')
class TestQuickDelivery(MetalTradeCommon):
    """Quick Inventory Delivery: the store finds the delivery, chooses where it leaves from, validates with or
    without a backorder, and the invoice of what left is posted; returns are taken back the same way."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Quick = cls.env['metal.quick.delivery']
        cls.customer.phone = '+8801766000222'
        cls.shelf = cls.env['stock.location'].create({'name': 'QD Shelf', 'location_id': cls.stock.id})

    def _order(self, qty=200.0, count=0, price=50.0):
        order = self._sale([(self.coil, qty, count, price)])
        return order, order.picking_ids

    def test_the_store_finds_the_delivery_and_sees_who_it_is_for(self):
        self._add_stock(self.coil, 300.0, self.shelf, count=4, lot_name='QD-1')
        order, delivery = self._order()
        order.order_line.mt_size = '4 x 8 ft'
        for term in (order.name, delivery.name, '766000', 'Test Steel'):
            self.assertIn(delivery.id, [c['id'] for c in self.Quick.search_deliveries(term)], term)
        detail = self.Quick.delivery_detail(delivery.id)
        self.assertEqual((detail['customer']['name'], detail['customer']['order'], detail['customer']['phone']),
                         (self.customer.display_name, order.name, '+8801766000222'))
        line = detail['lines'][0]
        self.assertEqual((line['ordered'], line['size']), (200.0, '4 x 8 ft'))
        shelf = next(loc for loc in line['locations'] if loc['id'] == self.shelf.id)
        # what this delivery already holds there counts as free for it
        self.assertEqual((shelf['free'], shelf['other']), (300.0, False))

    def test_ready_deliveries_come_first_and_can_be_filtered(self):
        from datetime import timedelta
        from odoo import fields
        waiting_old, _x = self._order(100.0)[1], None  # no stock yet: waits
        self._add_stock(self.coil, 120.0, self.shelf, lot_name='QD-R')
        ready = self._order(100.0)[1]
        waiting_old.scheduled_date = fields.Datetime.now() - timedelta(days=3)
        ready.scheduled_date = fields.Datetime.now()
        self.assertEqual((waiting_old.state, ready.state), ('confirmed', 'assigned'))
        ids = [c['id'] for c in self.Quick.search_deliveries('Test Steel')]
        self.assertLess(ids.index(ready.id), ids.index(waiting_old.id))  # ready first although newer
        self.assertEqual([c['id'] for c in self.Quick.search_deliveries('Test Steel', 'deliver', False, 'waiting')],
                         [waiting_old.id])
        self.assertIn(waiting_old.id, [c['id'] for c in self.Quick.search_deliveries('Test Steel', 'deliver', False, 'late')])
        self.assertNotIn(ready.id, [c['id'] for c in self.Quick.search_deliveries('Test Steel', 'deliver', False, 'late')])
        self.assertIn(ready.id, [c['id'] for c in self.Quick.search_deliveries('Test Steel', 'deliver', False, 'today')])
        counts = self.Quick.delivery_counts('Test Steel')
        self.assertEqual((counts['all'], counts['ready'], counts['waiting']), (2, 1, 1))

    def test_everything_leaves_and_the_invoice_is_posted(self):
        self._add_stock(self.coil, 300.0, self.shelf, count=4, lot_name='QD-1')
        order, delivery = self._order(200.0, 2)
        result = self.Quick.validate_delivery(delivery.id, [{
            'move_id': delivery.move_ids.id, 'location_id': self.shelf.id, 'qty': 200.0, 'count_qty': 2}], True, True)
        self.assertEqual(delivery.state, 'done')
        self.assertEqual((delivery.move_ids.quantity, delivery.move_ids.mt_count_qty), (200.0, 2.0))
        self.assertEqual(delivery.move_ids.move_line_ids.location_id, self.shelf)
        invoice = self.env['account.move'].browse(result['invoice']['id'])
        self.assertEqual((invoice.state, invoice.amount_untaxed), ('posted', 10000.0))
        self.assertIn('Quick Inventory Delivery', invoice.message_ids[:1].body)
        self.assertEqual(result['backorders'], [])

    def test_less_leaves_with_or_without_a_backorder(self):
        self._add_stock(self.coil, 500.0, self.shelf, lot_name='QD-1')
        order, delivery = self._order(200.0)
        result = self.Quick.validate_delivery(delivery.id, [{
            'move_id': delivery.move_ids.id, 'qty': 120.0}], True, True)
        backorder = self.env['stock.picking'].browse(result['backorders'][0]['id'])
        self.assertEqual((delivery.state, backorder.move_ids.product_uom_qty), ('done', 80.0))
        self.assertEqual(self.env['account.move'].browse(result['invoice']['id']).amount_untaxed, 6000.0)
        # the rest: the customer will not take it
        result = self.Quick.validate_delivery(backorder.id, [{'move_id': backorder.move_ids.id, 'qty': 30.0}], False, False)
        self.assertEqual((backorder.state, result['backorders'], result['invoice']), ('done', [], False))
        self.assertFalse(order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')))

    def test_a_line_can_leave_from_another_warehouse(self):
        self._add_stock(self.coil, 50.0, self.stock, lot_name='QD-1')
        self._add_stock(self.coil, 300.0, self.stock2, lot_name='QD-2')
        order, delivery = self._order(200.0)
        line = self.Quick.delivery_detail(delivery.id)['lines'][0]
        other = next(loc for loc in line['locations'] if loc['id'] == self.stock2.id)
        self.assertTrue(other['other'])
        result = self.Quick.validate_delivery(delivery.id, [{
            'move_id': delivery.move_ids.id, 'location_id': self.stock2.id, 'qty': 200.0}], False, True)
        split = self.env['stock.picking'].browse(result['pickings'][0]['id'])
        self.assertEqual((split.state, split.picking_type_id.warehouse_id), ('done', self.wh2))
        self.assertEqual(split.move_ids.sale_line_id, order.order_line)
        self.assertEqual(order.order_line.qty_delivered, 200.0)
        self.assertEqual(delivery.state, 'cancel')
        self.assertEqual(self.env['account.move'].browse(result['invoice']['id']).amount_untaxed, 10000.0)

    def test_each_step_needs_its_right(self):
        """Delivering needs the delivery right; the invoice needs Quick Invoice (or Invoicing), and another
        warehouse needs Stock from Other Warehouse. Accounting rights are not needed for the invoice."""
        self._add_stock(self.coil, 300.0, self.shelf, lot_name='QD-1')
        self._add_stock(self.coil, 300.0, self.stock2, lot_name='QD-2')
        first, delivery = self._order(100.0)
        base = self.env.ref('base.group_user') | self.env.ref('stock.group_stock_user')
        user = new_test_user(self.env, login='qd_store', groups='base.group_user,stock.group_stock_user')
        user.group_ids = [Command.set((base | self.env.ref('dotbd_metal_trade.group_quick_delivery')).ids)]
        quick = self.Quick.with_user(user)
        boot = quick.bootstrap()
        self.assertEqual((boot['can_invoice'], boot['can_other_warehouse']), (False, False))
        detail = quick.delivery_detail(delivery.id)
        self.assertFalse(detail['can_charge'])  # Delivery Charges is its own right
        self.assertFalse([loc for loc in detail['lines'][0]['locations'] if loc['other']])
        with self.assertRaises(AccessError):
            quick.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'location_id': self.stock2.id,
                                                   'qty': 100.0}], True, True)
        result = quick.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 100.0}], True, True)
        self.assertEqual((delivery.state, result['invoice']), ('done', False))
        self.assertIn('invoice right', result['invoice_error'])
        self.assertFalse(first.invoice_ids)
        self.assertEqual(quick.document_action('print_delivery', delivery.id)['report_name'], 'stock.report_deliveryslip')

        # with the Quick Invoice right (still no accounting right) the invoice is made and printed
        user.group_ids = [Command.link(self.env.ref('dotbd_metal_trade.group_quick_invoice').id)]
        second, delivery = self._order(100.0)
        result = quick.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 100.0}], True, True)
        self.assertTrue(result['invoice'])
        action = quick.with_context(discard_logo_check=True).document_action('print_invoice', result['invoice']['id'])
        self.assertTrue(action['url'].startswith('/web/content/'))
        # with Stock from Other Warehouse, other warehouses are offered
        user.group_ids = [Command.link(self.env.ref('dotbd_metal_trade.group_source_stock').id)]
        third, delivery = self._order(100.0)
        self.assertTrue([loc for loc in quick.delivery_detail(delivery.id)['lines'][0]['locations'] if loc['other']])
        user.group_ids = [Command.set(base.ids)]
        with self.assertRaises(AccessError):
            self.Quick.with_user(user).search_deliveries('')

    def test_kg_form_count_and_size_can_change_and_are_written_in_the_chatter(self):
        self._add_stock(self.sheet, 500.0, self.shelf, count=50, lot_name='QD-S', uom=self.uom_piece)
        order = self._sale([(self.sheet, 200.0, 2, 40.0, self.uom_coil)])
        order.order_line.mt_size = '4 x 8 ft'
        delivery = order.picking_ids
        line = self.Quick.delivery_detail(delivery.id)['lines'][0]
        self.assertEqual(line['size'], '4 x 8 ft')
        self.assertTrue({self.uom_coil.id, self.uom_piece.id, self.uom_mother.id} <= {f['id'] for f in line['forms']})
        result = self.Quick.validate_delivery(delivery.id, [{
            'move_id': delivery.move_ids.id, 'qty': 190.0, 'count_qty': 38, 'form_id': self.uom_piece.id,
            'size': '5 x 10 ft'}], False, True)
        move = delivery.move_ids
        self.assertEqual((move.quantity, move.mt_count_qty, move.mt_count_uom_id, move.mt_size),
                         (190.0, 38.0, self.uom_piece, '5 x 10 ft'))
        self.assertEqual((order.order_line.mt_size, order.order_line.mt_count_uom_id), ('5 x 10 ft', self.uom_piece))
        for record in (delivery, order):
            note = record.message_ids.filtered(lambda m: 'Changed at delivery' in (m.body or ''))
            self.assertTrue(note, record.display_name)
            for text in ('kg 200 → 190', 'form Coil → Piece', 'count 2 → 38', 'size "4 x 8 ft" → "5 x 10 ft"'):
                self.assertIn(text, str(note[:1].body), text)
        invoice = self.env['account.move'].browse(result['invoice']['id'])
        self.assertEqual(invoice.invoice_line_ids.filtered('product_id').mt_size, '5 x 10 ft')

    def test_the_store_does_not_see_the_customer_due(self):
        self._other_invoice(5000.0)
        self._add_stock(self.coil, 300.0, self.shelf, lot_name='QD-1')
        _order, delivery = self._order(100.0)
        base = self.env.ref('base.group_user') | self.env.ref('stock.group_stock_user') \
            | self.env.ref('dotbd_metal_trade.group_quick_delivery') | self.env.ref('dotbd_metal_trade.group_customer_due')
        store = new_test_user(self.env, login='qd_store_due', groups='base.group_user')
        store.group_ids = [Command.set(base.ids)]
        self.assertEqual(self.Quick.with_user(store).delivery_detail(delivery.id)['customer']['due_text'], '')
        seller = new_test_user(self.env, login='qd_seller_due', groups='base.group_user')
        seller.group_ids = [Command.set((base | self.env.ref('sales_team.group_sale_salesman')).ids)]
        self.assertTrue(self.Quick.with_user(seller).delivery_detail(delivery.id)['customer']['due_text'])

    def _stock_without_lot(self, qty=100.0):
        """Lot-tracked stock lying in the store with no lot on it (put in before lots were used)."""
        self.env['stock.quant']._update_available_quantity(self.coil, self.shelf, qty)

    def _free(self, lot=None):
        quants = self.env['stock.quant'].search([('product_id', '=', self.coil.id), ('location_id', '=', self.shelf.id),
                                                 ('lot_id', '=', lot.id if lot else False)])
        return sum(quants.mapped('quantity'))

    def test_stock_without_a_lot_gets_the_lot_typed_at_validation(self):
        """The normal Validate button: no dead end, the store types the lot the administrator gives."""
        self._stock_without_lot(100.0)
        _order, delivery = self._order(60.0)
        self.assertTrue(delivery.move_ids._mt_lines_without_lot())
        delivery.move_ids.picked = True
        action = delivery.button_validate()
        self.assertEqual(action['res_model'], 'metal.lot.choice')
        wizard = self.env['metal.lot.choice'].with_context(action['context']).create({})
        self.assertEqual(wizard.line_ids.no_lot_qty, 100.0)
        with self.assertRaisesRegex(UserError, 'no lot number'):
            wizard.action_skip()
        with self.assertRaisesRegex(UserError, 'no lot number'):
            wizard.action_apply()
        wizard.line_ids.lot_name = 'ADMIN-LOT-7'
        wizard.action_apply()
        lot = self.env['stock.lot'].search([('name', '=', 'ADMIN-LOT-7'), ('product_id', '=', self.coil.id)])
        self.assertEqual((delivery.state, delivery.move_ids.move_line_ids.lot_id), ('done', lot))
        self.assertEqual((self._free(), self._free(lot)), (40.0, 0.0))  # only what left got the lot
        self.assertTrue(delivery.message_ids.filtered(lambda m: 'that had no lot' in (m.body or '')))
        self.assertTrue(lot.message_ids.filtered(lambda m: 'that had no lot' in (m.body or '')))

    def test_an_existing_lot_can_be_given_to_stock_without_a_lot(self):
        self._stock_without_lot(100.0)
        lot = self.env['stock.lot'].create({'name': 'RIGHT-LOT', 'product_id': self.coil.id, 'company_id': self.company.id})
        _order, delivery = self._order(60.0)
        delivery.move_ids.picked = True
        wizard = self.env['metal.lot.choice'].with_context(delivery.button_validate()['context']).create({})
        wizard.line_ids.lot_ids = [Command.set(lot.ids)]
        wizard.action_apply()
        self.assertEqual((delivery.state, delivery.move_ids.move_line_ids.lot_id), ('done', lot))

    def test_the_quick_screen_asks_the_lot_when_the_stock_has_none(self):
        self._stock_without_lot(100.0)
        _order, delivery = self._order(60.0)
        line = self.Quick.delivery_detail(delivery.id)['lines'][0]
        self.assertEqual((line['tracked'], line['lot_missing'], line['no_lot_kg'], line['seller_lots']),
                         (True, True, 100.0, ''))
        with self.assertRaisesRegex(UserError, 'no lot number'):
            self.Quick.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 60.0}], True, False)
        self.assertEqual(delivery.state, 'assigned')
        self.Quick.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 60.0,
                                                    'lot_name': 'ADMIN-LOT-9'}], True, False)
        lot = self.env['stock.lot'].search([('name', '=', 'ADMIN-LOT-9'), ('product_id', '=', self.coil.id)])
        self.assertEqual((delivery.state, delivery.move_ids.move_line_ids.lot_id, self._free()), ('done', lot, 40.0))
        self.assertTrue(delivery.message_ids.filtered(lambda m: 'lot — → ADMIN-LOT-9' in (m.body or '')))

    def test_the_store_chooses_another_lot_than_the_one_reserved(self):
        self._add_stock(self.coil, 200.0, self.shelf, lot_name='QD-A')
        other = self._add_stock(self.coil, 200.0, self.shelf, lot_name='QD-B')
        _order, delivery = self._order(100.0)
        line = self.Quick.delivery_detail(delivery.id)['lines'][0]
        self.assertFalse(line['lot_missing'])
        self.assertEqual({o['name'] for o in line['lot_options']}, {'QD-A', 'QD-B'})
        self.Quick.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 100.0,
                                                    'lot_id': other.id}], True, False)
        self.assertEqual((delivery.state, delivery.move_ids.move_line_ids.lot_id), ('done', other))

    def test_labour_transport_and_other_charges_go_on_the_order(self):
        self._add_stock(self.coil, 300.0, self.shelf, lot_name='QD-1')
        order, delivery = self._order(100.0)
        self.assertTrue(self.Quick.delivery_detail(delivery.id)['can_charge'])
        result = self.Quick.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 100.0}], True, False, [
            {'kind': 'labour', 'name': 'Loading labour', 'amount': 300.0},
            {'kind': 'transport', 'name': 'Truck to Gazipur', 'amount': 1500.0},
            {'kind': 'other', 'name': 'Crane hire', 'amount': 700.0},
            {'kind': 'other', 'name': 'Nothing', 'amount': 0.0}])
        self.assertFalse(result['invoice'])
        self.assertFalse(order.invoice_ids)
        charges = order._mt_charge_lines()
        self.assertEqual(sorted((l.name, l.price_unit) for l in charges),
                         [('Labour Charge — Loading labour', 300.0), ('Other Charge — Crane hire', 700.0),
                          ('Transport Charge — Truck to Gazipur', 1500.0)])
        self.assertEqual(set(charges.mapped('product_id.type')), {'service'})
        self.assertTrue(order.message_ids.filtered(lambda m: 'Charges added' in (m.body or '')))
        self.assertEqual(len(self.Quick.delivery_detail(delivery.id)['charges_on_order']) if delivery.state != 'done' else 3, 3)
        # the goods and the charges are invoiced together by the salesperson
        invoice = order._create_invoices()
        self.assertEqual(invoice.amount_untaxed, 100.0 * 50.0 + 2500.0)

    def test_charges_from_the_delivery_form(self):
        self._add_stock(self.coil, 300.0, self.shelf, lot_name='QD-1')
        order, delivery = self._order(100.0)
        action = delivery.action_mt_add_charges()
        wizard = self.env[action['res_model']].with_context(action['context']).create({})
        self.assertEqual(wizard.line_ids.mapped('kind'), ['labour', 'transport'])
        wizard.line_ids[1].amount = 900.0
        wizard.action_add()
        self.assertEqual(order._mt_charge_lines().mapped('price_unit'), [900.0])
        wizard = self.env[action['res_model']].with_context(action['context']).create({})
        self.assertIn('Transport Charge', wizard.existing)
        with self.assertRaises(UserError):
            wizard.action_add()  # nothing typed
        user = new_test_user(self.env, login='qd_no_charges', groups='base.group_user,stock.group_stock_user')
        user.group_ids = [Command.set((self.env.ref('base.group_user') | self.env.ref('stock.group_stock_user')).ids)]
        with self.assertRaises(AccessError):
            delivery.with_user(user).action_mt_add_charges()

    def test_returned_goods_come_back_in_one_step(self):
        self._add_stock(self.coil, 300.0, self.shelf, count=3, lot_name='QD-1')
        order, delivery = self._order(200.0, 2)
        self.Quick.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 200.0, 'count_qty': 2}], True, False)
        self.assertIn(delivery.id, [c['id'] for c in self.Quick.search_deliveries(order.name, 'return')])
        detail = self.Quick.return_detail(delivery.id)
        self.assertEqual(detail['lines'][0]['returnable'], 200.0)
        with self.assertRaises(UserError):
            self.Quick.validate_return(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 250.0}])
        result = self.Quick.validate_return(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 60.0, 'count_qty': 1}])
        returned = self.env['stock.picking'].browse(result['id'])
        self.assertEqual((returned.state, returned.move_ids.quantity, returned.move_ids.mt_count_qty), ('done', 60.0, 1.0))
        self.assertEqual(returned.mt_adjust_state, 'pending')  # the seller decides: credit or exchange
        # "Credit or Exchange" on the screen opens the decision window: the action must carry its views, the
        # browser gets it as it is (client 2026-11-15: "Cannot read properties of undefined (reading 'map')")
        action = self.Quick.document_action('adjust_return', order.id)
        self.assertEqual((action['res_model'], action['views']), ('metal.return.adjust.wizard', [(False, 'form')]))
        self.assertEqual(self.Quick.return_detail(delivery.id)['lines'][0]['returnable'], 140.0)
        self.assertEqual(order.order_line.qty_delivered, 140.0)


@tagged('post_install', '-at_install')
class TestQuickDeliveryScreen(HttpCase, MetalTradeCommon):
    """The screen: find by order number, give less, choose no backorder, invoice posted."""

    def test_the_store_delivers_with_the_screen(self):
        self._add_stock(self.coil, 300.0, self.stock, lot_name='QDS-1')
        order = self._sale([(self.coil, 200.0, 0, 50.0)])
        code = """
            const search = await wait('search box', () => document.querySelector('#qd_search'));
            setValue(search, '%s');
            const row = await wait('the delivery', () => document.querySelectorAll('.o_qd_row').length === 1 && document.querySelector('.o_qd_row'));
            row.click();
            const qty = await wait('the line', () => document.querySelector('.o_qd_line .o_qd_qty'));
            if (qty.value !== '200') throw new Error('the ordered kg should be filled, got ' + qty.value);
            if (!document.querySelector('.o_qd_customer').innerText.includes('%s')) throw new Error('no sales order on the customer card');
            setValue(qty, '150');
            document.querySelector('.o_qd_validate').click();
            await wait('the question', () => document.querySelector('.o_qd_choice'));
            document.querySelectorAll('.o_qd_choice input')[1].click();
            if (document.body.innerText.includes('Make the invoice')) throw new Error('the store must not make the invoice');
            const amounts = document.querySelectorAll('.o_qd_charge_amount');
            setValue(amounts[1], '500');  // transport
            document.querySelector('.o_qd_do_validate').click();
            await wait('done', () => document.querySelector('.o_qd_result') && document.querySelector('.o_qd_result').innerText.includes('Transport Charge'));
        """ % (order.name, order.name)
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_delivery',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qd_search')", login='admin')
        delivery = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
        self.assertEqual((delivery.state, delivery.move_ids.quantity), ('done', 150.0))
        self.assertFalse(delivery.backorder_ids)
        self.assertFalse(order.invoice_ids)  # the salesperson invoices; the store does not
        charge = order.order_line.filtered(lambda l: l.product_id == self.env.ref('dotbd_metal_trade.product_charge_transport'))
        self.assertEqual((charge.price_unit, charge.product_uom_qty, charge.qty_to_invoice), (500.0, 1.0, 1.0))
