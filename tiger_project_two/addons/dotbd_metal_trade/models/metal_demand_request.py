from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .product import _fmt

PARTY_TYPES = [
    ('customer', 'Direct Customer'),
    ('competitor', 'Competitor'),
    ('trader', 'Trader / Dealer'),
    ('agent', 'Agent / Broker'),
    ('other', 'Other'),
]


class MetalMarketDemand(models.Model):
    """The real demand behind the requests (client 2026-09-22).

    Three traders asking for the same project is one demand of 1,000 kg, not three of 1,000 kg. Requests are
    grouped here so the company plans its LC on the underlying quantity, never on the echo.
    """
    _name = 'metal.market.demand'
    _description = 'Market Demand'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Demand ID', required=True, default=lambda self: self.env._('New'), readonly=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    date = fields.Date('First Asked', default=fields.Date.context_today, required=True)
    last_date = fields.Date('Last Asked', compute='_compute_requests', store=True)
    product_id = fields.Many2one('product.product', 'Product', required=True, check_company=True, index=True)
    product_code = fields.Char('Short Code', related='product_id.default_code', store=True)
    categ_id = fields.Many2one(related='product_id.categ_id', store=True, string='Product Category')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    end_customer_id = fields.Many2one('res.partner', 'End Customer', index='btree_not_null',
                                      help="Who will really use the metal, when it is known.")
    quantity = fields.Float('Underlying Quantity', digits='Product Unit', required=True,
                            help="What the market really needs. Not the sum of the requests: several parties often "
                                 "ask for the very same lot of metal.")
    asked_total = fields.Float('Asked in Total', digits='Product Unit', compute='_compute_requests', store=True,
                               help="Everything the requests add up to, echoes included.")
    confidence = fields.Selection([
        ('high', 'High — confirmed'), ('medium', 'Medium'), ('low', 'Low — rumour'),
    ], default='medium', required=True, tracking=True)
    state = fields.Selection([
        ('open', 'Open'), ('quoted', 'Quoted'), ('won', 'Won'), ('lost', 'Lost'), ('expired', 'Expired'),
    ], default='open', required=True, tracking=True)
    request_ids = fields.One2many('metal.demand.request', 'demand_id', 'Requests')
    request_count = fields.Integer(compute='_compute_requests', store=True)
    party_count = fields.Integer('Parties Asking', compute='_compute_requests', store=True)
    has_competitor = fields.Boolean('Competitor Asked', compute='_compute_requests', store=True)
    sold_qty = fields.Float('Sold Against It', digits='Product Unit', compute='_compute_sold')
    note = fields.Char('Notes')

    _name_uniq = models.Constraint('unique(name, company_id)', 'This demand ID already exists.')

    @api.depends('request_ids.quantity', 'request_ids.partner_id', 'request_ids.party_type', 'request_ids.date')
    def _compute_requests(self):
        for demand in self:
            requests = demand.request_ids
            demand.request_count = len(requests)
            demand.asked_total = sum(requests.mapped('quantity'))
            demand.party_count = len(requests.mapped('partner_id'))
            demand.has_competitor = any(r.party_type == 'competitor' for r in requests)
            demand.last_date = max(requests.mapped('date'), default=demand.date)

    @api.depends('request_ids.sale_order_id')
    def _compute_sold(self):
        for demand in self:
            orders = demand.request_ids.sale_order_id.filtered(lambda o: o.state in ('sale', 'done'))
            lines = orders.order_line.filtered(lambda l: l.product_id == demand.product_id)
            demand.sold_qty = sum(lines.mapped('qty_delivered'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', self.env._('New')) == self.env._('New'):
                company = self.env['res.company'].browse(vals['company_id']) if vals.get('company_id') else self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('metal.market.demand') \
                    or self.env._('New')
        return super().create(vals_list)

    def action_view_requests(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_demand_request')
        action.update({'domain': [('demand_id', '=', self.id)], 'context': {'default_demand_id': self.id}})
        return action


class MetalDemandRequest(models.Model):
    """One party asking for metal: the raw material of the market demand report (client 2026-09-22)."""
    _name = 'metal.demand.request'
    _description = 'Demand Request'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Reference', default=lambda self: self.env._('New'), readonly=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    date = fields.Date(required=True, default=fields.Date.context_today, index=True)
    partner_id = fields.Many2one('res.partner', 'Requesting Party', required=True, tracking=True)
    party_type = fields.Selection(PARTY_TYPES, 'Party Type', default='customer', required=True, tracking=True)
    end_customer_id = fields.Many2one('res.partner', 'End Customer',
                                      help="The party that will use the metal, when you know it.")
    product_id = fields.Many2one('product.product', 'Product', required=True, check_company=True, index=True,
                                 domain="[('is_storable', '=', True)]")
    product_code = fields.Char('Short Code', related='product_id.default_code', store=True)
    categ_id = fields.Many2one(related='product_id.categ_id', store=True, string='Category')
    quantity = fields.Float('Quantity', digits='Product Unit', required=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    count_uom_id = fields.Many2one('uom.uom', 'Form', help="Coil, Piece... as the party asked for it.")
    count_qty = fields.Float('Coils / Pieces', digits='Product Unit')
    user_id = fields.Many2one('res.users', 'Salesperson', default=lambda self: self.env.user, tracking=True)
    warehouse_id = fields.Many2one('stock.warehouse', 'Warehouse', check_company=True)
    stock_available = fields.Float('Free Stock', digits='Product Unit', compute='_compute_stock')
    coverage = fields.Selection([
        ('yes', 'In Stock'), ('partial', 'Partly in Stock'), ('no', 'Not in Stock'),
    ], 'Stock Available?', compute='_compute_stock', search='_search_coverage')
    demand_id = fields.Many2one('metal.market.demand', 'Demand ID', check_company=True, index='btree_not_null',
                                tracking=True, help="The underlying demand this request belongs to. Several "
                                                    "requests for the same metal share one demand.")
    state = fields.Selection([
        ('new', 'New'),
        ('verified', 'Verified'),
        ('duplicate', 'Same as Another'),
        ('quoted', 'Quoted'),
        ('won', 'Won'),
        ('lost', 'Lost'),
        ('expired', 'Expired'),
    ], default='new', required=True, tracking=True)
    confidence = fields.Selection([
        ('high', 'High — confirmed'), ('medium', 'Medium'), ('low', 'Low — rumour'),
    ], default='medium', required=True, tracking=True)
    sale_order_id = fields.Many2one('sale.order', 'Quotation / Order', index='btree_not_null')
    query_id = fields.Many2one('metal.order.query', 'Order Query', index='btree_not_null')
    shortage_id = fields.Many2one('metal.demand.shortage', 'Recorded Shortage', index='btree_not_null')
    note = fields.Char('Notes')

    @api.depends('product_id', 'quantity', 'warehouse_id')
    def _compute_stock(self):
        for request in self:
            product = request.product_id
            if not product:
                request.stock_available = 0.0
                request.coverage = 'no'
                continue
            rows = product._mt_stock_by_location(request.company_id, request.warehouse_id)
            free = sum(row['free'] for row in rows)
            request.stock_available = free
            if product.uom_id.compare(free, request.quantity) >= 0 and request.quantity:
                request.coverage = 'yes'
            elif free > 0:
                request.coverage = 'partial'
            else:
                request.coverage = 'no'

    def _search_coverage(self, operator, value):
        """Stock moves all the time, so coverage is computed, not stored; searching checks it now.

        Odoo 19 normalises a domain value to 'in' with an OrderedSet, so both shapes are handled.
        """
        wanted = set(value) if isinstance(value, (list, tuple, set, frozenset)) else {value}
        negative = operator in ('not in', '!=')
        open_requests = self.search([('state', 'in', ('new', 'verified', 'duplicate', 'quoted'))])
        matching = open_requests.filtered(lambda r: (r.coverage in wanted) != negative)
        return [('id', 'in', matching.ids)]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', self.env._('New')) == self.env._('New'):
                company = self.env['res.company'].browse(vals['company_id']) if vals.get('company_id') else self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('metal.demand.request') \
                    or self.env._('New')
        requests = super().create(vals_list)
        requests._mt_attach_demand()
        return requests

    def _mt_attach_demand(self):
        """Give every request a demand: the matching open one, or a new one."""
        for request in self.filtered(lambda r: not r.demand_id):
            twin = request._mt_find_same_demand()
            if twin:
                request.demand_id = twin
                # the underlying quantity is the biggest ask, never the sum of the echoes
                if request.product_id.uom_id.compare(request.quantity, twin.quantity) > 0:
                    twin.quantity = request.quantity
                request.state = 'duplicate' if request.state == 'new' else request.state
                twin.message_post(body=request.env._(
                    '%(party)s also asked for %(qty)s %(unit)s of this demand.',
                    party=request.partner_id.display_name, qty=_fmt(request.quantity),
                    unit=request.uom_id.name))
            else:
                request.demand_id = self.env['metal.market.demand'].create({
                    'company_id': request.company_id.id,
                    'product_id': request.product_id.id,
                    'end_customer_id': request.end_customer_id.id or False,
                    'quantity': request.quantity,
                    'date': request.date,
                    'confidence': request.confidence,
                })

    def _mt_find_same_demand(self, days=30):
        """An open demand for the same product and the same end customer, asked around the same time."""
        self.ensure_one()
        if not self.end_customer_id:
            return self.env['metal.market.demand']
        domain = [
            ('company_id', '=', self.company_id.id),
            ('product_id', '=', self.product_id.id),
            ('end_customer_id', '=', self.end_customer_id.id),
            ('state', '=', 'open'),
            ('date', '>=', fields.Date.subtract(self.date, days=days)),
        ]
        return self.env['metal.market.demand'].search(domain, order='date desc', limit=1)

    def action_verify(self):
        require_feature(self.env, 'group_order_query', self.env._('Order Query'))
        self.write({'state': 'verified'})
        for request in self:
            if request.demand_id.confidence != 'high' and request.confidence == 'high':
                request.demand_id.confidence = 'high'

    def action_mark_lost(self):
        self.write({'state': 'lost'})

    def action_link_demand(self):
        """Open the demands this request could belong to, so the seller can link it by hand."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_market_demand')
        action.update({
            'domain': [('product_id', '=', self.product_id.id), ('state', '=', 'open')],
            'context': {'create': False},
            'name': self.env._('Demands for %s', self.product_id.display_name),
        })
        return action

    def action_view_demand(self):
        self.ensure_one()
        if not self.demand_id:
            raise UserError(self.env._("This request is not attached to a demand yet."))
        return {'type': 'ir.actions.act_window', 'res_model': 'metal.market.demand',
                'res_id': self.demand_id.id, 'view_mode': 'form'}
