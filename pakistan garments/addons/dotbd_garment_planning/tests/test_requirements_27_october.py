import base64
import io

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import GarmentCommon
from ..models.garment_plan import CURRENT_STAGES


@tagged('post_install', '-at_install')
class TestRequirements27October(GarmentCommon):
    """Client document *Garment System Enhancement Requirements*, 27 October."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.final_bom = cls.plan.final_bom_ids
        cls.final_bom.action_generate_bom()

    def _attachment(self, action):
        attachment = self.env['ir.attachment'].browse(int(action['url'].split('/')[-1].split('?')[0]))
        import openpyxl  # noqa: PLC0415
        return openpyxl.load_workbook(io.BytesIO(base64.b64decode(attachment.datas)))

    def _release_and_produce(self, plan, quantities):
        """Release the final BOM of `plan` and produce `quantities` {variant: pieces}."""
        final = plan.final_bom_ids
        final.action_generate_bom()
        final.action_submit()
        final.action_approve()
        final.action_release()
        for variant, qty in quantities.items():
            production = plan.production_ids.filtered(lambda p: p.product_id == variant)
            for move in production.move_raw_ids:
                self.env['stock.quant']._update_available_quantity(move.product_id, move.location_id, move.product_uom_qty)
            production.action_assign()
            production.qty_producing = qty
            production._set_qty_producing()
            production.move_raw_ids.picked = True
            production.with_context(skip_backorder=True, skip_consumption=True).button_mark_done()

    # 1. Export Reference is PO #
    def test_export_reference_is_po_number(self):
        self.assertEqual(self.env['sale.order']._fields['export_reference'].string, 'PO #')
        self.order.export_reference = 'NAU-7781'
        packing = self.env['garment.packing.plan'].create({'plan_id': self.plan.id})
        self.assertEqual(packing.export_reference, 'NAU-7781', "the value stays, only the label changed")
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_garment_planning.action_report_garment_packing_list', packing.ids)[0].decode()
        self.assertIn('PO #', html)
        self.assertNotIn('Export Reference', html)

    # 2 and 3. Packing comes before delivery
    def test_packing_comes_before_delivery(self):
        keys = [key for key, _label in CURRENT_STAGES]
        self.assertLess(keys.index('packing'), keys.index('delivery'))
        arch = self.env.ref('dotbd_garment_planning.garment_plan_view_form').arch
        order = [arch.index('name="%s"' % f) for f in (
            'tna_status', 'yarn_status', 'fabric_status', 'dyeing_status', 'cutting_status', 'embroidery_status',
            'bom_status', 'mo_status', 'fg_status', 'packing_status', 'delivery_status')]
        self.assertEqual(order, sorted(order), "the stage badges in the client's order")

    # 4. Per dozen, pieces and dozens only
    def test_bom_is_written_per_dozen(self):
        bom = self.final_bom.bom_id
        self.assertEqual(bom.product_qty, 12)
        buttons = bom.bom_line_ids.filtered(lambda l: l.product_id == self.button)
        self.assertEqual(buttons.product_qty, 36, "3 buttons a piece, 36 a dozen")
        self.assertAlmostEqual(buttons.garment_qty_per_piece, 3.0)
        self.assertAlmostEqual(buttons.garment_qty_per_dozen, 36.0)
        black_m = self.polo_variant(self.black, self.size_m)
        fabric = bom.bom_line_ids.filtered(lambda l: l.product_id == self.dyed_black and not l._skip_bom_line(black_m))
        self.assertAlmostEqual(fabric.garment_qty_per_dozen, fabric.garment_qty_per_piece * 12, 4)
        self.final_bom.minutes_sewing = 12.0
        sewing = bom.operation_ids.filtered(lambda o: o.workcenter_id.name == 'Sewing')
        self.assertAlmostEqual(sewing.with_context(quantity=12.0).time_total, 144.0, 2,
                               msg="12 minutes a piece is 144 minutes a dozen")
        self.assertAlmostEqual(sewing.with_context(quantity=100.0).time_total, 1200.0, 2,
                               msg="100 pieces are timed as 100 pieces, not as 9 whole dozens")

    def test_garments_are_ordered_in_pieces_or_dozens(self):
        line = self.order.order_line[0]
        dozen = self.env.ref('uom.product_uom_dozen')
        self.assertEqual(line.allowed_uom_ids, self.uom_unit | dozen)
        with self.assertRaises(ValidationError):
            line.product_uom_id = self.uom_kg

    # 5. Remarks on the inspections
    def test_quality_inspection_remarks(self):
        self.assertEqual(self.env['quality.check']._fields['additional_note'].string, 'Remarks')
        point = self.env['quality.point'].search([], limit=1)
        check = self.env['quality.check'].create({
            'point_id': point.id, 'team_id': point.team_id.id, 'product_id': self.polo_variant(self.black, self.size_s).id,
            'additional_note': 'Loose thread on the left sleeve'})
        list_arch = self.env.ref('dotbd_garment_planning.quality_check_view_list_garment').arch
        self.assertIn('additional_note', list_arch)
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_garment_planning.action_report_garment_quality_inspection', check.ids)[0].decode()
        self.assertIn('Loose thread on the left sleeve', html)

    # 6. One colour per carton, within the carton's pieces
    def test_ratio_cartons_hold_one_colour_each(self):
        carton_type = self.env['garment.carton.type'].create({'name': 'CTN 24', 'max_pieces': 24})
        packing = self.env['garment.packing.plan'].create({
            'plan_id': self.plan.id, 'carton_type_id': carton_type.id, 'packing_method': 'ratio'})
        self.assertEqual(packing.ratio_mix, 'colour')
        packing.action_load_ratio_lines()
        ratio = {self.size_s: 4, self.size_m: 12, self.size_l: 8}
        for row in packing.ratio_line_ids:
            row.qty_pieces = ratio[row.size_value_id]
        self.assertEqual(packing.ratio_pieces, 24, "each colour fills one 24-piece carton")
        packing.action_generate_cartons()
        ratio_cartons = packing.carton_ids.filtered('from_ratio')
        self.assertEqual(len(ratio_cartons), 32, "16 Black and 16 White cartons")
        self.assertTrue(all(c.qty_pieces == 24 for c in ratio_cartons))
        self.assertTrue(all(len(c.line_ids.colour_value_id) == 1 for c in ratio_cartons), "one colour per carton")
        first = ratio_cartons.sorted('carton_no')[0]
        first.line_ids[0].qty_pieces = 3
        packing.action_apply_ratio()
        self.assertEqual(first.qty_pieces, 23, "a carton changed by hand keeps its contents")

        mixed = self.env['garment.packing.plan'].create({
            'plan_id': self.plan.id, 'carton_type_id': carton_type.id, 'packing_method': 'ratio', 'ratio_mix': 'mixed'})
        mixed.action_load_ratio_lines()
        for row in mixed.ratio_line_ids:
            row.qty_pieces = ratio[row.size_value_id]
        with self.assertRaisesRegex(UserError, "holds 24 pieces"):
            mixed.action_generate_cartons()             # 48 pieces cannot go in a 24-piece carton

    # 7. Final BOM in Excel
    def test_final_bom_excel(self):
        book = self._attachment(self.final_bom.action_export_excel())
        self.assertEqual(book.sheetnames, ['Bill of Materials', 'Cost Structure'])
        cells = [str(c.value) for row in book['Bill of Materials'].iter_rows() for c in row if c.value is not None]
        self.assertIn('Per Dozen', cells)
        self.assertTrue(any(v.startswith('=') for v in cells), "per dozen and order quantities are formulas")

    # 8. Total garment quantity on the order
    def test_total_garment_quantity(self):
        self.assertEqual(self.order.garment_qty_pcs, 1000)
        self.assertAlmostEqual(self.order.garment_qty_dozen, 1000 / 12, 2)
        html = self.env['ir.actions.report']._render_qweb_html('sale.action_report_saleorder', self.order.ids)[0].decode()
        self.assertIn('Total Garment Quantity', html)

    # 9. Knitting is subcontracted unless unticked, with a warning
    def test_knitting_is_subcontracted_by_default(self):
        fabric = self.plan.fabric_plan_ids[:1]
        self.assertTrue(self.env['garment.fabric.plan'].new({'plan_id': self.plan.id}).is_subcontracted)
        fabric.is_subcontracted = False
        result = fabric._onchange_is_subcontracted()
        self.assertIn('in house', result['warning']['message'])

    # 10. Bags on the yarn purchase order
    def test_yarn_purchase_line_counts_bags(self):
        self.cotton.bag_capacity = 25.0
        order = self.env['purchase.order'].create({
            'partner_id': self.yarn_vendor.id,
            'order_line': [Command.create({'product_id': self.cotton.id, 'product_qty': 410.0})]})
        line = order.order_line
        self.assertEqual(line.garment_bag_size, 25.0)
        self.assertEqual(line.garment_bags, 17, "410 kg in 25 kg bags: 17 bags, the last one part full")
        line.product_qty = 400.0
        self.assertEqual(line.garment_bags, 16, "follows the quantity")
        html = self.env['ir.actions.report']._render_qweb_html('purchase.action_report_purchase_order', order.ids)[0].decode()
        self.assertIn('th_garment_bags', html)

    # 11 and 12. One value for many bags or rolls
    def test_one_value_for_many_bags_and_rolls(self):
        fabric = self.plan.fabric_plan_ids[:1]
        bags = self.env['garment.yarn.bag'].create([{
            'fabric_plan_id': fabric.id, 'product_id': self.cotton.id, 'bag_no': str(n).zfill(3), 'standard_kg': 25.0,
        } for n in range(1, 6)])
        action = fabric.action_bulk_bags()
        wizard = self.env['garment.bulk.value'].browse(action['res_id'])
        self.assertEqual(wizard.selected_count, 5, "every bag ticked to start")
        wizard.action_clear()
        wizard.line_ids[:2].selected = True
        wizard.value = 24.8
        wizard.action_apply()
        self.assertEqual(bags[:2].mapped('actual_kg'), [24.8, 24.8])
        self.assertEqual(bags[2:].mapped('actual_kg'), [0.0, 0.0, 0.0], "only the selected bags")
        wizard.action_select_all()
        wizard.value = 25.1
        wizard.action_apply()
        self.assertEqual(set(bags.mapped('actual_kg')), {25.1})
        bags[0].actual_kg = 24.5                                     # one bag still on its own
        self.assertEqual(bags[0].actual_kg, 24.5)

        rolls = self.env['garment.fabric.roll'].create([{
            'plan_id': self.plan.id, 'fabric_plan_id': fabric.id, 'stage': 'grey', 'product_id': self.grey.id,
            'roll_no': str(n).zfill(3), 'net_kg': 20.0} for n in range(1, 4)])
        wizard = self.env['garment.bulk.value'].browse(rolls.action_bulk_values()['res_id'])
        wizard.write({'field_name': 'gsm', 'value': 180.0})
        wizard.action_apply()
        self.assertEqual(set(rolls.mapped('gsm')), {180.0})
        with self.assertRaises(UserError):
            wizard.write({'field_name': 'actual_kg'})           # a bag value on rolls
            wizard.action_apply()
        # client voice note, 27 October: inspect many rolls in one go
        wizard.action_clear()
        wizard.line_ids[:2].selected = True
        wizard.action_approve_selected()
        self.assertEqual(rolls[:2].mapped('result'), ['pass', 'pass'])
        self.assertEqual(rolls[2].result, 'pending', "only the selected rolls")
        wizard.action_select_all()
        wizard.action_reject_selected()
        self.assertEqual(set(rolls.mapped('result')), {'fail'})
        bag_wizard = self.env['garment.bulk.value'].browse(fabric.action_bulk_bags()['res_id'])
        with self.assertRaises(UserError):
            bag_wizard.action_approve_selected()                  # bags are not inspected here

    # 13. Ready to pack
    def test_packing_shows_garments_ready(self):
        packing = self.env['garment.packing.plan'].create({'plan_id': self.plan.id})
        self.assertEqual(packing.qty_ready, 0, "nothing produced yet")
        black_s = self.polo_variant(self.black, self.size_s)
        self._release_and_produce(self.plan, {black_s: 60})
        line = self.plan.line_ids.filtered(lambda l: l.product_id == black_s)
        line.invalidate_recordset(['qty_ready'])
        self.assertEqual(line.qty_ready, 60)
        packing.invalidate_recordset(['qty_ready'])
        self.assertEqual(packing.qty_ready, 60)
        packing.carton_type_id = self.env['garment.carton.type'].create({'name': 'CTN 20', 'max_pieces': 20})
        result = packing.action_generate_cartons()
        self.assertEqual(result['params']['type'], 'warning', "packing more than is ready says so")

    # 14. Rejected at final inspection: the order keeps 100, 80 are delivered
    def _single_line_order(self):
        black_s = self.polo_variant(self.black, self.size_s)
        order, plan = self.confirmed_plan(quantities={(self.black, self.size_s): 100})
        plan.action_generate_stage_plans()
        self._release_and_produce(plan, {black_s: 100})
        delivery = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state != 'done')
        return order, plan, black_s, delivery

    def _reject(self, plan, product, qty, decided=True):
        rejection = self.env['garment.rejection'].create({
            'plan_id': plan.id, 'stage': 'finishing', 'product_id': product.id, 'qty': qty, 'reason': 'Final inspection'})
        if decided:
            rejection._garment_take_decision('scrap')
        return rejection

    def test_rejected_garments_are_not_delivered(self):
        order, plan, black_s, delivery = self._single_line_order()
        line = order.order_line
        self._reject(plan, black_s, 20)
        self.assertEqual(line.garment_rejected_qty, 20)
        self.assertEqual(line.garment_deliverable_qty, 80)
        self.assertEqual(delivery.move_ids.product_uom_qty, 80, "the delivery waits for 80, not 100")

        delivery.action_assign()
        delivery.move_ids.quantity = 40
        delivery.move_ids.picked = True
        delivery.with_context(skip_backorder=True).button_validate()
        backorder = delivery.backorder_ids
        self.assertEqual(backorder.move_ids.product_uom_qty, 40, "the second shipment")
        backorder.action_assign()
        backorder.move_ids.quantity = 40
        backorder.move_ids.picked = True
        self.assertIs(backorder.button_validate(), True)
        self.assertFalse(backorder.backorder_ids, "nothing waits for the rejected 20")
        self.assertEqual(line.product_uom_qty, 100, "the order keeps what was ordered")
        self.assertEqual(line.qty_delivered, 80)

    def test_short_delivery_by_rejects_needs_no_backorder(self):
        order, plan, black_s, delivery = self._single_line_order()
        rejection = self._reject(plan, black_s, 20, decided=False)
        rejection.write({'decision': 'scrap', 'state': 'decided'})   # decided, the delivery not yet reduced
        self.assertEqual(delivery.move_ids.product_uom_qty, 100)
        delivery.action_assign()
        delivery.move_ids.quantity = 80
        delivery.move_ids.picked = True
        self.assertIs(delivery.button_validate(), True, "no backorder question for rejected pieces")
        self.assertFalse(delivery.backorder_ids)
        self.assertEqual(order.order_line.qty_delivered, 80)

    # 15. Cutting session: Total Cut and Still to Cut
    def test_cutting_session_totals(self):
        cutting = self.plan.cutting_plan_ids
        cutting.action_approve()
        session = self.env['garment.cutting.session'].browse(cutting.action_new_session()['res_id'])
        line = session.line_ids[0]
        line.write({'actual_cut_qty': 60.0, 'rejected_qty': 2.0})
        self.assertEqual(line.total_cut_qty, 58.0)
        self.assertEqual(line.balance_qty, line.required_qty - 58.0, "Still to Cut = Required - Total Cut")
        session.action_close()
        session2 = self.env['garment.cutting.session'].browse(cutting.action_new_session()['res_id'])
        line2 = session2.line_ids.filtered(lambda l: l.cutting_line_id == line.cutting_line_id)
        line2.actual_cut_qty = 10.0
        self.assertEqual(line2.total_cut_qty, 68.0, "all sessions together")
        cutter = self.create_user('cutter27', 'dotbd_garment_planning.group_garment_user')
        limit = max(line2.required_qty, line2.limit_qty)
        with self.assertRaisesRegex(ValidationError, "Garment Planning Manager"):
            line2.with_user(cutter).actual_cut_qty = limit
        line2.actual_cut_qty = limit                   # a manager may cut more than required

    # 16. Rejected goods report
    def test_rejected_goods_report(self):
        black_s = self.polo_variant(self.black, self.size_s)
        rejections = self._reject(self.plan, black_s, 5) | self._reject(self.plan, black_s, 3, decided=False)
        self.assertTrue(rejections.action_print_report_pdf())
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_garment_planning.action_report_garment_rejection', rejections.ids)[0].decode()
        self.assertIn(rejections[0].name, html)
        book = self._attachment(rejections.action_export_report_excel())
        self.assertEqual(book.sheetnames, ['Rejected Goods', 'Summary'])
        cells = [str(c.value) for row in book['Rejected Goods'].iter_rows() for c in row if c.value is not None]
        self.assertTrue(set(rejections.mapped('name')) <= set(cells))
