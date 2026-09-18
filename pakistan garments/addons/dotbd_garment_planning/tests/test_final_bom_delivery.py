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
        self.assertEqual(bom.product_qty, 100)
        self.assertAlmostEqual(fabric_bm.product_qty, 38.0)
        self.assertEqual(lines_bm.filtered(lambda l: l.product_id == self.button).product_qty, 300)
        size_labels = self.size_label_s | self.size_label_m | self.size_label_l
        self.assertEqual(lines_bm.product_id & size_labels, self.size_label_m)
        lines_wl = bom.bom_line_ids.filtered(lambda l: not l._skip_bom_line(white_l))
        self.assertEqual(lines_wl.product_id & size_labels, self.size_label_l)
        self.assertEqual(lines_wl.filtered(lambda l: l.product_id in (self.dyed_black | self.dyed_white)).product_id, self.dyed_white)
        self.assertNotIn(self.carton, bom.bom_line_ids.product_id, "cartons are rounded per order, not per piece")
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
