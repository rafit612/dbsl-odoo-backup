# -*- coding: utf-8 -*-

from werkzeug.exceptions import Forbidden

from odoo import http
from odoo.http import request


class CommissionDashboardController(http.Controller):

    @http.route('/commission/dashboard', type='http', auth='user', website=True)
    def commission_dashboard(self, **kwargs):
        """Main commission dashboard page"""
        return request.render('installment_management.commission_dashboard_template', {})

    @http.route('/commission/dashboard/hierarchy_data', type='jsonrpc', auth='user')
    def get_hierarchy_data(self, **kwargs):
        """Get employee hierarchy data for organization chart"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_employee_hierarchy_data()
        return data

    @http.route('/commission/dashboard/analytics', type='jsonrpc', auth='user')
    def get_analytics_data(self, period='month', employee_id=None, **kwargs):
        """Get commission analytics by period"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_commission_analytics(period=period, employee_id=employee_id)
        return data

    @http.route('/commission/dashboard/top_performers', type='jsonrpc', auth='user')
    def get_top_performers(self, period='month', limit=10, **kwargs):
        """Get top performing employees"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_top_performers(period=period, limit=limit)
        return data

    @http.route('/commission/dashboard/statistics', type='jsonrpc', auth='user')
    def get_dashboard_statistics(self, date_from=None, date_to=None, **kwargs):
        """Get comprehensive dashboard statistics"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_dashboard_statistics(date_from=date_from, date_to=date_to)
        return data

    @http.route('/commission/dashboard/accounting_stats', type='jsonrpc', auth='user')
    def get_accounting_stats(self, date_from=None, date_to=None, **kwargs):
        """Ledger totals: receivable, cash, revenue, and whether it balances."""
        dashboard = request.env['commission.dashboard']
        return dashboard.get_accounting_stats(date_from=date_from, date_to=date_to)

    @http.route('/commission/dashboard/top_customers', type='jsonrpc', auth='user')
    def get_top_customers(self, limit=5, **kwargs):
        """Get top customers by purchase amount"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_top_customers(limit=limit)
        return data

    @http.route('/commission/dashboard/employee_targets', type='jsonrpc', auth='user')
    def get_employee_targets(self, limit=10, **kwargs):
        """Get employee target fulfillment status"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_employee_targets(limit=limit)
        return data

    @http.route('/commission/dashboard/top_products', type='jsonrpc', auth='user')
    def get_top_products(self, limit=10, **kwargs):
        """Get top products by sales"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_top_products(limit=limit)
        return data

    @http.route('/commission/dashboard/download_pdf', type='http', auth='user')
    def download_dashboard_pdf(self, period='month', date_from=None, date_to=None, **kwargs):
        """Download commission dashboard as PDF report"""
        # auth='user' also matches portal logins; the sudo() calls below would
        # otherwise expose the full commission dashboard to any portal account.
        if not (request.env.user.has_group('installment_management.group_installment_user')
                or request.env.user.has_group('installment_management.group_investment_user')):
            raise Forbidden()
        dashboard = request.env['commission.dashboard'].sudo()

        # Get all dashboard data
        statistics = dashboard.get_dashboard_statistics(date_from=date_from, date_to=date_to)
        top_performers = dashboard.get_top_performers(period=period, limit=10)
        top_customers = dashboard.get_top_customers(limit=5)
        top_products = dashboard.get_top_products(limit=10)
        employee_targets = dashboard.get_employee_targets(limit=10)
        generation_stats = dashboard.get_commission_generation_stats()
        records_stats = dashboard.get_commission_records_stats()
        withdrawal_stats = dashboard.get_commission_withdrawal_stats()

        # Prepare report data
        report_data = {
            'statistics': statistics,
            'top_performers': top_performers,
            'top_customers': top_customers,
            'top_products': top_products,
            'employee_targets': employee_targets,
            'generation_stats': generation_stats,
            'records_stats': records_stats,
            'withdrawal_stats': withdrawal_stats,
            'period': period,
            'date_from': date_from,
            'date_to': date_to,
        }

        # Render PDF report using QWeb
        # In Odoo 19, _render_qweb_pdf requires report_ref as first argument
        # Pass report_data directly - it becomes available as 'data' variable in template
        report_action = request.env.ref('installment_management.report_commission_dashboard').sudo()
        pdf_content, _ = report_action._render_qweb_pdf(
            report_action.report_name,
            res_ids=None,
            data=report_data
        )

        # Return PDF file
        pdfhttpheaders = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf_content)),
            ('Content-Disposition', 'attachment; filename="Commission_Dashboard_Report.pdf"')
        ]
        return request.make_response(pdf_content, headers=pdfhttpheaders)

    @http.route('/commission/dashboard/generation_stats', type='jsonrpc', auth='user')
    def get_commission_generation_stats(self, **kwargs):
        """Get commission generation statistics"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_commission_generation_stats()
        return data

    @http.route('/commission/dashboard/records_stats', type='jsonrpc', auth='user')
    def get_commission_records_stats(self, **kwargs):
        """Get commission records statistics"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_commission_records_stats()
        return data

    @http.route('/commission/dashboard/withdrawal_stats', type='jsonrpc', auth='user')
    def get_commission_withdrawal_stats(self, **kwargs):
        """Get commission withdrawal statistics"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_commission_withdrawal_stats()
        return data

    @http.route('/commission/dashboard/investment_analytics', type='jsonrpc', auth='user')
    def get_investment_analytics(self, **kwargs):
        """Detailed investment analytics block: tier breakdown, top investors,
        royalty forecast (next 12 months), state distribution."""
        dashboard = request.env['commission.dashboard']
        return dashboard.get_investment_analytics(
            date_from=kwargs.get('date_from'),
            date_to=kwargs.get('date_to'),
        )

    @http.route('/commission/dashboard/generate_commissions', type='jsonrpc', auth='user')
    def generate_commissions_bulk(self, force=False, **kwargs):
        """Generate commissions for all paid/in_payment invoices"""
        dashboard = request.env['commission.dashboard']
        stats = dashboard.action_generate_commissions_bulk(force=force)
        return stats

    @http.route('/commission/dashboard/approve_commissions', type='jsonrpc', auth='user')
    def approve_pending_commissions_bulk(self, **kwargs):
        """Approve all pending commission records"""
        dashboard = request.env['commission.dashboard']
        stats = dashboard.action_approve_pending_commissions_bulk()
        return stats

    @http.route('/commission/dashboard/approve_withdrawals', type='jsonrpc', auth='user')
    def approve_submitted_withdrawals_bulk(self, **kwargs):
        """Approve all submitted commission withdrawal requests"""
        dashboard = request.env['commission.dashboard']
        stats = dashboard.action_approve_submitted_withdrawals_bulk()
        return stats

    @http.route('/commission/dashboard/customer_analytics', type='jsonrpc', auth='user')
    def get_customer_analytics(self, **kwargs):
        """Get customer payment analytics data for dashboard"""
        dashboard = request.env['commission.dashboard']
        data = dashboard.get_customer_analytics_data()
        return data

    @http.route('/commission/dashboard/sync_payment_status', type='jsonrpc', auth='user')
    def sync_payment_status_bulk(self, **kwargs):
        """Sync payment status for all installment schedules with invoices"""
        dashboard = request.env['commission.dashboard']
        stats = dashboard.action_sync_payment_status_bulk()
        return stats
