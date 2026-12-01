# -*- coding: utf-8 -*-
"""Thin Shopify GraphQL Admin API client.

Deliberately small: it authenticates, runs a query, pages through a
connection and raises a readable error. All mapping lives in the models.

Authentication (checked against shopify.dev, 2026-12):

* **Client credentials** — an app made in the Dev Dashboard and installed on a
  store of the same organization exchanges its client id and secret for a
  token (``POST /admin/oauth/access_token``, ``grant_type=client_credentials``).
  The token lives 24 hours; ``token_getter`` hands back a cached one and the
  store asks for a new one shortly before it expires.
* **OAuth** — a merchant in another organization installs the app through
  the authorization-code flow (controllers/main.py); the resulting offline
  token is stored on the store and used as it is.

Rate limits: GraphQL calls cost points from a leaky bucket. Every answer
reports ``extensions.cost.throttleStatus``; when the bucket runs low the
client waits for it to refill, and a THROTTLED error is retried.
"""
import json
import logging
import time

import requests

_logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 40
DEFAULT_API_VERSION = '2026-10'
# The access the app needs: pasted into the Dev Dashboard's Scopes box, asked for by OAuth installs.
APP_SCOPES = ('write_products,write_inventory,read_locations,write_orders,write_order_edits,write_draft_orders,'
              'write_customers,write_fulfillments,write_assigned_fulfillment_orders,'
              'write_merchant_managed_fulfillment_orders,read_shipping,write_returns,read_markets,write_publications,'
              'read_discounts,write_translations,read_locales,write_companies,read_shopify_payments_payouts,'
              'read_shopify_payments_accounts')
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
PAGE_SIZE = 100


class ShopifyError(Exception):
    """Any failed call. ``status`` is the HTTP status when there was one,
    ``errors`` the GraphQL / user errors as Shopify returned them."""

    def __init__(self, message, status=None, errors=None):
        super().__init__(message)
        self.status = status
        self.errors = errors or []


class ShopifyUnavailable(ShopifyError):
    """The store could not be reached, or is throttling / failing for now
    (timeout, 5xx, 429, THROTTLED). Worth retrying later, unlike a 4xx or a
    validation error, which fails the same way every time."""


def request_token(shop_domain, client_id, client_secret, timeout=DEFAULT_TIMEOUT):
    """Client-credentials grant → ``(access_token, expires_in, scope)``."""
    try:
        response = requests.post(
            'https://%s/admin/oauth/access_token' % shop_domain,
            data={'grant_type': 'client_credentials', 'client_id': client_id,
                  'client_secret': client_secret},
            timeout=timeout)
    except requests.RequestException as exc:
        raise ShopifyUnavailable('Cannot reach %s: %s' % (shop_domain, exc)) from exc
    if response.status_code in RETRYABLE_STATUS:
        raise ShopifyUnavailable('Token request: HTTP %s' % response.status_code, response.status_code)
    if response.status_code != 200:
        raise ShopifyError('Token request refused (HTTP %s): %s' % (
            response.status_code, response.text[:300]), response.status_code)
    data = response.json()
    return data['access_token'], int(data.get('expires_in') or 0), data.get('scope') or ''


def exchange_oauth_code(shop_domain, client_id, client_secret, code, timeout=DEFAULT_TIMEOUT):
    """OAuth authorization-code grant → ``(access_token, scope)``."""
    try:
        response = requests.post(
            'https://%s/admin/oauth/access_token' % shop_domain,
            json={'client_id': client_id, 'client_secret': client_secret, 'code': code},
            timeout=timeout)
    except requests.RequestException as exc:
        raise ShopifyUnavailable('Cannot reach %s: %s' % (shop_domain, exc)) from exc
    if response.status_code != 200:
        raise ShopifyError('OAuth code exchange refused (HTTP %s): %s' % (
            response.status_code, response.text[:300]), response.status_code)
    data = response.json()
    return data['access_token'], data.get('scope') or ''


class ShopifyAPI:
    def __init__(self, shop_domain, token_getter, api_version=DEFAULT_API_VERSION,
                 timeout=DEFAULT_TIMEOUT):
        self.shop_domain = shop_domain
        self.token_getter = token_getter
        self.api_version = api_version or DEFAULT_API_VERSION
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({'Content-Type': 'application/json', 'X-DBSL-Source': 'odoo'})
        self.last_cost = None

    @property
    def endpoint(self):
        return 'https://%s/admin/api/%s/graphql.json' % (self.shop_domain, self.api_version)

    # ---------------------------------------------------------------- calls --
    def query(self, query, variables=None, retries=3):
        """Run one GraphQL operation and return its ``data``. Top-level
        errors raise; a THROTTLED error or a retryable HTTP status is retried
        ``retries`` times after waiting for the bucket."""
        for attempt in range(retries + 1):
            try:
                return self._query_once(query, variables)
            except ShopifyUnavailable as exc:
                if attempt >= retries:
                    raise
                wait = 2 ** attempt
                _logger.info('Shopify %s busy (%s), retrying in %ss', self.shop_domain, exc, wait)
                time.sleep(wait)

    def _query_once(self, query, variables):
        try:
            response = self.session.post(
                self.endpoint, data=json.dumps({'query': query, 'variables': variables or {}}),
                headers={'X-Shopify-Access-Token': self.token_getter()}, timeout=self.timeout)
        except requests.RequestException as exc:
            raise ShopifyUnavailable('Cannot reach %s: %s' % (self.shop_domain, exc)) from exc
        if response.status_code in RETRYABLE_STATUS:
            raise ShopifyUnavailable('HTTP %s from %s' % (response.status_code, self.shop_domain),
                                     response.status_code)
        if response.status_code == 401:
            raise ShopifyError('Shopify refused the access token (401): reconnect the store.', 401)
        if response.status_code != 200:
            raise ShopifyError('HTTP %s from %s: %s' % (
                response.status_code, self.shop_domain, response.text[:300]), response.status_code)
        payload = response.json()
        self._respect_throttle(payload.get('extensions'))
        errors = payload.get('errors') or []
        if errors:
            codes = {(e.get('extensions') or {}).get('code') for e in errors}
            message = '; '.join(e.get('message', '') for e in errors)[:500]
            if 'THROTTLED' in codes:
                raise ShopifyUnavailable('Throttled: %s' % message, errors=errors)
            raise ShopifyError(message, errors=errors)
        return payload.get('data') or {}

    def _respect_throttle(self, extensions):
        cost = (extensions or {}).get('cost') or {}
        self.last_cost = cost
        status = cost.get('throttleStatus') or {}
        available = status.get('currentlyAvailable')
        restore = status.get('restoreRate') or 50
        requested = cost.get('requestedQueryCost') or 0
        if available is not None and available < max(requested, 100):
            time.sleep(min(10, (max(requested, 100) - available) / restore))

    def mutate(self, mutation, variables, result_key):
        """Run a mutation and raise on its ``userErrors``. Returns the
        payload under ``result_key``."""
        data = self.query(mutation, variables)
        result = data.get(result_key) or {}
        # Most mutations name them userErrors, some <name>UserErrors
        # (orderCancelUserErrors, …).
        user_errors = [e for key, value in result.items()
                       if key == 'userErrors' or key.endswith('UserErrors') for e in value or []]
        if user_errors:
            raise ShopifyError('; '.join(
                '%s%s' % ('.'.join(map(str, e.get('field') or [])) + ': ' if e.get('field') else '',
                          e.get('message')) for e in user_errors)[:800], errors=user_errors)
        return result

    def paginate(self, query, connection_path, variables=None, page_size=PAGE_SIZE, limit=None):
        """Yield every node of a connection. The query takes ``$first`` and
        ``$after`` and selects ``pageInfo { hasNextPage endCursor }`` and
        ``nodes`` on the connection found at ``connection_path`` (a list of
        keys, e.g. ['products'])."""
        variables = dict(variables or {}, first=page_size, after=None)
        count = 0
        while True:
            try:
                data = self.query(query, variables)
            except ShopifyError as exc:
                # A page too expensive for one query (max cost 1000): ask for
                # fewer records per page and go on from the same cursor.
                if 'max cost' in str(exc) and variables['first'] > 1:
                    variables['first'] = max(1, variables['first'] // 2)
                    _logger.info('Shopify %s: page too costly, now %s per page', self.shop_domain,
                                 variables['first'])
                    continue
                raise
            connection = data
            for key in connection_path:
                connection = (connection or {}).get(key) or {}
            # Most connections have `nodes`; a few only `edges { node }`
            # (customerSegmentMembers).
            nodes = connection.get('nodes')
            if nodes is None:
                nodes = [edge['node'] for edge in connection.get('edges') or []]
            for node in nodes:
                yield node
                count += 1
                if limit and count >= limit:
                    return
            page = connection.get('pageInfo') or {}
            if not page.get('hasNextPage'):
                return
            variables['after'] = page.get('endCursor')


def gid_id(gid):
    """'gid://shopify/Product/123' → '123' (a legacy id is returned as is)."""
    return str(gid).rsplit('/', 1)[-1].split('?')[0] if gid else ''


def gid(kind, legacy_id):
    return 'gid://shopify/%s/%s' % (kind, legacy_id)
