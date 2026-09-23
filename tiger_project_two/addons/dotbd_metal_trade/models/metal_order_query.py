from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .product import _fmt, counts_text


class MetalOrderQuery(models.Model):
    """The counter's basket: what the customer asks for, what we really have, and what we lose (client 2026-09-21).

    The salesperson adds products with the wanted quantity, sees free stock per location, and then either quotes
    (available only / full demand / pre-order) or cancels. Whatever we cannot serve is written to the demand report.
    """
    _name = 'metal.order.query'
    _description = 'Order Query'
    _inherit = ['mail.thread']
    _order = 'create_date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Reference', default=lambda self: self.env._('New'), readonly=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    user_id = fields.Many2one('res.users', 'Salesperson', default=lambda self: self.env.user)
    warehouse_id = fields.Many2one(
        'stock.warehouse', 'Warehouse', check_company=True,
        default=lambda self: self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1),
        help="Stock of this warehouse is checked first; leave empty to look at every warehouse.")
    partner_id = fields.Many2one('res.partner', 'Customer', tracking=True,
                                 help="Filled by the customer window when the query is turned into a quotation.")
    partner_type = fields.Selection([('b2b', 'B2B'), ('b2c', 'B2C')], 'Customer Type', default='b2b')
    state = fields.Selection([
        ('draft', 'Checking'), ('quoted', 'Quoted'), ('pre_order', 'Pre-Order'), ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True)
    line_ids = fields.One2many('metal.order.query.line', 'query_id', 'Products', copy=True)
    sale_order_id = fields.Many2one('sale.order', 'Quotation', readonly=True, copy=False)
    shortage_ids = fields.One2many('metal.demand.shortage', 'query_id', 'Unserved Demand', readonly=True)
    asked_summary = fields.Char('Asked', compute='_compute_summary')
    available_summary = fields.Char('Available', compute='_compute_summary')
    short_summary = fields.Char('Short', compute='_compute_summary')
    note = fields.Html('Notes')

    @api.depends('line_ids.asked_qty', 'line_ids.available_qty', 'line_ids.short_qty')
    def _compute_summary(self):
        for query in self:
            query.asked_summary = _fmt(sum(query.line_ids.mapped('asked_qty')))
            query.available_summary = _fmt(sum(query.line_ids.mapped('available_qty')))
            query.short_summary = _fmt(sum(query.line_ids.mapped('short_qty')))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', self.env._('New')) == self.env._('New'):
                company = self.env['res.company'].browse(vals['company_id']) if vals.get('company_id') else self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('metal.order.query') \
                    or self.env._('New')
        return super().create(vals_list)

    # ------------------------------------------------------------------ the four decisions

    def _mt_open_customer_window(self, decision):
        """Every decision goes through one customer window first (search by name or mobile, or create)."""
        self.ensure_one()
        require_feature(self.env, 'group_order_query', self.env._('Order Query'))
        if not self.line_ids:
            raise UserError(self.env._("Add at least one product first."))
        if self.state != 'draft':
            raise UserError(self.env._("This query is already %s.", dict(self._fields['state'].selection)[self.state]))
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_query_customer')
        action['context'] = {'default_query_id': self.id, 'default_decision': decision,
                             'default_partner_id': self.partner_id.id, 'default_partner_type': self.partner_type}
        return action

    def action_mt_quote_available(self):
        return self._mt_open_customer_window('quote_available')

    def action_mt_quote_full(self):
        return self._mt_open_customer_window('full_demand')

    def action_mt_pre_order(self):
        return self._mt_open_customer_window('pre_order')

    def action_mt_cancel(self):
        return self._mt_open_customer_window('cancelled')

    def _mt_apply(self, decision):
        """Called by the customer window once the customer is known."""
        self.ensure_one()
        quantity_field = {'quote_available': 'available_qty', 'full_demand': 'asked_qty',
                          'pre_order': 'asked_qty'}.get(decision)
        order = self.env['sale.order']
        if quantity_field:
            lines = []
            for line in self.line_ids:
                qty = line[quantity_field]
                if line.product_id.uom_id.compare(qty, 0) <= 0:
                    continue
                values = {'product_id': line.product_id.id, 'product_uom_qty': qty}
                if line.count_uom_id:
                    values['mt_count_uom_id'] = line.count_uom_id.id
                    values['mt_count_qty'] = line.asked_count if quantity_field == 'asked_qty' else line.available_count
                lines.append(Command.create(values))
            if not lines and decision != 'pre_order':
                raise UserError(self.env._(
                    "Nothing is available to quote. Use \"Pre-Order Quotation\" to record the demand instead."))
            order = self.env['sale.order'].create({
                'partner_id': self.partner_id.id,
                'warehouse_id': self.warehouse_id.id or False,
                'user_id': self.user_id.id,
                'origin': self.name,
                'order_line': lines,
            })
        self._mt_record_shortage(decision)
        self.state = {'quote_available': 'quoted', 'full_demand': 'quoted',
                      'pre_order': 'pre_order', 'cancelled': 'cancel'}[decision]
        self.sale_order_id = order.id or False
        self.message_post(body=self.env._(
            'Decision: %(decision)s. Unserved demand recorded: %(short)s.',
            decision=dict(self.env['metal.demand.shortage']._fields['source'].selection)[decision],
            short=self.short_summary))
        if order:
            return {
                'type': 'ir.actions.act_window', 'res_model': 'sale.order', 'res_id': order.id,
                'view_mode': 'form', 'name': self.env._('Quotation'),
            }
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False,
                       'title': self.env._('Demand recorded'),
                       'message': self.env._('%s kg kept for the forecast report.', self.short_summary),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def _mt_record_shortage(self, decision):
        """What we could not give the customer, per product."""
        Shortage = self.env['metal.demand.shortage']
        for line in self.line_ids:
            served = line.available_qty if decision == 'quote_available' else (
                0.0 if decision in ('pre_order', 'cancelled') else line.available_qty)
            Shortage._mt_record(
                line.product_id, line.asked_qty, served, decision,
                company_id=self.company_id.id, partner_id=self.partner_id.id or False,
                user_id=self.user_id.id, warehouse_id=self.warehouse_id.id or False,
                count_uom_id=line.count_uom_id.id or False, asked_count=line.asked_count,
                served_count=line.available_count if decision == 'quote_available' else 0.0,
                query_id=self.id, note=self.env._('From order query %s', self.name))

    def action_mt_view_shortages(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_demand_shortage')
        action.update({'domain': [('query_id', '=', self.id)], 'context': {'create': False}})
        return action


class MetalOrderQueryLine(models.Model):
    _name = 'metal.order.query.line'
    _description = 'Order Query Line'
    _check_company_auto = True

    query_id = fields.Many2one('metal.order.query', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='query_id.company_id', store=True)
    product_id = fields.Many2one('product.product', 'Product', required=True, check_company=True,
                                 domain="[('is_storable', '=', True)]")
    product_code = fields.Char('Short Code', related='product_id.default_code')
    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    count_uom_id = fields.Many2one('uom.uom', 'Form', compute='_compute_count_uom_id', store=True, readonly=False,
                                   precompute=True, domain="[('id', 'in', mt_allowed_count_uom_ids)]")
    asked_count = fields.Float('Coils / Pieces', digits='Product Unit')
    asked_qty = fields.Float('Asked Weight', digits='Product Unit', required=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    available_qty = fields.Float('Available', digits='Product Unit', compute='_compute_availability')
    available_count = fields.Float('Available Coils / Pieces', digits='Product Unit', compute='_compute_availability')
    short_qty = fields.Float('Short', digits='Product Unit', compute='_compute_availability')
    location_text = fields.Char('Where it is', compute='_compute_availability')
    state_text = fields.Char('Status', compute='_compute_availability')

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for line in self:
            line.mt_allowed_count_uom_ids = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('product_id')
    def _compute_count_uom_id(self):
        for line in self:
            forms = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id
            if line.count_uom_id not in forms:
                line.count_uom_id = forms[:1]

    @api.onchange('asked_count', 'count_uom_id')
    def _onchange_mt_asked_count(self):
        """Typing 4 coils pre-fills the weight, exactly like a quotation line does."""
        if self.asked_count and self.count_uom_id and not self.asked_qty:
            nominal = self.product_id.product_tmpl_id._mt_nominal_weight(self.count_uom_id)
            if nominal:
                self.asked_qty = self.asked_count * nominal

    @api.depends('product_id', 'asked_qty', 'count_uom_id', 'query_id.warehouse_id')
    def _compute_availability(self):
        for line in self:
            product, warehouse = line.product_id, line.query_id.warehouse_id
            if not product:
                line.available_qty = line.available_count = line.short_qty = 0.0
                line.location_text = line.state_text = False
                continue
            company = line.company_id or self.env.company
            rows = product._mt_stock_by_location(company, warehouse)
            free = sum(row['free'] for row in rows)
            counts = defaultdict(float)
            for row in rows:
                for uom, qty in row['free_counts'].items():
                    counts[uom] += qty
            line.available_qty = min(free, line.asked_qty) if line.asked_qty else free
            line.available_count = counts.get(line.count_uom_id, 0.0) if line.count_uom_id else 0.0
            line.short_qty = max(line.asked_qty - free, 0.0)
            line.location_text = ' · '.join(
                '%s: %s' % (row['location'].complete_name, _fmt(row['free'])) for row in rows[:4]) or self.env._('No stock')
            if product.uom_id.compare(line.short_qty, 0) <= 0:
                line.state_text = self.env._('Available')
            elif free > 0:
                line.state_text = self.env._('Partly available — short %s', _fmt(line.short_qty))
            else:
                line.state_text = self.env._('Not in stock')
