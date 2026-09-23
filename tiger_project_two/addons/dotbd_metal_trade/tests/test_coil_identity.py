from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestCoilIdentity(MetalTradeCommon):
    """One lot per coil, choosing coils on the quotation, and the questions at confirm / validate."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # the coil form of this product is weighed item by item
        cls.alu.product_tmpl_id.mt_form_ids.filtered(
            lambda f: f.count_uom_id == cls.uom_coil).mt_track_single = True
        cls.rack_a = cls.env['stock.location'].create({
            'name': 'Rack A', 'usage': 'internal', 'location_id': cls.stock.id})
        cls.rack_b = cls.env['stock.location'].create({
            'name': 'Rack B', 'usage': 'internal', 'location_id': cls.stock.id})

    def _coil(self, name, weight, location):
        return self._add_stock(self.alu, weight, location, count=1, lot_name=name, uom=self.uom_coil)

    def test_receipt_splits_into_one_lot_per_coil(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id if hasattr(self, 'lc') else False,
            'order_line': [Command.create({
                'product_id': self.alu.id, 'product_qty': 330.0, 'price_unit': 300.0,
                'mt_count_uom_id': self.uom_coil.id, 'mt_count_qty': 4})],
        })
        order.button_confirm()
        receipt = order.picking_ids
        receipt.action_mt_split_coils()
        lines = receipt.move_ids.move_line_ids
        self.assertEqual(len(lines), 4, 'one line per coil')
        self.assertEqual(len({ln.lot_name for ln in lines}), 4, 'each coil has its own lot name')
        self.assertTrue(all(ln.mt_count_qty == 1 for ln in lines))
        self.assertAlmostEqual(sum(lines.mapped('quantity')), 330.0, places=2)
        # the store weighs each coil: real weights, not the average
        for line, weight in zip(lines, (86.0, 79.5, 91.2, 73.3)):
            line.quantity = weight
        receipt.move_ids.picked = True
        receipt.button_validate()
        lots = self.env['stock.lot'].search([('product_id', '=', self.alu.id)])
        by_name = {lot.name: lot.product_qty for lot in lots}
        self.assertIn(86.0, by_name.values())
        self.assertIn(91.2, by_name.values())

    def test_coil_picker_takes_the_real_weight_and_location(self):
        self._coil('C-01', 86.0, self.rack_a)
        self._coil('C-02', 79.5, self.rack_b)
        self._coil('C-03', 91.2, self.rack_a)
        order = self._sale([(self.alu, 82.5, 1, 330.0, self.uom_coil)], confirm=False)
        line = order.order_line
        wizard_action = line.action_mt_choose_coils()
        wizard = self.env['metal.coil.picker'].with_context(wizard_action['context']).create({})
        self.assertGreaterEqual(len(wizard.line_ids), 3)
        chosen = wizard.line_ids.filtered(lambda r: r.lot_id.name in ('C-01', 'C-03'))
        chosen.selected = True
        wizard.action_confirm()
        self.assertAlmostEqual(line.product_uom_qty, 177.2, places=2, msg='the two real coils, not the average')
        self.assertEqual(line.mt_count_qty, 2)
        self.assertEqual(set(line.mt_lot_ids.mapped('name')), {'C-01', 'C-03'})

    def test_chosen_coils_are_reserved_on_the_delivery(self):
        self._coil('C-01', 86.0, self.rack_a)
        self._coil('C-02', 79.5, self.rack_b)
        order = self._sale([(self.alu, 86.0, 1, 330.0, self.uom_coil)], confirm=False)
        order.order_line.mt_lot_ids = [Command.set(
            self.env['stock.lot'].search([('name', '=', 'C-02')]).ids)]
        order.with_context(mt_skip_lot_question=True).action_confirm()
        delivery = order.picking_ids
        reserved = delivery.move_ids.move_line_ids
        self.assertEqual(reserved.lot_id.name, 'C-02', 'the promised coil is the one reserved')
        self.assertEqual(reserved.location_id, self.rack_b)

    def test_confirmation_asks_for_the_lot_and_can_be_skipped(self):
        self._coil('C-01', 86.0, self.rack_a)
        order = self._sale([(self.alu, 86.0, 1, 330.0, self.uom_coil)], confirm=False)
        action = order.action_confirm()
        self.assertEqual(action.get('res_model'), 'metal.lot.choice', 'it asks which coil goes out')
        wizard = self.env['metal.lot.choice'].with_context(action['context']).create({})
        self.assertTrue(wizard.line_ids)
        wizard.action_skip()  # the user does not know yet
        self.assertEqual(order.state, 'sale', 'the order is confirmed either way')

    def test_location_hint_lists_each_location(self):
        self._coil('C-01', 86.0, self.rack_a)
        self._coil('C-02', 79.5, self.rack_b)
        hint = self.alu._mt_location_hint(self.company, self.wh)
        self.assertIn('Rack A', hint)
        self.assertIn('Rack B', hint)

    def test_cutting_refuses_a_form_the_lot_does_not_hold(self):
        lot = self._add_stock(self.mother, 1000.0, self.stock, count=1, lot_name='MC-1', uom=self.uom_mother)
        process = self.env['metal.process.order'].create({
            'warehouse_id': self.wh.id, 'product_id': self.mother.id, 'lot_id': lot.id,
            'count_uom_id': self.uom_piece.id,  # wrong: this lot holds a mother coil, not pieces
            'output_ids': [Command.create({'product_id': self.coil.id, 'count_qty': 8, 'weight_qty': 660.0})],
        })
        with self.assertRaises(UserError):
            process.action_process()
