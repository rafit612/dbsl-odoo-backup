# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Bunny Stream — library
    bunny_library_id = fields.Char(
        string="Bunny Default Library ID",
        config_parameter='website_slides_external_video.bunny_library_id',
        help="Your Bunny Stream Library ID (a number, e.g. 657407 - visible in "
             "the Bunny dashboard URL when a library is open, or under the "
             "library's API settings). Set this once so you can paste just "
             "the Video GUID when adding a video, since Bunny's dashboard no "
             "longer shows a full copyable link."
    )
    bunny_api_key = fields.Char(
        string="Bunny API Key",
        config_parameter='website_slides_external_video.bunny_api_key',
        help="Your Bunny Stream Library's 'Video Library API Key' (Bunny "
             "dashboard: Library -> API). Required to upload videos to Bunny "
             "directly from a slide, edit/delete them, and fetch their "
             "status/duration/thumbnail. Not required for basic playback - "
             "leave empty if you only paste links copied from Bunny's own "
             "dashboard. Never sent to the browser."
    )
    bunny_collection_id = fields.Char(
        string="Bunny Default Collection ID",
        config_parameter='website_slides_external_video.bunny_collection_id',
        help="Optional. If set, videos uploaded from a slide default into this "
             "collection unless a different one is picked in the upload dialog. "
             "Leave empty to upload with no collection by default."
    )

    # Watermark
    watermark_identifier = fields.Selection(
        [
            ('email', 'Email address'),
            ('phone', 'Mobile / Phone number'),
            ('name', 'Full name'),
            ('name_phone', 'Name + Mobile / Phone'),
        ],
        string="Watermark Shows",
        default='email',
        config_parameter='website_slides_external_video.watermark_identifier',
        help="Which detail is floated over the video to identify the viewer. "
             "If the chosen one is empty for a given attendee, the others are "
             "used as a fallback so the watermark is never blank."
    )

    # Bunny Stream — security
    bunny_token_auth_enabled = fields.Boolean(
        string="Bunny token authentication",
        config_parameter='website_slides_external_video.bunny_token_auth_enabled',
        help="Turn on if you enabled 'Embed view token authentication' or "
             "'CDN token authentication' inside your Bunny Stream library. "
             "Each iframe URL will be signed server-side with a temporary token."
    )
    bunny_token_key = fields.Char(
        string="Bunny Token Authentication Key",
        config_parameter='website_slides_external_video.bunny_token_key',
        help="The 'Token authentication key' from your Bunny library "
             "(Settings -> Security tab). Used to sign playback URLs. "
             "Never sent to the browser."
    )
    bunny_token_expiry_minutes = fields.Integer(
        string="Token expiry (minutes)",
        default=60,
        config_parameter='website_slides_external_video.bunny_token_expiry_minutes',
        help="How long each signed Bunny URL remains valid. Default 60 minutes. "
             "Lower = stricter, but users on slow networks may need to refresh."
    )
    bunny_security_mode = fields.Selection(
        [
            ('flexible', 'Flexible (no signing)'),
            ('strict', 'Strict (sign every Bunny URL)'),
        ],
        string="Bunny Security Mode",
        default='flexible',
        config_parameter='website_slides_external_video.bunny_security_mode',
        help="Flexible: paste any URL, no signing. Use when Bunny token auth is off.\n"
             "Strict: every Bunny URL is signed server-side. Required when Bunny "
             "token auth or DRM is enabled in the library."
    )

    # Bunny Stream — webhook
    bunny_webhook_secret = fields.Char(
        string="Bunny Read-Only API Key",
        config_parameter='website_slides_external_video.bunny_webhook_secret',
        help="Your Bunny library's 'Read-Only API Key' (Bunny dashboard: "
             "Library -> API). Used only to verify that webhook calls really "
             "come from Bunny (HMAC-SHA256 signature check) - not used for "
             "any other API call. Leave empty to not use webhooks; status "
             "then only updates when you click Refresh."
    )
    bunny_webhook_url = fields.Char(
        string="Webhook URL to paste into Bunny",
        compute='_compute_bunny_webhook_url',
        help="Paste this into your Bunny library's Security -> Webhook URL "
             "field. Bunny will then notify Odoo the instant a video's "
             "encoding status changes, instead of waiting for a manual "
             "Refresh."
    )

    @api.depends_context('uid')
    def _compute_bunny_webhook_url(self):
        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', False) or ''
        for rec in self:
            rec.bunny_webhook_url = '%s/elearning/bunny/webhook' % base_url.rstrip('/')
