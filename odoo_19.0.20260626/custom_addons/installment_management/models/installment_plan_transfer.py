# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class InstallmentPlanTransfer(models.Model):
    """Audit trail for plan transfers from one customer to another.
    Each row records a single transfer event — who it was from, who it went to,
    how much was already paid, and how much is being refunded to the old customer.
    """
    _name = 'installment.plan.transfer'
    _description = 'Installment Plan Transfer'
    _order = 'transfer_date desc, id desc'

    plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        required=True,
        ondelete='cascade',
        index=True,
    )

    # Multi-company (v19.0.2.1.94): a transfer follows the plan transferred.
    company_id = fields.Many2one(
        'res.company', string='Company', related='plan_id.company_id',
        store=True, index=True, readonly=True)
    from_partner_id = fields.Many2one(
        'res.partner',
        string='From Customer',
        required=True,
        readonly=True,
    )
    to_partner_id = fields.Many2one(
        'res.partner',
        string='To Customer',
        required=True,
        readonly=True,
    )
    transfer_date = fields.Datetime(
        string='Transfer Date',
        required=True,
        default=fields.Datetime.now,
        readonly=True,
    )
    amount_already_paid = fields.Monetary(
        string='Amount Already Paid',
        currency_field='currency_id',
        readonly=True,
        help='Total amount the old customer had already paid before the transfer.',
    )
    amount_refunded_to_old = fields.Monetary(
        string='Amount Refunded to Old Customer',
        currency_field='currency_id',
        readonly=True,
        help='Amount to be refunded to the old customer (per policy).',
    )
    amount_transferred = fields.Monetary(
        string='Amount Carried Forward',
        currency_field='currency_id',
        readonly=True,
        help='Amount of old customer payments that carry over to the new customer.',
    )
    reason = fields.Text(string='Reason')
    done_by_id = fields.Many2one(
        'res.users',
        string='Transferred By',
        required=True,
        default=lambda self: self.env.uid,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='plan_id.currency_id',
        store=True,
        readonly=True,
    )
