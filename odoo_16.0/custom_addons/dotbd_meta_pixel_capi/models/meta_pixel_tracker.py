# -*- coding: utf-8 -*-
"""
Server-side PageView CAPI event — fired directly from the QWeb template.

Why server-side PageView instead of JS relay:
  The JS relay (meta_pixel.js → /meta_pixel/event) drops events when the
  Odoo server is temporarily slow or unavailable at the moment the user's
  browser fires the fetch().  In practice this causes 5–15% gaps in CAPI
  PageView coverage (visible in Events Manager as "X fewer server events
  than pixel").

  This model generates a UUID event_id *and* fires the CAPI call during
  template rendering so every page served = one guaranteed CAPI event,
  regardless of client-side JS outcome.

  The CAPI call is made in a background daemon thread so it does NOT block
  the page response time.  Thread-safety is fine here because send_fb_capi()
  only uses requests + logging with no ORM access.

Deduplication:
  The returned event_id is embedded as window._fbPageViewId in the template.
  The browser pixel uses the same id via fbq('track', 'PageView', {}, {eventID: ...}).
  Facebook matches and deduplicates the browser + CAPI pair automatically.
"""
import logging
import threading
import uuid

from odoo import api, models

from ..utils import (
    build_capi_event, send_fb_capi,
    build_fbc_from_fbclid, extract_fbclid_from_url,
)

_logger = logging.getLogger(__name__)


class MetaPixelTracker(models.AbstractModel):
    _name = 'meta.pixel.tracker'
    _description = 'Meta Pixel Server-side Tracker'

    @api.model
    def get_pageview_event_id(self):
        """
        Called from QWeb template via t-set.

        Returns a UUID event_id string used by the browser pixel for deduplication.
        Fires CAPI PageView in a background thread — no latency added to page render.
        """
        event_id = str(uuid.uuid4())

        ICP = self.env['ir.config_parameter'].sudo()
        if ICP.get_param('dotbd_meta_pixel_capi.meta_tracking') != 'True':
            return event_id

        pixel_id = ICP.get_param('dotbd_meta_pixel_capi.pixel_id')
        access_token = ICP.get_param('dotbd_meta_pixel_capi.access_token')
        if not pixel_id or not access_token:
            return event_id

        test_code = ICP.get_param('dotbd_meta_pixel_capi.test_event_code') or None

        # Collect HTTP signals — must happen here in the request thread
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
                if not fbc:
                    fbclid = extract_fbclid_from_url(r.url)
                    if fbclid:
                        fbc = build_fbc_from_fbclid(fbclid)
                if fbc:
                    user_data['fbc'] = fbc
                source_url = r.url or ''
        except Exception:
            pass

        # Hashed PII from logged-in partner (anonymous = no PII, only non-PII signals)
        try:
            env_user = self.env.user
            if env_user and not env_user._is_public():
                from ..controllers.main import _populate_partner_pii
                _populate_partner_pii(user_data, env_user.partner_id)
        except Exception:
            pass

        event = build_capi_event(
            event_name='PageView',
            event_id=event_id,
            event_source_url=source_url,
            user_data=user_data,
            custom_data=None,
        )

        # Fire in background thread — send_fb_capi uses only requests+logging, no ORM
        threading.Thread(
            target=send_fb_capi,
            args=(pixel_id, access_token, test_code, [event]),
            daemon=True,
        ).start()

        return event_id
