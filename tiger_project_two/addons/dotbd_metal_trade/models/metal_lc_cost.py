from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .product import _fmt


class MetalLcCostType(models.Model):
    """The kinds of charge an import carries, as data (client 2026-09-21).

    Every trade has its own vocabulary for these charges, so they are records the customer creates and renames,
    never fields in the code.
    """
    _name = 'metal.lc.cost.type'
    _description = 'LC Cost Type'
    _order = 'sequence, name'
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    code = fields.Char()
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    level = fields.Selection([
        ('lc', 'Letter of Credit'),
        ('shipment', 'Shipment'),
    ], default='shipment', required=True, help="Where this charge is entered: once for the whole credit, or per "
                                               "shipment (each bill of lading has its own).")
    capitalize = fields.Boolean(
        'Adds to the Goods', default=True,
        help="Tick when the charge becomes part of the stock value, so the cost per kg goes up. Untick for a "
             "recoverable tax or a charge your accountant keeps as a period expense.")
    is_deposit = fields.Boolean(
        'Security Deposit', help="Money parked at the bank (an LC margin). It is followed and refunded, "
                                 "never added to the goods.")
    split_method = fields.Selection([
        ('mt_by_invoice_value', 'By LC Invoice Value'),
        ('by_current_cost_price', 'By Value'),
        ('by_quantity', 'By Quantity'),
        ('by_weight', 'By Weight'),
        ('equal', 'Equal'),
    ], default='mt_by_invoice_value', required=True,
        help="How the charge is shared over the products. The costing sheet shares by value.")
    product_id = fields.Many2one(
        'product.product', 'Cost Product', check_company=True, domain="[('landed_cost_ok', '=', True)]",
        help="Service product used on the landed cost. Left empty, one is created the first time it is needed.")
    account_id = fields.Many2one(
        'account.account', 'Account', check_company=True,
        help="Used only when LC charges are booked in accounting (Settings → Metal Trade). The deposit account for "
             "a security deposit, the expense account for a charge that does not go into the goods. Charges that "
             "go into the goods use the company's clearing account unless this is set.")
    note = fields.Char('Note')

    _name_company_uniq = models.Constraint('unique(name, company_id)', 'This cost type already exists.')

    def _mt_product(self):
        """The service product Odoo needs on a landed cost line; created once, then reused."""
        self.ensure_one()
        if not self.product_id:
            self.product_id = self.env['product.product'].sudo().create({
                'name': self.name,
                'type': 'service',
                'landed_cost_ok': True,
                'split_method_landed_cost': self.split_method if self.split_method != 'mt_by_invoice_value'
                else 'by_current_cost_price',
                'company_id': self.company_id.id or False,
            })
        return self.product_id


class MetalLcCostLine(models.Model):
    """One real charge on an LC or on one of its shipments."""
    _name = 'metal.lc.cost.line'
    _description = 'LC Cost'
    _order = 'date desc, id desc'
    _check_company_auto = True

    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', required=True, ondelete='cascade', index=True)
    shipment_id = fields.Many2one('metal.lc.shipment', 'Shipment', ondelete='cascade', index='btree_not_null',
                                  domain="[('lc_id', '=', lc_id)]",
                                  help="Leave empty for a charge that belongs to the whole credit.")
    company_id = fields.Many2one(related='lc_id.company_id', store=True, index=True)
    currency_id = fields.Many2one('res.currency', 'Currency', required=True,
                                  default=lambda self: self.env.company.currency_id)
    company_currency_id = fields.Many2one(related='company_id.currency_id', string='Company Currency')
    cost_type_id = fields.Many2one('metal.lc.cost.type', 'Cost Type', required=True, check_company=True)
    name = fields.Char('Description')
    date = fields.Date(required=True, default=fields.Date.context_today)
    partner_id = fields.Many2one('res.partner', 'Paid To')
    reference = fields.Char('Document Reference')
    payment_mode = fields.Selection([
        ('bank', 'Bank'), ('cash', 'Cash'), ('loan', 'Loan'), ('credit', 'On Credit'),
    ], default='bank')
    amount_fc = fields.Monetary('Amount', currency_field='currency_id', required=True)
    rate = fields.Float('Exchange Rate', digits=(12, 6), default=1.0)
    amount = fields.Monetary('Amount (Company)', currency_field='company_currency_id',
                             compute='_compute_amount', store=True, readonly=False)
    capitalize = fields.Boolean('Adds to the Goods', compute='_compute_from_type', store=True, readonly=False)
    is_deposit = fields.Boolean(related='cost_type_id.is_deposit')
    provisional = fields.Boolean(
        'Estimate', help="Tick while the real bill has not arrived. The goods already carry the expected cost; "
                         "book the difference later when the bill comes.")
    state = fields.Selection([
        ('draft', 'Draft'), ('confirmed', 'Confirmed'), ('capitalized', 'In the Goods'), ('cancel', 'Cancelled'),
    ], default='draft', required=True)
    landed_cost_id = fields.Many2one('stock.landed.cost', 'Landed Cost', readonly=True, index='btree_not_null')
    bill_id = fields.Many2one('account.move', 'Vendor Bill', readonly=True, copy=False, index='btree_not_null',
                              help="The vendor bill of this charge. Posting it confirms the charge at the real amount and "
                                   "puts it into the cost of the received goods.")
    bill_state = fields.Selection(related='bill_id.state', string='Bill Status')
    move_id = fields.Many2one('account.move', 'Journal Entry', readonly=True, copy=False, index='btree_not_null')
    credit_account_id = fields.Many2one(
        'account.account', 'Paid From', compute='_compute_credit_account_id', store=True, readonly=False,
        check_company=True, help="Credit side of the entry when LC charges are booked in accounting.")
    note = fields.Char('Note')

    @api.depends('amount_fc', 'rate')
    def _compute_amount(self):
        for line in self:
            line.amount = line.amount_fc * (line.rate or 1.0)

    @api.depends('cost_type_id')
    def _compute_from_type(self):
        for line in self:
            line.capitalize = line.cost_type_id.capitalize and not line.cost_type_id.is_deposit

    @api.depends('payment_mode', 'partner_id', 'company_id')
    def _compute_credit_account_id(self):
        for line in self:
            company = line.company_id or self.env.company
            line.credit_account_id = {
                'bank': company.mt_lc_bank_account_id,
                'cash': company.mt_lc_cash_account_id,
                'loan': company.mt_lc_loan_account_id,
                'credit': line.partner_id.with_company(company).property_account_payable_id,
            }.get(line.payment_mode) or line.credit_account_id

    def _mt_exchange_account(self):
        """Payments are the cost of the goods: the extra cost is credited to the exchange difference account Odoo
        debited when the bill was reconciled with the payments (and the other way round), so profit is untouched."""
        self.ensure_one()
        if self.cost_type_id != self.env.ref('dotbd_metal_trade.cost_type_goods_payment', raise_if_not_found=False):
            return self.env['account.account']
        company = self.company_id
        return company.expense_currency_exchange_account_id if self.amount > 0 else company.income_currency_exchange_account_id

    def _mt_debit_account(self):
        self.ensure_one()
        if self.capitalize:
            return self.cost_type_id.account_id or self.company_id.mt_lc_clearing_account_id
        return self.cost_type_id.account_id

    def _mt_post_entries(self):
        """Book each charge: debit clearing / deposit / expense, credit what paid it (03 AD-23)."""
        for line in self:
            company = line.company_id
            if not company.mt_lc_post_entries or line.move_id or line.bill_id or not line.amount:
                continue  # a charge with a vendor bill is booked by the bill
            debit, credit = line._mt_debit_account(), line.credit_account_id
            missing = [label for label, account in (
                (self.env._('the LC journal (Settings)'), company.mt_lc_journal_id),
                (self.env._('the account of cost type "%s"', line.cost_type_id.name), debit),
                (self.env._('the "Paid From" account'), credit),
            ) if not account]
            if missing:
                raise UserError(self.env._('Cannot book %(charge)s: set %(missing)s first.',
                                           charge=line.name or line.cost_type_id.name, missing=', '.join(missing)))
            label = '%s — %s' % (line.lc_id.name, line.name or line.cost_type_id.name)
            partner = line.partner_id.id or False
            amount = line.amount
            if amount < 0:  # a final bill lower than the estimate: the entry runs the other way
                debit, credit, amount = credit, debit, -amount
            move = self.env['account.move'].create({
                'move_type': 'entry',
                'journal_id': company.mt_lc_journal_id.id,
                'date': line.date,
                'ref': line.reference or label,
                'company_id': company.id,
                'line_ids': [
                    Command.create({'name': label, 'account_id': debit.id, 'debit': amount, 'partner_id': partner}),
                    Command.create({'name': label, 'account_id': credit.id, 'credit': amount,
                                    'partner_id': partner}),
                ],
            })
            move.action_post()
            line.move_id = move

    def _mt_reverse_entries(self):
        for line in self.filtered('move_id'):
            line.move_id._reverse_moves(
                [{'ref': self.env._('Reversal of %s', line.move_id.name)}], cancel=True)
            line.move_id = False

    @api.onchange('cost_type_id')
    def _onchange_cost_type_id(self):
        if self.cost_type_id and not self.name:
            self.name = self.cost_type_id.name

    def action_create_vendor_bill(self):
        """The charges as vendor bills (one per supplier and currency): the bill is the accounting of the charge."""
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        lines = self.filtered(lambda l: l.state in ('draft', 'confirmed') and not l.bill_id and not l.is_deposit)
        if not lines:
            raise UserError(self.env._("Choose charges that are not yet billed, cancelled or in the goods."))
        if lines.filtered('move_id'):
            raise UserError(self.env._("A charge already booked as a journal entry cannot also get a vendor bill."))
        missing = lines.filtered(lambda l: not l.partner_id)
        if missing:
            raise UserError(self.env._(
                "Choose who each charge is paid to (Paid To) first: it is the supplier of the bill. Missing on: %s",
                ', '.join('%s %s' % (l.cost_type_id.name, _fmt(l.amount_fc)) for l in missing)))
        groups = defaultdict(lambda: self.env['metal.lc.cost.line'])
        for line in lines:
            groups[(line.partner_id, line.currency_id, line.company_id)] |= line
        bills = self.env['account.move']
        for (partner, currency, company), group in groups.items():
            references = [r for r in group.mapped('reference') if r]
            bill = self.env['account.move'].with_company(company).create({
                'move_type': 'in_invoice', 'partner_id': partner.id, 'currency_id': currency.id,
                'invoice_date': fields.Date.context_today(self), 'company_id': company.id,
                'ref': ', '.join(dict.fromkeys(references)) or ', '.join(group.mapped('lc_id.name')),
                'mt_lc_id': group.lc_id[:1].id if len(group.lc_id) == 1 else False,
                'invoice_line_ids': [Command.create({
                    'product_id': line.cost_type_id._mt_product().id,
                    'name': '%s — %s' % (line.lc_id.name, line.name or line.cost_type_id.name),
                    'quantity': 1.0, 'price_unit': line.amount_fc, 'tax_ids': [Command.clear()],
                    'mt_cost_line_id': line.id}) for line in group]})
            group.write({'bill_id': bill.id})
            bills |= bill
        if len(bills) == 1:
            return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': bills.id,
                    'view_mode': 'form', 'name': bills.display_name}
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'view_mode': 'list,form',
                'domain': [('id', 'in', bills.ids)], 'name': self.env._('Vendor Bills')}

    def _mt_bill_posted(self):
        """The vendor bill of these charges was posted: the real amount becomes the charge, then it goes into the goods."""
        for line in self:
            bill_line = line.bill_id.invoice_line_ids.filtered(lambda l: l.mt_cost_line_id == line)[:1]
            if not bill_line or line.state in ('cancel',):
                continue
            real = bill_line.price_subtotal
            rate = abs(bill_line.balance) / real if real else line.rate
            if line.state in ('draft', 'confirmed'):
                line.write({'amount_fc': real, 'rate': rate, 'provisional': False})
                line.action_confirm()
            elif line.state == 'capitalized' and not line.currency_id.is_zero(real - line.amount_fc):
                line.write({'provisional': True, 'final_amount_fc': real})
                line.action_mt_final_bill()

    def action_confirm(self):
        lines = self.filtered(lambda l: l.state == 'draft')
        lines.write({'state': 'confirmed'})
        lines._mt_post_entries()

    def action_cancel(self):
        lines = self.filtered(lambda l: l.state != 'capitalized')
        lines._mt_reverse_entries()
        lines.write({'state': 'cancel'})

    def action_draft(self):
        lines = self.filtered(lambda l: l.state != 'capitalized')
        lines._mt_reverse_entries()
        lines.write({'state': 'draft'})


class StockLandedCostLines(models.Model):
    _inherit = 'stock.landed.cost.lines'

    split_method = fields.Selection(
        selection_add=[('mt_by_invoice_value', 'By LC Invoice Value')],
        # if the module is removed, fall back to Odoo's own value split (the core field has no default)
        ondelete={'mt_by_invoice_value': lambda lines: lines.write({'split_method': 'by_current_cost_price'})})


class StockLandedCost(models.Model):
    _inherit = 'stock.landed.cost'

    def button_validate(self):
        result = super().button_validate()
        done = self.filtered(lambda c: c.state == 'done')
        self.env['metal.lc.cost.line'].search([('landed_cost_id', 'in', done.ids)]).write({'state': 'capitalized'})
        for shipment in done.mt_shipment_id:
            shipment.action_compute_shares()
        return result

    def compute_landed_cost(self):
        """Share a cost the way the costing sheet does: by each product's share of the shipment invoice.

        Odoo's own "By Value" uses what the receipt was valued at, which is not the invoice value when the bill
        is not posted yet, the rate moved, or the shipment came short (client 2026-09-21).
        """
        result = super().compute_landed_cost()
        adjustments = self.env['stock.valuation.adjustment.lines']
        for cost in self.filtered(lambda c: c.mt_shipment_id):
            shares = cost.mt_shipment_id._mt_value_shares()
            if not shares:
                continue  # no sheet lines: Odoo's own split stays
            for line in cost.cost_lines.filtered(lambda l: l.split_method == 'mt_by_invoice_value'):
                lines = cost.valuation_adjustment_lines.filtered(lambda a: a.cost_line_id == line)
                qty_per_product = defaultdict(float)
                for adjustment in lines:
                    qty_per_product[adjustment.product_id.id] += adjustment.quantity
                values, allocated = {}, 0.0
                for adjustment in lines:
                    share = shares.get(adjustment.product_id.id, 0.0)
                    product_qty = qty_per_product[adjustment.product_id.id] or 1.0
                    value = cost.currency_id.round(
                        line.price_unit * share * (adjustment.quantity / product_qty))
                    values[adjustment.id] = value
                    allocated += value
                if not values:
                    continue
                # the last line takes the rounding difference, as Odoo does for its own methods
                difference = cost.currency_id.round(line.price_unit - allocated)
                if not cost.currency_id.is_zero(difference):
                    values[max(values)] += difference
                for adjustment_id, value in values.items():
                    adjustments.browse(adjustment_id).additional_landed_cost = value
        return result


class StockValuationAdjustmentLines(models.Model):
    _inherit = 'stock.valuation.adjustment.lines'

    def _create_account_move_line(self, credit_account_id, debit_account_id, remaining_qty):
        """Odoo moves only the in-stock share of a landed cost into stock (stock_landed_cost.py:367-384); the share
        of goods already sold stays on the credit account. When LC charges are booked on the clearing account
        (AD-23) that share belongs in the cost of goods sold, in the same entry."""
        lines = super()._create_account_move_line(credit_account_id, debit_account_id, remaining_qty)
        cost = self.cost_id
        if not (cost.mt_shipment_id and cost.company_id.mt_lc_post_entries and self.cost_line_id.account_id
                and self.quantity):
            return lines
        sold = self.quantity - max(remaining_qty, 0.0)
        amount = self.additional_landed_cost * sold / self.quantity if sold > 0 else 0.0
        expense = self.product_id.product_tmpl_id.get_product_accounts()['expense']
        if cost.company_id.currency_id.is_zero(amount) or not expense:
            return lines
        base = dict(self._prepare_account_move_line_values(), name='%s (%s)' % (self.name, self.env._('sold')))
        cogs, clearing = dict(base, account_id=expense.id), dict(base, account_id=credit_account_id)
        if amount > 0:
            cogs['debit'], clearing['credit'] = amount, amount
        else:
            cogs['credit'], clearing['debit'] = -amount, -amount
        return list(lines or []) + [[0, 0, cogs], [0, 0, clearing]]
