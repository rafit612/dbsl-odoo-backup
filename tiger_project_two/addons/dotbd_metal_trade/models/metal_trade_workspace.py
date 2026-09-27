"""One counter workspace; all business documents remain the standard records."""
import math
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature


class MetalTradeWorkspace(models.AbstractModel):
    _name = 'metal.trade.workspace'
    _description = 'Metal Trade Workspace'

    def _check(self):
        require_feature(self.env, 'group_order_query', self.env._('Order Query'))

    def _warehouse(self, warehouse_id):
        warehouse = self.env['stock.warehouse']
        if warehouse_id:
            warehouse = warehouse.search([('id', '=', int(warehouse_id)), ('company_id', '=', self.env.company.id)])
            if not warehouse:
                raise UserError(self.env._('Choose a warehouse in the current company.'))
        return warehouse

    def _domain(self, filters, model):
        domain = [('company_id', '=', self.env.company.id)]
        start, end = filters.get('date_from'), filters.get('date_to')
        if start and end and fields.Date.to_date(start) > fields.Date.to_date(end):
            raise UserError(self.env._('The start date must be before the end date.'))
        date_field = 'create_date' if model == 'metal.order.query' else 'date'
        is_date = model == 'metal.demand.request'
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        for value, operator, extra_day in [(start, '>=', 0), (end, '<', 1)]:
            if value:
                day = fields.Date.to_date(value) + timedelta(days=extra_day)
                boundary = day if is_date else tz.localize(datetime.combine(day, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
                domain.append((date_field, operator, boundary))
        warehouse = self._warehouse(filters.get('warehouse_id'))
        if warehouse:
            domain.append(('warehouse_id', '=', warehouse.id))
        if filters.get('customer_id'):
            domain.append(('partner_id', '=', int(filters['customer_id'])))
        term = str(filters.get('search') or '').strip()[:150]
        if term:
            product = 'line_ids.product_id' if model == 'metal.order.query' else 'product_id'
            domain += ['|', '|', '|', ('query_id.name' if model == 'metal.demand.shortage' else 'name', 'ilike', term), ('partner_id.name', 'ilike', term),
                       (product + '.name', 'ilike', term), (product + '.default_code', 'ilike', term)]
        return domain

    def _stock(self, products):
        """Batch stock totals only, under the same company boundary as the existing counter helper."""
        result = {p.id: [] for p in products}
        groups = self.env['stock.quant'].sudo()._read_group([
            ('company_id', '=', self.env.company.id), ('product_id', 'in', products.ids),
            ('location_id.usage', '=', 'internal'),
        ], ['product_id', 'location_id'], ['quantity:sum', 'reserved_quantity:sum'])
        for product, location, on_hand, reserved in groups:
            if not on_hand and not reserved:
                continue
            result[product.id].append({
                'id': location.id, 'location': location.complete_name,
                'warehouse_id': location.warehouse_id.id or False,
                'warehouse': location.warehouse_id.display_name or self.env._('Other internal location'),
                'on_hand': on_hand, 'reserved': reserved, 'free': max(on_hand - reserved, 0),
            })
        for rows in result.values():
            rows.sort(key=lambda r: (r['warehouse'], r['location']))
        return result

    @api.model
    def bootstrap(self):
        self._check()
        warehouses = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)])
        today = fields.Date.context_today(self)
        return {'company': self.env.company.display_name,
                'warehouses': [{'id': w.id, 'name': w.name} for w in warehouses],
                'date_from': str(today.replace(day=1)), 'date_to': str(today),
                'can_quote': self.env['sale.order'].has_access('create')}

    @api.model
    def search_customers(self, term=''):
        self._check()
        term = str(term or '').strip()[:100]
        domain = [('company_id', 'in', [False, self.env.company.id])]
        if term:
            domain += ['|', '|', ('name', 'ilike', term), ('phone', 'ilike', term), ('ref', 'ilike', term)]
        return [{'id': p.id, 'name': p.display_name, 'phone': p.phone or ''}
                for p in self.env['res.partner'].search(domain, limit=12)]

    @api.model
    def search_products(self, term='', warehouse_id=False):
        self._check()
        warehouse = self._warehouse(warehouse_id)
        domain = [('is_storable', '=', True), ('sale_ok', '=', True),
                  ('uom_id', '=', self.env.ref('uom.product_uom_kgm').id),
                  ('company_id', 'in', [False, self.env.company.id])]
        term = str(term or '').strip()[:100]
        if term:
            domain += ['|', ('name', 'ilike', term), ('default_code', 'ilike', term)]
        products = self.env['product.product'].search(domain, limit=21)
        has_more = len(products) > 20
        products = products[:20]
        stock = self._stock(products)
        return {'has_more': has_more, 'products': [{
            'id': p.id, 'name': p.name, 'code': p.default_code or '',
            'locations': stock[p.id], 'total_free': sum(r['free'] for r in stock[p.id]),
            'free': sum(r['free'] for r in stock[p.id] if not warehouse or r['warehouse_id'] == warehouse.id),
        } for p in products]}

    def _query(self, query_id):
        query = self.env['metal.order.query'].search([
            ('id', '=', int(query_id)), ('company_id', '=', self.env.company.id)])
        if not query:
            raise UserError(self.env._('This order query is not available in the current company.'))
        return query

    def _orders(self, queries):
        Order = self.env['sale.order']
        if not Order.has_access('read'):
            return Order
        return Order.search([('id', 'in', queries.sale_order_id.ids), ('company_id', '=', self.env.company.id)])

    def _stage(self, query, order):
        if query.state == 'cancel' or (order and order.state == 'cancel'):
            return 'cancelled'
        if query.sale_order_id and not order:
            return 'restricted'
        if not order:
            return 'checking'
        if order.state in ('draft', 'sent'):
            return 'pre_order' if query.state == 'pre_order' else 'quotation'
        lines = order.order_line.filtered(lambda l: not l.display_type and l.product_id.is_storable)
        delivered = bool(lines) and all(l.product_uom_id.compare(l.qty_delivered, l.product_uom_qty) >= 0 for l in lines)
        if delivered and order.invoice_status == 'invoiced':
            for line in query.line_ids:
                fulfilled = sum(lines.filtered(lambda l: l.product_id == line.product_id).mapped('qty_delivered'))
                if line.product_id.uom_id.compare(fulfilled, line.asked_qty) < 0:
                    return 'closed_short'
            return 'complete'
        if delivered:
            return 'to_invoice'
        if any(l.qty_delivered > 0 for l in lines):
            return 'partial'
        return 'to_deliver'

    def _query_rows(self, filters):
        queries = self.env['metal.order.query'].search(self._domain(filters, 'metal.order.query'))
        orders = {o.id: o for o in self._orders(queries)}
        rows = []
        for q in queries:
            order = orders.get(q.sale_order_id.id)
            rows.append({'id': q.id, 'name': q.name, 'date': fields.Datetime.to_string(q.create_date),
                         'customer': q.partner_id.display_name or self.env._('Customer not selected'),
                         'warehouse': q.warehouse_id.name or self.env._('All warehouses'),
                         'stage': self._stage(q, order), 'state': q.state,
                         'asked': sum(q.line_ids.mapped('asked_qty')),
                         'products': ', '.join(q.line_ids.product_id.mapped('display_name')),
                         'product_count': len(q.line_ids),
                         'order': order.name if order else '', 'order_id': order.id if order else False,
                         'recorded_short': sum(q.shortage_ids.mapped('short_qty'))})
        if filters.get('stage'):
            rows = [r for r in rows if r['stage'] == filters['stage']]
        return rows

    @api.model
    def overview(self, filters=None, tab='queries', page=1, group_by=''):
        self._check()
        filters = filters or {}
        rows = self._query_rows(filters)
        requests = self.env['metal.demand.request'].search(self._domain(filters, 'metal.demand.request'))
        shortages = self.env['metal.demand.shortage'].search(self._domain(filters, 'metal.demand.shortage'))
        stage_counts = Counter(r['stage'] for r in rows)
        short_products = defaultdict(float)
        for short in shortages:
            short_products[short.product_id.display_name] += short.short_qty
        top = sorted(short_products.items(), key=lambda r: -r[1])[:8]
        chart_max = max((v for k, v in top), default=0) or 1
        query_short = [r for r in rows if r['recorded_short'] > 0]
        result = {'stats': {'queries': len(rows), 'complete': stage_counts['complete'],
                           'active': sum(v for k, v in stage_counts.items() if k not in ('complete', 'closed_short', 'cancelled')),
                           'requests': len(requests), 'unserved': len(shortages),
                           'short_kg': sum(shortages.mapped('short_qty')), 'queries_short': len(query_short)},
                  'stages': [{'name': k, 'count': v} for k, v in stage_counts.items()],
                  'short_chart': [{'name': k, 'qty': v, 'width': round(v / chart_max * 100, 1)} for k, v in top]}
        if tab == 'requests':
            rows = [{'id': r.id, 'name': r.name, 'date': str(r.date), 'customer': r.partner_id.display_name,
                     'product': r.product_id.display_name, 'code': r.product_code or '', 'asked': r.quantity,
                     'stage': r.state, 'query_id': r.query_id.id, 'order': r.sale_order_id.name if r.sale_order_id in self._orders(r.query_id) else '',
                     'end_customer': r.end_customer_id.display_name or ''} for r in requests]
        elif tab == 'shortages':
            rows = [{'id': r.id, 'name': r.product_id.display_name, 'date': str(r.date),
                     'customer': r.partner_id.display_name or '', 'product': r.product_id.display_name,
                     'code': r.product_code or '', 'asked': r.asked_qty, 'served': r.served_qty, 'short': r.short_qty,
                     'stage': dict(r._fields['source'].selection).get(r.source, r.source),
                     'query_id': r.query_id.id, 'warehouse': r.warehouse_id.name or ''} for r in shortages]
        elif tab != 'queries':
            raise UserError(self.env._('Unknown workspace tab.'))
        groups = []
        if group_by in ('customer', 'stage', 'product'):
            buckets = defaultdict(lambda: {'count': 0, 'asked': 0.0, 'short': 0.0})
            for row in rows:
                key = row.get(group_by) or (row.get('products') if group_by == 'product' else '') or self.env._('Unspecified')
                buckets[key]['count'] += 1
                buckets[key]['asked'] += row['asked']
                buckets[key]['short'] += row.get('short', row.get('recorded_short', 0))
            groups = [{'name': k, **v} for k, v in sorted(buckets.items())]
        page = max(int(page), 1)
        result.update(rows=rows[(page - 1) * 20:page * 20], total=len(rows), page=page,
                      pages=max(math.ceil(len(rows) / 20), 1), groups=groups)
        return result

    @api.model
    def query_detail(self, query_id):
        self._check()
        query = self._query(query_id)
        order = self._orders(query)[:1]
        products = query.line_ids.product_id
        stock = self._stock(products)
        lines = []
        for line in query.line_ids:
            free = sum(r['free'] for r in stock[line.product_id.id]
                       if not query.warehouse_id or r['warehouse_id'] == query.warehouse_id.id)
            sale_lines = order.order_line.filtered(lambda l: l.product_id == line.product_id) if order else self.env['sale.order.line']
            lines.append({'id': line.id, 'product_id': line.product_id.id, 'product': line.product_id.name,
                          'code': line.product_code or '', 'asked': line.asked_qty, 'free': free,
                          'short': max(line.asked_qty - free, 0), 'locations': stock[line.product_id.id],
                          'ordered': sum(sale_lines.mapped('product_uom_qty')),
                          'delivered': sum(sale_lines.mapped('qty_delivered'))})
        pickings, invoices = self.env['stock.picking'], self.env['account.move']
        if order and pickings.has_access('read'):
            pickings = pickings.search([('id', 'in', order.picking_ids.ids), ('company_id', '=', self.env.company.id)])
        if order and invoices.has_access('read'):
            invoices = invoices.search([('id', 'in', order.invoice_ids.ids), ('company_id', '=', self.env.company.id)])
        requests = self.env['metal.demand.request'].search([('query_id', '=', query.id)])
        return {'id': query.id, 'name': query.name, 'date': str(query.create_date),
                'customer': query.partner_id.display_name or '', 'customer_id': query.partner_id.id,
                'warehouse': query.warehouse_id.name or self.env._('All warehouses'),
                'stage': self._stage(query, order), 'state': query.state, 'lines': lines,
                'order': {'id': order.id, 'name': order.name, 'state': order.state, 'invoice_status': order.invoice_status} if order else False,
                'deliveries': [{'id': p.id, 'name': p.name, 'state': p.state,
                                'from': p.location_id.complete_name, 'to': p.location_dest_id.complete_name,
                                'type': p.picking_type_id.code} for p in pickings],
                'invoices': [{'id': i.id, 'name': i.name, 'state': i.state, 'payment': i.payment_state,
                              'total': i.amount_total, 'due': i.amount_residual, 'currency': i.currency_id.symbol} for i in invoices],
                'requests': [{'id': r.id, 'name': r.name, 'product': r.product_id.display_name,
                              'qty': r.quantity, 'state': r.state} for r in requests],
                'shortages': [{'id': r.id, 'product': r.product_id.display_name, 'asked': r.asked_qty,
                               'served': r.served_qty, 'short': r.short_qty,
                               'reason': dict(r._fields['source'].selection).get(r.source, r.source)} for r in query.shortage_ids],
                'can_quote': self.env['sale.order'].has_access('create'),
                'can_inventory': self.env['stock.picking'].has_access('read'),
                'can_invoice': self.env['account.move'].has_access('read')}

    @api.model
    def create_query(self, customer_id, warehouse_id, lines):
        self._check()
        warehouse = self._warehouse(warehouse_id)
        if not warehouse:
            raise UserError(self.env._('Select the fulfilment warehouse before saving the query.'))
        customer = self.env['res.partner'].search([
            ('id', '=', int(customer_id or 0)), ('company_id', 'in', [False, self.env.company.id])])
        if not customer or not lines or len(lines) > 100:
            raise UserError(self.env._('Choose a customer and add between 1 and 100 products.'))
        values, seen = [], set()
        for item in lines:
            product = self.env['product.product'].search([
                ('id', '=', int(item.get('product_id') or 0)), ('is_storable', '=', True), ('sale_ok', '=', True),
                ('uom_id', '=', self.env.ref('uom.product_uom_kgm').id),
                ('company_id', 'in', [False, self.env.company.id])])
            try:
                qty = float(item.get('qty', 0))
            except (ValueError, TypeError):
                qty = 0
            if not product or not math.isfinite(qty) or qty <= 0 or product.id in seen:
                raise UserError(self.env._('Each product must appear once with a positive quantity in kg.'))
            seen.add(product.id)
            values.append(Command.create({'product_id': product.id, 'asked_qty': qty}))
        query = self.env['metal.order.query'].create({
            'partner_id': customer.id, 'warehouse_id': warehouse.id, 'line_ids': values})
        for line in query.line_ids:
            self.env['metal.demand.request'].create({
                'partner_id': customer.id, 'end_customer_id': customer.id, 'party_type': 'customer',
                'product_id': line.product_id.id, 'quantity': line.asked_qty,
                'warehouse_id': warehouse.id, 'query_id': query.id})
        query.message_post(body=self.env._('Query and demand requests created from the Order Workspace.'))
        return {'id': query.id, 'name': query.name}

    @api.model
    def apply_decision(self, query_id, decision):
        self._check()
        if decision not in ('quote_available', 'full_demand', 'pre_order', 'cancelled'):
            raise UserError(self.env._('Unknown query decision.'))
        query = self._query(query_id)
        query.check_access('write')
        # Serialize decisions so a retry or double-click cannot make two quotations.
        self.env.cr.execute('SELECT id FROM metal_order_query WHERE id = %s FOR UPDATE', [query.id])
        query.invalidate_recordset()
        if query.state != 'draft' or query.sale_order_id:
            raise UserError(self.env._('This query already has a decision. Refresh to see the result.'))
        if not query.partner_id or not query.line_ids:
            raise UserError(self.env._('The query needs a customer and products.'))
        query.with_company(query.company_id)._mt_apply(decision)
        requests = self.env['metal.demand.request'].search([('query_id', '=', query.id)])
        if requests:
            requests.write({'sale_order_id': query.sale_order_id.id or False,
                            'state': 'lost' if decision == 'cancelled' else 'quoted'})
        return self.query_detail(query.id)

    @api.model
    def export_queries(self, filters=None, query_id=False):
        self._check()
        ids = [self._query(query_id).id] if query_id else [r['id'] for r in self._query_rows(filters or {})]
        if not ids:
            raise UserError(self.env._('No order queries match these filters.'))
        return self.env.ref('dotbd_metal_trade.action_report_metal_workspace').report_action(ids, config=False)


class MetalOrderQuery(models.Model):
    _inherit = 'metal.order.query'

    def _workspace_report_data(self):
        self.ensure_one()
        return self.env['metal.trade.workspace'].query_detail(self.id)
