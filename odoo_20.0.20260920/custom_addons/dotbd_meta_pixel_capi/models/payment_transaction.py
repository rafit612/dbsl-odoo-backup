# -*- coding: utf-8 -*-
"""
Server-side Purchase event via Facebook Conversions API.

Triggered after super()._post_process() confirms the linked sale order(s).
_post_process() is called by /payment/status/poll for every standard Odoo
payment flow (Stripe, SSLCommerz, bKash, aamarpay, ShurjoPay, etc.).
The _cron_post_process scheduled action handles any missed transactions.

Deduplication with browser pixel:
  The CAPI Purchase event uses a deterministic event_id = 'purchase_<order_id>'.
  meta_pixel.js fires fbq('Purchase', ..., {eventID: 'purchase_<orderId>'}),
  using the same pattern so Facebook deduplicates the two events automatically.

  Deduplication window per Facebook: 48 hours.
  Matching criteria: same event_name + same event_id + same pixel.
"""
import logging
from odoo import models
from ..utils import (
    hash_email, hash_phone, hash_fn, hash_ln, hash_city, hash_state,
    hash_zip, hash_country, hash_gender, hash_dob, hash_external_id,
    build_capi_event, send_fb_capi,
    build_fbc_from_fbclid, extract_fbclid_from_url,
)

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _post_process(self):
        """Override: fire CAPI Purchase after confirmed transactions."""
        res = super()._post_process()
        for tx in self.filtered(lambda t: t.state == 'done'):
            try:
                self._send_fb_purchase_capi(tx)
            except Exception as exc:
                _logger.error(
                    'Meta Pixel: failed to send Purchase CAPI for tx %s: %s',
                    tx.id, exc,
                )
        return res

    # ── private helpers ────────────────────────────────────────────────────────

    def _send_fb_purchase_capi(self, tx):
        # sale_order_ids is added by addons/sale/models/payment_transaction.py
        orders = getattr(tx, 'sale_order_ids', self.env['sale.order'])
        for order in orders:
            # Use website-specific pixel config; fall back to global config
            website = order.website_id or self.env['website'].sudo().search([], limit=1)
            if website:
                pixel_id, access_token, test_code = website._get_pixel_capi_config()
            else:
                ICP = self.env['ir.config_parameter'].sudo()
                if ICP.get_str('dotbd_meta_pixel_capi.meta_tracking', False) != 'True':
                    continue
                pixel_id = ICP.get_str('dotbd_meta_pixel_capi.pixel_id', False)
                access_token = ICP.get_str('dotbd_meta_pixel_capi.access_token', False)
                test_code = ICP.get_str('dotbd_meta_pixel_capi.test_event_code', False) or None
            if not pixel_id or not access_token:
                continue
            self._send_order_purchase(order, pixel_id, access_token, test_code)

    def _send_order_purchase(self, order, pixel_id, access_token, test_code):
        """Build and dispatch a CAPI Purchase event for one confirmed sale order."""
        user_data = self._build_user_data_from_partner(order.partner_id)
        # client_user_agent is REQUIRED for website events per CAPI spec; also
        # add client_ip_address, fbp, fbc when the call happens in a request context.
        source_url = self._populate_request_signals(user_data)
        if not source_url:
            base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', '')
            source_url = '{}/shop/confirmation'.format(base_url)
        custom_data = self._build_purchase_custom_data(order)

        event = build_capi_event(
            event_name='Purchase',
            # Deterministic ID — matches the eventID used by meta_pixel.js in the browser
            # so Facebook deduplicates the pixel + CAPI pair automatically.
            event_id='purchase_{}'.format(order.id),
            event_source_url=source_url,
            user_data=user_data,
            custom_data=custom_data,
        )
        send_fb_capi(pixel_id, access_token, test_code, [event])

    @staticmethod
    def _populate_request_signals(user_data):
        """
        Add HTTP signals (IP, UA, fbp, fbc) to user_data when called inside an
        active HTTP request. Returns the request URL or '' when no request context.

        client_user_agent is REQUIRED for website CAPI events; without it Facebook
        rates the event as poor quality.
        """
        try:
            from odoo.http import request as http_req
            if not http_req or not http_req.httprequest:
                return ''
            r = http_req.httprequest
            ip = r.remote_addr
            if ip:
                user_data['client_ip_address'] = ip
            ua = r.environ.get('HTTP_USER_AGENT', '')
            if ua:
                user_data['client_user_agent'] = ua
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
            return r.url or ''
        except Exception:
            return ''

    # ── user_data ──────────────────────────────────────────────────────────────

    @staticmethod
    def _build_user_data_from_partner(partner) -> dict:
        """
        Collect all available hashed PII from an Odoo res.partner.

        Fields: em, ph, fn, ln, ct, st, zp, country, external_id, db, ge
        Non-PII signals (IP, UA, fbp, fbc) are only available in the HTTP
        request context and are handled by the controller, not here.

        Customer Information Parameters spec:
          https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/customer-information-parameters
        """
        user_data = {}

        # ── email ─────────────────────────────────────────────────────────────
        em = hash_email(partner.email)
        if em:
            user_data['em'] = [em]

        # ── phone(s) ──────────────────────────────────────────────────────────
        # Use both phone and mobile (if the mobile field exists on this partner model)
        raw_phones = list({p for p in [
            partner.phone,
            getattr(partner, 'mobile', None),
        ] if p})
        ph_hashed = [h for h in (hash_phone(p) for p in raw_phones) if h]
        if ph_hashed:
            user_data['ph'] = ph_hashed

        # ── name ──────────────────────────────────────────────────────────────
        if partner.name:
            parts = partner.name.strip().split(' ', 1)
            fn = hash_fn(parts[0])
            if fn:
                user_data['fn'] = [fn]
            if len(parts) > 1 and parts[1].strip():
                ln = hash_ln(parts[1])
                if ln:
                    user_data['ln'] = [ln]

        # ── address ───────────────────────────────────────────────────────────
        ct = hash_city(partner.city)
        if ct:
            user_data['ct'] = [ct]

        if partner.state_id:
            st = hash_state(
                state_code=partner.state_id.code,
                state_name=partner.state_id.name,
            )
            if st:
                user_data['st'] = [st]

        zp = hash_zip(partner.zip)
        if zp:
            user_data['zp'] = [zp]

        if partner.country_id and partner.country_id.code:
            co = hash_country(partner.country_id.code)
            if co:
                user_data['country'] = [co]

        # ── stable customer identifier ────────────────────────────────────────
        # external_id: hash of partner.id — consistent across all events for this customer
        ext = hash_external_id(partner.id)
        if ext:
            user_data['external_id'] = [ext]

        # ── optional fields (added by HR / custom modules) ────────────────────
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

        return user_data

    # ── custom_data ────────────────────────────────────────────────────────────

    @staticmethod
    def _build_purchase_custom_data(order) -> dict:
        """
        Build the custom_data object for a Purchase event.

        Content object spec:
          https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/custom-data

        content_ids / contents follow the product catalog ID convention:
          priority: internal_ref (default_code) > barcode > str(product.id)
        """
        contents = []
        content_ids = []

        for line in order.order_line.filtered(
            lambda l: l.product_id and not getattr(l, 'is_delivery', False)
        ):
            prod = line.product_id
            # Match the ID your Meta Product Catalog uses (default_code = SKU/internal ref)
            pid = prod.default_code or prod.barcode or str(prod.id)
            content_ids.append(str(pid))
            contents.append({
                'id': str(pid),
                'quantity': int(line.product_uom_qty),
                # price_reduce_taxexcl = unit price after line discount, excl. tax
                'item_price': line.price_reduce_taxexcl
                    if hasattr(line, 'price_reduce_taxexcl')
                    else line.price_unit,
                'delivery_category': 'home_delivery',  # default for ecommerce
            })

        return {
            # Required for Purchase
            'currency': order.currency_id.name,   # ISO 4217 e.g. "USD" (already uppercase)
            'value': order.amount_total,            # total paid, incl. tax + shipping

            # Product data
            'contents': contents,
            'content_ids': content_ids,
            'content_type': 'product',             # 'product' for variants, 'product_group' for templates

            # Order metadata
            'order_id': str(order.id),
            'num_items': len(contents),

            # Tax and shipping for richer event data
            'predicted_ltv': None,                 # intentionally omitted (no LTV model)
        }
