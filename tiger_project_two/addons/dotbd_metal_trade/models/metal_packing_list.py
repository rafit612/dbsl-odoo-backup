import uuid

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .metal_access import require_feature
from .product import _fmt


def _kg(value):
    """3,010 or 6,000.5: weights in a sentence."""
    return ('{:,.2f}'.format(value or 0.0)).rstrip('0').rstrip('.')


MT_SHORT_TOLERANCE = 0.02  # what is weighed may fall 2% short of what was sent and still count as received


def _letter(index):
    """0 -> A, 1 -> B ... 25 -> Z, 26 -> AA: the suffix of the shipments of one purchase order."""
    letters, number = '', index + 1
    while number:
        number, rest = divmod(number - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


class MetalPackingList(models.Model):
    """The shipping list: what the supplier sends in one shipment, entered when it goes and weighed when it arrives.

    The supplier makes some of the ordered goods ready, a part of a quantity, or a whole order, and sends them.
    That shipment is a shipping list named after the purchase order and a letter: T038A for the first shipment of
    purchase T038, T038B for the next; goods of two orders in one shipment give T038AT039A, and a quality can follow after a dash: T038DT043A-7K (client 2026-10-05).
    When the goods reach the port the list goes under a Letter of Credit; the coils and crates are then entered with
    their label, N.W and G.W, and the delivery is validated.
    """
    _name = 'metal.packing.list'
    _description = 'Shipping List'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Shipping List No.', required=True, copy=False, default='/', tracking=True,
                       help="The purchase order number and a letter, e.g. T038A; T038AT039A for two orders; -7K after it when a quality is set.")
    active = fields.Boolean(default=True, help="Untick (archive) a shipping list that was cancelled: its goods "
                                               "become available again for another shipment.")
    quality = fields.Char('Quality', tracking=True,
                          help="Added after a dash to the number, e.g. 7K gives T038DT043A-7K (optional).")
    date = fields.Date(default=fields.Date.context_today, required=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', check_company=True, tracking=True,
                            help="Chosen when the goods reach the port. The delivery cannot be validated without it.")
    shipment_id = fields.Many2one('metal.lc.shipment', 'Shipment', domain="[('lc_id', '=', lc_id)]",
                                  check_company=True, help="Made for you when the delivery is validated, if empty.")
    goods_ids = fields.One2many('metal.packing.list.goods', 'packing_id', 'Goods Sent', copy=True)
    currency_id = fields.Many2one('res.currency', 'Currency', compute='_compute_currency_id', store=True,
                                  help="The currency of the supplier's invoice (the purchase orders').")
    company_currency_id = fields.Many2one(related='company_id.currency_id', string='Company Currency')
    invoice_no = fields.Char('Supplier Invoice No.', tracking=True)
    invoice_date = fields.Date('Invoice Date')
    invoice_amount = fields.Monetary(
        'Invoice Amount', currency_field='currency_id', compute='_compute_invoice_amount', store=True,
        readonly=False, tracking=True,
        help="What the supplier's commercial invoice asks for these goods. Worked out from the goods sent; "
             "type the invoice figure if it differs.")
    bill_ids = fields.One2many('account.move', 'mt_packing_id', 'Vendor Bills')
    bill_id = fields.Many2one('account.move', 'Vendor Bill', compute='_compute_bill_id')
    payment_ids = fields.Many2many('account.payment', string='Payments to the Supplier', compute='_compute_payments',
                                   help="Payments of the vendor bill: LC (the bank) or TT (the company).")
    lc_paid_fc = fields.Monetary('Paid by LC', currency_field='currency_id', compute='_compute_payments')
    tt_balance_fc = fields.Monetary('TT Balance', currency_field='currency_id', compute='_compute_payments',
                                    help="Invoice amount minus what the LC pays: the part paid to the supplier "
                                         "directly, outside the LC.")
    tt_paid_fc = fields.Monetary('Paid by TT', currency_field='currency_id', compute='_compute_payments')
    tt_paid_company = fields.Monetary('Paid by TT (Company Currency)', currency_field='company_currency_id',
                                      compute='_compute_payments')
    pi_numbers = fields.Char('PI No.', compute='_compute_purchase_ids', help="The Proforma Invoices of the orders on this list.")
    due_fc = fields.Monetary('Still Due', currency_field='currency_id', compute='_compute_payments')
    paid_amount = fields.Monetary('Total Paid (Company Currency)', currency_field='company_currency_id',
                                  compute='_compute_payments', help="LC payment + TT payment, in company currency.")
    blended_rate = fields.Float('Average Rate', digits=(12, 6), compute='_compute_payments')
    lc_rate = fields.Float('LC Rate', digits=(12, 6), compute='_compute_payments')
    tt_rate = fields.Float('TT Rate', digits=(12, 6), compute='_compute_payments')
    rate_saving = fields.Monetary('Saving from the TT Rate', currency_field='company_currency_id',
                                  compute='_compute_payments',
                                  help="What the TT part would have cost more at the LC rate.")
    cost_line_id = fields.Many2one('metal.lc.cost.line', 'Goods Cost Adjustment', readonly=True, copy=False)
    cost_in_goods = fields.Boolean('Payments in the Goods Cost', readonly=True, copy=False,
                                   help="Done by itself when the vendor bill is fully paid and the goods are received.")
    purchase_ids = fields.Many2many('purchase.order', string='Purchase Orders', compute='_compute_purchase_ids')
    partner_id = fields.Many2one('res.partner', 'Supplier', compute='_compute_partner_id', store=True)
    bl_number = fields.Char('B/L No.', help="Copied to every coil received from this list unless a line has its own.")
    line_ids = fields.One2many('metal.packing.list.line', 'packing_id', 'Coils & Crates', copy=True)
    state = fields.Selection([('draft', 'On the Way'), ('partial', 'Partly Received'), ('done', 'Received')],
                             compute='_compute_state', store=True)
    received_count = fields.Integer(compute='_compute_totals')
    total_count = fields.Integer(compute='_compute_totals')
    net_weight = fields.Float('Net Weight', digits='Product Unit', compute='_compute_totals')
    received_weight = fields.Float('Received Weight', digits='Product Unit', compute='_compute_totals')
    sent_weight = fields.Float('Sent Weight', digits='Product Unit', compute='_compute_totals')
    progress_text = fields.Char('Progress', compute='_compute_totals')

    _name_company_uniq = models.Constraint('unique(name, company_id)', 'This shipping list number already exists.')

    # ------------------------------------------------------------------ the number: purchase no. + letter

    @api.model_create_multi
    def create(self, vals_list):
        auto = []
        records = self.browse()
        for vals in vals_list:
            made_here = not vals.get('name') or vals['name'] == '/'
            if made_here:
                vals = dict(vals, name='NEW-%s' % uuid.uuid4().hex[:10])
            record = super().create([vals])
            if made_here:
                auto.append(record)
            records |= record
        for record in auto:
            if record.goods_ids:
                record._mt_refresh_name()
            else:
                raise UserError(self.env._("Add the goods that were sent, or type the shipping list number."))
        return records

    def _mt_next_letter(self, order):
        """First letter of A, B, C... not yet used by another shipping list of this purchase order."""
        self.ensure_one()
        used = set(self.env['metal.packing.list.goods'].sudo().search([
            ('purchase_id', '=', order.id), ('packing_id', '!=', self.id), ('packing_id.active', '=', True),
        ]).mapped('letter'))
        index = 0
        while _letter(index) in used:
            index += 1
        return _letter(index)

    def _mt_refresh_name(self):
        """T038D, T038DT043A for goods of two orders (each order's own letter), then -7K when a quality is set."""
        for packing in self:
            if not packing.goods_ids:
                continue
            parts = []
            for order in packing.goods_ids.purchase_id.sorted('name'):
                rows = packing.goods_ids.filtered(lambda g: g.purchase_id == order)
                if not rows[:1].letter:
                    rows.write({'letter': packing._mt_next_letter(order)})
                parts.append('%s%s' % (order.name, rows[:1].letter))
            name = ''.join(parts)
            if name and (packing.quality or '').strip():
                name = '%s-%s' % (name, packing.quality.strip())
            if name and packing.name != name:
                packing.name = name

    def write(self, vals):
        result = super().write(vals)
        if 'quality' in vals:
            self._mt_refresh_name()
        return result

    def _mt_label_prefix(self, goods):
        """T038A: what every coil label of this order's goods in this list starts with."""
        return '%s%s' % (goods.purchase_id.name, goods.letter or '')

    # ------------------------------------------------------------------ computes

    @api.depends('goods_ids.purchase_id', 'line_ids.purchase_order_id')
    def _compute_purchase_ids(self):
        for packing in self:
            packing.purchase_ids = packing.goods_ids.purchase_id | packing.line_ids.purchase_order_id
            packing.pi_numbers = ', '.join(o for o in packing.purchase_ids.mapped('mt_pi_number') if o) or False

    @api.depends('goods_ids.purchase_id.currency_id')
    def _compute_currency_id(self):
        for packing in self:
            packing.currency_id = packing.goods_ids.purchase_id.currency_id[:1] or packing.company_id.currency_id

    @api.depends('bill_ids.state')
    def _compute_bill_id(self):
        for packing in self:
            packing.bill_id = packing.bill_ids.filtered(lambda b: b.state != 'cancel')[:1]

    @api.depends('goods_ids.sent_qty', 'goods_ids.purchase_line_id.price_unit', 'bill_ids.amount_total', 'bill_ids.state')
    def _compute_invoice_amount(self):
        for packing in self:
            if packing.bill_id:
                packing.invoice_amount = packing.bill_id.amount_total
            elif packing.goods_ids:
                packing.invoice_amount = sum(g.sent_qty * g.purchase_line_id.price_unit for g in packing.goods_ids)

    @api.depends('invoice_amount', 'bill_ids.state', 'bill_ids.amount_residual')
    def _mt_applied_payments(self):
        """{payment: [amount in bill currency, amount in company currency]} actually used on this list's bills.

        A payment can be larger than one bill (a TT advance against the PI pays several shipping lists): only the part
        reconciled with these bills counts here."""
        self.ensure_one()
        applied = {}
        bills = self.sudo().bill_ids.filtered(lambda b: b.state == 'posted')
        for line in bills.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable'):
            for partial in line.matched_debit_ids:  # the bill is a credit: payments are on the debit side
                payment = partial.debit_move_id.payment_id
                if not payment or payment.state in ('draft', 'canceled', 'rejected'):
                    continue
                row = applied.setdefault(payment, [0.0, 0.0])
                row[0] += partial.credit_amount_currency
                # in company currency at the payment's own rate (what it really cost), not the bill's
                rate = abs(payment.amount_company_currency_signed) / payment.amount if payment.amount else 0.0
                row[1] += partial.credit_amount_currency * rate
        return applied

    def _compute_payments(self):
        for packing in self:
            applied = packing._mt_applied_payments()
            payments = self.env['account.payment'].sudo().union(*applied) if applied else self.env['account.payment']
            packing.payment_ids = payments
            lc = payments.filtered(lambda p: p.mt_payment_kind == 'lc')
            tt = payments - lc  # anything not marked LC was paid directly
            fc = lambda recs: sum(applied[p][0] for p in recs)  # noqa: E731
            company_amount = lambda recs: sum(applied[p][1] for p in recs)  # noqa: E731
            packing.lc_paid_fc = fc(lc)
            packing.tt_paid_fc = fc(tt)
            packing.tt_paid_company = company_amount(tt)
            packing.tt_balance_fc = packing.invoice_amount - packing.lc_paid_fc
            packing.due_fc = packing.invoice_amount - packing.lc_paid_fc - packing.tt_paid_fc
            packing.paid_amount = company_amount(payments)
            paid_fc = packing.lc_paid_fc + packing.tt_paid_fc
            packing.blended_rate = packing.paid_amount / paid_fc if paid_fc else 0.0
            packing.lc_rate = company_amount(lc) / packing.lc_paid_fc if packing.lc_paid_fc else 0.0
            packing.tt_rate = company_amount(tt) / packing.tt_paid_fc if packing.tt_paid_fc else 0.0
            packing.rate_saving = (packing.lc_rate - packing.tt_rate) * packing.tt_paid_fc \
                if packing.lc_rate and packing.tt_rate else 0.0

    @api.depends('goods_ids.purchase_id.partner_id', 'lc_id.partner_id')
    def _compute_partner_id(self):
        for packing in self:
            packing.partner_id = packing.goods_ids.purchase_id.partner_id[:1] or packing.lc_id.partner_id

    @api.constrains('goods_ids')
    def _check_mt_one_supplier(self):
        for packing in self:
            if len(packing.goods_ids.purchase_id.partner_id) > 1:
                raise ValidationError(self.env._("One shipping list holds the goods of one supplier only."))
            if len(packing.goods_ids.purchase_id.currency_id) > 1:
                raise ValidationError(self.env._("One shipping list holds the goods of one currency only."))

    @api.constrains('lc_id', 'goods_ids')
    def _check_mt_lc_supplier(self):
        """The LC pays the supplier of the goods: a list under another beneficiary's LC is a mistake."""
        for packing in self:
            supplier = packing.goods_ids.purchase_id.partner_id.commercial_partner_id
            beneficiary = packing.lc_id.partner_id.commercial_partner_id
            if supplier and beneficiary and supplier != beneficiary:
                raise ValidationError(self.env._(
                    "Shipping list %(list)s is from %(supplier)s, but the beneficiary of %(lc)s is %(beneficiary)s. "
                    "Choose an LC opened for this supplier.", list=packing.name, supplier=supplier.display_name,
                    lc=packing.lc_id.display_name, beneficiary=beneficiary.display_name))

    @api.depends('line_ids.state', 'line_ids.net_weight', 'goods_ids.sent_qty')
    def _compute_state(self):
        """Received = every coil entered is received AND what was sent has been weighed (a short of 2% is allowed).

        A list that says Received while 200 of its 10,000 kg arrived would take the whole invoice into the cost
        of those few coils, so the rest keeps it Partly Received until it is weighed or the kg sent are corrected.
        """
        for packing in self:
            states = set(packing.line_ids.mapped('state'))
            sent = sum(packing.goods_ids.mapped('sent_qty'))
            weighed = sum(packing.line_ids.filtered(lambda l: l.state == 'received').mapped('net_weight'))
            complete = not sent or weighed >= sent * (1 - MT_SHORT_TOLERANCE)
            if states == {'received'} and complete:
                packing.state = 'done'
            elif 'received' in states:
                packing.state = 'partial'
            else:
                packing.state = 'draft'

    @api.depends('line_ids.state', 'line_ids.net_weight', 'goods_ids.sent_qty')
    def _compute_totals(self):
        for packing in self:
            received = packing.line_ids.filtered(lambda l: l.state == 'received')
            packing.total_count = len(packing.line_ids)
            packing.received_count = len(received)
            packing.net_weight = sum(packing.line_ids.mapped('net_weight'))
            packing.received_weight = sum(received.mapped('net_weight'))
            packing.sent_weight = sum(packing.goods_ids.mapped('sent_qty'))
            expected = packing.sent_weight or packing.net_weight
            packing.progress_text = self.env._(
                '%(count)s of %(total)s coils and crates received · %(weight)s of %(expected)s kg',
                count=packing.received_count, total=packing.total_count, weight=_kg(packing.received_weight),
                expected=_kg(expected))

    @api.onchange('lc_id')
    def _onchange_lc_id(self):
        if self.lc_id and not self.shipment_id and len(self.lc_id.shipment_ids) == 1:
            self.shipment_id = self.lc_id.shipment_ids

    # ------------------------------------------------------------------ labels

    @api.model
    def _mt_last_label_number(self, prefix, company):
        """The highest number already used after '<prefix>.' on coils and lots of this company."""
        like = '%s.' % prefix
        names = set(self.env['metal.packing.list.line'].sudo().with_context(active_test=False).search([
            ('label_no', '=like', like + '%'), ('company_id', '=', company.id)]).mapped('label_no'))
        names |= set(self.env['stock.lot'].sudo().search([
            ('name', '=like', like + '%'), ('company_id', 'in', (False, company.id))]).mapped('name'))
        top = 0
        for name in names:
            tail = name[len(like):]
            if tail.isdigit():
                top = max(top, int(tail))
        return top

    # ------------------------------------------------------------------ the vendor bill

    def action_create_bill(self):
        """The supplier's invoice as a vendor bill: the goods sent, at the order's prices. Not by what was received."""
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        self.ensure_one()
        if self.bill_id:
            raise UserError(self.env._("%(list)s already has the vendor bill %(bill)s.",
                                       list=self.name, bill=self.bill_id.display_name))
        if not self.goods_ids:
            raise UserError(self.env._("Add the goods that were sent first."))
        lines = []
        for goods in self.goods_ids.sorted('sequence'):
            pline = goods.purchase_line_id
            lines.append(Command.create({
                'product_id': goods.product_id.id, 'name': pline.name or goods.product_id.display_name,
                'quantity': goods.sent_qty, 'price_unit': pline.price_unit, 'purchase_line_id': pline.id,
                'product_uom_id': pline.product_uom_id.id, 'tax_ids': [Command.set(pline.tax_ids.ids)]}))
        bill = self.env['account.move'].with_company(self.company_id).create({
            'move_type': 'in_invoice', 'partner_id': self.partner_id.id, 'currency_id': self.currency_id.id,
            'invoice_date': self.invoice_date or fields.Date.context_today(self), 'ref': self.invoice_no or self.name,
            'company_id': self.company_id.id, 'mt_packing_id': self.id, 'invoice_line_ids': lines})
        self.message_post(body=self.env._("Vendor bill %s made from the goods sent.", bill.display_name))
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': bill.id,
                'view_mode': 'form', 'name': bill.display_name}

    # ------------------------------------------------------------------ what was really paid goes into the goods

    def _mt_receipt_value(self):
        """What Odoo valued this list's coils at when they were received, in company currency."""
        self.ensure_one()
        moves = self.line_ids.move_line_id.move_id
        # a validated landed cost (duty, clearing...) is already inside the move value in Odoo 19: not part of this
        landed = self.env['stock.valuation.adjustment.lines'].sudo().search([
            ('move_id', 'in', moves.ids), ('cost_id.state', '=', 'done')])
        return sum(moves.mapped('value')) - sum(landed.mapped('additional_landed_cost'))

    def _mt_payments_in_goods(self):
        """One list: what was paid becomes the cost of its received coils. Raises when something is missing."""
        self.ensure_one()
        packing = self
        if packing.cost_in_goods:
            raise UserError(self.env._("The payments of %s are already in the goods cost.", packing.name))
        if not packing.shipment_id or packing.state != 'done':
            raise UserError(self.env._("Validate the delivery of %s first: the goods must be received.", packing.name))
        if not packing.payment_ids:
            raise UserError(self.env._(
                "Register the LC payment and the TT payment on the vendor bill of %s first.", packing.name))
        if not packing.currency_id.is_zero(packing.due_fc):
            raise UserError(self.env._(
                "%(name)s is not fully paid yet: %(due)s %(currency)s still due. Enter the payments first.",
                name=packing.name, due=_fmt(packing.due_fc), currency=packing.currency_id.name))
        shared = packing.line_ids.product_id.filtered(lambda p: not p.lot_valuated)
        if shared:
            raise UserError(self.env._(
                "Tick \"Valuation by Lot/Serial\" on %(products)s first (Inventory tab of the product). "
                "With plain average cost, what was paid for this delivery would change the cost of all the stock "
                "of the product; by lot, only the coils of this delivery change.",
                products=', '.join(shared.mapped('display_name'))))
        difference = packing.paid_amount - packing._mt_receipt_value()
        company_currency = packing.company_currency_id
        packing.cost_in_goods = True
        if company_currency.is_zero(difference):
            packing.message_post(body=self.env._("The payments equal the value of the goods: nothing to add."))
            return
        line = self.env['metal.lc.cost.line'].create({
            'lc_id': packing.lc_id.id, 'shipment_id': packing.shipment_id.id,
            'cost_type_id': self.env.ref('dotbd_metal_trade.cost_type_goods_payment').id,
            'name': self.env._('Paid for %s', packing.name), 'partner_id': packing.partner_id.id,
            'reference': packing.invoice_no or packing.name, 'payment_mode': 'bank',
            'currency_id': company_currency.id, 'amount_fc': difference, 'rate': 1.0, 'capitalize': True,
        })
        line.action_confirm()
        landed = packing.shipment_id._mt_landed_cost(line)
        landed.button_validate()
        packing.cost_line_id = line
        packing.message_post(body=self.env._(
            "Paid %(paid)s (LC %(lc)s + TT %(tt)s), goods were valued at %(value)s: %(difference)s went into the "
            "cost of the received coils.",
            paid=_fmt(packing.paid_amount), lc=_fmt(packing.lc_paid_fc), tt=_fmt(packing.tt_paid_fc),
            value=_fmt(packing.paid_amount - difference), difference=_fmt(difference)))

    def _mt_try_auto_cost(self):
        """Fully paid and received: the cost goes into the coils by itself. Never stops a payment or a delivery."""
        for packing in self.sudo().filtered(lambda p: not p.cost_in_goods and p.bill_id and p.state == 'done'
                                            and p.payment_ids):
            if not packing.currency_id.is_zero(packing.due_fc):
                continue
            try:
                with self.env.cr.savepoint():
                    packing._mt_payments_in_goods()
            except UserError as error:
                warned = self.env.cr.precommit.data.setdefault('mt_auto_cost_warned', set())
                if packing.id not in warned:
                    warned.add(packing.id)
                    packing.message_post(body=self.env._(
                        "The payments could not go into the goods cost by themselves: %s", error.args[0]))

    def action_put_payments_in_goods(self):
        """The same by hand: after fixing what stopped it (the valuation by lot of a product, for instance)."""
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        for packing in self:
            packing._mt_payments_in_goods()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Payments in the goods cost'),
                       'message': ', '.join(self.mapped('name')),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    # ------------------------------------------------------------------ validate the delivery

    def _mt_put_goods_under_lc(self):
        """The goods of every order of this list go under the LC; an order stays under one LC."""
        self.ensure_one()
        for order in self.line_ids.purchase_order_id:
            if not order.mt_lc_id:  # the first LC of the order; a later shipment may come under a new one
                order.mt_lc_id = self.lc_id
        if not self.shipment_id:
            self.shipment_id = self.env['metal.lc.shipment'].create({'lc_id': self.lc_id.id})
        self.shipment_id._mt_sync_lines_from_packing_lists()

    def action_validate_delivery(self):
        """The goods are at the port: they go under the LC and every coil and crate is received with its label."""
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        for packing in self:
            if not packing.lc_id:
                raise UserError(self.env._(
                    "Choose the Letter of Credit of shipping list %s first: the goods go under it when they reach "
                    "the port.", packing.name))
            rows = packing.line_ids.filtered(lambda l: l.state == 'pending')
            if not rows:
                raise UserError(self.env._(
                    "Enter the coils and crates of %s (label, N.W and G.W) before validating.", packing.name))
            for row in rows:
                if not row.purchase_line_id:
                    raise UserError(self.env._("Choose the goods of coil No. %s.", row.sequence))
                if row.net_weight <= 0:
                    raise UserError(self.env._("Type the N.W of coil %s.", row.label_no or row.sequence))
            packing._mt_put_goods_under_lc()
            rows.action_receive()
            if packing.lc_id.state == 'open':  # its first goods are in: the LC is no longer only opened
                packing.lc_id.action_shipped()
            packing.shipment_id._mt_follow_packing_lists()
            packing._mt_try_auto_cost()  # the bill may be paid already
            packing.shipment_id._mt_try_auto_landed()  # charges billed before the goods came
            packing.message_post(body=self.env._(
                "Delivery validated under %(lc)s: %(count)s coils and crates, %(weight)s kg.",
                lc=packing.lc_id.display_name, count=len(rows), weight=_fmt(sum(rows.mapped('net_weight')))))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Delivery validated'),
                       'message': ', '.join(self.mapped('name')),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }


class MetalPackingListGoods(models.Model):
    """What the supplier made ready for this shipment: a purchase line and the kg that go."""
    _name = 'metal.packing.list.goods'
    _description = 'Shipping List Goods'
    _order = 'packing_id, sequence, id'
    _check_company_auto = True

    packing_id = fields.Many2one('metal.packing.list', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='packing_id.company_id', store=True)
    sequence = fields.Integer(default=10)
    purchase_line_id = fields.Many2one(
        'purchase.order.line', 'Order Line', required=True, ondelete='restrict', check_company=True,
        domain="[('order_id.state', 'in', ('purchase', 'done')), ('product_id', '!=', False)]")
    purchase_id = fields.Many2one(related='purchase_line_id.order_id', store=True, index=True,
                                  string='Purchase Order')
    product_id = fields.Many2one(related='purchase_line_id.product_id', store=True, string='Product')
    ordered_qty = fields.Float(related='purchase_line_id.product_qty', string='Ordered (kg)')
    sent_qty = fields.Float('Sent (kg)', digits='Product Unit', required=True,
                            help="The part of the order the supplier made ready and sends in this shipment.")
    entered_qty = fields.Float('Weighed (kg)', digits='Product Unit', compute='_compute_entered_qty',
                               help="Total N.W of the coils and crates entered for these goods.")
    letter = fields.Char(readonly=True, copy=False, help="The shipment letter of this order: A, B, C...")

    _line_uniq = models.Constraint('unique(packing_id, purchase_line_id)',
                                   'The same order line is already on this shipping list.')
    _rec_names_search = ['purchase_id.name', 'product_id.name', 'product_id.default_code']

    @api.depends('purchase_id.name', 'product_id.display_name')
    def _compute_display_name(self):
        for goods in self:
            goods.display_name = '%s · %s' % (goods.purchase_id.name or '', goods.product_id.display_name or '')

    @api.depends('packing_id.line_ids.net_weight', 'packing_id.line_ids.purchase_line_id')
    def _compute_entered_qty(self):
        for goods in self:
            goods.entered_qty = sum(row.net_weight for row in goods.packing_id.line_ids
                                    if row.purchase_line_id == goods.purchase_line_id)

    @api.constrains('sent_qty')
    def _check_mt_sent_qty(self):
        for goods in self:
            if goods.sent_qty <= 0:
                raise ValidationError(self.env._("The quantity sent must be above zero."))

    @api.model_create_multi
    def create(self, vals_list):
        goods = super().create(vals_list)
        goods.packing_id._mt_refresh_name()
        return goods

    def unlink(self):
        packings = self.packing_id
        result = super().unlink()
        packings.exists()._mt_refresh_name()
        return result


class MetalPackingListLine(models.Model):
    """One coil or crate of the shipping list, exactly the columns the supplier sends."""
    _name = 'metal.packing.list.line'
    _description = 'Shipping List Coil or Crate'
    _order = 'packing_id, sequence, id'
    _check_company_auto = True

    packing_id = fields.Many2one('metal.packing.list', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='packing_id.company_id', store=True)
    lc_id = fields.Many2one(related='packing_id.lc_id', store=True)
    sequence = fields.Integer('Order', default=10)
    number = fields.Integer('No.', compute='_compute_number')
    goods_id = fields.Many2one('metal.packing.list.goods', 'Goods', ondelete='restrict',
                               domain="[('packing_id', '=', packing_id)]",
                               help="Which order line this coil or crate belongs to.")
    product_id = fields.Many2one('product.product', 'Product', check_company=True,
                                 domain="[('is_storable', '=', True)]",
                                 help="Search by name or short code.")
    product_code = fields.Char(related='product_id.default_code', string='Short Code')
    purchase_line_id = fields.Many2one(
        'purchase.order.line', 'Purchase Line', check_company=True,
        domain="[('product_id', '=', product_id), ('order_id.state', 'in', ('purchase', 'done'))]")
    purchase_order_id = fields.Many2one(related='purchase_line_id.order_id', store=True, string='Purchase Order')
    surface = fields.Char('Surface')
    size = fields.Char('Size', help="As printed on the list, e.g. 3.30*1245*COIL.")
    thickness_width = fields.Char('T×W')
    approx_kg = fields.Float('≈ kg', digits='Product Unit')
    net_weight = fields.Float('N.W (kg)', digits='Product Unit', required=True)
    gross_weight = fields.Float('G.W (kg)', digits='Product Unit')
    bl_net_weight = fields.Float('B/L N.W', digits='Product Unit')
    bl_gross_weight = fields.Float('B/L G.W', digits='Product Unit')
    container = fields.Char('Container')
    label_no = fields.Char('Label No.', help="The label stuck on the coil; it becomes the coil's own lot. "
                                              "Made for you from the shipping list number: T038A.01, T038A.02...")
    item_ref = fields.Char('Coil / Crate No.', compute='_compute_item_ref',
                           help="Coil 1, Coil 2... or Crate 1, Crate 2...: numbered per product on the list.")
    pieces = fields.Integer('Pieces', compute='_compute_item_ref', help="Pieces in this crate.")
    bl_number = fields.Char('B/L No.')
    state = fields.Selection([('pending', 'To Receive'), ('received', 'Received')], default='pending', required=True)
    move_line_id = fields.Many2one('stock.move.line', 'Receipt Line', readonly=True, copy=False)
    lot_id = fields.Many2one('stock.lot', 'Coil Lot', readonly=True, copy=False)

    @api.depends('sequence', 'packing_id.line_ids')
    def _compute_number(self):
        for line in self:
            ordered = line.packing_id.line_ids.sorted(lambda l: (l.sequence, l.id if isinstance(l.id, int) else 0))
            line.number = (list(ordered).index(line) + 1) if line in ordered else len(ordered) + 1

    def _mt_form(self):
        """The form of this coil: the one chosen on its purchase line, else the product's single-item form."""
        self.ensure_one()
        template = self.product_id.product_tmpl_id
        form = template._mt_form(self.purchase_line_id.mt_count_uom_id) if self.purchase_line_id else template.mt_form_ids[:0]
        return form or template.mt_form_ids.filtered(
            lambda f: f.mt_track_single or f.count_uom_id in f._mt_single_item_uoms())[:1]

    @api.depends('product_id', 'sequence', 'packing_id', 'purchase_line_id.mt_count_uom_id',
                 'packing_id.line_ids.product_id', 'packing_id.line_ids.sequence')
    def _compute_item_ref(self):
        crate = self.env.ref('dotbd_metal_trade.uom_crate', raise_if_not_found=False)
        for line in self:
            form = line._mt_form() if line.product_id else False
            ordered = line.purchase_line_id.mt_count_uom_id  # the order says coil or crate
            is_crate = bool(crate) and (ordered == crate or (not ordered and form and form.count_uom_id == crate))
            kind = self.env._('Crate') if is_crate else self.env._('Coil')
            line.pieces = (line.product_id.product_tmpl_id._mt_form(crate).piece_count or 12) if is_crate else 0
            siblings = (line.packing_id.line_ids).filtered(lambda l: l.product_id == line.product_id)
            ordered = siblings.sorted(lambda l: (l.sequence, l.id if isinstance(l.id, int) else (l._origin.id or 0)))
            position = (list(ordered).index(line) + 1) if line in ordered else len(ordered) + 1
            line.item_ref = '%s %s' % (kind, position) if line.product_id else False

    @api.constrains('label_no')
    def _check_mt_label_unique(self):
        for line in self.filtered('label_no'):
            twin = self.search([('id', '!=', line.id), ('label_no', '=', line.label_no),
                                ('company_id', '=', line.company_id.id)], limit=1)
            if twin:
                raise ValidationError(self.env._(
                    "Label %(label)s is already on shipping list %(packing)s. A coil label can be used only once.",
                    label=line.label_no, packing=twin.packing_id.name))

    @api.constrains('goods_id', 'purchase_line_id')
    def _check_mt_goods_line(self):
        for line in self.filtered('goods_id'):
            if line.purchase_line_id != line.goods_id.purchase_line_id:
                raise ValidationError(self.env._(
                    "Coil %s does not belong to the goods it is entered under.", line.label_no or line.sequence))

    def _mt_goods_values(self, goods):
        return {'product_id': goods.product_id.id, 'purchase_line_id': goods.purchase_line_id.id}

    @api.model_create_multi
    def create(self, vals_list):
        counters = {}
        vals_list = [dict(vals) for vals in vals_list]  # never change the caller's dictionaries
        for vals in vals_list:
            goods = self.env['metal.packing.list.goods'].browse(vals['goods_id']) if vals.get('goods_id') else False
            if not goods:
                continue
            for key, value in self._mt_goods_values(goods).items():
                vals.setdefault(key, value)
            if not vals.get('label_no'):
                packing = goods.packing_id
                prefix = packing._mt_label_prefix(goods)
                if prefix not in counters:
                    counters[prefix] = packing._mt_last_label_number(prefix, goods.company_id)
                counters[prefix] += 1
                vals['label_no'] = '%s.%02d' % (prefix, counters[prefix])
        return super().create(vals_list)

    @api.onchange('goods_id')
    def _onchange_goods_id(self):
        goods = self.goods_id
        if not goods:
            return
        self.product_id = goods.product_id
        self.purchase_line_id = goods.purchase_line_id
        if not self.label_no:
            packing = self.packing_id
            prefix = packing._mt_label_prefix(goods)
            like = '%s.' % prefix
            top = self.env['metal.packing.list']._mt_last_label_number(prefix, goods.company_id or self.env.company)
            for other in packing.line_ids:
                tail = (other.label_no or '')[len(like):] if (other.label_no or '').startswith(like) else ''
                if tail.isdigit():
                    top = max(top, int(tail))
            self.label_no = '%s.%02d' % (prefix, top + 1)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and not self.goods_id:
            goods = self.packing_id.goods_ids.filtered(lambda g: g.product_id == self.product_id)
            if len(goods) == 1:
                self.goods_id = goods
                self._onchange_goods_id()
                return
            if self.packing_id.lc_id:
                self.purchase_line_id = self.env['purchase.order.line'].search([
                    ('order_id.mt_lc_id', '=', self.packing_id.lc_id.id), ('product_id', '=', self.product_id.id),
                    ('order_id.state', 'in', ('purchase', 'done'))], limit=1)

    def _mt_receipt_move(self):
        """The still-open receipt move of this coil's purchase line."""
        self.ensure_one()
        return self.purchase_line_id.move_ids.filtered(
            lambda m: m.state not in ('done', 'cancel') and m.picking_id.picking_type_code == 'incoming')[:1]

    def action_receive(self):
        """Receive this one coil: its label becomes its lot, its net weight the received quantity."""
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        for line in self:
            if line.state == 'received':
                continue
            if not line.packing_id.lc_id:
                raise UserError(self.env._(
                    "Choose the Letter of Credit of shipping list %s first: the goods go under it when they reach "
                    "the port.", line.packing_id.name))
            order = line.purchase_line_id.order_id
            if order and not order.mt_lc_id:
                order.mt_lc_id = line.packing_id.lc_id
            if not line.product_id or not line.purchase_line_id:
                raise UserError(self.env._("Choose the product of coil No. %s first.", line.sequence))
            if not line.label_no:
                raise UserError(self.env._("Type the label number of coil No. %s.", line.sequence))
            move = line._mt_receipt_move()
            if not move:
                raise UserError(self.env._(
                    "No open receipt for %(product)s on %(order)s — it may be received already.",
                    product=line.product_id.display_name, order=line.purchase_order_id.name))
            # the label may already be a lot, or waiting on a receipt that is not validated yet
            # a coil label is unique for ever, across every product and every LC (client 2026-09-24)
            existing = self.env['stock.lot'].sudo().search([
                ('name', '=', line.label_no), ('company_id', 'in', (False, line.company_id.id))], limit=1)
            pending = self.env['stock.move.line'].sudo().search([
                ('lot_name', '=', line.label_no), ('state', 'not in', ('done', 'cancel')),
                ('mt_packing_line_id', '!=', line.id), ('move_id', '!=', move.id)], limit=1)
            if existing or pending:
                raise UserError(self.env._(
                    "Label %(label)s is already used by another coil (%(product)s). Every coil keeps its own label, "
                    "for ever.", label=line.label_no,
                    product=(existing.product_id or pending.product_id).display_name))
            # the receipt was prepared with one line for the whole quantity; the first coil replaces it
            placeholders = move.move_line_ids.filtered(lambda ml: not ml.mt_packing_line_id and ml.state != 'done')
            placeholders.unlink()
            picking = move.picking_id
            # what the order said: a coil or a crate
            form_uom = line.purchase_line_id.mt_count_uom_id or line.product_id.product_tmpl_id.mt_form_ids.filtered(
                'mt_track_single')[:1].count_uom_id or line.product_id.product_tmpl_id.mt_form_ids[:1].count_uom_id
            move_line = self.env['stock.move.line'].create({
                'move_id': move.id, 'picking_id': picking.id, 'product_id': line.product_id.id,
                'product_uom_id': move.product_uom.id, 'quantity': line.net_weight,
                'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id,
                'lot_name': line.label_no, 'mt_count_qty': 1, 'mt_count_uom_id': form_uom.id,
                'mt_packing_line_id': line.id, 'picked': True,
            })
            if line.packing_id.shipment_id and not picking.mt_shipment_id:
                picking.mt_shipment_id = line.packing_id.shipment_id
            line.write({'state': 'received', 'move_line_id': move_line.id,
                        'bl_number': line.bl_number or line.packing_id.bl_number})
            picking.message_post(body=self.env._(
                'Coil %(label)s received from packing list %(packing)s: %(weight)s %(unit)s (B/L %(bl)s).',
                label=line.label_no, packing=line.packing_id.name, weight=_fmt(line.net_weight),
                unit=line.product_id.uom_id.name, bl=line.bl_number or '-'))
            line._mt_validate_when_complete(picking)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Coil received'),
                       'message': ', '.join(self.mapped('label_no')),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def _mt_validate_when_complete(self, picking):
        """Every coil of the purchase order is in: validate the receipt."""
        coils = self.search([('purchase_order_id', '=', self.purchase_order_id.id),
                             ('packing_id', '=', self.packing_id.id)])
        if coils.filtered(lambda l: l.state != 'received'):
            return
        result = picking.with_context(skip_backorder=True, mt_lot_asked=True, skip_sms=True).button_validate()
        if isinstance(result, dict) and result.get('res_model') == 'stock.backorder.confirmation':
            self.env['stock.backorder.confirmation'].with_context(result['context']).create({}).process()
        picking.message_post(body=self.env._('Every coil of %s is received: receipt validated.',
                                             self.purchase_order_id.name))
        for line in coils:
            line.lot_id = line.move_line_id.lot_id
            if line.lot_id and line.packing_id.shipment_id and not line.lot_id.mt_shipment_id:
                line.lot_id.mt_shipment_id = line.packing_id.shipment_id
            if line.lot_id and not line.lot_id.mt_packing_id:
                line.lot_id.mt_packing_id = line.packing_id
            if line.lot_id and line.purchase_order_id and not line.lot_id.mt_purchase_id:
                line.lot_id.mt_purchase_id = line.purchase_order_id


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    mt_packing_line_id = fields.Many2one('metal.packing.list.line', 'Packing List Coil', index='btree_not_null',
                                         copy=False)
