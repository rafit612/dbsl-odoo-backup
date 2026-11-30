# -*- coding: utf-8 -*-
"""WooCommerce webhook receiver.

Public route: no Odoo session, no CSRF token (WooCommerce cannot obtain
one), so every trust decision is made explicitly in this method rather than
inherited from the framework. See doc/features/08_webhooks.md for the full
contract this implements.
"""
import base64
import hashlib
import hmac
import json
import logging
from datetime import timedelta

from odoo import fields, http
from odoo.http import request

_logger = logging.getLogger(__name__)

# WooCommerce's own REST API caps a payload well under this; a delivery this
# large is not a real product/order/customer webhook.
MAX_PAYLOAD_BYTES = 1024 * 1024

# Simple per-backend rate limit: more deliveries than this in the last
# minute get a 429 rather than being queued (and, eventually, retried)
# forever. Generous on purpose — a real burst (e.g. a big sale) must not be
# mistaken for abuse.
MAX_DELIVERIES_PER_MINUTE = 120



class EcommerceWooWebhookController(http.Controller):

    @http.route('/dotbd_ecommerce/woo/<int:backend_id>/webhook', type='http',
                auth='public', methods=['POST'], csrf=False, save_session=False)
    def woo_webhook(self, backend_id, **kwargs):
        backend = request.env['dotbd.ecommerce.backend'].sudo().browse(backend_id)
        if not backend.exists() or not backend.active or backend.platform != 'woocommerce':
            # Same 404 whether the id is wrong or just inactive — never hint
            # which backend ids are real to an unauthenticated caller.
            return self._error(404, 'UNKNOWN_BACKEND', 'Unknown shop.')

        body = request.httprequest.get_data()
        if len(body) > MAX_PAYLOAD_BYTES:
            return self._error(413, 'PAYLOAD_TOO_LARGE', 'Payload too large.')

        # WooCommerce's own activation ping (class-wc-webhook.php,
        # deliver_ping()): form-encoded "webhook_id=<id>", no signature at
        # all. Recognised by form-encoding + the field name, independent of
        # signature presence, so it's handled before any signature check.
        webhook_id = request.httprequest.form.get('webhook_id')
        if webhook_id is not None and not request.httprequest.headers.get('X-WC-Webhook-Signature'):
            return request.make_json_response({'ping': True})

        secret = backend.webhook_secret
        signature = request.httprequest.headers.get('X-WC-Webhook-Signature')
        if not secret or not signature:
            return self._error(401, 'INVALID_SIGNATURE', 'Missing signature.')
        expected = base64.b64encode(
            hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
        if not hmac.compare_digest(expected, signature):
            return self._error(401, 'INVALID_SIGNATURE', 'Signature mismatch.')

        queue_model = request.env['dotbd.ecommerce.queue.line'].sudo()
        one_minute_ago = fields.Datetime.now() - timedelta(minutes=1)
        recent = queue_model.search_count([
            ('backend_id', '=', backend.id), ('create_date', '>=', one_minute_ago),
        ])
        if recent >= MAX_DELIVERIES_PER_MINUTE:
            return self._error(429, 'RATE_LIMITED', 'Too many deliveries; try again shortly.')

        try:
            payload = json.loads(body.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return self._error(422, 'INVALID_PAYLOAD', 'Body is not valid JSON.')
        if not isinstance(payload, dict) or payload.get('id') is None:
            return self._error(422, 'INVALID_PAYLOAD', 'Missing "id".')

        topic = request.httprequest.headers.get('X-WC-Webhook-Topic', '')
        resource = backend._woo_topic_resource(topic.split('.')[0])
        if not resource:
            return self._error(422, 'INVALID_PAYLOAD', 'Unrecognised topic "%s".' % topic)

        external_id = payload['id']
        date_modified = payload.get('date_modified_gmt') or payload.get('date_created_gmt') or ''
        idempotency_key = '%s:%s:%s' % (topic, external_id, date_modified)
        queue_model.enqueue(
            backend, topic, resource, external_id, idempotency_key, payload=payload)
        return request.make_json_response({'queued': True})

    @staticmethod
    def _error(status, code, message):
        _logger.info('WooCommerce webhook rejected: %s %s', code, message)
        return request.make_json_response(
            {'error': {'code': code, 'message': message}}, status=status)


class EcommerceProductImageController(http.Controller):
    """Serves a product image to the shop, which downloads it when Odoo
    sends `images: [{src: <this URL>}]`. Public (the shop has no Odoo
    session) but signed: the token covers the shop, the product and the
    image's checksum, so a URL only works for that exact image, and stops
    working as soon as the image changes."""

    @http.route('/dotbd_ecommerce/image/<int:backend_id>/<int:template_id>/<string:filename>',
                type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def product_image(self, backend_id, template_id, filename, **kwargs):
        backend = request.env['dotbd.ecommerce.backend'].sudo().browse(backend_id)
        template = request.env['product.template'].sudo().with_context(active_test=False).browse(template_id)
        if not backend.exists() or not template.exists() or not template.image_1920:
            return request.not_found()
        checksum = backend._image_checksum(template)
        token = filename.rsplit('.', 1)[0]
        if not hmac.compare_digest(token, backend._woo_image_token(template.id, checksum)):
            return request.not_found()
        data = backend._binary_bytes(template.image_1920)
        from odoo.tools.mimetypes import guess_mimetype  # noqa: PLC0415
        return request.make_response(data, headers=[
            ('Content-Type', guess_mimetype(data)), ('Content-Length', str(len(data))),
            ('Cache-Control', 'public, max-age=86400')])
