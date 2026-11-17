from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import Form, new_test_user, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestTransferShortage(MetalTradeCommon):
    """An internal transfer asks for more than its store holds: the store counts the stock there (physical
    adjustment) and moves it all, or keeps the rest as demand (client 2026-11-16: the scale shows more kg than the
    supplier's papers)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.has_received_warning_stock_sms = True
        cls.field = cls.env['stock.location'].create({'name': 'Field', 'location_id': cls.wh.view_location_id.id})

    def _transfer(self, qty, lot_name='FIELD-1', have=17.0):
        lot = self._add_stock(self.coil, have, self.field, lot_name=lot_name)
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.wh.int_type_id.id, 'location_id': self.field.id, 'location_dest_id': self.stock.id,
            'move_ids': [Command.create({'product_id': self.coil.id, 'product_uom_qty': qty, 'product_uom': self.kg.id,
                                         'location_id': self.field.id, 'location_dest_id': self.stock.id})]})
        picking.action_confirm()
        picking.action_assign()
        return picking, lot

    def _ask(self, picking):
        action = picking.with_context(mt_ask_shortage=True).button_validate()
        self.assertEqual(action.get('res_model'), 'metal.transfer.shortage.wizard')
        return picking.env['metal.transfer.shortage.wizard'].browse(action['res_id'])  # as the user who validated

    def _on_hand(self, location, lot):
        return sum(self.env['stock.quant'].search([('product_id', '=', self.coil.id), ('location_id', '=', location.id),
                                                   ('lot_id', '=', lot.id)]).mapped('quantity'))

    def test_counting_the_store_moves_everything_asked(self):
        picking, lot = self._transfer(26.0)
        wizard = self._ask(picking)
        line = wizard.line_ids
        self.assertEqual((line.demand, line.available, line.short, line.lot_id, line.on_hand, line.counted),
                         (26.0, 17.0, 9.0, lot, 17.0, 26.0))
        wizard.action_adjust()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.move_ids.quantity, 26.0)
        self.assertFalse(picking.backorder_ids)
        self.assertEqual((self._on_hand(self.field, lot), self._on_hand(self.stock, lot)), (0.0, 26.0))
        # the 9 kg found came in through an inventory adjustment, and the transfer says who counted
        self.assertTrue(self.env['stock.move'].search([('is_inventory', '=', True), ('product_id', '=', self.coil.id),
                                                       ('quantity', '=', 9.0), ('state', '=', 'done')]))
        self.assertIn('Stock counted in', picking.message_ids[:3].mapped('body').__str__())

    def test_a_different_count_is_taken_as_typed(self):
        picking, lot = self._transfer(26.0)
        wizard = self._ask(picking)
        with Form(wizard) as form:  # as the browser sends it
            with form.line_ids.edit(0) as line:
                line.counted = 30.0
        wizard.action_adjust()
        self.assertEqual(picking.state, 'done')
        self.assertEqual((self._on_hand(self.field, lot), self._on_hand(self.stock, lot)), (4.0, 26.0))

    def test_keeping_the_rest_as_demand_is_odoos_backorder(self):
        picking, lot = self._transfer(26.0)
        action = self._ask(picking).action_keep_demand()
        self.assertEqual(action.get('res_model'), 'stock.backorder.confirmation')
        self.assertEqual(picking.state, 'assigned')
        self.assertEqual(self._on_hand(self.field, lot), 17.0)  # nothing counted

    def test_no_question_with_enough_stock_or_from_code(self):
        picking, lot = self._transfer(10.0)
        picking.with_context(mt_ask_shortage=True).button_validate()
        self.assertEqual(picking.state, 'done')
        # a short transfer validated by code (other screens, imports) keeps Odoo's behaviour
        short, _lot = self._transfer(26.0, lot_name='FIELD-2')
        action = short.button_validate()
        self.assertNotEqual(action.get('res_model') if isinstance(action, dict) else None, 'metal.transfer.shortage.wizard')

    def test_counting_needs_its_right(self):
        picking, lot = self._transfer(26.0)
        user = new_test_user(self.env, login='mt_store_only', groups='base.group_user,stock.group_stock_user')
        # new users get every Metal Trade right on this database: take this one away
        user.group_ids = [Command.set((self.env.ref('base.group_user') | self.env.ref('stock.group_stock_user')).ids)]
        wizard = self._ask(picking.with_user(user))
        self.assertFalse(wizard.can_adjust)
        with self.assertRaises(AccessError):
            wizard.action_adjust()
        self.assertEqual(self._on_hand(self.field, lot), 17.0)
