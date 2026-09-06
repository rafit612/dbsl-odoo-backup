# -*- coding: utf-8 -*-

from odoo.tests import tagged
from .common import InstallmentTestCommon


@tagged('post_install', '-at_install')
class TestPayment(InstallmentTestCommon):
    """Test hybrid payment recording and reconciliation."""

    def test_payment_receipt_deprecated(self):
        """Test that legacy receipt model still exists but is marked deprecated."""
        self.assertIn(
            'installment.payment.receipt', self.env,
            "Legacy receipt model should still exist",
        )
        Receipt = self.env['installment.payment.receipt']
        self.assertIn('Legacy', Receipt._description)

    def test_dashboard_statistics(self):
        """Test dashboard statistics returns expected keys."""
        Dashboard = self.env['commission.dashboard']
        stats = Dashboard.get_dashboard_statistics()

        expected_keys = [
            'total_sales', 'total_plans', 'booking_records',
            'total_commission', 'pending_commission',
            'total_withdrawn', 'pending_withdrawal',
            'total_schedules', 'paid_schedules',
            'total_amount_paid', 'total_amount_due',
            'payment_collection_rate',
        ]
        for key in expected_keys:
            self.assertIn(key, stats, f"Dashboard stats should include '{key}'")

    def test_dashboard_top_products(self):
        """Test top products endpoint returns list."""
        Dashboard = self.env['commission.dashboard']
        products = Dashboard.get_top_products(limit=5)
        self.assertIsInstance(products, list)

    def test_dashboard_top_customers(self):
        """Test top customers endpoint returns list."""
        Dashboard = self.env['commission.dashboard']
        customers = Dashboard.get_top_customers(limit=5)
        self.assertIsInstance(customers, list)

    def test_dashboard_employee_targets(self):
        """Test employee targets endpoint returns list."""
        Dashboard = self.env['commission.dashboard']
        targets = Dashboard.get_employee_targets(limit=5)
        self.assertIsInstance(targets, list)

    def test_dashboard_commission_analytics(self):
        """Test commission analytics for different periods."""
        Dashboard = self.env['commission.dashboard']
        for period in ('month', 'quarter', 'year'):
            analytics = Dashboard.get_commission_analytics(period=period)
            self.assertIsInstance(analytics, list)
