# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelVenue(models.Model):
    """A hireable space that is not a guest room: seminar room, hall, lawn."""

    _name = 'hotel.venue'
    _description = 'Hotel Venue'
    _order = 'property_id, sequence, name'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(related='property_id.currency_id', readonly=True)
    floor_id = fields.Many2one(
        'hotel.floor', domain="[('property_id', '=', property_id)]",
    )
    venue_type = fields.Selection(
        [
            ('seminar', 'Seminar room'),
            ('hall', 'Banquet hall'),
            ('hallway', 'Hallway'),
            ('lawn', 'Lawn'),
            ('meeting', 'Meeting room'),
            ('other', 'Other'),
        ],
        default='seminar', required=True,
    )
    capacity = fields.Integer(string='Seats', default=10)
    area_sqft = fields.Float(string='Area (sq ft)')
    product_id = fields.Many2one(
        'product.product', required=True, domain="[('type', '=', 'service')]",
        help="Service product the hire is invoiced through.",
    )
    hourly_rate = fields.Monetary()
    daily_rate = fields.Monetary()
    amenity_ids = fields.Many2many('hotel.amenity', string='Facilities')
    description = fields.Html()
    image_1920 = fields.Image(max_width=1920, max_height=1920)
    booking_ids = fields.One2many(
        'hotel.venue.booking', 'venue_id', string='Bookings',
    )

    _name_unique = models.Constraint(
        'unique (property_id, name)',
        'That venue name is already used in this property.',
    )

    @api.constrains('hourly_rate', 'daily_rate')
    def _check_rates(self):
        for venue in self:
            if venue.hourly_rate < 0 or venue.daily_rate < 0:
                raise ValidationError(self.env._("Venue rates cannot be negative."))
            if not venue.hourly_rate and not venue.daily_rate:
                raise ValidationError(self.env._(
                    "%(name)s needs either an hourly or a daily rate.",
                    name=venue.name,
                ))

    def is_available(self, start, stop, exclude_booking=None):
        """Whether the venue is free between two datetimes."""
        self.ensure_one()
        domain = [
            ('venue_id', '=', self.id),
            ('state', 'in', ('confirmed', 'in_progress')),
            ('start_datetime', '<', stop),
            ('stop_datetime', '>', start),
        ]
        if exclude_booking:
            domain.append(('id', '!=', exclude_booking.id))
        return not self.env['hotel.venue.booking'].search_count(domain, limit=1)
