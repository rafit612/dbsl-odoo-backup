# -*- coding: utf-8 -*-

from odoo import api, models


class InvestmentAmountSplitReport(models.AbstractModel):
    """Rendering context for the Amount Split PDF.

    Guarantees date_from/date_to always exist in the template context: they
    are set when printed through the date-range wizard and False when printed
    directly from the record's Print menu.
    """
    _name = 'report.installment_management.report_investment_amount_split'
    _description = 'Investment Amount Split Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        docs = self.env['investment.amount.split'].browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'investment.amount.split',
            'docs': docs,
            'date_from': data.get('date_from'),
            'date_to': data.get('date_to'),
        }
