# -*- coding: utf-8 -*-

from odoo import models, api
import logging

_logger = logging.getLogger(__name__)


class CustomerAnalyticsListReport(models.AbstractModel):
    _name = 'report.installment_management.report_customer_list_template'
    _description = 'Customer Analytics List Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """Prepare data for customer list PDF report"""
        partners = self.env['res.partner'].browse(docids)

        # Get classification label
        classification_title = data.get('classification_title', 'All Customers') if data else 'All Customers'
        include_payment_details = data.get('include_payment_details', True) if data else True
        include_product_info = data.get('include_product_info', False) if data else False

        # Prepare partner data with product info if needed
        partner_data = []
        for partner in partners:
            pdata = {
                'partner': partner,
                'products': [],
            }

            if include_product_info:
                plans = self.env['installment.plan'].search([
                    ('partner_id', '=', partner.id),
                    ('state', 'in', ['confirmed', 'in_progress', 'completed']),
                ])
                products = set()
                for plan in plans:
                    for line in plan.product_line_ids:
                        products.add(line.product_id.name)
                pdata['products'] = list(products)

            partner_data.append(pdata)

        # Totals
        total_installment = sum(p.total_installment_amount for p in partners)
        total_paid = sum(p.total_paid_amount for p in partners)
        total_overdue = sum(p.total_overdue_count for p in partners)

        return {
            'doc_ids': docids,
            'doc_model': 'res.partner',
            'docs': partners,
            'data': data or {},
            'classification_title': classification_title,
            'include_payment_details': include_payment_details,
            'include_product_info': include_product_info,
            'partner_data': partner_data,
            'total_installment': total_installment,
            'total_paid': total_paid,
            'total_overdue': total_overdue,
            'company': self.env.company,
        }


class SalespersonPerformanceReport(models.AbstractModel):
    _name = 'report.installment_management.report_salesperson_perf_template'
    _description = 'Salesperson Performance Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """Prepare data for salesperson performance PDF report"""
        employees = self.env['hr.employee'].browse(docids)
        include_product_info = data.get('include_product_info', False) if data else False

        employee_data = []
        for emp in employees:
            plans = self.env['installment.plan'].search([
                ('employee_id', '=', emp.id),
                ('state', 'in', ['confirmed', 'in_progress', 'completed']),
            ])

            partner_ids = list(set(plans.mapped('partner_id').ids))
            partners = self.env['res.partner'].browse(partner_ids)

            # Classification breakdown
            good_count = len(partners.filtered(
                lambda p: p.payment_classification in (
                    'fully_paid_on_time', 'paying_on_time', 'repeat_customer')))
            defaulter_count = len(partners.filtered(
                lambda p: p.payment_classification in (
                    'defaulter', 'partial_defaulter', 'non_payer')))
            late_count = len(partners.filtered(
                lambda p: p.payment_classification in (
                    'late_payer', 'chronic_late')))

            # Commission earned
            commission_earned = sum(self.env['commission.record'].search([
                ('employee_id', '=', emp.id),
                ('state', 'in', ['approved', 'paid']),
            ]).mapped('commission_amount'))

            # Total sales
            total_sales = sum(plans.mapped('total_amount'))

            # Defaulter details
            defaulter_partners = partners.filtered(
                lambda p: p.payment_classification in (
                    'defaulter', 'partial_defaulter', 'non_payer'))

            # Products sold
            products_sold = []
            if include_product_info:
                product_map = {}
                for plan in plans:
                    for line in plan.product_line_ids:
                        pid = line.product_id.id
                        if pid not in product_map:
                            product_map[pid] = {
                                'name': line.product_id.name,
                                'qty': 0,
                                'amount': 0,
                            }
                        product_map[pid]['qty'] += line.quantity
                        product_map[pid]['amount'] += line.price_subtotal
                products_sold = sorted(
                    product_map.values(),
                    key=lambda x: x['amount'], reverse=True)

            employee_data.append({
                'employee': emp,
                'total_customers': len(partners),
                'good_count': good_count,
                'defaulter_count': defaulter_count,
                'late_count': late_count,
                'commission_earned': commission_earned,
                'total_sales': total_sales,
                'plans_count': len(plans),
                'defaulter_partners': defaulter_partners,
                'products_sold': products_sold,
            })

        return {
            'doc_ids': docids,
            'doc_model': 'hr.employee',
            'docs': employees,
            'data': data or {},
            'employee_data': employee_data,
            'include_product_info': include_product_info,
            'company': self.env.company,
        }
