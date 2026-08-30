# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class InstallmentRefundWizard(models.TransientModel):
    _name = 'installment.refund.wizard'
    _description = 'Installment Refund Wizard'

    receipt_id = fields.Many2one(
        'installment.payment.receipt',
        string='Receipt',
        required=True,
        readonly=True
    )
    amount = fields.Monetary(
        string='Refund Amount',
        required=True
    )
    reason = fields.Text(
        string='Refund Reason',
        required=True
    )
    currency_id = fields.Many2one(
        related='receipt_id.currency_id',
        string='Currency',
        readonly=True
    )

    def action_confirm_refund(self):
        """Process refund"""
        self.ensure_one()

        if self.amount <= 0:
            raise UserError(_('Refund amount must be greater than zero.'))
        if self.amount > self.receipt_id.amount:
            raise UserError(_('Refund amount cannot exceed receipt amount.'))
        if self.receipt_id.is_refunded:
            raise UserError(_('Receipt %s has already been refunded.') % self.receipt_id.name)

        # Create refund record
        refund = self.env['installment.payment.refund'].create({
            'receipt_id': self.receipt_id.id,
            'amount': self.amount,
            'reason': self.reason,
        })

        # Confirm refund
        refund.action_confirm()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Refund processed successfully!'),
                'type': 'success',
            }
        }
