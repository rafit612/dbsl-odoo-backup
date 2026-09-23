from odoo import api, fields, models

from .product import _fmt

SHORTAGE_SOURCES = [
    ('short_delivery', 'Delivered Less Than Ordered'),
    ('quote_available', 'Quoted Only the Available Stock'),
    ('full_demand', 'Quoted the Full Demand'),
    ('pre_order', 'Pre-Order (Nothing in Stock)'),
    ('cancelled', 'Customer Left Without Ordering'),
]


class MetalDemandShortage(models.Model):
    """Demand the company could not serve, so purchasing can see what the market wanted (client 2026-09-21)."""
    _name = 'metal.demand.shortage'
    _description = 'Unserved Demand'
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Reference', compute='_compute_name')
    date = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    product_id = fields.Many2one('product.product', 'Product', required=True, check_company=True, index=True)
    product_code = fields.Char('Short Code', help="The product's short code when the demand was recorded.")
    categ_id = fields.Many2one(related='product_id.categ_id', store=True, string='Product Category')
    count_uom_id = fields.Many2one('uom.uom', 'Form', help="Coil, Piece... as the customer asked for it.")
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')

    asked_qty = fields.Float('Asked', digits='Product Unit', required=True)
    served_qty = fields.Float('Served', digits='Product Unit')
    short_qty = fields.Float('Short', digits='Product Unit', compute='_compute_short', store=True)
    asked_count = fields.Float('Asked Coils / Pieces', digits='Product Unit')
    served_count = fields.Float('Served Coils / Pieces', digits='Product Unit')
    short_count = fields.Float('Short Coils / Pieces', digits='Product Unit', compute='_compute_short', store=True)

    partner_id = fields.Many2one('res.partner', 'Customer', index=True)
    user_id = fields.Many2one('res.users', 'Salesperson', default=lambda self: self.env.user)
    warehouse_id = fields.Many2one('stock.warehouse', 'Warehouse', check_company=True)
    source = fields.Selection(SHORTAGE_SOURCES, required=True, index=True)
    sale_order_id = fields.Many2one('sale.order', 'Sales Order', index='btree_not_null')
    picking_id = fields.Many2one('stock.picking', 'Delivery', index='btree_not_null')
    query_id = fields.Many2one('metal.order.query', 'Order Query', index='btree_not_null', ondelete='set null')
    note = fields.Char('Note')

    @api.depends('asked_qty', 'served_qty', 'asked_count', 'served_count')
    def _compute_short(self):
        for record in self:
            record.short_qty = max(record.asked_qty - record.served_qty, 0.0)
            record.short_count = max(record.asked_count - record.served_count, 0.0)

    @api.depends('product_id', 'short_qty')
    def _compute_name(self):
        for record in self:
            record.name = '%s — %s %s' % (record.product_id.display_name, _fmt(record.short_qty),
                                          record.uom_id.name or '')

    @api.model
    def _mt_record(self, product, asked_qty, served_qty, source, **extra):
        """Write one shortage row; nothing is stored when everything was served."""
        product = product.exists()
        if not product or product.uom_id.compare(asked_qty, served_qty) <= 0:
            return self.browse()
        values = {
            'product_id': product.id,
            'product_code': product.default_code or False,
            'asked_qty': asked_qty,
            'served_qty': served_qty,
            'source': source,
        }
        values.update({key: value for key, value in extra.items() if value is not None})
        return self.create(values)
