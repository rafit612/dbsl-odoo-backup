from collections import defaultdict

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..models.metal_access import require_feature
from ..models.product import _fmt


class MetalReturnAdjustWizard(models.TransientModel):
    """Decide what happens after a customer return: exchange, credit or nothing (03 AD-9)."""
    _name = 'metal.return.adjust.wizard'
    _description = 'Adjust Customer Returns'

    sale_order_id = fields.Many2one('sale.order', required=True, readonly=True)
    currency_id = fields.Many2one(related='sale_order_id.currency_id')
    return_picking_ids = fields.Many2many('stock.picking', string='Returns', readonly=True)
    line_ids = fields.One2many('metal.return.adjust.line', 'wizard_id', 'Returned Products', readonly=True)
    decision = fields.Selection([
        ('exchange', 'Send the goods again (exchange)'),
        ('credit', 'Reduce the order and give credit'),
        ('no_change', 'Keep as it is (no financial change)'),
    ], default='exchange', required=True)
    amount_total = fields.Monetary('Returned Value', compute='_compute_amount_total')
    note = fields.Text('Note')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        order = self.env['sale.order'].browse(values.get('sale_order_id') or self.env.context.get('default_sale_order_id'))
        if not order:
            return values
        returns = order.picking_ids.filtered(lambda p: p.mt_adjust_state == 'pending')
        if not returns:
            raise UserError(self.env._("This order has no received return waiting for a decision."))
        per_line = defaultdict(lambda: {'qty': 0.0, 'count': 0.0})
        for move in returns.move_ids.filtered(lambda m: m.state == 'done' and m.sale_line_id):
            per_line[move.sale_line_id]['qty'] += move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id, round=False)
            per_line[move.sale_line_id]['count'] += move.mt_count_qty
        values['return_picking_ids'] = [Command.set(returns.ids)]
        values['line_ids'] = [Command.create({
            'sale_line_id': line.id, 'qty': data['qty'], 'count_qty': data['count'],
        }) for line, data in per_line.items()]
        return values

    @api.depends('line_ids.amount')
    def _compute_amount_total(self):
        for wizard in self:
            wizard.amount_total = sum(wizard.line_ids.mapped('amount'))

    def action_confirm(self):
        self.ensure_one()
        require_feature(self.env, 'group_return_adjust', self.env._('Return Adjustment'))
        order = self.sale_order_id
        result = getattr(self, '_apply_%s' % self.decision)()
        labels = dict(self._fields['decision']._description_selection(self.env))
        rows = Markup('').join(Markup('<li>%s: %s</li>') % (
            line.product_id.display_name, line.product_id._mt_format_qty(line.qty, line.count_qty, line.count_uom_id)) for line in self.line_ids)
        body = Markup('<p>%s <b>%s</b></p><ul>%s</ul>') % (self.env._('Return adjusted:'), labels[self.decision], rows)
        if self.note:
            body += Markup('<p>%s</p>') % self.note
        order.message_post(body=body)
        for picking in self.return_picking_ids:
            picking.message_post(body=body)
        self.return_picking_ids.write({'mt_adjust_state': self.decision})
        return result

    def _apply_exchange(self):
        order = self.sale_order_id
        before = order.picking_ids
        self.line_ids.sale_line_id._action_launch_stock_rule()
        order.invalidate_recordset(['picking_ids'])
        new = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel')) - before
        message = self.env._('Replacement delivery %s created.', ', '.join(new.mapped('name'))) if new else \
            self.env._('The returned quantity was added to the open delivery of this order.')
        return self._notify(self.env._('Exchange ready'), message)

    def _apply_credit(self):
        order = self.sale_order_id
        invoice_lines = []
        for line in self.line_ids:
            sale_line = line.sale_line_id
            returned = sale_line.product_id.uom_id._compute_quantity(line.qty, sale_line.product_uom_id, round=False)
            new_qty = max(sale_line.product_uom_qty - returned, sale_line.qty_delivered)
            excess = sale_line.qty_invoiced - new_qty
            sale_line.write({
                'product_uom_qty': new_qty,
                'mt_count_qty': max(sale_line.mt_count_qty - line.count_qty, 0.0),
                # a quantity change makes Odoo re-read the pricelist; keep the price agreed with the customer
                'price_unit': sale_line.price_unit,
                'discount': sale_line.discount,
            })
            if sale_line.product_uom_id.compare(excess, 0) > 0:
                invoice_lines.append(Command.create(sale_line._prepare_invoice_line(
                    quantity=excess, mt_count_qty=line.count_qty)))
        if not invoice_lines:
            return self._notify(self.env._('Order reduced'),
                                self.env._('Nothing was invoiced for the returned goods, so only the order was reduced.'))
        vals = order._prepare_invoice()
        vals.update({'move_type': 'out_refund', 'invoice_line_ids': invoice_lines,
                     'ref': self.env._('Return of %s', order.name)})
        refund = self.env['account.move'].with_company(order.company_id).create(vals)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Credit Note'),
            'res_model': 'account.move',
            'res_id': refund.id,
            'view_mode': 'form',
            'context': {'default_move_type': 'out_refund'},
        }

    def _apply_no_change(self):
        return self._notify(self.env._('Return recorded'), self.env._('The return is marked as adjusted without financial change.'))

    def _notify(self, title, message):
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': title, 'message': message,
                       'next': {'type': 'ir.actions.act_window_close'}},
        }


class MetalReturnAdjustLine(models.TransientModel):
    _name = 'metal.return.adjust.line'
    _description = 'Adjust Customer Returns - Line'

    wizard_id = fields.Many2one('metal.return.adjust.wizard', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='wizard_id.currency_id')
    sale_line_id = fields.Many2one('sale.order.line', required=True)
    product_id = fields.Many2one(related='sale_line_id.product_id')
    uom_id = fields.Many2one(related='sale_line_id.product_id.uom_id', string='Unit')
    count_uom_id = fields.Many2one(related='sale_line_id.mt_count_uom_id')
    qty = fields.Float('Returned', digits='Product Unit')
    count_qty = fields.Float('Count', digits='Product Unit')
    amount = fields.Monetary('Value', compute='_compute_amount')

    @api.depends('qty', 'sale_line_id')
    def _compute_amount(self):
        for line in self:
            sale_line = line.sale_line_id
            price = sale_line.price_unit * (1 - (sale_line.discount or 0.0) / 100)
            price = sale_line.product_uom_id._compute_price(price, sale_line.product_id.uom_id)
            line.amount = price * line.qty
