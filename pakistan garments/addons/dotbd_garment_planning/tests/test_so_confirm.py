from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestSoConfirm(GarmentCommon):

    def test_confirm_creates_plan_project_and_draft_mos(self):
        order, plan = self.confirmed_plan()
        self.assertTrue(plan)
        self.assertEqual(plan.state, 'running')
        self.assertEqual(len(plan.line_ids), 6)
        self.assertEqual(plan.qty_pcs, 1000)
        self.assertAlmostEqual(plan.qty_dozen, 83.33, places=2)
        line_bm = plan.line_ids.filtered(lambda l: l.colour_value_id == self.black and l.size_value_id == self.size_m)
        self.assertEqual(line_bm.qty_pcs, 200)

        productions = plan.production_ids
        self.assertEqual(len(productions), 6)
        self.assertEqual(set(productions.mapped('state')), {'draft'}, "Garment MOs wait for the final BOM (AD-4a)")
        self.assertEqual(productions.sale_line_id, order.order_line)
        self.assertEqual(productions.bom_id.garment_bom_role, 'skeleton')
        for line in plan.line_ids:
            self.assertEqual(line.production_id.sale_line_id, line.sale_line_id)
            self.assertEqual(line.production_id.garment_plan_line_id, line)

        project = plan.project_id
        self.assertTrue(project)
        self.assertFalse(project.is_template)
        self.assertEqual(order.project_id, project)
        self.assertEqual(project.garment_plan_id, plan)
        self.assertEqual(len(project.task_ids.filtered('is_tna_activity')), 13)
        self.assertEqual(project.account_id.name, 'EXPORT/ABC-USA/%s' % order.name)
        self.assertEqual(set(productions.mapped('project_id')), {project})

        deliveries = order.picking_ids
        self.assertTrue(deliveries)
        self.assertEqual(deliveries.garment_plan_id, plan)
        self.assertEqual(deliveries.project_id, project)
        self.assertAlmostEqual(order.garment_qty_dozen, plan.qty_dozen)
        self.assertEqual(self.polo.product_add_mode, 'matrix', "garments are entered in a colour x size grid")
        self.assertEqual(plan.current_stage, 'yarn')

    def test_confirm_with_a_delivery_date_already_past(self):
        """A late order, or one entered after the fact, must still confirm.

        The order project runs from confirmation to the delivery date, and project's own constraint is
        `date >= date_start`; a past delivery date used to refuse the whole confirmation with
        "The project's start date must be before its end date" (reported from a live database, 16 September 2026).
        """
        past = fields.Datetime.now() - timedelta(days=5)
        order, plan = self.confirmed_plan(commitment_date=past)
        self.assertTrue(plan, "the order is confirmed and planned")
        project = order.project_id
        self.assertTrue(project)
        self.assertEqual(project.date_start, fields.Date.context_today(order))
        self.assertGreaterEqual(project.date, project.date_start,
                                "the project end date is never before its start date")

    def test_configuration_warning(self):
        _order, plan = self.confirmed_plan()
        self.assertFalse(plan.activity_ids, "the scenario garment is fully configured")
        bare = self.env['product.template'].create({
            'name': 'Bare Tee', 'garment_item_type': 'garment',
            'attribute_line_ids': [(0, 0, {'attribute_id': self.size_attr.id, 'value_ids': [(6, 0, self.size_s.ids)]})],
        })
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [(0, 0, {'product_id': bare.product_variant_id.id, 'product_uom_qty': 12})],
        })
        order.action_confirm()
        plan = order.garment_plan_id
        self.assertTrue(plan.activity_ids)
        self.assertIn('no size-wise fabric consumption', plan.activity_ids.note)

    def test_order_in_dozens(self):
        dozen = self.env.ref('uom.product_uom_dozen')
        self.assertTrue(dozen.active)
        order = self.create_order({(self.black, self.size_s): 10})
        order.order_line.product_uom_id = dozen
        order.action_confirm()
        plan = order.garment_plan_id
        self.assertEqual(plan.line_ids.qty_pcs, 120)
        self.assertAlmostEqual(plan.qty_dozen, 10)
        self.assertEqual(plan.production_ids.product_uom_qty, 120)

    def test_only_one_active_plan(self):
        order, plan = self.confirmed_plan()
        with self.assertRaises(Exception), mute_logger('odoo.sql_db'), self.env.cr.savepoint():
            self.env['garment.plan'].create({'sale_order_id': order.id})
        # superseded plans do not count
        plan.state = 'superseded'
        plan.flush_recordset()
        second = self.env['garment.plan'].create({'sale_order_id': order.id})
        self.assertEqual(order.garment_plan_id, second)

    def test_cancel_and_reconfirm(self):
        order, plan = self.confirmed_plan()
        order._action_cancel()
        self.assertEqual(plan.state, 'cancel')
        order.action_draft()
        order.action_confirm()
        self.assertTrue(order.garment_plan_id)
        self.assertNotEqual(order.garment_plan_id, plan)

    def test_a_closed_plan_can_be_reopened(self):
        """People close a plan by mistake and there was no way back (asked from a live database,
        17 September 2026)."""
        _order, plan = self.confirmed_plan()
        plan.action_done()
        self.assertEqual(plan.state, 'done')
        planner = self.create_user('reopen_planner_test', 'dotbd_garment_planning.group_garment_planner')
        with self.assertRaises(UserError):
            plan.with_user(planner).action_reopen()      # a planner may not reopen
        plan.action_reopen()
        self.assertEqual(plan.state, 'running', "the order continues where it stopped")
        with self.assertRaises(UserError):
            plan.action_reopen()                         # it is not closed any more

    def test_a_cancelled_plan_reopens_only_when_no_other_plan_is_open(self):
        _order, plan = self.confirmed_plan()
        plan.action_cancel()
        self.assertEqual(plan.state, 'cancel')
        plan.action_reopen()
        self.assertEqual(plan.state, 'running')
        plan.action_replan()                              # a newer revision takes over
        self.assertEqual(plan.state, 'superseded')
        with self.assertRaises(UserError):
            plan.action_reopen()                          # a superseded plan is replaced, not closed
        self.assertEqual(plan.sale_order_id.garment_plan_id.state, 'running',
                         "the order keeps exactly one open plan")

    def test_replan_manager_only(self):
        order, plan = self.confirmed_plan()
        planner = self.create_user('planner_replan', 'dotbd_garment_planning.group_garment_planner')
        with self.assertRaises(UserError):
            plan.with_user(planner).action_replan()
        plan.action_generate_stage_plans()
        plan.action_replan()
        new_plan = order.garment_plan_id
        self.assertEqual(plan.state, 'superseded')
        self.assertEqual(new_plan.revision, 1)
        self.assertEqual(new_plan.project_id, plan.project_id)
        self.assertEqual(len(new_plan.production_ids), 6)
        self.assertTrue(new_plan.dyeing_plan_ids)

    def test_non_garment_order_untouched(self):
        product = self.env['product.product'].create({'name': 'Plain Item', 'is_storable': True})
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [(0, 0, {'product_id': product.id, 'product_uom_qty': 5})],
        })
        order.action_confirm()
        self.assertFalse(order.garment_plan_ids)
        self.assertFalse(order.is_garment_order)

    def test_skeleton_bom_blocks_manual_confirm(self):
        _order, plan = self.confirmed_plan()
        with self.assertRaises(UserError):
            plan.production_ids[:1].action_confirm()

    def test_manual_purchase_with_order_project_joins_plan(self):
        order, plan = self.confirmed_plan()
        vendor = self.env['res.partner'].create({'name': 'Trims Vendor'})
        trim = self.env['product.product'].create({'name': 'Button Test', 'is_storable': True})
        purchase = self.env['purchase.order'].create({
            'partner_id': vendor.id, 'project_id': plan.project_id.id,
            'order_line': [(0, 0, {'product_id': trim.id, 'product_qty': 100, 'price_unit': 0.02})],
        })
        self.assertEqual(purchase.garment_plan_id, plan, "the order project links a hand-made purchase to the plan")
        self.assertIn(purchase, plan.purchase_order_ids)
        other = self.env['purchase.order'].create({'partner_id': vendor.id})
        self.assertFalse(other.garment_plan_id)
        other.project_id = plan.project_id
        self.assertEqual(other.garment_plan_id, plan)
        purchase.button_confirm()
        self.assertEqual(purchase.picking_ids.garment_plan_id, plan)

    def test_non_export_analytic_name(self):
        order, plan = self.confirmed_plan(is_export=False)
        self.assertEqual(plan.project_id.account_id.name, order.name)
