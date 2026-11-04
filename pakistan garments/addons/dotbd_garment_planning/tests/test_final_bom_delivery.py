from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestFinalBomDelivery(GarmentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.final_bom = cls.plan.final_bom_ids
        cls.final_bom.action_generate_bom()

    def _release(self):
        self.final_bom.action_submit()
        self.final_bom.action_approve()
        self.final_bom.action_release()

    def test_variant_specific_lines(self):
        bom = self.final_bom.bom_id
        self.assertEqual(bom.garment_bom_role, 'final')
        self.assertEqual(bom.garment_plan_id, self.plan)
        fabric_lines = bom.bom_line_ids.filtered(lambda l: l.product_id in (self.dyed_black | self.dyed_white))
        self.assertEqual(len(fabric_lines), 6, "one dyed fabric line per colour x size")
        black_m = self.polo_variant(self.black, self.size_m)
        white_l = self.polo_variant(self.white, self.size_l)
        lines_bm = bom.bom_line_ids.filtered(lambda l: not l._skip_bom_line(black_m))
        fabric_bm = lines_bm.filtered(lambda l: l.product_id in (self.dyed_black | self.dyed_white))
        self.assertEqual(fabric_bm.product_id, self.dyed_black)
        self.assertEqual(bom.product_qty, 12, "the garment BOM is written per dozen")
        self.assertAlmostEqual(fabric_bm.product_qty, 0.38 * 12, 2)
        self.assertEqual(lines_bm.filtered(lambda l: l.product_id == self.button).product_qty, 36)
        size_labels = self.size_label_s | self.size_label_m | self.size_label_l
        self.assertEqual(lines_bm.product_id & size_labels, self.size_label_m)
        lines_wl = bom.bom_line_ids.filtered(lambda l: not l._skip_bom_line(white_l))
        self.assertEqual(lines_wl.product_id & size_labels, self.size_label_l)
        self.assertEqual(lines_wl.filtered(lambda l: l.product_id in (self.dyed_black | self.dyed_white)).product_id, self.dyed_white)
        cartons = bom.bom_line_ids.filtered(lambda l: l.product_id == self.carton)
        self.assertTrue(cartons.garment_order_level, "cartons are rounded per order; on the BOM for costing only")
        self.assertAlmostEqual(cartons.product_qty, 50 / 1000 * 12, 2, msg="the order's 50 cartons per dozen")
        self.assertEqual(len(bom.operation_ids), 4)

    def test_order_level_cartons(self):
        extra = self.final_bom.order_extra_ids
        self.assertEqual(extra.component_id, self.carton)
        self.assertEqual(extra.product_qty, 50, "ceil(1000 / 20)")

    def test_regenerate_bom_replaces_lines(self):
        bom = self.final_bom.bom_id
        count = len(bom.bom_line_ids)
        self.final_bom.action_generate_bom()
        self.assertEqual(self.final_bom.bom_id, bom)
        self.assertEqual(len(bom.bom_line_ids), count)

    def test_release_confirms_mos_with_final_bom(self):
        with self.assertRaises(UserError):
            self.final_bom.action_release()   # not approved
        self._release()
        self.assertEqual(self.final_bom.state, 'released')
        productions = self.plan.production_ids
        self.assertEqual(set(productions.mapped('state')), {'confirmed'})
        self.assertEqual(productions.bom_id, self.final_bom.bom_id)
        self.assertEqual(set(productions.mapped('project_id')), {self.plan.project_id}, "release keeps the order project")
        black_m = productions.filtered(lambda p: p.product_id == self.polo_variant(self.black, self.size_m))
        buttons = black_m.move_raw_ids.filtered(lambda m: m.product_id == self.button)
        self.assertEqual(buttons.product_uom_qty, 600)
        fabric = black_m.move_raw_ids.filtered(lambda m: m.product_id == self.dyed_black)
        self.assertAlmostEqual(fabric.product_uom_qty, 76.0, places=2)
        cartons = productions.move_raw_ids.filtered(lambda m: m.product_id == self.carton)
        self.assertEqual(sum(cartons.mapped('product_uom_qty')), 50)
        self.assertTrue(all(q == int(q) for q in cartons.mapped('product_uom_qty')))
        self.assertTrue(black_m.workorder_ids)
        self.assertEqual(self.plan.bom_status, 'done')
        self.assertEqual(self.plan.mo_status, 'none', "confirmed, not started")
        self.assertEqual(self.plan.current_stage, 'cutting', "after release the next step is cutting")

    def test_cutting_post_updates_mo_and_scraps_rejects(self):
        self._release()
        cutting = self.plan.cutting_plan_ids
        cutting.action_approve()
        black_m_line = cutting.line_ids.filtered(
            lambda l: l.colour_value_id == self.black and l.size_value_id == self.size_m)
        black_m_line.write({'actual_cut_qty': 204, 'rejected_qty': 4})
        self.env['stock.quant']._update_available_quantity(self.dyed_black, self.stock_location, 100.0)
        cutting.action_post_to_production()
        self.assertTrue(black_m_line.posted)
        production = black_m_line.plan_line_id.production_id
        fabric_move = production.move_raw_ids.filtered(lambda m: m.product_id == self.dyed_black)
        self.assertAlmostEqual(fabric_move.quantity, 200 * 0.38, places=2)
        self.assertTrue(fabric_move.picked)
        scrap = black_m_line.scrap_ids
        self.assertEqual(scrap.production_id, production)
        self.assertAlmostEqual(scrap.scrap_qty, 4 * 0.38, places=4)
        self.assertEqual(scrap.state, 'done')
        with self.assertRaises(UserError):
            black_m_line.actual_cut_qty = 210

    def test_cost_structure(self):
        dyeing = self.plan.dyeing_plan_ids
        dyeing.dye_mill_id = self.dye_mill
        dyeing.action_generate_boms()
        self.plan.fabric_plan_ids.is_subcontracted = False   # these costs are of in-house knitting
        self.plan.fabric_plan_ids.action_generate_fabric_bom()
        self.final_bom.action_compute_cost()
        rows = self.final_bom.cost_line_ids
        self.assertEqual(rows[0].level, 0)
        self.assertTrue(rows.filtered(lambda r: r.level == 2), "multi-level: grey fabric under dyed fabric")
        grey_row = rows.filtered(lambda r: r.product_id == self.grey and r.is_header)
        self.assertAlmostEqual(grey_row.qty, 0.35 / 0.92, places=3, msg="no unit rounding inside the cost explosion")
        cotton_row = rows.filtered(lambda r: r.product_id == self.cotton)
        self.assertAlmostEqual(cotton_row.qty, 0.35 / 0.92 * 0.95 / 0.97, places=3)
        self.assertTrue(rows.filtered(lambda r: r.cost_type == 'subcontract'), "dyeing charge from the dye-mill BOM")
        self.assertGreater(self.final_bom.material_cost, 0)
        self.final_bom.other_cost_per_dozen = 12.0
        self.assertAlmostEqual(self.final_bom.other_cost, 1.0)
        self.assertAlmostEqual(
            self.final_bom.final_cost,
            self.final_bom.material_cost + self.final_bom.subcontract_cost + self.final_bom.manufacturing_cost + 1.0)

    def test_cost_uses_this_orders_purchase_prices(self):
        """Client, 22 October: yarn, knitting, dyeing and embroidery bought for the order were not in the cost
        when the products themselves had no cost or vendor price."""
        self.cotton.standard_price = 0.0
        self.dyed_black.seller_ids.write({'price': 0.0})
        def purchase(partner, product, qty, price, stage):
            order = self.env['purchase.order'].create({
                'partner_id': partner.id, 'garment_plan_id': self.plan.id, 'garment_stage': stage,
                'order_line': [Command.create({'product_id': product.id, 'product_qty': qty, 'price_unit': price})]})
            order.button_confirm()
            return order
        purchase(self.yarn_vendor, self.cotton, 400.0, 4.0, 'yarn')
        purchase(self.dye_mill, self.dyed_black, 200.0, 1.5, 'dyeing')
        embroidery = self.env['product.product'].create({'name': 'Chest logo embroidery', 'type': 'service'})
        purchase(self.dye_mill, embroidery, 1.0, 120.0, 'other')
        dyeing = self.plan.dyeing_plan_ids
        dyeing.dye_mill_id = self.dye_mill
        dyeing.action_generate_boms()
        self.plan.fabric_plan_ids.is_subcontracted = False   # these costs are of in-house knitting
        self.plan.fabric_plan_ids.action_generate_fabric_bom()
        self.final_bom.action_compute_cost()
        rows = self.final_bom.cost_line_ids
        cotton = rows.filtered(lambda r: r.product_id == self.cotton)[:1]
        self.assertAlmostEqual(cotton.unit_cost, 4.0, 2, msg="the yarn price of this order's purchase")
        self.assertEqual(cotton.price_source, "This order's purchase")
        dye = rows.filtered(lambda r: r.cost_type == 'subcontract' and r.product_id == self.dyed_black)[:1]
        self.assertAlmostEqual(dye.unit_cost, 1.5, 2, msg="the dyeing price of this order's dye-mill order")
        emb = rows.filtered(lambda r: 'Embroidery / printing' in (r.name or ''))
        pieces = sum(self.plan.line_ids.mapped('qty_pcs'))
        self.assertAlmostEqual(emb.total, 120.0 / pieces, 4, msg="embroidery of the order, per piece")
        self.assertGreater(self.final_bom.subcontract_cost, 0)
        operations = rows.filtered(lambda r: r.cost_type == 'manufacturing')
        if operations.filtered(lambda r: not r.qty):
            self.assertEqual(operations.filtered(lambda r: not r.qty)[:1].price_source, "No minutes on the operation")
        self.final_bom.minutes_sewing = 12.0                     # SMV of one garment
        sewing_op = self.final_bom.bom_id.operation_ids.filtered(lambda o: o.workcenter_id.name == 'Sewing')
        self.assertAlmostEqual(sewing_op.with_context(quantity=12.0).time_total, 144.0, 2,
                               msg="Odoo times a dozen of the BOM at 12 minutes each")
        self.final_bom.action_compute_cost()
        sewing = self.final_bom.cost_line_ids.filtered(lambda r: r.name == 'Operation: Sewing')
        if sewing:
            rate = self.env.ref('dotbd_garment_planning.workcenter_sewing').costs_hour
            self.assertAlmostEqual(sewing.qty, 12.0 / 60.0, 4, msg="12 minutes per piece, not per dozen")
            self.assertAlmostEqual(sewing.total, 12.0 / 60.0 * rate, 4)
        self.final_bom.action_generate_bom()
        self.assertEqual(self.final_bom.minutes_sewing, 12.0, "Generate BOM keeps the minutes")
        line = self.final_bom.bom_line_ids[:1]
        self.assertAlmostEqual(line.garment_qty_per_piece, line.product_qty / self.final_bom.bom_id.product_qty, 6,
                               msg="the BOM is per dozen; Per Piece is one garment")

    def test_odoo_bom_and_mo_overview_match_the_garment_cost(self):
        """Client, 23 October: Odoo's BOM overview of the production order must show the garment cost:
        labour per piece (not per dozen), the order-level accessories, and fabric valued at its cost."""
        dyeing = self.plan.dyeing_plan_ids
        dyeing.dye_mill_id = self.dye_mill
        dyeing.action_generate_boms()
        self.plan.fabric_plan_ids.is_subcontracted = False   # these costs are of in-house knitting
        self.plan.fabric_plan_ids.action_generate_fabric_bom()
        for xmlid, rate in (('cutting', 4.0), ('sewing', 3.5), ('quality', 3.0), ('packing', 2.5)):
            self.env.ref('dotbd_garment_planning.workcenter_%s' % xmlid).costs_hour = rate
        self.final_bom.write({'minutes_cutting': 2.0, 'minutes_sewing': 12.0,
                              'minutes_quality': 1.0, 'minutes_packing': 1.5})
        self.final_bom.action_compute_cost()
        fb = self.final_bom
        garment_cost = sum(fb.cost_line_ids.mapped('total'))   # unrounded; the subtotals show cents
        self.assertGreater(fb.manufacturing_cost, 0)
        variant = fb._garment_plan_lines().product_id[:1]
        data = self.env['report.mrp.report_bom_structure']._get_report_data(fb.bom_id.id, 12, variant.id)
        self.assertAlmostEqual(data['lines']['operations_cost'] / 12, fb.manufacturing_cost, 2,
                               msg="Odoo's labour for a dozen is the garment labour x 12")
        self.assertAlmostEqual(data['lines']['bom_cost'] / 12, garment_cost, 2,
                               msg="Odoo's BOM overview cost per piece is the garment cost")

        self._release()
        production = self.plan.production_ids.filtered(lambda p: p.product_id == variant)
        cartons = production.move_raw_ids.filtered(lambda m: m.product_id == self.carton)
        self.assertEqual(len(cartons), 1, "the order-level line is not consumed twice")
        self.assertTrue(cartons.bom_line_id.garment_order_level, "the carton move stays on its BOM line")
        self.assertEqual(cartons.product_uom_qty, int(cartons.product_uom_qty), "whole cartons")
        workorder = production.workorder_ids.filtered(lambda w: w.workcenter_id.name == 'Sewing')
        self.assertAlmostEqual(workorder.duration_expected, 12.0 * production.product_qty, 1,
                               msg="the work order expects 12 minutes for every piece")
        materials = self.env.ref('dotbd_garment_planning.product_category_dyed_fabric')
        self.assertEqual(materials.property_cost_method, 'average',
                         "dyed fabric is valued at its yarn, knitting and dyeing cost, not a standard price of 0")

    def test_update_odoo_costs_gives_odoo_the_garment_prices(self):
        """Client, 23 October: yarn without a product cost, a dye mill without a vendor price and embroidery
        were in the garment cost but not in Odoo's BOM overview; Update Odoo Costs fills only what is missing."""
        self.cotton.standard_price = 0.0
        self.dyed_black.seller_ids.unlink()
        self.dyed_white.seller_ids.unlink()
        embroidery = self.env['product.product'].create({'name': 'Chest logo', 'type': 'service'})
        def purchase(partner, product, qty, price, stage):
            order = self.env['purchase.order'].create({
                'partner_id': partner.id, 'garment_plan_id': self.plan.id, 'garment_stage': stage,
                'order_line': [Command.create({'product_id': product.id, 'product_qty': qty, 'price_unit': price})]})
            order.button_confirm()
        purchase(self.yarn_vendor, self.cotton, 400.0, 4.0, 'yarn')
        dyeing = self.plan.dyeing_plan_ids
        dyeing.dye_mill_id = self.dye_mill
        dyeing.action_generate_boms()
        self.plan.fabric_plan_ids.is_subcontracted = False   # these costs are of in-house knitting
        self.plan.fabric_plan_ids.action_generate_fabric_bom()
        purchase(self.dye_mill, self.dyed_black, 200.0, 1.5, 'dyeing')
        pieces = sum(self.plan.line_ids.mapped('qty_pcs'))
        purchase(self.dye_mill, embroidery, pieces, 0.2, 'other')
        self.env['stock.quant']._update_available_quantity(self.dyed_black, self.stock_location, 30.0)
        self.assertFalse(self.dyed_black.standard_price, "dyed fabric in stock at 0")
        button_cost = self.button.standard_price

        self.final_bom.action_update_odoo_costs()
        fb = self.final_bom
        self.assertAlmostEqual(self.cotton.standard_price, 4.0, 2, msg="the yarn takes this order's price")
        seller = self.dyed_black._select_seller(partner_id=self.dye_mill, quantity=1.0)
        self.assertAlmostEqual(seller.price, 1.5, 2, msg="the dye mill gets this order's dyeing price")
        self.assertGreater(self.dyed_black.standard_price, 1.5, "dyed fabric: yarn + knitting + dyeing")
        self.assertAlmostEqual(self.dyed_black.total_value, 30.0 * self.dyed_black.standard_price, 2,
                               msg="the fabric in stock is valued at the new cost")
        self.assertEqual(self.button.standard_price, button_cost, "a cost already in Odoo is not changed")
        service_line = fb.bom_id.bom_line_ids.filtered(lambda l: l.product_id == embroidery)
        self.assertTrue(service_line.garment_order_level)
        self.assertAlmostEqual(service_line.product_qty, 12.0, 2, msg="every piece is embroidered")
        self.assertAlmostEqual(embroidery.standard_price, 0.2, 4)
        self.assertIn("Odoo costs updated", fb.message_ids[:1].body)

        variant = fb._garment_plan_lines().product_id[:1]
        fb_rows = fb.cost_line_ids
        data = self.env['report.mrp.report_bom_structure']._get_report_data(fb.bom_id.id, 12, variant.id)
        garment_cost = sum(fb.cost_line_ids.mapped('total'))   # unrounded; the subtotals show cents
        self.assertAlmostEqual(data['lines']['bom_cost'] / 12, garment_cost, 2,
                               msg="Odoo's BOM overview shows the garment cost, embroidery included")
        self.assertTrue(fb_rows.filtered(lambda r: 'Embroidery / printing' in (r.name or '')))

        self._release()
        production = self.plan.production_ids.filtered(lambda p: p.product_id == variant)
        self.assertNotIn(embroidery, production.move_raw_ids.product_id, "a service is not consumed")

    # ------------------------------------------------------------------
    # DEL-01/02
    # ------------------------------------------------------------------
    def _produce(self, production, qty):
        for move in production.move_raw_ids:
            self.env['stock.quant']._update_available_quantity(move.product_id, move.location_id, move.product_uom_qty)
        production.action_assign()
        production.qty_producing = qty
        production._set_qty_producing()
        for move in production.move_raw_ids:
            move.picked = True
        production.with_context(skip_backorder=True, skip_consumption=True).button_mark_done()

    def test_delivery_guard(self):
        self._release()
        black_s = self.plan.production_ids.filtered(lambda p: p.product_id == self.polo_variant(self.black, self.size_s))
        self._produce(black_s, 60)
        self.assertEqual(black_s.state, 'done')
        self.assertEqual(black_s.qty_produced, 60)
        self.assertEqual(self.plan.current_stage, 'production', "stages before production were skipped, production not finished")

        delivery = self.order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state != 'done')
        move = delivery.move_ids.filtered(lambda m: m.product_id == self.polo_variant(self.black, self.size_s))
        self.env['stock.quant']._update_available_quantity(move.product_id, delivery.location_id, 100.0)
        other_moves = delivery.move_ids - move
        other_moves.quantity = 0
        move.quantity = 80
        move.picked = True
        clerk = self.create_user('stock_clerk', 'stock.group_stock_user', 'sales_team.group_sale_salesman')
        with self.assertRaisesRegex(UserError, "only 60.0 produced"):
            delivery.with_user(clerk).button_validate()

        move.quantity = 60
        delivery.with_user(clerk)._garment_check_delivery_against_production()   # within produced: allowed

        move.quantity = 80
        override = self.create_user(
            'delivery_override', 'dotbd_garment_planning.group_garment_delivery_override', 'sales_team.group_sale_salesman')
        result = delivery.with_user(override).button_validate()   # no UserError; may open the backorder wizard
        self.assertTrue(result)
        delivery.with_context(cancel_backorder=False)._action_done()
        self.assertEqual(self.plan.delivery_status, 'progress')
        self.assertEqual(self.plan.current_stage, 'production', "a partial delivery does not hide unfinished production")

    def test_delivery_control_off(self):
        self.company.garment_delivery_control = 'none'
        delivery = self.order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
        delivery.move_ids.quantity = 10
        delivery._garment_check_delivery_against_production()
