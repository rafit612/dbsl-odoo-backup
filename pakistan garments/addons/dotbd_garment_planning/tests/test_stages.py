from datetime import date, datetime, timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestStages(GarmentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.dyeing = cls.plan.dyeing_plan_ids
        cls.fabric = cls.plan.fabric_plan_ids
        cls.cutting = cls.plan.cutting_plan_ids

    # ------------------------------------------------------------------
    # Stage 3 figures feed stage 1 (worked scenario steps 2-4)
    # ------------------------------------------------------------------
    def test_generate_feedback(self):
        self.assertTrue(self.plan.has_stage_plans, "the Generate Stage Plans button hides once plans exist")
        note = self.plan.message_ids.filtered(lambda m: 'Stage plans ready' in (m.body or ''))
        self.assertTrue(note, "the chatter tells the user what was created")
        self.assertIn(self.dyeing.name, note[0].body)
        self.assertEqual(self.plan.yarn_status, 'planning', "draft stage plans are in Planning, not started")

    def _assert_feedback(self, action, title, notification_type='success'):
        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(action['params']['type'], notification_type)
        self.assertIn(title, action['params']['title'])
        self.assertEqual(action['params']['next'], {'type': 'ir.actions.act_window_close'},
                         "reload the record, keep the dialog open")
        return action['params']['message']

    def test_fabric_buttons_give_feedback(self):
        self.env['stock.quant']._update_available_quantity(self.cotton, self.stock_location, 100.0)
        message = self._assert_feedback(self.fabric.action_check_stock(), "Stock checked")
        self.assertIn('Cotton 30/1 Combed', message)
        self.assertIn('315.21', message)   # what the knitting BOM will ask for, not the raw share
        self.fabric.action_submit()
        message = self._assert_feedback(self.fabric.action_approve(), "Approved")
        order = self.fabric.purchase_order_ids
        self.assertIn(order.name, message)
        self.assertFalse(self.fabric.has_yarn_to_order, "Create RFQs hides: approval already ordered the yarn")
        # nothing left to order: an info message, not an error and not a silent no-op
        message = self._assert_feedback(self.fabric.action_create_rfq(), "No RFQs needed", 'info')
        self.assertEqual(len(self.fabric.purchase_order_ids), 1, "nothing left to order")
        self.fabric.is_subcontracted = False            # this test knits in house
        self._assert_feedback(self.fabric.action_generate_fabric_bom(), "Fabric BOM")
        self.assertIn(self.fabric.bom_id.display_name.split(':')[0], self.fabric.action_generate_fabric_bom()['params']['message'])
        self.assertFalse(self.fabric.knitting_started)
        message = self._assert_feedback(self.fabric.action_create_knitting(), "Knitting started")
        self.assertIn(self.fabric.production_id.name, message)
        self.assertTrue(self.fabric.knitting_started, "Generate Fabric BOM and Start Knitting hide once knitting started")

    def test_dyeing_requirement(self):
        self.assertEqual(len(self.dyeing), 1)
        lines = self.dyeing.line_ids
        self.assertEqual(lines.colour_value_id, self.black | self.white)
        black = lines.filtered(lambda l: l.colour_value_id == self.black)
        self.assertEqual(black.dyed_product_id, self.dyed_black)
        self.assertEqual(black.grey_product_id, self.grey)
        self.assertAlmostEqual(black.required_kg, 195.0, places=2)
        self.assertAlmostEqual(black.grey_required_kg, 195.0 / 0.92, places=2)
        self.assertAlmostEqual(self.dyeing.required_kg, 390.0, places=2)
        self.assertAlmostEqual(black.kg_per_dozen * black.qty_dozen, 195.0, places=2)

    def test_yarn_plan_figures(self):
        self.assertEqual(len(self.fabric), 1)
        self.assertEqual(self.fabric.grey_product_id, self.grey)
        self.assertAlmostEqual(self.fabric.fabric_requirement_kg, 423.91, places=2)
        self.assertAlmostEqual(self.fabric.yarn_required_kg, 437.02, places=2)
        cotton = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        spandex = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.spandex)
        self.assertAlmostEqual(cotton.required_kg, 415.17, places=2)
        self.assertEqual(cotton.bags, 17)
        self.assertAlmostEqual(spandex.required_kg, 21.85, places=2)
        self.assertEqual(spandex.bags, 5)
        self.assertEqual(cotton.vendor_id, self.yarn_vendor)

    def test_yield_changes_required_kg(self):
        cotton = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        before = cotton.required_kg
        cotton.yield_pct = 50.0
        self.assertAlmostEqual(cotton.required_kg, before * 2, places=2)
        with self.assertRaises(ValidationError):
            cotton.yield_pct = 0.0

    # ------------------------------------------------------------------
    # Stage 1: stock check, RFQ, knitting subcontract
    # ------------------------------------------------------------------
    def test_stock_check_and_rfq(self):
        self.env['stock.quant']._update_available_quantity(self.cotton, self.stock_location, 100.0)
        self.fabric.action_submit()
        self.assertEqual(self.fabric.state, 'submitted')
        self.fabric.action_approve()          # company setting: RFQs on approval
        self.assertEqual(self.fabric.state, 'po_created')
        cotton = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        self.assertAlmostEqual(cotton.stock_available_kg, 100.0)
        self.assertAlmostEqual(cotton.procure_qty, 315.21, places=2,
                               msg="buy what the BOM asks (415.21), not the raw share (415.17)")
        orders = self.fabric.purchase_order_ids
        self.assertEqual(len(orders), 1, "Both yarns come from the same vendor: one RFQ")
        self.assertEqual(orders.partner_id, self.yarn_vendor)
        self.assertEqual(orders.garment_stage, 'yarn')
        self.assertEqual(orders.garment_plan_id, self.plan)
        self.assertEqual(orders.project_id, self.plan.project_id)
        self.assertIn(self.plan.name, orders.origin)
        self.assertIn(self.order.name, orders.origin)
        self.assertEqual(len(orders.order_line), 2)
        self.assertAlmostEqual(cotton.qty_ordered, 315.21, places=2)
        self.assertAlmostEqual(orders.order_line.filtered(lambda l: l.product_id == self.cotton).garment_qty_balance, 315.21, places=2)
        # a second click orders nothing twice
        self.fabric.action_create_rfq()
        self.assertEqual(len(self.fabric.purchase_order_ids), 1)
        # yarn receipt moves the plan to Yarn Received
        orders.button_confirm()
        receipt = orders.picking_ids
        self.assertEqual(receipt.garment_plan_id, self.plan)
        self.assertEqual(receipt.project_id, self.plan.project_id)
        for move in receipt.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        receipt._action_done()
        self.assertEqual(self.fabric.state, 'yarn_received')
        self.assertEqual(self.plan.yarn_status, 'done')

    def test_auto_confirm_yarn_po(self):
        self.company.garment_auto_confirm_yarn_po = True
        self.fabric.action_submit()
        self.fabric.action_approve()
        self.assertEqual(set(self.fabric.purchase_order_ids.mapped('state')), {'purchase'})
        self.assertTrue(self.fabric.purchase_order_ids.picking_ids)

    def test_tna_report_fields(self):
        task = self.plan.project_id.task_ids.filtered(lambda t: t.name == 'Sewing')
        self.assertEqual(task.garment_sale_order_id, self.order)
        self.assertEqual(task.garment_partner_id, self.customer)

    def test_locked_after_approval(self):
        planner = self.create_user('planner_lock', 'dotbd_garment_planning.group_garment_planner')
        self.fabric.action_submit()
        self.fabric.action_approve()
        with self.assertRaises(UserError):
            self.fabric.with_user(planner).fabric_requirement_kg = 1.0
        self.fabric.fabric_requirement_kg = 430.0   # manager may

    def test_subcontract_knitting_chain(self):
        self.fabric.write({'is_subcontracted': True, 'knitter_id': self.knitter.id})
        self.fabric.action_submit()
        self.company.garment_auto_rfq_on_approval = False
        self.fabric.action_approve()
        self.assertEqual(self.fabric.state, 'approved')
        self.fabric.action_generate_fabric_bom()
        bom = self.fabric.bom_id
        self.assertEqual(bom.type, 'subcontract')
        self.assertEqual(bom.subcontractor_ids, self.knitter)
        cotton_line = bom.bom_line_ids.filtered(lambda l: l.product_id == self.cotton)
        self.assertEqual(bom.product_qty, 100)
        self.assertAlmostEqual(cotton_line.product_qty, 95 / 0.97, places=2)

        self.env['stock.quant']._update_available_quantity(self.cotton, self.stock_location, 500.0)
        self.env['stock.quant']._update_available_quantity(self.spandex, self.stock_location, 50.0)
        self.fabric.action_create_knitting()
        knit_po = self.fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
        self.assertEqual(knit_po.partner_id, self.knitter)
        self.assertEqual(knit_po.project_id, self.plan.project_id)
        self.assertAlmostEqual(knit_po.order_line.price_unit, 0.5)
        with self.assertRaises(UserError):
            self.fabric.action_create_knitting()
        knit_po.button_confirm()

        productions = knit_po._garment_subcontract_productions()
        self.assertTrue(productions, "Confirming the knitting PO creates the subcontract MO")
        self.assertEqual(productions.garment_plan_id, self.plan)
        self.assertEqual(productions.project_id, self.plan.project_id)
        resupply = productions.move_raw_ids.move_orig_ids.picking_id
        self.assertTrue(resupply, "Yarn is sent to the knitter")
        self.assertEqual(resupply.garment_plan_id, self.plan)
        self.assertEqual(resupply.project_id, self.plan.project_id)
        self.assertAlmostEqual(self.fabric.qty_expected, 423.94, places=2,
                               msg="the knitting order covers every dyeing lot's rounding")

        resupply.action_assign()
        for move in resupply.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        resupply._action_done()
        self.fabric.invalidate_recordset()
        self.assertAlmostEqual(self.fabric.qty_sent, 437.02, places=1)

        receipt = knit_po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        receipt.move_ids.quantity = 400.0
        receipt.move_ids.picked = True
        receipt.with_context(cancel_backorder=False)._action_done()
        self.fabric.invalidate_recordset()
        self.assertAlmostEqual(self.fabric.qty_received, 400.0, places=2)
        self.assertEqual(self.fabric.state, 'approved', "400 of 423.91 kg received: not ready yet")
        self.fabric.rejected_qty = 23.94
        self.assertAlmostEqual(self.fabric.qty_balance, 0.0, places=2)
        self.assertEqual(self.fabric.state, 'fabric_ready', "received + rejected covers the order")

    def test_purchases_cover_what_the_boms_ask(self):
        """The resupply to a subcontractor must be reservable to the last hundredth.

        A live database showed the yarn transfer asking 13.74 kg when 13.73 had been bought, and the grey
        fabric 65.22 + 65.22 against 130.43 knitted: the BOM rounds each demand up, the plan figure did not
        (18 September 2026).
        """
        self.fabric.write({'is_subcontracted': True, 'knitter_id': self.knitter.id})
        self.fabric.action_submit()
        self.company.garment_auto_rfq_on_approval = False
        self.fabric.action_approve()
        self.fabric.action_generate_fabric_bom()

        grey_ordered = self.fabric._garment_grey_to_order()
        self.assertGreaterEqual(grey_ordered, self.fabric.fabric_requirement_kg)
        for line in self.fabric.bom_id.bom_line_ids:
            yarn_line = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == line.product_id)
            demand = float_round(line.product_qty * grey_ordered / 100.0,
                                 precision_rounding=line.product_id.uom_id.rounding, rounding_method='UP')
            self.assertGreaterEqual(
                float_round(yarn_line._garment_qty_to_cover(), precision_rounding=0.01, rounding_method='DOWN'),
                demand, "%s: bought less than the knitting BOM asks for" % line.product_id.name)

        dyeing = self.plan.dyeing_plan_ids.filtered(lambda p: p.state != 'cancel' and p.dye_mill_id)
        if dyeing.line_ids:
            dyeing.action_generate_boms()
            asked = 0.0
            for lot in dyeing.line_ids.filtered(lambda l: l.grey_product_id == self.fabric.grey_product_id):
                grey = lot.bom_id.bom_line_ids.filtered(lambda l: l.product_id == lot.grey_product_id)
                asked += float_round(grey.product_qty * lot.required_kg / 100.0,
                                     precision_rounding=grey.product_id.uom_id.rounding, rounding_method='UP')
            self.assertGreaterEqual(grey_ordered, asked,
                                    "the knitting order does not cover every dyeing lot")

    def test_inhouse_knitting(self):
        self.fabric.is_subcontracted = False            # knitting is subcontracted unless unticked
        self.fabric.action_submit()
        self.company.garment_auto_rfq_on_approval = False
        self.fabric.action_approve()
        self.fabric.action_create_knitting()
        production = self.fabric.production_id
        self.assertEqual(production.state, 'confirmed')
        self.assertEqual(production.product_id, self.grey)
        self.assertEqual(production.garment_plan_id, self.plan)
        self.assertEqual(production.project_id, self.plan.project_id)
        self.assertEqual(production.bom_id.type, 'normal')
        self.assertEqual(production.move_raw_ids.product_id, self.cotton | self.spandex)

    # ------------------------------------------------------------------
    # Stage 3: dyeing
    # ------------------------------------------------------------------
    def test_dyeing_lab_dip_rules(self):
        black = self.dyeing.line_ids.filtered(lambda l: l.colour_value_id == self.black)
        with self.assertRaises(ValidationError):
            black.lab_dip_id = self.lab_dip_white
        pending = self.env['garment.lab.dip'].create({'name': 'LD-X', 'colour_value_id': self.black.id})
        with self.assertRaises(ValidationError):
            black.lab_dip_id = pending
        self.dyeing.dye_mill_id = self.dye_mill
        with self.assertRaises(UserError):
            self.dyeing.action_approve()   # lab dips missing

    def test_dyeing_subcontract_flow(self):
        self.dyeing.dye_mill_id = self.dye_mill
        for line in self.dyeing.line_ids:
            line.lab_dip_id = self.lab_dip_black if line.colour_value_id == self.black else self.lab_dip_white
        self.dyeing.action_approve()
        self.assertTrue(self.dyeing.has_colours_to_order)
        message = self._assert_feedback(self.dyeing.action_create_po(), "Dye-mill order created")
        order = self.dyeing.purchase_order_ids
        self.assertIn(order.name, message)
        self.assertFalse(self.dyeing.has_colours_to_order, "Create Dye-Mill Order hides once every colour is ordered")
        self.assertEqual(order.partner_id, self.dye_mill)
        self.assertEqual(order.garment_stage, 'dyeing')
        self.assertEqual(order.project_id, self.plan.project_id)
        self.assertEqual(len(order.order_line), 2)
        boms = self.dyeing.line_ids.bom_id
        self.assertEqual(set(boms.mapped('type')), {'subcontract'})
        self.assertAlmostEqual(boms[0].bom_line_ids.product_qty, 100 / 0.92, places=2)
        self.assertEqual(boms[0].bom_line_ids.product_id, self.grey)

        self.env['stock.quant']._update_available_quantity(self.grey, self.stock_location, 500.0)
        order.button_confirm()
        productions = order._garment_subcontract_productions()
        self.assertEqual(len(productions), 2)
        self.assertEqual(productions.project_id, self.plan.project_id)
        resupply = productions.move_raw_ids.move_orig_ids.picking_id
        resupply.action_assign()
        for move in resupply.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        resupply._action_done()
        self.assertEqual(self.dyeing.state, 'fabric_sent')
        black = self.dyeing.line_ids.filtered(lambda l: l.colour_value_id == self.black)
        self.assertAlmostEqual(black.qty_sent, 195.0 / 0.92, places=1)

        # partial receipt of black: 180 kg, 5 kg rejected -> shortage 10, wastage = sent - received - rejected
        receipt = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        for move in receipt.move_ids:
            move.quantity = 180.0 if move.product_id == self.dyed_black else move.product_uom_qty
            move.picked = True
        receipt.with_context(cancel_backorder=True)._action_done()
        self.dyeing.invalidate_recordset()
        black.invalidate_recordset()
        black.qty_rejected = 5.0
        self.assertAlmostEqual(black.qty_received, 180.0, places=2)
        self.assertAlmostEqual(black.shortage_kg, 10.0, places=2)
        self.assertAlmostEqual(black.wastage_kg, 195.0 / 0.92 - 185.0, places=1)
        self.assertEqual(self.dyeing.state, 'processing')
        # the dye-mill analysis sees both lines
        self.env.flush_all()
        report = self.env['garment.dye.mill.report'].search([('dyeing_plan_id', '=', self.dyeing.id)])
        self.assertEqual(len(report), 2)
        self.assertEqual(sum(report.mapped('order_count')), 1)
        self.assertAlmostEqual(sum(report.mapped('received_kg')), 375.0, places=2)
        self.assertAlmostEqual(sum(report.mapped('sent_kg')), 390.0 / 0.92, places=1)
        black_row = report.filtered(lambda r: r.colour_value_id == self.black)
        self.assertAlmostEqual(black_row.wastage_kg, 195.0 / 0.92 - 185.0, places=1)

    # ------------------------------------------------------------------
    # Stage 2: Time & Action
    # ------------------------------------------------------------------
    def test_tna_tasks_scheduled(self):
        tasks = self.plan.project_id.task_ids.filtered('is_tna_activity')
        sewing = tasks.filtered(lambda t: t.name == 'Sewing')
        self.assertEqual(sewing.tna_required_qty, 1000)
        self.assertEqual(sewing.tna_plan_per_day, 250)
        yarn = tasks.filtered(lambda t: t.name == 'Yarn Procurement')
        self.assertAlmostEqual(yarn.tna_required_qty, 437.02, places=2)
        self.assertTrue(all(t.tna_planned_start and t.tna_planned_end for t in tasks))
        self.assertTrue(all(t.planned_date_begin and t.date_deadline for t in tasks), "Gantt dates are written")
        self.assertEqual(sewing.garment_plan_id, self.plan)

    def test_tna_dates_honour_holidays(self):
        sewing = self.plan.project_id.task_ids.filtered(lambda t: t.name == 'Sewing')
        calendar = sewing._garment_calendar()
        sewing.tna_planned_start = date(2026, 11, 16)   # Monday
        self.assertEqual(sewing.tna_planned_end, date(2026, 11, 19), "4 working days: Mon-Thu")
        self.env['resource.calendar.leaves'].create({
            'name': 'Public holiday', 'calendar_id': calendar.id,
            'date_from': datetime(2026, 11, 17, 0, 0), 'date_to': datetime(2026, 11, 17, 23, 59),
        })
        sewing.tna_plan_per_day = 250.0001
        sewing.tna_plan_per_day = 250
        self.assertEqual(sewing.tna_planned_end, date(2026, 11, 20), "The holiday moves the end one day")
        sewing.tna_actual_end = date(2026, 11, 23)
        self.assertEqual(sewing.tna_delay_days, 3)
        self.assertEqual(sewing.tna_status, 'done')
        self.assertEqual(sewing.state, '1_done')

    def test_tna_backward_from_delivery_date(self):
        self.company.garment_tna_schedule_mode = 'backward'
        self.order.commitment_date = datetime(2030, 12, 17, 10, 0)     # a Tuesday, far ahead
        self.plan.action_reschedule_tna()
        tasks = self.plan.project_id.task_ids.filtered('is_tna_activity')
        last_end = max(tasks.mapped('tna_planned_end'))
        self.assertLessEqual(last_end, date(2030, 12, 17))
        self.assertGreaterEqual((date(2030, 12, 17) - last_end).days, 0)
        self.assertLess((date(2030, 12, 17) - last_end).days, 3)
        first = tasks.filtered(lambda t: t.name == 'Yarn Procurement')
        self.assertGreater(first.tna_planned_start, date(2030, 1, 1), "the plan moved towards the delivery date")

    def test_tna_backward_in_the_past_warns(self):
        self.company.garment_tna_schedule_mode = 'backward'
        self.order.commitment_date = datetime.now() + timedelta(days=5)
        self.plan.action_reschedule_tna()
        tasks = self.plan.project_id.task_ids.filtered('is_tna_activity')
        self.assertGreaterEqual(min(tasks.mapped('tna_planned_start')), date.today())
        self.assertIn('delivery date is at risk', self.plan.message_ids[0].body)

    def test_tna_gantt_drag_moves_tna_dates(self):
        sewing = self.plan.project_id.task_ids.filtered(lambda t: t.name == 'Sewing')
        sewing.write({'planned_date_begin': datetime(2026, 12, 1, 8, 0), 'date_deadline': datetime(2026, 12, 4, 17, 0)})
        self.assertEqual(sewing.tna_planned_start, date(2026, 12, 1))
        self.assertEqual(sewing.tna_planned_end, date(2026, 12, 4))
        sewing.tna_planned_start = date(2026, 12, 7)
        self.assertEqual(sewing.planned_date_begin.date(), date(2026, 12, 7))

    def test_tna_zero_plan_per_day_uses_duration(self):
        task = self.plan.project_id.task_ids.filtered(lambda t: t.name == 'Embroidery')
        task.write({'tna_plan_per_day': 0, 'tna_duration_days': 3, 'tna_planned_start': date(2026, 11, 16)})
        self.assertEqual(task.tna_planned_end, date(2026, 11, 18))

    def test_tna_delay_cron(self):
        task = self.plan.project_id.task_ids.filtered(lambda t: t.name == 'Cutting')
        task.write({'tna_planned_start': date(2020, 1, 6)})
        self.env['project.task']._cron_garment_tna_delays()
        activity_type = self.env.ref('dotbd_garment_planning.mail_activity_type_tna_delay')
        self.assertEqual(len(task.activity_ids.filtered(lambda a: a.activity_type_id == activity_type)), 1)
        self.env['project.task']._cron_garment_tna_delays()
        self.assertEqual(len(task.activity_ids.filtered(lambda a: a.activity_type_id == activity_type)), 1)
        self.assertEqual(task.tna_status, 'delayed')

    # ------------------------------------------------------------------
    # Stage 4: cutting
    # ------------------------------------------------------------------
    def test_cutting_split_and_reconciliation(self):
        lines = self.cutting.line_ids
        self.assertEqual(len(lines), 6)
        black_m = lines.filtered(lambda l: l.colour_value_id == self.black and l.size_value_id == self.size_m)
        self.assertEqual(black_m.so_qty, 200)
        self.assertAlmostEqual(black_m.kg_per_piece, 0.38)
        self.cutting.action_approve()
        black_m.actual_cut_qty = 204
        self.assertEqual(self.cutting.state, 'started')
        self.assertEqual((black_m.good_qty, black_m.excess_qty, black_m.rejected_qty), (204, 4, 0))
        self.assertAlmostEqual(black_m.fabric_consumed_kg, 77.52, places=2)
        black_m.rejected_qty = 4
        self.assertEqual((black_m.good_qty, black_m.excess_qty), (200, 0))
        with self.assertRaises(ValidationError):
            black_m.rejected_qty = 300
        for line in lines - black_m:
            line.actual_cut_qty = line.so_qty
        self.cutting.action_complete()
        # reconciliation: opening + received - consumed - wastage - rejection = remaining
        self.cutting.opening_kg = 400.0
        self.cutting.wastage_kg = 2.0
        consumed = sum(l.good_qty * l.kg_per_piece for l in lines)
        self.assertAlmostEqual(self.cutting.consumed_kg, consumed, places=4)
        self.assertAlmostEqual(self.cutting.rejection_kg, 4 * 0.38, places=4)
        self.assertAlmostEqual(self.cutting.remaining_kg, 400.0 - consumed - 2.0 - 4 * 0.38, places=4)
        with self.assertRaises(UserError):
            self.cutting.action_post_to_production()   # MOs not released yet
