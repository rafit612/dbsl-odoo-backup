from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..models.product import _fmt


class MetalCoilPicker(models.TransientModel):
    """Pick the actual coils for a sale line: which lot, what it weighs, where it lies (client 2026-09-21)."""
    _name = 'metal.coil.picker'
    _description = 'Choose Coils'
    _check_company_auto = True

    sale_line_id = fields.Many2one('sale.order.line', required=True, readonly=True)
    move_id = fields.Many2one('stock.move', readonly=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True)
    product_id = fields.Many2one('product.product', readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', 'Warehouse', readonly=True)
    count_uom_id = fields.Many2one('uom.uom', 'Form', readonly=True)
    uom_id = fields.Many2one('uom.uom', 'Unit', readonly=True)
    line_ids = fields.One2many('metal.coil.picker.line', 'wizard_id', 'Coils')
    selected_count = fields.Integer('Chosen', compute='_compute_selected')
    selected_weight = fields.Float('Chosen Weight', compute='_compute_selected', digits='Product Unit')

    @api.depends('line_ids.selected', 'line_ids.weight')
    def _compute_selected(self):
        for wizard in self:
            chosen = wizard.line_ids.filtered('selected')
            wizard.selected_count = sum(chosen.mapped('count'))
            wizard.selected_weight = sum(chosen.mapped('weight'))

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        line = self.env['sale.order.line'].browse(self.env.context.get('default_sale_line_id'))
        if not line:
            return values
        product = line.product_id
        company = line.company_id or self.env.company
        warehouse = line.order_id.warehouse_id
        values.update({
            'company_id': company.id, 'product_id': product.id, 'warehouse_id': warehouse.id,
            'count_uom_id': line.mt_count_uom_id.id, 'uom_id': product.uom_id.id,
        })
        values['line_ids'] = [Command.create(vals) for vals in self._mt_available_lines(product, company, warehouse, line)]
        if not values['line_ids']:
            raise UserError(self.env._(
                "No coil of %s is free in %s. Either the stock is reserved elsewhere, or these coils were never "
                "split into their own lots on the receipt (button \"Split into Coils\").",
                product.display_name, warehouse.display_name or company.display_name))
        return values

    @api.model
    def _mt_available_lines(self, product, company, warehouse, sale_line):
        """One row per lot and location, with the count of that form and the free weight."""
        domain = [('product_id', '=', product.id), ('location_id.usage', '=', 'internal'),
                  ('company_id', '=', company.id), ('quantity', '>', 0)]
        if warehouse:
            domain.append(('location_id', 'child_of', warehouse.view_location_id.id))
        quants = self.env['stock.quant'].sudo().search(domain)
        counts = defaultdict(lambda: defaultdict(float))
        count_domain = [('product_id', '=', product.id), ('count_uom_id', '!=', False)]
        for lot, location, uom, count in self.env['metal.stock.count.report'].sudo()._read_group(
                count_domain, ['lot_id', 'location_id', 'count_uom_id'], ['count_qty:sum']):
            counts[(lot.id, location.id)][uom] += count
        already = sale_line.mt_lot_ids.ids
        rows = []
        for quant in quants:
            free = quant.quantity - quant.reserved_quantity
            per_form = counts.get((quant.lot_id.id, quant.location_id.id), {})
            form = sale_line.mt_count_uom_id
            count = per_form.get(form, 0.0) if form else 0.0
            if product.uom_id.is_zero(free) and not count:
                continue
            rows.append({
                'lot_id': quant.lot_id.id, 'location_id': quant.location_id.id,
                'weight': free, 'count': count or (1 if quant.lot_id else 0),
                'lc_id': quant.lot_id.mt_lc_id.id, 'selected': quant.lot_id.id in already,
            })
        return sorted(rows, key=lambda r: (-r['weight'], r['lot_id'] or 0))

    def action_confirm(self):
        self.ensure_one()
        chosen = self.line_ids.filtered('selected')
        if not chosen:
            raise UserError(self.env._("Tick at least one coil, or close this window to keep the average weight."))
        line = self.sale_line_id
        weight = sum(chosen.mapped('weight'))
        values = {
            'product_uom_qty': weight,
            'mt_count_qty': sum(chosen.mapped('count')),
            'mt_lot_ids': [Command.set(chosen.mapped('lot_id').ids)],
        }
        if line.order_id.state in ('sale', 'done'):  # keep the agreed price (03 AD-13)
            values.update({'price_unit': line.price_unit, 'discount': line.discount})
        line.write(values)
        note = self.env._('Coils chosen: %s', ', '.join(
            '%s (%s %s, %s)' % (row.lot_id.name or self.env._('no lot'), _fmt(row.weight), self.uom_id.name,
                                row.location_id.complete_name) for row in chosen))
        line.order_id.message_post(body=chosen.lot_id._mt_origin_note(
            '%s — %s' % (line.product_id.display_name, self.env._('coils chosen')),
            {row.lot_id.id: row.weight for row in chosen if row.lot_id}) if chosen.lot_id else
            '%s — %s' % (line.product_id.display_name, note))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Coils chosen'),
                       'message': self.env._('%(count)s × %(form)s, %(weight)s %(unit)s.',
                                             count=int(sum(chosen.mapped('count'))),
                                             form=self.count_uom_id.name or self.env._('item'),
                                             weight=_fmt(weight), unit=self.uom_id.name),
                       'next': {'type': 'ir.actions.act_window_close'}},
        }


class MetalCoilPickerLine(models.TransientModel):
    _name = 'metal.coil.picker.line'
    _description = 'Choose Coils - Line'
    _order = 'weight desc, id'

    wizard_id = fields.Many2one('metal.coil.picker', required=True, ondelete='cascade')
    selected = fields.Boolean('Take')
    lot_id = fields.Many2one('stock.lot', 'Lot / Coil', readonly=True)
    location_id = fields.Many2one('stock.location', 'Location', readonly=True)
    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', readonly=True)
    weight = fields.Float('Free Weight', digits='Product Unit', readonly=True)
    count = fields.Float('Coils / Pieces', digits='Product Unit', readonly=True)
