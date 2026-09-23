# -*- coding: utf-8 -*-
import uuid
import logging

from odoo import models

from ..utils import build_capi_event, send_fb_capi

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _signup_create_user(self, values):
        """Override auth_signup hook to fire CAPI CompleteRegistration."""
        user = super()._signup_create_user(values)
        try:
            self._capi_complete_registration(user)
        except Exception:
            _logger.exception('Meta CAPI CompleteRegistration error for user %s', user.id)
        return user

    def _capi_complete_registration(self, user):
        ICP = self.env['ir.config_parameter'].sudo()
        if ICP.get_str('dotbd_meta_pixel_capi.meta_tracking', False) != 'True':
            return
        pixel_id = ICP.get_str('dotbd_meta_pixel_capi.pixel_id', False)
        access_token = ICP.get_str('dotbd_meta_pixel_capi.access_token', False)
        if not pixel_id or not access_token:
            return

        # Collect HTTP signals (only available during a live request)
        user_data = {}
        source_url = ''
        try:
            from odoo.http import request as http_req
            if http_req and http_req.httprequest:
                r = http_req.httprequest
                user_data['client_ip_address'] = r.remote_addr
                user_data['client_user_agent'] = r.environ.get('HTTP_USER_AGENT', '')
                fbp = r.cookies.get('_fbp')
                if fbp:
                    user_data['fbp'] = fbp
                fbc = r.cookies.get('_fbc')
                if fbc:
                    user_data['fbc'] = fbc
                source_url = r.url
        except Exception:
            pass

        # Hashed PII from the newly created partner
        from ..controllers.main import _populate_partner_pii
        _populate_partner_pii(user_data, user.partner_id)

        event = build_capi_event(
            event_name='CompleteRegistration',
            event_id=str(uuid.uuid4()),
            event_source_url=source_url,
            user_data=user_data,
            custom_data={'status': True},
        )
        test_code = ICP.get_str('dotbd_meta_pixel_capi.test_event_code', False) or None
        send_fb_capi(pixel_id, access_token, test_code, [event])
