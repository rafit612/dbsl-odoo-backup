# -*- coding: utf-8 -*-
"""Stock and fulfilment between Odoo warehouses and Shopify locations.

* **Locations** — Load Locations reads the store's Shopify locations; each is
  fed by one or more Odoo warehouses (several warehouses → one location
  adds their stock up), and can receive the stock imported from Shopify.
* **Stock → Shopify** — ``inventorySetQuantities`` (name "available"), per
  location, in batches of 250. What is sent: free, on hand or forecasted
  quantity (store option), of this company or of all companies, times the
  store's percentage, or a product's own fixed / percentage rule. Kits:
  with Manufacturing installed Odoo computes a kit's quantity from its
  components, so a kit sends what can really be built. Sent on every stock
  movement (one job per store, only the products that moved, only what
  changed), from the product list, or on a schedule. An item not stocked at
  a location yet is activated there first.
* **Stock ← Shopify** — Import Stock reads each location's available
  quantity into the location's import warehouse.
* **Fulfilment** — a delivery validated in Odoo creates the fulfilment on
  Shopify (with its tracking number); a fulfilment made on Shopify brings its
  tracking number into Odoo and can validate the delivery.
* **Warehouse per order** — by ZIP range / country, then (option) the
  warehouse that has the stock.
"""
import logging
import math
import uuid

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.dotbd_shopify_connector.tools.shopify_api import ShopifyError

_logger = logging.getLogger(__name__)

LOCATIONS_QUERY = """query($first: Int!, $after: String) { locations(first: $first, after: $after, includeInactive: false) {
  pageInfo { hasNextPage endCursor } nodes { id name isActive fulfillsOnlineOrders } } }"""
# 2026-10: inventory mutations need an @idempotent key, and every quantity
# its changeFromQuantity (null = set it whatever Shopify had: Odoo is the
# stock master). Checked live against the dev store.
SET_QUANTITIES = """mutation($input: InventorySetQuantitiesInput!, $key: String!) {
  inventorySetQuantities(input: $input) @idempotent(key: $key) {
    inventoryAdjustmentGroup { id } userErrors { field message code } } }"""
ACTIVATE = """mutation($item: ID!, $location: ID!, $key: String!) {
  inventoryActivate(inventoryItemId: $item, locationId: $location) @idempotent(key: $key) {
    inventoryLevel { id } userErrors { field message } } }"""
LEVELS_QUERY = """query($id: ID!, $first: Int!, $after: String) { location(id: $id) {
  inventoryLevels(first: $first, after: $after) { pageInfo { hasNextPage endCursor }
    nodes { item { id } quantities(names: ["available"]) { name quantity } } } } }"""
FULFILLMENT_ORDERS = """query($id: ID!) { order(id: $id) { fulfillmentOrders(first: 20) { nodes { id status
  lineItems(first: 250) { nodes { id remainingQuantity lineItem { id } } } } } } }"""
FULFILLMENT_CREATE = """mutation($f: FulfillmentInput!) { fulfillmentCreate(fulfillment: $f) {
  fulfillment { id status trackingInfo { number } } userErrors { field message } } }"""
BATCH = 250


class ShopifyLocation(models.Model):
    _name = 'dotbd.shopify.location'
    _description = 'Shopify Location'
    _order = 'store_id, sequence, name'

    store_id = fields.Many2one('dotbd.shopify.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True, readonly=True)
    location_gid = fields.Char(string='Shopify Location', required=True, readonly=True)
    sync_stock = fields.Boolean(string='Send Stock', default=True)
    warehouse_ids = fields.Many2many('stock.warehouse', string='Odoo Warehouses',
                                     help="The stock of these warehouses, added up, is what Shopify shows "
                                          "at this location.")
    import_warehouse_id = fields.Many2one('stock.warehouse', string='Import Into',
                                          help="Import Stock sets this warehouse to Shopify's quantity here.")
    fulfills_online = fields.Boolean(readonly=True)

    _sql_constraints = [
        ('location_uniq', 'unique(store_id, location_gid)',
         'This location is already loaded.'),
    ]


class ShopifyWarehouseRule(models.Model):
    _name = 'dotbd.shopify.warehouse.rule'
    _description = 'Shopify Order Warehouse Rule'
    _order = 'store_id, sequence, id'

    store_id = fields.Many2one('dotbd.shopify.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    sequence = fields.Integer(default=10)
    country_ids = fields.Many2many('res.country', string='Countries', help="Empty: any country.")
    zip_from = fields.Char(string='ZIP From')
    zip_to = fields.Char(string='ZIP To')
    warehouse_id = fields.Many2one('stock.warehouse', required=True)

    def _matches(self, country, postcode):
        self.ensure_one()
        if self.country_ids and country not in self.country_ids:
            return False
        if not (self.zip_from or self.zip_to):
            return True
        code = (postcode or '').replace(' ', '').upper()
        low, high = (self.zip_from or '').replace(' ', '').upper(), (self.zip_to or '').replace(' ', '').upper()
        if code.isdigit() and (low or '0').isdigit() and (high or '9' * len(code)).isdigit():
            return int(low or 0) <= int(code) <= int(high or '9' * len(code))
        return (not low or code[:len(low)] >= low) and (not high or code[:len(high)] <= high)


class ShopifyMarket(models.Model):
    _inherit = 'dotbd.shopify.market'

    warehouse_id = fields.Many2one('stock.warehouse', string='Ships From',
                                   help="Orders from this market are delivered from this warehouse.")


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    location_ids = fields.One2many('dotbd.shopify.location', 'store_id', string='Locations')
    stock_realtime = fields.Boolean(string='Send Stock on Every Movement', default=True)
    stock_quantity = fields.Selection([('free', 'Free to use'), ('on_hand', 'On hand'),
                                       ('forecast', 'Forecasted')], default='free', required=True,
                                      string='Quantity Sent')
    stock_all_companies = fields.Boolean(string='Stock of All Companies',
                                         help="Warehouses of other companies can feed a location too.")
    stock_percentage = fields.Float(string='Share Sent (%)', default=100.0,
                                    help="Send only this share of the stock (e.g. 80 keeps a safety margin).")
    export_fulfillment = fields.Boolean(string='Fulfil on Shopify When Delivered', default=True,
                                        help="A validated delivery creates the fulfilment on Shopify, with its "
                                             "tracking number.")
    notify_customer_fulfillment = fields.Boolean(string='Shopify Emails the Customer')
    shopify_fulfilled_validates = fields.Boolean(
        string='Fulfilled on Shopify Validates the Delivery',
        help="An order fulfilled on Shopify (e.g. by a 3PL app) validates its Odoo delivery.")
    warehouse_rule_ids = fields.One2many('dotbd.shopify.warehouse.rule', 'store_id', string='Ship From')
    warehouse_by_stock = fields.Boolean(string='Prefer the Warehouse That Has the Stock')

    # ----------------------------------------------------------- locations --
    def action_load_locations(self):
        self.ensure_one()
        log = self.with_company(self.company_id)._run('stock', self._load_locations)
        return self._notify(_('Locations'), log.message)

    def _load_locations(self):
        Location = self.env['dotbd.shopify.location']
        default_wh = self.env['stock.warehouse'].search([('company_id', '=', self.company_id.id)], limit=1)
        created = 0
        for node in self._client().paginate(LOCATIONS_QUERY, ['locations']):
            location = Location.search([('store_id', '=', self.id), ('location_gid', '=', node['id'])], limit=1)
            values = {'name': node['name'], 'fulfills_online': node.get('fulfillsOnlineOrders')}
            if location:
                location.write(values)
            else:
                first = not self.location_ids
                Location.create(dict(values, store_id=self.id, location_gid=node['id'],
                                     warehouse_ids=[(6, 0, default_wh.ids)] if first else [],
                                     import_warehouse_id=default_wh.id if first else False,
                                     sync_stock=first))
                created += 1
        return {'record_count': len(self.location_ids), 'created_count': created,
                'message': _('%(n)s locations: %(names)s', n=len(self.location_ids),
                             names=', '.join(self.location_ids.mapped('name')))}

    def _auto_setup_steps(self):
        steps = super()._auto_setup_steps()
        return [steps[0], (_('Load locations'), self._load_locations)] + steps[1:]

    def _auto_sync_crons(self):
        return super()._auto_sync_crons() | self.env.ref('dotbd_shopify_connector.ir_cron_shopify_push_stock')

    # -------------------------------------------------------- stock → Shopify --
    def _get_job_handlers(self):
        handlers = super()._get_job_handlers()
        handlers.update({'stock_push': self._job_push_stock, 'order_fulfill': self._job_fulfill_order})
        return handlers

    @api.model
    def _shopify_stock_changed(self, products):
        """Called when stock moves: one waiting job per store, listing the
        products that moved."""
        if not products:
            return
        Binding = self.env['dotbd.shopify.binding'].sudo()
        bindings = Binding.search([('model_name', '=', 'product.product'), ('res_id', 'in', products.ids),
                                   ('inventory_item_gid', '!=', False), ('store_id.state', '=', 'connected'),
                                   ('store_id.stock_realtime', '=', True)])
        Queue = self.env['dotbd.shopify.queue.line'].sudo()
        for store in bindings.store_id:
            ids = sorted(set(bindings.filtered(lambda b: b.store_id == store).mapped('res_id')))
            line = store._enqueue_outbound('stock_push', store.id, 'inventory/push')
            if line.state == 'pending':
                line.payload = {'product_ids': sorted(set((line.payload or {}).get('product_ids', [])) | set(ids))}

    def _job_push_stock(self, store_id, queue_line=None):
        ids = ((queue_line.payload or {}) if queue_line else {}).get('product_ids')
        products = self.env['product.product'].browse(ids) if ids else None
        return self._push_stock(products=products, only_changed=True)

    @api.model
    def _cron_push_stock(self):
        for store in self.search([('state', '=', 'connected')]):
            store = store.with_company(store.company_id)
            try:
                with self.env.cr.savepoint():
                    store._run('stock', store._push_stock, only_changed=True)
            except UserError as exc:
                _logger.warning('Shopify stock push for %s failed: %s', store.name, exc)

    def action_push_stock(self):
        self.ensure_one()
        log = self.with_company(self.company_id)._run('stock', self._push_stock)
        return self._log_notice(log, _('Stock sent to Shopify'))

    def _stock_bindings(self, products=None):
        domain = [('store_id', '=', self.id), ('model_name', '=', 'product.product'),
                  ('inventory_item_gid', '!=', False)]
        if products is not None:
            domain.append(('res_id', 'in', products.ids))
        bindings = self.env['dotbd.shopify.binding'].search(domain)
        return bindings.filtered(lambda b: b._odoo_record() and not b._odoo_record().product_tmpl_id.shopify_exclude)

    def _location_quantity(self, product, location):
        """What Shopify should show for ``product`` at ``location``."""
        rule = product.product_tmpl_id.shopify_stock_rule
        if rule == 'fixed':
            return max(0, int(product.product_tmpl_id.shopify_stock_value))
        env_product = product.sudo() if self.stock_all_companies else product
        warehouses = location.warehouse_ids if self.stock_all_companies else \
            location.warehouse_ids.filtered(lambda w: w.company_id == self.company_id)
        field = {'free': 'free_qty', 'on_hand': 'qty_available', 'forecast': 'virtual_available'}[self.stock_quantity]
        total = 0.0
        for warehouse in warehouses:
            ctx = {'warehouse_id': warehouse.id, 'allowed_company_ids': (warehouse.company_id
                                                                         | self.company_id).ids}
            total += env_product.with_context(**ctx)[field]
        share = product.product_tmpl_id.shopify_stock_value if rule == 'percent' else self.stock_percentage
        return max(0, int(math.floor(total * (share if share is not None else 100.0) / 100.0 + 1e-9)))

    def _push_stock(self, products=None, only_changed=False):
        locations = self.location_ids.filtered('sync_stock')
        if not locations:
            raise UserError(_('No Shopify location sends stock: Load Locations and tick Send Stock.'))
        # A location without a warehouse would send 0 and empty the shelf on
        # Shopify: it is left out until a warehouse feeds it.
        unfed = locations.filtered(lambda l: not l.warehouse_ids)
        locations -= unfed
        quantities, owners = [], []
        for binding in self._stock_bindings(products):
            product = binding._odoo_record()
            levels = dict(binding.pushed_levels or {})
            for location in locations:
                qty = self._location_quantity(product, location)
                if only_changed and levels.get(location.location_gid) == qty:
                    continue
                quantities.append({'inventoryItemId': binding.inventory_item_gid,
                                   'locationId': location.location_gid, 'quantity': qty,
                                   'changeFromQuantity': None})
                owners.append((binding, location.location_gid, qty))
        sent = self._send_quantities(quantities, owners)
        message = _('%(n)s quantities sent to %(locs)s.', n=sent, locs=', '.join(locations.mapped('name')) or '-')
        if unfed:
            message += ' ' + _('Not sent (no warehouse): %s.', ', '.join(unfed.mapped('name')))
        return {'record_count': len(quantities), 'updated_count': sent, 'message': message}

    def _send_quantities(self, quantities, owners):
        client = self._client()
        sent = 0
        for start in range(0, len(quantities), BATCH):
            chunk, chunk_owners = quantities[start:start + BATCH], owners[start:start + BATCH]
            payload = {'name': 'available', 'reason': 'correction',
                       'referenceDocumentUri': 'odoo://dotbd_shopify_connector', 'quantities': chunk}
            try:
                client.mutate(SET_QUANTITIES, {'input': payload, 'key': str(uuid.uuid4())}, 'inventorySetQuantities')
            except ShopifyError as exc:
                # An item not stocked at a location yet: activate it there,
                # then send the batch again once.
                bad = {int(e['field'][2]) for e in exc.errors if len(e.get('field') or []) > 2
                       and str(e['field'][2]).isdigit()}
                if not bad:
                    raise
                for index in bad:
                    item = chunk[index]
                    client.mutate(ACTIVATE, {'item': item['inventoryItemId'], 'location': item['locationId'],
                                             'key': str(uuid.uuid4())}, 'inventoryActivate')
                client.mutate(SET_QUANTITIES, {'input': payload, 'key': str(uuid.uuid4())}, 'inventorySetQuantities')
            for binding, location_gid, qty in chunk_owners:
                levels = dict(binding.pushed_levels or {})
                levels[location_gid] = qty
                binding.pushed_levels = levels
            sent += len(chunk)
        return sent

    # -------------------------------------------------------- stock ← Shopify --
    def action_import_stock(self):
        self.ensure_one()
        log = self.with_company(self.company_id)._run('stock', self._import_stock)
        return self._log_notice(log, _('Stock imported from Shopify'))

    def _import_stock(self):
        Binding = self.env['dotbd.shopify.binding']
        Quant = self.env['stock.quant'].with_context(inventory_mode=True)
        client = self._client()
        read = updated = 0
        for location in self.location_ids.filtered('import_warehouse_id'):
            stock_location = location.import_warehouse_id.lot_stock_id
            for node in client.paginate(LEVELS_QUERY, ['location', 'inventoryLevels'], {'id': location.location_gid}):
                read += 1
                binding = Binding.search([('store_id', '=', self.id), ('model_name', '=', 'product.product'),
                                          ('inventory_item_gid', '=', node['item']['id'])], limit=1)
                product = binding._odoo_record() if binding else None
                if not product or not product.is_storable:
                    continue
                available = next((q['quantity'] for q in node['quantities'] if q['name'] == 'available'), 0)
                current = product.with_context(location=stock_location.id).qty_available
                if current != available:
                    quant = Quant.search([('product_id', '=', product.id), ('location_id', '=', stock_location.id)],
                                         limit=1) or Quant.create({'product_id': product.id,
                                                                   'location_id': stock_location.id})
                    quant.inventory_quantity = available
                    quant.action_apply_inventory()
                    updated += 1
                levels = dict(binding.pushed_levels or {})
                levels[location.location_gid] = available
                binding.pushed_levels = levels
        return {'record_count': read, 'updated_count': updated}

    # ------------------------------------------------------------- fulfilment --
    def _job_fulfill_order(self, picking_id):
        picking = self.env['stock.picking'].browse(int(picking_id)).exists()
        order = picking.sale_id if picking else None
        binding = self.env['dotbd.shopify.binding'].for_record(self, order) if order else None
        if not binding:
            return None
        delivered = {}
        for move in picking.move_ids.filtered(lambda m: m.state == 'done' and m.sale_line_id.shopify_line_gid):
            gid_ = move.sale_line_id.shopify_line_gid
            delivered[gid_] = delivered.get(gid_, 0) + int(move.quantity)
        orders = self._client().query(FULFILLMENT_ORDERS, {'id': binding.shopify_gid})['order']['fulfillmentOrders']
        by_fo = []
        for fo in orders['nodes']:
            if fo['status'] not in ('OPEN', 'IN_PROGRESS'):
                continue
            items = []
            for line in fo['lineItems']['nodes']:
                want = min(delivered.get(line['lineItem']['id'], 0), line['remainingQuantity'])
                if want > 0:
                    items.append({'id': line['id'], 'quantity': want})
                    delivered[line['lineItem']['id']] -= want
            if items:
                by_fo.append({'fulfillmentOrderId': fo['id'], 'fulfillmentOrderLineItems': items})
        if not by_fo:
            return None
        fulfillment = {'lineItemsByFulfillmentOrder': by_fo, 'notifyCustomer': self.notify_customer_fulfillment}
        tracking = picking._shopify_tracking_number()
        if tracking:
            fulfillment['trackingInfo'] = {'number': tracking,
                                           'company': picking._shopify_carrier_name() or None}
        result = self._client().mutate(FULFILLMENT_CREATE, {'f': fulfillment}, 'fulfillmentCreate')
        order.message_post(body=_('Fulfilled on Shopify%s.', _(' (tracking %s)', tracking) if tracking else ''))
        return result

    # ------------------------------------------------------- order hooks --
    def _order_values(self, node):
        values = super()._order_values(node)
        if values:
            warehouse = self._pick_warehouse(node, values)
            if warehouse:
                values['warehouse_id'] = warehouse.id
        return values

    def _pick_warehouse(self, node, values):
        market = self._order_market(node)
        if market.warehouse_id:
            return market.warehouse_id
        address = node.get('shippingAddress') or node.get('billingAddress') or {}
        country = self.env['res.country'].search([('code', '=', address.get('countryCodeV2'))], limit=1) \
            if address.get('countryCodeV2') else self.env['res.country']
        candidates = self.env['stock.warehouse']
        for rule in self.warehouse_rule_ids:
            if rule._matches(country, address.get('zip')):
                candidates |= rule.warehouse_id
        if self.warehouse_by_stock:
            Product = self.env['product.product']
            needs = [(Product.browse(c[2]['product_id']), c[2]['product_uom_qty'])
                     for c in values.get('order_line') or [] if c[2].get('product_id')]
            needs = [(p, qty) for p, qty in needs if p.is_storable]
            pool = candidates or self.env['stock.warehouse'].search([('company_id', '=', self.company_id.id)])
            for warehouse in pool:
                if all(p.with_context(warehouse_id=warehouse.id).free_qty >= qty for p, qty in needs):
                    return warehouse
        return candidates[:1]

    def _order_created(self, order, node):
        super()._order_created(order, node)
        self._order_tracking(order, node)

    def _order_updated(self, order, node):
        super()._order_updated(order, node)
        self._order_tracking(order, node)

    def _order_tracking(self, order, node):
        """Tracking number of a fulfilment made on Shopify → the order (and
        its delivery); optionally validate the delivery."""
        numbers = [t['number'] for f in node.get('fulfillments') or [] for t in f.get('trackingInfo') or []
                   if t.get('number')]
        if numbers and order.shopify_tracking_ref != ', '.join(numbers):
            order.shopify_tracking_ref = ', '.join(numbers)
            for picking in order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing'):
                picking.shopify_tracking_ref = numbers[0]
                if 'carrier_tracking_ref' in picking._fields and not picking.carrier_tracking_ref:
                    picking.carrier_tracking_ref = numbers[0]
        if self.shopify_fulfilled_validates and node.get('displayFulfillmentStatus') == 'FULFILLED':
            for picking in order.picking_ids.filtered(
                    lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel')):
                for move in picking.move_ids:
                    move.quantity = move.product_uom_qty
                picking.move_ids.picked = True
                picking.with_context(shopify_from_store=True, skip_backorder=True,
                                     skip_sms=True)._action_done()
                order.message_post(body=_('Fulfilled on Shopify: delivery %s validated.', picking.name))
