# -*- coding: utf-8 -*-
import uuid
import logging

from odoo import models

from ..utils import build_tiktok_event, send_tiktok_eapi
from ..controllers.main import _populate_partner_pii

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _signup_create_user(self, values):
        """Override auth_signup hook to fire Events API CompleteRegistration."""
        user = super()._signup_create_user(values)
        try:
            self._eapi_complete_registration(user)
        except Exception:
            _logger.exception(
                'TikTok EAPI CompleteRegistration error for user %s', user.id
            )
        return user

    def _eapi_complete_registration(self, user):
        ICP = self.env['ir.config_parameter'].sudo()
        if ICP.get_str('dotbd_tiktok_pixel_eapi.tiktok_tracking', False) != 'True':
            return
        pixel_id = ICP.get_str('dotbd_tiktok_pixel_eapi.pixel_id', False)
        access_token = ICP.get_str('dotbd_tiktok_pixel_eapi.access_token', False)
        if not pixel_id or not access_token:
            return

        user_data = {}
        page_url = ''
        try:
            from odoo.http import request as http_req
            if http_req and http_req.httprequest:
                r = http_req.httprequest
                user_data['ip'] = r.remote_addr
                user_data['user_agent'] = r.environ.get('HTTP_USER_AGENT', '')
                ttp = r.cookies.get('_ttp')
                if ttp:
                    user_data['ttp'] = ttp
                ttclid = r.cookies.get('ttclid')
                if ttclid:
                    user_data['ttclid'] = ttclid
                page_url = r.url or ''
        except Exception:
            pass

        _populate_partner_pii(user_data, user.partner_id)

        test_code = ICP.get_str('dotbd_tiktok_pixel_eapi.test_event_code', False) or None
        event = build_tiktok_event(
            event_name='CompleteRegistration',
            event_id=str(uuid.uuid4()),
            page_url=page_url,
            user_data=user_data,
            properties={'status': 'registered'},
        )
        send_tiktok_eapi(pixel_id, access_token, test_code, [event])
