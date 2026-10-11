from datetime import datetime, time

import pytz

from odoo import Command, api, fields, models


class MetalCostHistory(models.TransientModel):
    """What the product cost on a chosen day: every coil (lot) in stock that day with its LC, purchase order,
    shipment and shipping list, its kg, value and cost per kg. Average costing moves with every receipt, so the
    cost of the past has to be read at its date (client 2026-10-11)."""
    _name = 'metal.cost.history'
    _description = 'Product Cost on a Date'

    product_tmpl_id = fields.Many2one('product.template', 'Product', required=True)
    product_id = fields.Many2one('product.product', 'Variant',
                                 domain="[('product_tmpl_id', '=', product_tmpl_id)]",
                                 help="Leave empty to see every variant of the product.")
    date = fields.Date('Cost on', required=True, default=fields.Date.context_today)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    line_ids = fields.One2many('metal.cost.history.line', 'history_id', 'Coils on that Day', readonly=True)
    total_qty = fields.Float('Weight in Stock', digits='Product Unit', readonly=True)
    total_value = fields.Monetary('Stock Value', currency_field='currency_id', readonly=True)
    avg_cost = fields.Float('Average Cost per Unit', digits='Product Price', readonly=True)

    def _end_of_day(self):
        """The end of the chosen day in the user's time zone, as the UTC datetime Odoo compares moves with."""
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        return tz.localize(datetime.combine(self.date, time.max)).astimezone(pytz.utc).replace(tzinfo=None)

    def action_refresh(self):
        """Fill the coils in stock on the chosen day, valued at that day."""
        for history in self:
            at = history._end_of_day()
            products = history.product_id or history.product_tmpl_id.product_variant_ids
            lots = self.env['stock.lot'].search([('product_id', 'in', products.ids),
                                                 ('company_id', 'in', (history.company_id.id, False))])
            lots = lots.with_company(history.company_id).with_context(to_date=at)
            lines = []
            for lot in lots:
                qty = lot.product_qty
                if lot.product_id.uom_id.is_zero(qty):
                    continue
                if lot.lot_valuated:
                    value, cost = lot.total_value, lot.avg_cost
                else:  # one average for the whole product: the lot carries that day's average
                    cost = lot.product_id.with_company(history.company_id).with_context(to_date=at).avg_cost
                    value = cost * qty
                lines.append(Command.create({
                    'product_id': lot.product_id.id, 'lot_id': lot.id, 'lc_id': lot.mt_lc_id.id or False,
                    'purchase_id': lot.mt_purchase_id.id or False, 'shipment_id': lot.mt_shipment_id.id or False,
                    'packing_id': lot.mt_packing_id.id or False, 'qty': qty, 'value': value, 'unit_cost': cost}))
            history.line_ids = [Command.clear()] + lines
            history.total_qty = sum(history.line_ids.mapped('qty'))
            history.total_value = sum(history.line_ids.mapped('value'))
            history.avg_cost = history.total_value / history.total_qty if history.total_qty else 0.0
        return self._reopen() if len(self) == 1 else True

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'current', 'name': self.env._('Cost History')}

    def action_group_lines(self):
        """The same coils as a list that can be grouped by LC, purchase order, shipment or shipping list."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_cost_history_line')
        action['domain'] = [('history_id', '=', self.id)]
        action['name'] = self.env._('Cost on %s', fields.Date.to_string(self.date))
        return action

    @api.model_create_multi
    def create(self, vals_list):
        histories = super().create(vals_list)
        histories.action_refresh()
        return histories


class MetalCostHistoryLine(models.TransientModel):
    _name = 'metal.cost.history.line'
    _description = 'Coil Cost on a Date'
    _order = 'product_id, lc_id, lot_id'

    history_id = fields.Many2one('metal.cost.history', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='history_id.currency_id')
    product_id = fields.Many2one('product.product', 'Variant', readonly=True)
    lot_id = fields.Many2one('stock.lot', 'Coil / Lot', readonly=True)
    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', readonly=True)
    purchase_id = fields.Many2one('purchase.order', 'Purchase Order', readonly=True)
    shipment_id = fields.Many2one('metal.lc.shipment', 'Shipment', readonly=True)
    packing_id = fields.Many2one('metal.packing.list', 'Shipping List', readonly=True)
    qty = fields.Float('Weight', digits='Product Unit', readonly=True)
    value = fields.Monetary('Value', currency_field='currency_id', readonly=True)
    unit_cost = fields.Float('Cost per Unit', digits='Product Price', readonly=True, aggregator=False)
