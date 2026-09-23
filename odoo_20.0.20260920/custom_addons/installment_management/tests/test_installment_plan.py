# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.exceptions import ValidationError, UserError
from .common import InstallmentTestCommon


@tagged('post_install', '-at_install')
class TestInstallmentPlan(InstallmentTestCommon):
    """Test installment plan lifecycle: create -> confirm -> invoice -> pay."""

    def test_create_plan(self):
        """Test basic plan creation with product lines."""
        plan = self._create_test_plan()
        self.assertEqual(plan.state, 'draft')
        self.assertEqual(plan.partner_id, self.customer)
        self.assertEqual(plan.employee_id, self.employee)
        self.assertTrue(plan.product_line_ids)
        self.assertEqual(plan.total_amount, 1000000.0)

    def test_confirm_plan(self):
        """Test plan confirmation creates schedules and sale order."""
        plan = self._create_test_plan(months=6)
        plan.duration_type = '6'
        plan.action_confirm()

        self.assertEqual(plan.state, 'confirmed')
        self.assertTrue(plan.sale_order_id, "Sale order should be created on confirm")
        self.assertTrue(plan.installment_schedule_ids, "Schedules should be generated")

    def test_confirm_plan_no_products_fails(self):
        """Test confirm without products raises error."""
        plan = self.env['installment.plan'].create({
            'partner_id': self.customer.id,
            'employee_id': self.employee.id,
        })
        with self.assertRaises(UserError):
            plan.action_confirm()

    def test_schedule_generation(self):
        """Test that installment schedules are generated correctly."""
        plan = self._create_test_plan(months=6)
        plan.duration_type = '6'
        plan.action_confirm()

        schedules = plan.installment_schedule_ids
        self.assertTrue(len(schedules) > 0, "At least one schedule should be created")
        for schedule in schedules:
            self.assertEqual(schedule.state, 'pending')
            self.assertTrue(schedule.due_date, "Each schedule should have a due date")
            self.assertTrue(schedule.amount > 0, "Each schedule should have a positive amount")

    def test_commission_target_creation(self):
        """Test commission target model creation and computation."""
        from datetime import date
        from dateutil.relativedelta import relativedelta

        today = date.today()
        period_start = today.replace(day=1)
        period_end = (period_start + relativedelta(months=1, days=-1))

        target = self.env['commission.target'].create({
            'employee_id': self.employee.id,
            'period_start': period_start,
            'period_end': period_end,
            'target_amount': 500000.0,
        })

        self.assertEqual(target.state, 'draft')
        self.assertTrue(target.name)
        self.assertEqual(target.rate_0_50, 1.0)
        self.assertEqual(target.rate_100_plus, 5.0)

        # Activate
        target.action_activate()
        self.assertEqual(target.state, 'active')

        # Close
        target.action_close()
        self.assertEqual(target.state, 'closed')

    def test_commission_target_validation(self):
        """Test commission target validation."""
        from datetime import date

        with self.assertRaises(ValidationError):
            self.env['commission.target'].create({
                'employee_id': self.employee.id,
                'period_start': date(2026, 2, 1),
                'period_end': date(2026, 1, 1),  # End before start
                'target_amount': 500000.0,
            })

        with self.assertRaises(ValidationError):
            self.env['commission.target'].create({
                'employee_id': self.employee.id,
                'period_start': date(2026, 1, 1),
                'period_end': date(2026, 1, 31),
                'target_amount': -100.0,  # Negative
            })
