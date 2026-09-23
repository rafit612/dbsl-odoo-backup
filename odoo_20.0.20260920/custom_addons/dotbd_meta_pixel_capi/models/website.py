# -*- coding: utf-8 -*-
from odoo import fields, models


class Website(models.Model):
    _inherit = 'website'

    meta_pixel_id = fields.Char(
        string='Meta Pixel ID',
        help='Website-specific Pixel ID. Overrides the global default from Settings. '
             'Leave empty to use the global configuration.',
    )
    meta_capi_access_token = fields.Char(
        string='CAPI Access Token',
        help='System User Access Token for server-side CAPI calls for this website. '
             'Generate it in Events Manager → Settings → Conversions API.',
    )
    meta_test_event_code = fields.Char(
        string='Test Event Code',
        help='Optional — paste the test code from Events Manager to verify CAPI events '
             'for this website without affecting real data.',
    )

    def _get_effective_pixel_id(self):
        """
        Return the active Pixel ID for this website, or False if disabled.
        Used by QWeb template to decide whether to inject the pixel code.

        Priority: website-specific pixel_id → global ir.config_parameter.
        """
        self.ensure_one()
        if self.meta_pixel_id:
            return self.meta_pixel_id
        ICP = self.env['ir.config_parameter'].sudo()
        if ICP.get_str('dotbd_meta_pixel_capi.meta_tracking', False) == 'True':
            return ICP.get_str('dotbd_meta_pixel_capi.pixel_id', False) or False
        return False

    def _get_pixel_capi_config(self):
        """
        Return (pixel_id, access_token, test_code) for CAPI calls on this website.
        Returns (None, None, None) when tracking is disabled or credentials are missing.

        Priority: website-specific fields → global ir.config_parameter.
        """
        self.ensure_one()
        if self.meta_pixel_id and self.meta_capi_access_token:
            return (
                self.meta_pixel_id,
                self.meta_capi_access_token,
                self.meta_test_event_code or None,
            )
        ICP = self.env['ir.config_parameter'].sudo()
        if ICP.get_str('dotbd_meta_pixel_capi.meta_tracking', False) != 'True':
            return None, None, None
        pixel_id = ICP.get_str('dotbd_meta_pixel_capi.pixel_id', False)
        access_token = ICP.get_str('dotbd_meta_pixel_capi.access_token', False)
        if not pixel_id or not access_token:
            return None, None, None
        return pixel_id, access_token, ICP.get_str('dotbd_meta_pixel_capi.test_event_code', False) or None


