# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
from odoo import fields, models


class BunnyWebhookLog(models.Model):
    """Every call received on /elearning/bunny/webhook, kept for debugging
    ("is Bunny even calling us?", "why didn't this video update?")."""
    _name = 'website.slides.external.video.bunny.webhook.log'
    _description = 'Bunny Webhook Log'
    _order = 'create_date desc'
    _rec_name = 'guid'

    library_id = fields.Char(readonly=True)
    guid = fields.Char('Video GUID', readonly=True)
    status_label = fields.Char('Status', readonly=True)
    signature_valid = fields.Boolean(readonly=True)
    matched_count = fields.Integer('Records Updated', readonly=True)
    raw_payload = fields.Text(readonly=True)
    remote_addr = fields.Char(readonly=True)
    error = fields.Char(readonly=True)
