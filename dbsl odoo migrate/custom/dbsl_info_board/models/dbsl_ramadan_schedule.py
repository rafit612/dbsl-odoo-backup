# -*- coding: utf-8 -*-
from odoo import api, fields, models


class DbslRamadanSchedule(models.Model):
    _name = 'dbsl.ramadan.schedule'
    _description = 'Ramadan Daily Schedule'
    _order = 'year desc, ramadan_day asc'
    _rec_name = 'display_name'

    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company, required=True)
    year = fields.Integer(string='Year (Gregorian)', required=True,
                          default=lambda self: fields.Date.context_today(self).year)
    ramadan_day = fields.Integer(string='Ramadan Day', required=True)
    date = fields.Date(string='Gregorian Date', required=True)
    day_name = fields.Char(string='Day Name', compute='_compute_day_name', store=True)
    fajr_time = fields.Float(string='Fajr Azaan Time', required=True)
    sehri_time = fields.Float(string='Sehri End Time', required=True)
    iftar_time = fields.Float(string='Iftar Time', required=True)
    active = fields.Boolean(default=True)

    # String fields for easier import
    sehri_time_str = fields.Char(string='Sehri Time (Import)')
    fajr_time_str = fields.Char(string='Fajr Time (Import)')
    iftar_time_str = fields.Char(string='Iftar Time (Import)')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._parse_import_times(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._parse_import_times(vals)
        return super().write(vals)

    def _parse_import_times(self, vals):
        """Parse string times from import if float times are missing or zero."""
        time_fields = {
            'sehri_time_str': 'sehri_time',
            'fajr_time_str': 'fajr_time',
            'iftar_time_str': 'iftar_time'
        }
        for str_field, float_field in time_fields.items():
            if vals.get(str_field) and not vals.get(float_field):
                vals[float_field] = self._parse_time_str(vals[str_field])

    def _parse_time_str(self, time_str):
        """Parse various time string formats to float."""
        if not time_str:
            return 0.0
        try:
            # Handle "HH:MM:SS AM/PM" or "HH:MM AM/PM" or "HH:MM"
            import datetime
            time_str = time_str.strip().upper()
            
            # Remove seconds if present to simplify parsing logic for common formats
            # This is a basic parser, Odoo has tools but we want to be robust
            
            # Simple conversion for standard formats
            dt = None
            for fmt in ('%I:%M %p', '%H:%M', '%I:%M:%S %p', '%H:%M:%S'):
                try:
                    dt = datetime.datetime.strptime(time_str, fmt)
                    break
                except ValueError:
                    continue
            
            if dt:
                return dt.hour + dt.minute / 60.0
            return 0.0
        except Exception:
            return 0.0

    @api.depends('date')
    def _compute_day_name(self):
        for rec in self:
            if rec.date:
                rec.day_name = rec.date.strftime('%A')
            else:
                rec.day_name = ''

    @api.depends('ramadan_day', 'year')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"Ramadan Day {rec.ramadan_day} ({rec.year})"

    _sql_constraints = [
        ('unique_ramadan_day_year_company',
         'unique(year, ramadan_day, company_id)',
         'Each Ramadan day must be unique per year per company!'),
        ('check_ramadan_day',
         'CHECK(ramadan_day >= 1 AND ramadan_day <= 30)',
         'Ramadan day must be between 1 and 30!'),
    ]

    def action_shift_date_forward(self):
        """Shift the Gregorian date of selected records by +1 day."""
        for rec in self:
            if rec.date:
                rec.date = fields.Date.add(rec.date, days=1)

    def action_shift_date_backward(self):
        """Shift the Gregorian date of selected records by -1 day."""
        for rec in self:
            if rec.date:
                rec.date = fields.Date.add(rec.date, days=-1)

    def _float_to_time_str(self, float_time):
        """Convert float time to display string."""
        hours = int(float_time)
        minutes = int(round((float_time - hours) * 60))
        period = 'AM' if hours < 12 else 'PM'
        display_hours = hours if hours <= 12 else hours - 12
        if display_hours == 0:
            display_hours = 12
        return f"{display_hours}:{minutes:02d} {period}"

    def get_today_ramadan_info(self, company_id):
        """Get Ramadan info for today. Returns empty dict if not Ramadan."""
        today = fields.Date.context_today(self)
        today_schedule = self.search([
            ('company_id', '=', company_id),
            ('date', '=', today),
            ('active', '=', True),
        ], limit=1)

        if not today_schedule:
            return {'is_ramadan': False}

        # Get total days this Ramadan year
        total_days = self.search_count([
            ('company_id', '=', company_id),
            ('year', '=', today_schedule.year),
            ('active', '=', True),
        ])

        # Get tomorrow's schedule for next sehri
        tomorrow = fields.Date.add(today, days=1)
        tomorrow_schedule = self.search([
            ('company_id', '=', company_id),
            ('date', '=', tomorrow),
            ('active', '=', True),
        ], limit=1)

        result = {
            'is_ramadan': True,
            'ramadan_day': today_schedule.ramadan_day,
            'total_days': total_days,
            'sehri_time': today_schedule.sehri_time,
            'iftar_time': today_schedule.iftar_time,
            'sehri_str': today_schedule._float_to_time_str(today_schedule.sehri_time),
            'iftar_str': today_schedule._float_to_time_str(today_schedule.iftar_time),
            'next_sehri_str': False,
            'next_sehri_time': False,
        }

        if tomorrow_schedule:
            result['next_sehri_str'] = tomorrow_schedule._float_to_time_str(tomorrow_schedule.sehri_time)
            result['next_sehri_time'] = tomorrow_schedule.sehri_time

        return result
