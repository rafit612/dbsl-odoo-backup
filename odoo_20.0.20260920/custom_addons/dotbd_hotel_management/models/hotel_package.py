# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelPackage(models.Model):
    """A bundle sold alongside the room.

    A package does not replace the room rate; it adds entitlements on top of it.
    That separation matters because the advertised offer is usually "per night
    room, sixty percent off, complimentary breakfast" - a rate plan for the
    money and a package for the inclusions.
    """

    _name = 'hotel.package'
    _description = 'Hotel Package'
    _inherit = ['mail.thread', 'hotel.video.mixin']
    _order = 'property_id, sequence, name'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char()
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(related='property_id.currency_id', readonly=True)
    room_type_ids = fields.Many2many(
        'hotel.room.type', string='Applies to Room Types',
        domain="[('property_id', '=', property_id)]",
        help="Leave empty to offer the package with every room type.",
    )

    price_mode = fields.Selection(
        [
            ('included', 'Included in the room rate'),
            ('supplement', 'Supplement per night'),
            ('fixed_total', 'Fixed amount for the stay'),
        ],
        default='included', required=True,
        help="Included packages cost the guest nothing extra and exist purely "
             "to grant entitlements. Supplements and fixed amounts add a "
             "charge.",
    )
    price = fields.Monetary(help="Used by the supplement and fixed modes.")
    product_id = fields.Many2one(
        'product.product', string='Package Product',
        domain="[('type', '=', 'service')]",
        help="Required when the package carries a price of its own.",
    )

    min_nights = fields.Integer(default=1, required=True)
    date_from = fields.Date(help="Leave empty for no start bound.")
    date_to = fields.Date(help="Leave empty for no end bound.")

    deposit_percent = fields.Float(
        string='Deposit % Override',
        help="Leave at zero to use the property's deposit percentage. Set it "
             "when a promotional package demands a different advance.",
    )

    line_ids = fields.One2many(
        'hotel.package.line', 'package_id', string='Inclusions',
    )
    inclusion_summary = fields.Char(compute='_compute_inclusion_summary')

    website_published = fields.Boolean(string='Published', default=True)
    description = fields.Html()
    short_description = fields.Char()
    image_1920 = fields.Image(max_width=1920, max_height=1920)
    image_ids = fields.One2many(
        'hotel.package.image', 'package_id', string='Gallery',
    )

    _code_unique = models.Constraint(
        'unique (property_id, code)',
        'Another package in this property already uses that code.',
    )
    _min_nights_positive = models.Constraint(
        'CHECK (min_nights >= 1)',
        'A package must cover at least one night.',
    )

    @api.depends('line_ids.product_id', 'line_ids.discount_percent')
    def _compute_inclusion_summary(self):
        for package in self:
            parts = []
            for line in package.line_ids:
                label = line.product_id.display_name
                if line.discount_percent >= 100.0:
                    parts.append(self.env._("%(item)s (complimentary)", item=label))
                elif line.discount_percent:
                    parts.append(self.env._(
                        "%(item)s (%(pct)s%% off)",
                        item=label, pct=int(line.discount_percent),
                    ))
                else:
                    parts.append(label)
            package.inclusion_summary = ", ".join(parts)

    @api.constrains('price_mode', 'price', 'product_id')
    def _check_price(self):
        for package in self:
            if package.price_mode == 'included':
                continue
            if package.price <= 0:
                raise ValidationError(self.env._(
                    "%(name)s carries a price, so the amount must be greater "
                    "than zero.", name=package.name,
                ))
            if not package.product_id:
                raise ValidationError(self.env._(
                    "%(name)s carries a price, so it needs a service product "
                    "to invoice through.", name=package.name,
                ))

    @api.constrains('deposit_percent')
    def _check_deposit(self):
        for package in self:
            if not 0.0 <= package.deposit_percent <= 100.0:
                raise ValidationError(self.env._(
                    "The deposit override must be between 0 and 100 percent."
                ))

    def is_available_for(self, room_type, date_from, date_to):
        """Whether this package may be sold with the given stay."""
        self.ensure_one()
        if not self.active:
            return False
        if self.room_type_ids and room_type not in self.room_type_ids:
            return False
        if self.date_from and date_from < self.date_from:
            return False
        if self.date_to and date_from > self.date_to:
            return False
        if (date_to - date_from).days < self.min_nights:
            return False
        return True

    def price_for_stay(self, nights):
        """What the package itself adds to the bill."""
        self.ensure_one()
        if self.price_mode == 'included':
            return 0.0
        if self.price_mode == 'supplement':
            return self.price * max(nights, 0)
        return self.price  # fixed_total


class HotelPackageLine(models.Model):
    """One inclusion inside a package.

    The ``day_rule`` field is the point of the whole model. A guest who checks
    in at two in the afternoon and leaves at noon the next day is served
    breakfast once, on the morning of departure, because breakfast belongs to
    the mornings after each night plus the checkout morning. Encoding that as a
    rule per inclusion is what lets the restaurant print a correct door list
    instead of arguing with the guest.
    """

    _name = 'hotel.package.line'
    _description = 'Package Inclusion'
    _order = 'package_id, sequence, id'

    package_id = fields.Many2one(
        'hotel.package', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one(
        'product.product', required=True,
        help="Breakfast, dinner, pool access, airport transfer, local ride.",
    )
    name = fields.Char(
        compute='_compute_name', store=True, readonly=False,
        help="Label shown to the guest and on the entitlement list.",
    )

    qty_basis = fields.Selection(
        [
            ('per_stay', 'Once for the whole stay'),
            ('per_night', 'Once per night'),
            ('per_person', 'Per person per applicable day'),
            ('per_adult', 'Per adult per applicable day'),
            ('per_child', 'Per child per applicable day'),
        ],
        default='per_person', required=True,
    )
    quantity = fields.Float(
        default=1.0, required=True,
        help="Multiplier applied on top of the basis. Two bottles of water per "
             "person per night is basis 'per person' with quantity 2.",
    )

    day_rule = fields.Selection(
        [
            ('all_nights', 'Every night of the stay'),
            ('from_second_day', 'From the second day, and the checkout day'),
            ('every_day_incl_checkout', 'Every day including checkout'),
            ('first_day', 'Arrival day only'),
            ('checkout_day', 'Checkout day only'),
            ('once', 'Once, on arrival'),
        ],
        default='from_second_day', required=True,
        help="Which days of the stay the inclusion is granted on. Breakfast is "
             "normally 'from the second day', which is why an overnight guest "
             "gets exactly one.",
    )

    discount_percent = fields.Float(
        default=100.0, required=True,
        help="How much of the price the package covers. 100 is complimentary; "
             "anything less is a discount the guest still pays the rest of.",
    )
    free_hours = fields.Float(
        help="Free allowance in hours for time-based facilities such as the "
             "pool. Usage beyond it is billed.",
    )
    note = fields.Char(help="Condition shown to the guest.")

    _quantity_positive = models.Constraint(
        'CHECK (quantity > 0)',
        'An inclusion quantity must be greater than zero.',
    )

    @api.depends('product_id')
    def _compute_name(self):
        for line in self:
            if not line.name or line.product_id:
                line.name = line.product_id.display_name

    @api.constrains('discount_percent')
    def _check_discount(self):
        for line in self:
            if not 0.0 <= line.discount_percent <= 100.0:
                raise ValidationError(self.env._(
                    "The covered percentage must be between 0 and 100."
                ))

    # ------------------------------------------------------------------
    # Day resolution
    # ------------------------------------------------------------------
    def applicable_dates(self, arrival_date, departure_date):
        """Dates this inclusion is granted on for a given stay.

        ``arrival_date`` and ``departure_date`` are dates; departure is the day
        the guest leaves, so a one-night stay has arrival D and departure D+1.
        """
        self.ensure_one()
        if not arrival_date or not departure_date or departure_date <= arrival_date:
            return []

        nights = (departure_date - arrival_date).days
        rule = self.day_rule

        if rule == 'all_nights':
            return [arrival_date + timedelta(days=i) for i in range(nights)]

        if rule == 'from_second_day':
            # The mornings after each night: arrival+1 .. departure inclusive.
            return [arrival_date + timedelta(days=i) for i in range(1, nights + 1)]

        if rule == 'every_day_incl_checkout':
            return [arrival_date + timedelta(days=i) for i in range(nights + 1)]

        if rule == 'first_day':
            return [arrival_date]

        if rule == 'checkout_day':
            return [departure_date]

        return [arrival_date]  # once

    def entitlement_quantity(self, adults, children, nights):
        """Quantity granted per applicable date."""
        self.ensure_one()
        basis = self.qty_basis
        if basis == 'per_stay':
            return self.quantity
        if basis == 'per_night':
            return self.quantity
        if basis == 'per_adult':
            return self.quantity * max(adults, 0)
        if basis == 'per_child':
            return self.quantity * max(children, 0)
        return self.quantity * max((adults or 0) + (children or 0), 0)


class HotelPackageImage(models.Model):
    _name = 'hotel.package.image'
    _description = 'Package Photo'
    _order = 'package_id, sequence, id'

    package_id = fields.Many2one(
        'hotel.package', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Caption')
    image_1920 = fields.Image(required=True, max_width=1920, max_height=1920)
