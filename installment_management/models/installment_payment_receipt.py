# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class InstallmentPaymentReceipt(models.Model):
    """Installment Payment Receipt (DEPRECATED).

    .. deprecated:: 19.0.2.0.0
        This model is kept for backwards compatibility only.
        New payment recording should use ``action_record_payment_hybrid``
        on installment schedules, which creates ``account.payment`` records
        directly via Odoo core.  No new receipts should be created through
        this model.
    """
    _name = 'installment.payment.receipt'
    _description = 'Installment Payment Receipt (Legacy)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'payment_date desc, name desc'
    _rec_name = 'name'

    name = fields.Char(
        string='Receipt Number',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        tracking=True
    )

    schedule_id = fields.Many2one(
        'installment.schedule',
        string='Installment Schedule',
        required=True,
        ondelete='restrict',
        tracking=True
    )
    plan_id = fields.Many2one(
        related='schedule_id.plan_id',
        string='Installment Plan',
        store=True,
        readonly=True
    )
    partner_id = fields.Many2one(
        related='schedule_id.partner_id',
        string='Customer',
        store=True,
        readonly=True
    )

    payment_date = fields.Date(
        string='Payment Date',
        required=True,
        default=fields.Date.today,
        tracking=True
    )
    amount = fields.Monetary(
        string='Amount Paid',
        required=True,
        tracking=True
    )
    payment_method = fields.Selection(
        [
            ('cash', 'Cash'),
            ('bank_transfer', 'Bank Transfer'),
            ('check', 'Check'),
            ('credit_card', 'Credit Card'),
            ('bkash', 'bKash'),
            ('nagad', 'Nagad'),
            ('rocket', 'Rocket'),
            ('upay', 'Upay'),
            ('online', 'Online Payment'),
            ('other', 'Other')
        ],
        string='Payment Method',
        required=True,
        tracking=True
    )
    payment_reference = fields.Char(
        string='Payment Reference',
        help='Transaction ID, Check number, etc.',
        tracking=True
    )

    notes = fields.Text(string='Notes')

    # Refund Information
    is_refunded = fields.Boolean(
        string='Refunded',
        default=False,
        readonly=True,
        tracking=True
    )
    refund_id = fields.Many2one(
        'installment.payment.refund',
        string='Refund',
        readonly=True,
        ondelete='restrict'
    )
    refund_date = fields.Date(
        related='refund_id.refund_date',
        string='Refund Date',
        readonly=True
    )

    # Accounting
    journal_entry_id = fields.Many2one(
        'account.move',
        string='Journal Entry',
        readonly=True,
        copy=False
    )
    payment_id = fields.Many2one(
        'account.payment',
        string='Odoo Payment',
        readonly=True,
        copy=False,
        help='Link to Odoo payment record for reconciliation'
    )

    # Currency and Company
    currency_id = fields.Many2one(
        related='plan_id.currency_id',
        string='Currency',
        readonly=True
    )
    company_id = fields.Many2one(
        related='plan_id.company_id',
        string='Company',
        readonly=True
    )

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('refunded', 'Refunded'),
            ('cancelled', 'Cancelled')
        ],
        string='Status',
        default='confirmed',
        required=True,
        readonly=True,
        tracking=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('installment.payment.receipt') or _('New')
        return super(InstallmentPaymentReceipt, self).create(vals_list)

    def action_refund(self):
        """Open refund wizard"""
        self.ensure_one()

        if self.is_refunded:
            raise UserError(_('This receipt has already been refunded.'))

        if self.state == 'cancelled':
            raise UserError(_('Cannot refund a cancelled receipt.'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Refund Payment'),
            'res_model': 'installment.refund.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_receipt_id': self.id,
                'default_amount': self.amount,
            }
        }

    def action_cancel(self):
        """Cancel receipt"""
        self.ensure_one()

        if self.is_refunded:
            raise UserError(_('Cannot cancel a refunded receipt.'))

        self.write({'state': 'cancelled'})
        self.message_post(body=_('Receipt cancelled.'))
