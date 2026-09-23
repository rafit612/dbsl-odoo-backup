from collections import defaultdict

from odoo import Command, api, fields, models

from ..models.product import _fmt


class MetalDemandPlanning(models.TransientModel):
    """What to buy next: demand against stock, per product (client 2026-09-22).

    The colour is only a suggestion. Lead time, minimum order quantity, shipments already coming, price and
    working capital are decided by the purchase team, so the report shows the facts and leaves the call to them.
    """
    _name = 'metal.demand.planning'
    _description = 'LC Planning — Demand vs Stock'

    date_from = fields.Date('Demand From', required=True,
                            default=lambda self: fields.Date.subtract(fields.Date.context_today(self), days=90))
    date_to = fields.Date('Demand To', required=True, default=lambda self: fields.Date.context_today(self))
    warehouse_id = fields.Many2one('stock.warehouse', 'Warehouse', help="Empty = every warehouse of the company.")
    categ_id = fields.Many2one('product.category', 'Product Category')
    include_incoming = fields.Boolean('Count Goods Already Coming', default=True,
                                      help="Subtract what is already on a confirmed purchase order.")
    line_ids = fields.One2many('metal.demand.planning.line', 'planning_id', 'Products')
    computed = fields.Boolean(default=False)

    def action_compute(self):
        """Build one line per product out of the open demands, the stock and the goods already coming."""
        self.ensure_one()
        self.line_ids.unlink()
        company = self.env.company
        domain = [('company_id', '=', company.id), ('state', 'in', ('open', 'quoted')),
                  ('date', '>=', self.date_from), ('date', '<=', self.date_to)]
        if self.categ_id:
            domain.append(('categ_id', 'child_of', self.categ_id.id))
        confirmed, potential = defaultdict(float), defaultdict(float)
        requests, customers = defaultdict(int), defaultdict(set)
        competitor, direct = defaultdict(float), defaultdict(float)
        for demand in self.env['metal.market.demand'].search(domain):
            bucket = confirmed if demand.confidence == 'high' else potential
            bucket[demand.product_id] += demand.quantity
            requests[demand.product_id] += demand.request_count
            customers[demand.product_id].update(demand.request_ids.mapped('end_customer_id').ids)
            for request in demand.request_ids:
                if request.party_type == 'competitor':
                    competitor[demand.product_id] += request.quantity
                elif request.party_type == 'customer':
                    direct[demand.product_id] += request.quantity

        lines = []
        for product in set(confirmed) | set(potential):
            rows = product._mt_stock_by_location(company, self.warehouse_id)
            stock = sum(row['free'] for row in rows)
            incoming = 0.0
            if self.include_incoming:
                incoming = sum(self.env['stock.move'].sudo()._read_group(
                    [('product_id', '=', product.id), ('company_id', '=', company.id),
                     ('state', 'in', ('confirmed', 'waiting', 'assigned', 'partially_available')),
                     ('picking_code', '=', 'incoming')], [], ['product_qty:sum'])[0]) or 0.0
            lines.append(Command.create({
                'product_id': product.id,
                'confirmed_qty': confirmed.get(product, 0.0),
                'potential_qty': potential.get(product, 0.0),
                'stock_qty': stock,
                'incoming_qty': incoming,
                'request_count': requests.get(product, 0),
                'customer_count': len([cid for cid in customers.get(product, set()) if cid]),
                'competitor_qty': competitor.get(product, 0.0),
                'direct_qty': direct.get(product, 0.0),
            }))
        self.write({'line_ids': lines, 'computed': True})
        return {
            'type': 'ir.actions.act_window', 'res_model': 'metal.demand.planning', 'res_id': self.id,
            'view_mode': 'form', 'target': 'new', 'name': self.env._('LC Planning'),
            'context': self.env.context,
        }

    def action_print(self):
        self.ensure_one()
        return self.env.ref('dotbd_metal_trade.action_report_metal_demand_planning').report_action(self)


class MetalDemandPlanningLine(models.TransientModel):
    _name = 'metal.demand.planning.line'
    _description = 'LC Planning Line'
    _order = 'shortfall desc, id'

    planning_id = fields.Many2one('metal.demand.planning', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Product', required=True)
    product_code = fields.Char('Short Code', related='product_id.default_code')
    categ_id = fields.Many2one(related='product_id.categ_id', string='Category')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    confirmed_qty = fields.Float('Confirmed Demand', digits='Product Unit')
    potential_qty = fields.Float('Potential Demand', digits='Product Unit')
    stock_qty = fields.Float('Current Stock', digits='Product Unit')
    incoming_qty = fields.Float('Already Coming', digits='Product Unit')
    shortfall = fields.Float('Short Of', digits='Product Unit', compute='_compute_review', store=True)
    review = fields.Selection([
        ('buy', 'Buy now'), ('watch', 'Watch'), ('ok', 'Covered'),
    ], 'Suggested Review', compute='_compute_review', store=True)
    request_count = fields.Integer('Requests')
    customer_count = fields.Integer('End Customers')
    competitor_qty = fields.Float('Asked by Competitors', digits='Product Unit')
    direct_qty = fields.Float('Asked by Customers', digits='Product Unit')

    @api.depends('confirmed_qty', 'potential_qty', 'stock_qty', 'incoming_qty')
    def _compute_review(self):
        for line in self:
            covered = line.stock_qty + line.incoming_qty
            line.shortfall = max(line.confirmed_qty - covered, 0.0)
            if line.shortfall > 0:
                line.review = 'buy'
            elif covered < line.confirmed_qty + line.potential_qty:
                line.review = 'watch'
            else:
                line.review = 'ok'
