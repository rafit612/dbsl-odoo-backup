# -*- coding: utf-8 -*-
"""One record per online shop, plus the sync entry points."""
import base64
import logging
import secrets
from datetime import datetime, timezone

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare

from ..tools.shopify_api import DEFAULT_API_VERSION, ShopifyAPI, ShopifyError
from ..tools.woocommerce_api import WooCommerceAPI, WooCommerceError

_logger = logging.getLogger(__name__)

# A downloaded product image over this size is skipped rather than stored.
MAX_IMAGE_BYTES = 5 * 1024 * 1024

# Topics registered by action_register_webhooks(). Deletion topics are left
# out deliberately: a delete on the shop side is better handled by the
# archive-on-missing logic a future sync would add, not by this connector
# silently deleting/cancelling an Odoo record because a webhook fired.
WOO_WEBHOOK_TOPICS = [
    'order.created', 'order.updated',
    'product.created', 'product.updated',
    'customer.created', 'customer.updated',
]

# WooCommerce order status -> what the sale order should look like in Odoo.
WOO_ORDER_STATE = {
    'pending': 'draft',
    'on-hold': 'draft',
    'processing': 'sale',
    'completed': 'sale',
    'cancelled': 'cancel',
    'refunded': 'cancel',
    'failed': 'cancel',
    'checkout-draft': 'draft',
}


class EcommerceBackend(models.Model):
    _name = 'dotbd.ecommerce.backend'
    _description = 'E-commerce Backend'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'sequence, name'

    name = fields.Char(required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    platform = fields.Selection([
        ('woocommerce', 'WooCommerce'),
        ('shopify', 'Shopify'),
    ], required=True, default='woocommerce', tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company)

    # ---- connection ---------------------------------------------------------
    location = fields.Char(
        string='Shop URL', required=True, tracking=True,
        help="Root URL of the shop, without a trailing slash.\n"
             "WooCommerce: http://localhost:8090\n"
             "Shopify:     https://your-store.myshopify.com")
    # Manager-only: group_ecommerce_user is documented as view-only ("See the
    # shops... "), group_ecommerce_manager as the one that "configures
    # credentials and runs syncs" — these fields had no groups= yet, meaning
    # a user-role member could read the plaintext key/secret/token via RPC
    # despite the form's password="True" masking it visually.
    woo_consumer_key = fields.Char(
        string='Consumer Key', copy=False,
        groups='dotbd_ecommerce_connector.group_ecommerce_manager')
    woo_consumer_secret = fields.Char(
        string='Consumer Secret', copy=False,
        groups='dotbd_ecommerce_connector.group_ecommerce_manager')
    shopify_access_token = fields.Char(
        string='Admin API Access Token', copy=False,
        groups='dotbd_ecommerce_connector.group_ecommerce_manager')
    shopify_api_version = fields.Char(
        string='Admin API Version', default=DEFAULT_API_VERSION)
    timeout = fields.Integer(string='Timeout (s)', default=30)
    verify_ssl = fields.Boolean(
        string='Verify TLS Certificate', default=True,
        help="Uncheck only for a local shop with a self-signed certificate.")

    state = fields.Selection([
        ('draft', 'Not tested'),
        ('connected', 'Connected'),
        ('error', 'Connection failed'),
    ], default='draft', readonly=True, copy=False, tracking=True)
    last_test_message = fields.Text(readonly=True, copy=False)

    # ---- what to sync -------------------------------------------------------
    sync_products = fields.Boolean(string='Sync Products', default=True)
    sync_customers = fields.Boolean(string='Sync Customers', default=True)
    sync_orders = fields.Boolean(string='Sync Orders', default=True)
    import_from_date = fields.Datetime(
        string='Import Records Modified After',
        help="Leave empty to import everything on the first run. It is filled "
             "in automatically after each successful sync.")
    product_categ_id = fields.Many2one(
        'product.category', string='Product Category',
        default=lambda self: self.env.ref('product.product_category_all',
                                          raise_if_not_found=False),
        help="Category given to products created by the import.")
    team_id = fields.Many2one('crm.team', string='Sales Team')
    pricelist_id = fields.Many2one(
        'product.pricelist', string='Pricelist',
        help="Pricelist used for imported orders. sale.order.currency_id is "
             "computed from the pricelist, so this is what makes an imported "
             "order carry the shop's currency instead of the company's. Leave "
             "empty to let the connector pick a pricelist matching the shop "
             "currency automatically.")
    shipping_product_id = fields.Many2one(
        'product.product', string='Shipping Product',
        default=lambda self: self.env.ref(
            'dotbd_ecommerce_connector.product_ecommerce_shipping',
            raise_if_not_found=False),
        help="Order line created for each WooCommerce shipping line uses this "
             "product, at the shipping amount reported by the shop. Left "
             "empty, shipping lines are dropped and logged as a warning "
             "instead of silently under-totalling the order.")
    fee_product_id = fields.Many2one(
        'product.product', string='Fee / Discount Product',
        default=lambda self: self.env.ref(
            'dotbd_ecommerce_connector.product_ecommerce_fee',
            raise_if_not_found=False),
        help="Order line created for each WooCommerce fee line uses this "
             "product. A negative fee (e.g. a manual discount) becomes a "
             "line with a negative amount on the same product.")

    # ---- webhooks -------------------------------------------------------
    webhook_base_url = fields.Char(
        string='Webhook Base URL',
        # Odoo 20 replaced get_param/set_param with typed getters.
        default=lambda self: self.env['ir.config_parameter'].sudo().get_str('web.base.url'),
        help="Must be an address WooCommerce itself can reach over the "
             "network — not this Odoo's own idea of localhost. A local "
             "shop reaching this same machine over http:// is fine; a "
             "production shop needs a real https:// URL.")
    webhook_secret = fields.Char(
        string='Webhook Secret', copy=False,
        groups='dotbd_ecommerce_connector.group_ecommerce_manager',
        help="Generated automatically the first time webhooks are "
             "registered. Used to verify X-WC-Webhook-Signature.")
    webhook_ids = fields.One2many('dotbd.ecommerce.webhook', 'backend_id', string='Webhooks')
    webhook_count = fields.Integer(compute='_compute_webhook_count')

    # ---- statistics ---------------------------------------------------------
    binding_count = fields.Integer(compute='_compute_counts')
    log_count = fields.Integer(compute='_compute_counts')
    last_sync_date = fields.Datetime(readonly=True, copy=False)

    # Odoo 19 no longer supports `_sql_constraints` (silently ignored, not
    # enforced) — see models/ecommerce_binding.py for the same fix and why.
    _name_company_uniq = models.Constraint(
        'unique(name, company_id)',
        'A backend with this name already exists for this company.',
    )

    # ------------------------------------------------------------- computes --
    def _compute_counts(self):
        binding_data = self.env['dotbd.ecommerce.binding']._read_group(
            [('backend_id', 'in', self.ids)], groupby=['backend_id'],
            aggregates=['__count'])
        log_data = self.env['dotbd.ecommerce.log']._read_group(
            [('backend_id', 'in', self.ids)], groupby=['backend_id'],
            aggregates=['__count'])
        bindings = {backend.id: count for backend, count in binding_data}
        logs = {backend.id: count for backend, count in log_data}
        for backend in self:
            backend.binding_count = bindings.get(backend.id, 0)
            backend.log_count = logs.get(backend.id, 0)

    @api.depends('webhook_ids')
    def _compute_webhook_count(self):
        for backend in self:
            backend.webhook_count = len(backend.webhook_ids)

    @api.constrains('location')
    def _check_location(self):
        for backend in self:
            if not (backend.location or '').lower().startswith(('http://', 'https://')):
                raise ValidationError(
                    _('The shop URL must start with http:// or https:// (got %s).',
                      backend.location))

    @api.onchange('platform')
    def _onchange_platform(self):
        self.state = 'draft'
        self.last_test_message = False

    # ------------------------------------------------------------- clients ---
    def _get_woo_client(self):
        self.ensure_one()
        if not (self.woo_consumer_key and self.woo_consumer_secret):
            raise UserError(_('Set the WooCommerce consumer key and secret first.'))
        return WooCommerceAPI(
            self.location, self.woo_consumer_key, self.woo_consumer_secret,
            timeout=self.timeout or 30, verify_ssl=self.verify_ssl)

    def _get_shopify_client(self):
        self.ensure_one()
        if not self.shopify_access_token:
            raise UserError(_('Set the Shopify Admin API access token first.'))
        return ShopifyAPI(
            self.location, self.shopify_access_token,
            api_version=self.shopify_api_version or DEFAULT_API_VERSION,
            timeout=self.timeout or 30)

    def _get_client(self):
        self.ensure_one()
        if self.platform == 'woocommerce':
            return self._get_woo_client()
        return self._get_shopify_client()

    def _get_job_handlers(self):
        """{resource: handler(external_id)} for the queue worker
        (`dotbd.ecommerce.queue.line._process_one`). A bridge module adding
        its own resource type extends this with `super()` rather than
        touching this method — the same registry pattern documented for the
        order-import pipeline in doc/INTEGRATION_PLAN.md.
        """
        self.ensure_one()
        if self.platform != 'woocommerce':
            return {}
        return {
            'order': self._woo_import_one_order,
            'product': self._woo_import_one_product,
            'customer': self._woo_import_one_customer,
        }

    # ------------------------------------------------------------ webhooks --
    def action_register_webhooks(self):
        """Create (or update) one WooCommerce webhook per topic, pointing at
        this backend's controller endpoint. Idempotent: an existing topic is
        PUT, not re-created, so this can be run again after adding a topic
        or rotating the secret."""
        self.ensure_one()
        if self.platform != 'woocommerce':
            raise UserError(_('Webhooks are implemented for WooCommerce shops only.'))
        if not self.webhook_base_url:
            raise UserError(_(
                'Set a Webhook Base URL first — the address WooCommerce '
                'itself can reach this Odoo on.'))
        if not self.webhook_secret:
            self.webhook_secret = secrets.token_urlsafe(32)

        client = self._get_woo_client()
        webhook_model = self.env['dotbd.ecommerce.webhook']
        delivery_base = '%s/dotbd_ecommerce/woo/%s/webhook' % (
            self.webhook_base_url.rstrip('/'), self.id)
        for topic in WOO_WEBHOOK_TOPICS:
            payload = {
                'name': 'Odoo %s %s' % (self.env.cr.dbname, topic),
                'topic': topic,
                'delivery_url': delivery_base,
                'secret': self.webhook_secret,
                'status': 'active',
            }
            existing = webhook_model.search([
                ('backend_id', '=', self.id), ('topic', '=', topic)], limit=1)
            if existing:
                response = client.put('webhooks/%s' % existing.external_id, payload)
                existing.write({
                    'status': (response or {}).get('status') or 'active',
                    'delivery_url': delivery_base,
                })
            else:
                response = client.post('webhooks', payload)
                webhook_model.create({
                    'backend_id': self.id,
                    'topic': topic,
                    'external_id': str(response['id']),
                    'delivery_url': delivery_base,
                    'status': response.get('status') or 'active',
                })
        return True

    def action_check_webhooks(self):
        """Refresh each registered webhook's status/failure count from the
        shop. WooCommerce disables a webhook after
        `woocommerce_max_webhook_delivery_failures` (5 by default) failed
        deliveries — surface that as an activity rather than a silently
        dead integration."""
        self.ensure_one()
        if self.platform != 'woocommerce' or not self.webhook_ids:
            return True
        client = self._get_woo_client()
        newly_disabled = self.env['dotbd.ecommerce.webhook']
        for webhook in self.webhook_ids:
            try:
                remote = client.get('webhooks/%s' % webhook.external_id)
            except WooCommerceError:
                continue
            if not remote:
                continue
            was_active = webhook.status != 'disabled'
            webhook.write({
                'status': remote.get('status') or webhook.status,
                'failure_count': remote.get('failure_count') or 0,
                'last_checked': fields.Datetime.now(),
            })
            if was_active and webhook.status == 'disabled':
                newly_disabled |= webhook
        if newly_disabled:
            self.activity_schedule(
                'mail.mail_activity_data_todo',
                summary=_('WooCommerce disabled %s webhook(s)', len(newly_disabled)),
                note=_('Topics: %s. Re-enable from the Webhooks list once the '
                       'delivery URL is reachable again.',
                       ', '.join(newly_disabled.mapped('topic'))))
        return True

    def _woo_set_webhook_status(self, webhook, status):
        self.ensure_one()
        client = self._get_woo_client()
        response = client.put('webhooks/%s' % webhook.external_id, {'status': status})
        webhook.write({
            'status': (response or {}).get('status') or status,
            'last_checked': fields.Datetime.now(),
        })

    @api.model
    def _cron_check_webhooks(self):
        backends = self.search([('platform', '=', 'woocommerce'), ('webhook_ids', '!=', False)])
        for backend in backends:
            try:
                backend.action_check_webhooks()
            except Exception:  # noqa: BLE001 - one bad shop must not stop the rest
                _logger.exception('Webhook health check failed for backend %s', backend.name)
        return True

    def action_view_webhooks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Webhooks'),
            'res_model': 'dotbd.ecommerce.webhook',
            'view_mode': 'list,form',
            'domain': [('backend_id', '=', self.id)],
            'context': {'default_backend_id': self.id},
        }

    # ------------------------------------------------------- connection test --
    def action_test_connection(self):
        self.ensure_one()
        log = self.env['dotbd.ecommerce.log'].start(self, 'test')
        try:
            info = self._get_client().ping()
        except (WooCommerceError, ShopifyError, UserError) as exc:
            message = str(exc)
            self.write({'state': 'error', 'last_test_message': message})
            log.finish('error', message)
            raise UserError(_('Connection failed:\n\n%s', message)) from exc

        message = '\n'.join(
            '%s: %s' % (key, value) for key, value in info.items() if value)
        self.write({'state': 'connected', 'last_test_message': message})
        log.finish('done', message)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Connected'),
                'message': message or _('The shop answered.'),
                'type': 'success',
                'sticky': False,
            },
        }

    # ----------------------------------------------------------- sync entry ---
    def action_sync_all(self):
        for backend in self:
            if backend.sync_products:
                backend.action_import_products()
            if backend.sync_customers:
                backend.action_import_customers()
            if backend.sync_orders:
                backend.action_import_orders()
            backend.write({
                'last_sync_date': fields.Datetime.now(),
                'import_from_date': fields.Datetime.now(),
            })
        return True

    @api.model
    def _cron_sync_all(self):
        """Scheduled action: sync every connected backend."""
        backends = self.search([('state', '=', 'connected')])
        for backend in backends:
            try:
                backend.action_sync_all()
            except Exception:  # noqa: BLE001 - one bad shop must not stop the rest
                _logger.exception('E-commerce sync failed for backend %s', backend.name)
        return True

    def _run(self, operation, handler):
        """Wrap one sync operation in a log record."""
        self.ensure_one()
        log = self.env['dotbd.ecommerce.log'].start(self, operation)
        try:
            counters = handler()
        except (WooCommerceError, ShopifyError, UserError) as exc:
            log.finish('error', str(exc))
            raise UserError(_('%s sync failed:\n\n%s', operation, exc)) from exc
        except Exception as exc:  # noqa: BLE001
            log.finish('error', '%s: %s' % (type(exc).__name__, exc))
            raise
        log.finish('done', counters.pop('message', None), counters)
        return log

    def _notify(self, log):
        counters = _('%(created)s created, %(updated)s updated, %(skipped)s skipped') % {
            'created': log.created_count,
            'updated': log.updated_count,
            'skipped': log.skipped_count,
        }
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': dict(log._fields['operation'].selection)[log.operation],
                'message': counters,
                'type': 'success' if log.state == 'done' else 'warning',
                'sticky': False,
            },
        }

    def action_import_products(self):
        self.ensure_one()
        handler = (self._woo_import_products if self.platform == 'woocommerce'
                   else self._shopify_import_products)
        return self._notify(self._run('product', handler))

    def action_import_customers(self):
        self.ensure_one()
        handler = (self._woo_import_customers if self.platform == 'woocommerce'
                   else self._shopify_import_customers)
        return self._notify(self._run('customer', handler))

    def action_import_orders(self):
        self.ensure_one()
        handler = (self._woo_import_orders if self.platform == 'woocommerce'
                   else self._shopify_import_orders)
        return self._notify(self._run('order', handler))

    # ------------------------------------------------------------ WooCommerce -
    def _woo_modified_after_param(self):
        if not self.import_from_date:
            return {}
        return {'modified_after': self.import_from_date.strftime('%Y-%m-%dT%H:%M:%S')}

    def _woo_import_products(self):
        client = self._get_woo_client()
        params = {'status': 'publish'}
        params.update(self._woo_modified_after_param())
        remote_products = client.get_all('products', params=params)

        created = updated = variants_matched = 0
        for remote in remote_products:
            outcome, matched = self._woo_import_product_record(remote, client=client)
            if outcome == 'created':
                created += 1
            else:
                updated += 1
            variants_matched += matched
        return {
            'record_count': len(remote_products),
            'created_count': created,
            'updated_count': updated,
            'skipped_count': 0,
            'message': _('%s variants matched to WooCommerce variations.',
                         variants_matched) if variants_matched else None,
        }

    def _woo_import_product_record(self, remote, client=None):
        """Create-or-update one product from its WooCommerce payload, and
        match its variations if it is a variable product. Shared by the bulk
        import loop and the single-record webhook path (`_woo_import_one_product`),
        so the two never drift apart.

        Returns `(outcome, variants_matched)` where outcome is 'created' or
        'updated'.
        """
        binding_model = self.env['dotbd.ecommerce.binding']
        product = binding_model.find_odoo_record(
            self, 'product.template', remote['id'])
        values = self._woo_product_values(remote, template=product or None)
        if product:
            product.write(values)
            outcome = 'updated'
        else:
            product = self.env['product.template'].create(values)
            outcome = 'created'
        binding_model.bind(
            self, product, remote['id'],
            external_ref=remote.get('sku') or remote.get('slug'),
            external_write_date=self._parse_datetime(remote.get('date_modified_gmt')))
        matched = 0
        if remote.get('type') == 'variable':
            matched = self._woo_import_variations(client or self._get_woo_client(), product, remote)
        return outcome, matched

    def _woo_import_one_product(self, external_id):
        """Fetch and create-or-update a single WooCommerce product by id —
        the webhook/queue path for `product.created`/`product.updated`."""
        self.ensure_one()
        client = self._get_woo_client()
        remote = client.get('products/%s' % external_id)
        if not remote:
            return None
        outcome, _matched = self._woo_import_product_record(remote, client=client)
        return outcome

    def _woo_product_values(self, remote, template=None):
        """WooCommerce product payload -> product.template values.

        `template` is the existing bound record on an update, or None on a
        first import — passed through to _woo_attribute_lines() so a variable
        product's attribute lines are only ever added to, never replaced
        (replacing them would archive every variant a user has since touched).
        """
        values = {
            'name': remote.get('name') or _('Unnamed product'),
            'default_code': remote.get('sku') or False,
            'list_price': self._to_float(remote.get('regular_price')),
            'standard_price': self._to_float(remote.get('purchase_price')),
            'description_sale': self._strip_html(remote.get('short_description')),
            'type': 'consu',
            'sale_ok': True,
            'purchase_ok': True,
            'categ_id': (self._woo_category(remote) or self.product_categ_id).id or False,
            'company_id': False,  # shared, so every company can sell it
            'weight': self._to_float(remote.get('weight')),
            'active': remote.get('status') != 'trash',
        }
        tags = self._woo_tags(remote)
        if tags:
            values['product_tag_ids'] = [(6, 0, tags.ids)]
        if remote.get('type') == 'variable':
            attribute_lines = self._woo_attribute_lines(remote, template=template)
            if attribute_lines:
                values['attribute_line_ids'] = attribute_lines
        # Only fetched on first import — refetching on every sync would
        # re-download the same picture on every incremental run.
        if template is None:
            image = self._woo_download_image(((remote.get('images') or [{}])[0]).get('src'))
            if image:
                values['image_1920'] = image
        return values

    # -------------------------------------------------------- catalogue ---
    def _woo_category(self, remote):
        """First WooCommerce category, found or created under this backend's
        configured root category. WooCommerce products can carry several
        categories; product.category is single-valued, so only the first is
        used here — the full multi-category tree is a website_sale bridge
        concern (product.public.category), not this core mapping."""
        categories = remote.get('categories') or []
        if not categories:
            return self.env['product.category'].browse()
        name = categories[0].get('name')
        if not name:
            return self.env['product.category'].browse()
        category = self.env['product.category'].search([
            ('name', '=', name),
            ('parent_id', '=', self.product_categ_id.id or False),
        ], limit=1)
        if not category:
            category = self.env['product.category'].create({
                'name': name,
                'parent_id': self.product_categ_id.id or False,
            })
        return category

    def _woo_tags(self, remote):
        tags = self.env['product.tag'].browse()
        for tag in remote.get('tags') or []:
            name = tag.get('name')
            if not name:
                continue
            record = self.env['product.tag'].search([('name', '=', name)], limit=1)
            if not record:
                record = self.env['product.tag'].create({'name': name})
            tags |= record
        return tags

    def _woo_attribute(self, name):
        """Find or create a product.attribute by name. An attribute that
        already exists is never modified — `create_variant` only matters at
        creation and Odoo forbids changing it once the attribute is in use."""
        attribute = self.env['product.attribute'].search([('name', '=', name)], limit=1)
        if not attribute:
            attribute = self.env['product.attribute'].create({
                'name': name, 'create_variant': 'always',
            })
        return attribute

    def _woo_attribute_value(self, attribute, name):
        value = self.env['product.attribute.value'].search([
            ('attribute_id', '=', attribute.id), ('name', '=', name),
        ], limit=1)
        if not value:
            value = self.env['product.attribute.value'].create({
                'name': name, 'attribute_id': attribute.id,
            })
        return value

    def _woo_attribute_lines(self, remote, template=None):
        """(attribute_line_ids) commands for a variable product, built from
        the product's own `attributes` (only those flagged `variation: true`
        generate variants — the rest are informational and skipped).

        On an existing template, an attribute or value already present is
        never removed: missing values are ADDED to its line, and an
        attribute not yet on the template gets a new line. Removing either
        would archive variants a user may have since customised (price,
        stock, barcode) — a second import must never do that silently.
        """
        existing_lines = {
            line.attribute_id.id: line
            for line in (template.attribute_line_ids if template else [])
        }
        commands = []
        for remote_attr in remote.get('attributes') or []:
            if not remote_attr.get('variation'):
                continue
            name = remote_attr.get('name')
            options = remote_attr.get('options') or []
            if not name or not options:
                continue
            attribute = self._woo_attribute(name)
            values = self.env['product.attribute.value'].browse()
            for option in options:
                values |= self._woo_attribute_value(attribute, option)
            if not values:
                continue
            line = existing_lines.get(attribute.id)
            if line:
                missing = values - line.value_ids
                if missing:
                    commands.append((1, line.id, {'value_ids': [(4, v.id) for v in missing]}))
            else:
                commands.append((0, 0, {
                    'attribute_id': attribute.id,
                    'value_ids': [(6, 0, values.ids)],
                }))
        return commands

    def _woo_variation_attribute_map(self, variation):
        """{attribute name: option name} used by one WooCommerce variation."""
        result = {}
        for attr in variation.get('attributes') or []:
            name, option = attr.get('name'), attr.get('option')
            if name and option:
                result[name] = option
        return result

    def _woo_match_variation(self, template, variation):
        """Find the product.product Odoo generated from attribute_line_ids
        that corresponds to one WooCommerce variation, matched by
        attribute/value NAME pairs — WooCommerce's variation id carries no
        direct link to Odoo's generated combination, so names are the only
        common ground.

        WooCommerce's "Any <attribute>" placeholder omits that attribute
        from the variation's own `attributes`, under-specifying the match;
        the first Odoo variant satisfying every attribute the variation DOES
        specify is used, and a warning is logged since more than one may
        qualify.
        """
        wanted = self._woo_variation_attribute_map(variation)
        if not wanted:
            return self.env['product.product'].browse()
        candidates = template.product_variant_ids
        for attr_name, option_name in wanted.items():
            candidates = candidates.filtered(lambda p, a=attr_name, o=option_name: any(
                ptav.attribute_id.name == a and ptav.name == o
                for ptav in p.product_template_attribute_value_ids
            ))
            if not candidates:
                return self.env['product.product'].browse()
        if len(candidates) > 1:
            _logger.warning(
                'E-commerce backend %s: WooCommerce variation %s under-specifies '
                'attributes (%s matched by %d Odoo variants); using the first.',
                self.name, variation.get('id'), wanted, len(candidates))
        return candidates[:1]

    def _woo_variation_values(self, variation):
        values = {}
        if variation.get('sku'):
            values['default_code'] = variation['sku']
        price = variation.get('regular_price') or variation.get('price')
        if price not in (None, ''):
            values['lst_price'] = self._to_float(price)
        return values

    def _woo_import_variations(self, client, template, remote_product):
        """Bind each WooCommerce variation of a variable product to the Odoo
        variant Odoo generated for the matching attribute combination."""
        binding_model = self.env['dotbd.ecommerce.binding']
        variations = client.get_all(
            'products/%s/variations' % remote_product['id'])
        matched = 0
        for variation in variations:
            existing = binding_model.find_odoo_record(
                self, 'product.product', variation['id'])
            if existing:
                existing.write(self._woo_variation_values(variation))
                matched += 1
                continue
            variant = self._woo_match_variation(template, variation)
            if not variant:
                _logger.warning(
                    'E-commerce backend %s: no Odoo variant matches WooCommerce '
                    'variation %s of product %s; check its attribute values.',
                    self.name, variation.get('id'), remote_product.get('id'))
                continue
            variant.write(self._woo_variation_values(variation))
            binding_model.bind(
                self, variant, variation['id'],
                external_ref=variation.get('sku'),
                external_write_date=self._parse_datetime(variation.get('date_modified_gmt')))
            matched += 1
        return matched

    def _woo_download_image(self, url):
        """Best-effort image fetch: base64 content, or False. Must never
        raise — a slow or broken image URL should skip that one picture,
        not fail the whole product import."""
        if not url:
            return False
        try:
            response = requests.get(
                url, timeout=self.timeout or 30, verify=self.verify_ssl)
            response.raise_for_status()
        except Exception:  # noqa: BLE001 - a bad image must not break the import
            _logger.warning(
                'E-commerce backend %s: could not download image %s.',
                self.name, url, exc_info=True)
            return False
        if len(response.content) > MAX_IMAGE_BYTES:
            _logger.warning(
                'E-commerce backend %s: image %s is over %d bytes, skipped.',
                self.name, url, MAX_IMAGE_BYTES)
            return False
        return base64.b64encode(response.content)

    def _woo_import_customers(self):
        client = self._get_woo_client()
        params = self._woo_modified_after_param()
        remote_customers = client.get_all('customers', params=params)

        created = updated = 0
        for remote in remote_customers:
            outcome = self._woo_import_customer_record(remote)
            if outcome == 'created':
                created += 1
            else:
                updated += 1
        return {
            'record_count': len(remote_customers),
            'created_count': created,
            'updated_count': updated,
        }

    def _woo_import_customer_record(self, remote):
        """Create-or-update one customer from its WooCommerce payload.
        Shared by the bulk import loop and the single-record webhook path."""
        binding_model = self.env['dotbd.ecommerce.binding']
        values = self._woo_customer_values(remote)
        partner = binding_model.find_odoo_record(self, 'res.partner', remote['id'])
        if partner:
            partner.write(values)
            outcome = 'updated'
        else:
            partner = self.env['res.partner'].create(values)
            outcome = 'created'
        binding_model.bind(
            self, partner, remote['id'],
            external_ref=remote.get('email'),
            external_write_date=self._parse_datetime(remote.get('date_modified_gmt')))
        return outcome

    def _woo_import_one_customer(self, external_id):
        """Fetch and create-or-update a single WooCommerce customer by id —
        the webhook/queue path for `customer.created`/`customer.updated`."""
        self.ensure_one()
        client = self._get_woo_client()
        remote = client.get('customers/%s' % external_id)
        if not remote:
            return None
        return self._woo_import_customer_record(remote)

    def _woo_customer_values(self, remote):
        billing = remote.get('billing') or {}
        name = ' '.join(filter(None, [
            remote.get('first_name'), remote.get('last_name')])).strip()
        if not name:
            name = billing.get('company') or remote.get('email') or _('Web customer')
        country = self._find_country(billing.get('country'))
        return {
            'name': name,
            'email': remote.get('email') or billing.get('email') or False,
            'phone': billing.get('phone') or False,
            'street': billing.get('address_1') or False,
            'street2': billing.get('address_2') or False,
            'city': billing.get('city') or False,
            'zip': billing.get('postcode') or False,
            'country_id': country.id if country else False,
            # Odoo 20 removed res.partner.company_type (and company_name).
            # `is_company` is now computed and stored from the commercial-entity
            # + VAT heuristic and cannot be written, so there is nothing to set
            # here: a shop customer with a billing company keeps that company as
            # its name (see the fallback above) and Odoo decides company-ness
            # itself once a VAT is known.
            'customer_rank': 1,
        }

    def _woo_import_orders(self):
        client = self._get_woo_client()
        params = {'status': 'any'}
        params.update(self._woo_modified_after_param())
        remote_orders = client.get_all('orders', params=params)

        created = updated = skipped = 0
        for remote in remote_orders:
            outcome = self._woo_import_order_record(remote)
            if outcome == 'created':
                created += 1
            elif outcome == 'updated':
                updated += 1
            else:
                skipped += 1
        return {
            'record_count': len(remote_orders),
            'created_count': created,
            'updated_count': updated,
            'skipped_count': skipped,
        }

    def _woo_import_order_record(self, remote):
        """Create-or-update one order from its WooCommerce payload. Shared by
        the bulk import loop and the single-record webhook path
        (`_woo_import_one_order`), so the two never drift apart.

        Returns 'created', 'updated' or 'skipped' (no partner could be
        resolved/built for the order).
        """
        binding_model = self.env['dotbd.ecommerce.binding']
        order = binding_model.find_odoo_record(self, 'sale.order', remote['id'])
        if order:
            # Never rewrite a confirmed order behind the user's back; only
            # the state (and the total-mismatch check) is worth following
            # after the first import.
            self._woo_check_order_total(order, remote)
            self._woo_sync_order_state(order, remote)
            return 'updated'
        values = self._woo_order_values(remote)
        if not values:
            return 'skipped'
        order = self.env['sale.order'].create(values)
        binding_model.bind(
            self, order, remote['id'],
            external_ref=remote.get('number'),
            external_write_date=self._parse_datetime(remote.get('date_modified_gmt')))
        self._check_order_currency(order, remote.get('currency'))
        self._woo_check_order_total(order, remote)
        self._woo_sync_order_state(order, remote)
        return 'created'

    def _woo_import_one_order(self, external_id):
        """Fetch and create-or-update a single WooCommerce order by id — the
        webhook/queue path for `order.created`/`order.updated`. Always
        re-fetches from the API rather than trusting the webhook's own
        payload, so an out-of-order delivery can never overwrite newer data
        with stale data."""
        self.ensure_one()
        client = self._get_woo_client()
        remote = client.get('orders/%s' % external_id)
        if not remote:
            return None
        return self._woo_import_order_record(remote)

    def _woo_order_values(self, remote):
        partner = self._woo_order_partner(remote)
        if not partner:
            return {}
        values = {
            'partner_id': partner.id,
            'origin': '%s #%s' % (self.name, remote.get('number') or remote.get('id')),
            'client_order_ref': remote.get('number') or False,
            'date_order': self._parse_datetime(remote.get('date_created_gmt')) or fields.Datetime.now(),
            'order_line': self._woo_order_lines(remote),
            'company_id': self.company_id.id,
        }
        coupon_codes = ', '.join(
            coupon['code'] for coupon in (remote.get('coupon_lines') or [])
            if coupon.get('code'))
        if coupon_codes:
            values['ecommerce_coupon_codes'] = coupon_codes
        if self.team_id:
            values['team_id'] = self.team_id.id
        pricelist = self._pricelist_for_currency(remote.get('currency'))
        if pricelist:
            values['pricelist_id'] = pricelist.id
        return values

    def _woo_order_lines(self, remote):
        """Product lines, plus shipping and fee lines so the Odoo total can
        actually match WooCommerce's — see _woo_check_order_total below.

        Split into three overridable sub-methods (rather than one loop) so a
        bridge module needing per-line data it doesn't have here — tax
        mapping needs each line's own `taxes` array, in `dotbd_ecommerce_account`
        — can override just the one it needs and call `super()` for the
        rest, instead of re-deriving line commands from an already-built
        list by fragile position-matching.
        """
        return (self._woo_product_order_lines(remote)
                + self._woo_shipping_order_lines(remote)
                + self._woo_fee_order_lines(remote))

    def _woo_product_order_lines(self, remote):
        lines = []
        for line in remote.get('line_items') or []:
            product = self._woo_line_product(line)
            if not product:
                continue
            lines.append((0, 0, self._woo_product_order_line_values(line, product)))
        return lines

    def _woo_product_order_line_values(self, line, product):
        """One product order line's own values, split out from
        `_woo_product_order_lines` so a bridge module needing per-line data
        the core loop doesn't have — tax mapping needs each line's own
        `taxes` array, in `dotbd_ecommerce_account` — can override just this
        and call `super()`, instead of duplicating the whole loop to reach
        one line's data."""
        return {
            'product_id': product.id,
            'name': line.get('name') or product.display_name,
            'product_uom_qty': self._to_float(line.get('quantity')) or 1.0,
            'price_unit': self._line_unit_price(line),
        }

    def _woo_shipping_order_lines(self, remote):
        lines = []
        for shipping in remote.get('shipping_lines') or []:
            amount = self._to_float(shipping.get('total'))
            if not amount and not shipping.get('method_title'):
                continue
            if not self.shipping_product_id:
                _logger.warning(
                    'E-commerce backend %s: no shipping product configured, '
                    'dropping shipping line "%s" (%.2f) from WooCommerce order %s.',
                    self.name, shipping.get('method_title'), amount, remote.get('id'))
                continue
            lines.append((0, 0, self._woo_shipping_order_line_values(shipping, amount)))
        return lines

    def _woo_shipping_order_line_values(self, shipping, amount):
        return {
            'product_id': self.shipping_product_id.id,
            'name': shipping.get('method_title') or _('Shipping'),
            'product_uom_qty': 1.0,
            'price_unit': amount,
        }

    def _woo_fee_order_lines(self, remote):
        lines = []
        for fee in remote.get('fee_lines') or []:
            amount = self._to_float(fee.get('total'))
            if not self.fee_product_id:
                _logger.warning(
                    'E-commerce backend %s: no fee product configured, '
                    'dropping fee line "%s" (%.2f) from WooCommerce order %s.',
                    self.name, fee.get('name'), amount, remote.get('id'))
                continue
            lines.append((0, 0, self._woo_fee_order_line_values(fee, amount)))
        return lines

    def _woo_fee_order_line_values(self, fee, amount):
        return {
            'product_id': self.fee_product_id.id,
            # A negative fee (a manual discount WooCommerce models as a
            # negative "fee") becomes a line with a negative price on the
            # same product rather than a separate discount product.
            'name': fee.get('name') or (_('Discount') if amount < 0 else _('Fee')),
            'product_uom_qty': 1.0,
            'price_unit': amount,
        }

    def _woo_check_order_total(self, order, remote):
        """Flag orders whose Odoo total drifted from what WooCommerce reports,
        instead of shipping a wrong invoice amount silently. Common causes:
        an unconfigured shipping/fee product, or a tax not yet mapped
        (tax mapping ships with dotbd_ecommerce_account, not in this module)."""
        remote_total = self._to_float(remote.get('total'))
        if not remote_total:
            return
        rounding = order.currency_id.rounding or 0.01
        if float_compare(order.amount_total, remote_total, precision_rounding=rounding) != 0:
            order.ecommerce_total_mismatch = True
            order.message_post(body=_(
                'Shop total (%(shop_total).2f %(currency)s) does not match the '
                'Odoo total (%(odoo_total).2f %(currency)s) for this order. '
                'Check the shipping, fee, coupon and tax setup for this shop.',
                shop_total=remote_total, odoo_total=order.amount_total,
                currency=order.currency_id.name or ''))

    def _woo_order_partner(self, remote):
        """Bound customer, or a partner built from the order's billing block.

        Matching order: existing binding, then email, then phone (in E.164,
        country-agnostic) — many guest checkouts carry a phone but a
        throwaway or empty email, so email-only matching misses them and
        creates a duplicate contact on every order.
        """
        binding_model = self.env['dotbd.ecommerce.binding']
        customer_id = remote.get('customer_id')
        if customer_id:
            partner = binding_model.find_odoo_record(self, 'res.partner', customer_id)
            if partner:
                return partner
        billing = remote.get('billing') or {}
        email = billing.get('email')
        if email:
            partner = self.env['res.partner'].search([('email', '=ilike', email)], limit=1)
            if partner:
                return partner
        phone = billing.get('phone')
        if phone:
            country = self._find_country(billing.get('country'))
            sanitized = self.env['res.partner']._phone_format(
                number=phone, country=country or False, raise_exception=False)
            if sanitized:
                partner = self.env['res.partner'].search(
                    [('phone_sanitized', '=', sanitized)], limit=1)
                if partner:
                    return partner
        values = self._woo_customer_values({
            'first_name': billing.get('first_name'),
            'last_name': billing.get('last_name'),
            'email': email,
            'billing': billing,
        })
        if not values.get('name'):
            return self.env['res.partner'].browse()
        partner = self.env['res.partner'].create(values)
        if customer_id:
            binding_model.bind(self, partner, customer_id, external_ref=email)
        return partner

    def _woo_line_product(self, line):
        """Bound product for an order line, created on the fly when missing.

        A variation is looked up on its own external id first (variant-level
        bindings arrive with the catalogue's variant import), so a line for a
        WooCommerce variation is never silently attributed to its parent
        product once that mapping exists.
        """
        binding_model = self.env['dotbd.ecommerce.binding']
        variation_id = line.get('variation_id')
        if variation_id:
            variant = binding_model.find_odoo_record(
                self, 'product.product', variation_id)
            if variant:
                return variant
        template = binding_model.find_odoo_record(
            self, 'product.template', line.get('product_id'))
        if template:
            return template.product_variant_id
        sku = line.get('sku')
        if sku:
            variant = self.env['product.product'].search(
                [('default_code', '=', sku)], limit=1)
            if variant:
                return variant
        if not line.get('name'):
            return self.env['product.product'].browse()
        template = self.env['product.template'].create({
            'name': line['name'],
            'default_code': sku or False,
            'type': 'consu',
            'list_price': self._line_unit_price(line),
            'categ_id': self.product_categ_id.id or False,
        })
        if variation_id:
            binding_model.bind(self, template.product_variant_id, variation_id, external_ref=sku)
        elif line.get('product_id'):
            binding_model.bind(self, template, line['product_id'], external_ref=sku)
        return template.product_variant_id

    def _woo_sync_order_state(self, order, remote):
        target = WOO_ORDER_STATE.get(remote.get('status'), 'draft')
        if target == 'sale' and order.state in ('draft', 'sent'):
            order.action_confirm()
        elif target == 'cancel' and order.state != 'cancel':
            order.with_context(disable_cancel_warning=True)._action_cancel()

    # ------------------------------------------------------- Woo: export -----
    def _woo_export_product(self, template, status='draft'):
        """Create or update one product on WooCommerce from Odoo.

        Only **simple** (non-variable) products are supported — a variable
        product's variations would each need their own create/update call
        plus attribute setup on the WooCommerce side, which is not built yet
        (see doc/features/02_catalogue.md). Exporting one that already has
        attribute lines raises, rather than silently exporting it as if it
        had no variants.
        """
        self.ensure_one()
        if self.platform != 'woocommerce':
            raise UserError(_('Product export is implemented for WooCommerce shops only.'))
        if template.attribute_line_ids:
            raise UserError(_(
                'Exporting a product with variants ("%s") to WooCommerce is not '
                'supported yet — only simple products can be exported.', template.name))

        client = self._get_woo_client()
        binding_model = self.env['dotbd.ecommerce.binding']
        payload = self._woo_export_payload(template, status=status)

        binding = binding_model.search([
            ('backend_id', '=', self.id),
            ('model_name', '=', 'product.template'),
            ('res_id', '=', template.id),
        ], limit=1)
        if binding:
            client.put('products/%s' % binding.external_id, payload)
            binding.write({'last_sync_date': fields.Datetime.now()})
        else:
            response = client.post('products', payload)
            binding = binding_model.bind(
                self, template, response['id'],
                external_ref=response.get('sku'), direction='export')
        return binding

    def _woo_export_payload(self, template, status='draft'):
        """product.template -> WooCommerce product create/update payload.

        Categories and tags are sent as ``{"name": ...}`` with no ``id`` —
        confirmed from WooCommerce's own source
        (`class-wc-rest-products-controller.php`) that a **tag** given only a
        name is created via `wp_insert_term` if it doesn't already exist, or
        matched to the existing term otherwise; categories are handled by the
        same shared taxonomy-saving mechanism, but that exact code path was
        not independently re-checked — verify against a real shop
        (./wp-bootstrap.sh) before relying on this for a category that must
        land under a specific existing parent, since a name-only match cannot
        distinguish two same-named categories with different parents.

        Images are not exported yet: WooCommerce's product endpoint accepts
        an image only as an existing media ``id`` or a fetchable ``src`` URL,
        never inline binary/base64 — sending one means either a public image
        URL or a separate WordPress Media (wp/v2/media) upload first, neither
        of which this client implements yet.
        """
        payload = {
            'name': template.name,
            'type': 'simple',
            'status': status,
            'regular_price': '%.2f' % template.list_price,
            'sku': template.default_code or '',
            'description': template.description or '',
            'short_description': template.description_sale or '',
        }
        if template.categ_id:
            payload['categories'] = [{'name': template.categ_id.name}]
        if template.product_tag_ids:
            payload['tags'] = [{'name': tag.name} for tag in template.product_tag_ids]
        return payload

    # ---------------------------------------------------------------- Shopify -
    def _shopify_updated_at_param(self):
        if not self.import_from_date:
            return {}
        return {'updated_at_min': self.import_from_date.isoformat()}

    def _shopify_import_products(self):
        client = self._get_shopify_client()
        binding_model = self.env['dotbd.ecommerce.binding']
        params = self._shopify_updated_at_param()
        remote_products = client.get_all('products.json', 'products', params=params)

        created = updated = 0
        for remote in remote_products:
            values = self._shopify_product_values(remote)
            product = binding_model.find_odoo_record(
                self, 'product.template', remote['id'])
            if product:
                product.write(values)
                updated += 1
            else:
                product = self.env['product.template'].create(values)
                created += 1
            first_variant = (remote.get('variants') or [{}])[0]
            binding_model.bind(
                self, product, remote['id'],
                external_ref=first_variant.get('sku') or remote.get('handle'),
                external_write_date=self._parse_datetime(remote.get('updated_at')))
        return {
            'record_count': len(remote_products),
            'created_count': created,
            'updated_count': updated,
        }

    def _shopify_product_values(self, remote):
        first_variant = (remote.get('variants') or [{}])[0]
        return {
            'name': remote.get('title') or _('Unnamed product'),
            'default_code': first_variant.get('sku') or False,
            'list_price': self._to_float(first_variant.get('price')),
            'weight': self._to_float(first_variant.get('weight')),
            'description_sale': self._strip_html(remote.get('body_html')),
            'type': 'consu',
            'sale_ok': True,
            'categ_id': self.product_categ_id.id or False,
            'company_id': False,
            'active': remote.get('status') != 'archived',
        }

    def _shopify_import_customers(self):
        client = self._get_shopify_client()
        binding_model = self.env['dotbd.ecommerce.binding']
        params = self._shopify_updated_at_param()
        remote_customers = client.get_all('customers.json', 'customers', params=params)

        created = updated = 0
        for remote in remote_customers:
            values = self._shopify_customer_values(remote)
            partner = binding_model.find_odoo_record(self, 'res.partner', remote['id'])
            if partner:
                partner.write(values)
                updated += 1
            else:
                partner = self.env['res.partner'].create(values)
                created += 1
            binding_model.bind(
                self, partner, remote['id'], external_ref=remote.get('email'),
                external_write_date=self._parse_datetime(remote.get('updated_at')))
        return {
            'record_count': len(remote_customers),
            'created_count': created,
            'updated_count': updated,
        }

    def _shopify_customer_values(self, remote):
        address = remote.get('default_address') or {}
        name = ' '.join(filter(None, [
            remote.get('first_name'), remote.get('last_name')])).strip()
        if not name:
            name = address.get('company') or remote.get('email') or _('Web customer')
        country = self._find_country(address.get('country_code'))
        return {
            'name': name,
            'email': remote.get('email') or False,
            'phone': remote.get('phone') or address.get('phone') or False,
            'street': address.get('address1') or False,
            'street2': address.get('address2') or False,
            'city': address.get('city') or False,
            'zip': address.get('zip') or False,
            'country_id': country.id if country else False,
            'customer_rank': 1,
        }

    def _shopify_import_orders(self):
        client = self._get_shopify_client()
        binding_model = self.env['dotbd.ecommerce.binding']
        params = {'status': 'any'}
        params.update(self._shopify_updated_at_param())
        remote_orders = client.get_all('orders.json', 'orders', params=params)

        created = updated = skipped = 0
        for remote in remote_orders:
            order = binding_model.find_odoo_record(self, 'sale.order', remote['id'])
            if order:
                updated += 1
                continue
            partner = self._shopify_order_partner(remote)
            if not partner:
                skipped += 1
                continue
            lines = []
            for line in remote.get('line_items') or []:
                product = self._shopify_line_product(line)
                if not product:
                    continue
                lines.append((0, 0, {
                    'product_id': product.id,
                    'name': line.get('title') or product.display_name,
                    'product_uom_qty': self._to_float(line.get('quantity')) or 1.0,
                    'price_unit': self._to_float(line.get('price')),
                }))
            order_values = {
                'partner_id': partner.id,
                'origin': '%s %s' % (self.name, remote.get('name') or remote.get('id')),
                'client_order_ref': remote.get('name') or False,
                'date_order': self._parse_datetime(remote.get('created_at')) or fields.Datetime.now(),
                'order_line': lines,
                'company_id': self.company_id.id,
            }
            shop_currency = remote.get('currency') or remote.get('presentment_currency')
            pricelist = self._pricelist_for_currency(shop_currency)
            if pricelist:
                order_values['pricelist_id'] = pricelist.id
            order = self.env['sale.order'].create(order_values)
            self._check_order_currency(order, shop_currency)
            binding_model.bind(
                self, order, remote['id'], external_ref=remote.get('name'),
                external_write_date=self._parse_datetime(remote.get('updated_at')))
            created += 1
        return {
            'record_count': len(remote_orders),
            'created_count': created,
            'updated_count': updated,
            'skipped_count': skipped,
        }

    def _shopify_order_partner(self, remote):
        binding_model = self.env['dotbd.ecommerce.binding']
        customer = remote.get('customer') or {}
        if customer.get('id'):
            partner = binding_model.find_odoo_record(self, 'res.partner', customer['id'])
            if partner:
                return partner
        email = customer.get('email') or remote.get('email')
        if email:
            partner = self.env['res.partner'].search([('email', '=ilike', email)], limit=1)
            if partner:
                return partner
        if not customer:
            return self.env['res.partner'].browse()
        partner = self.env['res.partner'].create(self._shopify_customer_values(customer))
        if customer.get('id'):
            binding_model.bind(self, partner, customer['id'], external_ref=email)
        return partner

    def _shopify_line_product(self, line):
        binding_model = self.env['dotbd.ecommerce.binding']
        template = binding_model.find_odoo_record(
            self, 'product.template', line.get('product_id'))
        if template:
            return template.product_variant_id
        sku = line.get('sku')
        if sku:
            variant = self.env['product.product'].search(
                [('default_code', '=', sku)], limit=1)
            if variant:
                return variant
        if not line.get('title'):
            return self.env['product.product'].browse()
        template = self.env['product.template'].create({
            'name': line['title'],
            'default_code': sku or False,
            'type': 'consu',
            'list_price': self._to_float(line.get('price')),
            'categ_id': self.product_categ_id.id or False,
        })
        if line.get('product_id'):
            binding_model.bind(self, template, line['product_id'], external_ref=sku)
        return template.product_variant_id

    # ---------------------------------------------------------------- shared --
    @api.model
    def _to_float(self, value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    def _line_unit_price(self, line):
        """WooCommerce gives per-line totals, not a unit price.

        ``total`` is what was actually charged for the line, after any coupon
        applied to it; ``subtotal`` is the pre-discount amount. Preferring
        subtotal here would silently drop the coupon's effect on this line
        even after the order-level shipping/fee/coupon-code fix, which is
        exactly the kind of total mismatch this whole change set exists to
        catch — so ``total`` comes first, ``subtotal`` is only a fallback for
        payloads that omit it.
        """
        quantity = self._to_float(line.get('quantity')) or 1.0
        if line.get('price') not in (None, ''):
            return self._to_float(line.get('price'))
        if line.get('total') not in (None, ''):
            return self._to_float(line.get('total')) / quantity
        return self._to_float(line.get('subtotal')) / quantity

    @api.model
    def _strip_html(self, html):
        if not html:
            return False
        from odoo.tools import html2plaintext
        return html2plaintext(html) or False

    @api.model
    def _parse_datetime(self, value):
        """Parse the ISO-8601 timestamps both platforms return.

        Odoo stores naive UTC, so an offset-aware value is converted to UTC and
        the offset dropped. Woo's ``*_gmt`` fields are already UTC but carry no
        offset, so they are kept as they are.
        """
        if not value:
            return False
        try:
            parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        except ValueError:
            return False
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed

    def _find_country(self, code):
        if not code:
            return self.env['res.country'].browse()
        return self.env['res.country'].search([('code', '=', code.upper())], limit=1)

    def _pricelist_for_currency(self, code):
        """Pricelist to put on an imported order, so it carries the shop currency.

        `sale.order.currency_id` is computed from `pricelist_id` and stored, so
        writing the currency directly is silently dropped — the order would keep
        the company currency while showing the shop's amounts. Explicit backend
        pricelist wins; otherwise the first pricelist in the shop's currency.
        Returning an empty recordset leaves Odoo's own default in place, and
        _check_order_currency() records the mismatch in the sync log.
        """
        if self.pricelist_id:
            return self.pricelist_id
        currency = self._find_currency(code)
        if not currency:
            return self.env['product.pricelist'].browse()
        return self.env['product.pricelist'].search([
            ('currency_id', '=', currency.id),
            '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
        ], limit=1)

    def _check_order_currency(self, order, code):
        """Flag an order that did not end up in the shop's currency.

        Same reasoning as _woo_check_order_total: the amounts are right as
        numbers but would be read in the wrong currency, which is worse than a
        visible warning. Happens when no pricelist exists in the shop currency.
        """
        currency = self._find_currency(code)
        if not currency or not order.currency_id or order.currency_id == currency:
            return
        order.message_post(body=_(
            'This order was imported in %(got)s but the shop charges %(want)s. '
            'Its totals are the shop amounts and are NOT converted. Set a '
            '%(want)s pricelist on the "%(backend)s" backend (or create one) '
            'and re-import.',
            got=order.currency_id.name, want=currency.name, backend=self.name))

    def _find_currency(self, code):
        if not code:
            return self.env['res.currency'].browse()
        return self.env['res.currency'].with_context(active_test=False).search(
            [('name', '=', code.upper())], limit=1)

    # ------------------------------------------------------------- actions ---
    def action_view_bindings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('External IDs'),
            'res_model': 'dotbd.ecommerce.binding',
            'view_mode': 'list,form',
            'domain': [('backend_id', '=', self.id)],
            'context': {'default_backend_id': self.id},
        }

    def action_view_logs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sync Logs'),
            'res_model': 'dotbd.ecommerce.log',
            'view_mode': 'list,form',
            'domain': [('backend_id', '=', self.id)],
            'context': {'default_backend_id': self.id},
        }
