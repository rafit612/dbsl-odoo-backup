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
