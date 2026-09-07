# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelRoomType(models.Model):
    """A sellable category of room: Deluxe Hill View, Superior Suite, Family Villa.

    The room type, not the individual room, owns the price, the capacity rules
    and the service product. Guests buy a type; the desk assigns a number.
    """

    _name = 'hotel.room.type'
    _description = 'Room Type'
    _inherit = ['mail.thread', 'pos.load.mixin', 'hotel.video.mixin']
    _order = 'property_id, sequence, name'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(help="Short code used in reports and the room grid.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(related='property_id.currency_id', readonly=True)

    # --- what is actually invoiced ----------------------------------------
    product_id = fields.Many2one(
        'product.product', string='Room Product', required=True,
        domain="[('type', '=', 'service')]", tracking=True,
        help="Service product carrying the income account and taxes for this "
             "room type. Every room charge invoices through it, so accounting "
             "and reporting behave like any other Odoo sale.",
    )
    tax_ids = fields.Many2many(
        'account.tax', string='Taxes',
        domain="[('type_tax_use', '=', 'sale')]",
        help="Leave empty to inherit the taxes on the product. Set explicitly "
             "when a room type is taxed differently from the default.",
    )

    # --- pricing ----------------------------------------------------------
    rack_rate = fields.Monetary(
        string='Rack Rate', required=True, tracking=True,
        help="Published nightly price before any season, rate plan or package "
             "discount. Rate plans are expressed as a discount off this.",
    )

    # --- capacity ---------------------------------------------------------
    base_adults = fields.Integer(
        string='Adults Included', default=2, required=True,
        help="Adults the nightly rate already covers. A couple room is 2.",
    )
    max_adults = fields.Integer(
        string='Maximum Adults', default=2, required=True,
        help="Hard ceiling once extra beds are added. A suite that sleeps 2 but "
             "takes a third on a roll-away has 2 included and 3 maximum.",
    )
    max_children = fields.Integer(string='Maximum Children', default=2)
    max_occupancy = fields.Integer(
        compute='_compute_max_occupancy', store=True,
        help="Adults plus children the room may ever hold.",
    )
    is_couple_friendly = fields.Boolean(
        default=True,
        help="Untick for twin-bed rooms sold to two individuals rather than a "
             "couple. Shown on the website so guests are not misled.",
    )

    # --- extras -----------------------------------------------------------
    extra_adult_price = fields.Monetary(
        help="Charged per extra adult per night, above the included count. "
             "Front desk can waive it on the booking line.",
    )
    extra_adult_product_id = fields.Many2one(
        'product.product', string='Extra Adult Product',
        domain="[('type', '=', 'service')]",
    )
    extra_bed_price = fields.Monetary(help="Charged per roll-away bed per night.")
    extra_bed_product_id = fields.Many2one(
        'product.product', string='Extra Bed Product',
        domain="[('type', '=', 'service')]",
    )
    extra_adult_includes = fields.Char(
        help="What the extra adult charge covers, for the website and the "
             "reservation form. For example: extra bed, breakfast and pool.",
    )

    # --- composition ------------------------------------------------------
    bed_line_ids = fields.One2many(
        'hotel.room.type.bed', 'room_type_id', string='Beds',
    )
    bed_summary = fields.Char(compute='_compute_bed_summary')
    amenity_ids = fields.Many2many('hotel.amenity', string='Amenities')
    kit_id = fields.Many2one(
        'hotel.kit', string='Room Kit',
        help="Consumables stocked in the room and the checklist housekeeping "
             "works through after a checkout.",
    )

    # --- rooms ------------------------------------------------------------
    room_ids = fields.One2many('hotel.room', 'room_type_id', string='Rooms')
    room_count = fields.Integer(compute='_compute_room_count')

    # --- website presentation --------------------------------------------
    website_published = fields.Boolean(string='Published', default=True)
    website_description = fields.Html(string='Description')
    short_description = fields.Char(
        help="One-line summary shown on availability result cards.",
    )
    image_1920 = fields.Image(string='Main Photo', max_width=1920, max_height=1920)
    image_ids = fields.One2many(
        'hotel.room.type.image', 'room_type_id', string='Gallery',
    )
    video_ids = fields.One2many(
        'hotel.room.type.video', 'room_type_id', string='Videos',
        help="Shown as slides in the same gallery slider as the photos.",
    )
    area_sqft = fields.Float(string='Area (sq ft)')

    _code_unique = models.Constraint(
        'unique (property_id, code)',
        'Another room type in this property already uses that code.',
    )
    _rack_rate_positive = models.Constraint(
        'CHECK (rack_rate >= 0)',
        'The rack rate cannot be negative.',
    )

    @api.depends('max_adults', 'max_children')
    def _compute_max_occupancy(self):
        for rt in self:
            rt.max_occupancy = rt.max_adults + rt.max_children

    @api.depends('bed_line_ids.quantity', 'bed_line_ids.bed_type_id')
    def _compute_bed_summary(self):
        for rt in self:
            rt.bed_summary = ", ".join(
                f"{int(line.quantity)} x {line.bed_type_id.name}"
                for line in rt.bed_line_ids
            )

    @api.depends('room_ids')
    def _compute_room_count(self):
        counts = dict(self.env['hotel.room']._read_group(
            [('room_type_id', 'in', self.ids)],
            groupby=['room_type_id'],
            aggregates=['__count'],
        ))
        for rt in self:
            rt.room_count = counts.get(rt, 0)

    @api.constrains('base_adults', 'max_adults', 'max_children')
    def _check_capacity(self):
        for rt in self:
            if rt.base_adults < 1:
                raise ValidationError(self.env._(
                    "%(name)s must include at least one adult.", name=rt.name,
                ))
            if rt.max_adults < rt.base_adults:
                raise ValidationError(self.env._(
                    "%(name)s cannot have a maximum of %(max)s adults when "
                    "%(base)s are already included in the rate.",
                    name=rt.name, max=rt.max_adults, base=rt.base_adults,
                ))
            if rt.max_children < 0:
                raise ValidationError(self.env._(
                    "The maximum number of children cannot be negative."
                ))

    @api.constrains('extra_adult_price', 'extra_adult_product_id',
                    'max_adults', 'base_adults')
    def _check_extra_adult_product(self):
        for rt in self:
            if rt.max_adults > rt.base_adults and not rt.extra_adult_product_id:
                raise ValidationError(self.env._(
                    "%(name)s allows extra adults, so it needs an extra adult "
                    "product to bill them.", name=rt.name,
                ))

    # ------------------------------------------------------------------
    # POS
    # ------------------------------------------------------------------
    @api.model
    def _load_pos_data_domain(self, data):
        config = data['pos.config']
        if not config.hotel_property_id:
            return [('id', '=', False)]
        return [('property_id', '=', config.hotel_property_id.id),
                ('active', '=', True)]

    @api.model
    def _load_pos_data_fields(self, config):
        return ['name', 'code', 'property_id', 'base_adults', 'max_adults']

    def get_effective_taxes(self, company=None):
        """Taxes to apply to a room charge: the override, else the product's.

        Filtered to one company, because a product's ``taxes_id`` may hold
        taxes from several and Odoo refuses an invoice line that mixes them.
        """
        self.ensure_one()
        company = company or self.company_id or self.env.company
        taxes = self.tax_ids or self.product_id.taxes_id
        return taxes.filtered(
            lambda t: not t.company_id or t.company_id == company
        )


class HotelRoomTypeImage(models.Model):
    _name = 'hotel.room.type.image'
    _description = 'Room Type Photo'
    _order = 'room_type_id, sequence, id'

    room_type_id = fields.Many2one(
        'hotel.room.type', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Caption')
    image_1920 = fields.Image(required=True, max_width=1920, max_height=1920)
