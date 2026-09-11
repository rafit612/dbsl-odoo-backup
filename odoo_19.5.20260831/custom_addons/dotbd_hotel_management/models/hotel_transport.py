# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

# Active claims on a vehicle's time — everything except what has already been
# let go of. Mirrors LIVE_STATES on hotel.booking: a cancelled or completed
# request no longer holds the vehicle, so it never blocks anything.
LIVE_VEHICLE_STATES = ('draft', 'confirmed', 'dispatched')


class HotelTransportRequest(models.Model):
    """An airport transfer, a drop-off or a local run.

    Priced per way rather than per kilometre, because that is how resorts quote
    it: one figure for the pick-up and the same again for the drop. A package
    can cover it outright, in which case the entitlement is consumed and the
    line lands on the folio at a full discount so the guest can see what they
    were given.
    """

    _name = 'hotel.transport.request'
    _description = 'Transport Request'
    _inherit = ['mail.thread', 'hotel.charge.mixin', 'hotel.discount.mixin',
                'hotel.notification.mixin']
    _order = 'scheduled_at desc, id desc'

    name = fields.Char(
        required=True, copy=False, readonly=True, index=True, default='New',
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
        'hotel.booking', index=True, tracking=True,
        domain="[('state', 'in', ('pending_payment', 'confirmed', 'checked_in'))]",
    )
    room_id = fields.Many2one('hotel.room', index=True)
    guest_id = fields.Many2one('hotel.booking.guest', string='Guest')
    guest_name = fields.Char(compute='_compute_guest_name', store=True)
    guest_mobile = fields.Char(compute='_compute_guest_name', store=True)

    direction = fields.Selection(
        [
            ('pickup', 'Pick up (arrival)'),
            ('dropoff', 'Drop off (departure)'),
            ('local', 'Local trip'),
            ('round_trip', 'Round trip'),
        ],
        default='pickup', required=True, tracking=True,
    )
    scheduled_at = fields.Datetime(
        string='Departs At', required=True, tracking=True,
    )
    scheduled_to = fields.Datetime(
        string='Vehicle Free From', required=True, tracking=True,
        default=lambda self: fields.Datetime.now() + timedelta(hours=1),
        help="When the vehicle is free again. A pick-up ties it up for the "
             "drive there and back, not just the moment of collection, so "
             "this is what the availability board actually blocks.",
    )
    origin = fields.Char(string='From', required=True)
    destination = fields.Char(string='To', required=True)
    passenger_count = fields.Integer(default=2, required=True)
    luggage_note = fields.Char()
    flight_number = fields.Char()

    vehicle_id = fields.Many2one(
        'fleet.vehicle', string='Vehicle', tracking=True,
        help="Uses Odoo's fleet records, so the same vehicle list serves "
             "maintenance, costs and guest transfers.",
    )
    driver_id = fields.Many2one(
        'res.partner', string='Driver',
        help="Defaults from the vehicle's assigned driver.",
    )
    driver_mobile = fields.Char(
        related='driver_id.phone', readonly=True, string='Driver Phone',
    )

    product_id = fields.Many2one(
        'product.product', string='Service', required=True,
        domain="[('type', '=', 'service')]",
    )
    price_per_way = fields.Monetary(required=True)
    way_count = fields.Integer(
        compute='_compute_way_count', store=True, readonly=False,
        help="Two for a round trip, one otherwise. Editable for the odd case.",
    )
    discount = fields.Float(string='Discount %')
    tax_ids = fields.Many2many('account.tax', string='Taxes')
    entitlement_id = fields.Many2one(
        'hotel.entitlement', string='Covered By', readonly=True, copy=False,
    )

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('dispatched', 'Dispatched'),
            ('completed', 'Completed'),
            ('cancelled', 'Cancelled'),
        ],
        default='draft', required=True, tracking=True, index=True,
    )
    note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.transport.request'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('guest_id.name', 'booking_id.guest_name',
                 'guest_id.mobile', 'booking_id.guest_mobile')
    def _compute_guest_name(self):
        for req in self:
            req.guest_name = req.guest_id.name or req.booking_id.guest_name
            req.guest_mobile = req.guest_id.mobile or req.booking_id.guest_mobile

    @api.depends('direction')
    def _compute_way_count(self):
        for req in self:
            req.way_count = 2 if req.direction == 'round_trip' else 1

    @api.depends('price_per_way', 'way_count', 'discount', 'entitlement_id')
    def _compute_amount_total(self):
        for req in self:
            gross = req.price_per_way * (req.way_count or 1)
            req.amount_total = gross * (1.0 - (req._effective_discount()) / 100.0)

    def _effective_discount(self):
        """The entitlement's cover wins over any manual discount."""
        self.ensure_one()
        if self.entitlement_id:
            return max(self.entitlement_id.discount_percent, self.discount or 0.0)
        return self.discount or 0.0

    @api.onchange('booking_id')
    def _onchange_booking_id(self):
        for req in self:
            booking = req.booking_id
            if not booking:
                continue
            req.property_id = booking.property_id
            rooms = booking.room_ids
            if len(rooms) == 1:
                req.room_id = rooms
            if req.direction == 'pickup' and booking.arrival:
                req.scheduled_at = booking.arrival
                req.flight_number = booking.arrival_flight
            elif req.direction == 'dropoff' and booking.departure:
                req.scheduled_at = booking.departure
            req.passenger_count = (booking.adults or 0) + (booking.children or 0)
            if req.scheduled_at:
                req.scheduled_to = req.scheduled_at + timedelta(hours=1)

    @api.onchange('scheduled_at')
    def _onchange_scheduled_at(self):
        """Keep the vehicle tied up for at least an hour by default.

        Staff adjust it for a longer run; this just stops "To" silently
        sitting before "From" when only the start time was touched.
        """
        for req in self:
            if req.scheduled_at and (
                not req.scheduled_to or req.scheduled_to <= req.scheduled_at
            ):
                req.scheduled_to = req.scheduled_at + timedelta(hours=1)

    @api.onchange('vehicle_id')
    def _onchange_vehicle_id(self):
        for req in self:
            if req.vehicle_id and req.vehicle_id.driver_id:
                req.driver_id = req.vehicle_id.driver_id

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for req in self:
            if req.product_id:
                if not req.price_per_way:
                    req.price_per_way = req.product_id.lst_price
                req.tax_ids = req.product_id.taxes_id

    @api.constrains('passenger_count', 'way_count', 'price_per_way')
    def _check_numbers(self):
        for req in self:
            if req.passenger_count < 1:
                raise ValidationError(self.env._(
                    "A transport request needs at least one passenger."
                ))
            if req.way_count < 1:
                raise ValidationError(self.env._(
                    "A transport request needs at least one way."
                ))
            if req.price_per_way < 0:
                raise ValidationError(self.env._(
                    "The price per way cannot be negative."
                ))

    @api.constrains('discount')
    def _check_discount(self):
        for req in self:
            if not 0.0 <= req.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A discount must be between 0 and 100 percent."
                ))

    @api.constrains('scheduled_at', 'scheduled_to')
    def _check_time_window(self):
        for req in self:
            if req.scheduled_to <= req.scheduled_at:
                raise ValidationError(self.env._(
                    "%(name)s must free the vehicle after it departs, not "
                    "before or at the same moment.", name=req.name,
                ))

    @api.constrains('vehicle_id', 'scheduled_at', 'scheduled_to', 'state')
    def _check_vehicle_not_double_booked(self):
        """One vehicle cannot be in two places overlapping in time.

        Mirrors the same check on ``hotel.room.block`` for a room: the two
        resources this module schedules both get one hard rule, checked the
        same way — overlap on a half-open window, live states only.
        """
        for req in self:
            if not req.vehicle_id or req.state not in LIVE_VEHICLE_STATES:
                continue
            clashing = self.search([
                ('id', '!=', req.id),
                ('vehicle_id', '=', req.vehicle_id.id),
                ('state', 'in', LIVE_VEHICLE_STATES),
                ('scheduled_at', '<', req.scheduled_to),
                ('scheduled_to', '>', req.scheduled_at),
            ], limit=1)
            if clashing:
                raise ValidationError(self.env._(
                    "%(vehicle)s is already committed to %(other)s from "
                    "%(start)s to %(end)s. Pick another vehicle or another "
                    "time.",
                    vehicle=req.vehicle_id.display_name, other=clashing.name,
                    start=clashing.scheduled_at, end=clashing.scheduled_to,
                ))
            block = self.env['hotel.vehicle.block'].search([
                ('vehicle_id', '=', req.vehicle_id.id),
                ('state', '=', 'active'),
                ('date_from', '<', req.scheduled_to),
                ('date_to', '>', req.scheduled_at),
            ], limit=1)
            if block:
                reason_labels = dict(
                    block._fields['reason'].selection
                )
                raise ValidationError(self.env._(
                    "%(vehicle)s is blocked for %(reason)s from %(start)s "
                    "to %(end)s.",
                    vehicle=req.vehicle_id.display_name,
                    reason=reason_labels.get(block.reason, block.reason),
                    start=block.date_from, end=block.date_to,
                ))

    # --- workflow ---------------------------------------------------------
    def action_confirm(self):
        self._claim_entitlement()
        self.write({'state': 'confirmed'})
        for req in self:
            req._hotel_send_notification(
                'vehicle_confirmed', req.property_id,
                email_to=req.booking_id.guest_email,
                mobile_to=req.guest_mobile,
            )
        return True

    def action_dispatch(self):
        for req in self:
            if not req.vehicle_id or not req.driver_id:
                raise UserError(self.env._(
                    "Assign a vehicle and a driver before dispatching "
                    "%(name)s.", name=req.name,
                ))
        self.write({'state': 'dispatched'})
        return True

    def action_complete(self):
        self.write({'state': 'completed'})
        for req in self:
            if not req.is_charged and req.amount_total > 0:
                req.action_settle()
            elif not req.is_charged:
                # Fully covered by a package: still record it on the folio at a
                # full discount so the guest sees what was included.
                req.action_charge_to_room()
            if req.entitlement_id and req.entitlement_id.state != 'used':
                req.entitlement_id.consume(
                    quantity=1.0, source_model=req._name, source_id=req.id,
                    note=req.name,
                )
        return True

    def action_cancel(self):
        for req in self:
            if req.is_charged:
                raise UserError(self.env._(
                    "%(name)s has been billed. Raise a credit note instead.",
                    name=req.name,
                ))
        self.write({'state': 'cancelled'})
        return True

    def _claim_entitlement(self):
        """Attach a package entitlement covering this transfer, if one exists."""
        Entitlement = self.env['hotel.entitlement']
        for req in self:
            if req.entitlement_id or not req.booking_id or not req.product_id:
                continue
            service_date = (
                req.scheduled_at.date() if req.scheduled_at
                else fields.Date.context_today(req)
            )
            found = Entitlement.find_for_order(
                req.booking_id, req.product_id, service_date,
                guest=req.guest_id or None,
            )
            if found:
                req.entitlement_id = found

    def action_print_driver_slip(self):
        return self.env.ref(
            'dotbd_hotel_management.action_report_driver_slip'
        ).report_action(self)

    # --- charge mixin -----------------------------------------------------
    def _charge_type(self):
        return 'transport'

    def _charge_reference(self):
        self.ensure_one()
        return self.name

    def _charge_lines(self):
        self.ensure_one()
        direction_labels = dict(self._fields['direction'].selection)
        return [{
            'product_id': self.product_id.id,
            'name': self.env._(
                "%(direction)s %(origin)s to %(destination)s (%(ref)s)",
                direction=direction_labels.get(self.direction, ''),
                origin=self.origin, destination=self.destination,
                ref=self.name,
            ),
            'quantity': self.way_count or 1,
            'price_unit': self.price_per_way,
            'discount': self._effective_discount(),
            'tax_ids': [(6, 0, self.tax_ids.ids)],
            'room_id': self.room_id.id,
            'guest_id': self.guest_id.id,
            'entitlement_id': self.entitlement_id.id,
            'charge_date': (
                self.scheduled_at.date() if self.scheduled_at
                else fields.Date.context_today(self)
            ),
        }]
