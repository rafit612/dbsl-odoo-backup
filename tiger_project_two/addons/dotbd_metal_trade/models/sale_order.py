import operator as py_operator
from collections import defaultdict

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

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
    mt_in_payment = fields.Monetary(
        'In Payment', compute='_compute_mt_due', currency_field='mt_company_currency_id',
        help="Money received from the customer but not confirmed by accounting yet.")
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
                order.mt_in_payment = 0.0
                order.mt_open_invoice_ids = False
                continue
            own_invoices = order._origin.invoice_ids.ids
            amounts = partner._mt_receivable_amounts(order.company_id, own_invoices)
            order.mt_previous_due = amounts['due']
            order.mt_overdue = amounts['overdue']
            order.mt_advance = amounts['advance']
            order.mt_in_payment = amounts['in_payment']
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
        # both ways: less delivered (short shipment) and more delivered (heavier coils than ordered)
        return self.order_line.filtered(
            lambda line: line.product_id.type == 'consu'
            and line.product_uom_id.compare(line.qty_delivered, line.product_uom_qty) != 0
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

    def action_confirm(self):
        """Confirm, then reserve exactly the coils the seller promised (client 2026-09-21).

        When no coil was chosen yet the user is asked once, and may skip; the delivery asks again.
        """
        result = super().action_confirm()
        self._mt_reserve_chosen_coils()
        if len(self) == 1 and not self.env.context.get('mt_skip_lot_question') and self._mt_lines_without_lot():
            action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_lot_choice')
            action['context'] = {'default_sale_order_id': self.id}
            return action
        return result

    def _mt_lines_without_lot(self):
        """Lot-tracked lines where nobody said yet which coil / LC goes out."""
        self.ensure_one()
        return self.order_line.filtered(
            lambda l: not l.display_type and l.product_id.is_storable
            and l.product_id.tracking != 'none' and not l.mt_lot_ids)

    def _mt_reserve_chosen_coils(self):
        """Reserve the chosen lots on the delivery instead of letting Odoo take any coil."""
        MoveLine = self.env['stock.move.line'].sudo()
        for order in self:
            for line in order.order_line.filtered(lambda l: l.mt_lot_ids and l.move_ids):
                moves = line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.picking_id)
                if not moves:
                    continue
                move = moves[0]
                move.move_line_ids.filtered(lambda ml: ml.state not in ('done', 'cancel')).unlink()
                remaining = move.product_qty
                wanted = {row.lot_id: row.qty for row in line.mt_lot_qty_ids}  # kg per coil, when the seller said
                for lot in line.mt_lot_ids:
                    left_of_lot = wanted.get(lot, remaining)
                    quants = self.env['stock.quant'].sudo().search([
                        ('product_id', '=', move.product_id.id), ('lot_id', '=', lot.id),
                        ('location_id', 'child_of', move.location_id.id), ('quantity', '>', 0)])
                    for quant in quants:
                        free = quant.quantity - quant.reserved_quantity
                        take = min(free, remaining, left_of_lot)
                        if move.product_id.uom_id.compare(take, 0) <= 0:
                            continue
                        MoveLine.create({
                            'move_id': move.id, 'picking_id': move.picking_id.id, 'product_id': move.product_id.id,
                            'product_uom_id': move.product_uom.id, 'quantity': take, 'lot_id': lot.id,
                            'location_id': quant.location_id.id, 'location_dest_id': move.location_dest_id.id,
                            'mt_count_uom_id': line.mt_count_uom_id.id,
                            'mt_count_qty': 1 if len(line.mt_lot_ids) == int(line.mt_count_qty or 0) else 0,
                        })
                        remaining -= take
                        left_of_lot -= take
                        if move.product_id.uom_id.compare(remaining, 0) <= 0 or \
                                move.product_id.uom_id.compare(left_of_lot, 0) <= 0:
                            break
                    if move.product_id.uom_id.compare(remaining, 0) <= 0:
                        break
                if move.picking_id:
                    move.picking_id.message_post(body=self.env._(
                        "Reserved the coils chosen on the order: %s", line.mt_lot_text or ''))

    def action_mt_match_delivered(self):
        """Short delivery without backorder: set ordered = delivered before invoicing (03 AD-7)."""
        self.ensure_one()
        require_feature(self.env, 'group_match_delivered', self.env._('Match Order to Delivered'))
        lines = self._mt_lines_to_match()
        if not lines:
            raise UserError(self.env._("Nothing to adjust: every line is delivered or still has a delivery in progress."))
        rows = self._mt_sync_to_delivered(lines)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'type': 'success', 'sticky': False,
                'title': self.env._('Order adjusted'),
                'message': self.env._('%s line(s) now match the delivered quantity. You can create the invoice.', len(lines)),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def _mt_sync_to_delivered(self, lines=None, update_invoices=True):
        """Set ordered = delivered on the given lines, keeping the agreed price (03 AD-13).

        Works both ways: less delivered (short shipment) and more delivered (heavier coils).
        Draft invoices follow; a posted invoice cannot change, so what is left over becomes a
        credit note or an extra invoice the user creates from the order.
        """
        self.ensure_one()
        lines = lines or self._mt_lines_to_match()
        rows, touched_invoices = [], self.env['account.move']
        for line in lines:
            if line.product_uom_id.compare(line.qty_delivered, line.product_uom_qty) == 0:
                continue
            rows.append(Markup('<li>%s: %s → %s %s</li>') % (
                line.product_id.display_name, _fmt(line.product_uom_qty), _fmt(line.qty_delivered),
                line.product_uom_id.name))
            # what the customer ordered but never received is demand we lost (client 2026-09-21)
            if line.product_uom_id.compare(line.qty_delivered, line.product_uom_qty) < 0:
                self.env['metal.demand.shortage']._mt_record(
                    line.product_id, line.product_uom_qty, line.qty_delivered, 'short_delivery',
                    company_id=self.company_id.id, partner_id=self.partner_id.id,
                    user_id=self.user_id.id, warehouse_id=self.warehouse_id.id or False,
                    count_uom_id=line.mt_count_uom_id.id or False, asked_count=line.mt_count_qty,
                    served_count=line.mt_count_delivered, sale_order_id=self.id,
                    note=self.env._('Short delivery on %s', self.name))
            vals = {'product_uom_qty': line.qty_delivered, 'price_unit': line.price_unit, 'discount': line.discount}
            if line.mt_count_qty:
                vals['mt_count_qty'] = line.mt_count_delivered
            line.write(vals)
            if update_invoices:
                for invoice_line in line.invoice_lines.filtered(lambda il: il.move_id.state == 'draft'):
                    invoice_vals = {'quantity': line.qty_delivered}
                    if line.mt_count_qty:
                        invoice_vals['mt_count_qty'] = line.mt_count_delivered
                    invoice_line.write(invoice_vals)
                    touched_invoices |= invoice_line.move_id
        if rows:
            body = Markup('<p>%s</p><ul>%s</ul>') % (
                self.env._('Order set to what really left the warehouse:'), Markup('').join(rows))
            if touched_invoices:
                body += Markup('<p>%s</p>') % self.env._(
                    'Draft invoices updated: %s', ', '.join(touched_invoices.mapped('name')))
            posted = lines.invoice_lines.move_id.filtered(lambda m: m.state == 'posted')
            if posted:
                body += Markup('<p>%s</p>') % self.env._(
                    'These invoices are already posted and were not touched: %s. Use "Create Invoice" on the order: '
                    'Odoo bills the extra weight, or gives a credit note when less was delivered.',
                    ', '.join(posted.mapped('name')))
            self.message_post(body=body)
        return rows

    def action_mt_add_due_note(self):
        """Put the customer's previous due in the order lines as a note (client 2026-09-21).

        A note line, not a priced one: the old invoices are already money owed, so billing them again
        would book the same revenue twice and leave the old invoices open. The money is settled with
        "Pay with Previous Dues" on the invoice.
        """
        self.ensure_one()
        require_feature(self.env, 'group_customer_due', self.env._('Customer Due'))
        if not self.mt_previous_due:
            raise UserError(self.env._("%s has no unpaid invoice.", self.partner_id.display_name))
        invoices = self.mt_open_invoice_ids
        text = self.env._(
            'Previous due %(due)s%(invoices)s. This quotation does not include it; it is paid with its own invoices.',
            due=self.currency_id.format(self.mt_previous_due),
            invoices=' — %s' % ', '.join(invoices.mapped('name')) if invoices else '')
        existing = self.order_line.filtered(lambda l: l.display_type == 'line_note' and l.mt_is_due_note)
        if existing:
            existing[0].write({'name': text})
            note = existing[0]
        else:
            note = self.env['sale.order.line'].create({
                'order_id': self.id, 'display_type': 'line_note', 'name': text, 'mt_is_due_note': True,
                'sequence': max(self.order_line.mapped('sequence') or [10]) + 1,
            })
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Previous due noted'),
                       'message': note.name, 'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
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
    mt_size = fields.Char('Size', help="Size the customer asked for, as the salesman says it (e.g. 4 x 8 ft, 1220 x 2440 mm). Goes to the delivery and the invoice and prints on their PDFs.")
    mt_count_delivered = fields.Float('Coil/Piece Delivered', compute='_compute_mt_count_delivered', digits='Product Unit')
    mt_count_invoiced = fields.Float('Coil/Piece Invoiced', compute='_compute_mt_count_invoiced', digits='Product Unit')
    mt_stock_hint = fields.Char('Stock', compute='_compute_mt_stock_hint',
                                help="Free weight and free coils / pieces per warehouse.")
    mt_lc_hint = fields.Char('LC Stock', compute='_compute_mt_stock_hint', help="On-hand weight per Letter of Credit.")
    mt_location_hint = fields.Char('Stock by Location', compute='_compute_mt_stock_hint',
                                   help="Free weight and free coils / pieces in each location of this warehouse.")
    mt_lot_ids = fields.Many2many('stock.lot', 'metal_sale_line_lot_rel', 'line_id', 'lot_id', 'Chosen Coils',
                                  copy=False, help="The exact coils promised to the customer; the delivery reserves "
                                                   "these lots instead of picking any coil.")
    mt_lot_qty_ids = fields.One2many('metal.sale.line.lot', 'sale_line_id', 'Coils and Weight', copy=False,
                                     help="How many kg go out of each chosen coil.")
    mt_lot_text = fields.Char('Coils', compute='_compute_mt_lot_text')
    mt_weight_range = fields.Char('Allowed Weight', compute='_compute_mt_weight_range',
                                  help="Weight these pieces may have: count x min ... count x max per piece.")
    mt_is_due_note = fields.Boolean('Previous Due Note', copy=False)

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

    @api.depends('product_id', 'mt_count_uom_id', 'mt_count_qty')
    def _compute_mt_weight_range(self):
        for line in self:
            form = line.product_id.product_tmpl_id._mt_form(line.mt_count_uom_id) if line.product_id else False
            if form and (form.min_weight or form.max_weight) and line.mt_count_qty:
                line.mt_weight_range = '%s – %s %s' % (
                    _fmt(form.min_weight * line.mt_count_qty),
                    _fmt(form.max_weight * line.mt_count_qty) if form.max_weight else '…',
                    line.product_id.uom_id.name)
            else:
                line.mt_weight_range = False

    def _mt_weight_range_error(self):
        """The typed weight must fit the pieces: count x min ... count x max (client 2026-09-21)."""
        self.ensure_one()
        if self.display_type or not self.product_id or not self.mt_count_uom_id:
            return False
        form = self.product_id.product_tmpl_id._mt_form(self.mt_count_uom_id)
        if not form:
            return False
        weight = (self.product_uom_id or self.product_id.uom_id)._compute_quantity(
            self.product_uom_qty, self.product_id.uom_id, round=False)
        return form._mt_range_error(weight, self.mt_count_qty)

    @api.onchange('product_uom_qty')
    def _onchange_mt_weight_range(self):
        """Warn while typing; the constraint below refuses to save."""
        error = self._mt_weight_range_error()
        if error:
            return {'warning': {'title': self.env._('Weight outside the allowed range'), 'message': error}}

    @api.constrains('product_uom_qty', 'mt_count_qty', 'mt_count_uom_id')
    def _check_mt_weight_range(self):
        for line in self:
            error = line._mt_weight_range_error()
            if error:
                raise ValidationError(error)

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

    @api.depends('mt_lot_ids')
    @api.depends('mt_lot_qty_ids.qty', 'mt_lot_qty_ids.lot_id')
    def _compute_mt_lot_text(self):
        for line in self:
            if line.mt_lot_qty_ids:
                line.mt_lot_text = ', '.join('%s: %s kg' % (row.lot_id.name, _fmt(row.qty)) for row in line.mt_lot_qty_ids)
            else:
                line.mt_lot_text = ', '.join(line.mt_lot_ids.mapped('name')) or False

    def action_mt_choose_coils(self):
        """Open the coil picker for this line (client 2026-09-21)."""
        self.ensure_one()
        if not self.product_id.is_storable:
            raise UserError(self.env._("Only storable products have coils to choose."))
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_coil_picker')
        action['context'] = {'default_sale_line_id': self.id}
        return action

    @api.depends('product_id', 'order_id.warehouse_id')
    def _compute_mt_stock_hint(self):
        for line in self:
            product = line.product_id
            if not product or not product.is_storable or line.display_type:
                line.mt_stock_hint = line.mt_lc_hint = line.mt_location_hint = False
                continue
            company = line.company_id or self.env.company
            line.mt_stock_hint = product._mt_stock_hint(company, line.order_id.warehouse_id)
            line.mt_location_hint = product._mt_location_hint(company, line.order_id.warehouse_id)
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
            values.setdefault('mt_size', self.mt_size or False)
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
        if self.mt_size:
            values['mt_size'] = self.mt_size
        if self.mt_count_uom_id:
            values['mt_count_uom_id'] = self.mt_count_uom_id.id
        if self.mt_count_qty:
            outgoing, incoming = self._get_outgoing_incoming_moves(strict=False)
            planned = sum(m.mt_count_qty for m in outgoing) - sum(m.mt_count_qty for m in incoming)
            values['mt_count_qty'] = max(self.mt_count_qty - planned, 0.0)
        return values


class MetalSaleLineLot(models.Model):
    """One chosen coil of an order line and the kg that go out of it (50 kg of lot A, 60 kg of lot B...)."""
    _name = 'metal.sale.line.lot'
    _description = 'Chosen Coil of an Order Line'
    _order = 'sale_line_id, id'
    _check_company_auto = True

    sale_line_id = fields.Many2one('sale.order.line', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='sale_line_id.company_id', store=True)
    lot_id = fields.Many2one('stock.lot', 'Coil / Lot', required=True, check_company=True)
    location_id = fields.Many2one('stock.location', 'From', check_company=True)
    qty = fields.Float('Weight', digits='Product Unit', required=True)
    lc_id = fields.Many2one(related='lot_id.mt_lc_id', string='LC')
