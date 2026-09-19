from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestProcessingAndLc(MetalTradeCommon):
    """PRC-01..04 and LC-01..06."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lc = cls.env['metal.lc'].create({'name': 'LC-0425-001', 'partner_id': cls.vendor.id, 'amount': 750000})

    def _purchase_under_lc(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id,
            'order_line': [
                Command.create({'product_id': self.mother.id, 'product_qty': 2000.0, 'mt_count_qty': 2, 'price_unit': 300.0}),
                Command.create({'product_id': self.sheet.id, 'product_qty': 300.0, 'mt_count_qty': 60, 'price_unit': 350.0}),
            ],
        })
        order.button_confirm()
        self.lc.action_open()
        self._validate(order.picking_ids)
        return order

    def test_receipt_creates_lc_lots(self):
        order = self._purchase_under_lc()
        lots = order.picking_ids.move_line_ids.lot_id
        self.assertEqual(set(lots.mapped('name')), {'LC-0425-001'})
        self.assertEqual(lots.mt_lc_id, self.lc)
        self.assertEqual(self.lc.lot_count, 2)
        self.assertEqual(self.lc.received_qty, 2300.0)
        self.assertEqual(self.lc.received_count_text, '2 Mother Coil · 60 Piece')
        self.assertEqual(self.lc.purchased_qty, 2300.0)
        self.assertAlmostEqual(self.lc.purchase_value, 2000 * 300 + 300 * 350)
        # a second receipt under the same LC reuses the lot
        second = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id,
            'order_line': [Command.create({'product_id': self.sheet.id, 'product_qty': 10.0, 'price_unit': 350.0})],
        })
        second.button_confirm()
        self._validate(second.picking_ids)
        self.assertEqual(self.lc.lot_count, 2)
        action = self.lc.action_create_landed_cost()
        self.assertEqual(set(action['context']['default_picking_ids']), set((order.picking_ids | second.picking_ids).ids))

    def test_cut_mother_coil(self):
        self._purchase_under_lc()
        lot = self.env['stock.lot'].search([('product_id', '=', self.mother.id), ('name', '=', 'LC-0425-001')])
        process = self.env['metal.process.order'].create({
            'warehouse_id': self.wh.id, 'product_id': self.mother.id, 'lot_id': lot.id, 'wastage_qty': 10.0,
            'output_ids': [
                Command.create({'product_id': self.coil.id, 'count_qty': 8, 'weight_qty': 660.0}),
                Command.create({'product_id': self.piece.id, 'count_qty': 50, 'weight_qty': 250.0}),
            ],
        })
        self.assertEqual(process.available_qty, 2000.0)
        self.assertEqual(process.available_count, 2)
        self.assertEqual(process.available_text, '2 Mother Coil')
        self.assertEqual(process.consumed_qty, 920.0)
        self.assertEqual(process.remaining_qty, 1080.0)
        process.action_process()
        self.assertEqual(process.state, 'done')
        self.assertEqual(self.mother.with_context(warehouse_id=self.wh.id).qty_available, 1080.0)
        self.assertEqual(self.coil.qty_available, 660.0)
        self.assertEqual(self.piece.qty_available, 250.0)
        # LC travels with the output lots
        out_lots = process.output_ids.lot_id
        self.assertEqual(set(out_lots.mapped('name')), {'LC-0425-001'})
        self.assertEqual(out_lots.mt_lc_id, self.lc)
        # cost: 920 kg × 300 consumed, spread over 910 kg of good output
        self.assertAlmostEqual(process.input_value, 276000.0, places=2)
        outputs_value = sum(process.output_ids.move_id.mapped('value'))
        self.assertAlmostEqual(outputs_value, 276000.0, places=0)
        self.assertAlmostEqual(process.unit_cost, 276000.0 / 910.0, places=2)
        # counts: coil and pieces in, the mother coil is only partly cut so it still counts 2
        report = self.env['metal.stock.count.report']
        self.assertEqual(sum(report.search([('product_id', '=', self.coil.id)]).mapped('count_qty')), 8)
        self.assertEqual(sum(report.search([('product_id', '=', self.piece.id)]).mapped('count_qty')), 50)
        self.assertEqual(sum(report.search([('product_id', '=', self.mother.id)]).mapped('count_qty')), 2)
        self.assertEqual(self.lc.processed_qty, 920.0)
        self.assertEqual(self.lc.wastage_qty, 10.0)
        self.assertEqual(self.lc.remaining_qty, 2300.0 - 10.0)

    def test_finish_input_records_rest_as_wastage(self):
        lot = self._add_stock(self.mother, 1000.0, self.stock, count=1, lot_name='COIL-A')
        process = self.env['metal.process.order'].create({
            'warehouse_id': self.wh.id, 'product_id': self.mother.id, 'lot_id': lot.id, 'finish_input': True,
            'output_ids': [Command.create({'product_id': self.coil.id, 'count_qty': 12, 'weight_qty': 990.0})],
        })
        self.assertEqual(process.remaining_qty, 0.0)
        process.action_process()
        self.assertEqual(process.wastage_qty, 10.0)
        self.assertEqual(process.input_count, 1)
        self.assertEqual(self.mother.qty_available, 0.0)
        self.assertEqual(sum(self.env['metal.stock.count.report'].search([('product_id', '=', self.mother.id)]).mapped('count_qty')), 0)

    def test_process_refuses_more_than_available(self):
        lot = self._add_stock(self.mother, 100.0, self.stock, count=1, lot_name='SMALL')
        process = self.env['metal.process.order'].create({
            'warehouse_id': self.wh.id, 'product_id': self.mother.id, 'lot_id': lot.id,
            'output_ids': [Command.create({'product_id': self.coil.id, 'count_qty': 2, 'weight_qty': 165.0})],
        })
        with self.assertRaises(UserError):
            process.action_process()
        self.assertEqual(process.state, 'draft')

    def test_lc_profit_after_sale_and_return(self):
        self._purchase_under_lc()
        order = self._sale([(self.sheet, 50.0, 10, 370.0)])
        delivery = order.picking_ids
        self._validate(delivery)
        self.assertEqual(order.mt_lc_ids, self.lc)
        self.assertEqual(self.lc.sold_qty, 50.0)
        self.assertEqual(self.lc.sold_count_text, '10 Piece')
        self.assertAlmostEqual(self.lc.revenue, 50 * 370.0)
        self.assertAlmostEqual(self.lc.cogs, 50 * 350.0, places=2)
        self._return(delivery, {self.sheet: 5.0})
        self.lc.invalidate_recordset()  # LC figures are live computes without dependencies
        self.assertEqual(self.lc.sold_qty, 45.0)
        self.assertEqual(self.lc.sold_count_text, '9 Piece')
        self.assertEqual(self.lc.returned_qty, 5.0)
        self.assertAlmostEqual(self.lc.revenue, 45 * 370.0)
        self.assertAlmostEqual(self.lc.cogs, 45 * 350.0, places=2)
        self.assertAlmostEqual(self.lc.gross_profit, 45 * 20.0, places=2)
        self.assertIn('Mirror 1.20 SS Sheet', self.lc.product_summary_html)


@tagged('post_install', '-at_install')
class TestWastageModes(MetalTradeCommon):
    """Where the cutting wastage goes: written off, kept as a scrap product, or into the output cost (AD-3)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.scrap_product = cls._product('Steel Scrap', [], cost=50.0, tracking='none')

    def _cut(self, mode, **extra):
        lot = self._add_stock(self.mother, 1000.0, self.stock, count=1, lot_name='COIL-W')
        values = {
            'warehouse_id': self.wh.id, 'product_id': self.mother.id, 'lot_id': lot.id,
            'wastage_qty': 10.0, 'wastage_mode': mode,
            'output_ids': [Command.create({'product_id': self.coil.id, 'count_qty': 12, 'weight_qty': 990.0})],
        }
        values.update(extra)
        process = self.env['metal.process.order'].create(values)
        process.action_process()
        return process

    def test_wastage_into_the_output_cost(self):
        process = self._cut('cost')
        self.assertFalse(process.scrap_ids)
        self.assertAlmostEqual(process.input_value, 300000.0, places=2)
        self.assertAlmostEqual(process.unit_cost, 300000.0 / 990.0, places=4)
        self.assertAlmostEqual(sum(process.output_ids.move_id.mapped('value')), 300000.0, places=0)

    def test_wastage_scrapped_is_written_off(self):
        process = self._cut('scrap')
        self.assertEqual(len(process.scrap_ids), 1)
        scrap = process.scrap_ids
        self.assertEqual(scrap.state, 'done')
        self.assertAlmostEqual(scrap.scrap_qty, 10.0, places=2)
        self.assertEqual(scrap.lot_id.name, 'COIL-W')
        # 10 kg × 300 leave the stock as a loss, the coils keep the plain 300/kg
        self.assertAlmostEqual(process.scrap_value, 3000.0, places=0)
        self.assertAlmostEqual(process.input_value, 297000.0, places=2)
        self.assertAlmostEqual(process.unit_cost, 300.0, places=4)
        self.assertEqual(self.mother.with_context(warehouse_id=self.wh.id).qty_available, 0.0)

    def test_wastage_kept_as_a_sellable_scrap_product(self):
        process = self._cut('product', wastage_product_id=self.scrap_product.id)
        self.assertFalse(process.scrap_ids)
        self.assertEqual(self.scrap_product.with_context(warehouse_id=self.wh.id).qty_available, 10.0)
        # the scrap keeps its own cost (10 × 50), the coils take the rest
        self.assertAlmostEqual(process.scrap_value, 500.0, places=2)
        self.assertAlmostEqual(process.input_value, 300000.0, places=2)
        self.assertAlmostEqual(process.unit_cost, (300000.0 - 500.0) / 990.0, places=4)
        scrap_move = process.move_ids.filtered(lambda m: m.product_id == self.scrap_product)
        self.assertAlmostEqual(scrap_move.value, 500.0, places=0)
        self.assertAlmostEqual(sum(process.move_ids.filtered(lambda m: m._is_in()).mapped('value')), 300000.0, places=0)

    def test_scrap_product_is_required_for_that_mode(self):
        lot = self._add_stock(self.mother, 1000.0, self.stock, count=1, lot_name='COIL-X')
        process = self.env['metal.process.order'].create({
            'warehouse_id': self.wh.id, 'product_id': self.mother.id, 'lot_id': lot.id,
            'wastage_qty': 10.0, 'wastage_mode': 'product', 'wastage_product_id': False,
            'output_ids': [Command.create({'product_id': self.coil.id, 'count_qty': 12, 'weight_qty': 990.0})],
        })
        with self.assertRaises(UserError):
            process.action_process()

    def test_default_comes_from_the_settings(self):
        self.company.mt_wastage_mode = 'scrap'
        process = self.env['metal.process.order'].create({
            'warehouse_id': self.wh.id, 'product_id': self.mother.id})
        self.assertEqual(process.wastage_mode, 'scrap')
