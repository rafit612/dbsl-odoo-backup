# -*- coding: utf-8 -*-

from odoo import _, api, models
from odoo.exceptions import AccessError


class CommissionWithdrawalAdminReport(models.AbstractModel):
    """Server-side gate for the ADMIN withdrawal slip.

    `group_ids` on the ir.actions.report only removes the entry from the Print
    menu — it does not stop someone requesting
    /report/pdf/installment_management.report_withdrawal_internal/<id>
    directly, and an employee can read their own commission.withdrawal, so the
    model ACL would happily let the render through. This copy prints the gross
    earnings and the company/agency retention, which is exactly what the owner
    asked to keep away from normal employees, so it gets a real check too.

    The employee copy (report_commission_withdrawal) has no gate on purpose —
    it contains nothing an employee should not see about their own payout.
    """
    _name = 'report.installment_management.report_withdrawal_internal'
    _description = 'Commission Withdrawal Slip (Internal)'

    _ALLOWED_GROUPS = (
        'installment_management.group_investment_manager',
        'installment_management.group_installment_manager',
    )

    @api.model
    def _get_report_values(self, docids, data=None):
        if not any(self.env.user.has_group(g) for g in self._ALLOWED_GROUPS):
            raise AccessError(_(
                'The internal withdrawal slip shows gross earnings and the '
                'company/agency retention, and is restricted to Sales / '
                'Investment Managers and Administrators. Print the employee '
                'copy ("Withdrawal Slip") instead.'
            ))
        return {
            'doc_ids': docids,
            'doc_model': 'commission.withdrawal',
            'docs': self.env['commission.withdrawal'].browse(docids),
        }
