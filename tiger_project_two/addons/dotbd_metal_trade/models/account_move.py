from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature


class AccountMove(models.Model):
    _inherit = 'account.move'

    mt_lc_id = fields.Many2one('metal.lc', 'Letter of Credit', copy=False, index='btree_not_null', readonly=True,
                               help="The LC whose charges this vendor bill is for.")
    mt_packing_id = fields.Many2one('metal.packing.list', 'Shipping List', copy=False, index='btree_not_null',
                                    readonly=True, help="The vendor bill of this shipping list's supplier invoice.")

    mt_lc_link_id = fields.Many2one('metal.lc', 'Bill LC', compute='_compute_mt_lc_link_id',
                                    help="The LC of this bill: the one of its shipping list, or of the charges it bills.")

    @api.depends('mt_packing_id.lc_id', 'mt_packing_id.shipment_id', 'mt_lc_id')
    def _compute_mt_lc_link_id(self):
        for move in self:
            move.mt_lc_link_id = move.mt_packing_id.sudo().lc_id or move.mt_lc_id
            move.mt_shipment_link_id = move.mt_packing_id.sudo().shipment_id

    mt_shipment_link_id = fields.Many2one('metal.lc.shipment', 'Bill Shipment', compute='_compute_mt_lc_link_id',
                                          help="The shipment of this bill's shipping list.")

    def write(self, vals):
        """The supplier invoice number and date typed on the bill are those of its shipping list."""
        result = super().write(vals)
        if {'ref', 'invoice_date'} & set(vals):
            for move in self.filtered('mt_packing_id'):
                packing = move.mt_packing_id.sudo()
                updates = {}
                if 'ref' in vals and move.ref and move.ref != packing.invoice_no:
                    updates['invoice_no'] = move.ref
                if 'invoice_date' in vals and move.invoice_date != packing.invoice_date:
                    updates['invoice_date'] = move.invoice_date
                if updates:
                    packing.write(updates)
        return result

    def action_mt_open_shipment(self):
        self.ensure_one()
        shipment = self.mt_shipment_link_id
        return {'type': 'ir.actions.act_window', 'res_model': 'metal.lc.shipment', 'res_id': shipment.id,
                'view_mode': 'form', 'name': shipment.name}

    def action_mt_open_packing_list(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'metal.packing.list', 'res_id': self.mt_packing_id.id,
                'view_mode': 'form', 'name': self.mt_packing_id.name}

    def action_mt_open_lc(self):
        self.ensure_one()
        lc = self.mt_lc_link_id
        return {'type': 'ir.actions.act_window', 'res_model': 'metal.lc', 'res_id': lc.id,
                'view_mode': 'form', 'name': lc.name}

    mt_previous_due = fields.Monetary(
        'Previous Due', compute='_compute_mt_due', currency_field='company_currency_id',
        help="Customer's open receivable without this invoice.")
    mt_overdue = fields.Monetary('Overdue', compute='_compute_mt_due', currency_field='company_currency_id')
    mt_advance = fields.Monetary(
        'Unused Advance', compute='_compute_mt_due', currency_field='company_currency_id',
        help="Payments and credit notes not applied yet. On a posted invoice use 'Outstanding credits - Add'.")
    mt_in_payment = fields.Monetary(
        'In Payment', compute='_compute_mt_due', currency_field='company_currency_id',
        help="Money received from the customer but not confirmed by accounting yet. It is used once recognised.")
    mt_total_due = fields.Monetary(
        'Total Due', compute='_compute_mt_due', currency_field='company_currency_id',
        help="Previous due plus what is still open on this invoice.")
    mt_show_previous_due = fields.Boolean(related='company_id.mt_invoice_show_previous_due')
    mt_open_invoice_ids = fields.Many2many('account.move', string='Previous Unpaid Invoices', compute='_compute_mt_due')

    @api.depends('partner_id', 'state', 'amount_residual', 'amount_total')
    def _compute_mt_due(self):
        for move in self:
            if move.move_type not in ('out_invoice', 'out_refund') or not move.partner_id:
                move.mt_previous_due = move.mt_overdue = move.mt_advance = move.mt_total_due = 0.0
                move.mt_in_payment = 0.0
                move.mt_open_invoice_ids = False
                continue
            move.mt_open_invoice_ids = move.partner_id._mt_open_invoices(move.company_id, move._origin.ids)
            amounts = move.partner_id._mt_receivable_amounts(move.company_id, move._origin.ids)
            move.mt_previous_due = amounts['due']
            move.mt_overdue = amounts['overdue']
            move.mt_advance = amounts['advance']
            move.mt_in_payment = amounts['in_payment']
            own = move.amount_residual_signed if move.state == 'posted' else move.amount_total_signed
            move.mt_total_due = amounts['due'] + own


    def _mt_apply_advance(self):
        """Use the customer's recognised advance on this invoice, oldest first; returns the amount used."""
        self.ensure_one()
        if self.state != 'posted' or self.move_type != 'out_invoice' or self.currency_id.is_zero(self.amount_residual):
            return 0.0
        before = self.amount_residual
        for line in self.partner_id._mt_advance_lines(self.company_id):
            if self.currency_id.is_zero(self.amount_residual):
                break
            self.sudo().js_assign_outstanding_line(line.id)
        used = before - self.amount_residual
        if not self.currency_id.is_zero(used):
            self.message_post(body=self.env._('Advance of the customer used on this invoice: %(amount)s, by %(user)s.',
                                              amount=self.currency_id.format(used), user=self.env.user.name))
        return used

    def action_mt_apply_advance(self):
        self.ensure_one()
        used = self._mt_apply_advance()
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success' if used else 'warning', 'title': self.env._('Advance'),
            'message': self.env._('%s of the advance used on this invoice.', self.currency_id.format(used)) if used
            else self.env._('No recognised advance to use.'),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def action_mt_recognise_payments(self):
        """Accounting administrator: confirm the customer's payments that are still In Process."""
        self.ensure_one()
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(self.env._('Only an accounting administrator can recognise payments.'))
        payments = self.partner_id._mt_in_process_payments(self.company_id)
        payments._mt_recognise()
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': self.env._('Payments recognised'),
            'message': self.env._('%s payment(s) confirmed; they now count as paid / advance.', len(payments)),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def action_mt_pay_with_previous_dues(self):
        """One payment for this invoice and the customer's older unpaid ones (client 2026-09-21)."""
        self.ensure_one()
        require_feature(self.env, 'group_customer_due', self.env._('Customer Due'))
        if self.state != 'posted' or self.move_type != 'out_invoice':
            raise UserError(self.env._("Post the customer invoice first."))
        invoices = self | self.mt_open_invoice_ids
        unpaid = invoices.filtered(lambda m: m.payment_state in ('not_paid', 'partial'))
        if not unpaid:
            raise UserError(self.env._("Nothing to pay: this invoice and the previous ones are settled."))
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_account_payment_register')
        action['context'] = {
            'active_model': 'account.move',
            'active_ids': unpaid.ids,
            'default_group_payment': True,
            'dont_redirect_to_payments': True,
        }
        action['name'] = self.env._('Pay %(count)s invoices — %(total)s',
                                    count=len(unpaid),
                                    total=self.currency_id.format(sum(unpaid.mapped('amount_residual'))))
        return action


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    mt_count_uom_id = fields.Many2one('uom.uom', 'Coil/Piece', domain="[('id', 'in', mt_allowed_count_uom_ids)]")
    mt_count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit')
    mt_size = fields.Char('Size', help="Size the customer asked for, from the order line.")

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for line in self:
            line.mt_allowed_count_uom_ids = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    mt_cost_line_id = fields.Many2one('metal.lc.cost.line', 'LC Charge', copy=False, index='btree_not_null',
                                      readonly=True)


class AccountMovePostCosts(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        """A posted bill of LC charges confirms them at the real amount and lands them in the goods."""
        posted = super()._post(soft=soft)
        charges = posted.invoice_line_ids.mt_cost_line_id
        if charges:
            charges.sudo()._mt_bill_posted()
            charges.shipment_id.sudo()._mt_try_auto_landed()
            charges.filtered(lambda c: not c.shipment_id).lc_id.sudo()._mt_try_auto_landed_lc()
        return posted
