# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class CommissionWithdrawalWizard(models.TransientModel):
    _name = 'commission.withdrawal.wizard'
    _description = 'Commission Withdrawal Wizard'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        domain="[('job_id.enable_commission', '=', True)]",
    )
    available_amount = fields.Monetary(
        string='Available Amount',
        compute='_compute_available_amount',
        currency_field='currency_id',
    )
    withdrawal_amount = fields.Monetary(
        string='Withdrawal Amount',
        required=True,
        currency_field='currency_id',
    )
    payment_date = fields.Date(
        string='Payment Date',
        default=fields.Date.today,
    )
    auto_pay = fields.Boolean(
        string='Auto Create Invoice',
        default=True,
        help='Automatically create and link an invoice for this withdrawal',
    )
    notes = fields.Text(string='Notes')
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
    )

    @api.depends('employee_id')
    def _compute_available_amount(self):
        for record in self:
            if record.employee_id:
                approved_commissions = self.env['commission.record'].search([
                    ('employee_id', '=', record.employee_id.id),
                    ('state', '=', 'approved'),
                    ('withdrawal_id', '=', False),
                ])
                record.available_amount = sum(approved_commissions.mapped('commission_amount'))
            else:
                record.available_amount = 0.0

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        if self.employee_id:
            self.withdrawal_amount = self.available_amount

    def action_create_withdrawal(self):
        self.ensure_one()

        if self.withdrawal_amount <= 0:
            raise ValidationError(_('Withdrawal amount must be greater than zero.'))
        if self.withdrawal_amount > self.available_amount:
            raise ValidationError(
                _('Withdrawal amount (%.2f) exceeds available balance (%.2f).')
                % (self.withdrawal_amount, self.available_amount)
            )

        # Create withdrawal in approved state (admin bypass)
        withdrawal = self.env['commission.withdrawal'].create({
            'employee_id': self.employee_id.id,
            'withdrawal_type': 'partial' if self.withdrawal_amount < self.available_amount else 'full',
            'withdrawal_amount': self.withdrawal_amount,
            'payment_date': self.payment_date,
            'notes': self.notes,
            'state': 'draft',
        })

        # Submit and approve immediately (admin action)
        withdrawal.state = 'submitted'
        withdrawal.action_approve()

        # Auto-create invoice if requested
        if self.auto_pay and not withdrawal.invoice_id:
            withdrawal.action_create_invoice()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Commission Withdrawal'),
            'res_model': 'commission.withdrawal',
            'res_id': withdrawal.id,
            'view_mode': 'form',
            'target': 'current',
        }
