# -*- coding: utf-8 -*-
"""Create the per-model on/off rows for existing AI provider lines."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'dotbd_voip_no_detect': True, 'active_test': False})
    env['dotbd.voip.speech.profile'].search([])._sync_model_lines()
