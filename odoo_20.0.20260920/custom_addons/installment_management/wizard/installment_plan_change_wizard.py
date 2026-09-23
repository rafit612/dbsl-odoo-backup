# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class InstallmentPlanChangeWizard(models.TransientModel):
    _name = 'installment.plan.change.wizard'
    _description = 'Change Installment Plan Wizard'

    plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        required=True,
        readonly=True
    )

    # Old values (readonly)
    old_duration = fields.Integer(
        string='Current Duration',
        related='plan_id.installment_months',
        readonly=True
    )
    old_interest_rate = fields.Float(
        string='Current Interest Rate',
        related='plan_id.interest_rate',
        readonly=True
    )
    old_down_payment = fields.Monetary(
        string='Current Down Payment',
        related='plan_id.down_payment',
        readonly=True
    )
    old_monthly_installment = fields.Monetary(
        string='Current Monthly Installment',
        related='plan_id.monthly_installment',
        readonly=True
    )

    # New values
    new_duration_type = fields.Selection(
        [
            ('3', '3 Months'),
            ('6', '6 Months'),
            ('12', '12 Months'),
            ('24', '24 Months'),
            ('36', '36 Months'),
            ('custom', 'Custom Duration')
        ],
        string='New Duration',
        required=True
    )
    new_custom_duration = fields.Integer(string='Custom Duration (Months)')
    new_interest_rate = fields.Float(string='New Interest Rate (%)', required=True)
    new_down_payment = fields.Monetary(string='New Down Payment', required=True)

    # Calculated new values
    new_monthly_installment = fields.Monetary(
        string='New Monthly Installment',
        compute='_compute_new_values',
        readonly=True
    )
    new_total_payable = fields.Monetary(
        string='New Total Payable',
        compute='_compute_new_values',
        readonly=True
    )

    currency_id = fields.Many2one(
        related='plan_id.currency_id',
        string='Currency',
        readonly=True
    )

    @api.depends('new_duration_type', 'new_custom_duration', 'new_interest_rate', 'new_down_payment')
    def _compute_new_values(self):
        for wizard in self:
            # Calculate new duration
            if wizard.new_duration_type == 'custom':
                duration = wizard.new_custom_duration or 0
            else:
                duration = int(wizard.new_duration_type) if wizard.new_duration_type else 0

            if duration > 0:
                financed = wizard.plan_id.total_amount - wizard.new_down_payment
                if wizard.new_interest_rate > 0:
                    # Using reducing balance (EMI)
                    monthly_rate = wizard.new_interest_rate / 100 / 12
                    emi = financed * monthly_rate * ((1 + monthly_rate) ** duration) / (((1 + monthly_rate) ** duration) - 1)
                    wizard.new_monthly_installment = round(emi, 2)
                else:
                    wizard.new_monthly_installment = round(financed / duration, 2)

                wizard.new_total_payable = (wizard.new_monthly_installment * duration) + wizard.new_down_payment
            else:
                wizard.new_monthly_installment = 0.0
                wizard.new_total_payable = 0.0

    def action_apply_changes(self):
        """Apply changes to plan"""
        self.ensure_one()

        if self.plan_id.state not in ['draft', 'confirmed']:
            raise UserError(_('Cannot change plans that are in progress or completed.'))

        # Apply changes
        duration = self.new_custom_duration if self.new_duration_type == 'custom' else int(self.new_duration_type)

        self.plan_id.write({
            'duration_type': self.new_duration_type,
            'custom_duration': self.new_custom_duration,
            'interest_rate': self.new_interest_rate,
            'down_payment': self.new_down_payment,
        })

        # Recalculate schedule
        self.plan_id.installment_schedule_ids.unlink()
        self.plan_id._generate_installment_schedule()

        # Log change
        self.plan_id.message_post(
            body=_(
                '═══════════════════════════════════════\n'
                'INSTALLMENT PLAN MODIFIED\n'
                '═══════════════════════════════════════\n'
                'Old Duration: %s months → New: %s months\n'
                'Old Interest Rate: %s%% → New: %s%%\n'
                'Old Down Payment: %s → New: %s\n'
                'Old Monthly: %s → New: %s\n'
                '═══════════════════════════════════════'
            ) % (
                self.old_duration, duration,
                self.old_interest_rate, self.new_interest_rate,
                self.old_down_payment, self.new_down_payment,
                self.old_monthly_installment, self.new_monthly_installment
            ),
            subject=_('Plan Modified')
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Installment plan updated successfully!'),
                'type': 'success',
            }
        }
