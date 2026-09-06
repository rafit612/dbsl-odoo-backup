# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelProperty(models.Model):
    """One hotel or resort.

    Kept as a first-class record rather than a set of company settings because
    a single operator commonly runs several properties under one brand and one
    company, with different check-in times, deposit rules and rate calendars.
    """

    _name = 'hotel.property'
    _description = 'Hotel Property'
    _inherit = ['mail.thread', 'pos.load.mixin']
    _order = 'sequence, name'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(
        required=True, tracking=True,
        help="Short code used as a prefix on booking and folio numbers.",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', required=True, index=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency', required=True,
        default=lambda self: self.env.company.currency_id,
        help="Currency this property quotes and bills in. Defaults to the "
             "company's. Set it differently for a resort that sells in a "
             "foreign currency; invoices still convert to the company currency "
             "the way any other Odoo document does.",
    )
    company_currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True,
        string='Company Currency',
    )
    is_foreign_currency = fields.Boolean(
        compute='_compute_is_foreign_currency',
        help="True when the property bills in something other than the "
             "company currency, which is worth knowing before reading a "
             "revenue report.",
    )
    partner_id = fields.Many2one(
        'res.partner', string='Address',
        help="Contact record holding the property address, phone and email. "
             "Used on reservation forms and invoices.",
    )
    image_1920 = fields.Image(string='Photo', max_width=1920, max_height=1920)

    # --- stay times -------------------------------------------------------
    # Stored as float hours (14.5 == 2:30 PM) to match Odoo's float_time widget.
    checkin_time = fields.Float(
        string='Check-in Time', default=14.0, required=True,
        help="Earliest time a guest may occupy the room, as a 24h clock value. "
             "2 PM is 14.0.",
    )
    checkout_time = fields.Float(
        string='Check-out Time', default=12.0, required=True,
        help="Time by which the room must be vacated. Noon is 12.0.",
    )

    # --- late checkout ----------------------------------------------------
    late_checkout_grace_hours = fields.Float(
        default=1.0,
        help="Free grace period after the check-out time before any late "
             "charge applies.",
    )
    late_checkout_mode = fields.Selection(
        [
            ('none', 'Never charge'),
            ('hourly', 'Per hour started'),
            ('half_day', 'Half day slabs'),
            ('full_day', 'Full extra night'),
        ],
        default='hourly', required=True,
        help="How an overstay past the grace period is billed.",
    )
    late_checkout_rate = fields.Float(
        string='Late Checkout Rate',
        help="Charge per hour for hourly mode. Half day and full day modes use "
             "a fraction of the room's nightly rate instead.",
    )
    late_checkout_half_day_factor = fields.Float(
        default=0.5,
        help="Fraction of the nightly rate charged for a half-day overstay.",
    )
    late_checkout_half_day_hours = fields.Float(
        default=6.0,
        help="Overstay beyond this many hours is billed as a full night rather "
             "than a half day.",
    )
    late_checkout_product_id = fields.Many2one(
        'product.product', string='Late Checkout Product',
        domain="[('type', '=', 'service')]",
    )

    # --- deposit ----------------------------------------------------------
    deposit_percent = fields.Float(
        string='Deposit %', default=50.0, required=True,
        help="Share of the total collected to hold a reservation. The balance "
             "is due on arrival. Packages may override this.",
    )
    deposit_product_id = fields.Many2one(
        'product.product', string='Deposit Product',
        domain="[('type', '=', 'service')]",
        help="Service product used on the deposit invoice line.",
    )

    # --- policy text shown on the website and the reservation form --------
    cancellation_policy = fields.Html(
        help="Shown to the guest before they confirm, and printed on the "
             "reservation form.",
    )
    terms_and_conditions = fields.Html()
    child_free_age_limit = fields.Integer(
        default=5,
        help="Informational summary for the website. The billing rules live on "
             "the child policy bands.",
    )

    # --- relations --------------------------------------------------------
    floor_ids = fields.One2many('hotel.floor', 'property_id', string='Floors')
    room_ids = fields.One2many('hotel.room', 'property_id', string='Rooms')
    room_type_ids = fields.One2many(
        'hotel.room.type', 'property_id', string='Room Types',
    )
    season_ids = fields.One2many('hotel.season', 'property_id', string='Seasons')
    package_ids = fields.One2many('hotel.package', 'property_id', string='Packages')
    venue_ids = fields.One2many('hotel.venue', 'property_id', string='Venues')
    pos_config_ids = fields.One2many(
        'pos.config', 'hotel_property_id', string='Point of Sale Shops',
    )

    # --- counts for the configuration screen ------------------------------
    room_count = fields.Integer(compute='_compute_counts')
    room_type_count = fields.Integer(compute='_compute_counts')
    available_room_count = fields.Integer(compute='_compute_counts')

    website_published = fields.Boolean(
        string='Published', default=True,
        help="Unpublish to take the whole property off the booking site while "
             "keeping it usable at the front desk.",
    )

    _code_unique = models.Constraint(
        'unique (company_id, code)',
        'Another property in this company already uses that code.',
    )

    @api.depends('room_ids', 'room_ids.status', 'room_type_ids')
    def _compute_counts(self):
        # One grouped read instead of a query per property.
        grouped = self.env['hotel.room']._read_group(
            [('property_id', 'in', self.ids)],
            groupby=['property_id', 'status'],
            aggregates=['__count'],
        )
        totals = {}
        available = {}
        for prop, status, count in grouped:
            totals[prop.id] = totals.get(prop.id, 0) + count
            if status in ('available', 'ready'):
                available[prop.id] = available.get(prop.id, 0) + count
        type_counts = dict(self.env['hotel.room.type']._read_group(
            [('property_id', 'in', self.ids)],
            groupby=['property_id'],
            aggregates=['__count'],
        ))
        for prop in self:
            prop.room_count = totals.get(prop.id, 0)
            prop.available_room_count = available.get(prop.id, 0)
            prop.room_type_count = type_counts.get(prop, 0)

    @api.depends('currency_id', 'company_id.currency_id')
    def _compute_is_foreign_currency(self):
        for prop in self:
            prop.is_foreign_currency = (
                prop.currency_id != prop.company_id.currency_id
            )

    @api.constrains('checkin_time', 'checkout_time')
    def _check_times(self):
        for prop in self:
            for value, label in ((prop.checkin_time, 'Check-in'),
                                 (prop.checkout_time, 'Check-out')):
                if not 0.0 <= value < 24.0:
                    raise ValidationError(self.env._(
                        "%(label)s time must be a 24-hour clock value between "
                        "0.0 and 23.99.", label=label,
                    ))

    @api.constrains('deposit_percent')
    def _check_deposit_percent(self):
        for prop in self:
            if not 0.0 <= prop.deposit_percent <= 100.0:
                raise ValidationError(self.env._(
                    "The deposit percentage must be between 0 and 100."
                ))

    # ------------------------------------------------------------------
    # POS
    # ------------------------------------------------------------------
    @api.model
    def _load_pos_data_domain(self, data):
        config = data['pos.config']
        if not config.hotel_property_id:
            return [('id', '=', False)]
        return [('id', '=', config.hotel_property_id.id)]

    @api.model
    def _load_pos_data_fields(self, config):
        return [
            'name', 'code', 'checkin_time', 'checkout_time',
            'currency_id', 'company_id',
        ]

    def action_view_rooms(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Rooms"),
            'res_model': 'hotel.room',
            'view_mode': 'list,form',
            'domain': [('property_id', '=', self.id)],
            'context': {'default_property_id': self.id},
        }
