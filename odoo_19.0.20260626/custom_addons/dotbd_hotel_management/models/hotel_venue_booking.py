# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HotelVenueBooking(models.Model):
    """A hire of a seminar room, hall or lawn.

    Kept separate from a room booking because it is sold by the hour or the day
    rather than by the night, and the customer is frequently a company with no
    stay attached at all.
    """

    _name = 'hotel.venue.booking'
    _description = 'Venue Booking'
    _inherit = ['mail.thread', 'hotel.charge.mixin', 'hotel.discount.mixin']
    _order = 'start_datetime desc, id desc'

    name = fields.Char(
        required=True, copy=False, readonly=True, index=True, default='New',
    )
    title = fields.Char(
        string='Event', required=True,
        help="What the space is being used for, shown on the day sheet.",
    )
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True,
        default=lambda self: self.env['hotel.property'].search([], limit=1),
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(
        related='property_id.currency_id', readonly=True,
    )
    venue_id = fields.Many2one(
        'hotel.venue', required=True, index=True, tracking=True,
        domain="[('property_id', '=', property_id)]",
    )
    booking_id = fields.Many2one(
        'hotel.booking', string='Guest Booking', index=True,
        help="Link to a stay when the organiser is a resident guest, so the "
             "hire lands on their folio.",
    )
    partner_id = fields.Many2one(
        'res.partner', string='Customer',
        help="Required when there is no linked stay, which is the usual case "
             "for a company hiring a seminar room for the day.",
    )
    contact_name = fields.Char()
    contact_mobile = fields.Char(index=True)

    start_datetime = fields.Datetime(required=True, tracking=True)
    stop_datetime = fields.Datetime(required=True, tracking=True)
    duration_hours = fields.Float(compute='_compute_duration', store=True)
    attendee_count = fields.Integer(default=10, required=True)

    rate_mode = fields.Selection(
        [('hourly', 'Hourly'), ('daily', 'Daily')],
        default='hourly', required=True,
    )
    price_unit = fields.Monetary(
        compute='_compute_price_unit', store=True, readonly=False,
    )
    quantity = fields.Float(compute='_compute_quantity', store=True, readonly=False)
    discount = fields.Float(string='Discount %')
    tax_ids = fields.Many2many('account.tax', string='Taxes')

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('in_progress', 'In progress'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        default='draft', required=True, tracking=True, index=True,
    )
    setup_note = fields.Text(string='Setup Requirements')
    note = fields.Text()

    _dates_ordered = models.Constraint(
        'CHECK (stop_datetime > start_datetime)',
        'A venue booking must end after it starts.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.venue.booking'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('start_datetime', 'stop_datetime')
    def _compute_duration(self):
        for booking in self:
            if booking.start_datetime and booking.stop_datetime \
                    and booking.stop_datetime > booking.start_datetime:
                delta = booking.stop_datetime - booking.start_datetime
                booking.duration_hours = delta.total_seconds() / 3600.0
            else:
                booking.duration_hours = 0.0

    @api.depends('venue_id', 'rate_mode')
    def _compute_price_unit(self):
        for booking in self:
            venue = booking.venue_id
            booking.price_unit = (
                venue.hourly_rate if booking.rate_mode == 'hourly'
                else venue.daily_rate
            )

    @api.depends('rate_mode', 'duration_hours')
    def _compute_quantity(self):
        for booking in self:
            if booking.rate_mode == 'hourly':
                booking.quantity = round(booking.duration_hours, 2)
            else:
                # Any part of a day counts as a day.
                booking.quantity = max(
                    -(-booking.duration_hours // 24) or 1, 1,
                )

    @api.depends('quantity', 'price_unit', 'discount')
    def _compute_amount_total(self):
        for booking in self:
            booking.amount_total = (
                booking.quantity * booking.price_unit
                * (1.0 - (booking.discount or 0.0) / 100.0)
            )

    @api.onchange('venue_id')
    def _onchange_venue_id(self):
        for booking in self:
            if booking.venue_id:
                booking.tax_ids = booking.venue_id.product_id.taxes_id
                if not booking.venue_id.hourly_rate:
                    booking.rate_mode = 'daily'

    @api.onchange('booking_id')
    def _onchange_booking_id(self):
        for booking in self:
            if booking.booking_id:
                booking.partner_id = (
                    booking.booking_id.corporate_partner_id
                    or booking.booking_id.partner_id
                )
                booking.contact_name = booking.booking_id.guest_name
                booking.contact_mobile = booking.booking_id.guest_mobile

    @api.constrains('attendee_count', 'venue_id')
    def _check_capacity(self):
        for booking in self:
            venue = booking.venue_id
            if venue.capacity and booking.attendee_count > venue.capacity:
                raise ValidationError(self.env._(
                    "%(venue)s seats %(cap)s, but %(asked)s attendees were "
                    "entered.",
                    venue=venue.name, cap=venue.capacity,
                    asked=booking.attendee_count,
                ))

    @api.constrains('booking_id', 'partner_id')
    def _check_customer(self):
        for booking in self:
            if not booking.booking_id and not booking.partner_id:
                raise ValidationError(self.env._(
                    "%(name)s needs either a linked stay or a customer, so the "
                    "hire can be invoiced.", name=booking.name,
                ))

    @api.constrains('discount')
    def _check_discount(self):
        for booking in self:
            if not 0.0 <= booking.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A discount must be between 0 and 100 percent."
                ))

    def action_confirm(self):
        for booking in self:
            if not booking.venue_id.is_available(
                booking.start_datetime, booking.stop_datetime,
                exclude_booking=booking,
            ):
                raise UserError(self.env._(
                    "%(venue)s is already booked over that period.",
                    venue=booking.venue_id.name,
                ))
        self.write({'state': 'confirmed'})
        return True

    def action_start(self):
        self.write({'state': 'in_progress'})
        return True

    def action_done(self):
        self.write({'state': 'done'})
        for booking in self:
            if not booking.is_charged:
                booking.action_settle()
        return True

    def action_cancel(self):
        for booking in self:
            if booking.is_charged:
                raise UserError(self.env._(
                    "%(name)s has been billed. Raise a credit note instead.",
                    name=booking.name,
                ))
        self.write({'state': 'cancelled'})
        return True

    # --- charge mixin -----------------------------------------------------
    def _charge_type(self):
        return 'venue'

    def _charge_reference(self):
        self.ensure_one()
        return self.name

    def _charge_partner(self):
        self.ensure_one()
        if self.booking_id:
            return super()._charge_partner()
        if self.partner_id:
            return self.partner_id
        raise UserError(self.env._(
            "%(name)s has no customer to invoice.", name=self.name,
        ))

    def _charge_lines(self):
        self.ensure_one()
        unit = (
            self.env._("hour(s)") if self.rate_mode == 'hourly'
            else self.env._("day(s)")
        )
        return [{
            'product_id': self.venue_id.product_id.id,
            'name': self.env._(
                "%(venue)s for %(title)s, %(qty)s %(unit)s (%(ref)s)",
                venue=self.venue_id.name, title=self.title,
                qty=round(self.quantity, 2), unit=unit, ref=self.name,
            ),
            'quantity': self.quantity,
            'price_unit': self.price_unit,
            'discount': self.discount,
            'tax_ids': [(6, 0, self.tax_ids.ids)],
            'charge_date': (
                self.start_datetime.date() if self.start_datetime
                else fields.Date.context_today(self)
            ),
        }]
