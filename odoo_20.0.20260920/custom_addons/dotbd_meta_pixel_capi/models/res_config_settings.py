# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    """
    Settings for:
      Section A — Meta Pixel + Conversions API (website ecommerce tracking)
      Section B — Facebook Lead Ads CRM integration (lead capture via webhook)
    """
    _inherit = 'res.config.settings'

    # ── Section A: Meta Pixel + Conversions API ────────────────────────────────

    meta_tracking = fields.Boolean(
        string='Meta Pixel + Conversions API',
        config_parameter='dotbd_meta_pixel_capi.meta_tracking',
        default=False,
        help='Enable Meta Pixel (browser-side) and Conversions API (server-side) '
             'to track PageView, ViewContent, AddToCart, InitiateCheckout and Purchase.',
    )
    pixel_id = fields.Char(
        string='Pixel ID',
        config_parameter='dotbd_meta_pixel_capi.pixel_id',
        help='Your Meta Pixel ID — found in Events Manager.',
    )
    capi_access_token = fields.Char(
        string='Conversions API Access Token',
        config_parameter='dotbd_meta_pixel_capi.access_token',
        help='System User Access Token for server-side CAPI calls. '
             'Generate it in Events Manager → Settings → Conversions API.',
    )
    test_event_code = fields.Char(
        string='Test Event Code',
        config_parameter='dotbd_meta_pixel_capi.test_event_code',
        help='Optional — paste the test code from Events Manager to verify CAPI events '
             'without affecting real data.',
    )

    # ── Section B: Facebook Lead Ads ──────────────────────────────────────────

    fb_lead_ads_enabled = fields.Boolean(
        string='Facebook Lead Ads',
        config_parameter='dotbd_meta_pixel_capi.fb_lead_ads_enabled',
        default=False,
        help='Receive leads from Facebook Lead Ad forms directly into Odoo CRM.',
    )
    fb_page_access_token = fields.Char(
        string='Page Access Token',
        config_parameter='dotbd_meta_pixel_capi.fb_page_access_token',
        help='Long-lived Page Access Token used to fetch lead data from the Graph API. '
             'Generate it in Facebook Developer App → Tools → Access Token Tool.',
    )
    fb_webhook_verify_token = fields.Char(
        string='Webhook Verify Token',
        config_parameter='dotbd_meta_pixel_capi.fb_webhook_verify_token',
        help='A custom string you define (e.g. "mySecretToken123"). '
             'Enter the same string in Facebook App → Webhooks → Edit Subscription.',
    )
    fb_app_secret = fields.Char(
        string='App Secret',
        config_parameter='dotbd_meta_pixel_capi.fb_app_secret',
        help='Your Facebook App Secret — used to verify the X-Hub-Signature-256 header '
             'on incoming webhook requests. Found in App → Settings → Basic.',
    )
    fb_lead_default_team_id = fields.Many2one(
        'crm.team',
        string='Default Sales Team',
        help='Assign incoming Facebook leads to this sales team.',
    )
    fb_lead_default_user_id = fields.Many2one(
        'res.users',
        string='Default Salesperson',
        help='Assign incoming Facebook leads to this salesperson.',
    )

    # ── lifecycle ──────────────────────────────────────────────────────────────

    @api.onchange('meta_tracking')
    def _onchange_meta_tracking(self):
        if not self.meta_tracking:
            self.pixel_id = ''
            self.capi_access_token = ''
            self.test_event_code = ''

    @api.onchange('fb_lead_ads_enabled')
    def _onchange_fb_lead_ads_enabled(self):
        if not self.fb_lead_ads_enabled:
            self.fb_page_access_token = ''
            self.fb_webhook_verify_token = ''
            self.fb_app_secret = ''

    # ── Many2one fields need manual get/set (config_parameter only works for scalar) ──

    def get_values(self):
        res = super().get_values()
        ICP = self.env['ir.config_parameter'].sudo()

        # Odoo's base get_values does bool(get_param(...)) which incorrectly converts
        # the string 'False' to True. We override with an explicit equality check so
        # only the literal string 'True' enables these toggles.
        res['meta_tracking'] = ICP.get_str(
            'dotbd_meta_pixel_capi.meta_tracking', False) == 'True'
        res['fb_lead_ads_enabled'] = ICP.get_str(
            'dotbd_meta_pixel_capi.fb_lead_ads_enabled', False) == 'True'

        team_id = ICP.get_str('dotbd_meta_pixel_capi.fb_lead_default_team_id', False)
        user_id = ICP.get_str('dotbd_meta_pixel_capi.fb_lead_default_user_id', False)
        if team_id:
            try:
                res['fb_lead_default_team_id'] = int(team_id)
            except (ValueError, TypeError):
                pass
        if user_id:
            try:
                res['fb_lead_default_user_id'] = int(user_id)
            except (ValueError, TypeError):
                pass
        return res

    def set_values(self):
        super().set_values()
        ICP = self.env['ir.config_parameter'].sudo()
        # Store as the string 'True' (QWeb-readable) or delete the param entirely
        # when False — never store 'False' as a string (bool('False') == True in Python)
        ICP.set_str('dotbd_meta_pixel_capi.meta_tracking',
                      'True' if self.meta_tracking else False)
        ICP.set_str('dotbd_meta_pixel_capi.fb_lead_ads_enabled',
                      'True' if self.fb_lead_ads_enabled else False)
        ICP.set_str(
            'dotbd_meta_pixel_capi.fb_lead_default_team_id',
            self.fb_lead_default_team_id.id or '',
        )
        ICP.set_str(
            'dotbd_meta_pixel_capi.fb_lead_default_user_id',
            self.fb_lead_default_user_id.id or '',
        )
