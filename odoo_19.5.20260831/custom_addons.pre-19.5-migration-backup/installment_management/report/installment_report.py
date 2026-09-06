# -*- coding: utf-8 -*-

from odoo import models, api


class InstallmentPlanReport(models.AbstractModel):
    _name = 'report.installment_management.report_installment_plan'
    _description = 'Installment Plan Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['installment.plan'].browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'installment.plan',
            'docs': docs,
            'data': data,
        }


class InstallmentScheduleReport(models.AbstractModel):
    _name = 'report.installment_management.report_installment_schedule'
    _description = 'Installment Schedule Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        plan = self.env['installment.plan'].browse(docids)
        schedules = plan.installment_schedule_ids.sorted(key=lambda r: r.installment_number)

        return {
            'doc_ids': docids,
            'doc_model': 'installment.plan',
            'docs': plan,
            'schedules': schedules,
            'data': data,
        }


class CommissionDashboardReport(models.AbstractModel):
    """
    Report model for Commission Dashboard PDF
    This model properly passes custom data to the QWeb PDF template
    """
    _name = 'report.installment_management.commission_dashboard_pdf_template'
    _description = 'Commission Dashboard PDF Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """
        Prepare data for commission dashboard PDF report

        In Odoo 19, this is the proper way to pass custom data to PDF templates.
        The data dict passed here becomes available as variables in the QWeb template.

        :param docids: Not used for dashboard report (no specific documents)
        :param data: Custom data dictionary from controller containing:
            - statistics: Dashboard statistics
            - top_performers: Top performing employees
            - top_customers: Top customers list
            - top_products: Top selling products
            - employee_targets: Employee target fulfillment
            - period: Report period (month/quarter/year)
            - date_from: Filter start date
            - date_to: Filter end date
        :return: Dictionary with all data for the template
        """
        if not data:
            data = {}

        # Return the data dict which will be available in template as 'data' variable
        # Template can then access: data['statistics'], data['period'], etc.
        return {
            'doc_ids': docids or [],
            'doc_model': 'commission.dashboard',
            'docs': self.env['commission.dashboard'].browse(docids or []),
            'data': data,  # This makes data accessible in template as 'data' variable
        }