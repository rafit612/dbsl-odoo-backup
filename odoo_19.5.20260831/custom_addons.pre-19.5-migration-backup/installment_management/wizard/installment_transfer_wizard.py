# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class InstallmentTransferWizard(models.TransientModel):
    """Wizard to transfer an active installment plan from one customer to another.

    Unlike resale (cancel + new plan), transfer keeps the SAME plan and reassigns
    the customer. Already-paid amounts are recorded as either refundable to the
    old customer or carried forward to the new customer's balance.

    Flow:
    1. User clicks "Transfer" on an active plan → opens this wizard.
    2. Wizard updates partner_id, logs audit trail in transfer_history_ids.
    3. The old customer's paid amount is held as refund_pending_amount_old_customer.
    """
    _name = 'installment.transfer.wizard'
    _description = 'Transfer Plan Wizard'

    plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        required=True,
        readonly=True,
    )
    from_partner_id = fields.Many2one(
        'res.partner',
        string='Current Customer',
        readonly=True,
    )
    to_partner_id = fields.Many2one(
        'res.partner',
        string='New Customer',
        required=True,
        domain=[('customer_rank', '>', 0)],
    )
    reason = fields.Text(
        string='Reason for Transfer',
        required=True,
    )
    amount_already_paid = fields.Monetary(
        string='Amount Already Paid',
        currency_field='currency_id',
        compute='_compute_amount_already_paid',
        readonly=True,
        help='Total amount the current customer has already paid.',
    )
    amount_to_refund = fields.Monetary(
        string='Amount to Refund',
        currency_field='currency_id',
        default=0.0,
        help='Amount to be refunded to the old customer (per company policy). '
             'The remainder carries forward to the new customer.',
    )
    amount_carried_forward = fields.Monetary(
        string='Amount Carried Forward',
        currency_field='currency_id',
        compute='_compute_amount_carried_forward',
        readonly=True,
        help='Payments that count toward the new customer\'s balance.',
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='plan_id.currency_id',
        readonly=True,
    )

    @api.depends('plan_id')
    def _compute_amount_already_paid(self):
        for wiz in self:
            plan = wiz.plan_id
            if not plan:
                wiz.amount_already_paid = 0.0
                continue
            # Sum of paid payment structures
            paid_structures = sum(
                plan.payment_structure_ids.filtered('is_paid').mapped('amount')
            )
            # Sum of paid installment schedules
            paid_schedules = sum(
                plan.installment_schedule_ids.filtered(
                    lambda s: s.state == 'paid'
                ).mapped('paid_amount')
            )
            wiz.amount_already_paid = paid_structures + paid_schedules

    @api.depends('amount_already_paid', 'amount_to_refund')
    def _compute_amount_carried_forward(self):
        for wiz in self:
            wiz.amount_carried_forward = max(
                (wiz.amount_already_paid or 0.0) - (wiz.amount_to_refund or 0.0), 0.0
            )

    def action_transfer(self):
        """Execute the plan transfer."""
        self.ensure_one()
        plan = self.plan_id

        if plan.state not in ('confirmed', 'in_progress'):
            raise UserError(_('Only confirmed or in-progress plans can be transferred.'))

        if self.to_partner_id == self.from_partner_id:
            raise UserError(_('New customer must be different from the current customer.'))

        if self.amount_to_refund < 0:
            raise UserError(_('Refund amount cannot be negative.'))

        if self.amount_to_refund > self.amount_already_paid:
            raise UserError(_(
                'Refund amount (%(refund)s) cannot exceed the amount already paid (%(paid)s).'
            ) % {
                'refund': self.amount_to_refund,
                'paid': self.amount_already_paid,
            })

        old_partner = self.from_partner_id

        # Create transfer history record
        self.env['installment.plan.transfer'].create({
            'plan_id': plan.id,
            'from_partner_id': old_partner.id,
            'to_partner_id': self.to_partner_id.id,
            'amount_already_paid': self.amount_already_paid,
            'amount_refunded_to_old': self.amount_to_refund,
            'amount_transferred': self.amount_carried_forward,
            'reason': self.reason,
        })

        # Update plan
        plan.write({
            'partner_id': self.to_partner_id.id,
            'refund_pending_amount_old_customer': self.amount_to_refund,
        })

        # Log message
        plan.message_post(
            body=_(
                '🔁 Plan transferred to new customer.<br/>'
                'From: %(from)s<br/>'
                'To: %(to)s<br/>'
                'Already Paid: %(paid)s %(currency)s<br/>'
                'Refund to Old Customer: %(refund)s %(currency)s<br/>'
                'Carried Forward: %(carry)s %(currency)s<br/>'
                'Reason: %(reason)s'
            ) % {
                'from': old_partner.name,
                'to': self.to_partner_id.name,
                'paid': self.amount_already_paid,
                'refund': self.amount_to_refund,
                'carry': self.amount_carried_forward,
                'currency': plan.currency_id.symbol,
                'reason': self.reason,
            },
            subject=_('Plan Transferred'),
        )

        return {'type': 'ir.actions.act_window_close'}
