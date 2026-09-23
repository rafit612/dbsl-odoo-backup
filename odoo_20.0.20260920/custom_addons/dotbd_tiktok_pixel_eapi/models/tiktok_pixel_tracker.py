# -*- coding: utf-8 -*-
"""
Server-side PageView Events API event — fired directly from the QWeb template.

Why server-side PageView:
  The JS relay (tiktok_pixel.js → /tiktok_pixel/event) drops events when the
  server is slow or when the browser blocks the fetch(). Firing the Events API
  call here, during template rendering, guarantees one EAPI event per page
  served — regardless of client-side JS outcome.

  The call is made in a background daemon thread so it does NOT add latency
  to the page response. send_tiktok_eapi() uses only requests + logging with
  no ORM access, so thread-safety is not a concern.

Deduplication:
  The UUID event_id is embedded as window._ttPageViewId in the template.
  The browser pixel calls ttq.page({}, {event_id: window._ttPageViewId}).
  TikTok deduplicates the browser + server pair automatically (48-hour window).
"""
import json
import logging
import threading
import uuid

from markupsafe import Markup
from odoo import api, models

from ..utils import (
    hash_email, hash_phone, hash_external_id,
    extract_ttclid_from_url,
    build_tiktok_event, send_tiktok_eapi,
)

_logger = logging.getLogger(__name__)

# Non-human / non-render request signals — skip EAPI PageView for these.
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
    'tiktok', 'bytedance',
)


def _is_non_human_request(httprequest):
    """
    Return True if this request should NOT count as a real PageView:
      - browser prefetch / prerender
      - bots / crawlers / monitoring tools
      - AJAX/XHR calls
    """
    h = httprequest.headers

    # Prefetch / prerender
    if h.get('Sec-Purpose', '').lower().startswith('prefetch'):
        return True
    if h.get('Purpose', '').lower() == 'prefetch':
        return True
    if h.get('X-Moz', '').lower() == 'prefetch':
        return True
    if h.get('X-Purpose', '').lower() == 'prefetch':
        return True

    # AJAX requests
    if h.get('X-Requested-With', '').lower() == 'xmlhttprequest':
        return True

    # Bot / crawler User-Agent
    ua = httprequest.environ.get('HTTP_USER_AGENT', '').lower()
    if not ua:
        return True
    for kw in _BOT_UA_KEYWORDS:
        if kw in ua:
            return True

    return False


class TikTokPixelTracker(models.AbstractModel):
    _name = 'tiktok.pixel.tracker'
    _description = 'TikTok Pixel Server-side Tracker'

    @api.model
    def get_page_content(self):
        """
        Return {content_id, content_type, content_name} for the current HTTP
        request — ONLY for pages that have meaningful content (product/course/
        event/job/blog detail pages). Return False for the homepage, listings,
        and generic CMS pages.

        Used by both browser PageView (via template-embedded config) and the
        server-side EAPI PageView (via event properties). When this returns
        False, BOTH sides skip the contents[] entirely — so they match exactly
        and TikTok deduplicates the pair on event_id alone (no spurious
        content_id mismatch).

        Content pages (return content):
          /shop/<slug>            → product detail
          /slides/<channel>       → course/channel detail
          /slides/<channel>/<...> → lesson / sub-page
          /event/<slug>           → event detail
          /jobs/<slug>            → job listing detail
          /blog/<post>/<slug>     → blog post

        Non-content pages (return False):
          /                       → homepage
          /shop, /slides, /event, /jobs, /blog (listing roots)
          /shop/category/<...>    → product category listing
          /event/category/<...>   → event category listing
          /event/tag/<...>        → event tag listing
          /contactus, /about-us, /web/login, etc. (generic CMS)
        """
        try:
            from odoo.http import request as http_req
            if not http_req or not http_req.httprequest:
                return False
            path = http_req.httprequest.path or '/'

            # Strip listing roots and homepage outright
            no_content = {
                '/', '/shop', '/shop/',
                '/slides', '/slides/',
                '/event', '/event/',
                '/jobs', '/jobs/',
                '/blog', '/blog/',
            }
            if path in no_content:
                return False

            # Funnel pages — these are flow stages, not content detail pages.
            # InitiateCheckout / AddPaymentInfo / Purchase events carry the
            # real cart contents; PageView here should NOT have a content_id.
            funnel_prefixes = (
                '/shop/cart', '/shop/checkout', '/shop/address',
                '/shop/payment', '/shop/confirmation', '/shop/extra_info',
            )
            if any(path.startswith(p) for p in funnel_prefixes):
                return False

            # Must live under a known content prefix
            detail_prefixes = ('/shop/', '/slides/', '/event/', '/jobs/', '/blog/')
            if not any(path.startswith(p) for p in detail_prefixes):
                return False

            # Skip category / tag sub-listings
            if '/category/' in path or '/tag/' in path:
                return False

            segments = [s for s in path.split('/') if s]
            if len(segments) < 2:
                return False

            # /event/<slug>/register → strip the trailing /register so the
            # content_id is the event slug, not "register"
            if segments[0] == 'event' and segments[-1] in ('register', 'success', 'registration'):
                segments = segments[:-1]
            if len(segments) < 2:
                return False

            content_id = segments[-1].split('?')[0].split('#')[0][:128]
            if not content_id:
                return False

            # Look up the actual page title from Odoo DB for content_name.
            # This makes the server-side PageView content_name match what the
            # browser JS reads from the DOM h1, improving match quality.
            content_name = ''
            try:
                if segments[0] == 'slides':
                    # eLearning channel: /slides/<slug>-<id> or /slides/<slug>
                    channel = self.env['slide.channel'].sudo().search(
                        [('website_published', '=', True)], limit=50
                    ).filtered(lambda c: c.website_url and content_id in c.website_url)
                    if channel:
                        content_name = channel[0].name or ''
                elif segments[0] == 'event':
                    event = self.env['event.event'].sudo().search(
                        [('website_published', '=', True)], limit=50
                    ).filtered(lambda e: e.website_url and content_id in e.website_url)
                    if event:
                        content_name = event[0].name or ''
                elif segments[0] == 'shop':
                    prod = self.env['product.template'].sudo().search(
                        [('website_published', '=', True),
                         ('website_url', 'ilike', content_id)], limit=1
                    )
                    if prod:
                        content_name = prod.name or ''
            except Exception:
                pass

            return {
                'content_id': content_id,
                'content_type': 'product',
                'content_name': content_name,
            }
        except Exception:
            return False

    @api.model
    def get_pageview_event_id(self):
        """
        Called from QWeb template via t-set.

        Returns a UUID event_id string used by the browser pixel for deduplication.
        Fires Events API PageView in a background thread — no latency added to page render.

        Per-request caching: if the template renders multiple times in one HTTP
        request, return the SAME event_id and fire EAPI only ONCE.

        Skips EAPI (but still returns a UUID) for bots, prefetch, and AJAX.
        """
        # Per-request cache: reuse event_id across multiple template renders
        try:
            from odoo.http import request as http_req
            if http_req is not None:
                cached = getattr(http_req, '_tt_pageview_event_id', None)
                if cached:
                    return cached
        except Exception:
            pass

        event_id = str(uuid.uuid4())

        # Stash immediately so any subsequent render in this request reuses it
        try:
            from odoo.http import request as http_req
            if http_req is not None:
                http_req._tt_pageview_event_id = event_id
        except Exception:
            pass

        # Skip EAPI for non-human requests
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
                pixel_id, access_token, test_code = website.sudo()._get_pixel_eapi_config()
        except Exception:
            pass

        if not pixel_id or not access_token:
            ICP = self.env['ir.config_parameter'].sudo()
            if ICP.get_str('dotbd_tiktok_pixel_eapi.tiktok_tracking', False) != 'True':
                return event_id
            pixel_id = ICP.get_str('dotbd_tiktok_pixel_eapi.pixel_id', False)
            access_token = ICP.get_str('dotbd_tiktok_pixel_eapi.access_token', False)
            test_code = ICP.get_str('dotbd_tiktok_pixel_eapi.test_event_code', False) or None

        if not pixel_id or not access_token:
            return event_id

        # Collect HTTP signals — must happen in the request thread before spawning
        user_data = {}
        page_url = ''
        page_referrer = ''
        try:
            from odoo.http import request as http_req
            if http_req and http_req.httprequest:
                r = http_req.httprequest
                user_data['ip'] = r.remote_addr
                user_data['user_agent'] = r.environ.get('HTTP_USER_AGENT', '')
                ttp = r.cookies.get('_ttp')
                if ttp:
                    user_data['ttp'] = ttp
                ttclid = r.cookies.get('ttclid') or extract_ttclid_from_url(r.url)
                if ttclid:
                    user_data['ttclid'] = ttclid
                page_url = r.url or ''
                page_referrer = r.referrer or ''
        except Exception:
            pass

        # Hashed PII from logged-in partner
        try:
            env_user = self.env.user
            if env_user and not env_user._is_public():
                from ..controllers.main import _populate_partner_pii
                _populate_partner_pii(user_data, env_user.partner_id)
        except Exception:
            pass

        # Build contents from the URL so browser PageView (via template) and
        # server PageView (here) ship the SAME content_id when applicable —
        # OR both omit it on generic pages so they match exactly.
        page_content = self.get_page_content()
        properties = None
        if page_content:
            properties = {'contents': [page_content]}

        event = build_tiktok_event(
            event_name='PageView',
            event_id=event_id,
            page_url=page_url,
            page_referrer=page_referrer,
            user_data=user_data,
            properties=properties,
        )

        # Fire in background thread — send_tiktok_eapi uses only requests+logging, no ORM
        threading.Thread(
            target=send_tiktok_eapi,
            args=(pixel_id, access_token, test_code, [event]),
            daemon=True,
        ).start()

        return event_id

    @api.model
    def get_purchase_data_json(self, order):
        """
        Return a Markup-wrapped JSON string for window._ttPurchaseData.

        Called from the purchase confirmation QWeb template so that the browser
        pixel fires ttq.track('Purchase', ...) with full contents[] and content_ids[].
        Using json.dumps ensures product names with quotes/special chars are safe.
        Markup tells t-out not to HTML-escape the already-encoded JSON.
        """
        contents = []
        for line in order.order_line.filtered(
            lambda l: l.product_id and not getattr(l, 'is_delivery', False)
        ):
            prod = line.product_id
            pid = prod.default_code or prod.barcode or str(prod.id)
            price = float(
                line.price_reduce_taxexcl
                if hasattr(line, 'price_reduce_taxexcl')
                else line.price_unit
            )
            contents.append({
                'content_id': str(pid),
                'content_type': 'product',
                'content_name': prod.name or '',
                'price': price,
                'quantity': int(line.product_uom_qty),
            })

        data = {
            'event_id': 'purchase_{}'.format(order.id),
            'currency': order.currency_id.name,
            'value': float(order.amount_total),
            'order_id': str(order.id),
            'contents': contents,
        }
        return Markup(json.dumps(data))

    @api.model
    def get_user_identity_data(self):
        """
        Called from QWeb template to get hashed PII for ttq.identify().

        Returns a dict with SHA-256 hashed values for logged-in users.
        Returns empty strings for anonymous/public users.

        ttq.identify() field names:
          email        — hashed email
          phone_number — hashed phone in E.164 format  (note: 'phone_number' not 'phone')
          external_id  — hashed Odoo partner.id
        """
        result = {'email': '', 'phone_number': '', 'external_id': ''}
        try:
            env_user = self.env.user
            if not env_user or env_user._is_public():
                return result
            partner = env_user.partner_id
            em = hash_email(partner.email)
            if em:
                result['email'] = em
            ph = hash_phone(partner.phone or getattr(partner, 'mobile', None))
            if ph:
                result['phone_number'] = ph
            ext = hash_external_id(partner.id)
            if ext:
                result['external_id'] = ext
        except Exception:
            pass
        return result

    @api.model
    def get_test_event_code(self):
        """
        Called from QWeb template to get the test_event_code for ttq.load().

        Returns the test code string for the current website, or '' if not set.
        Avoids tuple indexing in QWeb (which can cause template compilation issues).
        """
        try:
            from odoo.http import request as http_req
            website = getattr(http_req, 'website', None) if http_req else None
            if website:
                _, _, test_code = website.sudo()._get_pixel_eapi_config()
                return test_code or ''
        except Exception:
            pass
        try:
            ICP = self.env['ir.config_parameter'].sudo()
            return ICP.get_str('dotbd_tiktok_pixel_eapi.test_event_code', False) or ''
        except Exception:
            pass
        return ''

