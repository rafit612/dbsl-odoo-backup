# -*- coding: utf-8 -*-

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

class InstallmentTestCommon(AccountTestInvoicingCommon):
    """Base test class with shared fixtures for installment management tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # Grant the test user the access groups needed to exercise the module
        # (HR, Sales and Installment management).
        cls.env.user.group_ids |= (
            cls.env.ref('hr.group_hr_manager')
            + cls.env.ref('sales_team.group_sale_manager')
            + cls.env.ref('installment_management.group_installment_manager')
        )

        # Create a test product — must be flagged as an installment product,
        # since installment.plan.line now enforces that server-side (issue #4).
        cls.product = cls.env['product.product'].create({
            'name': 'Test Plot A1',
            'type': 'consu',
            'is_installment_product': True,
            'list_price': 1000000.0,
        })

        # Create a test customer
        cls.customer = cls.env['res.partner'].create({
            'name': 'Test Customer',
            'email': 'test.customer@example.com',
            'phone': '+8801711000001',
            'street': 'Test Street',
            'customer_rank': 1,
        })

        # Create a test job with commission enabled
        cls.job = cls.env['hr.job'].create({
            'name': 'Test Sales Executive',
            'enable_commission': True,
            'hierarchy_level': 0,
        })

        # Create a test employee
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Test Employee',
            'job_id': cls.job.id,
            'work_email': 'test.employee@example.com',
        })

        # Create commission config
        cls.commission_config = cls.env['commission.config'].create({
            'name': 'Test Commission Config',
            'active': True,
            'commission_method': 'hierarchy',
            'enable_hierarchical': True,
            'commission_base': 'revenue',
            'min_withdrawal_amount': 100.0,
            'auto_generate_invoice': False,
        })
        ICP = cls.env['ir.config_parameter'].sudo()
        ICP.set_param('installment_management.commission_method', 'hierarchy')
        ICP.set_param('installment_management.commission_base', 'revenue')
        ICP.set_param('installment_management.enable_hierarchical', 'True')
        ICP.set_param('installment_management.min_withdrawal_amount', '100.0')
        ICP.set_param('installment_management.auto_generate_invoice', 'False')

    @classmethod
    def _create_test_plan(cls, partner=None, employee=None, months=12, amount=1000000.0):
        """Helper to create a test installment plan."""
        plan = cls.env['installment.plan'].create({
            'partner_id': (partner or cls.customer).id,
            'employee_id': (employee or cls.employee).id,
            'duration_type': str(months) if months in (3, 6, 12, 24, 36) else 'custom',
            'custom_duration': months if months not in (3, 6, 12, 24, 36) else 0,
        })
        # Add product line
        cls.env['installment.plan.line'].create({
            'plan_id': plan.id,
            'product_id': cls.product.id,
            'quantity': 1,
            'price_unit': amount,
        })
        return plan
