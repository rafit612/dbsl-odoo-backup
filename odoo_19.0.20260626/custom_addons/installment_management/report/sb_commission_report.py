# -*- coding: utf-8 -*-

from odoo import api, models


class SbCommissionReport(models.AbstractModel):
    """Rendering context for the Special Bonus PDF.

    Guarantees date_from/date_to always exist in the template context: they
    are set when printed through the date-range wizard and False when the
    report is triggered directly on records.
    """
    _name = 'report.installment_management.report_sb_commission'
    _description = 'Special Bonus Report'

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
