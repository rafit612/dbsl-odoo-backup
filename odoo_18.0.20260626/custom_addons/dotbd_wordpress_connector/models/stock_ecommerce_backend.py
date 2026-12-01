# -*- coding: utf-8 -*-
"""Push Odoo stock levels and prices to WooCommerce.

Pull (import) is the core module's job; this bridge only ever pushes. Every
push sends the CURRENT absolute quantity/price for every bound product — no
per-product change-tracking (a "last pushed" comparison) yet, so a push
always sends a full, safe snapshot rather than a delta. WooCommerce's own
`stock_quantity`/`regular_price` writes are themselves absolute values, so
resending an unchanged number is harmless, just not free — tracking what
actually changed is a later optimisation, not a correctness requirement.
"""
import logging
import math

import psycopg2.errors

from odoo import _, api, fields, models

from odoo.addons.dotbd_wordpress_connector.models.ecommerce_backend import in_shop_company
from odoo.exceptions import UserError
from odoo.addons.dotbd_wordpress_connector.tools.woocommerce_api import WooCommerceUnavailable

_logger = logging.getLogger(__name__)

# WooCommerce caps a single products/batch (or variations/batch) request at
# 100 items (`woocommerce_rest_batch_items_limit`, default 100).
WOO_BATCH_SIZE = 100


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    def _woo_product_values(self, remote, template=None):
        """Mark every imported WooCommerce product as storable.

        Since Odoo 17, `type='consu'` (set by the core module, which does not
        depend on `stock` and so has no reason to know this) no longer makes
        a product stock-tracked — that is now the separate `is_storable`
        boolean added by the `stock` module, defaulting to False. Without
        this override, every WooCommerce-imported product would have
        `is_storable=False`, `free_qty`/`qty_available` would always compute
        to 0, and a stock push would silently send zero for everything.
        This runs on both create AND write (re-import), so a product created
        before this bridge was installed is corrected on its next sync too.
        """
        values = super()._woo_product_values(remote, template=template)
        if self.platform == 'woocommerce' and not (template and template.is_storable):
            # A product already moved in stock keeps its tracking: Odoo 18
            # refuses the change once it is reserved or used, and changing it
            # then would rewrite history anyway.
            used = template and self.env['stock.move.line'].sudo().search_count([
                ('product_id', 'in', template.with_context(active_test=False).product_variant_ids.ids),
                ('state', 'not in', ('draft', 'cancel'))], limit=1)
            if not used:
                values['is_storable'] = True
        return values

    stock_sync_mode = fields.Selection([
        ('free_qty', 'Free to Use'),
        ('qty_available', 'On Hand'),
        ('virtual_available', 'Forecasted'),
    ], string='Quantity to Publish', default='free_qty', required=True,
        help="Which Odoo quantity is sent to WooCommerce's stock_quantity.")
    shipped_status = fields.Selection([
        ('completed', 'Mark the shop order Completed'),
        ('none', 'Leave the shop status as it is'),
    ], string='When Shipped in Odoo', default='completed', required=True,
        help="When the last delivery of a shop order is validated in Odoo: set the "
             "shop order to Completed and tell the customer (carrier, tracking "
             "reference), or only add a note.")
    stock_export_rule = fields.Selection([
        ('real', 'Real quantity'),
        ('percent', 'A percentage of it'),
        ('fixed', 'A fixed quantity'),
    ], string='Stock to Show', default='real', required=True,
        help="Real: the quantity above. Percentage: only that share of it "
             "(keep some stock back for other channels). Fixed: always the "
             "same number, e.g. for made-to-order or untracked products.")
    stock_percent = fields.Float(string='Percentage', default=100.0)
    stock_fixed_qty = fields.Integer(string='Fixed Quantity', default=0)
    stock_warehouse_ids = fields.Many2many(
        'stock.warehouse', string='Warehouses',
        help="Only these warehouses count towards the pushed quantity. "
             "Empty means every warehouse of the shop's company.")
    stock_buffer = fields.Integer(
        string='Safety Buffer', default=0,
        help="Subtracted from the computed quantity before it is sent, and "
             "never pushed below zero — keeps a few units back from being "
             "sold on the shop.")
    price_pricelist_id = fields.Many2one(
        'product.pricelist', string='Regular Price List',
        help="Regular price sent to WooCommerce's regular_price. Empty uses "
             "the product's own sale price (list_price).")
    price_sale_pricelist_id = fields.Many2one(
        'product.pricelist', string='Sale Price List',
        help="Optional. Sent as WooCommerce's sale_price only where it "
             "computes lower than the regular price.")

    # ------------------------------------------------------------ actions ---
    @in_shop_company
    def action_push_stock(self):
        self.ensure_one()
        return self._notify(self._run('stock_export', self._woo_push_stock))

    @api.model
    def _cron_push_stock(self):
        """Scheduled stock push for every connected WooCommerce shop. One
        shop failing (shop down, bad key) is logged and never stops the rest;
        its sync log already records the error."""
        backends = self.search([('platform', '=', 'woocommerce'), ('state', '=', 'connected')])
        Log = self.env['dotbd.ecommerce.log']
        for backend in backends:
            try:
                # Own savepoint: a write conflict with a concurrent import
                # (same binding rows) skips this shop this round, not the job.
                with self.env.cr.savepoint():
                    counters = backend.with_company(backend.company_id).with_context(
                        ecommerce_stock_try_lock=True)._woo_push_stock(only_changed=True)
            except (WooCommerceUnavailable, psycopg2.errors.SerializationFailure,
                    psycopg2.errors.DeadlockDetected) as exc:
                # Shop offline, another push of this shop running, or a write
                # conflict: the next round (or that push) covers it.
                _logger.info('Scheduled stock push for %s skipped: %s', backend.name, exc)
                continue
            except Exception as exc:  # noqa: BLE001 - one bad shop must not stop the rest
                _logger.exception('Scheduled stock push failed for shop %s', backend.name)
                Log.start(backend, 'stock_export').finish('error', '%s: %s' % (type(exc).__name__, exc))
                continue
            if counters['record_count']:   # a quiet minute leaves no log row
                Log.start(backend, 'stock_export').finish('done', None, counters)
        return True

    @in_shop_company
    def action_push_prices(self):
        self.ensure_one()
        return self._notify(self._run('price_export', self._woo_push_prices))

    # -------------------------------------------------------------- stock ---
    def _woo_check_woocommerce(self):
        if self.platform != 'woocommerce':
            raise UserError(_('Stock and price push are implemented for WooCommerce shops only.'))

    def _woo_bound_products(self):
        """(template external id by template id, {parent ext id: [(binding, variant)]})
        for every active binding of this backend — the shared lookup both
        stock and price push need to know which WooCommerce endpoint (the
        parent product, or one of its variations) a given Odoo record maps to.
        """
        binding_model = self.env['dotbd.ecommerce.binding']
        template_bindings = binding_model.search([
            ('backend_id', '=', self.id),
            ('model_name', '=', 'product.template'),
            ('active', '=', True),
        ])
        template_ext_id_by_tmpl_id = {}
        simple_variants = []  # (binding, product.product) for non-variable templates
        for binding in template_bindings:
            template = binding._odoo_record()
            if not template:
                continue
            template_ext_id_by_tmpl_id[template.id] = binding.external_id
            if not template.attribute_line_ids:
                simple_variants.append((binding, template.product_variant_id))

        variant_bindings = binding_model.search([
            ('backend_id', '=', self.id),
            ('model_name', '=', 'product.product'),
            ('active', '=', True),
        ])
        variations_by_parent = {}
        for binding in variant_bindings:
            variant = binding._odoo_record()
            if not variant:
                continue
            parent_ext_id = template_ext_id_by_tmpl_id.get(variant.product_tmpl_id.id)
            if not parent_ext_id:
                # The parent product itself isn't bound (yet) — nothing to
                # nest this variation's push under.
                continue
            variations_by_parent.setdefault(parent_ext_id, []).append((binding, variant))
        return simple_variants, variations_by_parent

    def _woo_stock_quantity(self, variant):
        # The shop's own warehouses: the chosen ones, else every warehouse
        # of the shop's company — never another company's stock.
        warehouses = self.stock_warehouse_ids or self.env['stock.warehouse'].sudo().search(
            [('company_id', '=', self.company_id.id)])
        context = {'warehouse_id': warehouses.ids} if warehouses else {}
        if self.stock_export_rule == 'fixed':
            return max(0, self.stock_fixed_qty or 0)
        qty = variant.with_context(**context)[self.stock_sync_mode or 'free_qty']
        qty = max(0.0, qty - (self.stock_buffer or 0))
        if self.stock_export_rule == 'percent':
            qty = math.floor(qty * max(0.0, self.stock_percent or 0.0) / 100.0)
        return int(qty) if float(qty).is_integer() else qty

    # Stock right away when a product/variation is created or updated on the
    # shop, rather than on the next scheduled push.
    def _woo_export_payload(self, template, status=None, client=None):
        payload = super()._woo_export_payload(template, status=status, client=client)
        if template.is_storable and len(template.product_variant_ids) == 1:
            payload.update(manage_stock=True,
                           stock_quantity=self._woo_stock_quantity(template.product_variant_id))
        return payload

    def _woo_export_variation_values(self, variant):
        values = super()._woo_export_variation_values(variant)
        if variant.is_storable:
            values.update(manage_stock=True, stock_quantity=self._woo_stock_quantity(variant))
        return values

    def _woo_push_stock(self, only_changed=False):
        """Send stock to the shop. ``only_changed`` (the scheduled push) sends
        just the quantities that differ from what was last sent, so a quiet
        catalogue costs nothing — and does not make the shop fire a
        product.updated webhook back for every product every minute."""
        self._woo_check_woocommerce()
        client = self._get_woo_client()
        simple_variants, variations_by_parent = self._woo_bound_products()

        def updates_for(pairs):
            items, sent = [], []
            for binding, variant in pairs:
                qty = self._woo_stock_quantity(variant)
                if only_changed and binding.last_pushed_qty is not False \
                        and binding.last_pushed_qty_set and binding.last_pushed_qty == qty:
                    continue
                items.append({'id': int(binding.external_id), 'manage_stock': True,
                              'stock_quantity': qty})
                sent.append((binding, qty))
            return items, sent

        pushed = 0
        items, sent = updates_for(simple_variants)
        for start in range(0, len(items), WOO_BATCH_SIZE):
            client.post('products/batch', {'update': items[start:start + WOO_BATCH_SIZE]})
            for binding, qty in sent[start:start + WOO_BATCH_SIZE]:
                binding.write({'last_pushed_qty': qty, 'last_pushed_qty_set': True})
            pushed += len(items[start:start + WOO_BATCH_SIZE])

        for parent_ext_id, pairs in variations_by_parent.items():
            items, sent = updates_for(pairs)
            for start in range(0, len(items), WOO_BATCH_SIZE):
                client.post('products/%s/variations/batch' % parent_ext_id,
                            {'update': items[start:start + WOO_BATCH_SIZE]})
                for binding, qty in sent[start:start + WOO_BATCH_SIZE]:
                    binding.write({'last_pushed_qty': qty, 'last_pushed_qty_set': True})
                pushed += len(items[start:start + WOO_BATCH_SIZE])

        return {
            'record_count': pushed, 'created_count': 0,
            'updated_count': pushed, 'skipped_count': 0,
        }

    # -------------------------------------------------------------- prices --
    def _woo_prices(self, variant):
        """(regular_price, sale_price or None) for one variant, from the
        configured pricelist(s). The sale pricelist's price is only sent
        when it computes strictly lower than the regular one — WooCommerce
        treats an equal-or-higher sale_price as "no sale"."""
        if self.price_pricelist_id:
            regular = self.price_pricelist_id._get_product_price(variant, 1.0)
        else:
            regular = variant.lst_price
        sale = None
        if self.price_sale_pricelist_id:
            candidate = self.price_sale_pricelist_id._get_product_price(variant, 1.0)
            if candidate < regular:
                sale = candidate
        return regular, sale

    def _woo_push_prices(self):
        self._woo_check_woocommerce()
        client = self._get_woo_client()
        simple_variants, variations_by_parent = self._woo_bound_products()

        pushed = 0
        simple_updates = []
        for binding, variant in simple_variants:
            regular, sale = self._woo_prices(variant)
            values = {'id': int(binding.external_id), 'regular_price': '%.2f' % regular}
            values['sale_price'] = '%.2f' % sale if sale is not None else ''
            simple_updates.append(values)
        for chunk in self._woo_chunks(simple_updates, WOO_BATCH_SIZE):
            client.post('products/batch', {'update': chunk})
            pushed += len(chunk)

        for parent_ext_id, pairs in variations_by_parent.items():
            updates = []
            for binding, variant in pairs:
                regular, sale = self._woo_prices(variant)
                values = {'id': int(binding.external_id), 'regular_price': '%.2f' % regular}
                values['sale_price'] = '%.2f' % sale if sale is not None else ''
                updates.append(values)
            for chunk in self._woo_chunks(updates, WOO_BATCH_SIZE):
                client.post('products/%s/variations/batch' % parent_ext_id, {'update': chunk})
                pushed += len(chunk)

        return {
            'record_count': pushed, 'created_count': 0,
            'updated_count': pushed, 'skipped_count': 0,
        }

    @staticmethod
    def _woo_chunks(items, size):
        for i in range(0, len(items), size):
            yield items[i:i + size]
