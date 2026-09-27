"""Metal Dashboard: one screen over Metal Trade, Letters of Credit and the Factory.

Everything is read from the standard records and the module's report views with `_read_group`; the page never
writes. Each section is only sent to users who may see it (sales, stock values, LCs, factory, demand, weighbridge).
"""
from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature

GROUP_BYS = {
    'product': 'Product', 'category': 'Product Category', 'customer': 'Customer',
    'warehouse': 'Warehouse', 'salesperson': 'Salesperson', 'month': 'Month',
}
RUNNING_LC = ('open', 'shipped', 'received')


class MetalDashboard(models.AbstractModel):
    _name = 'metal.dashboard'
    _description = 'Metal Dashboard'

    # ------------------------------------------------------------------ access and filters

    def _check(self):
        require_feature(self.env, 'group_dashboard', self.env._('Metal Dashboard'))

    def _can(self):
        user = self.env.user
        return {
            'sales': self.env['sale.report'].has_access('read'),
            'stock': user.has_group('stock.group_stock_user'),
            'value': user.has_group('stock.group_stock_manager'),
            'lc': user.has_group('dotbd_metal_trade.group_lc_user'),
            'factory': user.has_group('dotbd_metal_trade.group_process_user'),
            'demand': user.has_group('dotbd_metal_trade.group_order_query'),
            'weighbridge': user.has_group('dotbd_metal_trade.group_weighbridge'),
            'order_query': user.has_group('dotbd_metal_trade.group_order_query'),
            'sales_kiosk': user.has_group('dotbd_metal_trade.group_sales_kiosk'),
            'stock_kiosk': user.has_group('dotbd_metal_trade.group_stock_kiosk'),
            'kpi_dashboard': user.has_group('dotbd_metal_trade.group_order_query'),
        }

    def _filters(self, filters):
        filters = dict(filters or {})
        today = fields.Date.context_today(self)
        start = fields.Date.to_date(filters.get('date_from') or today.replace(day=1))
        end = fields.Date.to_date(filters.get('date_to') or today)
        if start > end:
            raise UserError(self.env._('The start date must be before the end date.'))
        filters.update(date_from=start, date_to=end)
        for key in ('warehouse_id', 'product_id', 'partner_id', 'lc_id', 'categ_id'):
            filters[key] = int(filters[key]) if filters.get(key) else False
        if filters['warehouse_id'] and not self.env['stock.warehouse'].search_count([
                ('id', '=', filters['warehouse_id']), ('company_id', '=', self.env.company.id)]):
            raise UserError(self.env._('Choose a warehouse of the current company.'))
        filters['group_by'] = filters.get('group_by') if filters.get('group_by') in GROUP_BYS else 'product'
        return filters

    def _utc(self, day):
        """Midnight of a local day, in UTC, for datetime fields."""
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        return tz.localize(datetime.combine(day, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)

    def _period(self, f, field):
        return [(field, '>=', self._utc(f['date_from'])), (field, '<', self._utc(f['date_to'] + timedelta(days=1)))]

    def _common(self, f, product='product_id', partner='partner_id', warehouse='warehouse_id', categ='categ_id'):
        domain = [('company_id', '=', self.env.company.id)]
        if f['product_id'] and product:
            domain.append((product, '=', f['product_id']))
        if f['categ_id'] and categ:
            domain.append((categ, 'child_of', f['categ_id']))
        if f['partner_id'] and partner:
            domain.append((partner, 'child_of', f['partner_id']))
        if f['warehouse_id'] and warehouse:
            domain.append((warehouse, '=', f['warehouse_id']))
        return domain

    @staticmethod
    def _key(record):
        return record.id if record else False

    @staticmethod
    def _label(record, empty='—'):
        return record.display_name if record else empty

    # ------------------------------------------------------------------ public API

    @api.model
    def bootstrap(self):
        self._check()
        today = fields.Date.context_today(self)
        return {
            'company': self.env.company.display_name,
            'currency': {'symbol': self.env.company.currency_id.symbol,
                         'position': self.env.company.currency_id.position},
            'warehouses': [{'id': w.id, 'name': w.name} for w in self.env['stock.warehouse'].search(
                [('company_id', '=', self.env.company.id)])],
            'group_bys': [{'id': key, 'name': self.env._(label)} for key, label in GROUP_BYS.items()],
            'date_from': str(today.replace(day=1)), 'date_to': str(today),
            'can': self._can(),
        }

    @api.model
    def suggest(self, kind, term=''):
        """Autocomplete for the filter bar: products by name or short code, customers, LCs, categories."""
        self._check()
        term = str(term or '').strip()[:100]
        company = self.env.company.id
        if kind == 'product':
            domain = [('company_id', 'in', [False, company]), ('is_storable', '=', True)]
            if term:
                domain += ['|', ('name', 'ilike', term), ('default_code', 'ilike', term)]
            return [{'id': p.id, 'name': p.name, 'hint': p.default_code or ''}
                    for p in self.env['product.product'].search(domain, limit=10)]
        if kind == 'partner':
            domain = [('company_id', 'in', [False, company])]
            if term:
                domain += ['|', '|', ('name', 'ilike', term), ('phone', 'ilike', term), ('ref', 'ilike', term)]
            return [{'id': p.id, 'name': p.display_name, 'hint': p.phone or ''}
                    for p in self.env['res.partner'].search(domain, limit=10)]
        if kind == 'lc' and self._can()['lc']:
            domain = [('company_id', 'parent_of', company)]
            if term:
                domain += ['|', ('name', 'ilike', term), ('partner_id.name', 'ilike', term)]
            return [{'id': lc.id, 'name': lc.name, 'hint': lc.partner_id.name or ''}
                    for lc in self.env['metal.lc'].search(domain, limit=10)]
        if kind == 'category':
            domain = [('name', 'ilike', term)] if term else []
            return [{'id': c.id, 'name': c.display_name, 'hint': ''}
                    for c in self.env['product.category'].search(domain, limit=10)]
        return []

    @api.model
    def get_data(self, filters=None):
        self._check()
        f = self._filters(filters)
        can = self._can()
        # sale.report is a view without _depends: write pending changes before reading it
        self.env.flush_all()
        data = {'can': can, 'kpis': {}, 'charts': {}, 'lists': {}}
        if can['sales']:
            self._sales(f, data)
        if can['stock']:
            self._stock(f, data, can['value'])
        if can['lc']:
            self._lcs(f, data)
        if can['factory']:
            self._factory(f, data)
        if can['demand']:
            self._demand(f, data)
        if can['stock']:
            self._alerts(f, data)
        if can['weighbridge']:
            self._weighbridge(f, data)
        data['analysis'] = self._analysis(f, can)
        return data

    # ------------------------------------------------------------------ sections

    def _sales(self, f, data):
        Report = self.env['sale.report']
        domain = self._common(f) + [('state', '=', 'sale')] + self._period(f, 'date')
        (revenue, kg, delivered, orders), = Report._read_group(
            domain, [], ['price_subtotal:sum', 'product_uom_qty:sum', 'qty_delivered:sum', 'name:count_distinct'])
        data['kpis'].update(revenue=revenue or 0.0, sold_kg=kg or 0.0, sold_delivered_kg=delivered or 0.0,
                            orders=orders or 0)
        by_month = Report._read_group(domain, ['date:month'], ['price_subtotal:sum', 'product_uom_qty:sum'])
        data['charts']['sales_month'] = [{'label': month.strftime('%b %Y'), 'revenue': amount or 0.0, 'kg': qty or 0.0}
                                         for month, amount, qty in by_month]
        length = (f['date_to'] - f['date_from']).days + 1
        previous_to = f['date_from'] - timedelta(days=1)
        previous_from = previous_to - timedelta(days=length - 1)
        (previous_revenue, previous_kg, previous_orders), = Report._read_group(
            self._common(f) + [('state', '=', 'sale')] + self._period(
                dict(f, date_from=previous_from, date_to=previous_to), 'date'),
            [], ['price_subtotal:sum', 'product_uom_qty:sum', 'name:count_distinct'])
        data['previous_period'] = {'revenue': previous_revenue or 0.0, 'sold_kg': previous_kg or 0.0,
                                   'orders': previous_orders or 0}
        top = Report._read_group(domain, ['product_id'], ['product_uom_qty:sum', 'price_subtotal:sum'],
                                 order='product_uom_qty:sum desc', limit=10)
        data['charts']['top_products'] = [{'id': self._key(p), 'label': self._label(p), 'kg': qty or 0.0,
                                           'revenue': amount or 0.0} for p, qty, amount in top]
        customers = Report._read_group(domain, ['partner_id'], ['price_subtotal:sum', 'product_uom_qty:sum'],
                                       order='price_subtotal:sum desc', limit=8)
        rows = []
        for partner, amount, qty in customers:
            due = partner._mt_receivable_amounts(self.env.company)['due'] if partner else 0.0
            rows.append({'id': self._key(partner), 'name': self._label(partner), 'revenue': amount or 0.0,
                         'kg': qty or 0.0, 'due': due})
        data['lists']['customers'] = rows
        # delivered kg and coils/pieces come from the delivery report (returns negative)
        if self.env.user.has_group('stock.group_stock_user'):
            delivery = self.env['metal.delivery.report']
            ddomain = self._common(f) + self._period(f, 'date')
            if f['lc_id']:
                ddomain.append(('lot_id.mt_lc_id', '=', f['lc_id']))
            (dkg, dcount), = delivery._read_group(ddomain, [], ['weight_qty:sum', 'count_qty:sum'])
            data['kpis'].update(delivered_kg=dkg or 0.0, delivered_count=dcount or 0.0)
            by_day = delivery._read_group(ddomain, ['date:month'], ['weight_qty:sum'])
            delivered = {month.strftime('%b %Y'): qty or 0.0 for month, qty in by_day}
            for row in data['charts']['sales_month']:
                row['delivered'] = delivered.pop(row['label'], 0.0)
            for label, qty in delivered.items():
                data['charts']['sales_month'].append({'label': label, 'revenue': 0.0, 'kg': 0.0, 'delivered': qty})

    def _stock(self, f, data, with_value):
        Count = self.env['metal.stock.count.report']
        domain = self._common(f, partner=False)
        if f['lc_id']:
            domain.append(('lc_id', '=', f['lc_id']))
        domain.append(('warehouse_id', '!=', False))
        (kg, count), = Count._read_group(domain, [], ['weight_qty:sum', 'count_qty:sum'])
        data['kpis'].update(stock_kg=kg or 0.0, stock_count=count or 0.0)
        data['charts']['stock_warehouse'] = [
            {'id': self._key(w), 'label': self._label(w), 'kg': qty or 0.0}
            for w, qty in Count._read_group(domain, ['warehouse_id'], ['weight_qty:sum'], order='weight_qty:sum desc')]
        data['charts']['stock_form'] = [
            {'label': uom.name if uom else self.env._('Loose weight'), 'kg': qty or 0.0, 'count': cnt or 0.0}
            for uom, qty, cnt in Count._read_group(domain, ['count_uom_id'], ['weight_qty:sum', 'count_qty:sum'])
            if qty]
        if with_value:
            quants = self.env['stock.quant'].search(self._common(f, partner=False, warehouse=False, categ=False) + [
                ('location_id.usage', '=', 'internal')] + (
                [('location_id.warehouse_id', '=', f['warehouse_id'])] if f['warehouse_id'] else []) + (
                [('product_id.categ_id', 'child_of', f['categ_id'])] if f['categ_id'] else []) + (
                [('lot_id.mt_lc_id', '=', f['lc_id'])] if f['lc_id'] else []))
            data['kpis']['stock_value'] = sum(quants.mapped('value'))

    def _lcs(self, f, data):
        LC = self.env['metal.lc']
        domain = [('company_id', 'parent_of', self.env.company.id)]
        domain += [('id', '=', f['lc_id'])] if f['lc_id'] else [('state', 'in', RUNNING_LC)]
        if f['partner_id']:
            domain.append(('partner_id', 'child_of', f['partner_id']))
        lcs = LC.search(domain, order='expiry_date asc, id desc', limit=40)
        today = fields.Date.context_today(self)
        rows = []
        for lc in lcs:
            received = lc.received_qty
            rows.append({
                'id': lc.id, 'name': lc.name, 'vendor': lc.partner_id.name or '', 'state': lc.state,
                'state_label': dict(lc._fields['state']._description_selection(self.env)).get(lc.state),
                'amount': lc.amount, 'currency': lc.currency_id.symbol or '',
                'received': received, 'sold': lc.sold_qty, 'stock': lc.remaining_qty,
                'sold_pct': round(lc.sold_qty / received * 100, 1) if received else 0.0,
                'profit': lc.gross_profit, 'margin': lc.margin_pct, 'cost_pending': lc.cost_pending,
                'expiry': str(lc.expiry_date) if lc.expiry_date else '',
                'progress': lc.shipment_progress or '',
                'days_left': (lc.expiry_date - today).days if lc.expiry_date else None,
            })
        data['lists']['lcs'] = rows
        data['kpis'].update(
            lc_running=len([r for r in rows if r['state'] in RUNNING_LC]),
            lc_profit=sum(r['profit'] for r in rows),
            lc_stock_kg=sum(r['stock'] for r in rows),
            lc_cost_pending=sum(r['cost_pending'] for r in rows),
            lc_expiring=len([r for r in rows if r['days_left'] is not None and 0 <= r['days_left'] <= 30]),
        )
        data['charts']['lc_profit'] = sorted(
            [{'id': r['id'], 'label': r['name'], 'profit': r['profit'], 'stock': r['stock']} for r in rows],
            key=lambda r: -abs(r['profit']))[:10]
        sdomain = [('company_id', 'parent_of', self.env.company.id), ('state', 'in', ('draft', 'in_transit', 'arrived'))]
        if f['lc_id']:
            sdomain.append(('lc_id', '=', f['lc_id']))
        data['lists']['shipments'] = [{
            'id': s.id, 'name': s.name, 'code': s.code, 'lc': s.lc_id.name, 'bl': s.bl_number or '',
            'eta': str(s.eta) if s.eta else '', 'state': dict(s._fields['state']._description_selection(self.env)).get(s.state),
            'amount': s.amount_company,
        } for s in self.env['metal.lc.shipment'].search(sdomain, order='eta asc, id', limit=10)]

    @api.model
    def lc_network(self, lc_id):
        """Small, permission-checked graph payload for one LC and its shipments/products."""
        self._check()
        if not self._can()['lc']:
            return {}
        lc = self.env['metal.lc'].search([
            ('id', '=', int(lc_id)), ('company_id', 'parent_of', self.env.company.id)], limit=1)
        if not lc:
            return {}
        shipment_ids = lc.shipment_ids.ids
        stock_by_product = {}
        if shipment_ids and self.env.user.has_group('stock.group_stock_user'):
            for lot, product, qty in self.env['metal.stock.count.report']._read_group(
                    [('company_id', '=', self.env.company.id), ('lot_id.mt_shipment_id', 'in', shipment_ids)],
                    ['lot_id', 'product_id'], ['weight_qty:sum']):
                if lot and lot.mt_shipment_id:
                    key = (lot.mt_shipment_id.id, product.id)
                    stock_by_product[key] = stock_by_product.get(key, 0.0) + (qty or 0.0)
        return {
            'id': lc.id, 'name': lc.name, 'vendor': lc.partner_id.name or '', 'amount': lc.amount,
            'currency': lc.currency_id.symbol or '', 'state': lc.state,
            'shipments': [{
                'id': shipment.id, 'name': shipment.name, 'code': shipment.code,
                'state': dict(shipment._fields['state']._description_selection(self.env)).get(shipment.state),
                'amount': shipment.amount, 'received': shipment.received_qty,
                'cost_pending': shipment.cost_pending,
                'products': [{
                    'id': line.product_id.id, 'name': line.product_id.display_name,
                    'kg': line.qty, 'stock': stock_by_product.get((shipment.id, line.product_id.id), 0.0),
                } for line in shipment.line_ids],
            } for shipment in lc.shipment_ids],
        }

    def _factory(self, f, data):
        Process = self.env['metal.process.order']
        domain = self._common(f, partner=False, categ='product_id.categ_id') + self._period(f, 'date')
        if f['lc_id']:
            domain.append(('lc_id', '=', f['lc_id']))
        done = domain + [('state', '=', 'done')]
        (count, consumed, output, wastage), = Process._read_group(
            done, [], ['__count', 'consumed_qty:sum', 'output_qty:sum', 'wastage_qty:sum'])
        consumed = consumed or 0.0
        data['kpis'].update(cuttings=count, cut_kg=consumed, cut_output_kg=output or 0.0,
                            wastage_kg=wastage or 0.0,
                            wastage_pct=round((wastage or 0.0) / consumed * 100, 2) if consumed else 0.0,
                            cuttings_waiting=Process.search_count(
                                self._common(f, partner=False, categ='product_id.categ_id') + [('state', '=', 'draft')]))
        data['charts']['cutting_week'] = [
            {'label': week.strftime('%d %b'), 'kg': kg or 0.0, 'wastage': waste or 0.0}
            for week, kg, waste in Process._read_group(done, ['date:week'], ['consumed_qty:sum', 'wastage_qty:sum'])]
        data['lists']['cuttings'] = [{
            'id': p.id, 'name': p.name, 'product': p.product_id.display_name, 'lot': p.lot_id.name or '',
            'state': p.state, 'kg': p.consumed_qty or p.output_qty, 'output': p.output_summary or '',
            'date': fields.Datetime.to_string(p.date),
        } for p in Process.search(self._common(f, partner=False, categ='product_id.categ_id'),
                                  order='date desc, id desc', limit=8)]

    def _demand(self, f, data):
        Shortage = self.env['metal.demand.shortage']
        domain = self._common(f) + self._period(f, 'date')
        (short, events), = Shortage._read_group(domain, [], ['short_qty:sum', '__count'])
        data['kpis'].update(short_kg=short or 0.0, short_events=events)
        data['charts']['short_products'] = [
            {'id': self._key(p), 'label': self._label(p), 'kg': qty or 0.0}
            for p, qty in Shortage._read_group(domain, ['product_id'], ['short_qty:sum'],
                                               order='short_qty:sum desc', limit=8)]
        Demand = self.env['metal.market.demand']
        ddomain = self._common(f, partner='end_customer_id', warehouse=False) + [
            ('last_date', '>=', f['date_from']), ('date', '<=', f['date_to'])]
        (demand_count, demand_kg), = Demand._read_group(ddomain, [], ['__count', 'quantity:sum'])
        (open_count,), = Demand._read_group(ddomain + [('state', 'in', ('open', 'quoted'))], [], ['__count'])
        data['kpis'].update(demand_count=demand_count, demand_kg=demand_kg or 0.0, demand_open=open_count)

    def _alerts(self, f, data):
        domain = self._common(f, partner=False) + [('state', '=', 'low')]
        alerts = self.env['metal.stock.alert'].search(domain, limit=10)
        data['kpis']['alerts_low'] = self.env['metal.stock.alert'].search_count(domain)
        data['lists']['alerts'] = [{'id': a.id, 'name': a.name, 'free_kg': a.free_weight, 'min_kg': a.min_weight,
                                    'free_count': a.free_count, 'min_count': a.min_count} for a in alerts]

    def _weighbridge(self, f, data):
        Ticket = self.env['metal.weighbridge.ticket']
        company = [('company_id', '=', self.env.company.id)]
        if f['partner_id']:
            company.append(('partner_id', 'child_of', f['partner_id']))
        on_site = Ticket.search(company + [('state', 'in', ('in', 'out'))], order='date asc', limit=10)
        domain = company + [('state', '=', 'done')] + self._period(f, 'date')
        data['kpis'].update(lorries_on_site=Ticket.search_count(company + [('state', 'in', ('in', 'out'))]),
                            weighed_kg=(Ticket._read_group(domain, [], ['net_weight:sum'])[0][0] or 0.0))
        data['charts']['weighbridge_day'] = [
            {'label': day.strftime('%d %b'), 'direction': direction, 'kg': kg or 0.0}
            for day, direction, kg in Ticket._read_group(domain, ['date:day', 'direction'], ['net_weight:sum'])]
        states = dict(Ticket._fields['state']._description_selection(self.env))
        data['lists']['lorries'] = [{
            'id': t.id, 'name': t.name, 'vehicle': t.vehicle, 'partner': t.partner_id.name or '',
            'direction': t.direction, 'state': t.state, 'state_label': states.get(t.state),
            'weight_in': t.weight_in, 'since': fields.Datetime.to_string(t.time_in or t.date),
        } for t in on_site]

    # ------------------------------------------------------------------ grouped analysis

    def _analysis(self, f, can):
        """One table, grouped as the user chooses: sold, delivered and unserved kg side by side."""
        group_by = f['group_by']
        fields_by_source = {
            'sales': {'product': 'product_id', 'category': 'categ_id', 'customer': 'partner_id',
                      'warehouse': 'warehouse_id', 'salesperson': 'user_id', 'month': 'date:month'},
            'delivery': {'product': 'product_id', 'category': 'categ_id', 'customer': 'partner_id',
                         'warehouse': 'warehouse_id', 'salesperson': 'user_id', 'month': 'date:month'},
            'shortage': {'product': 'product_id', 'category': 'categ_id', 'customer': 'partner_id',
                         'warehouse': 'warehouse_id', 'salesperson': 'user_id', 'month': 'date:month'},
        }
        rows = defaultdict(lambda: {'orders': 0, 'sold_kg': 0.0, 'revenue': 0.0, 'delivered_kg': 0.0,
                                    'short_kg': 0.0})
        labels = {}

        def key_of(value):
            if group_by == 'month':
                return (value.strftime('%Y-%m') if value else '', value.strftime('%b %Y') if value else '—')
            return (value.id if value else 0, value.display_name if value else self.env._('Not set'))

        if can['sales']:
            for value, orders, qty, amount in self.env['sale.report']._read_group(
                    self._common(f) + [('state', '=', 'sale')] + self._period(f, 'date'),
                    [fields_by_source['sales'][group_by]],
                    ['name:count_distinct', 'product_uom_qty:sum', 'price_subtotal:sum']):
                key, label = key_of(value)
                labels[key] = label
                rows[key].update(orders=orders or 0, sold_kg=qty or 0.0, revenue=amount or 0.0)
        if can['stock']:
            ddomain = self._common(f) + self._period(f, 'date')
            if f['lc_id']:
                ddomain.append(('lot_id.mt_lc_id', '=', f['lc_id']))
            for value, qty in self.env['metal.delivery.report']._read_group(
                    ddomain, [fields_by_source['delivery'][group_by]], ['weight_qty:sum']):
                key, label = key_of(value)
                labels[key] = label
                rows[key]['delivered_kg'] = qty or 0.0
        if can['demand']:
            for value, qty in self.env['metal.demand.shortage']._read_group(
                    self._common(f) + self._period(f, 'date'), [fields_by_source['shortage'][group_by]],
                    ['short_qty:sum']):
                key, label = key_of(value)
                labels[key] = label
                rows[key]['short_kg'] = qty or 0.0
        result = [dict(values, key=key, label=labels[key]) for key, values in rows.items()]
        if group_by == 'month':
            result.sort(key=lambda r: r['key'])
        else:
            result.sort(key=lambda r: (-r['sold_kg'], -r['delivered_kg'], -r['short_kg']))
        return {'group_by': group_by, 'rows': result[:100], 'total_rows': len(result)}

    # ------------------------------------------------------------------ drill down

    @api.model
    def open_records(self, target, filters=None, record_id=False):
        """The action behind a KPI or a row, with the dashboard filters applied."""
        self._check()
        f = self._filters(filters)
        actions = {
            'sales': ('sale.action_order_report_all', self._common(f) + [('state', '=', 'sale')] + self._period(f, 'date')),
            'deliveries': ('dotbd_metal_trade.action_metal_delivery_report', self._common(f) + self._period(f, 'date')),
            'stock': ('dotbd_metal_trade.action_metal_stock_count_report',
                      self._common(f, partner=False) + ([('lc_id', '=', f['lc_id'])] if f['lc_id'] else [])),
            'lcs': ('dotbd_metal_trade.action_metal_lc', [('state', 'in', RUNNING_LC)]),
            'shipments': ('dotbd_metal_trade.action_metal_lc_shipment', [('state', 'in', ('draft', 'in_transit', 'arrived'))]),
            'cuttings': ('dotbd_metal_trade.action_metal_process_order',
                         self._common(f, partner=False, categ='product_id.categ_id') + self._period(f, 'date')),
            'shortages': ('dotbd_metal_trade.action_metal_demand_shortage', self._common(f) + self._period(f, 'date')),
            'demand': ('dotbd_metal_trade.action_metal_market_demand',
                       self._common(f, partner='end_customer_id', warehouse=False) + [
                           ('last_date', '>=', f['date_from']), ('date', '<=', f['date_to'])]),
            'alerts': ('dotbd_metal_trade.action_metal_stock_alert', [('state', '=', 'low')]),
            'weighbridge': ('dotbd_metal_trade.action_metal_weighbridge', [('state', 'in', ('in', 'out'))]),
        }
        if target not in actions:
            raise UserError(self.env._('Nothing to open here.'))
        xmlid, domain = actions[target]
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action['domain'] = domain
        action['context'] = {}
        action['target'] = 'current'
        return action
