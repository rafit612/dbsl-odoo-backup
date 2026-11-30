# -*- coding: utf-8 -*-
"""Shopify → Odoo endpoints.

* ``/dotbd_shopify/webhook/<store>``: every webhook delivery. Its
  ``X-Shopify-Hmac-Sha256`` header must be the base64 HMAC-SHA256 of the raw
  body with the app's client secret, or the delivery is refused (401). A valid
  one is only queued (answering fast, as Shopify expects); the job reads the
  record from Shopify again before acting, so the body is never trusted as
  data. ``X-Shopify-Webhook-Id`` makes a delivery repeated by Shopify collapse
  into the same queue line.
* ``/dotbd_shopify/oauth/start/<store>`` and ``/dotbd_shopify/oauth/callback``:
  the authorization-code install for stores outside the app's organization.
"""
import base64
import hashlib
import hmac
import json
import logging
import secrets
from urllib.parse import urlencode

from odoo import _, fields, http
from odoo.http import request

from ..tools.shopify_api import ShopifyError, exchange_oauth_code, gid

_logger = logging.getLogger(__name__)

OAUTH_SCOPES = ('write_products,write_inventory,read_locations,write_orders,write_order_edits,write_draft_orders,write_customers,'
                'write_fulfillments,write_assigned_fulfillment_orders,write_merchant_managed_fulfillment_orders,'
                'read_shipping,write_returns,read_markets,write_publications,read_discounts,write_translations,'
                'read_locales,write_companies,read_shopify_payments_payouts,read_shopify_payments_accounts')
# Webhook topic (header form) → queue resource.
RESOURCES = {
    'products/create': 'product', 'products/update': 'product', 'products/delete': 'product_delete',
    'customers/create': 'customer', 'customers/update': 'customer',
    'orders/create': 'order', 'orders/updated': 'order', 'orders/cancelled': 'order',
    'orders/paid': 'order', 'orders/fulfilled': 'order', 'orders/partially_fulfilled': 'order',
}
KIND = {'product': 'Product', 'product_delete': 'Product', 'customer': 'Customer', 'order': 'Order'}


def valid_hmac(secret, body, header):
    if not (secret and header):
        return False
    digest = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(digest, header)


class ShopifyController(http.Controller):

    @http.route('/dotbd_shopify/webhook/<int:store_id>', type='http', auth='none', methods=['POST'],
                csrf=False, save_session=False)
    def webhook(self, store_id, **kwargs):
        env = request.env(su=True)
        store = env['dotbd.shopify.store'].browse(store_id).exists()
        body = request.httprequest.get_data()
        headers = request.httprequest.headers
        if not store or not valid_hmac(store.client_secret, body, headers.get('X-Shopify-Hmac-Sha256')):
            _logger.warning('Shopify webhook for store %s refused: bad signature', store_id)
            return request.make_response('invalid signature', status=401)
        topic = (headers.get('X-Shopify-Topic') or '').lower()
        try:
            payload = json.loads(body or b'{}')
        except ValueError:
            payload = {}
        hook = env['dotbd.shopify.webhook'].search(
            [('store_id', '=', store.id), ('topic', '=', topic.upper().replace('/', '_'))], limit=1)
        if hook:
            hook.last_received = fields.Datetime.now()
        if topic == 'app/scopes_update':
            store._forget_token()          # the next call gets a token with the new scopes
            return request.make_response('ok')
        if topic == 'app/uninstalled':
            store.write({'state': 'error'})
            store.message_post(body=_('The app was uninstalled from Shopify: reconnect the store.'))
            return request.make_response('ok')
        resource = RESOURCES.get(topic)
        if not resource or (hook and hook.state == 'paused'):
            return request.make_response('ignored')
        record_gid = payload.get('admin_graphql_api_id') or (
            gid(KIND[resource], payload['id']) if payload.get('id') else None)
        if not record_gid:
            return request.make_response('ignored')
        key = headers.get('X-Shopify-Webhook-Id') or '%s:%s:%s' % (topic, record_gid, payload.get('updated_at'))
        env['dotbd.shopify.queue.line'].enqueue(store, topic, resource, record_gid, key, payload=payload)
        return request.make_response('ok')

    # ------------------------------------------------------------------ OAuth --
    @http.route('/dotbd_shopify/oauth/start/<int:store_id>', type='http', auth='user')
    def oauth_start(self, store_id, **kwargs):
        store = request.env['dotbd.shopify.store'].browse(store_id)
        store.check_access('write')
        store = store.sudo()
        state = secrets.token_urlsafe(24)
        store.oauth_state = state
        query = urlencode({'client_id': store.client_id, 'scope': OAUTH_SCOPES,
                           'redirect_uri': store._oauth_redirect_uri(), 'state': state})
        return request.redirect('https://%s/admin/oauth/authorize?%s' % (store.shop_domain, query), local=False)

    @http.route('/dotbd_shopify/oauth/callback', type='http', auth='user')
    def oauth_callback(self, **params):
        Store = request.env['dotbd.shopify.store'].sudo()
        store = Store.search([('oauth_state', '=', params.get('state') or '-'),
                              ('shop_domain', '=', params.get('shop'))], limit=1)
        if not store:
            return request.make_response(_('Unknown or expired install request.'), status=400)
        signed = '&'.join('%s=%s' % (k, v) for k, v in sorted(params.items()) if k not in ('hmac', 'signature'))
        expected = hmac.new(store.client_secret.encode(), signed.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, params.get('hmac') or ''):
            return request.make_response(_('Invalid Shopify signature.'), status=400)
        try:
            token, scope = exchange_oauth_code(store.shop_domain, store.client_id, store.client_secret,
                                               params.get('code'))
        except ShopifyError as exc:
            return request.make_response(str(exc), status=400)
        store.write({'access_token': token, 'granted_scopes': scope, 'oauth_state': False})
        store.with_company(store.company_id)._read_shop()
        store.message_post(body=_('Installed on Shopify (OAuth).'))
        return request.redirect('/odoo/action-dotbd_shopify_connector.action_shopify_store/%s' % store.id)
