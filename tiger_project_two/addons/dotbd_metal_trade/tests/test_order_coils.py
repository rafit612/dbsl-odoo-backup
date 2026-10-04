from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestOrderCoilsAndCrates(MetalTradeCommon):
    """One purchase line is one coil or one crate: N.W, G.W and a label made from the packing no. (client 2026-10-04)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.uom_crate = cls.env.ref('dotbd_metal_trade.uom_crate')
        cls.coil_product = cls._product('SS Mother Coil (order)', [(cls.uom_mother, 0.0)], cost=300.0, price=330.0)
        cls.crate_product = cls._product('SS Crate (order)', [(cls.uom_crate, 0.0)], cost=300.0, price=330.0)
        cls.coil_product.mt_form_ids.write({'mt_track_single': True})
        cls.crate_product.mt_form_ids.write({'mt_track_single': True, 'piece_count': 12})
        cls.lc = cls.env['metal.lc'].create({
            'name': 'LC-OC-001', 'partner_id': cls.vendor.id, 'currency_id': cls.company.currency_id.id,
            'amount': 1000000.0})
        cls.lc.action_open()

    def _line(self, product, weight, gross=0.0, **extra):
        return Command.create(dict({
            'product_id': product.id, 'product_qty': weight, 'price_unit': 300.0, 'mt_gross_weight': gross,
            'mt_count_uom_id': product.mt_form_ids.count_uom_id.id}, **extra))

    def _order(self, lines, packing_no='T038A', quality='7K', **extra):
        return self.env['purchase.order'].create(dict({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id, 'mt_packing_no': packing_no,
            'mt_quality': quality, 'order_line': lines}, **extra))

    def test_every_line_gets_the_next_label_and_counts_as_one(self):
        order = self._order([self._line(self.coil_product, 10185.0), self._line(self.coil_product, 10475.0),
                             self._line(self.crate_product, 600.0)])
        self.assertEqual(order.order_line.mapped('mt_label_no'), ['T038A.01', 'T038A.02', 'T038A.03'])
        self.assertEqual(order.order_line.mapped('mt_count_qty'), [1.0, 1.0, 1.0])
        order.write({'order_line': [Command.create({
            'product_id': self.coil_product.id, 'product_qty': 9340.0, 'price_unit': 300.0,
            'mt_count_uom_id': self.uom_mother.id})]})
        self.assertEqual(order.order_line[-1].mt_label_no, 'T038A.04')

    def test_labels_are_filled_when_the_packing_no_comes_later(self):
        order = self._order([self._line(self.coil_product, 100.0)], packing_no=False, quality=False)
        self.assertFalse(order.order_line.mt_label_no)
        self.assertFalse(order.mt_packing_id)
        order.mt_packing_no = 'T039B'
        self.assertEqual(order.order_line.mt_label_no, 'T039B.01')
        self.assertEqual(order.mt_packing_id.name, 'T039B')

    def test_the_packing_list_is_made_from_the_lines(self):
        order = self._order([self._line(self.coil_product, 10185.0, 10210.0),
                             self._line(self.coil_product, 10475.0, 10500.0),
                             self._line(self.crate_product, 600.0, 640.0)])
        packing = order.mt_packing_id
        self.assertEqual((packing.name, packing.packing_no, packing.quality, packing.purchase_id, packing.lc_id),
                         ('T038A-7K', 'T038A', '7K', order, self.lc))
        rows = packing.line_ids.sorted('sequence')
        self.assertEqual(rows.mapped('label_no'), ['T038A.01', 'T038A.02', 'T038A.03'])
        self.assertEqual(rows.mapped('net_weight'), [10185.0, 10475.0, 600.0])
        self.assertEqual(rows.mapped('gross_weight'), [10210.0, 10500.0, 640.0])
        self.assertTrue(all(rows.mapped('from_order')))
        # numbered per product: Coil 1, Coil 2, Crate 1 (12 pieces)
        self.assertEqual(rows.mapped('item_ref'), ['Coil 1', 'Coil 2', 'Crate 1'])
        self.assertEqual(rows.mapped('pieces'), [0, 0, 12])
        self.assertEqual(order.mt_packing_line_ids, rows)
        order.invalidate_recordset()
        self.assertEqual(order.mt_packing_count, 1)

    def test_editing_the_lines_keeps_the_packing_list_in_step(self):
        order = self._order([self._line(self.coil_product, 100.0, 105.0), self._line(self.coil_product, 200.0, 210.0)])
        first, second = order.order_line
        first.write({'product_qty': 150.0, 'mt_gross_weight': 160.0})
        row = order.mt_packing_id.line_ids.filtered(lambda r: r.label_no == 'T038A.01')
        self.assertEqual((row.net_weight, row.gross_weight), (150.0, 160.0))
        second.unlink()
        self.assertEqual(order.mt_packing_id.line_ids.mapped('label_no'), ['T038A.01'])
        order.mt_quality = '8K'
        self.assertEqual(order.mt_packing_id.name, 'T038A-8K')

    def test_a_received_coil_is_never_touched(self):
        order = self._order([self._line(self.coil_product, 100.0)])
        order.button_confirm()
        row = order.mt_packing_id.line_ids
        row.action_receive()
        self.assertEqual(row.state, 'received')
        order.order_line.write({'product_qty': 120.0})
        self.assertEqual(row.net_weight, 100.0)
        self.assertEqual(row.lot_id.name if row.lot_id else row.move_line_id.lot_name, 'T038A.01')

    def test_the_receipt_names_each_coil_lot_after_its_label(self):
        order = self._order([self._line(self.coil_product, 100.0), self._line(self.crate_product, 50.0)])
        order.button_confirm()
        lines = order.picking_ids.move_ids.move_line_ids
        self.assertEqual(sorted(lines.mapped('lot_name')), ['T038A.01', 'T038A.02'])
        moves = order.picking_ids.move_ids
        self.assertEqual(sorted(moves.mapped('mt_label_no')), ['T038A.01', 'T038A.02'])

    def test_a_label_is_used_once(self):
        self._order([self._line(self.coil_product, 100.0)])
        with self.assertRaises(ValidationError):
            self._order([self._line(self.coil_product, 100.0, mt_label_no='T038A.01')], packing_no='T777Z')

    def test_the_order_form_shows_the_label_while_typing(self):
        with Form(self.env['purchase.order']) as po:
            po.partner_id = self.vendor
            po.mt_lc_id = self.lc
            po.mt_packing_no = 'T060A'
            for number in (1, 2):
                with po.order_line.new() as line:
                    line.product_id = self.coil_product
                    line.product_qty = 1000.0 + number
                    self.assertEqual(line.mt_label_no, 'T060A.%02d' % number)
                    self.assertEqual(line.mt_count_qty, 1.0)
        order = po.record
        self.assertEqual(order.order_line.mapped('mt_label_no'), ['T060A.01', 'T060A.02'])
        self.assertEqual(order.mt_packing_id.line_ids.mapped('label_no'), ['T060A.01', 'T060A.02'])

    def test_a_crate_form_holds_twelve_pieces_and_is_weighed_by_itself(self):
        form = self.env['metal.product.form'].new({'count_uom_id': self.uom_crate.id})
        form._onchange_count_uom_id()
        self.assertEqual((form.piece_count, form.mt_track_single), (12, True))

    def test_every_goods_line_is_a_coil_unless_it_is_counted_in_pieces(self):
        plain = self._product('SS Plain (no form)', [], cost=300.0, price=330.0)
        pieces = self._product('SS Pieces (order)', [(self.uom_piece, 5.0)], cost=300.0, price=330.0)
        unflagged = self._product('SS Mother Coil (not flagged)', [(self.uom_mother, 0.0)], cost=300.0, price=330.0)
        order = self._order([
            Command.create({'product_id': plain.id, 'product_qty': 500.0, 'price_unit': 300.0}),
            Command.create({'product_id': pieces.id, 'product_qty': 50.0, 'price_unit': 300.0,
                            'mt_count_uom_id': self.uom_piece.id}),
            self._line(unflagged, 900.0)])
        plain_line, piece_line, coil_line = order.order_line
        self.assertEqual((plain_line.mt_label_no, plain_line.mt_count_qty), ('T038A.01', 0.0))
        self.assertFalse(piece_line.mt_label_no)
        self.assertEqual((coil_line.mt_label_no, coil_line.mt_count_qty), ('T038A.02', 1.0))
        self.assertEqual(order.mt_packing_id.line_ids.mapped('label_no'), ['T038A.01', 'T038A.02'])

    def test_the_form_is_chosen_for_you_and_sales_are_untouched(self):
        # the form comes from the product; no coil / crate quantity is asked for
        with Form(self.env['purchase.order']) as po:
            po.partner_id = self.vendor
            with po.order_line.new() as line:
                line.product_id = self.crate_product
            self.assertEqual(line.mt_count_uom_id, self.uom_crate)
        # a quotation to a customer keeps its coil / piece quantities as before
        order = self._sale([(self.coil_product, 1000.0, 2, 330.0, self.uom_mother)], confirm=False)
        self.assertNotIn('mt_label_no', order.order_line._fields)  # labels exist on purchase lines only
        self.assertEqual(order.order_line.mt_count_qty, 2.0)
