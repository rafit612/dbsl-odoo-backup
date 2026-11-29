# -*- coding: utf-8 -*-
"""Thin WooCommerce REST API v3 client.

Deliberately small: it only knows how to authenticate, page through a
collection and raise a readable error. All mapping lives in the models.

Auth follows WooCommerce's own rule (class-wc-rest-authentication.php:98):
  * HTTPS -> HTTP Basic with consumer key/secret.
  * HTTP  -> OAuth 1.0a one-legged signing. Woo ignores a plain key/secret in
             the query string on a non-TLS shop, so the request must be signed
             or it comes back 401 "Sorry, you cannot list resources".

The signature base string is built the way Woo rebuilds it: the shop's OWN home
URL plus the request path, so the client signs against `home_url` discovered
from /wp-json/ rather than whatever host it was pointed at. That keeps
http://127.0.0.1:8090 working against a shop whose home is
http://localhost:8090.
"""
import base64
import hashlib
import hmac
import logging
import time
import uuid
from urllib.parse import quote, unquote, urlparse

import requests

_logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 30
PER_PAGE = 100


class WooCommerceError(Exception):
    """Raised for any non-2xx answer or transport failure. ``status`` is the
    HTTP status when there was an answer (e.g. 404 for a deleted record)."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class WooCommerceUnavailable(WooCommerceError):
    """The shop could not be reached or is temporarily failing (connection
    refused, timeout, HTTP 5xx / 429 / 408). Worth waiting for and retrying,
    unlike a 4xx, which will fail the same way every time."""


RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}

# Sent on every request, so the shop can tell Odoo's own changes apart from a
# shop admin's (the DBSL Odoo Connector WordPress plugin logs them under
# "odoo-sync" and applies its "new products from Odoo" status setting).
SOURCE_HEADER = {'X-DBSL-Source': 'odoo'}
# Added to a product created by the automatic sync (not by a person pressing
# Export): the plugin then applies the shop's own Draft/Publish setting.
AUTO_HEADER = {'X-DBSL-Auto': '1'}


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
        self.session.headers.update(SOURCE_HEADER)
        self._home_url = None       # resolved lazily from /wp-json/
        self.signature_method = 'HMAC-SHA256'  # Woo accepts SHA1 or SHA256

    # ------------------------------------------------------------ internals --
    @property
    def is_secure(self):
        return self.base_url.lower().startswith('https://')

    def _endpoint(self, path):
        return '%s/wp-json/%s/%s' % (self.base_url, self.version, path.lstrip('/'))

    def _home_url_for_signing(self):
        """The base URL Woo itself will use when it rebuilds the signature.

        Woo signs `get_home_url(null, $request_path)`, i.e. the shop's
        configured home, not the host the request arrived on. Asking the
        unauthenticated REST index for `home` avoids a whole class of
        localhost/127.0.0.1 signature mismatches. Falls back to the configured
        URL when the index does not say.
        """
        if self._home_url is not None:
            return self._home_url
        self._home_url = self.base_url
        try:
            response = self.session.get(
                '%s/wp-json/' % self.base_url,
                timeout=self.timeout, verify=self.verify_ssl)
            home = (response.json() or {}).get('home')
            if home:
                self._home_url = home.rstrip('/')
        except (requests.RequestException, ValueError):
            pass  # keep the configured URL; a wrong guess only costs a 401
        return self._home_url

    @staticmethod
    def _rfc3986(value):
        return quote(str(value), safe='~')

    def _oauth_params(self, method, url, params):
        """One-legged OAuth 1.0a parameters, signed the way Woo verifies them.

        Mirrors WC_REST_Authentication::check_oauth_signature(): sort by key,
        normalise (decode then RFC-3986 encode) both key and value, join the
        `k=v` pairs with an encoded ampersand, and sign
        `METHOD&<encoded url>&<encoded query>` with `consumer_secret + "&"`.
        """
        oauth = {
            'oauth_consumer_key': self.consumer_key,
            'oauth_nonce': uuid.uuid4().hex,
            'oauth_signature_method': self.signature_method,
            'oauth_timestamp': str(int(time.time())),
        }
        signing_params = dict(params or {})
        signing_params.update(oauth)

        pairs = []
        for key in sorted(signing_params, key=str):
            value = signing_params[key]
            if value is None:
                value = ''
            pairs.append('%s=%s' % (
                self._rfc3986(unquote(str(key))),
                self._rfc3986(unquote(str(value))),
            ))
        query_string = '%26'.join(self._rfc3986(pair) for pair in pairs)
        base_string = '%s&%s&%s' % (
            method.upper(), self._rfc3986(url), query_string)

        algorithm = hashlib.sha256 if self.signature_method == 'HMAC-SHA256' else hashlib.sha1
        digest = hmac.new(
            ('%s&' % self.consumer_secret).encode('utf-8'),
            base_string.encode('utf-8'),
            algorithm,
        ).digest()
        oauth['oauth_signature'] = base64.b64encode(digest).decode('ascii')
        return oauth

    def _request(self, method, path, params=None, payload=None, headers=None):
        params = dict(params or {})
        kwargs = {'timeout': self.timeout, 'verify': self.verify_ssl}
        if headers:
            kwargs['headers'] = headers
        url = self._endpoint(path)

        if self.is_secure:
            kwargs['auth'] = (self.consumer_key, self.consumer_secret)
        else:
            # Sign against the shop's own home URL, with the path we are calling.
            signing_url = '%s%s' % (
                self._home_url_for_signing(), urlparse(url).path)
            params.update(self._oauth_params(method, signing_url, params))

        try:
            response = self.session.request(
                method, url, params=params, json=payload, **kwargs)
        except requests.RequestException as exc:
            raise WooCommerceUnavailable('%s %s failed: %s' % (method, url, exc)) from exc

        if response.status_code in RETRYABLE_STATUS:
            raise WooCommerceUnavailable(
                '%s %s -> HTTP %s: %s'
                % (method, url, response.status_code, response.text[:300]),
                status=response.status_code)
        if response.status_code >= 400:
            raise WooCommerceError(
                '%s %s -> HTTP %s: %s'
                % (method, url, response.status_code, response.text[:500]),
                status=response.status_code)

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

    def post(self, path, payload, headers=None):
        data, _response = self._request('POST', path, payload=payload, headers=headers)
        return data

    def put(self, path, payload, headers=None):
        data, _response = self._request('PUT', path, payload=payload, headers=headers)
        return data

    def delete(self, path, params=None):
        """WooCommerce's DELETE moves a product to the trash unless
        `force=true` is passed — recoverable from WordPress admin."""
        data, _response = self._request('DELETE', path, params=params)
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
