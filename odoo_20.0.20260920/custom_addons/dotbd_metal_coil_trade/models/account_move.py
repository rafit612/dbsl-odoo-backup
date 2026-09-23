from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    mt_previous_due = fields.Monetary(
        'Previous Due', compute='_compute_mt_due', currency_field='company_currency_id',
        help="Customer's open receivable without this invoice.")
    mt_overdue = fields.Monetary('Overdue', compute='_compute_mt_due', currency_field='company_currency_id')
    mt_advance = fields.Monetary(
        'Unused Advance', compute='_compute_mt_due', currency_field='company_currency_id',
        help="Payments and credit notes not applied yet. On a posted invoice use 'Outstanding credits - Add'.")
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
                move.mt_open_invoice_ids = False
                continue
            move.mt_open_invoice_ids = move.partner_id._mt_open_invoices(move.company_id, move._origin.ids)
            amounts = move.partner_id._mt_receivable_amounts(move.company_id, move._origin.ids)
            move.mt_previous_due = amounts['due']
            move.mt_overdue = amounts['overdue']
            move.mt_advance = amounts['advance']
            own = move.amount_residual_signed if move.state == 'posted' else move.amount_total_signed
            move.mt_total_due = amounts['due'] + own


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    mt_count_uom_id = fields.Many2one('uom.uom', 'Coil/Piece', domain="[('id', 'in', mt_allowed_count_uom_ids)]")
    mt_count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit')

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for line in self:
            line.mt_allowed_count_uom_ids = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id
