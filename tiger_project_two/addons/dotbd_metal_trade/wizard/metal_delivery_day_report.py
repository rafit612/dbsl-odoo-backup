from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.product import _fmt, counts_text


class MetalDeliveryDayReport(models.TransientModel):
    """What left each warehouse on a day (or between two dates): date, invoice, product, customer and kg, one section
    per warehouse with its total — the store's daily delivery report (client 2026-10-26)."""
    _name = 'metal.delivery.day.report'
    _description = 'Daily Delivery Report'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date_from = fields.Date('From', required=True, default=fields.Date.context_today)
    date_to = fields.Date('To', required=True, default=fields.Date.context_today)
    warehouse_ids = fields.Many2many('stock.warehouse', string='Warehouses', domain="[('company_id', '=', company_id)]",
                                     help="Leave empty for every warehouse.")
    location_ids = fields.Many2many('stock.location', string='Stores',
                                    domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]",
                                    help="Only what left these stores (and the locations inside them). Leave empty "
                                         "for every store.")
    include_returns = fields.Boolean('Customer Returns', default=True,
                                     help="Goods brought back by customers, as negative kg.")

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for report in self:
            if report.date_from > report.date_to:
                raise UserError(self.env._('The start date is after the end date.'))

    def _utc(self, day, end=False):
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        moment = datetime.combine(day + timedelta(days=1) if end else day, time.min)
        return tz.localize(moment).astimezone(pytz.utc).replace(tzinfo=None)

    def _domain(self):
        self.ensure_one()
        domain = [('company_id', '=', self.company_id.id),
                  ('date', '>=', self._utc(self.date_from)), ('date', '<', self._utc(self.date_to, end=True))]
        if self.warehouse_ids:
            domain.append(('warehouse_id', 'in', self.warehouse_ids.ids))
        if self.location_ids:
            domain.append(('location_id', 'child_of', self.location_ids.ids))
        if not self.include_returns:
            domain.append(('kind', '=', 'delivery'))
        return domain

    def _local_date(self, value):
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        return pytz.utc.localize(value).astimezone(tz).date()

    def _sections(self):
        """[{warehouse, rows: [{date, invoice, order, delivery, product, customer, kg, counts, kind}], kg, counts}],
        one row per delivery, product and customer (the coils of one product on one delivery are summed)."""
        self.ensure_one()
        lines = self.env['metal.delivery.report'].search(self._domain(), order='date, id')
        grouped = defaultdict(lambda: {'kg': 0.0, 'counts': defaultdict(float), 'lines': self.env['metal.delivery.report']})
        for line in lines:
            key = (line.warehouse_id, line.picking_id, line.product_id, line.partner_id, line.kind)
            row = grouped[key]
            row['kg'] += line.weight_qty
            if line.count_uom_id:
                row['counts'][line.count_uom_id] += line.count_qty
            row['lines'] |= line
        sections = {}
        for (warehouse, picking, product, partner, kind), row in grouped.items():
            first = row['lines'][0]
            section = sections.setdefault(warehouse, {'warehouse': warehouse.name or self.env._('No warehouse'),
                                                      'rows': [], 'kg': 0.0, 'counts': defaultdict(float)})
            invoices = ', '.join(dict.fromkeys(n for n in row['lines'].mapped('invoice_names') if n))
            section['rows'].append({
                'date': fields.Date.to_string(self._local_date(first.date)),
                'invoice': invoices or self.env._('Not invoiced'), 'invoiced': bool(invoices),
                'order': first.order_id.name or '', 'delivery': picking.name or '',
                'product': product.display_name, 'customer': partner.display_name or '',
                'kg': row['kg'], 'kg_text': _fmt(row['kg']), 'counts': counts_text(row['counts']),
                'kind': kind,
            })
            section['kg'] += row['kg']
            for uom, qty in row['counts'].items():
                section['counts'][uom] += qty
        result = sorted(sections.values(), key=lambda s: s['warehouse'])
        for section in result:
            section['rows'].sort(key=lambda r: (r['date'], r['invoice'], r['delivery'], r['product']))
            section['kg_text'] = _fmt(section['kg'])
            section['counts_text'] = counts_text(section['counts'])
        return result

    def _report_data(self):
        self.ensure_one()
        sections = self._sections()
        total = sum(s['kg'] for s in sections)
        counts = defaultdict(float)
        for section in sections:
            for uom, qty in section['counts'].items():
                counts[uom] += qty
        period = fields.Date.to_string(self.date_from) if self.date_from == self.date_to else '%s – %s' % (
            fields.Date.to_string(self.date_from), fields.Date.to_string(self.date_to))
        return {'sections': sections, 'kg_text': _fmt(total), 'counts_text': counts_text(counts), 'period': period,
                'stores': ', '.join(self.location_ids.mapped('complete_name'))}

    def action_print(self):
        self.ensure_one()
        if not self.env['metal.delivery.report'].search_count(self._domain()):
            raise UserError(self.env._('Nothing was delivered in this period.'))
        return self.env.ref('dotbd_metal_trade.action_report_metal_delivery_day').report_action(self)

    def action_view(self):
        """The same rows on screen, grouped by warehouse, to filter or export."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_delivery_report')
        action.update({'domain': self._domain(), 'context': {'group_by': ['warehouse_id'], 'create': False},
                       'view_mode': 'list,pivot,graph',
                       'views': [(False, 'list'), (False, 'pivot'), (False, 'graph')],
                       'name': self.env._('Deliveries %s', self._report_data()['period'])})
        return action
