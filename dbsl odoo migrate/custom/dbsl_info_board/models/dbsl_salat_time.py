# -*- coding: utf-8 -*-
from odoo import api, fields, models


class DbslSalatTime(models.Model):
    _name = 'dbsl.salat.time'
    _description = 'Daily Prayer Times'
    _order = 'id desc'

    name = fields.Char(string='Schedule Name', required=True, default='Default Schedule')
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company, required=True)
    fajr = fields.Float(string='Fajr', required=True)
    sunrise = fields.Float(string='Sunrise', required=True, default=6.0)
    dhuhr = fields.Float(string='Dhuhr', required=True)
    asr = fields.Float(string='Asr', required=True)
    maghrib = fields.Float(string='Maghrib', required=True)
    isha = fields.Float(string='Isha', required=True)
    active = fields.Boolean(default=True)

    @api.depends('name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = rec.name

    def _float_to_time_str(self, float_time):
        """Convert float time (e.g., 5.25) to string (e.g., '5:15 AM')."""
        hours = int(float_time)
        minutes = int(round((float_time - hours) * 60))
        period = 'AM' if hours < 12 else 'PM'
        display_hours = hours if hours <= 12 else hours - 12
        if display_hours == 0:
            display_hours = 12
        return f"{display_hours}:{minutes:02d} {period}"

    def get_today_salat_times(self, company_id):
        """Get the active salat schedule for the company."""
        # Get the latest active schedule
        schedule = self.search([
            ('company_id', '=', company_id),
            ('active', '=', True),
        ], limit=1)
        if not schedule:
            return {}
        return {
            'fajr': schedule.fajr,
            'sunrise': schedule.sunrise,
            'dhuhr': schedule.dhuhr,
            'asr': schedule.asr,
            'maghrib': schedule.maghrib,
            'isha': schedule.isha,
            'fajr_str': schedule._float_to_time_str(schedule.fajr),
            'sunrise_str': schedule._float_to_time_str(schedule.sunrise),
            'dhuhr_str': schedule._float_to_time_str(schedule.dhuhr),
            'asr_str': schedule._float_to_time_str(schedule.asr),
            'maghrib_str': schedule._float_to_time_str(schedule.maghrib),
            'isha_str': schedule._float_to_time_str(schedule.isha),
        }
