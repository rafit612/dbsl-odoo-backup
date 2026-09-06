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

    def action_check_out(self):
        self.ensure_one()
        booking = self.booking_id
        if booking.state != 'checked_in':
            raise UserError(self.env._(
                "%(name)s is not checked in.", name=booking.name,
            ))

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
