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

# Non-human / non-render request signals — skip CAPI PageView for these.
# Browser prefetch & bots cause inflated/duplicate PageViews otherwise.
_BOT_UA_KEYWORDS = (
    'bot', 'crawler', 'spider', 'curl/', 'wget/', 'python-requests',
    'http-client', 'go-http', 'okhttp', 'apache-httpclient',
    'facebookexternalhit', 'meta-externalagent', 'twitterbot',
    'linkedinbot', 'slackbot', 'discordbot', 'whatsapp', 'telegrambot',
    'googlebot', 'bingbot', 'yandexbot', 'duckduckbot', 'baiduspider',
    'mj12bot', 'ahrefsbot', 'semrushbot', 'dotbot', 'petalbot',
    'screamingfrog', 'lighthouse', 'pingdom', 'uptimerobot',
    'newrelic', 'datadog', 'gtmetrix', 'pagespeed',
    'headlesschrome', 'phantomjs', 'puppeteer', 'playwright',
)


def _is_non_human_request(httprequest):
    """
    Return True if this request should NOT count as a real PageView:
      - browser prefetch / prerender (user hasn't actually viewed the page)
      - bots / crawlers / monitoring tools
      - AJAX/XHR calls that re-render layout fragments
    """
    h = httprequest.headers

    # Prefetch / prerender — Chrome (Sec-Purpose), Firefox (X-Moz), Safari (Purpose/X-Purpose)
    if h.get('Sec-Purpose', '').lower().startswith('prefetch'):
        return True
    if h.get('Purpose', '').lower() == 'prefetch':
        return True
    if h.get('X-Moz', '').lower() == 'prefetch':
        return True
    if h.get('X-Purpose', '').lower() == 'prefetch':
        return True

    # AJAX requests shouldn't render full layout, but guard anyway
    if h.get('X-Requested-With', '').lower() == 'xmlhttprequest':
        return True

    # Bot / crawler User-Agent
    ua = httprequest.environ.get('HTTP_USER_AGENT', '').lower()
    if not ua:
        return True  # empty UA = almost certainly a script/bot
    for kw in _BOT_UA_KEYWORDS:
        if kw in ua:
            return True

    return False


class MetaPixelTracker(models.AbstractModel):
    _name = 'meta.pixel.tracker'
    _description = 'Meta Pixel Server-side Tracker'

    @api.model
    def get_pageview_event_id(self):
        """
        Called from QWeb template via t-set.

        Returns a UUID event_id string used by the browser pixel for deduplication.
        Fires CAPI PageView in a background thread — no latency added to page render.

        Per-request caching: if the template renders multiple times in one HTTP
        request (auth redirects, AJAX fragments, eLearning sub-renders), return
        the SAME event_id and fire CAPI only ONCE. This guarantees 1 page load =
        1 PageView event regardless of how many times website.layout renders.

        Skips CAPI (but still returns a UUID) when the request is a bot, prefetch,
        or AJAX call — those aren't real page views and would inflate event counts.
        """
        # Per-request cache: reuse event_id across multiple template renders
        # in the same HTTP request so we never fire duplicate PageView CAPI calls.
        try:
            from odoo.http import request as http_req
            if http_req is not None:
                cached = getattr(http_req, '_fb_pageview_event_id', None)
                if cached:
                    return cached
        except Exception:
            pass

        event_id = str(uuid.uuid4())

        # Stash event_id on the request immediately — even for non-human/skipped
        # requests — so any later template render in the same request reuses it.
        try:
            from odoo.http import request as http_req
            if http_req is not None:
                http_req._fb_pageview_event_id = event_id
        except Exception:
            pass

        # Skip CAPI for non-human requests (still return a UUID so the template
        # renders cleanly — the JS pixel won't execute in these contexts anyway).
        try:
            from odoo.http import request as http_req
            if http_req and http_req.httprequest and _is_non_human_request(http_req.httprequest):
                return event_id
        except Exception:
            pass

        # Resolve pixel config: website-specific → global fallback
        pixel_id, access_token, test_code = None, None, None
        try:
            from odoo.http import request as http_req
            website = getattr(http_req, 'website', None) if http_req else None
            if website:
                pixel_id, access_token, test_code = website.sudo()._get_pixel_capi_config()
        except Exception:
            pass

        if not pixel_id or not access_token:
            # Fallback to global config when website is unavailable
            ICP = self.env['ir.config_parameter'].sudo()
            if ICP.get_str('dotbd_meta_pixel_capi.meta_tracking', False) != 'True':
                return event_id
            pixel_id = ICP.get_str('dotbd_meta_pixel_capi.pixel_id', False)
            access_token = ICP.get_str('dotbd_meta_pixel_capi.access_token', False)
            test_code = ICP.get_str('dotbd_meta_pixel_capi.test_event_code', False) or None

        if not pixel_id or not access_token:
            return event_id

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
