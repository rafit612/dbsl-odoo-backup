from collections import defaultdict

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..models.metal_access import require_feature
from ..models.product import _fmt
from ..models.stock_move import round_count


class MetalSourceWizard(models.TransientModel):
    """Bring missing stock from another warehouse, or ship it directly from there (03 AD-8)."""
    _name = 'metal.source.wizard'
    _description = 'Get Stock from Another Warehouse'

    picking_id = fields.Many2one('stock.picking', 'Delivery', required=True, readonly=True)
    warehouse_id = fields.Many2one(related='picking_id.picking_type_id.warehouse_id', string='This Warehouse')
    mode = fields.Selection([
        ('transfer', 'Bring it to this warehouse first'),
        ('direct', 'Ship directly from the other warehouse to the customer'),
    ], string='How', default='transfer', required=True)
    line_ids = fields.One2many('metal.source.wizard.line', 'wizard_id', 'Products')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        picking = self.env['stock.picking'].browse(values.get('picking_id') or self.env.context.get('default_picking_id'))
        if not picking:
            return values
        if picking.picking_type_code != 'outgoing' or picking.state in ('done', 'cancel'):
            raise UserError(self.env._("Use this on a delivery that is not done yet."))
        own = picking.picking_type_id.warehouse_id
        lines = []
        for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.product_id.is_storable):
            uom = move.product_id.uom_id
            reserved = move.product_uom._compute_quantity(move.quantity, uom, round=False)
            missing = max(move.product_qty - reserved, 0.0)
            if uom.compare(missing, 0) <= 0:
                continue
            others = [r for r in move.product_id._mt_stock_by_warehouse(move.company_id)
                      if r['warehouse'] != own and uom.compare(r['free'], 0) > 0]
            best = max(others, key=lambda r: r['free'], default=None)
            qty = min(missing, best['free']) if best else 0.0
            lines.append(Command.create({
                'move_id': move.id,
                'missing_qty': missing,
                'source_warehouse_id': best['warehouse'].id if best else False,
                'qty': qty,
                'count_qty': round_count(move.mt_count_qty * qty / move.product_qty, move.mt_count_qty)
                if move.mt_count_qty and move.product_qty else 0.0,
            }))
        if not lines:
            raise UserError(self.env._("Nothing is missing on this delivery: all products are reserved."))
        values['line_ids'] = lines
        return values

    def action_confirm(self):
        self.ensure_one()
        require_feature(self.env, 'group_source_stock', self.env._('Stock from Other Warehouse'))
        delivery = self.picking_id
        lines = self.line_ids.filtered(lambda l: l.source_warehouse_id and l.qty > 0)
        if not lines:
            raise UserError(self.env._("Choose a warehouse and a quantity on at least one line."))
        for line in lines:
            uom = line.product_id.uom_id
            if uom.compare(line.qty, line.source_free_qty) > 0:
                raise UserError(self.env._(
                    "%(warehouse)s has only %(free)s %(unit)s of %(product)s free.",
                    warehouse=line.source_warehouse_id.name, free=_fmt(line.source_free_qty), unit=uom.name,
                    product=line.product_id.display_name))
        by_warehouse = defaultdict(lambda: self.env['metal.source.wizard.line'])
        for line in lines:
            by_warehouse[line.source_warehouse_id] |= line
        created = self.env['stock.picking']
        for warehouse, wh_lines in by_warehouse.items():
            created |= self._create_transfer(warehouse, wh_lines) if self.mode == 'transfer' else self._create_direct(warehouse, wh_lines)

        links = Markup(', ').join(
            Markup('<a href="#" data-oe-model="stock.picking" data-oe-id="%s">%s</a>') % (p.id, p.name) for p in created)
        if self.mode == 'transfer':
            text = self.env._('Transfer requested from another warehouse:')
            title = self.env._('Transfer requested')
            message = self.env._('%s created. Validate it when the goods arrive; this delivery is then reserved again.',
                                 ', '.join(created.mapped('name')))
        else:
            text = self.env._('Part of this delivery ships directly from another warehouse:')
            title = self.env._('Delivery split')
            message = self.env._('%s created for the other warehouse; this delivery was reduced.', ', '.join(created.mapped('name')))
        delivery.message_post(body=Markup('%s %s') % (text, links))
        if delivery.sale_id:
            delivery.sale_id.message_post(body=Markup('%s %s (%s)') % (text, links, delivery.name))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': title, 'message': message,
                       'next': {'type': 'ir.actions.act_window_close'}},
        }

    def _create_transfer(self, warehouse, lines):
        delivery = self.picking_id
        picking = self.env['stock.picking'].create({
            'picking_type_id': warehouse.int_type_id.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': delivery.location_id.id,
            'origin': '%s (%s)' % (delivery.name, delivery.origin) if delivery.origin else delivery.name,
            'mt_source_for_picking_id': delivery.id,
            'move_ids': [Command.create({
                'product_id': line.product_id.id,
                'product_uom': line.product_id.uom_id.id,
                'product_uom_qty': line.qty,
                'mt_count_qty': line.count_qty,
                'mt_count_uom_id': line.move_id.mt_count_uom_id.id,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': delivery.location_id.id,
            }) for line in lines],
        })
        picking.action_confirm()
        picking.action_assign()
        return picking

    def _create_direct(self, warehouse, lines):
        delivery = self.picking_id
        picking = self.env['stock.picking'].create({
            'picking_type_id': warehouse.out_type_id.id,
            'partner_id': delivery.partner_id.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': delivery.location_dest_id.id,
            'origin': delivery.origin,
            'scheduled_date': delivery.scheduled_date,
            'move_ids': [Command.create({
                'product_id': line.product_id.id,
                'product_uom': line.product_id.uom_id.id,
                'product_uom_qty': line.qty,
                'mt_count_qty': line.count_qty,
                'mt_count_uom_id': line.move_id.mt_count_uom_id.id,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': delivery.location_dest_id.id,
                'location_final_id': line.move_id.location_final_id.id,
                'partner_id': line.move_id.partner_id.id,
                'sale_line_id': line.move_id.sale_line_id.id,
                'reference_ids': [Command.set(line.move_id.reference_ids.ids)],
                'mt_sourced_delivery': True,
            }) for line in lines],
        })
        for line in lines:
            move = line.move_id
            move._do_unreserve()
            new_qty = move.product_qty - line.qty
            if move.product_id.uom_id.compare(new_qty, 0) <= 0:
                move._action_cancel()
            else:
                move.write({
                    'product_uom_qty': move.product_id.uom_id._compute_quantity(new_qty, move.product_uom, round=False),
                    'mt_count_qty': max(move.mt_count_qty - line.count_qty, 0.0),
                })
        picking.action_confirm()
        picking.action_assign()
        if delivery.state not in ('done', 'cancel'):
            delivery.action_assign()
        return picking


class MetalSourceWizardLine(models.TransientModel):
    _name = 'metal.source.wizard.line'
    _description = 'Get Stock from Another Warehouse - Line'
    _check_company_auto = True

    wizard_id = fields.Many2one('metal.source.wizard', required=True, ondelete='cascade')
    move_id = fields.Many2one('stock.move', required=True, readonly=True)
    company_id = fields.Many2one(related='move_id.company_id')
    product_id = fields.Many2one(related='move_id.product_id')
    uom_id = fields.Many2one(related='move_id.product_id.uom_id', string='Unit')
    count_uom_id = fields.Many2one(related='move_id.mt_count_uom_id')
    demand_qty = fields.Float(related='move_id.product_qty', string='Ordered')
    missing_qty = fields.Float('Missing', digits='Product Unit', readonly=True)
    source_warehouse_id = fields.Many2one('stock.warehouse', 'From Warehouse', check_company=True)
    source_free_qty = fields.Float('Free There', compute='_compute_source_free_qty', digits='Product Unit')
    qty = fields.Float('Take', digits='Product Unit')
    count_qty = fields.Float('Count', digits='Product Unit')
    stock_hint = fields.Char(related='move_id.mt_stock_hint', string='Stock in Warehouses')

    @api.depends('source_warehouse_id', 'move_id')
    def _compute_source_free_qty(self):
        for line in self:
            line.source_free_qty = line.product_id.with_context(warehouse_id=line.source_warehouse_id.id).free_qty \
                if line.source_warehouse_id else 0.0
