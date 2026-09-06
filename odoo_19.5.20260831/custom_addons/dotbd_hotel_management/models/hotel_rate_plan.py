# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

WEEKDAY_FIELDS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')


class HotelRatePlan(models.Model):
    """What one night of one room type costs.

    Expressed either as a flat price or as a discount off the room type's rack
    rate, because that is how the offers are actually advertised: "50% off on
    weekdays, 40% off on weekends" against a published rack rate.
    """

    _name = 'hotel.rate.plan'
    _description = 'Rate Plan'
    _order = 'property_id, priority desc, id desc'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(related='property_id.currency_id', readonly=True)
    room_type_id = fields.Many2one(
        'hotel.room.type', required=True, index=True,
        domain="[('property_id', '=', property_id)]",
    )
    season_id = fields.Many2one(
        'hotel.season', index=True,
        domain="[('property_id', '=', property_id)]",
        help="Restrict the plan to nights the season matches. Leave empty for a "
             "plan that stands on its own dates and weekday mask.",
    )

    priority = fields.Integer(
        default=10, required=True,
        help="Highest priority wins when several plans match one night.",
    )

    # --- how the price is expressed ---------------------------------------
    pricing_mode = fields.Selection(
        [
            ('fixed', 'Fixed price per night'),
            ('discount', 'Percentage off the rack rate'),
        ],
        default='discount', required=True,
    )
    price = fields.Monetary(
        string='Nightly Price',
        help="Used when the pricing mode is a fixed price.",
    )
    discount_percent = fields.Float(
        string='Discount %',
        help="Used when the pricing mode is a percentage. 50 means half the "
             "rack rate.",
    )
    computed_price = fields.Monetary(
        compute='_compute_computed_price',
        help="What a night actually costs under this plan, for review.",
    )

    # --- when it applies --------------------------------------------------
    date_from = fields.Date(help="Leave empty for no start bound.")
    date_to = fields.Date(help="Leave empty for no end bound.")
    min_nights = fields.Integer(
        default=1, required=True,
        help="Plan only applies to stays of at least this many nights.",
    )
    max_nights = fields.Integer(
        help="Optional ceiling. Zero means no ceiling.",
    )

    mon = fields.Boolean(string='Mon', default=True)
    tue = fields.Boolean(string='Tue', default=True)
    wed = fields.Boolean(string='Wed', default=True)
    thu = fields.Boolean(string='Thu', default=True)
    fri = fields.Boolean(string='Fri', default=True)
    sat = fields.Boolean(string='Sat', default=True)
    sun = fields.Boolean(string='Sun', default=True)

    booking_source_ids = fields.Char(
        string='Restrict to Sources',
        help="Comma-separated booking sources this plan is valid for, for "
             "example 'website,phone'. Empty means every source.",
    )
    website_visible = fields.Boolean(
        default=True,
        help="Untick for negotiated corporate rates that should not appear on "
             "the public site.",
    )
    note = fields.Char(string='Offer Name', help="Shown to the guest, e.g. 'Summer Escape'.")

    _min_nights_positive = models.Constraint(
        'CHECK (min_nights >= 1)',
        'The minimum stay must be at least one night.',
    )
    _dates_ordered = models.Constraint(
        'CHECK (date_to IS NULL OR date_from IS NULL OR date_to >= date_from)',
        'A rate plan must end on or after it starts.',
    )

    @api.depends('pricing_mode', 'price', 'discount_percent',
                 'room_type_id.rack_rate')
    def _compute_computed_price(self):
        for plan in self:
            plan.computed_price = plan._price_for_rack(plan.room_type_id.rack_rate)

    def _price_for_rack(self, rack_rate):
        """Apply this plan to a rack rate."""
        self.ensure_one()
        if self.pricing_mode == 'fixed':
            return self.price
        return rack_rate * (1.0 - (self.discount_percent / 100.0))

    @api.constrains('discount_percent')
    def _check_discount(self):
        for plan in self:
            if not 0.0 <= plan.discount_percent <= 100.0:
                raise ValidationError(self.env._(
                    "The discount on %(name)s must be between 0 and 100 "
                    "percent.", name=plan.name,
                ))

    @api.constrains('pricing_mode', 'price')
    def _check_price(self):
        for plan in self:
            if plan.pricing_mode == 'fixed' and plan.price < 0:
                raise ValidationError(self.env._(
                    "The nightly price on %(name)s cannot be negative.",
                    name=plan.name,
                ))

    @api.constrains('min_nights', 'max_nights')
    def _check_nights(self):
        for plan in self:
            if plan.max_nights and plan.max_nights < plan.min_nights:
                raise ValidationError(self.env._(
                    "On %(name)s the maximum stay is shorter than the minimum.",
                    name=plan.name,
                ))

    @api.constrains(*WEEKDAY_FIELDS)
    def _check_weekday_mask(self):
        for plan in self:
            if not any(plan[f] for f in WEEKDAY_FIELDS):
                raise ValidationError(self.env._(
                    "Rate plan %(name)s has no weekday selected, so it can "
                    "never apply.", name=plan.name,
                ))

    @api.constrains('room_type_id', 'season_id', 'property_id')
    def _check_property_consistency(self):
        for plan in self:
            if plan.room_type_id.property_id != plan.property_id:
                raise ValidationError(self.env._(
                    "Rate plan %(name)s points at a room type from another "
                    "property.", name=plan.name,
                ))
            if plan.season_id and plan.season_id.property_id != plan.property_id:
                raise ValidationError(self.env._(
                    "Rate plan %(name)s points at a season from another "
                    "property.", name=plan.name,
                ))

    # ------------------------------------------------------------------
    # Matching
    # ------------------------------------------------------------------
    def _matches(self, day, nights, season, booking_source=None):
        """Whether this plan may price ``day`` on a stay of ``nights``."""
        self.ensure_one()
        if not self.active:
            return False
        if self.date_from and day < self.date_from:
            return False
        if self.date_to and day > self.date_to:
            return False
        if nights < self.min_nights:
            return False
        if self.max_nights and nights > self.max_nights:
            return False
        if not self[WEEKDAY_FIELDS[day.weekday()]]:
            return False
        if self.season_id and self.season_id != season:
            return False
        if booking_source and self.booking_source_ids:
            allowed = {s.strip() for s in self.booking_source_ids.split(',') if s.strip()}
            if allowed and booking_source not in allowed:
                return False
        return True

    @api.model
    def resolve_nightly_prices(self, room_type, date_from, date_to,
                               booking_source=None, forced_plan=None):
        """Price every night of a stay.

        This is the single entry point for room pricing. It returns one entry
        per night rather than an average, because a stay that crosses a season
        boundary genuinely costs different amounts on different nights and the
        guest is quoted the arithmetic, not the mean.

        :param room_type: ``hotel.room.type`` record
        :param date_from: arrival ``date``
        :param date_to: departure ``date``, exclusive
        :param booking_source: optional source code used to filter plans
        :param forced_plan: pin every night to this plan, skipping resolution.
            Used when the desk has agreed a specific rate.
        :return: list of dicts with ``date``, ``rate_plan_id``, ``season_id``,
            ``price_unit``
        """
        room_type.ensure_one()
        if not date_from or not date_to or date_to <= date_from:
            return []

        property_id = room_type.property_id.id
        nights = (date_to - date_from).days

        holiday_dates = self.env['hotel.public.holiday'].get_holiday_dates(
            property_id, date_from, date_to,
        )

        # Read the candidate plans and seasons once for the whole stay.
        seasons = self.env['hotel.season'].search([
            ('property_id', '=', property_id),
            ('active', '=', True),
        ], order='priority desc, id desc')
        plans = forced_plan or self.search([
            ('property_id', '=', property_id),
            ('room_type_id', '=', room_type.id),
            ('active', '=', True),
        ], order='priority desc, id desc')

        rack_rate = room_type.rack_rate
        result = []
        for offset in range(nights):
            day = date_from + timedelta(days=offset)

            season = next(
                (s for s in seasons if s.matches_date(day, holiday_dates)),
                self.env['hotel.season'],
            )
            plan = next(
                (p for p in plans
                 if p._matches(day, nights, season, booking_source)),
                self.env['hotel.rate.plan'],
            )

            price = plan._price_for_rack(rack_rate) if plan else rack_rate
            result.append({
                'date': day,
                'rate_plan_id': plan.id or False,
                'season_id': season.id or False,
                'price_unit': price,
            })
        return result

    @api.model
    def quote_total(self, room_type, date_from, date_to, booking_source=None):
        """Convenience: the room-only total for a stay."""
        nights = self.resolve_nightly_prices(
            room_type, date_from, date_to, booking_source,
        )
        return sum(n['price_unit'] for n in nights)
