# -*- coding: utf-8 -*-
"""
Two HTTP controllers:

  /meta_pixel/event            (JSON-RPC)  — relay pixel events to Facebook CAPI
  /facebook/leads/webhook      (HTTP)      — receive Facebook Lead Ads notifications

Facebook Lead Ads webhook flow
──────────────────────────────
Setup (one-time, in Facebook Developer App):
  1. Add product: Webhooks
  2. Subscribe to Page → leadgen field
  3. Callback URL:  https://{your-domain}/facebook/leads/webhook
  4. Verify Token:  the string set in Website → Settings → Facebook Lead Ads → Verify Token

Runtime (per new lead):
  GET  /facebook/leads/webhook   Facebook calls to verify the subscription
  POST /facebook/leads/webhook   Facebook calls when a Lead Ad form is submitted

The POST handler:
  1. Verifies the X-Hub-Signature-256 HMAC (if App Secret is configured)
  2. Parses the `leadgen` change entry
  3. Delegates to crm.lead._process_facebook_webhook() which calls the
     Graph API to fetch full lead data and creates the crm.lead record
"""
import hashlib
import hmac
import json
import logging

from odoo import http
from odoo.http import request

from ..utils import (
    hash_email, hash_phone, hash_fn, hash_ln, hash_city, hash_state,
    hash_zip, hash_country, hash_gender, hash_dob, hash_external_id,
    build_fbc_from_fbclid, extract_fbclid_from_url,
    build_capi_event, send_fb_capi,
)

_logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════════════
#  Meta Pixel / CAPI relay
# ══════════════════════════════════════════════════════════════════════════════

class MetaPixelController(http.Controller):

    @http.route('/meta_pixel/event', type='jsonrpc', auth='public', website=True, csrf=False)
    def track_event(
        self,
        event_name,
        event_id,
        event_source_url,
        custom_data=None,
        fbclid=None,
        **kwargs,
    ):
        """
        Relay a browser pixel event to the Facebook Conversions API.

        Called by meta_pixel.js immediately after fbq('track', ...) so that
        Facebook can deduplicate the pixel + CAPI pair via the shared event_id.
        """
        website = getattr(request, 'website', None)
        if website:
            pixel_id, access_token, test_code = website.sudo()._get_pixel_capi_config()
        else:
            ICP = request.env['ir.config_parameter'].sudo()
            if ICP.get_str('dotbd_meta_pixel_capi.meta_tracking', False) != 'True':
                return {'status': 'disabled'}
            pixel_id = ICP.get_str('dotbd_meta_pixel_capi.pixel_id', False)
            access_token = ICP.get_str('dotbd_meta_pixel_capi.access_token', False)
            test_code = ICP.get_str('dotbd_meta_pixel_capi.test_event_code', False) or None

        if not pixel_id or not access_token:
            return {'status': 'missing_config'}

        user_data = self._build_user_data(
            event_source_url=event_source_url,
            fbclid_from_js=fbclid,
        )

        event = build_capi_event(
            event_name=event_name,
            event_id=event_id,
            event_source_url=event_source_url or '',
            user_data=user_data,
            custom_data=custom_data or None,
        )
        result = send_fb_capi(pixel_id, access_token, test_code, [event])
        return {'status': 'ok', 'fb_response': result}

    def _build_user_data(self, event_source_url=None, fbclid_from_js=None):
        """
        Assemble user_data from the current HTTP request + logged-in partner.

        Non-PII (sent plain, never hashed):  client_ip_address, client_user_agent, fbp, fbc
        PII (SHA-256 hashed):                em, ph, fn, ln, ct, st, zp, country,
                                             external_id, db, ge
        """
        http_req = request.httprequest

        user_data = {
            'client_ip_address': http_req.remote_addr,
            'client_user_agent': http_req.environ.get('HTTP_USER_AGENT', ''),
        }

        # fbp — Facebook Browser ID cookie (never hashed)
        fbp = http_req.cookies.get('_fbp')
        if fbp:
            user_data['fbp'] = fbp

        # fbc — Facebook Click ID (never hashed)
        # Priority: 1) _fbc cookie  2) fbclid from JS  3) fbclid in source URL
        fbc = http_req.cookies.get('_fbc')
        if not fbc:
            fbclid = fbclid_from_js or extract_fbclid_from_url(event_source_url)
            if fbclid:
                fbc = build_fbc_from_fbclid(fbclid)
        if fbc:
            user_data['fbc'] = fbc

        # PII from logged-in partner
        env_user = request.env.user
        if env_user and not env_user._is_public():
            _populate_partner_pii(user_data, env_user.partner_id)

        return user_data


# ══════════════════════════════════════════════════════════════════════════════
#  Facebook Lead Ads webhook
# ══════════════════════════════════════════════════════════════════════════════

class FacebookLeadsController(http.Controller):

    @http.route(
        '/facebook/leads/webhook',
        type='http',
        auth='none',
        csrf=False,
        methods=['GET', 'POST'],
        save_session=False,
    )
    def facebook_leads_webhook(self, **kwargs):
        """
        Single endpoint for Facebook Lead Ads webhook.

        GET  — hub.challenge verification during subscription setup
        POST — lead notification when a form is submitted
        """
        if request.httprequest.method == 'GET':
            return self._verify_webhook(**kwargs)
        return self._handle_lead_notification()

    # ── GET: hub challenge ─────────────────────────────────────────────────────

    def _verify_webhook(self, **kwargs):
        """
        Respond to Facebook's webhook verification challenge.

        Facebook sends:
          ?hub.mode=subscribe&hub.verify_token=<token>&hub.challenge=<challenge>

        We return hub.challenge as plain text if the token matches.
        """
        mode = kwargs.get('hub.mode')
        token = kwargs.get('hub.verify_token', '')
        challenge = kwargs.get('hub.challenge', '')

        if mode != 'subscribe':
            return http.Response('Bad Request: expected hub.mode=subscribe', status=400)

        ICP = request.env['ir.config_parameter'].sudo()
        stored_token = ICP.get_str('dotbd_meta_pixel_capi.fb_webhook_verify_token', '')

        if not stored_token:
            _logger.warning('Facebook webhook: fb_webhook_verify_token not configured')
            return http.Response('Forbidden: verify token not configured', status=403)

        if not hmac.compare_digest(token, stored_token):
            _logger.warning('Facebook webhook verification failed: token mismatch')
            return http.Response('Forbidden: token mismatch', status=403)

        _logger.info('Facebook Lead Ads webhook verified successfully')
        return http.Response(challenge, status=200, content_type='text/plain; charset=utf-8')

    # ── POST: lead notification ────────────────────────────────────────────────

    def _handle_lead_notification(self):
        """
        Process a Facebook leadgen webhook notification.

        Facebook always expects a 200 response within ~5 seconds or it will
        retry. We return 200 immediately regardless of internal processing errors.
        """
        raw_body = request.httprequest.get_data()

        # Signature verification (recommended; only active when App Secret is set)
        ICP = request.env['ir.config_parameter'].sudo()
        app_secret = ICP.get_str('dotbd_meta_pixel_capi.fb_app_secret', False)
        if app_secret:
            sig_header = request.httprequest.headers.get('X-Hub-Signature-256', '')
            if not _verify_hub_signature(raw_body, app_secret, sig_header):
                _logger.warning('Facebook webhook: invalid X-Hub-Signature-256 — rejected')
                return http.Response('Forbidden', status=403)

        if not ICP.get_str('dotbd_meta_pixel_capi.fb_lead_ads_enabled', False) == 'True':
            return http.Response('EVENT_RECEIVED', status=200)

        try:
            payload = json.loads(raw_body)
            request.env['crm.lead'].sudo()._process_facebook_webhook(payload)
        except json.JSONDecodeError:
            _logger.error('Facebook webhook: invalid JSON body')
        except Exception:
            _logger.exception('Facebook webhook: unexpected error processing lead')

        # Always ACK to prevent Facebook from retrying
        return http.Response('EVENT_RECEIVED', status=200)


# ══════════════════════════════════════════════════════════════════════════════
#  Shared helpers
# ══════════════════════════════════════════════════════════════════════════════

def _verify_hub_signature(body: bytes, app_secret: str, signature_header: str) -> bool:
    """
    Verify the X-Hub-Signature-256 header sent by Facebook on every webhook POST.

    Format:  sha256=<hex_digest>
    Facebook computes:  HMAC-SHA256(app_secret, raw_request_body)
    """
    if not signature_header.startswith('sha256='):
        return False
    expected = 'sha256=' + hmac.new(
        app_secret.encode('utf-8'),
        body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(signature_header, expected)


def _populate_partner_pii(user_data: dict, partner) -> None:
    """
    Fill user_data with hashed PII from an Odoo res.partner.

    All values are SHA-256 hashed per the CAPI customer information spec:
    https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/customer-information-parameters
    """
    em = hash_email(partner.email)
    if em:
        user_data['em'] = [em]

    phones = list({p for p in [
        partner.phone,
        getattr(partner, 'mobile', None),
    ] if p})
    ph_hashed = [h for h in (hash_phone(p) for p in phones) if h]
    if ph_hashed:
        user_data['ph'] = ph_hashed

    if partner.name:
        parts = partner.name.strip().split(' ', 1)
        fn = hash_fn(parts[0])
        if fn:
            user_data['fn'] = [fn]
        if len(parts) > 1 and parts[1].strip():
            ln = hash_ln(parts[1])
            if ln:
                user_data['ln'] = [ln]

    ct = hash_city(partner.city)
    if ct:
        user_data['ct'] = [ct]

    if partner.state_id:
        st = hash_state(partner.state_id.code, partner.state_id.name)
        if st:
            user_data['st'] = [st]

    zp = hash_zip(partner.zip)
    if zp:
        user_data['zp'] = [zp]

    if partner.country_id and partner.country_id.code:
        co = hash_country(partner.country_id.code)
        if co:
            user_data['country'] = [co]

    ext = hash_external_id(partner.id)
    if ext:
        user_data['external_id'] = [ext]

    dob = getattr(partner, 'birthdate', None) or getattr(partner, 'birthday', None)
    if dob:
        db = hash_dob(dob)
        if db:
            user_data['db'] = [db]

    gender = getattr(partner, 'gender', None)
    if gender:
        ge = hash_gender(str(gender))
        if ge:
            user_data['ge'] = [ge]
