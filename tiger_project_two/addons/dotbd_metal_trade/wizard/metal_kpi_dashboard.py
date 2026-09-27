from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..models.metal_access import require_feature


class MetalKpiDashboard(models.TransientModel):
    """Demand and stock KPIs for one period on one screen; every figure opens the records behind it.

    Headline = the underlying market demand (one row per real need, echoes removed), next to the raw request
    count that would overstate it. Supporting figures follow the client's list: requests, unique end customers,
    direct vs competitor demand, linked/duplicate and unverified requests, unfulfilled demand, sales against demand,
    plus demand we could not serve, deliveries and low-stock alerts.
    """
    _name = 'metal.kpi.dashboard'
    _description = 'Metal Trade KPIs'

    def _compute_display_name(self):
        for board in self:
            board.display_name = self.env._('Metal Trade KPIs')

    date_from = fields.Date('From', required=True,
                            default=lambda self: fields.Date.context_today(self) - relativedelta(months=1))
    date_to = fields.Date('To', required=True, default=fields.Date.context_today)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    categ_id = fields.Many2one('product.category', 'Product Category')
    product_id = fields.Many2one('product.product', 'Product')
    uom_id = fields.Many2one('uom.uom', default=lambda self: self.env.ref('uom.product_uom_kgm'))

    customer_id = fields.Many2one('res.partner', 'Customer / Requesting Party',
        help="Matches the requesting party or end customer. Orders and deliveries match their customer.")
    search_text = fields.Char('Quick Search', help="Search product name or short code.")
    analysis_source = fields.Selection([
        ('demand', 'Unique Market Demand'), ('request', 'Demand Requests'),
        ('order', 'Confirmed Sales Orders'),
    ], default='demand', required=True)
    group_by = fields.Selection([
        ('product', 'Product / Short Code'), ('customer', 'Customer'),
        ('month', 'Month'), ('state', 'Status'),
    ], default='product', required=True)
    analysis_html = fields.Html('Charts and Summary', compute='_compute_analysis', sanitize=False)
    request_ids = fields.Many2many('metal.demand.request', compute='_compute_analysis', string='Request Details')
    demand_ids = fields.Many2many('metal.market.demand', compute='_compute_analysis', string='Demand Details')
    order_count = fields.Integer('Confirmed Orders', compute='_compute_analysis')
    ordered_qty = fields.Float('Ordered Weight', compute='_compute_analysis', digits='Product Unit')

    @api.constrains('date_from', 'date_to', 'company_id')
    def _check_filters(self):
        for board in self:
            if board.date_from > board.date_to:
                raise ValidationError(self.env._('The start date must be on or before the end date.'))
            if board.company_id not in self.env.companies:
                raise ValidationError(self.env._('Choose a company enabled in your company selector.'))

    # headline
    demand_count = fields.Integer('Unique Market Demand', compute='_compute_kpis')
    demand_qty = fields.Float('Underlying Demand', digits='Product Unit', compute='_compute_kpis')
    # supporting
    request_count = fields.Integer('Requests', compute='_compute_kpis')
    asked_qty = fields.Float('Asked in Total', digits='Product Unit', compute='_compute_kpis')
    end_customer_count = fields.Integer('Unique End Customers', compute='_compute_kpis')
    direct_qty = fields.Float('Direct Demand', digits='Product Unit', compute='_compute_kpis')
    competitor_qty = fields.Float('Competitor Demand', digits='Product Unit', compute='_compute_kpis')
    duplicate_count = fields.Integer('Linked / Duplicate Requests', compute='_compute_kpis')
    unverified_count = fields.Integer('Unverified Requests', compute='_compute_kpis')
    unfulfilled_count = fields.Integer('Unfulfilled Demand', compute='_compute_kpis')
    unfulfilled_qty = fields.Float('Unfulfilled Quantity', digits='Product Unit', compute='_compute_kpis')
    sold_qty = fields.Float('Sales Against Demand', digits='Product Unit', compute='_compute_kpis')
    # served / stock
    lost_qty = fields.Float('Demand Not Served', digits='Product Unit', compute='_compute_kpis')
    lost_count = fields.Integer('Times Not Served', compute='_compute_kpis')
    delivered_qty = fields.Float('Delivered', digits='Product Unit', compute='_compute_kpis')
    low_alert_count = fields.Integer('Low Stock Alerts', compute='_compute_kpis')

    def _product_domain(self, product_field='product_id'):
        self.ensure_one()
        domain = []
        if self.product_id:
            domain.append((product_field, '=', self.product_id.id))
        if self.categ_id:
            domain.append(('%s.categ_id' % product_field, 'child_of', self.categ_id.id))
        if self.search_text and self.search_text.strip():
            domain += ['|', ('%s.name' % product_field, 'ilike', self.search_text.strip()),
                       ('%s.default_code' % product_field, 'ilike', self.search_text.strip())]
        return domain

    def _customer_domain(self, field='partner_id'):
        return [(field, '=', self.customer_id.id)] if self.customer_id else []

    def _request_domain(self):
        return [('company_id', '=', self.company_id.id), ('date', '>=', self.date_from),
                ('date', '<=', self.date_to)] + self._product_domain() + (
                    ['|', ('partner_id', '=', self.customer_id.id),
                     ('end_customer_id', '=', self.customer_id.id)] if self.customer_id else [])

    def _demand_domain(self):
        # a demand counts in the period when anybody asked for it in the period
        return [('company_id', '=', self.company_id.id), ('last_date', '>=', self.date_from),
                ('date', '<=', self.date_to)] + self._product_domain() + (
                    ['|', ('end_customer_id', '=', self.customer_id.id),
                     ('request_ids.partner_id', '=', self.customer_id.id)] if self.customer_id else [])

    def _unfulfilled_domain(self):
        return self._demand_domain() + [('state', 'in', ('open', 'quoted', 'lost', 'expired'))]

    def _shortage_domain(self):
        return [('company_id', '=', self.company_id.id), ('date', '>=', self.date_from),
                ('date', '<', self.date_to + relativedelta(days=1))] + self._product_domain() + self._customer_domain()

    def _delivery_domain(self):
        return self._shortage_domain()

    @api.depends('date_from', 'date_to', 'company_id', 'categ_id', 'product_id', 'customer_id', 'search_text')
    def _compute_kpis(self):
        Request = self.env['metal.demand.request']
        Demand = self.env['metal.market.demand']
        for board in self:
            requests = Request.search(board._request_domain())
            demands = Demand.search(board._demand_domain())
            board.request_count = len(requests)
            board.asked_qty = sum(requests.mapped('quantity'))
            board.end_customer_count = len(requests.mapped(lambda r: r.end_customer_id or r.partner_id))
            board.direct_qty = sum(requests.filtered(lambda r: r.party_type == 'customer').mapped('quantity'))
            board.competitor_qty = sum(requests.filtered(lambda r: r.party_type == 'competitor').mapped('quantity'))
            board.duplicate_count = len(requests.filtered(
                lambda r: r.state == 'duplicate' or (r.demand_id and r.demand_id.request_count > 1)))
            board.unverified_count = len(requests.filtered(lambda r: r.state == 'new'))
            board.demand_count = len(demands)
            board.demand_qty = sum(demands.mapped('quantity'))
            board.sold_qty = sum(demands.mapped('sold_qty'))
            unfulfilled = demands.filtered(lambda d: d.state in ('open', 'quoted', 'lost', 'expired'))
            board.unfulfilled_count = len(unfulfilled)
            board.unfulfilled_qty = sum(max(d.quantity - d.sold_qty, 0.0) for d in unfulfilled)
            (lost_qty, lost_count), = self.env['metal.demand.shortage']._read_group(
                board._shortage_domain(), [], ['short_qty:sum', '__count'])
            board.lost_qty, board.lost_count = lost_qty or 0.0, lost_count
            # figures only, for sales people without stock rights; the domains keep them to one company
            (delivered,), = self.env['metal.delivery.report'].sudo()._read_group(
                board._delivery_domain(), [], ['weight_qty:sum'])
            board.delivered_qty = delivered or 0.0
            board.low_alert_count = self.env['metal.stock.alert'].sudo().search_count(
                [('company_id', '=', board.company_id.id), ('state', '=', 'low')] + board._product_domain())

    @api.model
    def action_open(self):
        require_feature(self.env, 'group_order_query', self.env._('Order Query'))
        board = self.create({})
        return {'type': 'ir.actions.act_window', 'name': self.env._('Metal Trade KPIs'), 'res_model': self._name,
                'res_id': board.id, 'view_mode': 'form', 'target': 'current'}

    def action_refresh(self):
        require_feature(self.env, 'group_order_query', self.env._('Order Query'))
        self.invalidate_recordset()
        return True

    def _open(self, xmlid, domain, context=None):
        self.ensure_one()
        require_feature(self.env, 'group_order_query', self.env._('Order Query'))
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action.update({'domain': domain, 'context': dict(context or {}), 'target': 'current'})
        return action

    def action_view_demands(self):
        return self._open('dotbd_metal_trade.action_metal_market_demand', self._demand_domain())

    def action_view_unfulfilled(self):
        return self._open('dotbd_metal_trade.action_metal_market_demand', self._unfulfilled_domain())

    def action_view_requests(self):
        return self._open('dotbd_metal_trade.action_metal_demand_request', self._request_domain())

    def action_view_direct(self):
        return self._open('dotbd_metal_trade.action_metal_demand_request',
                          self._request_domain() + [('party_type', '=', 'customer')])

    def action_view_competitor(self):
        return self._open('dotbd_metal_trade.action_metal_demand_request',
                          self._request_domain() + [('party_type', '=', 'competitor')])

    def action_view_duplicates(self):
        return self._open('dotbd_metal_trade.action_metal_demand_request', self._request_domain() + [
            '|', ('state', '=', 'duplicate'), ('demand_id.request_count', '>', 1)])

    def action_view_unverified(self):
        return self._open('dotbd_metal_trade.action_metal_demand_request',
                          self._request_domain() + [('state', '=', 'new')])

    def action_view_lost(self):
        return self._open('dotbd_metal_trade.action_metal_demand_shortage', self._shortage_domain())

    def action_view_delivered(self):
        return self._open('dotbd_metal_trade.action_metal_delivery_report', self._delivery_domain())

    def action_view_alerts(self):
        return self._open('dotbd_metal_trade.action_metal_stock_alert',
                          [('company_id', '=', self.company_id.id), ('state', '=', 'low')] + self._product_domain())

    def _order_domain(self):
        # sale.report normalizes quantities to the product UoM. Only kg products belong here.
        return [('company_id', '=', self.company_id.id), ('state', '=', 'sale'),
                ('date', '>=', self.date_from),
                ('date', '<', self.date_to + relativedelta(days=1)),
                ('product_id.uom_id', '=', self.env.ref('uom.product_uom_kgm').id)
                ] + self._product_domain() + self._customer_domain()

    def _analysis_spec(self):
        self.ensure_one()
        if self.analysis_source == 'order':
            return ('sale.report', self._order_domain(), 'product_uom_qty', 'partner_id',
                    'sale.action_order_report_all')
        if self.analysis_source == 'request':
            return ('metal.demand.request', self._request_domain(), 'quantity', 'partner_id',
                    'dotbd_metal_trade.action_metal_demand_request')
        return ('metal.market.demand', self._demand_domain(), 'quantity', 'end_customer_id',
                'dotbd_metal_trade.action_metal_market_demand')

    def _analysis_rows(self):
        model, domain, measure, customer, _action = self._analysis_spec()
        group = {'product': 'product_id', 'customer': customer, 'month': 'date:month',
                 'state': 'state'}[self.group_by]
        Model = self.env[model]
        if not Model.has_access('read'):
            return []
        groups = Model._read_group(domain, [group], [measure + ':sum', '__count'])
        states = dict(Model._fields['state']._description_selection(self.env))
        rows = []
        for key, qty, count in groups:
            code = ''
            if self.group_by in ('product', 'customer'):
                label = key.display_name if key else self.env._('Unspecified')
                if self.group_by == 'product' and key:
                    code = key.default_code or ''
            elif self.group_by == 'month':
                label = key.strftime('%Y-%m') if key else self.env._('Unspecified')
            else:
                label = states.get(key, key) or self.env._('Unspecified')
            rows.append({'label': label, 'code': code, 'qty': qty or 0.0, 'count': count})
        rows.sort(key=lambda row: row['label'] if self.group_by == 'month' else -row['qty'])
        maximum = max((abs(row['qty']) for row in rows), default=0) or 1
        for row in rows:
            row['width'] = round(abs(row['qty']) / maximum * 100, 2)
        return rows

    @api.depends('date_from', 'date_to', 'company_id', 'categ_id', 'product_id',
                 'customer_id', 'search_text', 'group_by', 'analysis_source')
    def _compute_analysis(self):
        for board in self:
            board.request_ids = self.env['metal.demand.request'].search(board._request_domain())
            board.demand_ids = self.env['metal.market.demand'].search(board._demand_domain())
            orders = self.env['sale.report']
            board.order_count, board.ordered_qty = 0, 0.0
            if orders.has_access('read'):
                (count, qty), = orders._read_group(board._order_domain(), [],
                    ['order_reference:count_distinct', 'product_uom_qty:sum'])
                board.order_count, board.ordered_qty = count, qty or 0.0
            board.analysis_html = self.env['ir.qweb']._render(
                'dotbd_metal_trade.kpi_analysis_content', {'board': board, 'rows': board._analysis_rows()})

    def _analysis_action(self, mode):
        _model, domain, measure, customer, xmlid = self._analysis_spec()
        group = {'product': 'product_id', 'customer': customer, 'month': 'date:month',
                 'state': 'state'}[self.group_by]
        action = self._open(xmlid, domain, {'group_by': [group], 'graph_measure': measure,
                                          'pivot_measures': [measure]})
        action['views'] = [(False, kind) for kind in dict.fromkeys([mode, 'list', 'graph', 'pivot', 'form'])]
        action['view_mode'] = ','.join(kind for _id, kind in action['views'])
        return action

    def action_analysis_graph(self):
        return self._analysis_action('graph')

    def action_analysis_table(self):
        return self._analysis_action('pivot')

    def action_analysis_list(self):
        return self._analysis_action('list')

    def action_view_orders(self):
        require_feature(self.env, 'group_order_query', self.env._('Order Query'))
        reports = self.env['sale.report'].search(self._order_domain())
        return self._open('sale.action_orders', [('id', 'in', [r.order_reference.id for r in reports if r.order_reference._name == 'sale.order'])])

    def action_download_pdf(self):
        self.ensure_one()
        require_feature(self.env, 'group_order_query', self.env._('Order Query'))
        return self.env.ref('dotbd_metal_trade.action_report_metal_kpi').report_action(self, config=False)
