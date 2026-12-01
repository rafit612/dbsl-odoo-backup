# -*- coding: utf-8 -*-
"""Accounting for Shopify orders.

* **Taxes** — every Shopify tax line (title + rate) is mapped to an Odoo tax:
  the mapping table, else an existing sales tax with the same rate (and the
  same "included in price" as the order), else — store option — a new tax in
  the store's tax group, on its tax account. Order lines carry the mapped
  taxes, so the Odoo total equals Shopify's.
* **Fiscal position** — none, Odoo's automatic one, or a fixed one, applied to
  the mapped taxes.
* **Workflow per payment gateway** — confirm only, + invoice, + invoice +
  payment (into the gateway's journal), once Shopify says the order is paid.
* **Refunds** — a Shopify refund becomes a posted credit note (lines refunded
  + refunded shipping, or one amount line), paid back from the gateway
  journal; a credit note made in Odoo for a Shopify order is sent to Shopify
  as a refund record (money only moves when the store says so).
* **Payouts** — Shopify Payments payouts become journal entries: gross to the
  payout journal, fees to the fee account, from the clearing account.
* **Profit** — every line of a Shopify order carries the store's analytic
  account; Net Profit by Store & Channel reports revenue and costs by store
  and by Shopify sales channel (web, pos, …).
"""
import hashlib
import json
import logging

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero

from odoo.addons.dotbd_shopify_connector.tools.shopify_api import ShopifyError

_logger = logging.getLogger(__name__)

PAID_STATUSES = {'PAID', 'PARTIALLY_PAID', 'PARTIALLY_REFUNDED', 'REFUNDED'}
# 2026-10: refundCreate needs an @idempotent key (checked live).
REFUND_CREATE = """mutation($input: RefundInput!, $key: String!) { refundCreate(input: $input) @idempotent(key: $key) {
  refund { id totalRefundedSet { shopMoney { amount } } } userErrors { field message } } }"""
# A money refund must point at the payment it returns (parentId), on that payment's gateway (checked live:
# "Transactions not on 'store-credit', 'exchange-credit', or 'cash' gateways require a parent_id").
ORDER_TRANSACTIONS = """query($id: ID!) { order(id: $id) { transactions { id kind status gateway
  amountSet { shopMoney { amount } } } } }"""
ORDER_REFUNDS = """query($id: ID!) { order(id: $id) { refunds { id note } } }"""
PAYOUTS_QUERY = """query($first: Int!, $after: String) { shopifyPaymentsAccount { payouts(first: $first, after: $after,
  sortKey: ISSUED_AT, reverse: true) { pageInfo { hasNextPage endCursor } nodes { id legacyResourceId issuedAt status
  net { amount currencyCode } summary { chargesGross { amount } chargesFee { amount } refundsFeeGross { amount }
  refundsFee { amount } adjustmentsGross { amount } adjustmentsFee { amount } } } } } }"""


class ShopifyTaxMap(models.Model):
    _name = 'dotbd.shopify.tax.map'
    _description = 'Shopify Tax Mapping'
    _order = 'store_id, title, rate'

    store_id = fields.Many2one('dotbd.shopify.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    title = fields.Char(required=True, help="Shopify tax line title, e.g. GST, VAT, CA State Tax.")
    rate = fields.Float(string='Rate (%)', digits=(16, 4), required=True)
    included = fields.Boolean(string='Included in Price')
    tax_id = fields.Many2one('account.tax', string='Odoo Tax', domain="[('type_tax_use', '=', 'sale')]",
                             check_company=True)

    _sql_constraints = [
        ('uniq', 'unique(store_id, title, rate, included)',
         'This Shopify tax is already mapped.'),
    ]


class ShopifyPaymentMap(models.Model):
    _name = 'dotbd.shopify.payment.map'
    _description = 'Shopify Payment Gateway Mapping'
    _order = 'store_id, gateway'

    store_id = fields.Many2one('dotbd.shopify.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    gateway = fields.Char(required=True, help="Shopify payment gateway name, e.g. shopify_payments, "
                                              "bogus, manual, Cash on Delivery (COD).")
    journal_id = fields.Many2one('account.journal', domain="[('type', 'in', ('bank', 'cash'))]", check_company=True,
                                 help="Where its payments land. Empty: no payment is registered.")
    policy = fields.Selection([('confirm', 'Confirm only'), ('invoice', 'Confirm + invoice'),
                               ('paid', 'Confirm + invoice + payment')], default='paid', required=True)

    _sql_constraints = [
        ('uniq', 'unique(store_id, gateway)',
         'This gateway is already mapped.'),
    ]


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    tax_map_ids = fields.One2many('dotbd.shopify.tax.map', 'store_id', string='Taxes')
    payment_map_ids = fields.One2many('dotbd.shopify.payment.map', 'store_id', string='Payment Gateways')
    create_missing_taxes = fields.Boolean(string='Create Missing Taxes', default=True,
                                          help="A Shopify tax with no Odoo tax of the same rate gets one.")
    tax_group_id = fields.Many2one('account.tax.group', string='Tax Group for New Taxes', check_company=True)
    tax_account_id = fields.Many2one('account.account', string='Tax Account for New Taxes', check_company=True,
                                     help="Empty: the company's default tax accounts.")
    fiscal_position_mode = fields.Selection([('none', 'Keep the Shopify taxes'), ('auto', "Odoo's automatic"),
                                             ('fixed', 'This fiscal position')], default='none', required=True,
                                            string='Fiscal Position')
    fiscal_position_id = fields.Many2one('account.fiscal.position', check_company=True)
    analytic_account_id = fields.Many2one('account.analytic.account', string='Analytic Account',
                                          help="On every line of this store's orders and invoices.")
    refund_product_id = fields.Many2one('product.product', string='Refund Product',
                                        default=lambda self: self.env.ref(
                                            'dotbd_shopify_connector.product_shopify_refund', raise_if_not_found=False))
    refund_money_on_shopify = fields.Boolean(
        string='Refund the Money on Shopify',
        help="A credit note made in Odoo refunds the customer through the original gateway. "
             "Off: Shopify only records the refund.")
    payout_journal_id = fields.Many2one('account.journal', string='Payout Bank Journal',
                                        domain="[('type', '=', 'bank')]", check_company=True)
    payout_clearing_account_id = fields.Many2one('account.account', string='Shopify Payments Clearing',
                                                 check_company=True,
                                                 help="Where Shopify Payments receipts wait until paid out.")
    payout_fee_account_id = fields.Many2one('account.account', string='Payment Fees Account', check_company=True)

    # -------------------------------------------------------------- taxes --
    def _shopify_tax(self, tax_line, included):
        """The Odoo tax for one Shopify tax line {title, ratePercentage}."""
        rate = round(float(tax_line.get('ratePercentage') or (tax_line.get('rate') or 0) * 100), 4)
        title = tax_line.get('title') or _('Tax')
        Map = self.env['dotbd.shopify.tax.map']
        mapping = Map.search([('store_id', '=', self.id), ('title', '=', title), ('rate', '=', rate),
                              ('included', '=', included)], limit=1)
        if mapping.tax_id:
            return mapping.tax_id
        Tax = self.env['account.tax']
        tax = Tax.search([('type_tax_use', '=', 'sale'), ('amount_type', '=', 'percent'), ('amount', '=', rate),
                          ('price_include', '=', included), ('company_id', '=', self.company_id.id)], limit=1)
        if not tax and self.create_missing_taxes:
            tax = Tax.create(self._new_tax_values(title, rate, included))
        if mapping:
            mapping.tax_id = tax
        else:
            Map.create({'store_id': self.id, 'title': title, 'rate': rate, 'included': included,
                        'tax_id': tax.id})
        return tax

    def _new_tax_values(self, title, rate, included):
        values = {'name': 'Shopify %s %s%%%s' % (title, ('%g' % rate), _(' incl.') if included else ''),
                  'amount': rate, 'amount_type': 'percent', 'type_tax_use': 'sale',
                  'company_id': self.company_id.id,
                  'price_include_override': 'tax_included' if included else 'tax_excluded'}
        if self.tax_group_id:
            values['tax_group_id'] = self.tax_group_id.id
        if self.tax_account_id:
            line = lambda kind: [Command.create({'repartition_type': 'base', 'document_type': kind}),  # noqa: E731
                                 Command.create({'repartition_type': 'tax', 'document_type': kind,
                                                 'account_id': self.tax_account_id.id})]
            values['invoice_repartition_line_ids'] = line('invoice')
            values['refund_repartition_line_ids'] = line('refund')
        return values

    def _line_values_hook(self, values, item):
        values = super()._line_values_hook(values, item)
        included = self.env.context.get('shopify_taxes_included', False)
        taxes = self.env['account.tax']
        for tax_line in item.get('taxLines') or []:
            if float(tax_line.get('rate') or 0) > 0:
                taxes |= self._shopify_tax(tax_line, included)
        values['tax_id'] = [Command.set(taxes.ids)]
        if self.analytic_account_id:
            values['analytic_distribution'] = {str(self.analytic_account_id.id): 100}
        return values

    def _order_values(self, node):
        values = super(ShopifyStore, self.with_context(shopify_taxes_included=bool(node.get('taxesIncluded'))))\
            ._order_values(node)
        if values and self.fiscal_position_mode == 'fixed' and self.fiscal_position_id:
            values['fiscal_position_id'] = self.fiscal_position_id.id
        return values

    def _order_created(self, order, node):
        super()._order_created(order, node)
        if self.fiscal_position_mode == 'none':
            return
        if self.fiscal_position_mode == 'auto':
            order._compute_fiscal_position_id()
        fpos = order.fiscal_position_id
        if fpos:
            for line in order.order_line.filtered('tax_id'):
                mapped = fpos.map_tax(line.tax_id)
                if mapped != line.tax_id:
                    line.tax_id = mapped

    # ----------------------------------------------------------- workflow --
    def _payment_map(self, node):
        gateway = (node.get('paymentGatewayNames') or [''])[0] or 'manual'
        Map = self.env['dotbd.shopify.payment.map']
        mapping = Map.search([('store_id', '=', self.id), ('gateway', '=', gateway)], limit=1)
        if not mapping:
            # A gateway seen for the first time: invoiced, no payment until a
            # journal is chosen for it.
            mapping = Map.create({'store_id': self.id, 'gateway': gateway, 'policy': 'invoice'})
        return mapping

    def _import_order_record(self, node):
        outcome = super()._import_order_record(node)
        if outcome in ('created', 'updated'):
            order = self.env['dotbd.shopify.binding'].find(self, 'sale.order', node['id'])
            if order and order.state == 'sale':
                self._run_accounting(order, node)
                self._import_refunds(order, node)
        return outcome

    def _run_accounting(self, order, node):
        mapping = self._payment_map(node)
        if mapping.policy == 'confirm':
            return
        invoice = self._ensure_invoice(order)
        if not invoice or mapping.policy != 'paid' or not mapping.journal_id:
            return
        if (node.get('displayFinancialStatus') or '') not in PAID_STATUSES:
            return
        received = self._money(node.get('totalReceivedSet'))
        if invoice.payment_state in ('paid', 'in_payment', 'reversed') or float_is_zero(
                received, precision_rounding=invoice.currency_id.rounding):
            return
        amount = min(received, invoice.amount_residual)
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create({
            'journal_id': mapping.journal_id.id, 'amount': amount,
            'payment_date': (self._parse_datetime(node.get('processedAt')) or fields.Datetime.now()).date(),
            'communication': '%s %s' % (node.get('name'), mapping.gateway)})._create_payments()
        order.message_post(body=_('Paid on Shopify: payment registered in %s.', mapping.journal_id.name))

    def _ensure_invoice(self, order):
        invoices = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.state != 'cancel')
        posted = invoices.filtered(lambda m: m.state == 'posted')
        if posted:
            return posted[:1]
        draft = invoices.filtered(lambda m: m.state == 'draft')
        try:
            draft = draft or order._create_invoices()
            draft.action_post()
        except UserError as exc:
            _logger.warning('Shopify %s: could not invoice %s: %s', self.name, order.name, exc)
            return self.env['account.move']
        order.message_post(body=_('Invoice %s posted.', draft[:1].name))
        return draft[:1]

    # ------------------------------------------------------------ refunds --
    def _import_refunds(self, order, node):
        Binding = self.env['dotbd.shopify.binding']
        invoice = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.state == 'posted')[:1]
        for refund in node.get('refunds') or []:
            if Binding.find(self, 'account.move', refund['id']) or not invoice:
                continue
            amount = self._money(refund.get('totalRefundedSet'))
            if float_is_zero(amount, precision_rounding=order.currency_id.rounding):
                continue
            credit = self._credit_note(invoice, order, refund, amount)
            Binding.bind(self, credit, refund['id'], ref=_('Refund %s', node.get('name')))
            credit.action_post()
            mapping = self._payment_map(node)
            if mapping.journal_id and credit.amount_residual:
                self.env['account.payment.register'].with_context(
                    active_model='account.move', active_ids=credit.ids).create({
                        'journal_id': mapping.journal_id.id, 'amount': credit.amount_residual})._create_payments()
            order.message_post(body=_('Refunded on Shopify: credit note %(name)s (%(amount)s).', name=credit.name,
                                      amount=order.currency_id.format(amount)))

    def _credit_note(self, invoice, order, refund, amount):
        """Lines refunded (with their taxes) + refunded shipping when they
        add up to the refund; else one line of the refunded amount."""
        lines = []
        for item in (refund.get('refundLineItems') or {}).get('nodes') or []:
            sale_line = order.order_line.filtered(lambda l: l.shopify_line_gid == item['lineItem']['id'])[:1]
            if sale_line:
                lines.append(Command.create({
                    'product_id': sale_line.product_id.id, 'name': sale_line.name, 'quantity': item['quantity'],
                    'price_unit': sale_line.price_unit, 'tax_ids': [Command.set(sale_line.tax_id.ids)],
                    'sale_line_ids': [Command.link(sale_line.id)],
                    'analytic_distribution': sale_line.analytic_distribution}))
        for ship in (refund.get('refundShippingLines') or {}).get('nodes') or []:
            ship_amount = self._money(ship.get('subtotalAmountSet'))
            if ship_amount and self.shipping_product_id:
                lines.append(Command.create({'product_id': self.shipping_product_id.id, 'name': _('Shipping refund'),
                                             'quantity': 1, 'price_unit': ship_amount, 'tax_ids': []}))
        values = {'move_type': 'out_refund', 'partner_id': invoice.partner_id.id, 'journal_id': invoice.journal_id.id,
                  'currency_id': invoice.currency_id.id, 'reversed_entry_id': invoice.id,
                  'invoice_origin': order.name, 'ref': refund.get('note') or _('Shopify refund'),
                  'invoice_line_ids': lines}
        credit = self.env['account.move'].create(values)
        if not lines or float_compare(credit.amount_total, amount, precision_rounding=credit.currency_id.rounding):
            credit.invoice_line_ids = [Command.clear(), Command.create({
                'product_id': self.refund_product_id.id, 'name': refund.get('note') or _('Shopify refund'),
                'quantity': 1, 'price_unit': amount, 'tax_ids': [],
                'analytic_distribution': {str(self.analytic_account_id.id): 100} if self.analytic_account_id else False})]
        return credit

    def _get_job_handlers(self):
        handlers = super()._get_job_handlers()
        handlers['refund_export'] = self._job_export_refund
        return handlers

    def _job_export_refund(self, move_id):
        """Odoo credit note → Shopify refund record (lines matched to the
        Shopify line items; the rest as an order-level amount)."""
        credit = self.env['account.move'].browse(int(move_id)).exists()
        Binding = self.env['dotbd.shopify.binding']
        order = credit.invoice_line_ids.sale_line_ids.order_id[:1] or self.env['sale.order'].search(
            [('name', '=', credit.invoice_origin), ('shopify_store_id', '=', self.id)], limit=1)
        order_binding = Binding.for_record(self, order) if order else None
        if not credit or not order_binding or Binding.for_record(self, credit):
            return None
        refund_lines = []
        for line in credit.invoice_line_ids.filtered(lambda l: l.sale_line_ids.shopify_line_gid):
            gid_ = line.sale_line_ids[:1].shopify_line_gid
            if '/LineItem/' in gid_:
                refund_lines.append({'lineItemId': gid_, 'quantity': int(line.quantity), 'restockType': 'NO_RESTOCK'})
        # The note starts with the credit note's number: that is how a refund already made is recognised.
        note = '%s: %s' % (credit.name, credit.ref) if credit.ref else credit.name
        client = self._client()
        done = [r for r in client.query(ORDER_REFUNDS, {'id': order_binding.shopify_gid})['order']['refunds']
                if (r.get('note') or '').split(':')[0] == credit.name]
        if done:
            Binding.bind(self, credit, done[0]['id'], ref=credit.name, direction='export')
            return done[0]
        refund_input = {'orderId': order_binding.shopify_gid, 'note': note, 'notify': False,
                        'refundLineItems': refund_lines}
        if self.refund_money_on_shopify:
            payments = [t for t in client.query(ORDER_TRANSACTIONS, {'id': order_binding.shopify_gid})['order']
                        ['transactions'] if t['kind'] in ('SALE', 'CAPTURE') and t['status'] == 'SUCCESS']
            if payments:
                paid = payments[-1]
                amount = min(credit.amount_total, self._to_float(paid['amountSet']['shopMoney']['amount']))
                refund_input['transactions'] = [{
                    'orderId': order_binding.shopify_gid, 'parentId': paid['id'], 'amount': '%.2f' % amount,
                    'kind': 'REFUND', 'gateway': paid['gateway']}]
            else:
                credit.message_post(body=_('The Shopify order has no captured payment: the refund is recorded on '
                                           'Shopify without returning money.'))
        # The key is the credit note and what is asked: the same request retried never refunds twice, while a
        # corrected one gets through (Shopify refuses to re-run a key whose first attempt failed).
        digest = hashlib.sha256(json.dumps(refund_input, sort_keys=True).encode()).hexdigest()[:12]
        try:
            result = client.mutate(REFUND_CREATE, {'input': refund_input, 'key': 'odoo-refund-%s-%s-%s' % (
                self.env.cr.dbname, credit.id, digest)}, 'refundCreate')
        except ShopifyError as error:
            if 'idempotency key failed' not in str(error):
                raise
            raise UserError(_('Shopify already refused this refund (often the payment gateway declined to return '
                              'the money: see the order\'s transactions on Shopify). Refund it on Shopify, or untick '
                              '"Refund the Money on Shopify" to record the refund only, then retry.')) from error
        Binding.bind(self, credit, result['refund']['id'], ref=credit.name, direction='export')
        credit.message_post(body=_('Sent to Shopify as a refund.'))
        return result

    # ------------------------------------------------------------ payouts --
    def action_import_payouts(self):
        self.ensure_one()
        log = self.with_company(self.company_id)._run('other', self._import_payouts)
        return self._log_notice(log, _('Payouts imported'))

    def _import_payouts(self, limit=50):
        if not (self.payout_journal_id and self.payout_clearing_account_id):
            raise UserError(_('Set the Payout Bank Journal and the Shopify Payments Clearing account first.'))
        client = self._client()
        if not client.query('{ shopifyPaymentsAccount { id } }').get('shopifyPaymentsAccount'):
            raise UserError(_('Store %s has no Shopify Payments account: payouts exist only with Shopify '
                              'Payments (not on development stores).', self.name))
        Binding = self.env['dotbd.shopify.binding']
        created = read = 0
        for payout in client.paginate(PAYOUTS_QUERY, ['shopifyPaymentsAccount', 'payouts'], limit=limit):
            read += 1
            if payout.get('status') != 'PAID' or Binding.find(self, 'account.move', payout['id']):
                continue
            move = self._payout_move(payout)
            Binding.bind(self, move, payout['id'], ref=_('Payout %s', payout.get('legacyResourceId')))
            created += 1
        return {'record_count': read, 'created_count': created}

    def _payout_move(self, payout):
        summary = payout.get('summary') or {}
        amt = lambda key: self._to_float((summary.get(key) or {}).get('amount'))  # noqa: E731
        fees = amt('chargesFee') + amt('refundsFee') + amt('adjustmentsFee')
        net = self._to_float(payout['net']['amount'])
        analytic = {str(self.analytic_account_id.id): 100} if self.analytic_account_id else False
        label = _('Shopify payout %s', payout.get('legacyResourceId'))
        lines = [Command.create({'name': label, 'account_id': self.payout_journal_id.default_account_id.id,
                                 'debit': net, 'credit': 0.0})]
        if fees:
            lines.append(Command.create({'name': _('Shopify Payments fees'), 'debit': fees, 'credit': 0.0,
                                         'account_id': (self.payout_fee_account_id
                                                        or self.payout_clearing_account_id).id,
                                         'analytic_distribution': analytic}))
        lines.append(Command.create({'name': label, 'account_id': self.payout_clearing_account_id.id,
                                     'debit': 0.0, 'credit': net + fees}))
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': self.payout_journal_id.id, 'ref': label,
            'date': (self._parse_datetime(payout.get('issuedAt')) or fields.Datetime.now()).date(),
            'line_ids': lines})
        move.action_post()
        return move

    def _auto_setup_steps(self):
        steps = super()._auto_setup_steps()
        return steps[:-1] + [(_('Payment gateways from recent orders'), self._load_gateways)] + steps[-1:]

    def _load_gateways(self):
        names = set()
        query = 'query { orders(first: 50, reverse: true) { nodes { paymentGatewayNames } } }'
        for node in self._client().query(query)['orders']['nodes']:
            names.update(node.get('paymentGatewayNames') or [])
        Map = self.env['dotbd.shopify.payment.map']
        bank = self.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', self.company_id.id)],
                                                  limit=1)
        created = 0
        for name in sorted(names):
            if not Map.search_count([('store_id', '=', self.id), ('gateway', '=', name)]):
                offline = 'cash on delivery' in name.lower() or name.lower() in ('manual', 'cod')
                Map.create({'store_id': self.id, 'gateway': name, 'policy': 'invoice' if offline else 'paid',
                            'journal_id': False if offline else bank.id})
                created += 1
        return {'created_count': created, 'message': _('%s gateways', len(self.payment_map_ids))}


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_post(self):
        result = super().action_post()
        Binding = self.env['dotbd.shopify.binding']
        for move in self.filtered(lambda m: m.move_type == 'out_refund'):
            if Binding.search_count([('model_name', '=', 'account.move'), ('res_id', '=', move.id)]):
                continue        # made from a Shopify refund: never sent back
            order = move.invoice_line_ids.sale_line_ids.order_id[:1] or move.reversed_entry_id.invoice_line_ids\
                .sale_line_ids.order_id[:1]
            if order.shopify_store_id:
                order.shopify_store_id._enqueue_outbound('refund_export', move.id, 'refunds/create')
        return result


class ShopifyQueueLine(models.Model):
    _inherit = 'dotbd.shopify.queue.line'

    resource = fields.Selection(selection_add=[('refund_export', 'Refund → Shopify')],
                                ondelete={'refund_export': 'cascade'})


class ShopifyProfitReport(models.Model):
    """Posted journal items on a store's analytic account, by kind and by the
    Shopify sales channel of the order they came from. Revenue positive,
    costs negative: the total is the net profit."""
    _name = 'dotbd.shopify.profit.report'
    _description = 'Shopify Net Profit by Store & Channel'
    _auto = False
    _order = 'date desc'

    store_id = fields.Many2one('dotbd.shopify.store', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    date = fields.Date(readonly=True)
    channel = fields.Char(string='Sales Channel', readonly=True)
    account_id = fields.Many2one('account.account', readonly=True)
    category = fields.Selection([('1_revenue', 'Revenue'), ('2_cogs', 'Cost of goods sold'), ('3_cost', 'Costs')],
                                readonly=True)
    amount = fields.Monetary(string='Net Profit', readonly=True, currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', readonly=True)

    @api.model
    def _table_query_sql(self):
        return """
            SELECT row_number() OVER () AS id, s.id AS store_id, aml.company_id, aml.date,
                   COALESCE(so.shopify_source, 'other') AS channel, aml.account_id,
                   aml.company_currency_id AS currency_id,
                   CASE WHEN acc.account_type IN ('income', 'income_other') THEN '1_revenue'
                        WHEN acc.account_type = 'expense_direct_cost' THEN '2_cogs' ELSE '3_cost' END AS category,
                   -aml.balance * d.value::numeric / 100.0 AS amount
            FROM account_move_line aml
            JOIN account_move am ON am.id = aml.move_id
            JOIN account_account acc ON acc.id = aml.account_id
            CROSS JOIN LATERAL jsonb_each_text(aml.analytic_distribution) d
            JOIN dotbd_shopify_store s ON s.analytic_account_id::text = ANY(string_to_array(d.key, ','))
            LEFT JOIN sale_order so ON so.name = am.invoice_origin AND so.shopify_store_id = s.id
            WHERE aml.parent_state = 'posted' AND aml.analytic_distribution IS NOT NULL
              AND COALESCE(aml.display_type, '') NOT IN ('tax', 'payment_term')
              AND acc.account_type IN ('income', 'income_other', 'expense', 'expense_other',
                                       'expense_direct_cost', 'expense_depreciation')
        """

    def init(self):
        from odoo.tools.sql import drop_view_if_exists
        drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute('CREATE OR REPLACE VIEW %s AS (%s)' % (self._table, self._table_query_sql()))
