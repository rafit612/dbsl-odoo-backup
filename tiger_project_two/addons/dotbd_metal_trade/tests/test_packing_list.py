from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestPackingList(MetalTradeCommon):
    """The supplier's packing list received coil by coil: label -> the coil's own lot."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lc = cls.env['metal.lc'].create({
            'name': 'LC-PL-001', 'partner_id': cls.vendor.id, 'currency_id': cls.company.currency_id.id,
            'amount': 1000000.0})
        cls.lc.action_open()
        cls.order = cls.env['purchase.order'].create({
            'partner_id': cls.vendor.id, 'mt_lc_id': cls.lc.id,
            'order_line': [Command.create({
                'product_id': cls.alu.id, 'product_qty': 30000.0, 'price_unit': 300.0,
                'mt_count_uom_id': cls.uom_mother.id, 'mt_count_qty': 3})],
        })
        cls.order.button_confirm()
        cls.packing = cls.env['metal.packing.list'].create({
            'name': 'T037A-HR', 'lc_id': cls.lc.id, 'bl_number': 'BL-9001',
            'line_ids': [Command.create({
                'sequence': n, 'product_id': cls.alu.id, 'purchase_line_id': cls.order.order_line.id,
                'size': '3.30*1245*COIL', 'net_weight': weight, 'gross_weight': weight + 25,
                'label_no': label, 'container': 'FCIU5679738',
            }) for n, weight, label in ((1, 10185.0, 'T037A.01'), (2, 10475.0, 'T037A.02'), (3, 9340.0, 'T037A.03'))],
        })

    def test_each_coil_becomes_its_own_lot_and_the_receipt_closes_at_the_last(self):
        first, second, third = self.packing.line_ids
        first.action_receive()
        receipt = self.order.picking_ids
        self.assertEqual(first.state, 'received')
        self.assertNotEqual(receipt.state, 'done', 'two coils are still at the gate')
        self.assertEqual(self.packing.state, 'partial')

        second.action_receive()
        third.action_receive()
        self.assertEqual(receipt.state, 'done', 'the last coil validates the receipt')
        self.assertEqual(self.packing.state, 'done')
        lots = self.packing.line_ids.lot_id
        self.assertEqual(set(lots.mapped('name')), {'T037A.01', 'T037A.02', 'T037A.03'})
        self.assertEqual(lots.mt_lc_id, self.lc, 'every coil still points at its LC')
        weights = {lot.name: lot.product_qty for lot in lots}
        self.assertAlmostEqual(weights['T037A.01'], 10185.0, places=2, msg='the real net weight, not an average')

    def test_a_label_can_only_be_used_once(self):
        first, second, _third = self.packing.line_ids
        first.action_receive()
        with self.assertRaises(ValidationError):
            second.label_no = 'T037A.01'  # refused as soon as it is typed

    def test_a_coil_without_label_is_refused(self):
        line = self.packing.line_ids[:1]
        line.label_no = False
        with self.assertRaises(UserError):
            line.action_receive()


@tagged('post_install', '-at_install')
class TestPackingListOnPurchase(MetalTradeCommon):
    """A packing list is entered on the purchase order, named <packing no>-<quality> (client 2026-10-04)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lc = cls.env['metal.lc'].create({
            'name': 'LC-PL-002', 'partner_id': cls.vendor.id, 'currency_id': cls.company.currency_id.id,
            'amount': 1000000.0})
        cls.lc.action_open()
        cls.order = cls._po(cls)
        cls.other_order = cls._po(cls)

    def _po(self):
        return self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id,
            'order_line': [Command.create({
                'product_id': self.alu.id, 'product_qty': 20000.0, 'price_unit': 300.0,
                'mt_count_uom_id': self.uom_mother.id, 'mt_count_qty': 2})]})

    def _packing(self, name, order, **extra):
        return self.env['metal.packing.list'].create(dict({
            'name': name, 'purchase_id': order.id, 'lc_id': self.lc.id}, **extra))

    def test_name_is_packing_no_and_quality(self):
        packing = self._packing('T038A-7K', self.order)
        self.assertEqual((packing.packing_no, packing.quality), ('T038A', '7K'))
        built = self.env['metal.packing.list'].create({
            'packing_no': 'T039B', 'quality': 'HR', 'lc_id': self.lc.id, 'purchase_id': self.order.id})
        self.assertEqual(built.name, 'T039B-HR')
        built.quality = '8K'
        self.assertEqual(built.name, 'T039B-8K')
        built.name = 'T040C-2B'
        self.assertEqual((built.packing_no, built.quality), ('T040C', '2B'))
        plain = self._packing('T041D', self.order)
        self.assertEqual((plain.packing_no, plain.quality), ('T041D', False))

    def test_the_order_and_the_lc_count_their_packing_lists(self):
        self.assertEqual(self.order.mt_packing_count, 0)
        self._packing('T038A-7K', self.order)
        self._packing('T038B-7K', self.order)
        self._packing('T050A-HR', self.other_order)
        (self.order | self.other_order).invalidate_recordset()  # the count is not stored
        self.assertEqual(self.order.mt_packing_count, 2)
        self.assertEqual(self.other_order.mt_packing_count, 1)
        self.lc.invalidate_recordset()
        self.assertEqual(self.lc.packing_count, 3)
        action = self.order.action_mt_view_packing_lists()
        self.assertEqual(self.env['metal.packing.list'].search(action['domain']).mapped('name'),
                         ['T038B-7K', 'T038A-7K'])
        self.assertEqual(action['context']['default_purchase_id'], self.order.id)
        self.assertEqual(self.lc.action_view_packing_lists()['domain'], [('lc_id', '=', self.lc.id)])

    def test_add_packing_list_from_the_order_knows_the_order_and_the_lc(self):
        action = self.order.action_mt_new_packing_list()
        context = action['context']
        self.assertEqual((action['res_model'], context['default_purchase_id'], context['default_lc_id']),
                         ('metal.packing.list', self.order.id, self.lc.id))
        no_lc = self.env['purchase.order'].create({'partner_id': self.vendor.id})
        with self.assertRaises(UserError):
            no_lc.action_mt_new_packing_list()

    def test_form_fills_the_lc_and_the_name_from_the_order(self):
        form_model = self.env['metal.packing.list'].with_context(
            default_purchase_id=self.order.id, default_lc_id=self.lc.id)
        with Form(form_model) as form:
            form.packing_no = 'T038A'
            form.quality = '7K'
        packing = form.record
        self.assertEqual((packing.name, packing.purchase_id, packing.lc_id), ('T038A-7K', self.order, self.lc))

    def test_a_coil_must_come_from_the_order_of_its_packing_list(self):
        packing = self._packing('T038A-7K', self.order)
        with self.assertRaises(ValidationError):
            self.env['metal.packing.list.line'].create({
                'packing_id': packing.id, 'product_id': self.alu.id, 'net_weight': 100.0,
                'purchase_line_id': self.other_order.order_line.id})
        line = self.env['metal.packing.list.line'].create({
            'packing_id': packing.id, 'product_id': self.alu.id, 'net_weight': 100.0})
        # entered at purchase time: the order is still a quotation and its line is found
        line._onchange_product_id()
        self.assertEqual(line.purchase_line_id, self.order.order_line)

    def test_the_order_must_belong_to_the_lc_of_the_list(self):
        other_lc = self.env['metal.lc'].create({
            'name': 'LC-PL-003', 'partner_id': self.vendor.id, 'currency_id': self.company.currency_id.id,
            'amount': 1000.0})
        with self.assertRaises(ValidationError):
            self.env['metal.packing.list'].create({
                'name': 'T038A-7K', 'purchase_id': self.order.id, 'lc_id': other_lc.id})

    def test_coil_of_a_list_entered_on_the_order_is_received(self):
        packing = self._packing('T038A-7K', self.order, line_ids=[Command.create({
            'sequence': 1, 'product_id': self.alu.id, 'purchase_line_id': self.order.order_line.id,
            'net_weight': 10000.0, 'label_no': 'T038A.01'})])
        self.order.button_confirm()
        packing.line_ids.action_receive()
        self.assertEqual((packing.line_ids.state, packing.state), ('received', 'done'))
        self.assertEqual(packing.line_ids.move_line_id.lot_name, 'T038A.01')
