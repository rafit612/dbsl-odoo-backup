# -*- coding: utf-8 -*-
"""
Server-side Purchase event via TikTok Events API.

Triggered after super()._post_process() confirms the linked sale order(s).
_post_process() is called by /payment/status/poll for every standard Odoo
payment flow (Stripe, SSLCommerz, bKash, aamarpay, ShurjoPay, etc.).

Deduplication with browser pixel:
  The Events API Purchase event uses a deterministic event_id = 'purchase_<order_id>'.
  tiktok_pixel.js fires ttq.track('Purchase', ..., {event_id: 'purchase_<orderId>'}),
  using the same pattern so TikTok deduplicates the two events automatically.

  Deduplication window per TikTok: 48 hours.
  Matching: same event name + same event_id + same pixel (event_source_id).
"""
import logging
from odoo import models
from ..utils import (
    hash_email, hash_phone, hash_external_id,
    extract_ttclid_from_url,
    build_tiktok_event, send_tiktok_eapi,
)

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _post_process(self):
        """Override: fire Events API Purchase after confirmed transactions."""
        res = super()._post_process()
        for tx in self.filtered(lambda t: t.state == 'done'):
            try:
                self._send_tt_purchase_eapi(tx)
            except Exception as exc:
                _logger.error(
                    'TikTok Pixel: failed to send Purchase EAPI for tx %s: %s',
                    tx.id, exc,
                )
        return res

    # ── private helpers ────────────────────────────────────────────────────────

    def _send_tt_purchase_eapi(self, tx):
        orders = getattr(tx, 'sale_order_ids', self.env['sale.order'])
        for order in orders:
            website = order.website_id or self.env['website'].sudo().search([], limit=1)
            if website:
                pixel_id, access_token, test_code = website._get_pixel_eapi_config()
            else:
                ICP = self.env['ir.config_parameter'].sudo()
                if ICP.get_str('dotbd_tiktok_pixel_eapi.tiktok_tracking', False) != 'True':
                    continue
                pixel_id = ICP.get_str('dotbd_tiktok_pixel_eapi.pixel_id', False)
                access_token = ICP.get_str('dotbd_tiktok_pixel_eapi.access_token', False)
                test_code = ICP.get_str('dotbd_tiktok_pixel_eapi.test_event_code', False) or None
            if not pixel_id or not access_token:
                continue
            self._send_order_tt_purchase(order, pixel_id, access_token, test_code)

    def _send_order_tt_purchase(self, order, pixel_id, access_token, test_code):
        """Build and dispatch an Events API Purchase event for one confirmed sale order."""
        user_data = self._tt_build_user_data_from_partner(order.partner_id)
        page_url, page_referrer = self._tt_populate_request_signals(user_data)
        if not page_url:
            base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', '')
            page_url = '{}/shop/confirmation'.format(base_url)

        properties = self._build_purchase_properties(order)

        event = build_tiktok_event(
            event_name='Purchase',
            # Deterministic ID — matches event_id used by tiktok_pixel.js
            event_id='purchase_{}'.format(order.id),
            page_url=page_url,
            page_referrer=page_referrer,
            user_data=user_data,
            properties=properties,
        )
        send_tiktok_eapi(pixel_id, access_token, test_code, [event])

    @staticmethod
    def _tt_populate_request_signals(user_data):
        """
        Add HTTP signals (IP, UA, ttp, ttclid) to user_data when called inside
        an active HTTP request. Returns (page_url, page_referrer).

        ip and user_agent are required for website Events API events;
        without them TikTok rates the event quality lower.
        """
        try:
            from odoo.http import request as http_req
            if not http_req or not http_req.httprequest:
                return '', ''
            r = http_req.httprequest
            if r.remote_addr:
                user_data['ip'] = r.remote_addr
            ua = r.environ.get('HTTP_USER_AGENT', '')
            if ua:
                user_data['user_agent'] = ua
            ttp = r.cookies.get('_ttp')
            if ttp:
                user_data['ttp'] = ttp
            ttclid = r.cookies.get('ttclid') or extract_ttclid_from_url(r.url)
            if ttclid:
                user_data['ttclid'] = ttclid
            return r.url or '', r.referrer or ''
        except Exception:
            return '', ''

    # ── user_data ──────────────────────────────────────────────────────────────

    @staticmethod
    def _tt_build_user_data_from_partner(partner) -> dict:
        """
        Collect hashed PII from an Odoo res.partner for the TikTok user object.

        TikTok only hashes: email, phone (E.164), external_id.
        Non-PII signals (ip, user_agent, ttp, ttclid) are added separately
        by _populate_request_signals().
        """
        user_data = {}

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

        return user_data

    # ── properties ────────────────────────────────────────────────────────────

    @staticmethod
    def _build_purchase_properties(order) -> dict:
        """
        Build the properties object for a Purchase event.

        contents[] spec:
          https://business-api.tiktok.com/portal/docs/parameters/v1.3

        content_id priority: internal_ref (default_code) > barcode > str(product.id)
        This should match how your TikTok Product Catalog identifies items.
        """
        contents = []
        content_ids = []

        for line in order.order_line.filtered(
            lambda l: l.product_id and not getattr(l, 'is_delivery', False)
        ):
            prod = line.product_id
            pid = prod.default_code or prod.barcode or str(prod.id)
            content_ids.append(str(pid))
            contents.append({
                'content_id': str(pid),
                'content_type': 'product',
                'content_name': prod.name,
                'content_category': prod.categ_id.name if prod.categ_id else '',
                'quantity': int(line.product_uom_qty),
                'price': (
                    line.price_reduce_taxexcl
                    if hasattr(line, 'price_reduce_taxexcl')
                    else line.price_unit
                ),
            })

        return {
            # Required for ROAS / value-based optimization
            'currency': order.currency_id.name,
            'value': float(order.amount_total),

            # Product data for catalog matching
            'content_type': 'product',
            'contents': contents,
            'content_ids': content_ids,

            # Order metadata
            'order_id': str(order.id),
            'num_items': len(contents),
        }
