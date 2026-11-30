# 08 · Real time — webhooks + queue

Module: `dotbd_wordpress_connector` (controller + queue from 01).

## F-08.1 Register webhooks from Odoo

**User sees:** **Register Webhooks** on a connected shop. The *Webhooks* page lists
topic, status (active / paused / disabled), last delivery and failures.

- Needs a public HTTPS base URL. Use backend field `webhook_base_url` (default
  `web.base.url`), because the WooCommerce server must reach Odoo. If it is
  `localhost` / `http://`, block the action with an inline error. The local dev shop
  runs on the same machine, so `http://localhost:8069` is allowed there.
- For each topic `POST webhooks {"name": "Odoo <db> order.updated", "topic": "order.updated",
  "delivery_url": ".../dotbd_ecommerce/woo/<backend_id>/webhook", "secret": <backend secret>, "status": "active"}`.
- Topics: `order.created`, `order.updated`, `order.deleted`, `product.created`,
  `product.updated`, `product.deleted`, `customer.created`, `customer.updated`.
- Stored in `dotbd.ecommerce.webhook` (backend, topic, woo id, status, failures) — idempotent: an existing
  topic → `PUT webhooks/<id>`.

## F-08.2 Endpoint contract

```python
@http.route('/dotbd_ecommerce/woo/<int:backend_id>/webhook',
            type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
```

Odoo 19 routes: `type='http'` or `type='jsonrpc'`. The older `type='json'` is not
used in 19 core. We need `http`, because the raw body must be verified before parsing.

| Step | Detail |
|---|---|
| 1 | `body = request.httprequest.get_data()` (raw bytes, not re-serialised JSON) |
| 2 | Backend `sudo().browse(backend_id).exists()`, active. Otherwise **404** (no hint whether the id exists) |
| 3 | Activation ping: WooCommerce first posts `webhook_id=<n>` form data without a signature → **200** |
| 4 | `expected = base64(hmac_sha256(secret, body))`; `hmac.compare_digest(expected, X-WC-Webhook-Signature)`. Otherwise **401** |
| 5 | Parse JSON; validate `id` and `date_modified_gmt` present. Otherwise **422** |
| 6 | Enqueue with key `f"{topic}:{id}:{date_modified_gmt}"` (unique constraint = dedupe) |
| 7 | **200** `request.make_json_response({"queued": true})` in < 1 s. Never process inline |

Error body is always `{"error": {"code": "...", "message": "..."}}`
(`INVALID_SIGNATURE`, `UNKNOWN_BACKEND`, `INVALID_PAYLOAD`). Nothing internal leaks.

Header facts (WooCommerce `includes/class-wc-webhook.php`, checked 2026-09-13):
`X-WC-Webhook-Source`, `-Topic`, `-Resource`, `-Event`, `-Signature`, `-ID`,
`-Delivery-ID`. The signature is `base64_encode(hash_hmac('sha256', payload, secret, true))`.
After **5** failed deliveries (`woocommerce_max_webhook_delivery_failures`),
WooCommerce sets the webhook to *disabled*.

## F-08.3 Health + fallback

- Cron (hourly): `GET webhooks` → update status/failures. If any are disabled,
  post an activity + dashboard alert with a **Re-enable** button (`PUT status=active`).
- Polling cron stays on (default every 30 min, `modified_after = last success − 5 min`).
  Anything the webhooks missed enters the same queue and dedupes on the same key.
- Webhook payload is a hint: the job re-reads `GET orders/<id>` before acting, so an
  out-of-order delivery cannot overwrite newer data.

## Security notes

- Rate limit: max N enqueues per backend per minute (config param). Excess → 429.
- Payload size cap (1 MB) before HMAC.
- `sudo()` is used only after the signature check, to create the queue line.

## Tests

`HttpCase` (`tagged('post_install', '-at_install')`):
- valid signature → 200 + one queue line; same body again → 200, still one line.
- wrong signature → 401, no line; unknown backend → 404.
- ping form body → 200.
- job re-reads the order: stale payload + newer API response → newer data used.

## Skills used

`api-and-interface-design` (contract first, one error format, idempotency key from
intent, untrusted input), `odoo-development` (http.route in 19, HttpCase),
`security-and-hardening` (HMAC compare_digest, public-route hardening).
