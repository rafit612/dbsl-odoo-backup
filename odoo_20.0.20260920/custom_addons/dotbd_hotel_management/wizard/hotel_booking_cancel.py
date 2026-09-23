# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HotelBookingCancel(models.TransientModel):
    """Cancel a booking and decide what to give back.

    The refund is a human decision, not a formula: how much a guest gets back
    depends on how close to arrival they cancelled and how the conversation
    went. So the wizard suggests an amount from the policy and lets whoever is
    on the phone override it, then records the reasoning on the chatter.
    """

    _name = 'hotel.booking.cancel'
    _description = 'Cancel Booking'

    booking_id = fields.Many2one('hotel.booking', required=True, readonly=True)
    currency_id = fields.Many2one(
        related='booking_id.currency_id', readonly=True,
    )
    guest_name = fields.Char(related='booking_id.guest_name', readonly=True)
    arrival = fields.Datetime(related='booking_id.arrival', readonly=True)
    amount_total = fields.Monetary(
        related='booking_id.amount_total', readonly=True,
    )
    amount_paid = fields.Monetary(
        related='booking_id.amount_paid', readonly=True,
    )
    days_to_arrival = fields.Integer(compute='_compute_days_to_arrival')

    reason = fields.Selection(
        [
            ('guest_request', 'Guest asked to cancel'),
            ('no_payment', 'Deposit never arrived'),
            ('hotel_overbooked', 'Hotel could not honour it'),
            ('force_majeure', 'Weather or force majeure'),
            ('duplicate', 'Duplicate booking'),
            ('other', 'Other'),
        ],
        default='guest_request', required=True,
    )
    note = fields.Text(string='Explanation', required=True)

    refund_percent = fields.Float(
        string='Refund %', compute='_compute_refund_percent',
        store=True, readonly=False,
        help="Share of what the guest has already paid that goes back to them.",
    )
    refund_amount = fields.Monetary(compute='_compute_refund_amount', store=True)
    create_credit_note = fields.Boolean(
        default=True,
        help="Raise a credit note for the refunded amount. Leave off when the "
             "money is being returned outside Odoo and reconciled by hand.",
    )
    release_rooms = fields.Boolean(
        default=True,
        help="Return the rooms to availability immediately.",
    )

    @api.depends('booking_id.arrival')
    def _compute_days_to_arrival(self):
        today = fields.Date.context_today(self)
        for wizard in self:
            arrival = wizard.booking_id.arrival_date
            wizard.days_to_arrival = (arrival - today).days if arrival else 0

    @api.depends('days_to_arrival', 'reason')
    def _compute_refund_percent(self):
        """Suggest a refund. Staff are expected to override it."""
        for wizard in self:
            if wizard.reason in ('hotel_overbooked', 'duplicate'):
                # The hotel's own fault; give everything back.
                wizard.refund_percent = 100.0
            elif wizard.reason == 'no_payment':
                wizard.refund_percent = 0.0
            elif wizard.reason == 'force_majeure':
                wizard.refund_percent = 100.0
            elif wizard.days_to_arrival >= 7:
                wizard.refund_percent = 100.0
            elif wizard.days_to_arrival >= 3:
                wizard.refund_percent = 50.0
            else:
                wizard.refund_percent = 0.0

    @api.depends('refund_percent', 'amount_paid')
    def _compute_refund_amount(self):
        for wizard in self:
            wizard.refund_amount = (
                wizard.amount_paid * (wizard.refund_percent or 0.0) / 100.0
            )

    @api.constrains('refund_percent')
    def _check_refund_percent(self):
        for wizard in self:
            if not 0.0 <= wizard.refund_percent <= 100.0:
                raise ValidationError(self.env._(
                    "The refund must be between 0 and 100 percent."
                ))

    def action_cancel_booking(self):
        self.ensure_one()
        booking = self.booking_id
        if booking.state in ('cancelled', 'done'):
            raise UserError(self.env._(
                "%(name)s is already %(state)s.",
                name=booking.name, state=booking.state,
            ))

        credit_note = self.env['account.move']
        if self.create_credit_note and self.refund_amount > 0:
            credit_note = self._create_credit_note()

        booking.write({
            'state': 'cancelled',
            'cancel_reason': self.note,
            'refund_percent': self.refund_percent,
            'refund_amount': self.refund_amount,
            'cancelled_on': fields.Datetime.now(),
        })

        if self.release_rooms:
            booking._release_room_status()
        booking._expire_entitlements()

        reason_labels = dict(self._fields['reason'].selection)
        booking.message_post(body=self.env._(
            "Cancelled by %(user)s. Reason: %(reason)s. %(note)s "
            "Refund: %(pct)s%% of %(paid)s = %(amount)s.",
            user=self.env.user.name,
            reason=reason_labels.get(self.reason, ''),
            note=self.note,
            pct=round(self.refund_percent, 2),
            paid=self.amount_paid,
            amount=self.refund_amount,
        ))
        return {'type': 'ir.actions.act_window_close'}

    def _create_credit_note(self):
        """Credit the guest for the agreed refund."""
        self.ensure_one()
        booking = self.booking_id
        product = booking.property_id.deposit_product_id
        if not product:
            raise UserError(self.env._(
                "Configure a deposit product on %(prop)s before refunding.",
                prop=booking.property_id.name,
            ))
        move = self.env['account.move'].create({
            'move_type': 'out_refund',
            'partner_id': booking._get_invoice_partner().id,
            'invoice_origin': booking.name,
            'invoice_date': fields.Date.context_today(self),
            'currency_id': booking.currency_id.id,
            'narration': self.env._(
                "Cancellation refund for booking %(ref)s: %(pct)s%% of "
                "%(paid)s. %(note)s",
                ref=booking.name, pct=round(self.refund_percent, 2),
                paid=self.amount_paid, note=self.note,
            ),
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id,
                'name': self.env._(
                    "Refund for cancelled booking %(ref)s", ref=booking.name,
                ),
                'quantity': 1.0,
                'price_unit': self.refund_amount,
            })],
        })
        booking.invoice_ids = [(4, move.id)]
        return move
