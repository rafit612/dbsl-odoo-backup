# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    show_widgets = fields.Boolean(related='company_id.show_widgets', readonly=False)
    show_salat_times = fields.Boolean(related='company_id.show_salat_times', readonly=False)
    show_ramadan_info = fields.Boolean(related='company_id.show_ramadan_info', readonly=False)
    show_hijri_calendar = fields.Boolean(related='company_id.show_hijri_calendar', readonly=False)
    show_bangla_calendar = fields.Boolean(related='company_id.show_bangla_calendar', readonly=False)
    show_project_stats = fields.Boolean(related='company_id.show_project_stats', readonly=False)
    show_sales_stats = fields.Boolean(related='company_id.show_sales_stats', readonly=False)
    show_check_in_time = fields.Boolean(related='company_id.show_check_in_time', readonly=False)
    show_holidays = fields.Boolean(related='company_id.show_holidays', readonly=False)
    show_notices = fields.Boolean(related='company_id.show_notices', readonly=False)
    show_birthday_wishes = fields.Boolean(related='company_id.show_birthday_wishes', readonly=False)
    show_time_off_summary = fields.Boolean(related='company_id.show_time_off_summary', readonly=False)

    hijri_offset = fields.Integer(related='company_id.hijri_offset', readonly=False)
    bangla_offset = fields.Integer(related='company_id.bangla_offset', readonly=False)
