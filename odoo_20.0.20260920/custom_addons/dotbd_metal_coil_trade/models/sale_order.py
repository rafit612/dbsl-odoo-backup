import operator as py_operator
from collections import defaultdict

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .product import _fmt, counts_text

OPERATORS = {
    '>': py_operator.gt, '>=': py_operator.ge, '<': py_operator.lt, '<=': py_operator.le,
    '=': py_operator.eq, '!=': py_operator.ne,
}


def bool_domain(operator, value, ids):
    """Domain for a non-stored boolean search. Odoo 19 hands `in`/`not in` with a set as often as `=`."""
    if operator in ('=', '!='):
        positive = bool(value) == (operator == '=')
    elif operator in ('in', 'not in'):
        positive = (True in value) == (operator == 'in')
    else:
        return NotImplemented
    return [('id', 'in' if positive else 'not in', ids)]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    mt_company_currency_id = fields.Many2one(related='company_id.currency_id', string='Company Currency')
    mt_previous_due = fields.Monetary(
        'Previous Due', compute='_compute_mt_due', search='_search_mt_previous_due',
        currency_field='mt_company_currency_id',
        help="Open receivable of this customer, not counting invoices of this order.")
    mt_overdue = fields.Monetary('Overdue', compute='_compute_mt_due', currency_field='mt_company_currency_id')
    mt_open_invoice_ids = fields.Many2many('account.move', string='Previous Unpaid Invoices', compute='_compute_mt_due')
    mt_total_due = fields.Monetary(
        'Total Due with this Order', compute='_compute_mt_due', currency_field='mt_company_currency_id',
        help="Previous due plus this order's total (in company currency).")
    mt_show_previous_due = fields.Boolean(related='company_id.mt_invoice_show_previous_due')
    mt_advance = fields.Monetary(
        'Unused Advance', compute='_compute_mt_due', currency_field='mt_company_currency_id',
        help="Payments and credit notes of the customer not yet applied to an invoice.")
    mt_payment_state = fields.Selection([
        ('none', 'Not Invoiced'),
        ('not_paid', 'Not Paid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Paid'),
    ], string='Payment', compute='_compute_mt_payment_state', search='_search_mt_payment_state')
    mt_has_backorder = fields.Boolean('Has Backorder', compute='_compute_mt_pickings', search='_search_mt_has_backorder')
    mt_return_count = fields.Integer('Returns', compute='_compute_mt_pickings')
    mt_return_pending_count = fields.Integer('Returns to Adjust', compute='_compute_mt_pickings')
    mt_return_pending = fields.Boolean('Return to Adjust', compute='_compute_mt_pickings', search='_search_mt_return_pending')
    mt_customer_invoice_count = fields.Integer('Customer Invoices', compute='_compute_mt_customer_invoice_count')
    mt_can_match_delivered = fields.Boolean(compute='_compute_mt_can_match_delivered')
    mt_count_summary = fields.Char('Coils / Pieces', compute='_compute_mt_count_summary')
    mt_lc_ids = fields.Many2many('metal.lc', string='Delivered from LCs', compute='_compute_mt_lc_ids')

    # ------------------------------------------------------------------ computes

    @api.depends('partner_id', 'company_id', 'amount_total', 'invoice_ids.state', 'invoice_ids.payment_state')
    def _compute_mt_due(self):
        for order in self:
            partner = order.partner_id
            if not partner:
                order.mt_previous_due = order.mt_overdue = order.mt_advance = order.mt_total_due = 0.0
                order.mt_open_invoice_ids = False
                continue
            own_invoices = order._origin.invoice_ids.ids
            amounts = partner._mt_receivable_amounts(order.company_id, own_invoices)
            order.mt_previous_due = amounts['due']
            order.mt_overdue = amounts['overdue']
            order.mt_advance = amounts['advance']
            order.mt_open_invoice_ids = partner._mt_open_invoices(order.company_id, own_invoices)
            own_total = order.currency_id._convert(
                order.amount_total, order.mt_company_currency_id, order.company_id,
                order.date_order or fields.Date.context_today(order)) if order.currency_id else order.amount_total
            order.mt_total_due = amounts['due'] + own_total

    def _search_mt_previous_due(self, operator, value):
        dues = self.env['res.partner']._mt_partners_by_due(self.env.company)
        if operator in ('in', 'not in'):
            partner_ids = [pid for pid, due in dues.items() if (due in value) == (operator == 'in')]
        elif operator in OPERATORS:
            compare = OPERATORS[operator]
            partner_ids = [pid for pid, due in dues.items() if compare(due, value or 0.0)]
            if compare(0.0, value or 0.0):
                return ['|', ('partner_id.commercial_partner_id', 'in', partner_ids),
                        ('partner_id.commercial_partner_id', 'not in', list(dues))]
        else:
            return NotImplemented
        return [('partner_id.commercial_partner_id', 'in', partner_ids)]

    @api.depends('invoice_ids.state', 'invoice_ids.payment_state')
    def _compute_mt_payment_state(self):
        for order in self:
            invoices = order.invoice_ids.filtered(lambda m: m.state == 'posted' and m.move_type == 'out_invoice')
            if not invoices:
                order.mt_payment_state = 'none'
            elif all(inv.payment_state in ('paid', 'in_payment', 'reversed') for inv in invoices):
                order.mt_payment_state = 'paid'
            elif all(inv.payment_state == 'not_paid' for inv in invoices):
                order.mt_payment_state = 'not_paid'
            else:
                order.mt_payment_state = 'partial'

    def _search_mt_payment_state(self, operator, value):
        if operator in ('=', '!='):
            operator, value = ('in' if operator == '=' else 'not in'), {value}
        if operator not in ('in', 'not in'):
            return NotImplemented
        orders = self.search([('state', '=', 'sale')])
        ids = orders.filtered(lambda o: o.mt_payment_state in value).ids
        if operator == 'in' and 'none' in value:
            ids += self.search([('state', '!=', 'sale')]).ids
        return [('id', operator, ids)]

    @api.depends('picking_ids.state', 'picking_ids.backorder_id', 'picking_ids.return_id', 'picking_ids.mt_adjust_state')
    def _compute_mt_pickings(self):
        for order in self:
            pickings = order.picking_ids
            returns = pickings.filtered(lambda p: p.return_id and p.picking_type_code == 'incoming')
            pending = returns.filtered(lambda p: p.mt_adjust_state == 'pending')
            order.mt_has_backorder = bool(pickings.filtered(
                lambda p: p.backorder_id and p.state not in ('done', 'cancel')))
            order.mt_return_count = len(returns)
            order.mt_return_pending_count = len(pending)
            order.mt_return_pending = bool(pending)

    def _search_mt_has_backorder(self, operator, value):
        pickings = self.env['stock.picking'].search([
            ('backorder_id', '!=', False), ('state', 'not in', ('done', 'cancel')), ('sale_id', '!=', False)])
        return bool_domain(operator, value, pickings.sale_id.ids)

    def _search_mt_return_pending(self, operator, value):
        pickings = self.env['stock.picking'].search([('mt_adjust_state', '=', 'pending'), ('sale_id', '!=', False)])
        return bool_domain(operator, value, pickings.sale_id.ids)

    @api.depends('partner_id')
    def _compute_mt_customer_invoice_count(self):
        moves = self.env['account.move'].sudo()
        for order in self:
            order.mt_customer_invoice_count = moves.search_count(order._mt_customer_invoice_domain()) if order.partner_id else 0

    @api.depends('state', 'locked', 'order_line.qty_delivered', 'order_line.product_uom_qty', 'order_line.move_ids.state')
    def _compute_mt_can_match_delivered(self):
        for order in self:
            order.mt_can_match_delivered = bool(order._mt_lines_to_match())

    @api.depends('order_line.mt_count_qty', 'order_line.mt_count_uom_id')
    def _compute_mt_count_summary(self):
        for order in self:
            totals = defaultdict(float)
            for line in order.order_line.filtered(lambda l: l.mt_count_qty and l.mt_count_uom_id):
                totals[line.mt_count_uom_id] += line.mt_count_qty
            order.mt_count_summary = counts_text(totals)

    def _compute_mt_lc_ids(self):
        for order in self:
            lines = order.picking_ids.move_line_ids.filtered(
                lambda ml: ml.state == 'done' and ml.location_dest_id.usage == 'customer')
            order.mt_lc_ids = lines.lot_id.mt_lc_id

    # ------------------------------------------------------------------ helpers

    def _mt_customer_invoice_domain(self):
        self.ensure_one()
        return [
            ('partner_id', 'child_of', self.partner_id.commercial_partner_id.id),
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('state', '=', 'posted'),
            ('company_id', '=', self.company_id.id),
        ]

    def _mt_lines_to_match(self):
        self.ensure_one()
        if self.state != 'sale' or self.locked:
            return self.env['sale.order.line']
        return self.order_line.filtered(
            lambda line: line.product_id.type == 'consu'
            and line.product_uom_id.compare(line.qty_delivered, line.product_uom_qty) < 0
            and not line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')))

    # ------------------------------------------------------------------ actions

    def action_mt_customer_invoices(self):
        self.ensure_one()
        require_feature(self.env, 'group_customer_due', self.env._('Customer Due'))
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_move_out_invoice_type')
        action.update({
            'name': self.env._('Invoices of %s', self.partner_id.commercial_partner_id.display_name),
            'domain': self._mt_customer_invoice_domain(),
            'context': {'default_move_type': 'out_invoice', 'group_by': ['payment_state'], 'create': False},
        })
        return action

    def action_mt_match_delivered(self):
        """Short delivery without backorder: set ordered = delivered before invoicing (03 AD-7)."""
        self.ensure_one()
        require_feature(self.env, 'group_match_delivered', self.env._('Match Order to Delivered'))
        lines = self._mt_lines_to_match()
        if not lines:
            raise UserError(self.env._("Nothing to adjust: every line is delivered or still has a delivery in progress."))
        rows = []
        for line in lines:
            rows.append(Markup('<li>%s: %s → %s %s</li>') % (
                line.product_id.display_name, _fmt(line.product_uom_qty), _fmt(line.qty_delivered), line.product_uom_id.name))
            # a quantity change makes Odoo re-read the pricelist; keep the price agreed with the customer
            vals = {'product_uom_qty': line.qty_delivered, 'price_unit': line.price_unit, 'discount': line.discount}
            if line.mt_count_qty:
                vals['mt_count_qty'] = line.mt_count_delivered
            line.write(vals)
        self.message_post(body=Markup('<p>%s</p><ul>%s</ul>') % (
            self.env._('Order adjusted to the delivered quantity:'), Markup('').join(rows)))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'type': 'success', 'sticky': False,
                'title': self.env._('Order adjusted'),
                'message': self.env._('%s line(s) now match the delivered quantity. You can create the invoice.', len(lines)),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_mt_view_returns(self):
        self.ensure_one()
        returns = self.picking_ids.filtered(lambda p: p.return_id and p.picking_type_code == 'incoming')
        action = self.env['ir.actions.act_window']._for_xml_id('stock.action_picking_tree_all')
        action.update({'domain': [('id', 'in', returns.ids)], 'context': {'create': False}})
        return action

    def action_mt_adjust_returns(self):
        self.ensure_one()
        require_feature(self.env, 'group_return_adjust', self.env._('Return Adjustment'))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Adjust Returns'),
            'res_model': 'metal.return.adjust.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_sale_order_id': self.id},
        }


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    mt_count_uom_id = fields.Many2one(
        'uom.uom', 'Coil/Piece', compute='_compute_mt_count_uom_id', store=True, readonly=False, precompute=True,
        domain="[('id', 'in', mt_allowed_count_uom_ids)]", help="Form sold on this line (Coil, Piece...).")
    mt_count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit',
                                help="Number of coils or pieces ordered. The weight stays the sold quantity.")
    mt_count_delivered = fields.Float('Coil/Piece Delivered', compute='_compute_mt_count_delivered', digits='Product Unit')
    mt_count_invoiced = fields.Float('Coil/Piece Invoiced', compute='_compute_mt_count_invoiced', digits='Product Unit')
    mt_stock_hint = fields.Char('Stock', compute='_compute_mt_stock_hint',
                                help="Free weight and free coils / pieces per warehouse.")
    mt_lc_hint = fields.Char('LC Stock', compute='_compute_mt_stock_hint', help="On-hand weight per Letter of Credit.")

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for line in self:
            line.mt_allowed_count_uom_ids = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('product_id')
    def _compute_mt_count_uom_id(self):
        for line in self:
            forms = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id
            if line.mt_count_uom_id not in forms:
                line.mt_count_uom_id = forms[:1]

    @api.onchange('mt_count_qty', 'mt_count_uom_id')
    def _onchange_mt_count_qty(self):
        for line in self:
            nominal = line.product_id.product_tmpl_id._mt_nominal_weight(line.mt_count_uom_id) if line.product_id else 0.0
            if line.mt_count_qty and nominal:
                line.product_uom_qty = line.product_id.uom_id._compute_quantity(
                    line.mt_count_qty * nominal, line.product_uom_id or line.product_id.uom_id, round=False)

    def _compute_mt_count_delivered(self):
        for line in self:
            outgoing, incoming = line._get_outgoing_incoming_moves()
            done_out = outgoing.filtered(lambda m: m.state == 'done')
            done_in = incoming.filtered(lambda m: m.state == 'done')
            line.mt_count_delivered = sum(done_out.mapped('mt_count_qty')) - sum(done_in.mapped('mt_count_qty'))

    def _compute_mt_count_invoiced(self):
        for line in self:
            total = 0.0
            for inv_line in line.invoice_lines.filtered(lambda l: l.parent_state != 'cancel'):
                sign = -1 if inv_line.move_id.move_type == 'out_refund' else 1
                total += sign * inv_line.mt_count_qty
            line.mt_count_invoiced = total

    @api.depends('product_id', 'order_id.warehouse_id')
    def _compute_mt_stock_hint(self):
        for line in self:
            product = line.product_id
            if not product or not product.is_storable or line.display_type:
                line.mt_stock_hint = line.mt_lc_hint = False
                continue
            company = line.company_id or self.env.company
            line.mt_stock_hint = product._mt_stock_hint(company, line.order_id.warehouse_id)
            per_lc = product._mt_stock_by_lc(company)
            line.mt_lc_hint = ' · '.join(
                '%s: %s' % (lc.name if lc else self.env._('No LC'), product._mt_format_qty(qty))
                for lc, qty in sorted(per_lc.items(), key=lambda kv: (not kv[0], kv[0].name or ''))) or False

    def _mt_count_to_invoice(self):
        self.ensure_one()
        if not self.mt_count_qty or self.is_downpayment:
            return 0.0
        base = self.mt_count_delivered if self.product_id.invoice_policy == 'delivery' else self.mt_count_qty
        return base - self.mt_count_invoiced

    def _prepare_invoice_line(self, **optional_values):
        values = super()._prepare_invoice_line(**optional_values)
        if not self.display_type:
            values.setdefault('mt_count_uom_id', self.mt_count_uom_id.id)
            if 'mt_count_qty' not in optional_values:
                values['mt_count_qty'] = self._mt_count_to_invoice()
        return values

    def _get_outgoing_incoming_moves(self, strict=True):
        """Non-strict mode only counts moves of the order's own stock rules
        (sale_stock/models/sale_order_line.py:323). A delivery created by "ship directly from the other
        warehouse" has no rule, so without this an exchange after a return would re-deliver the whole line."""
        outgoing, incoming = super()._get_outgoing_incoming_moves(strict=strict)
        if not strict:
            outgoing |= self.move_ids.filtered(
                lambda m: m.mt_sourced_delivery and m.state != 'cancel' and m.product_id == self.product_id
                and not m.origin_returned_move_id and (m.location_final_id or m.location_dest_id)._is_outgoing())
        return outgoing, incoming

    def _prepare_procurement_values(self):
        values = super()._prepare_procurement_values()
        if self.mt_count_uom_id:
            values['mt_count_uom_id'] = self.mt_count_uom_id.id
        if self.mt_count_qty:
            outgoing, incoming = self._get_outgoing_incoming_moves(strict=False)
            planned = sum(m.mt_count_qty for m in outgoing) - sum(m.mt_count_qty for m in incoming)
            values['mt_count_qty'] = max(self.mt_count_qty - planned, 0.0)
        return values
