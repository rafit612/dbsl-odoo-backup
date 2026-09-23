from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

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

    date_from = fields.Date('From', required=True,
                            default=lambda self: fields.Date.context_today(self) - relativedelta(months=1))
    date_to = fields.Date('To', required=True, default=fields.Date.context_today)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    categ_id = fields.Many2one('product.category', 'Product Category')
    product_id = fields.Many2one('product.product', 'Product')
    uom_id = fields.Many2one('uom.uom', default=lambda self: self.env.ref('uom.product_uom_kgm'))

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
        if self.product_id:
            return [(product_field, '=', self.product_id.id)]
        if self.categ_id:
            return [('%s.categ_id' % product_field, 'child_of', self.categ_id.id)]
        return []

    def _request_domain(self):
        return [('company_id', '=', self.company_id.id), ('date', '>=', self.date_from),
                ('date', '<=', self.date_to)] + self._product_domain()

    def _demand_domain(self):
        # a demand counts in the period when anybody asked for it in the period
        return [('company_id', '=', self.company_id.id), ('last_date', '>=', self.date_from),
                ('date', '<=', self.date_to)] + self._product_domain()

    def _unfulfilled_domain(self):
        return self._demand_domain() + [('state', 'in', ('open', 'quoted', 'lost', 'expired'))]

    def _shortage_domain(self):
        return [('company_id', '=', self.company_id.id), ('date', '>=', self.date_from),
                ('date', '<', self.date_to + relativedelta(days=1))] + self._product_domain()

    def _delivery_domain(self):
        return self._shortage_domain()

    @api.depends('date_from', 'date_to', 'company_id', 'categ_id', 'product_id')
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
        return True  # saving the filters recomputes the figures

    def _open(self, xmlid, domain, context=None):
        self.ensure_one()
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
