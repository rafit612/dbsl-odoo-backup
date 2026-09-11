# -*- coding: utf-8 -*-
import uuid
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HotelSpaBooking(models.Model):
    """One appointment against one spa service.

    Deliberately allowed to exist with no ``booking_id`` at all: a website
    visitor who is not staying at the property can still book a massage, the
    same way a company can hire a seminar room without a guest booking
    (``hotel.venue.booking``, which this mirrors closely). What makes it
    chargeable either way is ``_charge_partner`` falling back to
    ``partner_id``.
    """

    _name = 'hotel.spa.booking'
    _description = 'Spa Appointment'
    _inherit = ['mail.thread', 'hotel.charge.mixin', 'hotel.discount.mixin',
                'hotel.notification.mixin']
    _order = 'start_datetime desc, id desc'

    name = fields.Char(
        required=True, copy=False, readonly=True, index=True, default='New',
    )
    service_id = fields.Many2one(
        'hotel.spa.service', required=True, index=True, tracking=True,
        domain="[('property_id', '=', property_id)]",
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
    booking_id = fields.Many2one(
        'hotel.booking', string='Guest Booking', index=True,
        help="Link to a stay when the guest is resident, so the treatment "
             "lands on their bill.",
    )
    guest_id = fields.Many2one(
        'hotel.booking.guest', string='Guest',
        domain="[('booking_id', '=', booking_id)]",
    )
    partner_id = fields.Many2one(
        'res.partner', string='Customer',
        help="Required when there is no linked stay — a day visitor booked "
             "through the website, for instance.",
    )
    contact_name = fields.Char()
    contact_mobile = fields.Char(index=True)
    therapist_id = fields.Many2one(
        'res.partner', string='Therapist',
        help="Who is assigned. Left empty, any therapist may take it.",
    )

    start_datetime = fields.Datetime(required=True, tracking=True)
    stop_datetime = fields.Datetime(
        compute='_compute_stop_datetime', store=True, readonly=False,
    )
    price_unit = fields.Monetary(
        compute='_compute_from_service', store=True, readonly=False,
    )
    quantity = fields.Float(default=1.0, required=True)
    discount = fields.Float(string='Discount %')
    tax_ids = fields.Many2many('account.tax', string='Taxes')

    entitlement_id = fields.Many2one(
        'hotel.entitlement', string='Covered By', readonly=True, copy=False,
    )
    billable_quantity = fields.Float(
        compute='_compute_billable', store=True,
        help="What is actually charged after any package allowance.",
    )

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
    access_token = fields.Char(
        copy=False, readonly=True, default=lambda self: uuid.uuid4().hex,
        help="Lets a website visitor with no portal account see their own "
             "appointment confirmation.",
    )
    note = fields.Text()

    _dates_ordered = models.Constraint(
        'CHECK (stop_datetime > start_datetime)',
        'An appointment must end after it starts.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.spa.booking'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('service_id', 'start_datetime')
    def _compute_stop_datetime(self):
        for booking in self:
            if booking.start_datetime and booking.service_id.duration_minutes:
                booking.stop_datetime = booking.start_datetime + \
                    timedelta(minutes=booking.service_id.duration_minutes)
            elif not booking.stop_datetime:
                booking.stop_datetime = booking.start_datetime

    @api.depends('service_id')
    def _compute_from_service(self):
        for booking in self:
            booking.price_unit = booking.service_id.price

    @api.depends('state', 'entitlement_id', 'quantity')
    def _compute_billable(self):
        # A treatment is billed whole or not at all: an entitlement either
        # covers the appointment or it does not, there is no partial massage.
        for booking in self:
            booking.billable_quantity = (
                0.0 if booking.entitlement_id else booking.quantity
            )

    @api.depends('billable_quantity', 'price_unit', 'discount')
    def _compute_amount_total(self):
        for booking in self:
            booking.amount_total = (
                booking.billable_quantity * booking.price_unit
                * (1.0 - (booking.discount or 0.0) / 100.0)
            )

    @api.onchange('service_id')
    def _onchange_service_id(self):
        for booking in self:
            if booking.service_id:
                booking.tax_ids = booking.service_id.product_id.taxes_id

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

    @api.onchange('booking_id', 'service_id', 'start_datetime')
    def _onchange_claim_entitlement(self):
        for booking in self:
            booking._claim_entitlement()

    def _claim_entitlement(self):
        Entitlement = self.env['hotel.entitlement']
        for booking in self:
            if not booking.booking_id or not booking.service_id.product_id \
                    or not booking.start_datetime:
                continue
            found = Entitlement.find_for_order(
                booking.booking_id, booking.service_id.product_id,
                booking.start_datetime.date(), guest=booking.guest_id or None,
            )
            booking.entitlement_id = found

    @api.constrains('booking_id', 'partner_id')
    def _check_customer(self):
        for booking in self:
            if not booking.booking_id and not booking.partner_id:
                raise ValidationError(self.env._(
                    "%(name)s needs either a linked stay or a customer, so "
                    "it can be invoiced.", name=booking.name,
                ))

    @api.constrains('discount')
    def _check_discount(self):
        for booking in self:
            if not 0.0 <= booking.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A discount must be between 0 and 100 percent."
                ))

    def _therapist_is_free(self, exclude_booking=None):
        self.ensure_one()
        if not self.therapist_id:
            return True
        domain = [
            ('therapist_id', '=', self.therapist_id.id),
            ('state', 'in', ('confirmed', 'in_progress')),
            ('start_datetime', '<', self.stop_datetime),
            ('stop_datetime', '>', self.start_datetime),
        ]
        if exclude_booking:
            domain.append(('id', '!=', exclude_booking.id))
        return not self.search_count(domain, limit=1)

    def action_confirm(self):
        self._claim_entitlement()
        for booking in self:
            if not booking._therapist_is_free(exclude_booking=booking):
                raise UserError(self.env._(
                    "%(therapist)s is already booked over that time.",
                    therapist=booking.therapist_id.name,
                ))
        self.write({'state': 'confirmed'})
        for booking in self:
            booking._hotel_send_notification(
                'spa_confirmed', booking.property_id,
                email_to=booking.partner_id.email,
                mobile_to=booking.contact_mobile,
            )
        return True

    def action_start(self):
        self.write({'state': 'in_progress'})
        return True

    def action_done(self):
        self.write({'state': 'done'})
        for booking in self:
            ent = booking.entitlement_id
            if ent and not booking.is_charged:
                ent.consume(
                    quantity=1.0, source_model=booking._name,
                    source_id=booking.id, note=booking.name,
                )
            if not booking.is_charged and booking.billable_quantity > 0:
                booking.action_settle()
            elif not booking.is_charged:
                # Fully covered by the package: nothing to invoice, but the
                # appointment is done and must not be offered for settlement
                # again.
                booking.is_charged = True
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

    # --- charge mixin -------------------------------------------------
    def _charge_type(self):
        return 'spa'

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
        if self.billable_quantity <= 0:
            return []
        return [{
            'product_id': self.service_id.product_id.id,
            'name': self.env._(
                "%(service)s, %(when)s (%(ref)s)",
                service=self.service_id.name,
                when=self.start_datetime, ref=self.name,
            ),
            'quantity': self.billable_quantity,
            'price_unit': self.price_unit,
            'discount': self.discount,
            'tax_ids': [(6, 0, self.tax_ids.ids)],
            'guest_id': self.guest_id.id,
            'entitlement_id': self.entitlement_id.id,
            'charge_date': (
                self.start_datetime.date() if self.start_datetime
                else fields.Date.context_today(self)
            ),
        }]
