# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    document_deletion_delay = fields.Integer(
        string='Deletion Delay (days)', default=30,
        config_parameter='document_management.deletion_delay',
        help='Time before documents in the Trash are permanently deleted.')
