# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError

WEEKDAY_FIELDS = (
    'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun',
)


class HotelSeason(models.Model):
    """A pricing period, defined as date ranges plus a weekday mask.

    Both halves matter. "Summer Escape, until 30 July" is a date range;
    "Sunday to Wednesday" is a weekday mask; the Bangladeshi weekend discount is
    both at once. Modelling them separately would have meant two mechanisms and
    two sets of bugs, so a season carries both and a night belongs to it only if
    it satisfies both.
    """

    _name = 'hotel.season'
    _description = 'Hotel Season'
    _order = 'property_id, priority desc, name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    season_type = fields.Selection(
        [
            ('peak', 'Peak'),
            ('on', 'On season'),
            ('shoulder', 'Shoulder'),
            ('off', 'Off season'),
        ],
        default='on', required=True,
    )
    priority = fields.Integer(
        default=10, required=True,
        help="When a night falls in more than one season, the highest priority "
             "wins. Give a public-holiday season a higher priority than the "
             "weekday discount it overrides.",
    )
    line_ids = fields.One2many(
        'hotel.season.line', 'season_id', string='Date Ranges',
    )
    color = fields.Integer(help="Colour used on the rate calendar.")

    # Weekday mask. All seven true by default: a plain date-range season.
    mon = fields.Boolean(string='Mon', default=True)
    tue = fields.Boolean(string='Tue', default=True)
    wed = fields.Boolean(string='Wed', default=True)
    thu = fields.Boolean(string='Thu', default=True)
    fri = fields.Boolean(string='Fri', default=True)
    sat = fields.Boolean(string='Sat', default=True)
    sun = fields.Boolean(string='Sun', default=True)

    include_public_holidays = fields.Boolean(
        help="Treat any configured public holiday as part of this season, "
             "whatever its weekday. Use it so a Tuesday national holiday is "
             "priced like a weekend rather than a weekday.",
    )
    exclude_public_holidays = fields.Boolean(
        help="Never apply this season on a public holiday. Use it on the "
             "weekday-discount season so holidays do not get the cheap rate.",
    )

    weekday_summary = fields.Char(compute='_compute_weekday_summary')
    rate_plan_ids = fields.One2many(
        'hotel.rate.plan', 'season_id', string='Rate Plans',
    )

    @api.depends(*WEEKDAY_FIELDS)
    def _compute_weekday_summary(self):
        labels = {
            'mon': 'Mon', 'tue': 'Tue', 'wed': 'Wed', 'thu': 'Thu',
            'fri': 'Fri', 'sat': 'Sat', 'sun': 'Sun',
        }
        for season in self:
            active_days = [labels[f] for f in WEEKDAY_FIELDS if season[f]]
            if len(active_days) == 7:
                season.weekday_summary = self.env._("Every day")
            elif not active_days:
                season.weekday_summary = self.env._("No day selected")
            else:
                season.weekday_summary = ", ".join(active_days)

    @api.constrains(*WEEKDAY_FIELDS)
    def _check_weekday_mask(self):
        for season in self:
            if not any(season[f] for f in WEEKDAY_FIELDS):
                raise ValidationError(self.env._(
                    "Season %(name)s has no weekday selected, so it can never "
                    "apply.", name=season.name,
                ))

    @api.constrains('exclude_public_holidays', 'include_public_holidays')
    def _check_holiday_flags(self):
        for season in self:
            if season.include_public_holidays and season.exclude_public_holidays:
                raise ValidationError(self.env._(
                    "Season %(name)s cannot both include and exclude public "
                    "holidays.", name=season.name,
                ))

    def _weekday_allowed(self, day):
        """Whether ``day`` (a ``date``) passes this season's weekday mask."""
        self.ensure_one()
        return bool(self[WEEKDAY_FIELDS[day.weekday()]])

    def matches_date(self, day, holiday_dates=None):
        """Whether ``day`` belongs to this season.

        :param holiday_dates: set of ``date`` objects that are public holidays.
            Passed in rather than queried so a 60-day availability sweep reads
            the holiday table once.
        """
        self.ensure_one()
        if not self.active:
            return False

        if holiday_dates is None:
            holiday_dates = self.env['hotel.public.holiday'].get_holiday_dates(
                self.property_id.id, day, day,
            )
        is_holiday = day in holiday_dates
        if self.exclude_public_holidays and is_holiday:
            return False

        in_range = any(
            line.date_from <= day <= line.date_to for line in self.line_ids
        )
        # A season with no date range is open-ended and relies on its mask.
        if self.line_ids and not in_range:
            return False

        if self.include_public_holidays and is_holiday:
            return True
        return self._weekday_allowed(day)

    @api.model
    def _resolve_for_date(self, property_id, day, holiday_dates=None):
        """The winning season for a single night, or an empty recordset.

        When ``holiday_dates`` is not supplied it is looked up here. Callers
        sweeping a date range should pass it in so the holiday table is read
        once, but a caller that forgets must still get the right answer rather
        than a silently holiday-blind one.
        """
        if holiday_dates is None:
            holiday_dates = self.env['hotel.public.holiday'].get_holiday_dates(
                property_id, day, day,
            )
        seasons = self.search([
            ('property_id', '=', property_id),
            ('active', '=', True),
        ], order='priority desc, id desc')
        for season in seasons:
            if season.matches_date(day, holiday_dates):
                return season
        return self.browse()


class HotelSeasonLine(models.Model):
    _name = 'hotel.season.line'
    _description = 'Season Date Range'
    _order = 'season_id, date_from'

    season_id = fields.Many2one(
        'hotel.season', required=True, index=True, ondelete='cascade',
    )
    name = fields.Char(string='Label')
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)

    _dates_ordered = models.Constraint(
        'CHECK (date_to >= date_from)',
        'A season range must end on or after it starts.',
    )

    @api.depends('date_from', 'date_to', 'name')
    def _compute_display_name(self):
        for line in self:
            label = f"{line.date_from} to {line.date_to}"
            line.display_name = f"{line.name}: {label}" if line.name else label
