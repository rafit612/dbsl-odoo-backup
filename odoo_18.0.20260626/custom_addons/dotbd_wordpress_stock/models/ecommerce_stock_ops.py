# -*- coding: utf-8 -*-
"""Stock options on top of the scheduled push:

* **Real time** — every stock movement (a delivery, a receipt, an inventory
  count, a reservation) queues one "push stock" job per shop; the job sends
  only the quantities that changed, seconds later, and waits while the shop
  is offline.
* **Push selected products** — from the product list.
* **Import stock from the shop** — the shop's quantities become Odoo's on hand
  in a chosen warehouse (first go-live, or a shop that was the master).
* **All companies** — one shop selling the stock of every company.
* **Smart warehouse** — a shop order is shipped from the warehouse whose ZIP
  range covers the address, and that has every item in stock.
* **Tracking both ways** — Odoo's tracking number is kept on the order (and a
  filter finds shipped orders without one); a tracking number added on the
  shop (by a shipment-tracking plugin) comes to Odoo, and an order completed
  on the shop can validate its delivery.
"""
import logging
import re

import psycopg2.errors

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.dotbd_wordpress_connector.models.ecommerce_backend import in_shop_company
from odoo.addons.dotbd_wordpress_connector.tools.woocommerce_api import WooCommerceUnavailable

_logger = logging.getLogger(__name__)


class EcommerceWarehouseRule(models.Model):
    _name = 'dotbd.ecommerce.warehouse.rule'
    _description = 'Shop Order Warehouse Rule'
    _order = 'backend_id, sequence, id'

    backend_id = fields.Many2one('dotbd.ecommerce.backend', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True)
    sequence = fields.Integer(default=10)
    country_ids = fields.Many2many('res.country', string='Countries',
                                   help="Empty: any country.")
    zip_from = fields.Char(string='ZIP From')
    zip_to = fields.Char(string='ZIP To')
    warehouse_id = fields.Many2one('stock.warehouse', string='Ship From', required=True)

    @staticmethod
    def _norm(value):
        return re.sub(r'\s+', '', value or '').upper()

    def _matches(self, country, zip_code):
        self.ensure_one()
        if self.country_ids and country not in self.country_ids:
            return False
        code, low, high = self._norm(zip_code), self._norm(self.zip_from), self._norm(self.zip_to)
        if not (low or high):
            return True
        if not code:
            return False
        if all(v.isdigit() for v in (code, low or '0', high or '0')):
            return (not low or int(code) >= int(low)) and (not high or int(code) <= int(high))
        # Alphanumeric postcodes (SW1A 1AA, K1A 0B1): compare by prefix, so
        # "SW1" to "SW9" covers every SW1…–SW9… code.
        return ((not low or code[:len(low)] >= low)
                and (not high or code[:len(high)] <= high))


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    stock_realtime = fields.Boolean(
        string='Push Stock on Every Movement', default=True,
        help="Each stock movement (delivery, receipt, count, reservation) "
             "sends the changed quantities to the shop within seconds, "
             "through the sync queue. Off: only the scheduled push.")
    stock_all_companies = fields.Boolean(
        string='Stock of All Companies',
        help="Publish the stock of every company's warehouses on this shop "
             "(one shop selling the group's combined stock). Off: only this "
             "shop's company.")
    stock_import_warehouse_id = fields.Many2one(
        'stock.warehouse', string='Import Shop Stock Into',
        help="Warehouse that Import Stock from Shop sets the shop's quantities in.")
    warehouse_rule_ids = fields.One2many('dotbd.ecommerce.warehouse.rule', 'backend_id',
                                         string='Warehouse Rules')
    warehouse_by_stock = fields.Boolean(
        string='Prefer a Warehouse With Stock',
        help="Ship a shop order from the first warehouse (matching rules "
             "first) that has every item in stock.")
    tracking_meta_key = fields.Char(
        string='Tracking Number Meta Key', default='_wc_shipment_tracking_items',
        help="Order meta key a shipment-tracking plugin stores the tracking "
             "number in. _wc_shipment_tracking_items (WooCommerce Shipment "
             "Tracking, Advanced Shipment Tracking) or a plain key such as "
             "_tracking_number.")
    shop_completed_validates = fields.Boolean(
        string='Validate Delivery When Completed on the Shop',
        help="For shops that fulfil outside Odoo: an order marked Completed on "
             "the shop validates its open delivery in Odoo.")

    # ------------------------------------------------------------- real time --
    def _get_job_handlers(self):
        handlers = super()._get_job_handlers()
        if handlers:
            handlers['stock_push'] = self._woo_job_push_stock
        return handlers

    def _woo_stock_lock(self):
        """One stock push (or stock import) per shop at a time. They all write
        the same "last sent" rows: two at once abort each other. A button
        waits its turn; the scheduled push and the queued job (context
        ecommerce_stock_try_lock) do not wait — they are retried."""
        key = 'dotbd_wordpress_stock_%s' % self.id
        if self.env.context.get('ecommerce_stock_try_lock'):
            self.env.cr.execute('SELECT pg_try_advisory_xact_lock(hashtext(%s))', [key])
            if not self.env.cr.fetchone()[0]:
                raise WooCommerceUnavailable(_('Another stock push for %s is running.', self.name))
        else:
            self.env.cr.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', [key])

    def _woo_job_push_stock(self, backend_id, queue_line=None):
        counters = self.with_context(ecommerce_stock_try_lock=True)._woo_push_stock(only_changed=True)
        if counters['record_count']:
            self.env['dotbd.ecommerce.log'].start(self, 'stock_export').finish('done', None, counters)
        return counters

    @api.model
    def _ecommerce_stock_changed(self, products):
        """Queue one push per shop that sells any of `products` (deduplicated:
        a hundred moves in one transfer make one job)."""
        products = products.filtered('is_storable')
        if not products or self.env.context.get('ecommerce_no_stock_push'):
            return
        backends = self._ecommerce_auto_sync_backends('stock_realtime')
        if not backends:
            return
        Binding = self.env['dotbd.ecommerce.binding'].sudo()
        # A kit's components move, not the kit: any bound product may change.
        for backend in backends:
            if Binding.search_count([('backend_id', '=', backend.id), ('active', '=', True),
                                     ('model_name', 'in', ('product.template', 'product.product'))], limit=1):
                backend._enqueue_outbound('stock_push', backend.id, 'stock.push')

    # --------------------------------------------------------- selected push --
    def _woo_push_stock(self, only_changed=False, templates=None):
        self._woo_stock_lock()
        if templates is None:
            return super()._woo_push_stock(only_changed=only_changed)
        return super(EcommerceBackend, self.with_context(
            ecommerce_push_templates=templates.ids))._woo_push_stock(only_changed=only_changed)

    def _woo_bound_products(self):
        simple, variations = super()._woo_bound_products()
        wanted = self.env.context.get('ecommerce_push_templates')

        def keep(variant):
            template = variant.product_tmpl_id
            return not template.ecommerce_exclude and (wanted is None or template.id in wanted)
        simple = [(b, v) for b, v in simple if keep(v)]
        variations = {parent: kept for parent, pairs in variations.items()
                      if (kept := [(b, v) for b, v in pairs if keep(v)])}
        return simple, variations

    # ------------------------------------------------------- all companies --
    def _woo_stock_quantity(self, variant):
        if not self.stock_all_companies or self.stock_export_rule == 'fixed':
            return super()._woo_stock_quantity(variant)
        warehouses = self.stock_warehouse_ids or self.env['stock.warehouse'].sudo().search([])
        companies = self.env['res.company'].sudo().search([])
        variant = variant.sudo().with_context(allowed_company_ids=companies.ids)
        backend = self.with_context(allowed_company_ids=companies.ids)
        qty = variant.with_context(warehouse_id=warehouses.ids)[self.stock_sync_mode or 'free_qty']
        return backend._woo_stock_apply_rules(qty)

    def _woo_stock_apply_rules(self, qty):
        import math
        qty = max(0.0, qty - (self.stock_buffer or 0))
        if self.stock_export_rule == 'percent':
            qty = math.floor(qty * max(0.0, self.stock_percent or 0.0) / 100.0)
        return int(qty) if float(qty).is_integer() else qty

    # ------------------------------------------------------- import stock --
    @in_shop_company
    def action_import_stock(self):
        self.ensure_one()
        if not self.stock_import_warehouse_id:
            raise UserError(_('Choose the warehouse to import the shop stock into first.'))
        return self._notify(self._run('stock_import', self._woo_import_stock))

    def _woo_remote_stock(self, client, simple, variations):
        """{shop id: stock_quantity} as the shop has it now, for the bound
        products and variations that manage their stock."""
        remote_qty = {}
        ids = [int(b.external_id) for b, v in simple]
        for start in range(0, len(ids), 100):
            for remote in client.get_all('products', params={'include': ','.join(map(str, ids[start:start + 100]))}):
                if remote.get('manage_stock') and remote.get('stock_quantity') is not None:
                    remote_qty[str(remote['id'])] = remote['stock_quantity']
        for parent in variations:
            for remote in client.get_all('products/%s/variations' % parent):
                if remote.get('manage_stock') is True and remote.get('stock_quantity') is not None:
                    remote_qty[str(remote['id'])] = remote['stock_quantity']
        return remote_qty

    # -------------------------------------------------------- reconcile ----
    @api.model
    def _cron_reconcile_stock(self):
        """Nightly: compare the shop's stock with Odoo's and correct only what
        differs. The every-movement push sends what changed in Odoo; this also
        catches what changed on the shop's side (an edit in WordPress, a
        restore), without resending every product."""
        Log = self.env['dotbd.ecommerce.log']
        for backend in self.search([('platform', '=', 'woocommerce'), ('state', '=', 'connected')]):
            try:
                with self.env.cr.savepoint():
                    counters = backend.with_company(backend.company_id).with_context(
                        ecommerce_stock_try_lock=True)._woo_reconcile_stock()
            except (WooCommerceUnavailable, psycopg2.errors.SerializationFailure,
                    psycopg2.errors.DeadlockDetected) as exc:
                _logger.info('Nightly stock check for %s skipped: %s', backend.name, exc)
                continue
            except Exception as exc:  # noqa: BLE001 - one bad shop must not stop the rest
                _logger.exception('Nightly stock check failed for shop %s', backend.name)
                Log.start(backend, 'stock_export').finish('error', '%s: %s' % (type(exc).__name__, exc))
                continue
            Log.start(backend, 'stock_export').finish('done', counters.pop('message', None), counters)
        return True

    def _woo_reconcile_stock(self):
        self._woo_stock_lock()
        client = self._get_woo_client()
        simple, variations = self._woo_bound_products()
        remote_qty = self._woo_remote_stock(client, simple, variations)
        drifted = self.env['dotbd.ecommerce.binding']
        for binding, variant in simple + [pair for pairs in variations.values() for pair in pairs]:
            if remote_qty.get(binding.external_id) != self._woo_stock_quantity(variant):
                drifted |= binding
        # Forget what was last sent for those: the push then sends them.
        drifted.write({'last_pushed_qty_set': False})
        counters = self._woo_push_stock(only_changed=True)
        counters['message'] = _('%(n)s of %(total)s quantities differed from the shop and were corrected.',
                                n=len(drifted), total=len(remote_qty))
        return counters

    def _woo_import_stock(self):
        self._woo_stock_lock()
        client = self._get_woo_client()
        simple, variations = super()._woo_bound_products()
        location = self.stock_import_warehouse_id.lot_stock_id
        remote_qty = self._woo_remote_stock(client, simple, variations)
        Quant = self.env['stock.quant'].with_context(inventory_mode=True)
        quants = Quant.browse()
        set_count = same = 0
        pairs = simple + [pair for pairs in variations.values() for pair in pairs]
        for binding, variant in pairs:
            qty = remote_qty.get(binding.external_id)
            if qty is None or not variant.is_storable or variant.product_tmpl_id.ecommerce_exclude:
                continue
            on_hand = variant.with_context(location=location.id).qty_available
            binding.write({'last_pushed_qty': qty, 'last_pushed_qty_set': True})
            if on_hand == qty:
                same += 1
                continue
            quant = Quant._gather(variant, location)[:1]
            if quant:
                quant.inventory_quantity = qty
            else:
                quant = Quant.create({'product_id': variant.id, 'location_id': location.id,
                                      'inventory_quantity': qty})
            quants |= quant
            set_count += 1
        if quants:
            quants.with_context(ecommerce_no_stock_push=True).action_apply_inventory()
        return {'record_count': len(remote_qty), 'created_count': 0,
                'updated_count': set_count, 'skipped_count': same,
                'message': _('Stock set in %s.', self.stock_import_warehouse_id.name)}

    # ------------------------------------------------------- smart warehouse --
    def _woo_order_values(self, remote):
        values = super()._woo_order_values(remote)
        if values and (self.warehouse_rule_ids or self.warehouse_by_stock):
            warehouse = self._woo_pick_warehouse(remote, values.get('order_line') or [])
            if warehouse:
                values['warehouse_id'] = warehouse.id
        return values

    def _woo_pick_warehouse(self, remote, line_commands):
        address = remote.get('shipping') or {}
        if not (address.get('postcode') or address.get('country')):
            address = remote.get('billing') or {}
        country = self._find_country(address.get('country'))
        matching = self.warehouse_rule_ids.filtered(
            lambda r: r._matches(country, address.get('postcode'))).mapped('warehouse_id')
        if not self.warehouse_by_stock:
            return matching[:1]
        needed = {}
        for command in line_commands:
            vals = command[2] if len(command) > 2 and isinstance(command[2], dict) else {}
            product = self.env['product.product'].browse(vals.get('product_id'))
            if product and product.is_storable:
                needed[product] = needed.get(product, 0.0) + (vals.get('product_uom_qty') or 1.0)
        others = (self.stock_warehouse_ids or self.env['stock.warehouse'].search(
            [('company_id', '=', self.company_id.id)])) - matching
        for warehouse in matching | others:
            if all(product.with_context(warehouse_id=warehouse.id).free_qty >= qty
                   for product, qty in needed.items()):
                return warehouse
        return matching[:1]

    # ------------------------------------------------------------- tracking --
    def _woo_tracking_from_meta(self, remote):
        if not self.tracking_meta_key:
            return None
        value = self._woo_meta(remote, self.tracking_meta_key)
        if isinstance(value, list):
            numbers = [item.get('tracking_number') for item in value
                       if isinstance(item, dict) and item.get('tracking_number')]
            return ', '.join(numbers) or None
        return str(value).strip() if value not in (None, '', False) else None

    def _woo_order_updated(self, order, remote):
        super()._woo_order_updated(order, remote)
        tracking = self._woo_tracking_from_meta(remote)
        open_out = order.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel'))
        if tracking and tracking != order.ecommerce_tracking_ref:
            order.ecommerce_tracking_ref = tracking
            if 'carrier_tracking_ref' in open_out._fields:
                open_out.write({'carrier_tracking_ref': tracking})
            order.message_post(body=_('Tracking number from the shop: %s', tracking))
        if remote.get('status') == 'completed' and self.shop_completed_validates and open_out:
            for picking in open_out:
                for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                    move.quantity = move.product_uom_qty
                    move.picked = True
            open_out.with_context(skip_backorder=True, picking_ids_not_to_backorder=open_out.ids,
                                  skip_sms=True, ecommerce_from_shop=True).button_validate()
            order.message_post(body=_('Completed on the shop: delivery %s validated.',
                                      ', '.join(open_out.mapped('name'))))
