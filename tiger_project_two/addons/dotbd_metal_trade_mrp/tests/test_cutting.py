from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from odoo.addons.dotbd_metal_trade.tests.common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestCuttingOnManufacturing(MetalTradeCommon):
    """Coil cutting as a Manufacturing Order: several forms out of one coil, the lot kept, cost by weight."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.setup = cls.env['metal.mrp.setup'].create({'hourly_cost': 600.0, 'install_shop_floor': False})
        cls.setup.action_setup()
        cls.kind = cls.env['metal.cut.kind'].search([('name', '=', 'Mother Coil → Coils')])
        cls.leftover = cls.env['uom.uom'].search([('name', '=', 'Leftover Coil')])
        cls.scrap_product = cls._product('SS Scrap', [], cost=40.0, tracking='none')

    def _order(self, outputs, wastage=0.0, mode='cost', **extra):
        """outputs: (product, form, count, kg)"""
        return self.env['mrp.production'].create({
            'mt_is_cutting': True, 'mt_cut_kind_id': self.kind.id, 'mt_input_product_id': self.alu.id,
            'mt_input_lot_id': self.lot.id, 'mt_input_location_id': self.stock.id,
            'mt_wastage_qty': wastage, 'mt_wastage_mode': mode,
            'mt_output_ids': [Command.create({'product_id': p.id, 'count_uom_id': form.id, 'count_qty': count,
                                              'weight_qty': kg}) for p, form, count, kg in outputs],
            **extra})

    def _coil(self, kg=2000.0):
        self.lot = self._add_stock(self.alu, kg, self.stock, count=1, lot_name='LC-CUT-1', uom=self.uom_mother)
        return self.lot

    def _counts(self, product=None):
        rows = self.env['metal.stock.count.report']._read_group(
            [('product_id', '=', (product or self.alu).id), ('location_id', 'child_of', self.stock.id),
             ('count_uom_id', '!=', False)], ['count_uom_id'], ['count_qty:sum'])
        return {uom.name: count for uom, count in rows if count}

    def _kg(self, product, lot_name='LC-CUT-1'):
        quants = self.env['stock.quant'].search([('product_id', '=', product.id), ('location_id', '=', self.stock.id),
                                                 ('lot_id.name', '=', lot_name)])
        return sum(quants.mapped('quantity'))

    def test_one_click_sets_manufacturing_up_and_twice_changes_nothing(self):
        base = self.env.ref('base.group_user')
        for xmlid in ('mrp.group_mrp_routings', 'mrp.group_mrp_byproducts', 'mrp.group_unlocked_by_default'):
            self.assertIn(self.env.ref(xmlid), base.implied_ids, xmlid)
        self.assertEqual(self.env['mrp.workcenter'].search_count([('code', 'in', ('SLIT', 'CTL', 'PACK'))]), 3)
        self.assertEqual(self.env['mrp.workcenter'].search([('code', '=', 'SLIT')]).costs_hour, 600.0)
        kinds = self.env['metal.cut.kind'].search([])
        self.assertEqual(len(kinds), 4)
        self.assertEqual((self.kind.input_form_id, self.kind.output_form_id), (self.uom_mother, self.uom_coil))
        for name in ('Leftover Coil', 'Length-wise Piece'):
            self.assertTrue(self.env['uom.uom'].search([('name', '=', name)]), name)
        again = self.env['metal.mrp.setup'].create({'install_shop_floor': False})
        again.action_setup()
        self.assertIn('already set up', again.result)
        self.assertEqual(self.env['metal.cut.kind'].search_count([]), 4)

    def test_a_mother_coil_becomes_coils_and_pieces_with_the_lot_and_the_cost_by_weight(self):
        self._coil()
        order = self._order([(self.alu, self.uom_coil, 20, 1650.0), (self.alu, self.uom_piece, 50, 150.0),
                             (self.piece, self.uom_piece, 3, 80.0)], wastage=20.0)
        self.assertEqual((order.mt_output_qty, order.mt_consumed_qty, order.mt_available_qty), (1880.0, 1900.0, 2000.0))
        order.action_mt_cut_done()
        self.assertEqual(order.state, 'done')
        self.assertFalse(order.bom_id)
        # the coil lost what was cut and got its coils and pieces back, all in the same lot
        self.assertEqual(self._kg(self.alu), 2000.0 - 1900.0 + 1800.0)
        self.assertEqual(self._kg(self.piece), 80.0)
        self.assertEqual(self.env['stock.lot'].search([('name', '=', 'LC-CUT-1'), ('product_id', '=', self.piece.id)]).name,
                         'LC-CUT-1')
        counts = self._counts()
        self.assertEqual((counts.get('Coil'), counts.get('Piece')), (20.0, 50.0))
        self.assertEqual((counts.get('Mother Coil'), counts.get('Leftover Coil')), (None, 1.0))
        self.assertEqual(self._counts(self.piece), {'Piece': 3.0})
        # 1900 kg x 300 over the 1880 good kg: the wastage raises the cost, nothing is lost
        consumed = order.move_raw_ids
        self.assertAlmostEqual(abs(consumed.value), 570000.0, places=2)
        self.assertAlmostEqual(order.mt_unit_cost, 570000.0 / 1880.0, places=4)
        self.assertAlmostEqual(sum(order.move_finished_ids.mapped('value')), 570000.0, places=1)
        self.assertEqual(order.workorder_ids.workcenter_id.code, 'SLIT')
        self.assertEqual(order.workorder_ids.state, 'done')
        self.assertTrue(order.message_ids.filtered(lambda m: 'Cutting recorded' in (m.body or '')))

    def test_the_floor_works_first_and_the_real_weights_come_after(self):
        """Send to Machine, the work order runs half an hour, the weights are corrected, Shop Floor closes it."""
        self._coil()
        order = self._order([(self.alu, self.uom_coil, 20, 1650.0)])
        order.action_mt_cut_confirm()
        self.assertEqual(order.state, 'confirmed')
        self.assertEqual(order.move_raw_ids.move_line_ids.lot_id, self.lot)
        self.assertEqual(order.mt_available_qty, 2000.0)  # its own reservation still counts as free for it
        workorder = order.workorder_ids
        self.assertEqual((workorder.workcenter_id.code, workorder.name), ('SLIT', 'Mother Coil → Coils'))
        workorder.duration = 30.0
        order.mt_output_ids.write({'weight_qty': 1600.0, 'count_qty': 19})
        order.mt_output_ids = [Command.create({'product_id': self.piece.id, 'count_uom_id': self.uom_piece.id,
                                               'count_qty': 10, 'weight_qty': 50.0})]
        order.with_context(skip_backorder=True, skip_consumption=True, skip_redirection=True).button_mark_done()
        self.assertEqual(order.state, 'done')
        self.assertEqual((self._kg(self.alu), self._kg(self.piece)), (2000.0 - 1650.0 + 1600.0, 50.0))
        self.assertEqual(self._counts().get('Coil'), 19.0)
        # half an hour at 600 an hour joins the cost of the coil
        self.assertAlmostEqual(order.mt_time_value, 300.0, places=2)
        self.assertAlmostEqual(order.mt_unit_cost, (1650.0 * 300.0 + 300.0) / 1650.0, places=4)

    def test_wastage_scrapped_or_kept_as_a_scrap_product(self):
        self._coil()
        scrapped = self._order([(self.alu, self.uom_coil, 10, 800.0)], wastage=15.0, mode='scrap')
        scrapped.action_mt_cut_done()
        self.assertAlmostEqual(scrapped.mt_unit_cost, 300.0, places=4)  # the good kilos keep the plain cost
        self.assertAlmostEqual(scrapped.mt_scrap_value, 15.0 * 300.0, places=2)
        self.assertEqual(self._kg(self.alu), 2000.0 - 15.0)
        kept = self._order([(self.alu, self.uom_coil, 5, 400.0)], wastage=10.0, mode='product',
                           mt_wastage_product_id=self.scrap_product.id)
        kept.action_mt_cut_done()
        scrap_quant = self.env['stock.quant'].search([('product_id', '=', self.scrap_product.id),
                                                      ('location_id', '=', self.stock.id)])
        self.assertEqual(sum(scrap_quant.mapped('quantity')), 10.0)
        self.assertAlmostEqual(kept.mt_scrap_value, 400.0, places=2)
        self.assertAlmostEqual(kept.mt_unit_cost, (410.0 * 300.0 - 400.0) / 400.0, places=4)

    def test_the_rest_of_the_coil_becomes_a_leftover_coil(self):
        self._coil()  # the product does not list a leftover form: the Leftover Coil form is offered anyway
        order = self._order([(self.alu, self.uom_coil, 10, 825.0)])
        self.assertEqual(order.mt_leftover_form_id, self.leftover)
        order.action_mt_cut_done()
        counts = self._counts()
        self.assertEqual((counts.get('Mother Coil'), counts.get('Leftover Coil'), counts.get('Coil')), (None, 1.0, 10.0))

    def test_the_whole_coil_is_cut_and_what_is_missing_is_wastage(self):
        self._coil(1000.0)
        order = self._order([(self.alu, self.uom_coil, 12, 990.0)], mt_finish_input=True)
        order.action_mt_cut_done()
        self.assertEqual((order.mt_wastage_qty, order.mt_input_count), (10.0, 1.0))
        self.assertEqual(self._kg(self.alu), 990.0)
        self.assertEqual(self._counts(), {'Coil': 12.0})

    def test_the_form_is_filled_like_a_user_does(self):
        """Kind of cut, then the lot: the product, the forms and the store come by themselves."""
        self._coil()
        form = Form(self.env['mrp.production'].with_context(default_mt_is_cutting=True),
                    view='dotbd_metal_trade_mrp.view_metal_cutting_order_form')
        form.mt_cut_kind_id = self.kind
        form.mt_input_lot_id = self.lot
        self.assertEqual((form.mt_input_product_id, form.mt_input_form_id, form.mt_available_qty),
                         (self.alu, self.uom_mother, 2000.0))
        with form.mt_output_ids.new() as line:
            self.assertEqual((line.product_id, line.count_uom_id), (self.alu, self.uom_coil))
            line.count_qty = 4
            self.assertEqual(line.weight_qty, 4 * 82.5)  # offered from the form's usual weight
            line.weight_qty = 333.0
        order = form.save()
        self.assertTrue(order.mt_is_cutting)
        self.assertEqual((order.state, order.product_id, order.mt_remaining_qty), ('draft', self.alu, 2000.0 - 333.0))
        order.action_mt_cut_done()
        self.assertEqual((order.state, self._counts().get('Coil')), ('done', 4.0))

    def test_a_cut_needs_a_lot_outputs_and_enough_stock(self):
        self._coil(500.0)
        with self.assertRaises(UserError):
            self._order([]).action_mt_cut_done()
        with self.assertRaisesRegex(UserError, 'Not enough free stock'):
            self._order([(self.alu, self.uom_coil, 10, 800.0)]).action_mt_cut_done()
        order = self._order([(self.alu, self.uom_coil, 2, 100.0)])
        order.mt_input_lot_id = False
        with self.assertRaisesRegex(UserError, 'lot of the input coil'):
            order.action_mt_cut_done()
