# -*- coding: utf-8 -*-
from odoo import fields, models


class Website(models.Model):
    _inherit = 'website'

    tiktok_pixel_id = fields.Char(
        string='TikTok Pixel ID',
        help='Website-specific Pixel ID. Overrides the global default from Settings. '
             'Leave empty to use the global configuration.',
    )
    tiktok_access_token = fields.Char(
        string='TikTok Events API Access Token',
        help='Access Token for server-side Events API calls for this website. '
             'Generate it in TikTok Ads Manager → Assets → Web Events → Settings.',
    )
    tiktok_test_event_code = fields.Char(
        string='TikTok Test Event Code',
        help='Optional — paste the test code from Events Manager to verify Events API '
             'calls for this website without affecting real data.',
    )

    def _get_effective_tiktok_pixel_id(self):
        """
        Return the active TikTok Pixel ID for this website, or False if disabled.
        Used by QWeb template to decide whether to inject the pixel code.

        Priority: website-specific pixel_id → global ir.config_parameter.
        """
        self.ensure_one()
        if self.tiktok_pixel_id:
            return self.tiktok_pixel_id
        ICP = self.env['ir.config_parameter'].sudo()
        if ICP.get_str('dotbd_tiktok_pixel_eapi.tiktok_tracking', False) == 'True':
            return ICP.get_str('dotbd_tiktok_pixel_eapi.pixel_id', False) or False
        return False

    def _get_pixel_eapi_config(self):
        """
        Return (pixel_id, access_token, test_code) for Events API calls on this website.
        Returns (None, None, None) when tracking is disabled or credentials are missing.

        Priority: website-specific fields → global ir.config_parameter.
        """
        self.ensure_one()
        if self.tiktok_pixel_id and self.tiktok_access_token:
            return (
                self.tiktok_pixel_id,
                self.tiktok_access_token,
                self.tiktok_test_event_code or None,
            )
        ICP = self.env['ir.config_parameter'].sudo()
        if ICP.get_str('dotbd_tiktok_pixel_eapi.tiktok_tracking', False) != 'True':
            return None, None, None
        pixel_id = ICP.get_str('dotbd_tiktok_pixel_eapi.pixel_id', False)
        access_token = ICP.get_str('dotbd_tiktok_pixel_eapi.access_token', False)
        if not pixel_id or not access_token:
            return None, None, None
        return (
            pixel_id,
            access_token,
            ICP.get_str('dotbd_tiktok_pixel_eapi.test_event_code', False) or None,
        )
