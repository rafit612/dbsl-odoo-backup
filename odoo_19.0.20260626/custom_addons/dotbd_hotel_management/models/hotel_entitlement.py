# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HotelEntitlement(models.Model):
    """One thing one guest may have on one day, free or discounted.

    This table is the point of the module's package machinery. Package rules
    are evaluated once, when the booking is confirmed, and written out as rows;
    afterwards nothing re-derives policy. The restaurant prints today's rows as
    a door list, the point of sale reads a row to apply the discount, and the
    pool desk decrements the same row's free hours. When a guest and a waiter
    disagree about whether breakfast is included, there is a record to look at
    rather than a rule to re-argue.
    """

    _name = 'hotel.entitlement'
    _description = 'Guest Entitlement'
    _inherit = ['pos.load.mixin']
    _order = 'service_date, booking_id, guest_id, id'

    booking_id = fields.Many2one(
        'hotel.booking', required=True, index=True, ondelete='cascade',
    )
    booking_line_id = fields.Many2one(
        'hotel.booking.line', index=True, ondelete='cascade',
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
    guest_id = fields.Many2one(
        'hotel.booking.guest', index=True, ondelete='cascade',
        help="Left empty for a room-level entitlement such as an airport "
             "transfer, which belongs to the booking rather than a person.",
    )
    guest_name = fields.Char(
        compute='_compute_guest_name', store=True,
        help="Denormalised so the door list and the point of sale do not have "
             "to join through the guest.",
    )
    room_id = fields.Many2one('hotel.room', index=True)

    product_id = fields.Many2one('product.product', required=True, index=True)
    name = fields.Char(required=True)
    service_date = fields.Date(required=True, index=True)

    qty_allowed = fields.Float(default=1.0, required=True)
    qty_consumed = fields.Float(default=0.0, readonly=True)
    qty_remaining = fields.Float(compute='_compute_remaining', store=True)

    discount_percent = fields.Float(
        default=100.0, required=True,
        help="How much of the price the entitlement covers. 100 is "
             "complimentary.",
    )
    free_hours = fields.Float(
        help="Free time allowance for facilities billed by the hour.",
    )
    hours_consumed = fields.Float(default=0.0, readonly=True)

    state = fields.Selection(
        [
            ('available', 'Available'),
            ('partially_used', 'Partly used'),
            ('used', 'Fully used'),
            ('expired', 'Expired'),
        ],
        default='available', required=True, index=True, readonly=True,
    )
    source_package_line_id = fields.Many2one(
        'hotel.package.line', string='From Package Line', readonly=True,
    )
    package_id = fields.Many2one(
        related='source_package_line_id.package_id', store=True,
    )
    consumption_ids = fields.One2many(
        'hotel.entitlement.consumption', 'entitlement_id',
        string='Consumption Log',
    )
    note = fields.Char()

    _qty_allowed_positive = models.Constraint(
        'CHECK (qty_allowed > 0)',
        'An entitlement must allow a quantity greater than zero.',
    )
    _discount_range = models.Constraint(
        'CHECK (discount_percent >= 0 AND discount_percent <= 100)',
        'The covered percentage must be between 0 and 100.',
    )

    @api.depends('guest_id.name', 'booking_id.guest_name')
    def _compute_guest_name(self):
        for ent in self:
            ent.guest_name = ent.guest_id.name or ent.booking_id.guest_name

    @api.depends('qty_allowed', 'qty_consumed')
    def _compute_remaining(self):
        for ent in self:
            ent.qty_remaining = max(ent.qty_allowed - ent.qty_consumed, 0.0)

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------
    @api.model
    def generate_for_bookings(self, bookings):
        """Rebuild entitlements for the given bookings.

        Idempotent: existing untouched rows for the same booking are dropped and
        regenerated, but anything already consumed is left alone so a rebuild
        after an edit cannot hand a guest a second free breakfast.
        """
        if not bookings:
            return self.browse()

        stale = self.search([
            ('booking_id', 'in', bookings.ids),
            ('qty_consumed', '=', 0.0),
            ('hours_consumed', '=', 0.0),
            ('state', 'in', ('available', 'expired')),
        ])
        stale.unlink()

        vals_list = []
        for booking in bookings:
            vals_list.extend(booking._entitlement_vals())
        return self.create(vals_list) if vals_list else self.browse()

    # ------------------------------------------------------------------
    # Consumption
    # ------------------------------------------------------------------
    @api.model
    def find_for_order(self, booking, product, service_date, guest=None):
        """The entitlement a till should apply, or an empty recordset."""
        if not booking or not product:
            return self.browse()
        domain = [
            ('booking_id', '=', booking.id),
            ('product_id', '=', product.id),
            ('service_date', '=', service_date),
            ('state', 'in', ('available', 'partially_used')),
        ]
        if guest:
            domain.append(('guest_id', 'in', (guest.id, False)))
        return self.search(domain, order='guest_id desc, id', limit=1)

    def consume(self, quantity=1.0, hours=0.0, source_model=None,
                source_id=None, note=None):
        """Record use of an entitlement.

        Refuses to over-consume rather than silently clamping, because a till
        that thinks it gave away two free breakfasts when only one was owed is a
        revenue leak nobody notices.
        """
        self.ensure_one()
        if self.state in ('used', 'expired'):
            raise UserError(self.env._(
                "%(name)s for %(guest)s on %(date)s is %(state)s and cannot be "
                "used again.",
                name=self.name, guest=self.guest_name,
                date=self.service_date, state=self.state,
            ))
        if quantity > self.qty_remaining + 0.001:
            raise UserError(self.env._(
                "Only %(left)s of %(name)s remains for %(guest)s on %(date)s, "
                "but %(asked)s was requested.",
                left=self.qty_remaining, name=self.name,
                guest=self.guest_name, date=self.service_date, asked=quantity,
            ))

        self.env['hotel.entitlement.consumption'].create({
            'entitlement_id': self.id,
            'quantity': quantity,
            'hours': hours,
            'source_model': source_model,
            'source_id': source_id,
            'note': note,
            'user_id': self.env.uid,
        })

        self.qty_consumed += quantity
        self.hours_consumed += hours
        if self.qty_consumed >= self.qty_allowed - 0.001:
            self.state = 'used'
        elif self.qty_consumed > 0:
            self.state = 'partially_used'
        return True

    def billable_hours(self, hours_used):
        """Hours to charge for, after the free allowance."""
        self.ensure_one()
        free_left = max(self.free_hours - self.hours_consumed, 0.0)
        return max(hours_used - free_left, 0.0)

    def action_expire(self):
        self.filtered(lambda e: e.state != 'used').write({'state': 'expired'})
        return True

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------
    @api.model
    def _cron_expire_past(self):
        """Yesterday's unused entitlements do not roll over."""
        today = fields.Date.context_today(self)
        self.search([
            ('service_date', '<', today),
            ('state', 'in', ('available', 'partially_used')),
        ]).write({'state': 'expired'})
        return True

    # ------------------------------------------------------------------
    # POS
    # ------------------------------------------------------------------
    @api.model
    def _load_pos_data_domain(self, data):
        config = data['pos.config']
        if not config.hotel_property_id:
            return [('id', '=', False)]
        today = fields.Date.context_today(self)
        return [
            ('property_id', '=', config.hotel_property_id.id),
            ('service_date', '=', today),
            ('state', 'in', ('available', 'partially_used')),
        ]

    @api.model
    def _load_pos_data_fields(self, config):
        return [
            'booking_id', 'guest_id', 'guest_name', 'room_id', 'product_id',
            'name', 'service_date', 'qty_allowed', 'qty_consumed',
            'qty_remaining', 'discount_percent', 'free_hours', 'state',
        ]


class HotelEntitlementConsumption(models.Model):
    """Audit trail of who used what, when and at which till."""

    _name = 'hotel.entitlement.consumption'
    _description = 'Entitlement Consumption'
    _order = 'create_date desc, id desc'

    entitlement_id = fields.Many2one(
        'hotel.entitlement', required=True, index=True, ondelete='cascade',
    )
    booking_id = fields.Many2one(
        related='entitlement_id.booking_id', store=True, index=True,
    )
    company_id = fields.Many2one(
        related='entitlement_id.company_id', store=True, index=True,
    )
    quantity = fields.Float(default=1.0)
    hours = fields.Float()
    source_model = fields.Char(readonly=True)
    source_id = fields.Integer(readonly=True)
    user_id = fields.Many2one('res.users', string='Recorded By', readonly=True)
    note = fields.Char()
