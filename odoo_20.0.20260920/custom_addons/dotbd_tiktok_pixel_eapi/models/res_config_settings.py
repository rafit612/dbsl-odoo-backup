# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    """
    Settings for TikTok Pixel + Events API.

    All credentials are stored in ir.config_parameter under the
    dotbd_tiktok_pixel_eapi.* namespace so they survive module upgrades.
    """
    _inherit = 'res.config.settings'

    # ── TikTok Pixel + Events API ──────────────────────────────────────────────

    tiktok_tracking = fields.Boolean(
        string='TikTok Pixel + Events API',
        config_parameter='dotbd_tiktok_pixel_eapi.tiktok_tracking',
        default=False,
        help='Enable TikTok Pixel (browser-side) and Events API (server-side) '
             'to track PageView, ViewContent, AddToCart, InitiateCheckout and Purchase.',
    )
    tiktok_pixel_id = fields.Char(
        string='Pixel ID',
        config_parameter='dotbd_tiktok_pixel_eapi.pixel_id',
        help='Your TikTok Pixel ID — found in TikTok Ads Manager → Assets → Web Events.',
    )
    tiktok_access_token = fields.Char(
        string='Events API Access Token',
        config_parameter='dotbd_tiktok_pixel_eapi.access_token',
        help='Access Token for server-side Events API calls. '
             'Generate it in TikTok Ads Manager → Assets → Web Events → Settings → '
             'Generate Access Token.',
    )
    tiktok_test_event_code = fields.Char(
        string='Test Event Code',
        config_parameter='dotbd_tiktok_pixel_eapi.test_event_code',
        help='Optional — paste the test code from Events Manager → Test Events tab '
             'to verify Events API calls without affecting real data. '
             'Remove before going live.',
    )

    # ── lifecycle ──────────────────────────────────────────────────────────────

    @api.onchange('tiktok_tracking')
    def _onchange_tiktok_tracking(self):
        if not self.tiktok_tracking:
            self.tiktok_pixel_id = ''
            self.tiktok_access_token = ''
            self.tiktok_test_event_code = ''

    # ── get_values / set_values ────────────────────────────────────────────────
    # Odoo's base get_values does bool(get_param(...)) which incorrectly converts
    # the string 'False' to True. We override with an explicit equality check so
    # only the literal string 'True' enables the toggle.

    def get_values(self):
        res = super().get_values()
        ICP = self.env['ir.config_parameter'].sudo()
        res['tiktok_tracking'] = (
            ICP.get_str('dotbd_tiktok_pixel_eapi.tiktok_tracking', False) == 'True'
        )
        return res

    def set_values(self):
        super().set_values()
        ICP = self.env['ir.config_parameter'].sudo()
        # Store 'True' string (never the string 'False') — bool('False') == True in Python
        ICP.set_str(
            'dotbd_tiktok_pixel_eapi.tiktok_tracking',
            'True' if self.tiktok_tracking else False,
        )
