from collections import defaultdict

from markupsafe import Markup

from odoo import api, fields, models

from .metal_access import require_feature
from .product import counts_text
from .stock_move import round_count


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    mt_adjust_state = fields.Selection([
        ('none', 'Not a Sales Return'),
        ('pending', 'Waiting for Decision'),
        ('exchange', 'Exchanged'),
        ('credit', 'Credited'),
        ('no_change', 'No Financial Change'),
    ], string='Return Adjustment', default='none', copy=False, tracking=True, index=True)
    mt_count_summary = fields.Char('Coils / Pieces', compute='_compute_mt_count_summary')
    mt_source_for_picking_id = fields.Many2one(
        'stock.picking', 'Supplies Delivery', copy=False, index='btree_not_null', readonly=True,
        help="Delivery that waits for this transfer.")
    mt_supply_picking_ids = fields.One2many('stock.picking', 'mt_source_for_picking_id', 'Supply Transfers')
    mt_supply_count = fields.Integer('Supply Transfer Count', compute='_compute_mt_supply_count')
    mt_has_shortage = fields.Boolean('Short of Stock', compute='_compute_mt_has_shortage')

    @api.depends('move_ids.mt_count_qty', 'move_ids.mt_count_uom_id', 'move_ids.state')
    def _compute_mt_count_summary(self):
        for picking in self:
            totals = defaultdict(float)
            for move in picking.move_ids.filtered(lambda m: m.state != 'cancel' and m.mt_count_qty and m.mt_count_uom_id):
                totals[move.mt_count_uom_id] += move.mt_count_qty
            picking.mt_count_summary = counts_text(totals)

    def _compute_mt_supply_count(self):
        for picking in self:
            picking.mt_supply_count = len(picking.mt_supply_picking_ids)

    @api.depends('state', 'picking_type_code', 'move_ids.state', 'move_ids.quantity', 'move_ids.product_uom_qty')
    def _compute_mt_has_shortage(self):
        for picking in self:
            picking.mt_has_shortage = (
                picking.picking_type_code == 'outgoing'
                and picking.state in ('confirmed', 'waiting', 'assigned')
                and any(move.product_id.is_storable and move.uom_id.compare(move.quantity, move.product_uom_qty) < 0
                        for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))))

    # ------------------------------------------------------------------ validation hooks

    def _mt_fill_lc_lots(self):
        for line in self.move_line_ids.filtered(
                lambda l: not l.lot_id and not l.lot_name and l.product_id.tracking == 'lot'):
            lc = line.move_id._mt_lc()
            if not lc:
                continue
            lot = self.env['stock.lot']._mt_find_lc_lot(lc, line.product_id, line.company_id)
            if lot:
                line.lot_id = lot
            else:
                line.lot_name = lc.name

    def button_validate(self):
        self._mt_fill_lc_lots()
        return super().button_validate()

    def _action_done(self):
        res = super()._action_done()
        for picking in self.filtered(lambda p: p.state == 'done'):
            if (picking.return_id and picking.picking_type_code == 'incoming' and picking.sale_id
                    and picking.mt_adjust_state == 'none'):
                picking.mt_adjust_state = 'pending'
                picking.sale_id.message_post(body=Markup('%s <a href="#" data-oe-model="stock.picking" data-oe-id="%s">%s</a>. %s') % (
                    self.env._('Customer return received:'), picking.id, picking.name,
                    self.env._('Use "Adjust Returns" to exchange the goods or give credit.')))
            delivery = picking.mt_source_for_picking_id
            if delivery and delivery.state not in ('done', 'cancel'):
                delivery.action_assign()
                delivery.message_post(body=Markup('%s <a href="#" data-oe-model="stock.picking" data-oe-id="%s">%s</a>. %s') % (
                    self.env._('Stock arrived with transfer'), picking.id, picking.name,
                    self.env._('Availability was checked again.')))
        return res

    # ------------------------------------------------------------------ actions

    def action_mt_source_stock(self):
        self.ensure_one()
        require_feature(self.env, 'group_source_stock', self.env._('Stock from Other Warehouse'))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Get Stock from Another Warehouse'),
            'res_model': 'metal.source.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_picking_id': self.id},
        }

    def action_mt_view_supply(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock.action_picking_tree_all')
        action.update({'domain': [('id', 'in', self.mt_supply_picking_ids.ids)], 'context': {'create': False}})
        return action


# 20.0 removed the stock.return.picking wizard: a return is created straight
# from the picking (_create_return), and the per-move values come from
# stock.picking._prepare_return_move_default_values instead of a wizard line.
class StockPickingReturnCounts(models.Model):
    _inherit = 'stock.picking'

    def _prepare_return_move_default_values(self, move_id):
        vals = super()._prepare_return_move_default_values(move_id)
        if move_id.mt_count_qty and move_id.quantity:
            # the whole move is returned here, so the piece count carries over
            vals['mt_count_qty'] = round_count(move_id.mt_count_qty, move_id.mt_count_qty)
        return vals
