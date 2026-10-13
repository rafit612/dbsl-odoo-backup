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
        cls.setup = cls.env['metal.mrp.setup'].create({
            'cost_machine': 400.0, 'cost_labour': 120.0, 'cost_electricity': 80.0, 'install_shop_floor': False})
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
        self.assertEqual(self.env['mrp.workcenter'].search_count([('code', 'in', ('WEIGH', 'SLIT', 'CTL', 'PACK'))]), 4)
        slitting = self.env['mrp.workcenter'].search([('code', '=', 'SLIT')])
        # the seven running costs are there, and their per-hour total is Odoo's own cost per hour
        self.assertEqual(slitting.mt_cost_ids.mapped('name'),
                         ['Labour', 'Machine', 'Electricity', 'Generator', 'Fuel', 'Water', 'Gas'])
        self.assertEqual(slitting.costs_hour, 600.0)
        kinds = self.env['metal.cut.kind'].search([])
        self.assertEqual(len(kinds), 4)
        self.assertEqual(self.kind.step_ids.mapped('name'),
                         ['Weigh the mother coil', 'Slit into coils', 'Weigh the coils and the leftover'])
        self.assertEqual(self.kind.step_ids.workcenter_id.mapped('code'), ['WEIGH', 'SLIT'])
        crate = self.env['metal.cut.kind'].search([('name', '=', 'Pieces → Crate')])
        self.assertEqual(crate.pieces_per_output, 12.0)
        self.assertTrue(self.env['metal.cut.kind'].search([('name', '=', 'Mother Coil → Pieces')]).size_ids)
        self.assertEqual((self.kind.input_form_id, self.kind.output_form_id), (self.uom_mother, self.uom_coil))
        for name in ('Leftover Coil', 'Crate'):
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
        self.assertEqual([w.workcenter_id.code for w in order.workorder_ids], ['WEIGH', 'SLIT', 'WEIGH'])
        self.assertEqual(set(order.workorder_ids.mapped('state')), {'done'})
        self.assertTrue(order.message_ids.filtered(lambda m: 'Cutting recorded' in (m.body or '')))

    def test_the_floor_works_first_and_the_real_weights_come_after(self):
        """Send to Machine, the work order runs half an hour, the weights are corrected, Shop Floor closes it."""
        self._coil()
        order = self._order([(self.alu, self.uom_coil, 20, 1650.0)])
        order.action_mt_cut_confirm()
        self.assertEqual(order.state, 'confirmed')
        self.assertEqual(order.move_raw_ids.move_line_ids.lot_id, self.lot)
        self.assertEqual(order.mt_available_qty, 2000.0)  # its own reservation still counts as free for it
        workorder = order.workorder_ids.filtered(lambda w: w.workcenter_id.code == 'SLIT')
        self.assertEqual(workorder.name, 'Slit into coils')
        workorder.duration = 30.0
        order.mt_output_ids.write({'weight_qty': 1600.0, 'count_qty': 19})
        order.mt_output_ids = [Command.create({'product_id': self.piece.id, 'count_uom_id': self.uom_piece.id,
                                               'count_qty': 10, 'weight_qty': 50.0})]
        order.with_context(skip_backorder=True, skip_consumption=True, skip_redirection=True).button_mark_done()
        self.assertEqual(order.state, 'done')
        self.assertEqual((self._kg(self.alu), self._kg(self.piece)), (2000.0 - 1650.0 + 1600.0, 50.0))
        self.assertEqual(self._counts().get('Coil'), 19.0)
        # half an hour of the slitting line (600 an hour: machine 400, labour 120, electricity 80) joins the cost
        self.assertAlmostEqual(order.mt_time_value, 300.0, places=2)
        self.assertAlmostEqual(order.mt_unit_cost, (1650.0 * 300.0 + 300.0) / 1650.0, places=4)
        for text in ('Machine', 'Labour', 'Electricity', 'Cost per kg'):
            self.assertIn(text, order.mt_cost_breakdown)
        self.assertNotIn('Generator', order.mt_cost_breakdown)  # nothing is charged for it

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

    def test_a_cost_per_kg_and_the_scale_weight(self):
        """Gas counted per kg cut; the coil weight read on the crane scale is kept with the order."""
        self._coil()
        slitting = self.env['mrp.workcenter'].search([('code', '=', 'SLIT')])
        slitting.mt_cost_ids.filtered(lambda c: c.name == 'Gas').write({'basis': 'kg', 'amount': 2.0})
        self.assertEqual(slitting.costs_hour, 600.0)  # a per-kg line does not join the hourly cost
        order = self._order([(self.alu, self.uom_coil, 10, 1000.0)], mt_input_scale_qty=1996.0)
        self.assertEqual(order.mt_scale_difference, -4.0)
        order.action_mt_cut_done()
        self.assertAlmostEqual(order.mt_weight_value, 2000.0, places=2)
        self.assertAlmostEqual(order.mt_unit_cost, (1000.0 * 300.0 + 2000.0) / 1000.0, places=4)
        self.assertIn('Gas (per kg)', order.mt_cost_breakdown)
        self.assertTrue(order.message_ids.filtered(lambda m: '1,996' in (m.body or '') or '1996' in (m.body or '')))

    def test_pieces_go_into_crates_of_twelve_and_every_crate_is_weighed(self):
        crate_kind = self.env['metal.cut.kind'].search([('name', '=', 'Pieces → Crate')])
        crate = self.env.ref('dotbd_metal_trade.uom_crate')
        self.lot = self._add_stock(self.alu, 500.0, self.stock, count=100, lot_name='LC-CUT-1', uom=self.uom_piece)
        order = self.env['mrp.production'].create({
            'mt_is_cutting': True, 'mt_cut_kind_id': crate_kind.id, 'mt_input_product_id': self.alu.id,
            'mt_input_lot_id': self.lot.id, 'mt_input_location_id': self.stock.id,
            # three crates, each with its own weight from the scale
            'mt_output_ids': [Command.create({'product_id': self.alu.id, 'count_uom_id': crate.id, 'count_qty': 1,
                                              'weight_qty': kg}) for kg in (60.5, 59.8, 60.1)]})
        self.assertEqual(order.mt_input_form_id, self.uom_piece)
        order.action_mt_cut_done()
        self.assertEqual(order.mt_input_count, 36.0)  # 3 crates x 12 pieces
        self.assertEqual(order.workorder_ids.mapped('name'), ['Pack the crates', 'Weigh the crates'])
        counts = self._counts()
        self.assertEqual((counts.get('Crate'), counts.get('Piece')), (3.0, 64.0))
        self.assertAlmostEqual(self._kg(self.alu), 500.0, places=2)  # the same kilos, now partly in crates

    def test_pieces_are_cut_to_a_standard_size(self):
        pieces = self.env['metal.cut.kind'].search([('name', '=', 'Mother Coil → Pieces')])
        self._coil()
        size = pieces.size_ids[0]
        order = self._order([(self.alu, self.uom_piece, 40, 800.0)])
        order.mt_cut_kind_id = pieces
        order.mt_output_ids.size_id = size
        self.assertEqual(order.mt_output_ids.allowed_size_ids, pieces.size_ids)
        order.action_mt_cut_done()
        self.assertEqual(order.workorder_ids.mapped('name'), ['Weigh the mother coil', 'Cut the pieces'])
        self.assertEqual((order.state, order.mt_output_ids.size_id), ('done', size))

    def _kg_at(self, product, location):
        quants = self.env['stock.quant'].search([('product_id', '=', product.id), ('location_id', '=', location.id)])
        return sum(quants.mapped('quantity'))

    def test_the_outputs_go_to_the_store_that_is_chosen(self):
        """Cut in the factory warehouse; the coils go to the store warehouse, the pieces to a shelf of the factory."""
        self._coil()
        shelf = self.env['stock.location'].create({'name': 'Cut Shelf', 'location_id': self.stock.id})
        order = self._order([(self.alu, self.uom_coil, 10, 800.0), (self.piece, self.uom_piece, 20, 100.0)],
                            mt_output_location_id=self.stock2.id)
        order.mt_output_ids.filtered(lambda o: o.product_id == self.piece).location_dest_id = shelf
        order.action_mt_cut_done()
        self.assertEqual((self._kg_at(self.alu, self.stock2), self._kg_at(self.piece, shelf)), (800.0, 100.0))
        self.assertEqual(self._kg_at(self.alu, self.stock), 2000.0 - 900.0)
        rows = self.env['metal.stock.count.report']._read_group(
            [('product_id', '=', self.alu.id), ('location_id', '=', self.stock2.id),
             ('count_uom_id', '=', self.uom_coil.id)], [], ['count_qty:sum'])
        self.assertEqual(rows[0][0], 10.0)

    def test_cut_for_a_customer_order_of_the_same_warehouse(self):
        self._coil()
        sale = self._sale([(self.piece, 80.0, 16, 340.0)])
        delivery = sale.picking_ids
        self.assertNotEqual(delivery.state, 'assigned')  # nothing to deliver before the cut
        form = Form(self.env['mrp.production'].with_context(default_mt_is_cutting=True),
                    view='dotbd_metal_trade_mrp.view_metal_cutting_order_form')
        form.mt_cut_kind_id = self.env['metal.cut.kind'].search([('name', '=', 'Mother Coil → Pieces')])
        form.mt_input_lot_id = self.lot
        form.mt_sale_order_id = sale
        order = form.save()
        # the customer's line became the output
        self.assertEqual([(o.product_id, o.count_qty, o.weight_qty) for o in order.mt_output_ids],
                         [(self.piece, 16.0, 80.0)])
        order.action_mt_cut_done()
        self.assertEqual(order.mt_delivery_ids, delivery)
        self.assertEqual((delivery.state, delivery.move_ids.move_line_ids.lot_id.name), ('assigned', 'LC-CUT-1'))
        self.assertTrue(sale.message_ids.filtered(lambda m: 'Cut for this order' in (m.body or '')))

    def test_cut_in_the_factory_for_an_order_of_the_store_goes_straight_to_the_customer(self):
        self._coil()
        sale = self._sale([(self.piece, 80.0, 16, 340.0)], warehouse=self.wh2)
        store_delivery = sale.picking_ids
        self.assertEqual(store_delivery.picking_type_id.warehouse_id, self.wh2)
        order = self._order([(self.piece, self.uom_piece, 16, 80.0)], mt_sale_order_id=sale.id)
        order.action_mt_cut_done()
        direct = order.mt_delivery_ids
        self.assertEqual((direct.picking_type_id.warehouse_id, direct.partner_id), (self.wh, sale.partner_shipping_id))
        self.assertEqual((direct.state, direct.move_ids.product_uom_qty, direct.move_ids.sale_line_id),
                         ('assigned', 80.0, sale.order_line))
        self.assertEqual(direct.move_ids.move_line_ids.lot_id.name, 'LC-CUT-1')
        self.assertEqual(store_delivery.state, 'cancel')  # nothing is left to send from the store
        self._validate(direct)
        self.assertEqual(sale.order_line.qty_delivered, 80.0)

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
