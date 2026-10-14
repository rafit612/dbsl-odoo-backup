from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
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
