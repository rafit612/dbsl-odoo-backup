"""Management overview. All reads use the requesting user's ACLs and record rules."""
from collections import defaultdict
from datetime import datetime, time, timedelta
from math import sqrt

import pytz

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .garment_plan import CURRENT_STAGES

# The board shows one pill per stage an order passes through. 'done' is the terminal marker of
# current_stage, not a stage of its own, so it is not a column. Labels come from the field's own
# selection, so they stay translated and cannot drift from the stage names used everywhere else.
PIPELINE_KEYS = [key for key, _label in CURRENT_STAGES if key != 'done']


class GarmentDashboard(models.Model):
    _inherit = 'garment.plan'

    @api.model
    def get_management_dashboard(self, filters=None):
        if not self.env.user.has_group('dotbd_garment_planning.group_garment_user'):
            raise AccessError(_('Garments access is required.'))
        filters = filters or {}
        domain = [('company_id', 'in', self.env.companies.ids), ('state', 'not in', ['cancel', 'superseded'])]
        basis = filters.get('date_basis', 'create_date')
        if basis not in ('create_date', 'commitment_date'):
            raise ValidationError(_('Choose a supported date basis.'))
        start = fields.Date.to_date(filters.get('date_from'))
        end = fields.Date.to_date(filters.get('date_to'))
        if start and end and start > end:
            raise ValidationError(_('Start date must be before end date.'))
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        for date, operator in ((start, '>='), (end + timedelta(days=1) if end else None, '<')):
            if date:
                value = tz.localize(datetime.combine(date, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
                domain.append((basis, operator, fields.Datetime.to_string(value)))
        for key in ('partner_id', 'style_id', 'season_id', 'production_manager_id'):
            if filters.get(key):
                domain.append((key, '=', int(filters[key])))
        for key in ('state', 'current_stage'):
            if filters.get(key):
                domain.append((key, '=', filters[key]))
        plans = self.search(domain)
        today = fields.Date.context_today(self)
        stages = dict(self.fields_get(['current_stage'])['current_stage']['selection'])
        groups = defaultdict(lambda: {'ordered': 0, 'produced': 0, 'delivered': 0, 'ids': []})
        months = defaultdict(float)
        stage_counts = defaultdict(int)
        histogram = [0] * 5
        rows, scatter = [], []
        status_label = dict(self.fields_get(['yarn_status'])['yarn_status']['selection'])
        group = filters.get('group_by', 'current_stage')
        if group not in ('current_stage', 'partner_id', 'style_id', 'season_id', 'production_manager_id'):
            raise ValidationError(_('Choose a supported grouping.'))
        for p in plans:
            due = fields.Datetime.context_timestamp(self, p.commitment_date).date() if p.commitment_date else None
            remaining = max(p.qty_pcs - p.qty_delivered, 0)
            late = max((today - due).days, 0) if due and remaining else 0
            label = stages.get(p.current_stage, _('Not set')) if group == 'current_stage' else (p[group].display_name or _('Not set'))
            g = groups[label]
            g['ids'].append(p.id)
            for key, value in (('ordered', p.qty_pcs), ('produced', p.qty_produced), ('delivered', p.qty_delivered)):
                g[key] += value
            months[fields.Datetime.context_timestamp(self, p.create_date).strftime('%Y-%m')] += p.qty_pcs
            stage_counts[stages.get(p.current_stage, _('Not set'))] += 1
            if remaining:
                histogram[0 if not late else 1 if late <= 7 else 2 if late <= 14 else 3 if late <= 30 else 4] += 1
            completion = p.qty_produced / p.qty_pcs * 100 if p.qty_pcs else 0
            if p.qty_pcs > 0:
                scatter.append({'x': p.qty_pcs, 'y': round(completion, 2), 'name': p.name, 'id': p.id})
            production_status = 'done' if p.fg_status == 'done' else ('progress' if p.mo_status != 'none' else 'none')
            values_by_key = {'yarn': p.yarn_status, 'fabric': p.fabric_status, 'dyeing': p.dyeing_status,
                             'bom': p.bom_status, 'cutting': p.cutting_status, 'embroidery': p.embroidery_status,
                             'production': production_status, 'packing': p.packing_status,
                             'delivery': p.delivery_status}
            pipeline = [{'key': key, 'label': stages[key], 'status': values_by_key[key] or 'none',
                         'status_label': status_label.get(values_by_key[key]) or _('Not set')}
                        for key in PIPELINE_KEYS]
            rows.append({'id': p.id, 'name': p.name, 'customer': p.partner_id.display_name,
                         'stage': stages.get(p.current_stage), 'due': str(due) if due else '',
                         'ordered': p.qty_pcs, 'produced': p.qty_produced, 'delivered': p.qty_delivered,
                         'wip': max(p.qty_pcs - p.qty_produced, 0),
                         'ready': max(p.qty_produced - p.qty_delivered, 0), 'late': late,
                         'completion': round(completion, 1), 'pipeline': pipeline})
        options = {}
        # Options come from visible plans, so inaccessible customer/style names are not disclosed.
        visible = self.search([('company_id', 'in', self.env.companies.ids), ('state', 'not in', ['cancel', 'superseded'])])
        for key in ('partner_id', 'style_id', 'season_id', 'production_manager_id'):
            options[key] = [{'id': r.id, 'name': r.display_name} for r in visible.mapped(key).sorted('display_name')]
        options['current_stage'] = [{'id': key, 'name': name} for key, name in CURRENT_STAGES]
        quality = []
        quality_domain = [('plan_id', 'in', plans.ids)]
        for result, count in self.env['garment.fabric.roll']._read_group(quality_domain, ['result'], ['__count']):
            quality.append({'label': dict(self.env['garment.fabric.roll']._fields['result'].selection)[result], 'value': count})
        rejections = self.env['garment.rejection'].search(quality_domain + [('state', '!=', 'cancel')])
        defects = defaultdict(int)
        for rejection in rejections:
            for defect in rejection.defect_ids:
                defects[defect.display_name] += 1
        inventory = []
        stock_domain = [('company_id', 'in', self.env.companies.ids), ('location_id.usage', '=', 'internal'),
                        ('product_id.garment_item_type', 'in', ['yarn', 'grey_fabric', 'dyed_fabric', 'garment', 'accessory', 'packing'])]
        for product, qty, reserved in self.env['stock.quant']._read_group(stock_domain, ['product_id'], ['quantity:sum', 'reserved_quantity:sum']):
            inventory.append({'id': product.id, 'name': product.display_name, 'unit': product.uom_id.display_name,
                              'on_hand': qty, 'reserved': reserved, 'free': qty - reserved})
        shipment_domain = [('garment_plan_id', 'in', plans.ids), ('picking_type_code', '=', 'outgoing'), ('state', '!=', 'cancel')]
        shipments = [{'label': dict(self.env['stock.picking']._fields['state'].selection)[state], 'value': count}
                     for state, count in self.env['stock.picking']._read_group(shipment_domain, ['state'], ['__count'])]
        workorders = self.env['mrp.workorder'].search_count([
            ('production_id.garment_plan_id', 'in', plans.ids), ('state', '=', 'progress')])
        commercial = []
        invoices = []
        can_cost = self.env.user.has_group('dotbd_garment_planning.group_garment_costing')
        if can_cost:
            orders = self.env['sale.order'].search([('id', 'in', plans.sale_order_id.ids)])
            for currency in orders.currency_id:
                selected = orders.filtered(lambda o: o.currency_id == currency)
                # margin = revenue - cost, and the cost is the product's own. With no cost on the products
                # the margin simply repeats the order value, which a manager reads as profit; say so instead.
                costed = any(line.purchase_price for line in selected.order_line)
                commercial.append({'currency': currency.name, 'orders': len(selected),
                                   'untaxed': sum(selected.mapped('amount_untaxed')),
                                   'margin': sum(selected.mapped('margin')), 'costed': costed})
            moves = self.env['account.move'].search([
                ('company_id', 'in', self.env.companies.ids), ('state', '=', 'posted'),
                ('move_type', 'in', ['out_invoice', 'out_refund']),
                ('invoice_line_ids.sale_line_ids.order_id', 'in', orders.ids)])
            for currency in moves.currency_id:
                selected = moves.filtered(lambda m: m.currency_id == currency)
                invoices.append({'currency': currency.name, 'count': len(selected),
                                 'billed': sum(m.amount_total * (1 if m.move_type == 'out_invoice' else -1) for m in selected),
                                 'outstanding': sum(m.amount_residual * (1 if m.move_type == 'out_invoice' else -1) for m in selected)})
        active_filters = []
        for key, label in [('partner_id', _('Customer')), ('style_id', _('Style')), ('season_id', _('Season')),
                           ('production_manager_id', _('Manager')), ('current_stage', _('Stage'))]:
            if filters.get(key):
                name = next((o['name'] for o in options[key] if str(o['id']) == str(filters[key])), _('No matching records'))
                active_filters.append('%s: %s' % (label, name))
        if filters.get('state'):
            active_filters.append(_('Status: %s', dict(self._fields['state'].selection).get(filters['state'], filters['state'])))
        correlation = None
        if len(scatter) >= 3:
            xs, ys = [s['x'] for s in scatter], [s['y'] for s in scatter]
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            denominator = sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
            if denominator:
                correlation = round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denominator, 3)
        return {'generated_at': fields.Datetime.to_string(fields.Datetime.now()), 'domain': domain,
                'active_filters': ', '.join(active_filters) or _('All customers, styles, seasons, managers and stages'),
                'shipments': shipments, 'shipment_domain': shipment_domain, 'active_workorders': workorders, 'invoices': invoices,
                'company': ', '.join(self.env.companies.mapped('name')), 'options': options,
                'scope': '%s: %s → %s' % (_('Created') if basis == 'create_date' else _('Promised delivery'), start or _('All dates'), end or _('All dates')),
                'count': len(rows), 'rows': sorted(rows, key=lambda r: (-r['late'], r['due'] or '9999', r['id'])),
                'pipeline_stages': [stages[key] for key in PIPELINE_KEYS],
                'totals': {key: sum(r[key] for r in rows) for key in ('ordered', 'produced', 'delivered', 'wip', 'ready')},
                'late_count': sum(1 for r in rows if r['late']),
                'groups': [{'label': label, **values} for label, values in sorted(groups.items())],
                'months': [{'label': label, 'value': value} for label, value in sorted(months.items())],
                'stages': [{'label': label, 'value': value} for label, value in stage_counts.items()],
                'histogram': [{'label': label, 'value': value} for label, value in zip([_('Not overdue / no date'), _('1–7 days'), _('8–14 days'), _('15–30 days'), _('31+ days')], histogram)],
                'scatter': scatter, 'correlation': correlation, 'quality': quality,
                'rejections': len(rejections), 'open_rejections': len(rejections.filtered(lambda r: r.state != 'done')),
                'defects': [{'label': label, 'value': value} for label, value in sorted(defects.items())],
                'inventory': sorted(inventory, key=lambda r: (r['free'], r['name'])),
                'stock_domain': stock_domain, 'commercial': commercial, 'can_cost': can_cost}
