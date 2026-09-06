# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    show_widgets = fields.Boolean(string='Show Widgets', default=True)
    show_salat_times = fields.Boolean(string='Show Salat Times')
    show_ramadan_info = fields.Boolean(string='Show Ramadan Info')
    show_hijri_calendar = fields.Boolean(string='Show Hijri Calendar')
    show_bangla_calendar = fields.Boolean(string='Show Bangla Calendar')
    show_project_stats = fields.Boolean(string='Show Project Stats')
    show_sales_stats = fields.Boolean(string='Show Sales Stats')
    show_check_in_time = fields.Boolean(string='Show Check-in Time')
    show_holidays = fields.Boolean(string='Show Public Holidays')
    show_notices = fields.Boolean(string='Show Notices')
    show_birthday_wishes = fields.Boolean(string='Show Birthday Wishes')
    show_time_off_summary = fields.Boolean(string='Show Time Off Summary')
    
    hijri_offset = fields.Integer(string='Hijri Date Offset', default=0, help="Add or subtract days to adjust Hijri date.")
    bangla_offset = fields.Integer(string='Bangla Date Offset', default=0, help="Add or subtract days to adjust Bangla date.")
