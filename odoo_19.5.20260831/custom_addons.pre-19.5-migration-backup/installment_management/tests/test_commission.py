# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.exceptions import ValidationError
from .common import InstallmentTestCommon


@tagged('post_install', '-at_install')
class TestCommission(InstallmentTestCommon):
    """Test commission generation, approval, and withdrawal."""

    def test_commission_record_creation(self):
        """Test manual commission record creation."""
        commission = self.env['commission.record'].create({
            'employee_id': self.employee.id,
            'base_amount': 100000.0,
            'commission_rate': 5.0,
            'commission_amount': 5000.0,
            'commission_type': 'direct',
            'state': 'pending',
        })
        self.assertEqual(commission.state, 'pending')
        self.assertEqual(commission.commission_amount, 5000.0)
        self.assertTrue(commission.name != 'New', "Sequence should be generated")

    def test_commission_approval(self):
        """Test commission approval workflow."""
        commission = self.env['commission.record'].create({
            'employee_id': self.employee.id,
            'base_amount': 100000.0,
            'commission_rate': 5.0,
            'commission_amount': 5000.0,
            'commission_type': 'direct',
            'state': 'pending',
        })
        commission.action_approve()
        self.assertEqual(commission.state, 'approved')

    def test_withdrawal_creation(self):
        """Test commission withdrawal lifecycle."""
        # Create approved commission
        commission = self.env['commission.record'].create({
            'employee_id': self.employee.id,
            'base_amount': 100000.0,
            'commission_rate': 10.0,
            'commission_amount': 10000.0,
            'commission_type': 'direct',
            'state': 'pending',
        })
        commission.action_approve()

        # Create withdrawal
        withdrawal = self.env['commission.withdrawal'].create({
            'employee_id': self.employee.id,
            'withdrawal_type': 'partial',
            'withdrawal_amount': 5000.0,
        })

        self.assertEqual(withdrawal.state, 'draft')
        self.assertTrue(withdrawal.available_balance >= 5000.0)

        # Submit
        withdrawal.action_submit()
        self.assertEqual(withdrawal.state, 'submitted')

        # Approve
        withdrawal.action_approve()
        self.assertEqual(withdrawal.state, 'approved')

    def test_withdrawal_exceeds_balance(self):
        """Test that withdrawal exceeding balance is rejected."""
        # Create small commission
        commission = self.env['commission.record'].create({
            'employee_id': self.employee.id,
            'base_amount': 1000.0,
            'commission_rate': 10.0,
            'commission_amount': 100.0,
            'commission_type': 'direct',
            'state': 'pending',
        })
        commission.action_approve()

        with self.assertRaises(ValidationError):
            self.env['commission.withdrawal'].create({
                'employee_id': self.employee.id,
                'withdrawal_type': 'partial',
                'withdrawal_amount': 999999.0,
            })

    def test_withdrawal_wizard(self):
        """Test the admin withdrawal wizard."""
        # Create approved commission
        commission = self.env['commission.record'].create({
            'employee_id': self.employee.id,
            'base_amount': 100000.0,
            'commission_rate': 50.0,
            'commission_amount': 50000.0,
            'commission_type': 'direct',
            'state': 'pending',
        })
        commission.action_approve()

        wizard = self.env['commission.withdrawal.wizard'].create({
            'employee_id': self.employee.id,
            'withdrawal_amount': 25000.0,
            'auto_pay': False,
        })

        self.assertTrue(wizard.available_amount >= 25000.0)

        result = wizard.action_create_withdrawal()
        self.assertEqual(result['res_model'], 'commission.withdrawal')
        self.assertTrue(result['res_id'])

        # Verify the withdrawal was created in approved state
        withdrawal = self.env['commission.withdrawal'].browse(result['res_id'])
        self.assertEqual(withdrawal.state, 'approved')
        self.assertEqual(withdrawal.withdrawal_amount, 25000.0)

    def test_commission_target_rate_tiers(self):
        """Test that active rate is computed based on achievement tiers."""
        from datetime import date

        target = self.env['commission.target'].create({
            'employee_id': self.employee.id,
            'period_start': date(2026, 1, 1),
            'period_end': date(2026, 1, 31),
            'target_amount': 100000.0,
            'rate_0_50': 1.0,
            'rate_50_80': 2.0,
            'rate_80_100': 3.0,
            'rate_100_plus': 5.0,
        })

        # With no invoices, achievement should be 0 -> rate_0_50
        self.assertEqual(target.active_rate, 1.0)
