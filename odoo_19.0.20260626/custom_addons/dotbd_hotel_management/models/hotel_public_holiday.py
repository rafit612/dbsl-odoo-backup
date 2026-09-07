# -*- coding: utf-8 -*-
from odoo import api, fields, models


class HotelPublicHoliday(models.Model):
    """Dates that price differently from their weekday.

    Bangladesh has a Friday-Saturday weekend and a long list of government
    holidays; a resort prices both at the weekend rate. Rather than asking staff
    to hand-edit season ranges every year, holidays live here and the season
    resolver consults them.
    """

    _name = 'hotel.public.holiday'
    _description = 'Public Holiday'
    _order = 'date desc'

    name = fields.Char(required=True)
    date = fields.Date(required=True, index=True)
    property_id = fields.Many2one(
        'hotel.property', index=True, ondelete='cascade',
        help="Leave empty to apply the holiday to every property.",
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    is_weekly_off = fields.Boolean(
        help="Marks a recurring weekly day off rather than a one-off national "
             "holiday. Informational: the weekday mask on the season already "
             "handles recurrence.",
    )
    note = fields.Char()

    _date_unique = models.Constraint(
        'unique (property_id, date)',
        'That date is already recorded as a holiday for this property.',
    )

    @api.model
    def get_holiday_dates(self, property_id, date_from, date_to):
        """``set`` of holiday dates in the window, for one property.

        Read once per pricing sweep and handed to the season resolver.
        """
        holidays = self.search_fetch([
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('property_id', 'in', (property_id, False)),
        ], ['date'])
        return {h.date for h in holidays}
