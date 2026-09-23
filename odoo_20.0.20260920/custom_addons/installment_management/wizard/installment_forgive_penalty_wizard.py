# -*- coding: utf-8 -*-

from odoo import models, fields, _


class InstallmentForgivePenaltyWizard(models.TransientModel):
    _name = 'installment.forgive.penalty.wizard'
    _description = 'Forgive Penalty Wizard'

    schedule_id = fields.Many2one(
        'installment.schedule',
        string='Installment',
        required=True,
        readonly=True
    )
    late_fee = fields.Monetary(
        related='schedule_id.late_fee',
        string='Penalty Amount',
        readonly=True
    )
    reason = fields.Text(
        string='Forgiveness Reason',
        required=True
    )
    currency_id = fields.Many2one(
        related='schedule_id.currency_id',
        readonly=True
    )

    def action_confirm_forgiveness(self):
        """Confirm penalty forgiveness"""
        self.ensure_one()

        self.schedule_id.write({
            'late_fee': 0.0,
            'late_fee_forgiven': True,
            'forgiveness_reason': self.reason,
            'forgiven_by': self.env.user.id,
            'forgiven_date': fields.Date.today(),
        })

        self.schedule_id.plan_id.message_post(
            body=_('Penalty of %s %s forgiven for Installment #%s\nReason: %s\nBy: %s') % (
                self.late_fee,
                self.currency_id.symbol,
                self.schedule_id.installment_number,
                self.reason,
                self.env.user.name
            ),
            subject=_('Penalty Forgiven')
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Penalty forgiven successfully!'),
                'type': 'success',
            }
        }
