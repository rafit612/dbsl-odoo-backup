#!/usr/bin/env python3
"""Offline stand-in for the Shopify Admin REST API.

Serves the few routes the Odoo connector uses, from fixtures.json, so the
Shopify mapping code can be developed without a development store:

    GET /admin/api/<version>/shop.json
    GET /admin/api/<version>/products.json
    GET /admin/api/<version>/customers.json
    GET /admin/api/<version>/orders.json

Requests must carry `X-Shopify-Access-Token: shpat_mock_token` (override with
--token). Collections honour ?limit= and emit a Link: rel="next" header, so the
client's cursor pagination is exercised for real.

    python3 shopify/mock_server.py [--port 8095] [--token shpat_mock_token]
"""
import argparse
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, 'fixtures.json')

ROUTE_RE = re.compile(r'^/admin/api/(?P<version>[\d\-]+|unstable)/(?P<resource>[a-z_]+)\.json$')
COLLECTIONS = {'products': 'products', 'customers': 'customers', 'orders': 'orders'}


class ShopifyMockHandler(BaseHTTPRequestHandler):
    server_version = 'ShopifyMock/1.0'
    token = 'shpat_mock_token'
    fixtures = {}

    def log_message(self, fmt, *args):
        print('[shopify-mock] %s - %s' % (self.address_string(), fmt % args))

    def _send_json(self, payload, status=200, headers=None):
        body = json.dumps(payload).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 - BaseHTTPRequestHandler API
        parsed = urlparse(self.path)
        match = ROUTE_RE.match(parsed.path)
        if not match:
            return self._send_json({'errors': 'Not Found'}, 404)

        if self.headers.get('X-Shopify-Access-Token') != self.token:
            return self._send_json(
                {'errors': '[API] Invalid API key or access token '
                           '(unrecognized login or wrong password)'}, 401)

        resource = match.group('resource')
        if resource == 'shop':
            return self._send_json({'shop': self.fixtures.get('shop', {})})

        key = COLLECTIONS.get(resource)
        if not key:
            return self._send_json({'errors': 'Not Found'}, 404)

        records = list(self.fixtures.get(key, []))
        query = parse_qs(parsed.query)
        limit = int((query.get('limit') or ['250'])[0])
        offset = int((query.get('page_info') or ['0'])[0])

        page = records[offset:offset + limit]
        headers = {}
        if offset + limit < len(records):
            next_url = 'http://%s/admin/api/%s/%s.json?limit=%s&page_info=%s' % (
                self.headers.get('Host'), match.group('version'),
                resource, limit, offset + limit)
            headers['Link'] = '<%s>; rel="next"' % next_url
        self._send_json({key: page}, headers=headers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8095)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--token', default='shpat_mock_token')
    parser.add_argument('--fixtures', default=FIXTURES)
    args = parser.parse_args()

    with open(args.fixtures, encoding='utf-8') as handle:
        ShopifyMockHandler.fixtures = json.load(handle)
    ShopifyMockHandler.token = args.token

    server = ThreadingHTTPServer((args.host, args.port), ShopifyMockHandler)
    print('Shopify mock Admin API on http://%s:%s' % (args.host, args.port))
    print('  token:    %s' % args.token)
    print('  fixtures: %s' % args.fixtures)
    print('  try:      curl -H "X-Shopify-Access-Token: %s" '
          'http://%s:%s/admin/api/2026-07/shop.json'
          % (args.token, args.host, args.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nstopped.')
        server.server_close()


if __name__ == '__main__':
    main()
