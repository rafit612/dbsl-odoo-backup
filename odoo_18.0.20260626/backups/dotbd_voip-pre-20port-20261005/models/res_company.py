# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    dotbd_voip_log_calls = fields.Boolean(
        string='Log Calls in Chatter', default=True,
        help='When a call ends, post its summary (duration, outcome, note) in the '
             'chatter of the record it was made from, or of the contact.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dotbd_voip_log_calls = fields.Boolean(related='company_id.dotbd_voip_log_calls', readonly=False)
