# -*- coding: utf-8 -*-
"""A Shopify store connected to Odoo: how to reach it, what to sync, and the
buttons and crons that run the sync. The product / customer / order mapping
lives in shopify_store_products.py, _customers.py and _orders.py."""
import functools
import logging
import time
from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools.shopify_api import (APP_SCOPES, DEFAULT_API_VERSION, ShopifyAPI, ShopifyError, ShopifyUnavailable,
                                 request_token)

_logger = logging.getLogger(__name__)

# (database, store id, client id) → (token, expires at). Shared by the
# workers of one Odoo process; dotbd.shopify.token shares it across processes.
TOKEN_CACHE = {}

# Webhook topics registered by Register Webhooks / Run Automatic Setup.
DEFAULT_TOPICS = [
    'PRODUCTS_CREATE', 'PRODUCTS_UPDATE', 'PRODUCTS_DELETE',
    'CUSTOMERS_CREATE', 'CUSTOMERS_UPDATE',
    'ORDERS_CREATE', 'ORDERS_UPDATED', 'ORDERS_CANCELLED',
    'APP_UNINSTALLED', 'APP_SCOPES_UPDATE',
]
# Topic → (queue resource, how to read the Shopify GID from the body).
TOPIC_RESOURCE = {
    'products': 'product', 'customers': 'customer', 'orders': 'order',
}

SHOP_QUERY = """{ shop { name myshopifyDomain currencyCode ianaTimezone
  plan { displayName } billingAddress { countryCodeV2 } } }"""


def in_store_company(method):
    """Run a button in the store's own company, whatever company the user is
    in: records it creates belong to that company."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        if len(self) == 1 and self.company_id:
            self = self.with_company(self.company_id)
        return method(self, *args, **kwargs)
    return wrapper


class ShopifyStore(models.Model):
    _name = 'dotbd.shopify.store'
    _description = 'Shopify Store'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'sequence, name'

    name = fields.Char(required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 tracking=True)
    state = fields.Selection([('draft', 'Not connected'), ('connected', 'Connected'), ('error', 'Error')],
                             default='draft', required=True, tracking=True, copy=False)

    # ----------------------------------------------------------- connection --
    shop_domain = fields.Char(string='Store Address', required=True, tracking=True,
                              help="your-store.myshopify.com (the address in the Shopify admin URL).")
    auth_mode = fields.Selection([
        ('client_credentials', 'App in my organization (client ID + secret)'),
        ('oauth', 'Install the app (OAuth)'),
    ], string='Connection', default='client_credentials', required=True,
        help="App in my organization: the store and the Dev Dashboard app belong to the same Shopify "
             "organization; Odoo asks for a fresh token itself every 24 hours.\n"
             "Install the app: the merchant installs the app on their store from a link; Shopify "
             "sends Odoo a permanent token.")
    client_id = fields.Char(string='Client ID', groups='dotbd_shopify_connector.group_shopify_manager')
    client_secret = fields.Char(string='Client Secret', groups='dotbd_shopify_connector.group_shopify_manager',
                                help="Also signs every webhook Shopify sends (HMAC-SHA256).")
    access_token = fields.Char(groups='base.group_system', copy=False, readonly=True,
                               help="The permanent token of an OAuth install.")
    granted_scopes = fields.Text(readonly=True, copy=False)
    oauth_state = fields.Char(groups='base.group_system', copy=False)
    api_version = fields.Char(default=DEFAULT_API_VERSION, required=True,
                              help="Shopify Admin API version, e.g. 2026-10.")
    shop_currency_id = fields.Many2one('res.currency', readonly=True)
    shop_plan = fields.Char(readonly=True)
    webhook_base_url = fields.Char(
        string='Public URL Override',
        help="Leave empty: Odoo's own address (web.base.url) is used. Only for an Odoo that Shopify must "
             "reach at another address than the one users open, e.g. a tunnel while testing.")
    public_url = fields.Char(string='Odoo Public URL', compute='_compute_setup_values',
                             help="Where Shopify sends webhooks: Odoo's own address (web.base.url), or the "
                                  "override on the Access tab.")
    # What to paste into the app's version in Shopify's Dev Dashboard (copy buttons on the form).
    setup_app_url = fields.Char(string='App URL', compute='_compute_setup_values')
    setup_redirect_url = fields.Char(string='Allowed Redirection URL', compute='_compute_setup_values')
    setup_scopes = fields.Char(string='Scopes', compute='_compute_setup_values')

    # --------------------------------------------------------------- options --
    responsible_user_id = fields.Many2one('res.users', string='Responsible',
                                          help="Gets the activities: failed jobs, total mismatches.")
    import_from_date = fields.Datetime(string='Import Changes After',
                                       help="The scheduled sync reads records changed after this; "
                                            "stamped after each successful run.")
    queue_retention_days = fields.Integer(string='Keep Finished Jobs (days)', default=30)
    product_categ_id = fields.Many2one('product.category', string='Product Category Root',
                                       help="Shopify product types become categories under this one.")
    product_sync = fields.Selection([('off', 'Off'), ('update', 'Update existing products'),
                                     ('create_update', 'Create and update')],
                                    string='Products Shopify → Odoo', default='create_update', required=True)
    auto_export_products = fields.Boolean(
        string='Send product changes to Shopify', default=True,
        help="A change to a product already on Shopify (name, price, description, …) is sent in seconds.")
    export_new_products = fields.Boolean(
        string='Send new Odoo products to Shopify',
        help="A product created in Odoo (sellable) is created on Shopify too, as Draft.")
    export_status = fields.Selection([('DRAFT', 'Draft'), ('ACTIVE', 'Active')], default='DRAFT',
                                     string='New products arrive as', required=True,
                                     help="Draft lets you review a product on Shopify before it goes on sale.")
    pricelist_id = fields.Many2one('product.pricelist', string='Order Pricelist',
                                   help="Pricelist of imported orders (its currency is the order's).")
    order_currency = fields.Selection([('shop', "Store currency"), ('presentment', "Customer's currency")],
                                      default='shop', required=True, string='Order Currency',
                                      help="Customer's currency: an order paid in EUR is imported in EUR "
                                           "(needs a pricelist in that currency).")
    order_financial_status = fields.Char(
        string='Only Payment Statuses',
        help="Comma-separated Shopify payment statuses to import, e.g. PAID,PARTIALLY_PAID,PENDING. "
             "Empty: all.")
    order_fulfillment_status = fields.Char(
        string='Only Fulfilment Statuses',
        help="Comma-separated, e.g. UNFULFILLED,PARTIALLY_FULFILLED. Empty: all.")
    shipping_product_id = fields.Many2one(
        'product.product', string='Shipping Product',
        default=lambda self: self.env.ref('dotbd_shopify_connector.product_shopify_shipping',
                                          raise_if_not_found=False))
    discount_product_id = fields.Many2one(
        'product.product', string='Discount Product',
        default=lambda self: self.env.ref('dotbd_shopify_connector.product_shopify_discount',
                                          raise_if_not_found=False))
    sync_cancel_to_shopify = fields.Boolean(string='Cancel on Shopify too', default=True,
                                            help="Cancelling a Shopify order in Odoo cancels it on Shopify.")
    cancel_refunds_payment = fields.Boolean(
        string='Refund the Payment on Cancel',
        help="When an order cancelled in Odoo is cancelled on Shopify, Shopify also refunds the payment to the "
             "customer's original payment method. Off: the order is cancelled and the money stays; refund it "
             "with a credit note when you choose.")
    customer_match = fields.Selection([('email', 'E-mail'), ('email_phone', 'E-mail, then phone')],
                                      default='email_phone', required=True, string='Match Customers By')

    webhook_ids = fields.One2many('dotbd.shopify.webhook', 'store_id', string='Webhooks')
    binding_count = fields.Integer(compute='_compute_counts')
    queue_count = fields.Integer(compute='_compute_counts')
    log_count = fields.Integer(compute='_compute_counts')

    _domain_uniq = models.Constraint('unique(shop_domain, company_id)',
                                     'This Shopify store is already connected in this company.')

    def _compute_counts(self):
        for store in self:
            store.binding_count = self.env['dotbd.shopify.binding'].search_count([('store_id', '=', store.id)])
            store.queue_count = self.env['dotbd.shopify.queue.line'].search_count(
                [('store_id', '=', store.id), ('state', 'in', ('pending', 'failed'))])
            store.log_count = self.env['dotbd.shopify.log'].search_count([('store_id', '=', store.id)])

    @api.onchange('shop_domain')
    def _onchange_shop_domain(self):
        if self.shop_domain:
            self.shop_domain = self._clean_domain(self.shop_domain)

    @api.model
    def _clean_domain(self, value):
        value = (value or '').strip().lower().replace('https://', '').replace('http://', '').strip('/')
        value = value.split('/')[0]
        if value and '.' not in value:
            value += '.myshopify.com'
        return value

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('shop_domain'):
                vals['shop_domain'] = self._clean_domain(vals['shop_domain'])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('shop_domain'):
            vals['shop_domain'] = self._clean_domain(vals['shop_domain'])
        if {'client_id', 'client_secret', 'shop_domain'} & set(vals):
            vals.setdefault('state', 'draft')
            vals.update(access_token=False)
            return super(ShopifyStore, self.sudo()).write(vals)
        return super().write(vals)

    # ---------------------------------------------------------------- client --
    def _token(self, force=False):
        """A valid access token: the stored OAuth one, or a client-credentials
        token, asking Shopify for a new one 5 minutes before the old one
        expires.

        A client-credentials token is kept in memory and in its own table
        (dotbd.shopify.token), written in a separate short transaction: it
        survives a sync that rolls back, other workers reuse it, and the
        store row itself is never written from two transactions at once (a
        sync writing the store while a token refresh does would abort with a
        serialization failure)."""
        self.ensure_one()
        store = self.sudo()
        if store.auth_mode == 'oauth':
            if not store.access_token:
                raise UserError(_('Store %s is not installed yet: use Install App.', self.name))
            return store.access_token
        if not (store.client_id and store.client_secret):
            raise UserError(_('Set the Client ID and Client Secret of store %s.', self.name))
        key = (self.env.cr.dbname, self.id, store.client_id)
        soon = fields.Datetime.now() + timedelta(minutes=5)
        if not force:
            cached = TOKEN_CACHE.get(key)
            if cached and cached[1] > soon:
                return cached[0]
            saved = self.env['dotbd.shopify.token']._read_latest(self.id, store.client_id)
            if saved and saved[1] > soon:
                TOKEN_CACHE[key] = saved
                return saved[0]
        token, expires_in, scope = request_token(store.shop_domain, store.client_id, store.client_secret)
        expires = fields.Datetime.now() + timedelta(seconds=expires_in or 86400)
        TOKEN_CACHE[key] = (token, expires)
        self.env['dotbd.shopify.token']._save(self.id, store.client_id, token, expires, scope)
        return token

    def _forget_token(self):
        """Drop the cached client-credentials token (scopes changed)."""
        for key in [k for k in TOKEN_CACHE if k[0] == self.env.cr.dbname and k[1] == self.id]:
            TOKEN_CACHE.pop(key, None)
        self.env['dotbd.shopify.token'].sudo().search([('store_id', '=', self.id)]).unlink()

    def _client(self):
        self.ensure_one()
        return ShopifyAPI(self.shop_domain, self._token, api_version=self.api_version)

    @api.depends('webhook_base_url')
    def _compute_setup_values(self):
        for store in self:
            base = store._public_base()
            store.public_url = base
            store.setup_app_url = '%s/odoo' % base
            store.setup_redirect_url = store._oauth_redirect_uri()
            store.setup_scopes = APP_SCOPES

    def _public_base(self):
        return (self.webhook_base_url or self.get_base_url()).rstrip('/')

    def _oauth_redirect_uri(self):
        return '%s/dotbd_shopify/oauth/callback' % self._public_base()

    def action_install_app(self):
        """OAuth: send the user to Shopify to install the app on the store;
        Shopify sends them back to /dotbd_shopify/oauth/callback."""
        self.ensure_one()
        if not (self.sudo().client_id and self.sudo().client_secret):
            raise UserError(_('Set the Client ID and Client Secret of the app first.'))
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/dotbd_shopify/oauth/start/%s' % self.id}

    def _webhook_address(self):
        base = self._public_base()
        if not base.startswith('https://'):
            raise UserError(_('Shopify sends webhooks to https addresses only, and this Odoo is at %s. '
                              'Open Odoo at its https address (its web.base.url follows), or set the '
                              'Public URL Override on the Access tab.', base))
        return '%s/dotbd_shopify/webhook/%s' % (base, self.id)

    # ----------------------------------------------------------------- runs --
    @staticmethod
    def _notify(title, message, kind='success', reload=True):
        params = {'title': title, 'message': message, 'type': kind, 'sticky': kind != 'success'}
        if reload:
            params['next'] = {'type': 'ir.actions.client', 'tag': 'soft_reload'}
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': params}

    def _run(self, operation, method, *args, **kwargs):
        """Run one sync step with a log row: counters on success, the error
        (and state Error for a connection problem) on failure."""
        self.ensure_one()
        log = self.env['dotbd.shopify.log'].create({'store_id': self.id, 'operation': operation})
        try:
            with self.env.cr.savepoint():
                counters = method(*args, **kwargs) or {}
        except (ShopifyError, UserError) as exc:
            log.write({'state': 'failed', 'date_end': fields.Datetime.now(), 'message': str(exc)})
            if isinstance(exc, ShopifyError) and exc.status in (401, 403):
                self.state = 'error'
            raise UserError(_('%(op)s failed: %(err)s',
                              op=dict(log._fields['operation'].selection)[operation], err=exc)) from exc
        log.write(dict({k: v for k, v in counters.items() if k in log._fields}, state='done',
                       date_end=fields.Datetime.now()))
        return log

    def _log_notice(self, log, title):
        parts = [_('%s read', log.record_count)]
        for label, value in ((_('created'), log.created_count), (_('updated'), log.updated_count),
                             (_('skipped'), log.skipped_count)):
            if value:
                parts.append('%s %s' % (value, label))
        message = ', '.join(parts) + ('. ' + log.message if log.message else '.')
        return self._notify(title, message)

    @in_store_company
    def action_test_connection(self):
        self.ensure_one()
        log = self._run('connection', self._check_connection)
        return self._notify(_('Connected'), log.message)

    def _check_connection(self):
        if self.auth_mode == 'client_credentials':
            self._token(force=True)      # the credentials themselves, not a cached token
        return self._read_shop()

    def _read_shop(self):
        shop = self._client().query(SHOP_QUERY)['shop']
        currency = self.env['res.currency'].with_context(active_test=False).search(
            [('name', '=', shop['currencyCode'])], limit=1)
        saved = self.env['dotbd.shopify.token']._read_latest(self.id, self.sudo().client_id)
        if saved and saved[2]:
            self.granted_scopes = saved[2]
        self.write({'state': 'connected', 'shop_currency_id': currency.id,
                    'shop_plan': (shop.get('plan') or {}).get('displayName')})
        return {'message': _('%(name)s (%(domain)s), %(plan)s, currency %(cur)s.',
                             name=shop['name'], domain=shop['myshopifyDomain'],
                             plan=self.shop_plan or '-', cur=shop['currencyCode'])}

    # ------------------------------------------------------------- webhooks --
    @in_store_company
    def action_register_webhooks(self):
        self.ensure_one()
        log = self._run('webhook', self._register_webhooks)
        return self._notify(_('Webhooks'), log.message)

    def _register_webhooks(self, topics=None):
        Webhook = self.env['dotbd.shopify.webhook']
        address = self._webhook_address()
        created = 0
        for topic in topics or self._default_topics():
            hook = Webhook.search([('store_id', '=', self.id), ('topic', '=', topic)], limit=1) \
                or Webhook.create({'store_id': self.id, 'topic': topic})
            if hook.state == 'paused':
                continue
            if hook.subscription_gid and hook.address == address:
                continue
            hook._unsubscribe()
            hook._subscribe()
            created += 1
        return {'record_count': len(self.webhook_ids), 'created_count': created,
                'message': _('%(n)s topics, sent to %(url)s', n=len(self.webhook_ids), url=address)}

    def _default_topics(self):
        return list(DEFAULT_TOPICS)

    # -------------------------------------------------------- automatic setup --
    def _auto_setup_steps(self):
        """(label, callable) run in order by Run Automatic Setup. Bridge
        modules add their own steps (locations, taxes, payment gateways)."""
        return [(_('Test connection'), self._check_connection),
                (_('Register webhooks'), self._register_webhooks),
                (_('Turn on automatic sync'), self._turn_on_auto_sync)]

    @in_store_company
    def action_auto_setup(self):
        self.ensure_one()
        lines, failed = [], False
        for label, step in self._auto_setup_steps():
            try:
                with self.env.cr.savepoint():
                    result = step() or {}
                lines.append('✔ %s%s' % (label, (': ' + result['message']) if result.get('message') else ''))
            except (ShopifyError, UserError) as exc:
                failed = True
                lines.append('✘ %s: %s' % (label, exc))
        self.message_post(body=Markup('%s<br/>%s') % (_('Automatic setup:'), Markup('<br/>').join(lines)))
        self.env['dotbd.shopify.log'].create({'store_id': self.id, 'operation': 'setup',
                                              'state': 'failed' if failed else 'done',
                                              'date_end': fields.Datetime.now(), 'message': '\n'.join(lines)})
        return self._notify(_('Automatic setup'), '\n'.join(lines), 'warning' if failed else 'success')

    def _auto_sync_crons(self):
        return self.env.ref('dotbd_shopify_connector.ir_cron_shopify_sync') \
            | self.env.ref('dotbd_shopify_connector.ir_cron_shopify_process_queue')

    def _turn_on_auto_sync(self):
        self._auto_sync_crons().sudo().write({'active': True})
        return {'message': _('scheduled sync and job worker on')}

    # --------------------------------------------------------------- queue --
    def _get_job_handlers(self):
        """Queue resource → handler(resource_id[, queue_line])."""
        return {
            'product': self._job_import_product,
            'product_delete': self._job_product_deleted,
            'customer': self._job_import_customer,
            'order': self._job_import_order,
            'product_export': self._job_export_product,
            'order_cancel': self._job_cancel_order,
        }

    def _enqueue_outbound(self, resource, record_id, topic):
        """Queue an Odoo → Shopify job. One pending job per record: a second
        change while the first waits reuses it (the job reads the record
        when it runs)."""
        Queue = self.env['dotbd.shopify.queue.line']
        pending = Queue.search([('store_id', '=', self.id), ('resource', '=', resource),
                                ('resource_id', '=', str(record_id)), ('state', '=', 'pending')], limit=1)
        if pending:
            return pending
        key = '%s:%s:%s' % (topic, record_id, time.time_ns())
        return Queue.enqueue(self, topic, resource, record_id, key)

    # ------------------------------------------------------- scheduled sync --
    @api.model
    def _cron_sync(self):
        """Safety net behind the webhooks: import what changed since the last
        run, for every connected store."""
        for store in self.search([('state', '=', 'connected')]):
            store = store.with_company(store.company_id)
            started = fields.Datetime.now()
            try:
                with self.env.cr.savepoint():
                    store._import_changed()
                store.import_from_date = started - timedelta(minutes=5)
            except (ShopifyUnavailable, ShopifyError, UserError) as exc:
                _logger.warning('Shopify scheduled sync of %s failed: %s', store.name, exc)

    def _import_changed(self):
        since = self.import_from_date
        if self.product_sync != 'off':
            self._run('product', self._import_products, since=since)
        self._run('customer', self._import_customers, since=since)
        self._run('order', self._import_orders, since=since)

    # ------------------------------------------------------------ smart buttons --
    def action_view_bindings(self):
        return {'type': 'ir.actions.act_window', 'name': _('Shopify IDs'), 'res_model': 'dotbd.shopify.binding',
                'view_mode': 'list,form', 'domain': [('store_id', '=', self.id)]}

    def action_view_queue(self):
        return {'type': 'ir.actions.act_window', 'name': _('Sync Queue'), 'res_model': 'dotbd.shopify.queue.line',
                'view_mode': 'list,form', 'domain': [('store_id', '=', self.id)]}

    def action_view_logs(self):
        return {'type': 'ir.actions.act_window', 'name': _('Sync Logs'), 'res_model': 'dotbd.shopify.log',
                'view_mode': 'list,form', 'domain': [('store_id', '=', self.id)]}
