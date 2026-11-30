# -*- coding: utf-8 -*-
"""The webhook controller: signature verification, the ping payload,
dedup on delivery, and error responses — a real HTTP round trip against
the test server (HttpCase), not a mocked request.
"""
import base64
import hashlib
import hmac
import json

from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWooWebhookController(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Webhook Test Shop',
            'platform': 'woocommerce',
            'location': 'http://localhost:8090',
            'webhook_secret': 'test-secret-value',
        })
        cls.url = '/dotbd_ecommerce/woo/%s/webhook' % cls.backend.id

    def _signed_post(self, body_dict, topic='order.updated', secret='test-secret-value'):
        body = json.dumps(body_dict).encode('utf-8')
        signature = base64.b64encode(
            hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
        return self.url_open(self.url, data=body, method='POST', headers={
            'Content-Type': 'application/json',
            'X-WC-Webhook-Topic': topic,
            'X-WC-Webhook-Signature': signature,
        })

    def test_valid_signature_is_queued(self):
        response = self._signed_post({'id': 4001, 'date_modified_gmt': '2026-01-01T00:00:00'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content), {'queued': True})
        line = self.env['dotbd.ecommerce.queue.line'].search([
            ('backend_id', '=', self.backend.id), ('resource_id', '=', '4001'),
        ])
        self.assertEqual(len(line), 1)
        self.assertEqual(line.resource, 'order')

    def test_same_delivery_twice_still_one_queue_line(self):
        body_dict = {'id': 4002, 'date_modified_gmt': '2026-01-01T00:00:00'}
        first = self._signed_post(body_dict)
        second = self._signed_post(body_dict)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(self.env['dotbd.ecommerce.queue.line'].search_count([
            ('backend_id', '=', self.backend.id), ('resource_id', '=', '4002'),
        ]), 1)

    def test_wrong_signature_is_rejected(self):
        response = self._signed_post(
            {'id': 4003, 'date_modified_gmt': '2026-01-01T00:00:00'}, secret='wrong-secret')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(json.loads(response.content)['error']['code'], 'INVALID_SIGNATURE')
        self.assertFalse(self.env['dotbd.ecommerce.queue.line'].search([
            ('backend_id', '=', self.backend.id), ('resource_id', '=', '4003'),
        ]))

    def test_missing_signature_is_rejected(self):
        body = json.dumps({'id': 4004}).encode('utf-8')
        response = self.url_open(self.url, data=body, method='POST',
                                  headers={'Content-Type': 'application/json',
                                           'X-WC-Webhook-Topic': 'order.updated'})
        self.assertEqual(response.status_code, 401)

    def test_unknown_backend_is_404(self):
        response = self.url_open('/dotbd_ecommerce/woo/999999/webhook',
                                  data=b'{}', method='POST')
        self.assertEqual(response.status_code, 404)

    def test_activation_ping_is_accepted_without_a_signature(self):
        """WooCommerce's own deliver_ping() (class-wc-webhook.php): a
        form-encoded body "webhook_id=<id>", no signature header at all."""
        response = self.url_open(self.url, data={'webhook_id': '123'}, method='POST')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content), {'ping': True})

    def test_invalid_json_body_is_422(self):
        signature = base64.b64encode(
            hmac.new(b'test-secret-value', b'not json', hashlib.sha256).digest()).decode()
        response = self.url_open(self.url, data=b'not json', method='POST', headers={
            'Content-Type': 'application/json',
            'X-WC-Webhook-Topic': 'order.updated',
            'X-WC-Webhook-Signature': signature,
        })
        self.assertEqual(response.status_code, 422)
        self.assertEqual(json.loads(response.content)['error']['code'], 'INVALID_PAYLOAD')

    def test_unrecognised_topic_is_422(self):
        response = self._signed_post(
            {'id': 4005, 'date_modified_gmt': '2026-01-01T00:00:00'}, topic='action.woocommerce_unknown')
        self.assertEqual(response.status_code, 422)
