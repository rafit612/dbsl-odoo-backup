from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestSecurity(GarmentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.planner = cls.create_user('garment_planner', 'dotbd_garment_planning.group_garment_planner')
        cls.user = cls.create_user('garment_user', 'dotbd_garment_planning.group_garment_user')

    def test_planner_submits_but_cannot_approve(self):
        fabric = self.plan.fabric_plan_ids.with_user(self.planner)
        fabric.action_submit()
        self.assertEqual(fabric.state, 'submitted')
        with self.assertRaises(UserError):
            fabric.action_approve()
        with self.assertRaises(UserError):
            self.plan.dyeing_plan_ids.with_user(self.planner).action_approve()
        with self.assertRaises(UserError):
            self.plan.cutting_plan_ids.with_user(self.planner).action_approve()
        final_bom = self.plan.final_bom_ids.with_user(self.planner)
        final_bom.action_submit()
        with self.assertRaises(UserError):
            final_bom.action_approve()

    def test_user_reads_but_cannot_create_plans(self):
        self.assertTrue(self.plan.with_user(self.user).name)
        with self.assertRaises(AccessError):
            self.env['garment.fabric.plan'].with_user(self.user).create({
                'plan_id': self.plan.id, 'grey_product_id': self.grey.id})
        with self.assertRaises(AccessError):
            self.plan.with_user(self.user).unlink()

    def test_user_records_cutting_actuals(self):
        cutting = self.plan.cutting_plan_ids
        cutting.action_approve()
        line = cutting.line_ids[:1].with_user(self.user)
        line.actual_cut_qty = line.so_qty
        self.assertEqual(cutting.state, 'started')

    def test_salesman_confirms_garment_order(self):
        salesman = self.create_user('garment_sales', 'sales_team.group_sale_salesman')
        order = self.create_order(user_id=salesman.id).with_user(salesman)
        order.action_confirm()
        self.assertTrue(order.sudo().garment_plan_id)
        self.assertEqual(len(order.sudo().garment_plan_id.production_ids), 6)

    def test_dye_mill_report_readable(self):
        self.env['garment.dye.mill.report'].with_user(self.user).search([])
