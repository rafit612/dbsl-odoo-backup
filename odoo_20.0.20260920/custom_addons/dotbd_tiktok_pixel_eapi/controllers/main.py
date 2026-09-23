# -*- coding: utf-8 -*-
"""
HTTP controller: /tiktok_pixel/event (JSON-RPC relay)

Relay flow
──────────
1. Browser pixel fires ttq.track('EventName', properties, {event_id: uuid})
2. tiktok_pixel.js immediately POSTs the same event_id + properties to this endpoint
3. This controller calls the TikTok Events API server-side with identical event_id
4. TikTok deduplicates the browser + server pair via matching event_id (48-hour window)

This guarantees every browser pixel event has a corresponding server-side event,
giving TikTok server-side signals (IP, UA, ttp, ttclid) it cannot get from the pixel alone.
"""
import logging

from odoo import http
from odoo.http import request

from ..utils import (
    hash_email, hash_phone, hash_external_id,
    extract_ttclid_from_url,
    build_tiktok_event, send_tiktok_eapi,
)

_logger = logging.getLogger(__name__)


class TikTokPixelController(http.Controller):

    @http.route('/tiktok_pixel/event', type='jsonrpc', auth='public', website=True, csrf=False)
    def track_event(
        self,
        event_name,
        event_id,
        page_url,
        page_referrer=None,
        properties=None,
        ttclid=None,
        **kwargs,
    ):
        """
        Relay a browser pixel event to the TikTok Events API.

        Called by tiktok_pixel.js immediately after ttq.track(...) so that
        TikTok can deduplicate the pixel + Events API pair via the shared event_id.

        Parameters received from JS:
          event_name    — TikTok standard event name (e.g. 'Purchase')
          event_id      — UUID matching the ttq.track() call's {event_id}
          page_url      — current page URL
          page_referrer — referrer URL (optional)
          properties    — event properties dict (optional)
          ttclid        — TikTok click ID from URL/cookie (optional, JS passes it)
        """
        website = getattr(request, 'website', None)
        if website:
            pixel_id, access_token, test_code = website.sudo()._get_pixel_eapi_config()
        else:
            ICP = request.env['ir.config_parameter'].sudo()
            if ICP.get_str('dotbd_tiktok_pixel_eapi.tiktok_tracking', False) != 'True':
                return {'status': 'disabled'}
            pixel_id = ICP.get_str('dotbd_tiktok_pixel_eapi.pixel_id', False)
            access_token = ICP.get_str('dotbd_tiktok_pixel_eapi.access_token', False)
            test_code = ICP.get_str('dotbd_tiktok_pixel_eapi.test_event_code', False) or None

        if not pixel_id or not access_token:
            _logger.warning(
                'TikTok relay rejected: missing config (pixel=%s, token=%s) for event=%s',
                bool(pixel_id), bool(access_token), event_name,
            )
            return {'status': 'missing_config'}

        user_data = self._build_user_data(ttclid_from_js=ttclid, page_url=page_url)

        _logger.info(
            'TikTok relay: event=%s event_id=%s pixel=%s url=%s',
            event_name, event_id, pixel_id, (page_url or '')[:100],
        )

        event = build_tiktok_event(
            event_name=event_name,
            event_id=event_id,
            page_url=page_url or '',
            page_referrer=page_referrer or '',
            user_data=user_data,
            properties=properties or None,
        )
        result = send_tiktok_eapi(pixel_id, access_token, test_code, [event])
        return {'status': 'ok', 'tt_response': result}

    def _build_user_data(self, ttclid_from_js=None, page_url=None):
        """
        Assemble user_data from the current HTTP request + logged-in partner.

        Non-PII (plain text):    ip, user_agent, ttp, ttclid
        PII (SHA-256 hashed):    email, phone (E.164), external_id
        """
        http_req = request.httprequest

        user_data = {
            'ip': http_req.remote_addr,
            'user_agent': http_req.environ.get('HTTP_USER_AGENT', ''),
        }

        # _ttp cookie (TikTok pixel cookie — never hashed)
        ttp = http_req.cookies.get('_ttp')
        if ttp:
            user_data['ttp'] = ttp

        # ttclid: 1) cookie  2) passed by JS  3) from page URL
        ttclid = (
            http_req.cookies.get('ttclid')
            or ttclid_from_js
            or extract_ttclid_from_url(page_url)
        )
        if ttclid:
            user_data['ttclid'] = ttclid

        # Hashed PII from logged-in partner
        env_user = request.env.user
        if env_user and not env_user._is_public():
            _populate_partner_pii(user_data, env_user.partner_id)

        return user_data


# ── Shared helpers ─────────────────────────────────────────────────────────────

def _populate_partner_pii(user_data: dict, partner) -> None:
    """
    Fill user_data with hashed PII from an Odoo res.partner.

    TikTok Events API only hashes 3 PII fields (unlike Meta which hashes 11).
    All other signals are passed as plain text.

    Spec: https://business-api.tiktok.com/portal/docs/parameters/v1.3
    """
    em = hash_email(partner.email)
    if em:
        user_data['email'] = em

    raw_phone = partner.phone or getattr(partner, 'mobile', None)
    ph = hash_phone(raw_phone)
    if ph:
        user_data['phone_number'] = ph

    ext = hash_external_id(partner.id)
    if ext:
        user_data['external_id'] = ext
