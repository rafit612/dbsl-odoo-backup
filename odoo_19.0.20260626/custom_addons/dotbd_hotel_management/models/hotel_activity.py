# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelActivityTicketType(models.Model):
    """A ticketed thing to do: a ride, a water park pass, a kayak trip.

    Same catalogue-versus-instance split as ``hotel.spa.service`` /
    ``hotel.spa.booking``: this is the offering, ``hotel.activity.ticket`` is
    one guest's actual tickets against it.
    """

    _name = 'hotel.activity.ticket.type'
    _description = 'Activity Ticket Type'
    _inherit = ['hotel.video.mixin']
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

    category = fields.Selection(
        [
            ('ride', 'Amusement Ride'),
            ('water_park', 'Water Park'),
            ('adventure', 'Adventure'),
            ('tour', 'Tour & Excursion'),
            ('other', 'Other'),
        ],
        default='ride', required=True,
    )
    price = fields.Monetary(string='Price per Ticket', required=True)
    product_id = fields.Many2one(
        'product.product', required=True, domain="[('type', '=', 'service')]",
        help="Service product the ticket is invoiced through, and what a "
             "package inclusion or a POS sale matches against.",
    )

    short_description = fields.Char(
        help="One line, shown on the ticket card on the website.",
    )
    description = fields.Html()
    image_1920 = fields.Image(string='Photo', max_width=1920, max_height=1920)
    image_ids = fields.One2many(
        'hotel.activity.ticket.type.image', 'ticket_type_id', string='Gallery',
    )
    website_published = fields.Boolean(
        string='Published', default=True,
        help="Untick to hide this activity from the website without "
             "removing it from the till or the ticket desk.",
    )

    ticket_ids = fields.One2many(
        'hotel.activity.ticket', 'ticket_type_id', string='Tickets Sold',
    )

    _name_unique = models.Constraint(
        'unique (property_id, name)',
        'That activity name is already used in this property.',
    )

    @api.constrains('price')
    def _check_price(self):
        for ticket_type in self:
            if ticket_type.price <= 0:
                raise ValidationError(self.env._(
                    "%(name)s needs a price greater than zero.",
                    name=ticket_type.name,
                ))


class HotelActivityTicketTypeImage(models.Model):
    _name = 'hotel.activity.ticket.type.image'
    _description = 'Activity Photo'
    _order = 'ticket_type_id, sequence, id'

    ticket_type_id = fields.Many2one(
        'hotel.activity.ticket.type', required=True, index=True,
        ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Caption')
    image_1920 = fields.Image(required=True, max_width=1920, max_height=1920)
