# -*- coding: utf-8 -*-
"""Thin Shopify Admin REST API client.

Uses a custom-app access token (``shpat_...``) sent as X-Shopify-Access-Token,
which is what a private/custom app installed on a single store gets. Pagination
is cursor based: Shopify returns the next page in the ``Link`` header.
"""
import logging
import re

import requests

_logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 30
DEFAULT_API_VERSION = '2026-07'
PER_PAGE = 250

_LINK_NEXT_RE = re.compile(r'<([^>]+)>;\s*rel="next"')


class ShopifyError(Exception):
    """Raised for any non-2xx answer or transport failure."""


class ShopifyAPI:
    def __init__(self, shop_url, access_token,
                 api_version=DEFAULT_API_VERSION, timeout=DEFAULT_TIMEOUT):
        self.shop_url = (shop_url or '').rstrip('/')
        self.access_token = access_token
        self.api_version = api_version or DEFAULT_API_VERSION
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            'X-Shopify-Access-Token': access_token or '',
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        })

    def _endpoint(self, path):
        return '%s/admin/api/%s/%s' % (self.shop_url, self.api_version, path.lstrip('/'))

    def _request(self, method, url, params=None, payload=None):
        try:
            response = self.session.request(
                method, url, params=params, json=payload, timeout=self.timeout)
        except requests.RequestException as exc:
            raise ShopifyError('%s %s failed: %s' % (method, url, exc)) from exc

        if response.status_code == 429:
            raise ShopifyError(
                'Shopify rate limit hit (HTTP 429). Retry after %s s.'
                % response.headers.get('Retry-After', '?'))
        if response.status_code >= 400:
            raise ShopifyError(
                '%s %s -> HTTP %s: %s'
                % (method, url, response.status_code, response.text[:500]))

        if not response.content:
            return None, response
        try:
            return response.json(), response
        except ValueError as exc:
            raise ShopifyError(
                '%s %s returned non-JSON content: %s'
                % (method, url, response.text[:200])) from exc

    def get(self, path, params=None):
        data, _response = self._request('GET', self._endpoint(path), params=params)
        return data

    def post(self, path, payload):
        data, _response = self._request('POST', self._endpoint(path), payload=payload)
        return data

    def put(self, path, payload):
        data, _response = self._request('PUT', self._endpoint(path), payload=payload)
        return data

    def get_all(self, path, key, params=None, limit=None):
        """Follow Shopify's cursor pagination and return the ``key`` list."""
        params = dict(params or {})
        params.setdefault('limit', PER_PAGE)
        url = self._endpoint(path)
        records = []
        while url:
            data, response = self._request('GET', url, params=params)
            records.extend((data or {}).get(key, []))
            if limit and len(records) >= limit:
                return records[:limit]
            match = _LINK_NEXT_RE.search(response.headers.get('Link', '') or '')
            url = match.group(1) if match else None
            params = None  # the cursor URL already carries every parameter
        return records

    def ping(self):
        """Return the shop record, or raise."""
        data = self.get('shop.json')
        shop = (data or {}).get('shop', {})
        return {
            'name': shop.get('name'),
            'domain': shop.get('domain'),
            'currency': shop.get('currency'),
            'plan': shop.get('plan_display_name'),
            'timezone': shop.get('iana_timezone'),
        }
