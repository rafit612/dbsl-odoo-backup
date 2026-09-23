from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestPieceWeightRange(MetalTradeCommon):
    """A piece weighs 4.6 to 5.4 kg: 20 pieces must weigh 92 to 108 kg (client 2026-09-21)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        form = cls.piece.product_tmpl_id.mt_form_ids.filtered(lambda f: f.count_uom_id == cls.uom_piece)
        form.write({'min_weight': 4.6, 'max_weight': 5.4})

    def test_weight_inside_the_range_is_accepted(self):
        order = self._sale([(self.piece, 100.0, 20, 340.0, self.uom_piece)], confirm=False)
        self.assertEqual(order.order_line.mt_weight_range, '92 – 108 kg')

    def test_weight_outside_the_range_is_refused_on_the_quotation(self):
        with self.assertRaises(ValidationError):
            self._sale([(self.piece, 130.0, 20, 340.0, self.uom_piece)], confirm=False)
        with self.assertRaises(ValidationError):
            self._sale([(self.piece, 80.0, 20, 340.0, self.uom_piece)], confirm=False)

    def test_changing_the_count_later_is_checked_too(self):
        order = self._sale([(self.piece, 100.0, 20, 340.0, self.uom_piece)], confirm=False)
        with self.assertRaises(ValidationError):
            order.order_line.mt_count_qty = 30  # 30 pieces cannot weigh 100 kg

    def test_the_warning_shows_while_typing(self):
        order = self._sale([(self.piece, 100.0, 20, 340.0, self.uom_piece)], confirm=False)
        line = order.order_line
        draft = line.new(origin=line)  # the form's unsaved copy: typing does not write
        draft.product_uom_qty = 150.0
        result = draft._onchange_mt_weight_range()
        self.assertIn('92', result['warning']['message'])

    def test_delivery_out_of_range_is_refused(self):
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        order = self._sale([(self.piece, 100.0, 20, 340.0, self.uom_piece)])
        delivery = order.picking_ids
        delivery.action_assign()
        delivery.move_ids.quantity = 130.0  # the store typed a weight 20 pieces cannot have
        delivery.move_ids.picked = True
        with self.assertRaises(UserError):
            delivery.button_validate()

    def test_forms_without_a_range_are_free(self):
        # the coil form has no min/max: any weight is accepted
        order = self._sale([(self.coil, 500.0, 2, 330.0, self.uom_coil)], confirm=False)
        self.assertFalse(order.order_line.mt_weight_range)

    def test_min_above_max_is_refused(self):
        form = self.piece.product_tmpl_id.mt_form_ids[:1]
        with self.assertRaises(ValidationError):
            form.write({'min_weight': 6.0, 'max_weight': 5.0})
