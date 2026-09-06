---
name: odoo-integrations
description: Use when building Odoo 17 controllers, API endpoints, XML-RPC/JSON-RPC interfaces, webhook receivers, payment gateway connectors, shipping integrations, or any code connecting Odoo to external systems
---

# Odoo Integrations

Build reliable connections between Odoo 17 and external systems. Covers controllers, webhooks, API calls, payment gateways, shipping connectors, and scheduled sync jobs.

**Announce at start:** "Using the odoo-integrations skill to guide external system integration."

## When to Use

```dot
digraph when {
    "Odoo talking to external system?" [shape=diamond];
    "External system calling Odoo?" [shape=diamond];
    "Scheduled sync/polling?" [shape=diamond];
    "Use this skill" [shape=box];
    "Use odoo-module-builder" [shape=box];

    "Odoo talking to external system?" -> "Use this skill" [label="yes"];
    "Odoo talking to external system?" -> "External system calling Odoo?" [label="no"];
    "External system calling Odoo?" -> "Use this skill" [label="yes"];
    "External system calling Odoo?" -> "Scheduled sync/polling?" [label="no"];
    "Scheduled sync/polling?" -> "Use this skill" [label="yes"];
    "Scheduled sync/polling?" -> "Use odoo-module-builder" [label="no"];
}
```

- Building HTTP controllers for external consumption
- Receiving webhooks from payment gateways, eCommerce platforms, or shipping APIs
- Making API calls to external services from Odoo
- Connecting via XML-RPC or JSON-RPC
- Implementing payment providers or shipping carriers
- Setting up scheduled sync jobs (`ir.cron`)
- Mapping data between Odoo and external formats

## Odoo Controllers

### HTTP Controller

```python
import json
import logging
from odoo import http
from odoo.http import request, Response

_logger = logging.getLogger(__name__)

class MyController(http.Controller):

    @http.route('/api/v1/orders', type='http', auth='user',
                methods=['GET'], csrf=True)
    def get_orders(self, **kwargs):
        """Internal API — requires logged-in Odoo user."""
        orders = request.env['sale.order'].search([
            ('state', '=', 'sale')
        ], limit=50)
        data = [{
            'id': o.id,
            'name': o.name,
            'total': o.amount_total,
        } for o in orders]
        return Response(
            json.dumps({'orders': data}),
            content_type='application/json',
            status=200,
        )

    @http.route('/api/v1/webhook', type='json', auth='none',
                methods=['POST'], csrf=False)
    def receive_webhook(self, **kwargs):
        """External webhook — no session, no CSRF."""
        data = request.jsonrequest
        _logger.debug("Webhook received: %s", data)
        # Process...
        return {'status': 'ok'}
```

### Auth Modes

| Mode | Session | CSRF | Use Case |
|------|---------|------|----------|
| `auth='user'` | Required (internal user) | Yes | Internal APIs, admin endpoints |
| `auth='public'` | Optional (logged-in or portal) | Yes | Customer-facing pages, portal APIs |
| `auth='none'` | None | No | External webhooks, machine-to-machine |

**Security rules:**
- `auth='none'` bypasses ALL session/CSRF checks. Always validate incoming data independently (API keys, signatures, IP allowlists).
- `auth='public'` still loads a user context (public user if not logged in). Suitable for portal.
- Use `csrf=False` ONLY with `auth='none'`. Never disable CSRF for user-facing endpoints.

### JSON vs HTTP Controllers

| Aspect | `type='json'` | `type='http'` |
|--------|---------------|---------------|
| Request body | Auto-parsed as JSON via `request.jsonrequest` | Raw params via `request.params` or `**kwargs` |
| Response | Return dict (auto-serialized) | Return `Response` object |
| Content-Type | Must be `application/json` | Any |
| Use for | API endpoints, webhooks | Pages, file downloads, form submissions |

## External API Calls

### Making Requests from Odoo

```python
import requests
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

class ExternalSync(models.Model):
    _name = 'module.external_sync'
    _description = 'External System Sync'

    def _get_api_config(self):
        """Get API configuration from environment or config."""
        ICP = self.env['ir.config_parameter'].sudo()
        base_url = ICP.get_param('module.api_base_url', '')
        # API keys from env vars — NOT from ir.config_parameter
        api_key = self.env['ir.config_parameter'].sudo().get_param(
            'module.api_key_ref', ''
        )
        if not base_url:
            raise UserError(_("API base URL not configured."))
        return base_url, api_key

    def _make_request(self, method, endpoint, data=None):
        """Centralized HTTP request with timeout and error handling."""
        base_url, api_key = self._get_api_config()
        url = f"{base_url}/{endpoint}"
        headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
        }

        _logger.debug("API %s %s", method, url)

        try:
            response = requests.request(
                method, url,
                json=data,
                headers=headers,
                timeout=30,  # ALWAYS set timeout
            )
            response.raise_for_status()
            _logger.debug("API response %s: %s", response.status_code, url)
            return response.json()

        except requests.Timeout:
            _logger.error("API timeout: %s %s", method, url)
            raise UserError(_("External service timed out. Please try again."))
        except requests.ConnectionError:
            _logger.error("API connection error: %s %s", method, url)
            raise UserError(_("Cannot reach external service."))
        except requests.HTTPError as e:
            _logger.error("API HTTP error %s: %s %s", e.response.status_code, method, url)
            raise UserError(_("External service error: %s") % e.response.status_code)
        except ValueError:
            _logger.error("API invalid JSON response: %s %s", method, url)
            raise UserError(_("Invalid response from external service."))
```

## XML-RPC / JSON-RPC (External Systems Calling Odoo)

### XML-RPC Client Example (Python)

```python
import xmlrpc.client

url = 'http://localhost:8069'
db = 'tapme'
username = 'admin'
password = 'admin_password'

# Authenticate
common = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/common')
uid = common.authenticate(db, username, password, {})

# Execute operations
models = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/object')

# Search + Read
partner_ids = models.execute_kw(db, uid, password,
    'res.partner', 'search_read',
    [[('is_company', '=', True)]],
    {'fields': ['name', 'email'], 'limit': 10}
)

# Create
new_id = models.execute_kw(db, uid, password,
    'res.partner', 'create',
    [{'name': 'New Partner', 'email': 'new@example.com'}]
)

# Write
models.execute_kw(db, uid, password,
    'res.partner', 'write',
    [[new_id], {'phone': '+966500000000'}]
)
```

## Webhook Receivers

### Pattern: Secure Webhook Endpoint

```python
import hashlib
import hmac
import json
import logging
from odoo import http
from odoo.http import request, Response

_logger = logging.getLogger(__name__)

class WebhookController(http.Controller):

    def _verify_signature(self, payload, signature, secret):
        """Verify webhook signature (HMAC-SHA256)."""
        expected = hmac.new(
            secret.encode(),
            payload,
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    @http.route('/webhook/payment', type='http', auth='none',
                methods=['POST'], csrf=False)
    def payment_webhook(self, **kwargs):
        """Receive payment gateway webhook."""
        # 1. Get raw payload for signature verification
        payload = request.httprequest.get_data()
        signature = request.httprequest.headers.get('X-Signature', '')

        # 2. Verify signature
        ICP = request.env['ir.config_parameter'].sudo()
        secret = ICP.get_param('module.webhook_secret', '')

        if not self._verify_signature(payload, signature, secret):
            _logger.warning("Invalid webhook signature")
            return Response('Unauthorized', status=401)

        # 3. Parse and validate data
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            _logger.error("Invalid webhook JSON payload")
            return Response('Bad Request', status=400)

        # 4. Idempotency check
        event_id = data.get('event_id')
        if not event_id:
            return Response('Missing event_id', status=400)

        existing = request.env['module.webhook_log'].sudo().search([
            ('event_id', '=', event_id)
        ], limit=1)
        if existing:
            _logger.info("Duplicate webhook event: %s", event_id)
            return Response('OK', status=200)

        # 5. Log and process
        request.env['module.webhook_log'].sudo().create({
            'event_id': event_id,
            'payload': json.dumps(data),
            'status': 'pending',
        })

        # 6. Process asynchronously (or inline if fast)
        try:
            self._process_payment_event(data)
        except Exception:
            _logger.exception("Webhook processing failed: %s", event_id)
            # Still return 200 — retry via cron, not webhook re-delivery
            return Response('OK', status=200)

        return Response('OK', status=200)
```

### Idempotency Pattern

Always store processed event IDs to handle duplicate deliveries:

```python
class WebhookLog(models.Model):
    _name = 'module.webhook_log'
    _description = 'Webhook Event Log'

    event_id = fields.Char(required=True, index=True)
    payload = fields.Text()
    status = fields.Selection([
        ('pending', 'Pending'),
        ('processed', 'Processed'),
        ('failed', 'Failed'),
    ], default='pending')
    error_message = fields.Text()
    attempts = fields.Integer(default=0)
```

## Scheduled Actions (`ir.cron`)

### XML Definition

```xml
<record id="ir_cron_sync_external" model="ir.cron">
    <field name="name">Module: Sync External Data</field>
    <field name="model_id" ref="model_module_external_sync"/>
    <field name="code">model._cron_sync()</field>
    <field name="interval_type">hours</field>
    <field name="interval_number">1</field>
    <field name="numbercall">-1</field>  <!-- -1 = infinite -->
    <field name="doall" eval="False"/>   <!-- skip missed runs -->
    <field name="active" eval="True"/>
</record>
```

### Cron Method Pattern

```python
class ExternalSync(models.Model):
    _name = 'module.external_sync'
    _description = 'External Sync'

    def _cron_sync(self):
        """Called by ir.cron. Processes pending webhook events."""
        _logger.info("Starting external sync cron")
        pending = self.env['module.webhook_log'].search([
            ('status', '=', 'pending'),
            ('attempts', '<', 3),
        ], limit=100)

        for event in pending:
            try:
                self._process_event(event)
                event.write({'status': 'processed'})
            except Exception as e:
                _logger.exception("Sync failed for event %s", event.event_id)
                event.write({
                    'status': 'failed' if event.attempts >= 2 else 'pending',
                    'attempts': event.attempts + 1,
                    'error_message': str(e),
                })
            # Commit after each to avoid losing progress on failure
            self.env.cr.commit()

        _logger.info("Sync cron completed: %d events processed", len(pending))
```

### Cron Fields Reference

| Field | Type | Description |
|-------|------|-------------|
| `interval_number` | Integer | How many intervals between runs |
| `interval_type` | Selection | `minutes`, `hours`, `days`, `weeks`, `months` |
| `numbercall` | Integer | Runs remaining. `-1` = infinite |
| `doall` | Boolean | `True` = run missed executions. `False` = skip to next |
| `priority` | Integer | Lower = runs first (default 5) |

## Data Mapping

### Transformer Pattern

```python
class DataMapper:
    """Map between external format and Odoo records."""

    @staticmethod
    def external_to_odoo(external_data):
        """Transform external API data to Odoo vals dict."""
        return {
            'name': external_data.get('title', ''),
            'email': external_data.get('contact_email', ''),
            'phone': external_data.get('phone_number', ''),
            'ref': str(external_data.get('external_id', '')),
        }

    @staticmethod
    def odoo_to_external(record):
        """Transform Odoo record to external API format."""
        return {
            'title': record.name,
            'contact_email': record.email or '',
            'phone_number': record.phone or '',
            'odoo_id': record.id,
        }
```

## Payment Gateway Integration

### Payment Provider Model

```python
class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('custom_gateway', 'Custom Gateway')],
        ondelete={'custom_gateway': 'set default'},
    )
    custom_api_key = fields.Char(
        string='API Key',
        groups='base.group_system',
    )

    def _get_supported_currencies(self):
        if self.code == 'custom_gateway':
            return self.env['res.currency'].search([
                ('name', 'in', ['SAR', 'USD']),
            ])
        return super()._get_supported_currencies()
```

### Payment Transaction

```python
class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        """Return values for the payment form."""
        if self.provider_code != 'custom_gateway':
            return super()._get_specific_rendering_values(processing_values)
        return {
            'api_url': 'https://gateway.example.com/pay',
            'merchant_id': self.provider_id.custom_api_key,
            'amount': processing_values['amount'],
            'currency': processing_values['currency'].name,
            'reference': self.reference,
            'return_url': processing_values['return_url'],
        }

    def _get_tx_from_notification_data(self, provider_code, data):
        """Find transaction from gateway callback data."""
        if provider_code != 'custom_gateway':
            return super()._get_tx_from_notification_data(provider_code, data)
        reference = data.get('reference')
        tx = self.search([
            ('reference', '=', reference),
            ('provider_code', '=', 'custom_gateway'),
        ])
        tx.ensure_one()
        return tx

    def _process_notification_data(self, data):
        """Update transaction status from gateway callback."""
        if self.provider_code != 'custom_gateway':
            return super()._process_notification_data(data)
        status = data.get('status')
        if status == 'success':
            self._set_done()
        elif status == 'pending':
            self._set_pending()
        else:
            self._set_error(_("Payment failed: %s") % data.get('message', ''))
```

## Shipping Connector

### Delivery Carrier

```python
class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    delivery_type = fields.Selection(
        selection_add=[('custom_shipping', 'Custom Shipping')],
    )
    custom_shipping_api_key = fields.Char(
        string='API Key',
        groups='base.group_system',
    )

    def custom_shipping_rate_shipment(self, order):
        """Calculate shipping rate."""
        try:
            rate = self._custom_shipping_get_rate(order)
            return {
                'success': True,
                'price': rate,
                'error_message': False,
                'warning_message': False,
            }
        except Exception as e:
            return {
                'success': False,
                'price': 0.0,
                'error_message': str(e),
                'warning_message': False,
            }

    def custom_shipping_send_shipping(self, pickings):
        """Send shipping request, return tracking numbers."""
        results = []
        for picking in pickings:
            tracking = self._custom_shipping_create_shipment(picking)
            results.append({
                'exact_price': tracking['price'],
                'tracking_number': tracking['tracking_number'],
            })
        return results
```

## Enforced Rules

1. **No hardcoded secrets** — Use environment variables or `odoo.conf` for API keys and tokens. `ir.config_parameter` stores plaintext in the database — use it only for non-sensitive config (base URLs, feature flags).
2. **Always set timeouts** — Every `requests` call must have `timeout=30` (or appropriate value). No timeout = potential thread hang.
3. **Validate webhook data** — Always verify signatures, check required fields, sanitize input. `auth='none'` means zero built-in protection.
4. **Specific exception handling** — Catch `requests.Timeout`, `requests.ConnectionError`, `requests.HTTPError` separately. Never bare `except:`.
5. **Log everything** — DEBUG for all external calls, ERROR for failures. Include URL and method. Never log secrets.
6. **Idempotency** — Store processed event IDs. Webhooks will be delivered multiple times. Handle duplicates gracefully.
7. **Docker credentials** — Use `.env` files or Docker secrets. Never inline secrets in `docker-compose.yml`.

## Red Flags

- `requests.get(url)` without `timeout` parameter
- API key hardcoded as a string literal
- `auth='none'` endpoint without signature verification or API key check
- Bare `except:` or `except Exception:` swallowing errors silently
- Webhook endpoint without idempotency check
- `ir.config_parameter` storing actual API secrets
- Missing `_logger` calls around external requests
- `csrf=False` on `auth='user'` or `auth='public'` endpoints
