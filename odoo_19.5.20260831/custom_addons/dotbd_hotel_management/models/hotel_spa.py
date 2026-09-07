# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelSpaService(models.Model):
    """A treatment the spa sells: a massage, a facial, a couple's package.

    Kept separate from ``hotel.spa.booking`` the same way ``hotel.venue`` is
    kept separate from ``hotel.venue.booking`` — this is the catalogue entry a
    guest picks from (on the website, at the till, or at the spa desk), the
    booking is one appointment against it.
    """

    _name = 'hotel.spa.service'
    _description = 'Spa Service'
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
            ('massage', 'Massage'),
            ('facial', 'Facial'),
            ('body_treatment', 'Body Treatment'),
            ('salon', 'Salon & Grooming'),
            ('couple', "Couple's Package"),
        ],
        default='massage', required=True,
    )
    duration_minutes = fields.Integer(
        default=60, required=True,
        help="How long the appointment holds the therapist for.",
    )
    price = fields.Monetary(required=True)
    product_id = fields.Many2one(
        'product.product', required=True, domain="[('type', '=', 'service')]",
        help="Service product the treatment is invoiced through, and what a "
             "package inclusion or a POS sale matches against.",
    )

    short_description = fields.Char(
        help="One line, shown on the service card on the website.",
    )
    description = fields.Html()
    image_1920 = fields.Image(string='Photo', max_width=1920, max_height=1920)
    image_ids = fields.One2many(
        'hotel.spa.service.image', 'service_id', string='Gallery',
    )
    website_published = fields.Boolean(
        string='Published', default=True,
        help="Untick to hide this treatment from the website without "
             "removing it from the till or the spa desk.",
    )

    booking_ids = fields.One2many(
        'hotel.spa.booking', 'service_id', string='Appointments',
    )

    _name_unique = models.Constraint(
        'unique (property_id, name)',
        'That treatment name is already used in this property.',
    )
    _duration_positive = models.Constraint(
        'CHECK (duration_minutes > 0)',
        'A treatment must last longer than zero minutes.',
    )

    @api.constrains('price')
    def _check_price(self):
        for service in self:
            if service.price <= 0:
                raise ValidationError(self.env._(
                    "%(name)s needs a price greater than zero.",
                    name=service.name,
                ))


class HotelSpaServiceImage(models.Model):
    _name = 'hotel.spa.service.image'
    _description = 'Spa Service Photo'
    _order = 'service_id, sequence, id'

    service_id = fields.Many2one(
        'hotel.spa.service', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Caption')
    image_1920 = fields.Image(required=True, max_width=1920, max_height=1920)
