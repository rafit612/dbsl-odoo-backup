# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelBookingGuest(models.Model):
    """A person actually staying.

    Separate from the booking's payer because entitlements belong to people, not
    to reservations. Two adults and a child in one room have different meal
    rights, and a fifty-person corporate booking needs a roster the company
    hands over, not fifty bookings.
    """

    _name = 'hotel.booking.guest'
    _description = 'Booking Guest'
    _inherit = ['pos.load.mixin']
    _order = 'booking_id, is_primary desc, id'

    booking_id = fields.Many2one(
        'hotel.booking', required=True, index=True, ondelete='cascade',
    )
    property_id = fields.Many2one(
        related='booking_id.property_id', store=True, index=True,
    )
    company_id = fields.Many2one(
        related='booking_id.company_id', store=True, index=True,
    )
    booking_state = fields.Selection(
        related='booking_id.state', string='Booking Status',
        store=True, index=True,
    )

    name = fields.Char(required=True)
    partner_id = fields.Many2one(
        'res.partner', string='Contact',
        help="Optional link to a contact record, for guests who return.",
    )
    mobile = fields.Char(
        index=True,
        help="How the restaurant and the pool desk find this guest when they "
             "cannot remember their room number.",
    )
    email = fields.Char()
    room_id = fields.Many2one(
        'hotel.room', string='Room',
        help="Which room this guest sleeps in. On a group booking each guest "
             "is assigned to one of the booked rooms.",
    )
    booking_line_id = fields.Many2one(
        'hotel.booking.line', string='Room Line', ondelete='set null',
    )

    is_primary = fields.Boolean(
        string='Primary Guest',
        help="The person the reservation is in the name of.",
    )
    is_child = fields.Boolean(compute='_compute_is_child', store=True)
    age = fields.Integer()
    child_policy_id = fields.Many2one(
        'hotel.child.policy', compute='_compute_child_policy', store=True,
    )

    id_type = fields.Selection(
        [
            ('nid', 'National ID'),
            ('passport', 'Passport'),
            ('driving', 'Driving licence'),
            ('birth_cert', 'Birth certificate'),
            ('other', 'Other'),
        ],
    )
    id_number = fields.Char()
    nationality_id = fields.Many2one('res.country', string='Nationality')
    address = fields.Char()

    entitlement_ids = fields.One2many(
        'hotel.entitlement', 'guest_id', string='Entitlements',
    )
    note = fields.Char()

    _age_valid = models.Constraint(
        'CHECK (age >= 0 AND age < 130)',
        'A guest age must be between 0 and 129.',
    )

    @api.depends('age', 'booking_id.property_id.child_free_age_limit',
                 'child_policy_id')
    def _compute_is_child(self):
        for guest in self:
            # A guest counts as a child when an age band covers their age and
            # that band is not the "charge as an adult" one.
            policy = guest.child_policy_id
            if policy:
                guest.is_child = policy.charge_mode != 'as_adult'
            else:
                guest.is_child = False

    @api.depends('age', 'booking_id.property_id')
    def _compute_child_policy(self):
        Policy = self.env['hotel.child.policy']
        for guest in self:
            prop = guest.booking_id.property_id
            if prop and guest.age:
                guest.child_policy_id = Policy.resolve_for_age(prop.id, guest.age)
            else:
                guest.child_policy_id = False

    @api.model_create_multi
    def create(self, vals_list):
        guests = super().create(vals_list)
        guests.filtered('is_primary')._sync_primary_to_booking()
        return guests

    def write(self, vals):
        result = super().write(vals)
        if {'is_primary', 'name', 'mobile', 'email', 'partner_id'} & vals.keys():
            self.filtered('is_primary')._sync_primary_to_booking()
        return result

    def _sync_primary_to_booking(self):
        """Who gets billed follows who is marked primary, not the other way round.

        The booking's own guest_name/guest_mobile/guest_email/partner_id are
        what ``_get_invoice_partner`` actually reads — the roster and its
        ``is_primary`` flag are otherwise cosmetic. Without this, checking
        "Primary Guest" on someone in a group's roster would look like it
        changed who the room, the car and the bill belong to, and would
        silently change nothing.
        """
        for guest in self:
            booking = guest.booking_id
            booking.write({
                'guest_name': guest.name,
                'guest_mobile': guest.mobile or booking.guest_mobile,
                'guest_email': guest.email or booking.guest_email,
                'partner_id': (guest.partner_id or booking.partner_id).id,
            })

    @api.constrains('room_id', 'booking_id')
    def _check_room_on_booking(self):
        for guest in self:
            if guest.room_id and guest.room_id not in guest.booking_id.room_ids:
                raise ValidationError(self.env._(
                    "Room %(room)s is not part of booking %(ref)s.",
                    room=guest.room_id.name, ref=guest.booking_id.name,
                ))

    @api.constrains('is_primary', 'booking_id')
    def _check_single_primary(self):
        for guest in self:
            if not guest.is_primary:
                continue
            others = self.search_count([
                ('booking_id', '=', guest.booking_id.id),
                ('is_primary', '=', True),
                ('id', '!=', guest.id),
            ])
            if others:
                raise ValidationError(self.env._(
                    "Booking %(ref)s already has a primary guest.",
                    ref=guest.booking_id.name,
                ))

    @api.model
    def _load_pos_data_domain(self, data):
        config = data['pos.config']
        if not config.hotel_property_id:
            return [('id', '=', False)]
        return [
            ('property_id', '=', config.hotel_property_id.id),
            ('booking_state', '=', 'checked_in'),
        ]

    @api.model
    def _load_pos_data_fields(self, config):
        return [
            'name', 'mobile', 'room_id', 'booking_id', 'is_primary',
            'is_child', 'age', 'partner_id',
        ]
