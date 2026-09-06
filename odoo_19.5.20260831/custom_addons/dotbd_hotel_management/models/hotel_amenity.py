# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelAmenity(models.Model):
    """Something the room or property offers.

    Covers both the free facts a guest reads on the website (sea view, air
    conditioning, balcony) and the chargeable extras that need a product and a
    price (swimming pool, gym, indoor games, parking).
    """

    _name = 'hotel.amenity'
    _description = 'Hotel Amenity'
    _order = 'sequence, name'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    category = fields.Selection(
        [
            ('room', 'In the room'),
            ('bathroom', 'Bathroom'),
            ('view', 'View'),
            ('property', 'Property facility'),
            ('recreation', 'Recreation'),
            ('service', 'Service'),
        ],
        default='room', required=True,
    )
    icon = fields.Char(
        help="Icon name shown on the website, from Odoo's own icon set "
             "(not Font Awesome, which this version of Odoo does not ship) "
             "— for example wifi or pool.",
    )
    description = fields.Char()

    is_chargeable = fields.Boolean(
        string='Chargeable',
        help="Tick for facilities that are billed per use, such as the gym or "
             "indoor games. Free facilities are display-only.",
    )
    product_id = fields.Many2one(
        'product.product', string='Product',
        domain="[('type', '=', 'service')]",
        help="Service product used when this facility is billed.",
    )
    price = fields.Float(
        string='Default Price',
        help="Suggested price per use. The product price is used when this is "
             "left at zero.",
    )
    charge_unit = fields.Selection(
        [
            ('per_use', 'Per use'),
            ('per_hour', 'Per hour'),
            ('per_person', 'Per person'),
            ('per_day', 'Per day'),
        ],
        default='per_use', required=True,
    )
    website_visible = fields.Boolean(default=True)

    _name_unique = models.Constraint(
        'unique (name)', 'That amenity already exists.',
    )

    @api.constrains('is_chargeable', 'product_id')
    def _check_product(self):
        for amenity in self:
            if amenity.is_chargeable and not amenity.product_id:
                raise ValidationError(self.env._(
                    "%(name)s is marked chargeable, so it needs a service "
                    "product to bill against.", name=amenity.name,
                ))
