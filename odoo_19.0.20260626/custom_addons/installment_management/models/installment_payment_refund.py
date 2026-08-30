# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class InstallmentPaymentRefund(models.Model):
    _name = 'installment.payment.refund'
    _description = 'Installment Payment Refund'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'refund_date desc, name desc'
    _rec_name = 'name'

    name = fields.Char(
        string='Refund Number',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        tracking=True
    )

    receipt_id = fields.Many2one(
        'installment.payment.receipt',
        string='Original Receipt',
        required=True,
        ondelete='restrict',
        tracking=True
    )
    schedule_id = fields.Many2one(
        related='receipt_id.schedule_id',
        string='Installment Schedule',
        store=True,
        readonly=True
    )
    plan_id = fields.Many2one(
        related='receipt_id.plan_id',
        string='Installment Plan',
        store=True,
        readonly=True
    )
    partner_id = fields.Many2one(
        related='receipt_id.partner_id',
        string='Customer',
        store=True,
        readonly=True
    )

    refund_date = fields.Date(
        string='Refund Date',
        required=True,
        default=fields.Date.today,
        tracking=True
    )
    amount = fields.Monetary(
        string='Refund Amount',
        required=True,
        tracking=True
    )
    reason = fields.Text(
        string='Refund Reason',
        required=True,
        tracking=True
    )

    # Accounting
    journal_entry_id = fields.Many2one(
        'account.move',
        string='Credit Note',
        readonly=True,
        copy=False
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
            ('cancelled', 'Cancelled')
        ],
        string='Status',
        default='draft',
        required=True,
        readonly=True,
        tracking=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('installment.payment.refund') or _('New')
        return super(InstallmentPaymentRefund, self).create(vals_list)

    def action_confirm(self):
        """Confirm refund and reverse payment"""
        self.ensure_one()

        if self.state != 'draft':
            raise UserError(_('Only draft refunds can be confirmed.'))
        # Defense in depth (v19.0.2.1.37): the wizard already checks these,
        # but this model's own create/write ACL allows a caller to bypass
        # the wizard entirely — a negative amount here would INCREASE
        # schedule.paid_amount below (fabricating a payment), and nothing
        # else stops a receipt from being refunded twice.
        if self.currency_id.compare_amounts(self.amount, 0.0) <= 0:
            raise UserError(_('Refund amount must be greater than zero.'))
        if self.receipt_id.is_refunded:
            raise UserError(_('Receipt %s has already been refunded.') % self.receipt_id.name)

        # Update receipt
        self.receipt_id.write({
            'is_refunded': True,
            'refund_id': self.id,
            'state': 'refunded'
        })

        # Reverse payment on schedule
        schedule = self.schedule_id
        new_paid_amount = schedule.paid_amount - self.amount

        vals = {'paid_amount': max(new_paid_amount, 0)}

        # Update state
        if new_paid_amount <= 0:
            vals['state'] = 'pending'
            vals['paid_date'] = False
        elif new_paid_amount < schedule.amount:
            vals['state'] = 'partial'

        schedule.write(vals)

        # Update refund state
        self.write({'state': 'confirmed'})

        # Post messages
        self.message_post(body=_('Refund confirmed and payment reversed.'))
        self.plan_id.message_post(
            body=_('Refund of %s %s processed for Installment #%s\nReason: %s') % (
                self.amount,
                self.currency_id.symbol,
                schedule.installment_number,
                self.reason
            ),
            subject=_('Payment Refunded')
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Refund processed successfully!'),
                'type': 'success',
            }
        }

    def action_cancel(self):
        """Cancel refund"""
        self.ensure_one()

        if self.state == 'confirmed':
            raise UserError(_('Cannot cancel a confirmed refund.'))

        self.write({'state': 'cancelled'})
        self.message_post(body=_('Refund cancelled.'))
