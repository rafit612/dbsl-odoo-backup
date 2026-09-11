# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class HotelCheckOut(models.TransientModel):
    """The checkout conversation, in one screen.

    Checkout is the moment every loose end has to be tied: an overstay to
    price, laundry that came back an hour ago, a minibar to count, and one bill
    to hand over. The wizard shows what is outstanding before anything is
    posted, so the guest is told the number once rather than twice.
    """

    _name = 'hotel.check.out'
    _description = 'Check Out Guest'

    booking_id = fields.Many2one('hotel.booking', required=True, readonly=True)
    currency_id = fields.Many2one(
        related='booking_id.currency_id', readonly=True,
    )
    guest_name = fields.Char(related='booking_id.guest_name', readonly=True)
    room_names = fields.Char(related='booking_id.room_names', readonly=True)
    folio_id = fields.Many2one(related='booking_id.folio_id', readonly=True)

    scheduled_checkout = fields.Datetime(
        related='booking_id.departure', readonly=True,
    )
    checkout_time = fields.Datetime(
        required=True, default=lambda self: fields.Datetime.now(),
        help="The actual time the guest is leaving. Any overstay past the "
             "grace period is priced from this.",
    )
    overstay_hours = fields.Float(compute='_compute_overstay', readonly=True)
    late_charge_preview = fields.Char(compute='_compute_overstay', readonly=True)

    amount_total = fields.Monetary(
        related='folio_id.amount_total', readonly=True,
    )
    amount_paid = fields.Monetary(related='folio_id.amount_paid', readonly=True)
    amount_to_invoice = fields.Monetary(
        related='folio_id.amount_to_invoice', readonly=True,
    )
    balance_due = fields.Monetary(related='folio_id.balance_due', readonly=True)

    pending_line_ids = fields.Many2many(
        'hotel.folio.line', compute='_compute_pending_lines',
        string='Unbilled Charges',
    )
    open_service_warning = fields.Char(compute='_compute_open_services')

    create_invoice = fields.Boolean(
        string='Raise the Final Invoice', default=True,
    )
    open_housekeeping = fields.Boolean(
        string='Queue Housekeeping', default=True,
        help="Create a checkout clean task for each room, so the front desk "
             "can see when it becomes sellable again.",
    )
    note = fields.Text()

    # --- the unpaid-balance gate --------------------------------------------
    # Front desk cannot wave a guest through with money still owed; only a
    # manager can, and only by ticking this and saying why, so the override
    # is a deliberate act on the chatter rather than a habit.
    can_force_checkout = fields.Boolean(
        compute='_compute_can_force_checkout',
        help="Whether the current user is allowed to check out over an "
             "unpaid balance at all.",
    )
    force_checkout = fields.Boolean(
        string='Check out anyway',
        help="Overrides the unpaid-balance block. Recorded on the booking "
             "with the reason below.",
    )
    force_reason = fields.Char(string='Reason for overriding')

    @api.depends_context('uid')
    def _compute_can_force_checkout(self):
        allowed = self.env.user.has_group(
            'dotbd_hotel_management.group_hotel_manager'
        ) or self.env.user.has_group('dotbd_hotel_management.group_hotel_admin')
        for wizard in self:
            wizard.can_force_checkout = allowed

    @api.depends('checkout_time', 'booking_id')
    def _compute_overstay(self):
        for wizard in self:
            booking = wizard.booking_id
            prop = booking.property_id
            if not (booking.departure and wizard.checkout_time and prop):
                wizard.overstay_hours = 0.0
                wizard.late_charge_preview = ''
                continue
            due = booking._with_time(booking.departure, prop.checkout_time)
            hours = (wizard.checkout_time - due).total_seconds() / 3600.0
            wizard.overstay_hours = max(hours, 0.0)

            billable = hours - (prop.late_checkout_grace_hours or 0.0)
            if prop.late_checkout_mode == 'none':
                wizard.late_charge_preview = self.env._(
                    "Late checkout is never charged at this property."
                )
            elif billable <= 0:
                wizard.late_charge_preview = self.env._(
                    "Within the %(grace)s hour grace period. No charge.",
                    grace=prop.late_checkout_grace_hours,
                )
            elif prop.late_checkout_mode == 'hourly':
                wizard.late_charge_preview = self.env._(
                    "%(hours)s billable hour(s) at %(rate)s each.",
                    hours=int(-(-billable // 1)), rate=prop.late_checkout_rate,
                )
            elif prop.late_checkout_mode == 'half_day':
                wizard.late_charge_preview = (
                    self.env._("Half day of the nightly rate.")
                    if billable <= prop.late_checkout_half_day_hours
                    else self.env._("A full extra night.")
                )
            else:
                wizard.late_charge_preview = self.env._("A full extra night.")

    @api.depends('folio_id.line_ids.payment_state')
    def _compute_pending_lines(self):
        for wizard in self:
            wizard.pending_line_ids = wizard.folio_id.line_ids.filtered(
                lambda l: l.payment_state == 'to_invoice'
            )

    @api.depends('booking_id')
    def _compute_open_services(self):
        """Warn about services still in flight.

        Laundry that has not come back is the classic one: the guest leaves,
        the shirts arrive an hour later, and nobody can bill them.
        """
        for wizard in self:
            booking = wizard.booking_id
            warnings = []

            laundry = self.env['hotel.laundry.order'].search_count([
                ('booking_id', '=', booking.id),
                ('state', 'in', ('draft', 'collected', 'processing', 'ready')),
            ])
            if laundry:
                warnings.append(self.env._(
                    "%(n)s laundry order(s) not yet delivered", n=laundry,
                ))

            transport = self.env['hotel.transport.request'].search_count([
                ('booking_id', '=', booking.id),
                ('state', 'in', ('draft', 'confirmed', 'dispatched')),
            ])
            if transport:
                warnings.append(self.env._(
                    "%(n)s transport request(s) still open", n=transport,
                ))

            wizard.open_service_warning = "; ".join(warnings)

    def _check_balance_gate(self):
        """Refuse to check out over an unpaid balance, unless overridden.

        Checked server side regardless of what the client sent: the checkbox
        is only shown to a manager in the view, but a client is not a trust
        boundary, so the group is re-verified here before the override is
        honoured.
        """
        booking = self.booking_id
        balance = booking.folio_id.balance_due if booking.folio_id else 0.0
        if balance <= 0.01:
            return

        formatted_balance = self.env['ir.qweb.field.monetary'].value_to_html(
            balance, {'display_currency': booking.currency_id},
        )
        if not self.force_checkout:
            raise UserError(self.env._(
                "%(name)s still owes %(amount)s. Settle the balance, or ask "
                "a manager to check out anyway.",
                name=booking.name, amount=formatted_balance,
            ))
        if not (
            self.env.user.has_group('dotbd_hotel_management.group_hotel_manager')
            or self.env.user.has_group('dotbd_hotel_management.group_hotel_admin')
        ):
            raise UserError(self.env._(
                "Only a manager can check out %(name)s with an unpaid "
                "balance.", name=booking.name,
            ))
        if not (self.force_reason or '').strip():
            raise UserError(self.env._(
                "Say why %(name)s is checking out with %(amount)s still "
                "owed — it goes on the record.",
                name=booking.name, amount=formatted_balance,
            ))
        booking.message_post(body=self.env._(
            "Checked out by %(user)s with %(amount)s still owed. "
            "Reason: %(reason)s",
            user=self.env.user.name, amount=formatted_balance,
            reason=self.force_reason,
        ))

    def action_check_out(self):
        self.ensure_one()
        booking = self.booking_id
        if booking.state != 'checked_in':
            raise UserError(self.env._(
                "%(name)s is not checked in.", name=booking.name,
            ))

        self._check_balance_gate()

        # Post the room nights if they have not been posted yet, so a booking
        # that was checked in before this module's charges existed still bills.
        booking._post_room_charges()

        booking.with_context(
            hotel_skip_housekeeping=not self.open_housekeeping
        )._do_check_out(checkout_time=self.checkout_time)

        if self.note:
            booking.message_post(body=self.env._(
                "Checkout note: %(note)s", note=self.note,
            ))

        booking._hotel_send_notification(
            'checkout', booking.property_id,
            email_to=booking.guest_email, mobile_to=booking.guest_mobile,
        )

        if self.create_invoice and booking.folio_id.amount_to_invoice > 0.01:
            move = booking.folio_id.action_create_invoice()
            return {
                'type': 'ir.actions.act_window',
                'name': self.env._("Final Invoice"),
                'res_model': 'account.move',
                'res_id': move.id,
                'view_mode': 'form',
            }
        return {'type': 'ir.actions.act_window_close'}
