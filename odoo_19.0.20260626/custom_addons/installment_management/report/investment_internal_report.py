# -*- coding: utf-8 -*-

from odoo import _, api, models
from odoo.exceptions import AccessError


class InvestmentInternalReport(models.AbstractModel):
    """Rendering context + hard permission gate for the internal investment sheet.

    `group_ids` on the ir.actions.report only hides the entry from the Print
    menu — it does NOT stop someone hitting /report/pdf/<name>/<id> directly,
    and a plain salesman can read investment.record, so model ACLs would let
    the render through. This sheet exposes the funding journal, the bank/MFS
    payment details, the amount split and every employee's commission, so it
    gets an explicit server-side check as well.
    """
    _name = 'report.installment_management.report_investment_record_internal'
    _description = 'Investment Internal Sheet'

    _ALLOWED_GROUPS = (
        'installment_management.group_investment_manager',
        'installment_management.group_installment_manager',
    )

    @api.model
    def _get_report_values(self, docids, data=None):
        if not any(self.env.user.has_group(g) for g in self._ALLOWED_GROUPS):
            raise AccessError(_(
                'The internal investment sheet contains banking and commission '
                'detail and is restricted to Investment/Installment Managers and '
                'Administrators. Use the client copy ("Print (Client)") instead.'
            ))
        docs = self.env['investment.record'].browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'investment.record',
            'docs': docs,
        }
