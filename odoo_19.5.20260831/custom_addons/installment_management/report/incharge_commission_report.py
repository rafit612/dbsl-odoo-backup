# -*- coding: utf-8 -*-

from odoo import api, models


class InchargeCommissionReport(models.AbstractModel):
    """Rendering context for the In-charge Commission PDF.

    Guarantees date_from/date_to always exist in the template context: they
    are set when printed through the date-range wizard and False when the
    report is triggered directly on records.
    """
    _name = 'report.installment_management.report_incharge_commission'
    _description = 'In-charge Commission Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        docs = self.env['commission.record'].browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'commission.record',
            'docs': docs,
            'date_from': data.get('date_from'),
            'date_to': data.get('date_to'),
        }
