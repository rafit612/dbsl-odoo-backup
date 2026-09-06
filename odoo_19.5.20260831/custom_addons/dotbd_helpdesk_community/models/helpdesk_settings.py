# -- coding: utf-8 --
from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    helpdesk_auto_close_resolved = fields.Boolean(
        string='Auto-close Resolved Tickets',
        config_parameter='helpdesk.auto_close_resolved',
    )
    helpdesk_auto_close_days = fields.Integer(
        string='Days Before Auto-close',
        config_parameter='helpdesk.auto_close_days',
        default=7,
    )
