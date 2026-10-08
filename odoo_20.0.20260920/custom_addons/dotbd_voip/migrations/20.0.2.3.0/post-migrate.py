# -*- coding: utf-8 -*-
"""AI provider lines get their "Used For" jobs; model rows found by detection
are marked as detected (rows the admin adds later are kept on re-detection)."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'dotbd_voip_no_detect': True, 'active_test': False})
    cr.execute("UPDATE dotbd_voip_speech_model SET auto = TRUE WHERE auto IS NOT TRUE")
    lines = env['dotbd.voip.speech.profile'].search([])
    lines.filtered(lambda line: not line.job_ids)._set_default_jobs()
    lines._sync_model_lines()
