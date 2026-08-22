# -*- coding: utf-8 -*-
"""Thin WooCommerce REST API v3 client.

Deliberately small: it only knows how to authenticate, page through a
collection and raise a readable error. All mapping lives in the models.

Auth follows WooCommerce's own rule:
  * HTTPS  -> HTTP Basic with consumer key/secret
  * HTTP   -> key/secret as query parameters (Basic auth headers are stripped
              by many local servers, and Woo documents the query fallback for
              non-TLS shops). Only ever use this against localhost.
"""
import logging
from urllib.parse import urljoin

import requests

_logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 30
PER_PAGE = 100


class WooCommerceError(Exception):
    """Raised for any non-2xx answer or transport failure."""


class WooCommerceAPI:
    def __init__(self, base_url, consumer_key, consumer_secret,
                 version='wc/v3', timeout=DEFAULT_TIMEOUT, verify_ssl=True):
        self.base_url = (base_url or '').rstrip('/')
        self.consumer_key = consumer_key
        self.consumer_secret = consumer_secret
        self.version = version
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self.session = requests.Session()

    # ------------------------------------------------------------ internals --
    @property
    def is_secure(self):
        return self.base_url.lower().startswith('https://')

    def _endpoint(self, path):
        return '%s/wp-json/%s/%s' % (self.base_url, self.version, path.lstrip('/'))

    def _request(self, method, path, params=None, payload=None):
        params = dict(params or {})
        kwargs = {'timeout': self.timeout, 'verify': self.verify_ssl}

        if self.is_secure:
            kwargs['auth'] = (self.consumer_key, self.consumer_secret)
        else:
            params['consumer_key'] = self.consumer_key
            params['consumer_secret'] = self.consumer_secret

        url = self._endpoint(path)
        try:
            response = self.session.request(
                method, url, params=params, json=payload, **kwargs)
        except requests.RequestException as exc:
            raise WooCommerceError('%s %s failed: %s' % (method, url, exc)) from exc

        if response.status_code >= 400:
            raise WooCommerceError(
                '%s %s -> HTTP %s: %s'
                % (method, url, response.status_code, response.text[:500]))

        if not response.content:
            return None, response
        try:
            return response.json(), response
        except ValueError as exc:
            raise WooCommerceError(
                '%s %s returned non-JSON content (is the shop URL right?): %s'
                % (method, url, response.text[:200])) from exc

    # ------------------------------------------------------------- public ----
    def get(self, path, params=None):
        data, _response = self._request('GET', path, params=params)
        return data

    def post(self, path, payload):
        data, _response = self._request('POST', path, payload=payload)
        return data

    def put(self, path, payload):
        data, _response = self._request('PUT', path, payload=payload)
        return data

    def get_all(self, path, params=None, limit=None):
        """Page through a collection, honouring Woo's X-WP-TotalPages header."""
        params = dict(params or {})
        params.setdefault('per_page', PER_PAGE)
        page = 1
        records = []
        while True:
            params['page'] = page
            data, response = self._request('GET', path, params=params)
            if not data:
                break
            records.extend(data)
            if limit and len(records) >= limit:
                return records[:limit]
            total_pages = int(response.headers.get('X-WP-TotalPages') or 1)
            if page >= total_pages:
                break
            page += 1
        return records

    def ping(self):
        """Return a short human-readable description of the shop, or raise."""
        data = self.get('')  # the wc/v3 index lists the namespace + routes
        namespace = (data or {}).get('namespace', self.version)
        # system_status needs read permission on the whole shop — a good
        # end-to-end check that the key really is read_write.
        try:
            status = self.get('system_status')
            env = (status or {}).get('environment', {})
            settings = (status or {}).get('settings', {})
            return {
                'namespace': namespace,
                'wc_version': env.get('version'),
                'wp_version': env.get('wp_version'),
                'currency': settings.get('currency'),
                'home_url': env.get('home_url'),
            }
        except WooCommerceError:
            return {'namespace': namespace}
