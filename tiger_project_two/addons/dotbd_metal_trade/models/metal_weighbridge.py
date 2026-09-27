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
    # the two weighings as the clerk takes them: when the lorry arrives, and when it leaves
    weight_in = fields.Float('Weight In', digits='Product Unit', tracking=True,
                             help="The lorry on the scale when it arrives: loaded if goods come in, empty if goods go out.")
    time_in = fields.Datetime('Weighed In At')
    weight_out = fields.Float('Weight Out', digits='Product Unit', tracking=True,
                              help="The lorry on the scale when it leaves: empty if goods came in, loaded if goods go out.")
    time_out = fields.Datetime('Weighed Out At')
    # gross = loaded lorry, tare = empty lorry, whichever weighing that was
    gross_weight = fields.Float('Gross Weight', digits='Product Unit', compute='_compute_gross_tare', store=True,
                                help="Lorry with the goods.")
    gross_time = fields.Datetime('Gross Weighed At', compute='_compute_gross_tare', store=True)
    tare_weight = fields.Float('Tare Weight', digits='Product Unit', compute='_compute_gross_tare', store=True,
                               help="Empty lorry.")
    tare_time = fields.Datetime('Tare Weighed At', compute='_compute_gross_tare', store=True)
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
    state = fields.Selection([
        ('in', 'Weighed In'), ('out', 'Weighed Out'), ('done', 'Done'),
    ], default='in', required=True, tracking=True, group_expand=True,
        help="Weighed In: the lorry arrived and was weighed. Weighed Out: it is on the scale again before leaving. "
             "Done: both weighings checked, the ticket can be printed.")

    @api.depends('direction', 'weight_in', 'time_in', 'weight_out', 'time_out')
    def _compute_gross_tare(self):
        for ticket in self:
            first, second = (ticket.weight_in, ticket.time_in), (ticket.weight_out, ticket.time_out)
            loaded, empty = (first, second) if ticket.direction == 'in' else (second, first)
            ticket.gross_weight, ticket.gross_time = loaded
            ticket.tare_weight, ticket.tare_time = empty

    @api.depends('gross_weight', 'tare_weight')
    def _compute_net(self):
        for ticket in self:
            both = ticket.gross_weight and ticket.tare_weight
            ticket.net_weight = max(ticket.gross_weight - ticket.tare_weight, 0.0) if both else 0.0

    @api.depends('picking_id', 'net_weight')
    def _compute_difference(self):
        for ticket in self:
            lines = ticket.picking_id.move_ids.move_line_ids
            ticket.picking_weight = sum(lines.mapped('quantity_product_uom')) or sum(
                ticket.picking_id.move_ids.mapped('product_qty'))
            ticket.difference = ticket.net_weight - ticket.picking_weight if ticket.picking_id else 0.0

    @api.onchange('weight_in')
    def _onchange_weight_in(self):
        if self.weight_in and not self.time_in:
            self.time_in = fields.Datetime.now()

    @api.onchange('weight_out')
    def _onchange_weight_out(self):
        if self.weight_out and not self.time_out:
            self.time_out = fields.Datetime.now()

    @api.model
    def _mt_stamp_times(self, vals):
        now = fields.Datetime.now()
        for weight, stamp in (('weight_in', 'time_in'), ('weight_out', 'time_out')):
            if vals.get(weight) and not vals.get(stamp):
                vals[stamp] = now
        return vals

    @api.onchange('picking_id')
    def _onchange_picking_id(self):
        if self.picking_id:
            self.partner_id = self.picking_id.partner_id
            self.direction = 'out' if self.picking_id.picking_type_code == 'outgoing' else 'in'

    @api.model_create_multi
    def create(self, vals_list):
        require_feature(self.env, 'group_weighbridge', self.env._('Weighbridge'))
        for vals in vals_list:
            self._mt_stamp_times(vals)
            if vals.get('name', self.env._('New')) == self.env._('New'):
                company = self.env['res.company'].browse(vals['company_id']) if vals.get('company_id') else self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('metal.weighbridge.ticket') \
                    or self.env._('New')
        return super().create(vals_list)

    def write(self, vals):
        for weight, stamp in (('weight_in', 'time_in'), ('weight_out', 'time_out')):
            if vals.get(weight) and stamp not in vals:
                # a first weight stamps the time; a correction keeps the time of the weighing
                for ticket in self.filtered(lambda t: not t[stamp]):
                    super(MetalWeighbridgeTicket, ticket).write({stamp: fields.Datetime.now()})
        return super().write(vals)

    def action_weigh_out(self):
        """The lorry is back on the scale to leave: the second weighing can be typed."""
        require_feature(self.env, 'group_weighbridge', self.env._('Weighbridge'))
        for ticket in self:
            if not ticket.weight_in:
                raise UserError(self.env._("Type the weight of the lorry when it came in first."))
        self.filtered(lambda t: t.state == 'in').write({'state': 'out'})

    def action_done(self):
        require_feature(self.env, 'group_weighbridge', self.env._('Weighbridge'))
        for ticket in self:
            if not ticket.weight_in or not ticket.weight_out:
                raise UserError(self.env._("Weigh the lorry both when it comes in and when it goes out."))
            if ticket.tare_weight >= ticket.gross_weight:
                raise UserError(self.env._(
                    "The empty lorry (%(tare)s kg) cannot weigh as much as the loaded one (%(gross)s kg). "
                    "Check the weights, or the direction: goods coming in means the lorry is heavier when it "
                    "arrives; goods going out means it is heavier when it leaves.",
                    tare=_fmt(ticket.tare_weight), gross=_fmt(ticket.gross_weight)))
        self.write({'state': 'done'})
        for ticket in self.filtered('picking_id'):
            ticket.picking_id.message_post(body=self.env._(
                'Weighbridge %(ticket)s: net %(net)s kg on the scale, %(transfer)s kg on the transfer.',
                ticket=ticket.name, net=_fmt(ticket.net_weight), transfer=_fmt(ticket.picking_weight)))

    def action_draft(self):
        """Reopen a closed ticket to correct the second weighing."""
        self.filtered(lambda t: t.state == 'done').write({'state': 'out'})

    def action_back_in(self):
        self.filtered(lambda t: t.state == 'out').write({'state': 'in'})

    def action_print(self):
        return self.env.ref('dotbd_metal_trade.action_report_metal_weighbridge').report_action(self)
