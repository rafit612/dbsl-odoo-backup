from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .product import _fmt


class MetalWeighbridgeTicket(models.Model):
    """The big scale at the gate: the lorry weighed loaded and empty, the difference is the goods (client 2026-09-21).

    Gross = lorry with the goods, tare = empty lorry, net = gross - tare. Printed twice, one copy kept and one handed
    over, exactly like the paper slip.
    """
    _name = 'metal.weighbridge.ticket'
    _description = 'Weighbridge Ticket'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Ticket No.', required=True, default=lambda self: self.env._('New'), readonly=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date = fields.Datetime(required=True, default=fields.Datetime.now, tracking=True)
    direction = fields.Selection([
        ('in', 'Goods Coming In'), ('out', 'Goods Going Out'),
    ], required=True, default='in', tracking=True)
    vehicle = fields.Char('Vehicle', required=True, tracking=True)
    partner_id = fields.Many2one('res.partner', 'Buyer / Seller', tracking=True)
    goods = fields.Char('Goods', help="What is on the lorry, e.g. SS or Aluminium.")
    gross_weight = fields.Float('Gross Weight', digits='Product Unit', tracking=True,
                                help="Lorry with the goods.")
    gross_time = fields.Datetime('Gross Weighed At')
    tare_weight = fields.Float('Tare Weight', digits='Product Unit', tracking=True, help="Empty lorry.")
    tare_time = fields.Datetime('Tare Weighed At')
    net_weight = fields.Float('Net Weight', digits='Product Unit', compute='_compute_net', store=True)
    charge = fields.Monetary('Charge', currency_field='currency_id')
    currency_id = fields.Many2one(related='company_id.currency_id')
    handler = fields.Char('Handler', default=lambda self: self.env.user.name)
    remark = fields.Text('Remark', help="Free text, e.g. the lots or coils on the lorry.")
    picking_id = fields.Many2one('stock.picking', 'Transfer', check_company=True,
                                 help="The receipt or delivery this lorry carried.")
    picking_weight = fields.Float('Weight on the Transfer', digits='Product Unit', compute='_compute_difference')
    difference = fields.Float('Scale − Transfer', digits='Product Unit', compute='_compute_difference',
                              help="Net weight on the scale minus the weight on the transfer.")
    state = fields.Selection([('draft', 'Weighing'), ('done', 'Done')], default='draft', tracking=True)

    @api.depends('gross_weight', 'tare_weight')
    def _compute_net(self):
        for ticket in self:
            ticket.net_weight = max(ticket.gross_weight - ticket.tare_weight, 0.0) if ticket.tare_weight else 0.0

    @api.depends('picking_id', 'net_weight')
    def _compute_difference(self):
        for ticket in self:
            lines = ticket.picking_id.move_ids.move_line_ids
            ticket.picking_weight = sum(lines.mapped('quantity_product_uom')) or sum(
                ticket.picking_id.move_ids.mapped('product_qty'))
            ticket.difference = ticket.net_weight - ticket.picking_weight if ticket.picking_id else 0.0

    @api.onchange('gross_weight')
    def _onchange_gross_weight(self):
        if self.gross_weight and not self.gross_time:
            self.gross_time = fields.Datetime.now()

    @api.onchange('tare_weight')
    def _onchange_tare_weight(self):
        if self.tare_weight and not self.tare_time:
            self.tare_time = fields.Datetime.now()

    @api.onchange('picking_id')
    def _onchange_picking_id(self):
        if self.picking_id:
            self.partner_id = self.picking_id.partner_id
            self.direction = 'out' if self.picking_id.picking_type_code == 'outgoing' else 'in'

    @api.model_create_multi
    def create(self, vals_list):
        require_feature(self.env, 'group_weighbridge', self.env._('Weighbridge'))
        for vals in vals_list:
            if vals.get('name', self.env._('New')) == self.env._('New'):
                company = self.env['res.company'].browse(vals['company_id']) if vals.get('company_id') else self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('metal.weighbridge.ticket') \
                    or self.env._('New')
        return super().create(vals_list)

    def action_done(self):
        require_feature(self.env, 'group_weighbridge', self.env._('Weighbridge'))
        for ticket in self:
            if not ticket.gross_weight or not ticket.tare_weight:
                raise UserError(self.env._("Weigh the lorry both loaded and empty before closing the ticket."))
            if ticket.tare_weight >= ticket.gross_weight:
                raise UserError(self.env._(
                    "The empty lorry (%(tare)s) cannot weigh as much as the loaded one (%(gross)s).",
                    tare=_fmt(ticket.tare_weight), gross=_fmt(ticket.gross_weight)))
        self.write({'state': 'done'})
        for ticket in self.filtered('picking_id'):
            ticket.picking_id.message_post(body=self.env._(
                'Weighbridge %(ticket)s: net %(net)s kg on the scale, %(transfer)s kg on the transfer.',
                ticket=ticket.name, net=_fmt(ticket.net_weight), transfer=_fmt(ticket.picking_weight)))

    def action_draft(self):
        self.write({'state': 'draft'})

    def action_print(self):
        return self.env.ref('dotbd_metal_trade.action_report_metal_weighbridge').report_action(self)
