from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged
from odoo.tests.common import new_test_user

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestLotGenerator(MetalTradeCommon):
    """Lots and serial numbers for tracked products: on stock that has none, and as demo stock."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.units = cls.env.ref('uom.product_uom_unit')
        cls.machine = cls.env['product.product'].create({
            'name': 'Slitting Knife Set', 'default_code': 'KNIFE 1', 'type': 'consu', 'is_storable': True,
            'tracking': 'serial', 'uom_id': cls.units.id})
        cls.plain = cls.env['product.product'].create({
            'name': 'Packing Tape', 'type': 'consu', 'is_storable': True, 'tracking': 'none', 'uom_id': cls.units.id})

    def _wizard(self, **values):
        return self.env['metal.lot.generator'].create(dict({'product_ids': [Command.set(
            (self.alu | self.coil | self.machine | self.plain).ids)]}, **values))

    def _quants(self, product):
        # an emptied quant stays at 0 until Odoo's clean-up; it is not stock
        return self.env['stock.quant'].search([('product_id', '=', product.id), ('location_id.usage', '=', 'internal'),
                                               ('quantity', '!=', 0)])

    def test_stock_without_numbers_gets_them_and_nothing_else_changes(self):
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.alu, self.stock, 300.0)
        Quant._update_available_quantity(self.machine, self.stock, 3.0)
        Quant._update_available_quantity(self.plain, self.stock, 50.0)
        moves_before = self.env['stock.move'].search_count([])
        wizard = self._wizard()
        wizard.action_preview()
        plan = {(l.product_id, l.action): (l.quantity, l.number_count) for l in wizard.line_ids}
        self.assertEqual(plan, {(self.alu, 'label'): (300.0, 1), (self.machine, 'label'): (3.0, 3)})
        self.assertEqual(self._quants(self.alu).lot_id.ids, [])  # a preview changes nothing
        wizard.action_apply()
        alu = self._quants(self.alu)
        self.assertEqual((len(alu), alu.quantity), (1, 300.0))
        self.assertRegex(alu.lot_id.name, r'^LOT-\w+-\d{6}-0001$')
        machines = self._quants(self.machine)
        self.assertEqual((len(machines.lot_id), set(machines.mapped('quantity'))), (3, {1.0}))
        self.assertTrue(all(name.startswith('SN-KNIFE1-') for name in machines.lot_id.mapped('name')))
        self.assertEqual(self.env['stock.move'].search_count([]), moves_before)  # labels only: no stock move, no value
        self.assertTrue(alu.lot_id.message_ids.filtered(lambda m: 'without a lot' in (m.body or '')))
        self.assertIn('2 product(s) done', wizard.result)
        # a second run finds nothing left to number
        again = self._wizard()
        again.action_preview()
        self.assertFalse(again.line_ids.filtered(lambda l: l.action == 'label'))

    def test_tracked_products_without_stock_get_demo_lots_and_serials(self):
        wizard = self._wizard(do_label=False, do_demo=True, location_id=self.stock.id, demo_lots=2, demo_serials=4)
        wizard.action_preview()
        plan = {(l.product_id, l.action): (l.quantity, l.number_count) for l in wizard.line_ids}
        # one coil per lot (its usual 82.5 kg); four serial numbers; the untracked product is not touched
        self.assertEqual(plan[(self.coil, 'demo')], (165.0, 2))
        self.assertEqual(plan[(self.machine, 'demo')], (4.0, 4))
        self.assertNotIn(self.plain, wizard.line_ids.product_id)
        wizard.action_apply()
        coils = self._quants(self.coil)
        self.assertEqual((len(coils.lot_id), set(coils.mapped('quantity'))), (2, {82.5}))
        self.assertTrue(self.env['stock.move'].search([('product_id', '=', self.coil.id), ('is_inventory', '=', True)]))
        counts = self.env['metal.stock.count.report']._read_group(
            [('product_id', '=', self.coil.id), ('count_uom_id', '=', self.uom_coil.id)], [], ['count_qty:sum'])
        self.assertEqual(counts[0][0], 2.0)
        self.assertEqual(len(self._quants(self.machine).lot_id), 4)
        # products that now have stock get no second demo stock
        again = self._wizard(do_label=False, do_demo=True, location_id=self.stock.id)
        again.action_preview()
        self.assertNotIn(self.coil, again.line_ids.product_id)

    def test_reserved_stock_and_products_valued_per_lot_are_left_alone(self):
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.alu, self.stock, 300.0)
        Quant._update_available_quantity(self.alu, self.stock, 0.0, reserved_quantity=100.0)
        wizard = self._wizard()
        wizard.action_preview()
        line = wizard.line_ids.filtered(lambda l: l.product_id == self.alu)
        self.assertEqual((line.action, line.quantity), ('label', 200.0))
        self.assertIn('reserved', line.note)
        self.coil.lot_valuated = True
        Quant._update_available_quantity(self.coil, self.stock, 50.0)
        wizard = self._wizard()
        wizard.action_preview()
        self.assertEqual(wizard.line_ids.filtered(lambda l: l.product_id == self.coil).action, 'skip')

    def test_only_the_right_people_generate_numbers(self):
        self.env['stock.quant']._update_available_quantity(self.alu, self.stock, 10.0)
        user = new_test_user(self.env, login='lot_gen_user', groups='base.group_user,stock.group_stock_user')
        user.group_ids = [Command.set((self.env.ref('base.group_user') | self.env.ref('stock.group_stock_user')).ids)]
        with self.assertRaises(AccessError):
            self.env['metal.lot.generator'].with_user(user).create({})
        user.group_ids = [Command.link(self.env.ref('dotbd_metal_trade.group_lot_generator').id)]
        wizard = self.env['metal.lot.generator'].with_user(user).create({'product_ids': [Command.set(self.alu.ids)]})
        wizard.action_preview()
        with self.assertRaisesRegex(UserError, 'inventory administrator'):
            wizard.action_apply()  # it changes stock: Inventory Administrator only


@tagged('post_install', '-at_install')
class TestDeliveryReservedBeforeTheLots(MetalTradeCommon):
    """The client's case (2026-11-04): a delivery reserved stock that had no lot; the generator then numbered only
    the free stock. Validating asks for the lot: the message says which lots are there, and an LC number finds them."""

    def _client_state(self):
        self.env['stock.quant']._update_available_quantity(self.alu, self.stock, 40000.0)
        order = self._sale([(self.alu, 230.2, 0, 330.0)])
        picking = order.picking_ids
        picking.action_assign()
        self.assertFalse(picking.move_ids.move_line_ids.lot_id)
        wizard = self.env['metal.lot.generator'].create({'product_ids': [Command.set(self.alu.ids)]})
        wizard.action_preview()
        wizard.action_apply()
        lot = self.env['stock.quant'].search([('product_id', '=', self.alu.id), ('lot_id', '!=', False)]).lot_id
        self.assertTrue(lot)
        return picking, lot

    def _window(self, picking):
        return self.env['metal.lot.choice'].with_context(picking.button_validate()['context']).create({})

    def test_the_message_names_the_lots_and_an_lc_number_finds_them(self):
        picking, lot = self._client_state()
        with self.assertRaisesRegex(UserError, lot.name):  # nothing chosen: the lots there are named
            self._window(picking).action_apply()
        lc = self.env['metal.lc'].create({'name': 'LC-0925-077', 'partner_id': self.vendor.id, 'amount': 1000.0})
        lot.mt_lc_id = lc
        found = self.env['stock.lot'].name_search('LC-0925-077', [('product_id', '=', self.alu.id)])
        self.assertEqual([row[0] for row in found], lot.ids)
        window = self._window(picking)
        window.line_ids.lot_ids = lot
        window.action_apply()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.move_ids.move_line_ids.lot_id, lot)

    def test_typing_the_lc_number_labels_the_reserved_stock(self):
        picking, _lot = self._client_state()
        window = self._window(picking)
        window.line_ids.lot_name = 'LC-0925-078'
        window.action_apply()
        self.assertEqual((picking.state, picking.move_ids.move_line_ids.lot_id.name), ('done', 'LC-0925-078'))


@tagged('post_install', '-at_install')
class TestWizardsSavedLikeTheBrowser(MetalTradeCommon):
    """Form saves the way the browser does: read-only fields are not sent unless the view says force_save. The lot window
    lost its delivery line that way and refused every lot (client 2026-11-04)."""

    def test_the_lot_window_keeps_its_delivery_line(self):
        self.env['stock.quant']._update_available_quantity(self.alu, self.stock, 500.0)
        picking = self._sale([(self.alu, 230.2, 0, 330.0)]).picking_ids
        picking.action_assign()
        wizard = self.env['metal.lot.generator'].create({'product_ids': [Command.set(self.alu.ids)]})
        wizard.action_preview()
        wizard.action_apply()
        lot = self.env['stock.quant'].search([('product_id', '=', self.alu.id), ('lot_id', '!=', False)]).lot_id
        form = Form(self.env['metal.lot.choice'].with_context(picking.button_validate()['context']))
        with form.line_ids.edit(0) as line:
            line.lot_ids.add(lot)
        window = form.save()
        self.assertEqual((window.line_ids.move_id, window.line_ids.product_id), (picking.move_ids, self.alu))
        window.action_apply()
        self.assertEqual((picking.state, picking.move_ids.move_line_ids.lot_id), ('done', lot))

    def test_the_other_warehouse_window_keeps_its_moves(self):
        self._add_stock(self.sheet, 50.0, self.stock, count=10, lot_name='A')
        self._add_stock(self.sheet, 100.0, self.stock2, count=20, lot_name='B')
        delivery = self._sale([(self.sheet, 100.0, 20, 370.0)]).picking_ids
        delivery.action_assign()
        form = Form(self.env['metal.source.wizard'].with_context(default_picking_id=delivery.id))
        window = form.save()
        self.assertEqual(window.line_ids.move_id, delivery.move_ids)
        self.assertEqual(window.action_confirm()['params']['type'], 'success')

    def test_the_coil_picker_keeps_its_coils(self):
        lot = self._add_stock(self.alu, 86.0, self.stock, count=1, lot_name='C-77', uom=self.uom_coil)
        order = self._sale([(self.alu, 82.5, 1, 330.0, self.uom_coil)], confirm=False)
        form = Form(self.env['metal.coil.picker'].with_context(order.order_line.action_mt_choose_coils()['context']))
        for index in range(len(form.line_ids)):
            with form.line_ids.edit(index) as row:
                if row.lot_id == lot:
                    row.selected = True
        window = form.save()
        self.assertIn(lot, window.line_ids.lot_id)
        window.action_confirm()
        self.assertEqual(order.order_line.mt_lot_ids, lot)
