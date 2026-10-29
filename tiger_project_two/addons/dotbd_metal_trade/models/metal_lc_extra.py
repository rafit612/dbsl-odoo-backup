"""LC amendments, the cash part paid outside the LC, Incoterms, planned shipments, expiry warnings and the LC rate
(client testing guide and costing workbook, 2026-09-23)."""
from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .product import _fmt

# what the seller already pays under each Incoterm (ICC Incoterms 2020)
INCOTERM_INCLUDES = {
    'freight': {'CFR', 'CIF', 'CPT', 'CIP', 'DAP', 'DPU', 'DDP'},
    'insurance': {'CIF', 'CIP', 'DAP', 'DPU', 'DDP'},
    'duty': {'DDP'},
}
EXPIRY_STEPS = (30, 15, 7, 0)
NOT_WARNED = 999


class MetalLc(models.Model):
    _inherit = 'metal.lc'

    user_id = fields.Many2one('res.users', 'Responsible', default=lambda self: self.env.user, tracking=True,
                              domain="[('share', '=', False)]",
                              help="Receives the expiry warnings of this LC.")
    # ---------------------------------------------------------------- LC value in the company currency
    exchange_rate = fields.Float(
        'Exchange Rate', digits=(12, 6), compute='_compute_exchange_rate', store=True, readonly=False,
        help="Company currency per one unit of the LC currency, as agreed with the bank. Filled from the currency "
             "rates at the opening date; type the bank's rate if it differs.")
    amount_company = fields.Monetary('LC Amount (Company Currency)', currency_field='company_currency_id',
                                     compute='_compute_amount_company', store=True)
    # ---------------------------------------------------------------- shipments planned vs arrived
    planned_shipment_count = fields.Integer(
        'Planned Shipments', tracking=True,
        help="How many partial shipments this LC allows or expects, e.g. 4. Used for the progress \"3 / 4\".")
    shipment_received_count = fields.Integer('Shipments Received', compute='_compute_shipment_progress')
    shipment_progress = fields.Char('Shipment Progress', compute='_compute_shipment_progress')
    # ---------------------------------------------------------------- expiry
    days_to_expiry = fields.Integer('Days to Expiry', compute='_compute_expiry')
    expiry_status = fields.Selection([
        ('none', 'No Expiry Date'), ('ok', 'In Time'), ('soon', 'Expires Soon'), ('expired', 'Expired'),
        ('done', 'Finished'),
    ], compute='_compute_expiry', string='Expiry')
    expiry_warned_days = fields.Integer(default=NOT_WARNED, copy=False,
                                        help="Technical: the last warning sent, in days before expiry.")
    # ---------------------------------------------------------------- amendments
    amendment_ids = fields.One2many('metal.lc.amendment', 'lc_id', 'Amendments')
    amendment_count = fields.Integer(compute='_compute_amendment_count')
    # ---------------------------------------------------------------- the part paid outside the LC (cash)
    po_value = fields.Monetary('Total PO Value', currency_field='currency_id', compute='_compute_po_value',
                               help="Confirmed purchase orders of this LC, in the LC currency.")
    non_lc_value = fields.Monetary(
        'Paid Outside the LC', currency_field='currency_id', compute='_compute_non_lc_value', store=True,
        readonly=False, tracking=True,
        help="Part of the goods value paid to the supplier directly (cash / TT), not through the LC. Filled with "
             "PO value minus LC amount; change it if the agreement differs.")
    cash_adjust = fields.Monetary('Adjust / Short', currency_field='currency_id',
                                  help="Correction agreed with the supplier: positive adds to what is owed, "
                                       "negative reduces it.")
    cash_payment_ids = fields.One2many('metal.lc.cash.payment', 'lc_id', 'Cash Payments')
    cash_paid = fields.Monetary('Cash Paid', currency_field='currency_id', compute='_compute_cash')
    cash_paid_company = fields.Monetary('Cash Paid (Company Currency)', currency_field='company_currency_id',
                                        compute='_compute_cash')
    cash_due = fields.Monetary('Cash Still Due', currency_field='currency_id', compute='_compute_cash')

    # TT paid on the vendor bills of the shipping lists under this LC (Register Payment, Paid By TT)
    mt_tt_payment_ids = fields.Many2many('account.payment', string='TT Payments on the Bills',
                                         compute='_compute_mt_tt_payment_ids', groups='account.group_account_invoice')
    mt_tt_currency_id = fields.Many2one('res.currency', 'Bill Currency', compute='_compute_mt_tt')
    mt_tt_balance = fields.Monetary('TT Balance (Bills)', currency_field='mt_tt_currency_id', compute='_compute_mt_tt',
                                    help="Invoice of each shipping list minus what the LC paid: the part the supplier "
                                         "is paid outside the LC.")
    mt_tt_paid = fields.Monetary('TT Paid (Bills)', currency_field='mt_tt_currency_id', compute='_compute_mt_tt')
    mt_tt_paid_company = fields.Monetary('TT Paid (Company Currency)', currency_field='company_currency_id',
                                         compute='_compute_mt_tt')
    mt_tt_rate = fields.Float('TT Average Rate', digits=(12, 6), compute='_compute_mt_tt')
    mt_tt_due = fields.Monetary('TT Still Due (Bills)', currency_field='mt_tt_currency_id', compute='_compute_mt_tt')

    def _mt_tt_packings(self):
        self.ensure_one()
        if not self.id:
            return self.env['metal.packing.list']
        return self.env['metal.packing.list'].sudo().search([('lc_id', '=', self.id)])

    def _compute_mt_tt_payment_ids(self):
        for lc in self:
            lc.mt_tt_payment_ids = lc._mt_tt_packings().payment_ids.filtered(lambda p: p.mt_payment_kind != 'lc')

    def _compute_mt_tt(self):
        """In the bills' own currency (the supplier's invoice), so balance, paid and due add up; LC currency only when
        the lists are in several currencies."""
        for lc in self:
            packings = lc._mt_tt_packings()
            currency = packings.currency_id if len(packings.currency_id) == 1 else lc.currency_id
            today = fields.Date.context_today(lc)

            def convert(amount, from_currency, date):
                if not from_currency or from_currency == currency:
                    return amount
                return from_currency._convert(amount, currency, lc.company_id, date or today)

            lc.mt_tt_currency_id = currency
            lc.mt_tt_balance = sum(convert(p.tt_balance_fc, p.currency_id, p.invoice_date or p.date) for p in packings)
            lc.mt_tt_due = sum(convert(p.due_fc, p.currency_id, p.invoice_date or p.date) for p in packings)
            # only what was used on these bills: a TT advance can pay the lists of other LCs too
            lc.mt_tt_paid = sum(convert(p.tt_paid_fc, p.currency_id, p.invoice_date or p.date) for p in packings)
            lc.mt_tt_paid_company = sum(packings.mapped('tt_paid_company'))
            lc.mt_tt_rate = lc.mt_tt_paid_company / lc.mt_tt_paid if lc.mt_tt_paid else 0.0

    @api.depends('currency_id', 'company_id', 'open_date')
    def _compute_exchange_rate(self):
        for lc in self:
            company = lc.company_id or self.env.company
            if not lc.currency_id or lc.currency_id == company.currency_id:
                lc.exchange_rate = 1.0
            else:
                lc.exchange_rate = lc.currency_id._get_conversion_rate(
                    lc.currency_id, company.currency_id, company, lc.open_date or fields.Date.context_today(lc))

    @api.depends('amount', 'exchange_rate')
    def _compute_amount_company(self):
        for lc in self:
            lc.amount_company = lc.amount * (lc.exchange_rate or 1.0)

    @api.depends('planned_shipment_count', 'shipment_ids.state', 'shipment_ids.picking_ids.state')
    def _compute_shipment_progress(self):
        for lc in self:
            # a validated receipt counts, even when nobody moved the shipment to "Goods Received"
            arrived = lc.shipment_ids.filtered(lambda s: s.state in ('received', 'costed', 'closed') or any(
                p.state == 'done' and p.picking_type_code == 'incoming' for p in s.picking_ids))
            total = max(lc.planned_shipment_count, len(lc.shipment_ids))
            lc.shipment_received_count = len(arrived)
            lc.shipment_progress = self.env._('%(done)s / %(total)s received', done=len(arrived), total=total) \
                if total else False

    @api.depends('expiry_date', 'state')
    def _compute_expiry(self):
        today = fields.Date.context_today(self)
        for lc in self:
            if not lc.expiry_date:
                lc.days_to_expiry, lc.expiry_status = 0, 'none'
                continue
            lc.days_to_expiry = (lc.expiry_date - today).days
            if lc.state in ('closed', 'cancel'):
                lc.expiry_status = 'done'
            elif lc.days_to_expiry < 0:
                lc.expiry_status = 'expired'
            elif lc.days_to_expiry <= EXPIRY_STEPS[0]:
                lc.expiry_status = 'soon'
            else:
                lc.expiry_status = 'ok'

    def _compute_amendment_count(self):
        for lc in self:
            lc.amendment_count = len(lc.amendment_ids)

    @api.depends('purchase_ids.amount_total', 'purchase_ids.state', 'purchase_ids.currency_id', 'currency_id')
    def _compute_po_value(self):
        for lc in self:
            total = 0.0
            for order, _untaxed, with_tax, _weight in lc._mt_purchase_parts():
                total += order.currency_id._convert(with_tax, lc.currency_id, lc.company_id,
                                                    order.date_order or fields.Date.context_today(lc))
            lc.po_value = total

    @api.depends('po_value', 'amount')
    def _compute_non_lc_value(self):
        for lc in self:
            lc.non_lc_value = max(lc.po_value - lc.amount, 0.0) if lc.po_value else lc.non_lc_value

    @api.depends('cash_payment_ids.amount', 'cash_payment_ids.amount_company', 'non_lc_value', 'cash_adjust')
    def _compute_cash(self):
        for lc in self:
            lc.cash_paid = sum(lc.cash_payment_ids.mapped('amount'))
            lc.cash_paid_company = sum(lc.cash_payment_ids.mapped('amount_company'))
            lc.cash_due = lc.non_lc_value + lc.cash_adjust - lc.cash_paid

    def write(self, vals):
        if 'expiry_date' in vals:
            vals['expiry_warned_days'] = NOT_WARNED  # a new expiry date starts the warnings again
        return super().write(vals)

    # ---------------------------------------------------------------- actions

    def action_mt_amend(self):
        """Open a new amendment, filled with today's values of the LC."""
        self.ensure_one()
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        return {
            'type': 'ir.actions.act_window', 'res_model': 'metal.lc.amendment', 'view_mode': 'form',
            'name': self.env._('Amend %s', self.name), 'target': 'new',
            'context': {'default_lc_id': self.id, 'default_new_amount': self.amount,
                        'default_new_expiry_date': self.expiry_date, 'default_new_shipment_date': self.shipment_date},
        }

    def action_mt_view_amendments(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'metal.lc.amendment', 'view_mode': 'list,form',
                'name': self.env._('Amendments'), 'domain': [('lc_id', '=', self.id)],
                'context': {'default_lc_id': self.id}}

    @api.model
    def _cron_expiry_warning(self):
        """Warn the responsible person 30, 15 and 7 days before expiry and on the day, once per step."""
        today = fields.Date.context_today(self)
        running = self.search([('state', 'in', ('open', 'shipped', 'received')), ('expiry_date', '!=', False)])
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for lc in running:
            days = (lc.expiry_date - today).days
            step = min((s for s in EXPIRY_STEPS if days <= s), default=None)
            if step is None or step >= lc.expiry_warned_days:
                continue
            if days < 0:
                text = self.env._('LC %(lc)s expired %(days)s day(s) ago (%(date)s).',
                                  lc=lc.name, days=-days, date=lc.expiry_date)
            else:
                text = self.env._('LC %(lc)s expires in %(days)s day(s), on %(date)s. %(progress)s',
                                  lc=lc.name, days=days, date=lc.expiry_date,
                                  progress=lc.shipment_progress and self.env._('Shipments: %s.', lc.shipment_progress) or '')
            user = lc.user_id or lc.create_uid
            if todo and user:
                lc.activity_schedule(activity_type_id=todo.id, date_deadline=max(lc.expiry_date, today),
                                     summary=self.env._('LC expiry'), note=text, user_id=user.id)
            lc.message_post(body=text, partner_ids=user.partner_id.ids)
            lc.expiry_warned_days = step


class MetalLcAmendment(models.Model):
    """One change of an open LC agreed with the bank: amount, dates, and what the bank charged for it."""
    _name = 'metal.lc.amendment'
    _description = 'LC Amendment'
    _order = 'date desc, id desc'
    _check_company_auto = True

    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', required=True, ondelete='cascade', index=True,
                            check_company=True)
    company_id = fields.Many2one(related='lc_id.company_id', store=True)
    currency_id = fields.Many2one(related='lc_id.currency_id', string='LC Currency')
    company_currency_id = fields.Many2one(related='lc_id.company_currency_id', string='Company Currency')
    name = fields.Char('Amendment', compute='_compute_name', store=True)
    number = fields.Integer('No.', readonly=True, copy=False)
    date = fields.Date(required=True, default=fields.Date.context_today)
    reference = fields.Char('Bank Reference')
    reason = fields.Text('Reason', required=True)
    old_amount = fields.Monetary('Amount Before', currency_field='currency_id', readonly=True)
    new_amount = fields.Monetary('New Amount', currency_field='currency_id')
    old_expiry_date = fields.Date('Expiry Before', readonly=True)
    new_expiry_date = fields.Date('New Expiry Date')
    old_shipment_date = fields.Date('Last Shipment Before', readonly=True)
    new_shipment_date = fields.Date('New Last Shipment Date')
    charge = fields.Monetary('Bank Charge', currency_field='company_currency_id',
                             help="Charge and commission of the bank for this amendment. Recorded as an LC cost.")
    charge_line_id = fields.Many2one('metal.lc.cost.line', 'Charge Recorded', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('applied', 'Applied')], default='draft', required=True,
                             readonly=True)
    applied_by = fields.Many2one('res.users', readonly=True, copy=False)
    summary = fields.Char('Changes', compute='_compute_summary')

    @api.depends('lc_id.name', 'number')
    def _compute_name(self):
        for amendment in self:
            amendment.name = '%s / AMD-%s' % (amendment.lc_id.name or '', amendment.number or '?')

    @api.depends('old_amount', 'new_amount', 'old_expiry_date', 'new_expiry_date', 'old_shipment_date',
                 'new_shipment_date', 'state', 'lc_id')
    def _compute_summary(self):
        for amendment in self:
            if not amendment.lc_id:
                amendment.summary = False
                continue
            before = amendment._mt_before()
            changes = []
            if amendment.currency_id.compare_amounts(amendment.new_amount or 0.0, before['amount'] or 0.0):
                changes.append(self.env._('amount %(old)s → %(new)s', old=_fmt(before['amount']),
                                          new=_fmt(amendment.new_amount)))
            if amendment.new_expiry_date and amendment.new_expiry_date != before['expiry']:
                changes.append(self.env._('expiry %(old)s → %(new)s', old=before['expiry'] or '—',
                                          new=amendment.new_expiry_date))
            if amendment.new_shipment_date and amendment.new_shipment_date != before['shipment']:
                changes.append(self.env._('last shipment %(old)s → %(new)s', old=before['shipment'] or '—',
                                          new=amendment.new_shipment_date))
            amendment.summary = '; '.join(changes) or self.env._('No change of amount or dates')

    def _mt_before(self):
        if self.state == 'applied':
            return {'amount': self.old_amount, 'expiry': self.old_expiry_date, 'shipment': self.old_shipment_date}
        return {'amount': self.lc_id.amount, 'expiry': self.lc_id.expiry_date, 'shipment': self.lc_id.shipment_date}

    @api.model_create_multi
    def create(self, vals_list):
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        return super().create(vals_list)

    def action_apply(self):
        """Write the new values on the LC, keep the old ones here, and record the bank's charge as an LC cost."""
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        for amendment in self.filtered(lambda a: a.state == 'draft'):
            lc = amendment.lc_id
            if lc.state in ('closed', 'cancel'):
                raise UserError(self.env._("A closed or cancelled LC cannot be amended."))
            before = amendment._mt_before()
            summary = amendment.summary
            values = {}
            if amendment.currency_id.compare_amounts(amendment.new_amount or 0.0, lc.amount or 0.0):
                values['amount'] = amendment.new_amount
            if amendment.new_expiry_date and amendment.new_expiry_date != lc.expiry_date:
                values['expiry_date'] = amendment.new_expiry_date
            if amendment.new_shipment_date and amendment.new_shipment_date != lc.shipment_date:
                values['shipment_date'] = amendment.new_shipment_date
            amendment.write({
                'old_amount': before['amount'], 'old_expiry_date': before['expiry'],
                'old_shipment_date': before['shipment'], 'state': 'applied', 'applied_by': self.env.user.id,
                'number': len(lc.amendment_ids.filtered(lambda a: a.state == 'applied')) + 1,
            })
            if values:
                lc.write(values)
            if amendment.charge:
                cost_type = self.env.ref('dotbd_metal_trade.cost_type_amendment', raise_if_not_found=False) or \
                    self.env['metal.lc.cost.type'].search([('level', '=', 'lc')], limit=1)
                line = self.env['metal.lc.cost.line'].create({
                    'lc_id': lc.id, 'cost_type_id': cost_type.id, 'name': amendment.name, 'date': amendment.date,
                    'reference': amendment.reference, 'amount_fc': amendment.charge,
                    'currency_id': lc.company_currency_id.id, 'rate': 1.0,
                })
                line.action_confirm()
                amendment.charge_line_id = line
            lc.message_post(body=self.env._('Amendment %(name)s applied: %(changes)s. Reason: %(reason)s',
                                            name=amendment.name, changes=summary, reason=amendment.reason))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': self.env._('Amendment applied'),
            'message': ', '.join(self.mapped('name')),
            'next': {'type': 'ir.actions.act_window_close'}}}


class MetalLcCashPayment(models.Model):
    """A payment of the part of the goods paid outside the LC (1st, 2nd, 3rd... tranche)."""
    _name = 'metal.lc.cash.payment'
    _description = 'LC Cash Payment'
    _order = 'date, id'

    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='lc_id.company_id', store=True)
    currency_id = fields.Many2one(related='lc_id.currency_id', string='LC Currency')
    company_currency_id = fields.Many2one(related='lc_id.company_currency_id', string='Company Currency')
    tranche = fields.Char('Tranche', compute='_compute_tranche')
    date = fields.Date(required=True, default=fields.Date.context_today)
    amount = fields.Monetary('Amount', currency_field='currency_id', required=True)
    rate = fields.Float('Rate', digits=(12, 6), compute='_compute_rate', store=True, readonly=False,
                        help="Company currency per one unit of the LC currency on the day of payment.")
    amount_company = fields.Monetary('Amount (Company Currency)', currency_field='company_currency_id',
                                     compute='_compute_amount_company', store=True)
    method = fields.Selection([('cash', 'Cash'), ('bank', 'Bank / TT'), ('other', 'Other')], default='cash',
                              required=True)
    reference = fields.Char('Reference')
    note = fields.Char('Note')

    def _compute_tranche(self):
        labels = {1: '1st', 2: '2nd', 3: '3rd'}
        for payment in self:
            ordered = payment.lc_id.cash_payment_ids.sorted(lambda p: (p.date or fields.Date.today(), p.id or 0))
            position = list(ordered).index(payment) + 1 if payment in ordered else len(ordered) + 1
            payment.tranche = labels.get(position, '%sth' % position)

    @api.depends('lc_id.exchange_rate', 'date')
    def _compute_rate(self):
        for payment in self:
            payment.rate = payment.rate or payment.lc_id.exchange_rate or 1.0

    @api.depends('amount', 'rate')
    def _compute_amount_company(self):
        for payment in self:
            payment.amount_company = payment.amount * (payment.rate or 1.0)


class MetalLcShipment(models.Model):
    _inherit = 'metal.lc.shipment'

    # the LC margin is split over the shipments by invoice value; the bank releases each share on arrival
    margin_share = fields.Monetary('Margin Share', currency_field='company_currency_id', compute='_compute_margin_share',
                                   help="LC margin paid × this shipment's invoice value ÷ the LC amount.")
    margin_released = fields.Monetary('Margin Released', currency_field='company_currency_id', readonly=True,
                                      copy=False)

    @api.depends('amount', 'lc_id.amount', 'lc_id.deposit_total', 'lc_id.shipment_ids.amount')
    def _compute_margin_share(self):
        for shipment in self:
            lc = shipment.lc_id
            base = lc.amount or sum(lc.shipment_ids.mapped('amount'))
            shipment.margin_share = lc.deposit_total * shipment.amount / base if base else 0.0

    def action_mt_release_margin(self):
        """The bank released this shipment's share of the margin back to the main account."""
        require_feature(self.env, 'group_lc_manager', self.env._('Letters of Credit: manage'))
        for shipment in self:
            lc = shipment.lc_id
            amount = min(shipment.margin_share - shipment.margin_released, lc.refund_amount)
            if lc.company_currency_id.compare_amounts(amount, 0.0) <= 0:
                raise UserError(self.env._("Nothing left to release for %s: enter the LC margin and the shipment's "
                                           "invoice amount first.", shipment.name))
            label = self.env._('Margin released for %(shipment)s', shipment=shipment.name)
            shipment.margin_released += amount
            lc.margin_settled += amount
            if lc.company_id.mt_lc_post_entries:
                lc._mt_book(amount, lc._mt_bank_account(), lc._mt_deposit_account(), label)
                lc.margin_settled_booked += amount
            else:
                lc.message_post(body=self.env._('%(label)s: %(amount)s.', label=label,
                                                amount=lc.company_currency_id.format(amount)))
            shipment.message_post(body=self.env._('%(label)s: %(amount)s.', label=label,
                                                  amount=lc.company_currency_id.format(amount)))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': self.env._('Margin released'), 'message': ', '.join(self.mapped('name')),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    incoterm_id = fields.Many2one(
        'account.incoterms', 'Incoterm', compute='_compute_incoterm_id', store=True, readonly=False, tracking=True,
        help="Terms of the supplier's invoice. On CIF the invoice already pays sea freight and insurance, so the "
             "same charges entered again would be counted twice.")
    incoterm_warning = fields.Char(compute='_compute_incoterm_warning')

    @api.depends('lc_id')
    def _compute_incoterm_id(self):
        for shipment in self:
            if not shipment.incoterm_id:
                shipment.incoterm_id = shipment.lc_id.purchase_ids.incoterm_id[:1]

    @api.depends('incoterm_id', 'cost_line_ids.cost_type_id', 'cost_line_ids.state',
                 'cost_line_ids.incoterm_override')
    def _compute_incoterm_warning(self):
        for shipment in self:
            clashes = shipment.cost_line_ids.filtered(
                lambda l: l.state != 'cancel' and l.incoterm_conflict and not l.incoterm_override)
            shipment.incoterm_warning = clashes and self.env._(
                '%(term)s already includes %(what)s: check it is not counted twice.',
                term=shipment.incoterm_id.code, what=', '.join(clashes.mapped('cost_type_id.name'))) or False


class MetalLcCostType(models.Model):
    _inherit = 'metal.lc.cost.type'

    incoterm_part = fields.Selection([
        ('freight', 'Main Freight'), ('insurance', 'Cargo Insurance'), ('duty', 'Import Duty & Taxes'),
    ], 'Covered by Incoterms',
        help="Set it when some Incoterms put this charge in the supplier's price (freight on CFR/CIF, insurance on "
             "CIF/CIP, duty on DDP). The module then warns before the charge is added a second time.")


class MetalLcCostLine(models.Model):
    _inherit = 'metal.lc.cost.line'

    # estimate first, final bill later: the difference goes into the goods as its own charge
    final_amount_fc = fields.Monetary('Final Bill Amount', currency_field='currency_id', copy=False,
                                      help="Type the amount of the real bill, then press Final Bill.")
    estimate_line_id = fields.Many2one('metal.lc.cost.line', 'Estimate Corrected', readonly=True, copy=False,
                                       index='btree_not_null')
    variance_line_ids = fields.One2many('metal.lc.cost.line', 'estimate_line_id', 'Final Bill Differences')

    def action_mt_final_bill(self):
        """The real bill arrived for an estimated charge. Still outside the goods: the charge takes the real
        amount. Already in the goods: the difference is added (or taken back) as its own charge and landed at once."""
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        for line in self:
            if not line.provisional:
                raise UserError(self.env._('"%s" is not an estimate.', line.name or line.cost_type_id.name))
            if line.state == 'cancel':
                raise UserError(self.env._("A cancelled charge has no final bill."))
            final = line.final_amount_fc
            difference = final - line.amount_fc
            owner = line.shipment_id or line.lc_id
            if line.state in ('draft', 'confirmed'):
                booked = bool(line.move_id)
                line._mt_reverse_entries()
                line.write({'amount_fc': final, 'provisional': False})
                if booked:
                    line._mt_post_entries()
                owner.message_post(body=self.env._(
                    'Final bill for %(charge)s: %(amount)s (estimate was %(estimate)s).',
                    charge=line.name or line.cost_type_id.name, amount=_fmt(final),
                    estimate=_fmt(final - difference)))
                continue
            line.provisional = False
            if line.currency_id.is_zero(difference):
                owner.message_post(body=self.env._('Final bill for %s equals the estimate.',
                                                   line.name or line.cost_type_id.name))
                continue
            variance = self.create({
                'lc_id': line.lc_id.id, 'shipment_id': line.shipment_id.id, 'cost_type_id': line.cost_type_id.id,
                'name': self.env._('Final bill difference: %s', line.name or line.cost_type_id.name),
                'date': fields.Date.context_today(self), 'partner_id': line.partner_id.id,
                'reference': line.reference, 'payment_mode': line.payment_mode,
                'credit_account_id': line.credit_account_id.id, 'currency_id': line.currency_id.id,
                'amount_fc': difference, 'rate': line.rate, 'capitalize': line.capitalize,
                'incoterm_override': line.incoterm_override, 'estimate_line_id': line.id,
            })
            variance.action_confirm()
            if variance.capitalize and line.shipment_id:
                landed = line.shipment_id._mt_landed_cost(variance)
                landed.button_validate()
            owner.message_post(body=self.env._(
                'Final bill for %(charge)s: %(amount)s. The difference of %(difference)s went into the goods.',
                charge=line.name or line.cost_type_id.name, amount=_fmt(final), difference=_fmt(difference)))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': self.env._('Final bill recorded'),
            'message': ', '.join(n for n in self.mapped('name') if n),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    incoterm_conflict = fields.Boolean(compute='_compute_incoterm_conflict')
    incoterm_override = fields.Boolean(
        'Paid on Top of the Incoterm', copy=False,
        help="Tick when this charge really is extra, although the Incoterm already covers this kind of cost.")

    @api.depends('cost_type_id.incoterm_part', 'shipment_id.incoterm_id')
    def _compute_incoterm_conflict(self):
        for line in self:
            part, code = line.cost_type_id.incoterm_part, line.shipment_id.incoterm_id.code
            line.incoterm_conflict = bool(part and code and code.upper() in INCOTERM_INCLUDES[part])

    def action_confirm(self):
        for line in self.filtered(lambda l: l.state == 'draft' and l.incoterm_conflict and not l.incoterm_override):
            raise UserError(self.env._(
                '%(term)s means the supplier\'s price already includes %(what)s. Confirming "%(charge)s" would count '
                'it twice. If it really is an extra charge, tick "Paid on Top of the Incoterm" first.',
                term=line.shipment_id.incoterm_id.code, what=dict(
                    line.cost_type_id._fields['incoterm_part']._description_selection(self.env))[
                    line.cost_type_id.incoterm_part].lower(),
                charge=line.name or line.cost_type_id.name))
        return super().action_confirm()
