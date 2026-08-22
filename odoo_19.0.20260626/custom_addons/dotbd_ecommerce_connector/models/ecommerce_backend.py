# -*- coding: utf-8 -*-
"""One record per online shop, plus the sync entry points."""
import logging
from datetime import datetime, timezone

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..tools.shopify_api import DEFAULT_API_VERSION, ShopifyAPI, ShopifyError
from ..tools.woocommerce_api import WooCommerceAPI, WooCommerceError

_logger = logging.getLogger(__name__)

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
    _inherit = ['mail.thread']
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
    woo_consumer_key = fields.Char(string='Consumer Key', copy=False)
    woo_consumer_secret = fields.Char(string='Consumer Secret', copy=False)
    shopify_access_token = fields.Char(string='Admin API Access Token', copy=False)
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

    # ---- statistics ---------------------------------------------------------
    binding_count = fields.Integer(compute='_compute_counts')
    log_count = fields.Integer(compute='_compute_counts')
    last_sync_date = fields.Datetime(readonly=True, copy=False)

    _sql_constraints = [
        ('name_company_uniq', 'unique(name, company_id)',
         'A backend with this name already exists for this company.'),
    ]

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
        binding_model = self.env['dotbd.ecommerce.binding']
        params = {'status': 'publish'}
        params.update(self._woo_modified_after_param())
        remote_products = client.get_all('products', params=params)

        created = updated = skipped = 0
        for remote in remote_products:
            if remote.get('type') == 'variable':
                # Variants need attribute mapping; handled per parent below.
                skipped += 1
                continue
            values = self._woo_product_values(remote)
            product = binding_model.find_odoo_record(
                self, 'product.template', remote['id'])
            if product:
                product.write(values)
                updated += 1
            else:
                product = self.env['product.template'].create(values)
                created += 1
            binding_model.bind(
                self, product, remote['id'],
                external_ref=remote.get('sku') or remote.get('slug'),
                external_write_date=self._parse_datetime(remote.get('date_modified_gmt')))
        return {
            'record_count': len(remote_products),
            'created_count': created,
            'updated_count': updated,
            'skipped_count': skipped,
            'message': _('%s variable products skipped (variants are not mapped yet).',
                         skipped) if skipped else None,
        }

    def _woo_product_values(self, remote):
        """WooCommerce product payload -> product.template values."""
        return {
            'name': remote.get('name') or _('Unnamed product'),
            'default_code': remote.get('sku') or False,
            'list_price': self._to_float(remote.get('regular_price')),
            'standard_price': self._to_float(remote.get('purchase_price')),
            'description_sale': self._strip_html(remote.get('short_description')),
            'type': 'consu',
            'sale_ok': True,
            'purchase_ok': True,
            'categ_id': self.product_categ_id.id or False,
            'company_id': False,  # shared, so every company can sell it
            'weight': self._to_float(remote.get('weight')),
            'active': remote.get('status') != 'trash',
        }

    def _woo_import_customers(self):
        client = self._get_woo_client()
        binding_model = self.env['dotbd.ecommerce.binding']
        params = self._woo_modified_after_param()
        remote_customers = client.get_all('customers', params=params)

        created = updated = 0
        for remote in remote_customers:
            values = self._woo_customer_values(remote)
            partner = binding_model.find_odoo_record(self, 'res.partner', remote['id'])
            if partner:
                partner.write(values)
                updated += 1
            else:
                partner = self.env['res.partner'].create(values)
                created += 1
            binding_model.bind(
                self, partner, remote['id'],
                external_ref=remote.get('email'),
                external_write_date=self._parse_datetime(remote.get('date_modified_gmt')))
        return {
            'record_count': len(remote_customers),
            'created_count': created,
            'updated_count': updated,
        }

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
            'company_type': 'company' if billing.get('company') else 'person',
            'customer_rank': 1,
        }

    def _woo_import_orders(self):
        client = self._get_woo_client()
        binding_model = self.env['dotbd.ecommerce.binding']
        params = {'status': 'any'}
        params.update(self._woo_modified_after_param())
        remote_orders = client.get_all('orders', params=params)

        created = updated = skipped = 0
        for remote in remote_orders:
            order = binding_model.find_odoo_record(self, 'sale.order', remote['id'])
            if order:
                # Never rewrite a confirmed order behind the user's back; only
                # the state is worth following after the first import.
                self._woo_sync_order_state(order, remote)
                updated += 1
                continue
            values = self._woo_order_values(remote)
            if not values:
                skipped += 1
                continue
            order = self.env['sale.order'].create(values)
            binding_model.bind(
                self, order, remote['id'],
                external_ref=remote.get('number'),
                external_write_date=self._parse_datetime(remote.get('date_modified_gmt')))
            self._woo_sync_order_state(order, remote)
            created += 1
        return {
            'record_count': len(remote_orders),
            'created_count': created,
            'updated_count': updated,
            'skipped_count': skipped,
        }

    def _woo_order_values(self, remote):
        partner = self._woo_order_partner(remote)
        if not partner:
            return {}
        lines = []
        for line in remote.get('line_items') or []:
            product = self._woo_line_product(line)
            if not product:
                continue
            lines.append((0, 0, {
                'product_id': product.id,
                'name': line.get('name') or product.display_name,
                'product_uom_qty': self._to_float(line.get('quantity')) or 1.0,
                'price_unit': self._line_unit_price(line),
            }))
        values = {
            'partner_id': partner.id,
            'origin': '%s #%s' % (self.name, remote.get('number') or remote.get('id')),
            'client_order_ref': remote.get('number') or False,
            'date_order': self._parse_datetime(remote.get('date_created_gmt')) or fields.Datetime.now(),
            'order_line': lines,
            'company_id': self.company_id.id,
        }
        if self.team_id:
            values['team_id'] = self.team_id.id
        currency = self._find_currency(remote.get('currency'))
        if currency:
            values['currency_id'] = currency.id
        return values

    def _woo_order_partner(self, remote):
        """Bound customer, or a partner built from the order's billing block."""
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
        """Bound product for an order line, created on the fly when missing."""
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
        if not line.get('name'):
            return self.env['product.product'].browse()
        template = self.env['product.template'].create({
            'name': line['name'],
            'default_code': sku or False,
            'type': 'consu',
            'list_price': self._line_unit_price(line),
            'categ_id': self.product_categ_id.id or False,
        })
        if line.get('product_id'):
            binding_model.bind(self, template, line['product_id'], external_ref=sku)
        return template.product_variant_id

    def _woo_sync_order_state(self, order, remote):
        target = WOO_ORDER_STATE.get(remote.get('status'), 'draft')
        if target == 'sale' and order.state in ('draft', 'sent'):
            order.action_confirm()
        elif target == 'cancel' and order.state != 'cancel':
            order.with_context(disable_cancel_warning=True)._action_cancel()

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
            order = self.env['sale.order'].create({
                'partner_id': partner.id,
                'origin': '%s %s' % (self.name, remote.get('name') or remote.get('id')),
                'client_order_ref': remote.get('name') or False,
                'date_order': self._parse_datetime(remote.get('created_at')) or fields.Datetime.now(),
                'order_line': lines,
                'company_id': self.company_id.id,
            })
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
        """Woo gives the line total, not the unit price, for discounted lines."""
        quantity = self._to_float(line.get('quantity')) or 1.0
        if line.get('price') not in (None, ''):
            return self._to_float(line.get('price'))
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
