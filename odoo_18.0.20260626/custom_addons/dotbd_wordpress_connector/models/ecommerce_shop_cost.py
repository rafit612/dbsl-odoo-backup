# -*- coding: utf-8 -*-
"""Net profit by shop: the shop's costs, not only its revenue.

The shop's analytic account (``analytic_account_id``) already carries every
order and invoice line: the revenue. This adds the rest:

* **Cost of goods** — each shop order line keeps the product's cost when the
  order comes in (``ecommerce_unit_cost``, like Sale Margin's cost): what
  was invoiced × that cost. It does not depend on the inventory valuation
  (periodic valuation posts no cost of goods at all, and perpetual posts it
  only once delivered); the accounting cost-of-goods lines are left out of
  the report so nothing is counted twice.
* **Costs per order** — rules on the shop: a payment gateway fee, the
  courier, packaging, … as a % of the order total or of the shipping
  charged, plus a fixed amount per order, or the actual amount the shop
  stored on the order (e.g. the Stripe fee in ``_stripe_fee``). Once a shop
  order is confirmed and paid (or on its way, for cash on delivery), they
  are posted as one journal entry, on the shop's analytic account. A
  cancelled order's entry is reversed.
* **Shop expenses** — advertising, subscriptions, … : Add Shop Expense opens
  a vendor bill already on the shop's analytic account.
* **Net Profit by Shop** — revenue (posted invoices, without taxes), cost of
  goods, and every other cost by shop and month.
"""
import json

from odoo import _, api, fields, models
from odoo.tools.sql import drop_view_if_exists
from odoo.exceptions import UserError
from odoo.tools import float_is_zero


# Shop statuses after which the order's costs are real: paid, or (cash on
# delivery) accepted and on its way.
COST_STATUSES = {'processing', 'completed'}


class EcommerceCostRule(models.Model):
    _name = 'dotbd.ecommerce.cost.rule'
    _description = 'E-commerce Shop Cost per Order'
    _order = 'backend_id, sequence, id'

    backend_id = fields.Many2one('dotbd.ecommerce.backend', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    name = fields.Char(required=True, help="Label on the journal item, e.g. Stripe fee, Courier.")
    cost_type = fields.Selection([
        ('gateway', 'Payment gateway fee'),
        ('shipping', 'Shipping / courier'),
        ('packaging', 'Packaging'),
        ('other', 'Other'),
    ], required=True, default='gateway')
    woo_gateway_id = fields.Char(
        string='Only for Gateway',
        help="WooCommerce payment method id (e.g. stripe, ppcp-gateway). Empty: every order.")
    base = fields.Selection([
        ('total', 'Order total'),
        ('shipping', 'Shipping charged'),
    ], string='Percentage Of', default='total', required=True)
    percent = fields.Float(string='%', digits=(16, 3))
    fixed_amount = fields.Float(string='Fixed per Order', digits='Account')
    meta_key = fields.Char(
        string='Actual Amount from Shop',
        help="Order meta key holding the real amount the shop was charged, e.g. "
             "_stripe_fee (Stripe) or _ppcp_paypal_fees (PayPal Payments). When "
             "the order has it, it is used instead of the % and fixed amount.")
    account_id = fields.Many2one(
        'account.account', string='Expense Account', required=True,
        domain="[('account_type', 'in', ('expense', 'expense_other', 'expense_direct_cost'))]",
        check_company=True)
    counterpart_account_id = fields.Many2one(
        'account.account', string='Paid From',
        check_company=True,
        help="The other side of the entry: the account the cost is paid or owed "
             "from — e.g. the gateway's bank account (the gateway keeps its fee), "
             "or the courier's payable / accrued account. Empty for a gateway "
             "fee: the mapped gateway journal's account.")

    @api.model
    def _meta_amount(self, value):
        """Shop meta → a number: a plain amount, or PayPal Payments' array
        ``{"paypal_fee": {"value": "1.23"}, ...}``."""
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                pass
        if isinstance(value, dict):
            for key in ('paypal_fee', 'fee', 'value'):
                if key in value:
                    return self._meta_amount(value[key])
            return None
        try:
            return abs(float(value))
        except (TypeError, ValueError):
            return None

    def _amount(self, backend, remote):
        """This rule's cost for one shop order, in the order's currency."""
        self.ensure_one()
        if self.woo_gateway_id and self.woo_gateway_id != (remote.get('payment_method') or ''):
            return 0.0
        if self.meta_key:
            for meta in remote.get('meta_data') or []:
                if meta.get('key') == self.meta_key:
                    actual = self._meta_amount(meta.get('value'))
                    if actual is not None:
                        return actual
        if self.base == 'shipping':
            base = sum(backend._to_float(s.get('total')) for s in remote.get('shipping_lines') or [])
        else:
            base = backend._to_float(remote.get('total'))
        return base * self.percent / 100.0 + self.fixed_amount


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    cost_rule_ids = fields.One2many('dotbd.ecommerce.cost.rule', 'backend_id', string='Costs per Order')
    cost_journal_id = fields.Many2one(
        'account.journal', string='Costs Journal', check_company=True,
        domain="[('type', '=', 'general')]",
        help="Where the costs of each shop order are posted. Empty: the "
             "company's first miscellaneous journal.")

    # ----------------------------------------------------- costs per order --
    def _woo_import_order_record(self, remote):
        outcome = super()._woo_import_order_record(remote)
        if self.platform == 'woocommerce' and outcome in ('created', 'updated') and self.cost_rule_ids:
            order = self.env['dotbd.ecommerce.binding'].find_odoo_record(self, 'sale.order', remote['id'])
            if order:
                self._woo_post_order_costs(order, remote)
        return outcome

    def _woo_cost_journal(self):
        return self.cost_journal_id or self.env['account.journal'].search([
            ('type', '=', 'general'), ('company_id', '=', self.company_id.id)], limit=1)

    def _woo_post_order_costs(self, order, remote):
        """Once per order: the costs of a confirmed, paid (or COD on its way)
        order, as one posted entry on the shop's analytic account."""
        if order.ecommerce_cost_move_id or order.state != 'sale' \
                or (remote.get('status') or '') not in COST_STATUSES:
            return False
        journal = self._woo_cost_journal()
        if not journal:
            return False
        currency = order.currency_id
        company = order.company_id
        date = (order.date_order or fields.Datetime.now()).date()
        analytic = {str(self.analytic_account_id.id): 100} if self.analytic_account_id else False
        lines, skipped = [], []
        for rule in self.cost_rule_ids:
            amount = currency.round(rule._amount(self, remote))
            if float_is_zero(amount, precision_rounding=currency.rounding):
                continue
            counterpart = rule.counterpart_account_id or (
                rule.cost_type == 'gateway' and self._woo_payment_map(remote).journal_id.default_account_id)
            if not counterpart:
                skipped.append(rule.name)
                continue
            balance = currency._convert(amount, company.currency_id, company, date)
            label = '%s — %s' % (rule.name, order.name)
            lines += [
                fields.Command.create({
                    'name': label, 'account_id': rule.account_id.id, 'currency_id': currency.id,
                    'amount_currency': amount, 'balance': balance, 'analytic_distribution': analytic,
                    'partner_id': order.partner_id.commercial_partner_id.id}),
                fields.Command.create({
                    'name': label, 'account_id': counterpart.id, 'currency_id': currency.id,
                    'amount_currency': -amount, 'balance': -balance}),
            ]
        if skipped:
            order.message_post(body=_('Shop cost not posted, no "Paid From" account: %s.', ', '.join(skipped)))
        if not lines:
            return False
        move = self.env['account.move'].sudo().create({
            'move_type': 'entry', 'journal_id': journal.id, 'date': date, 'currency_id': currency.id,
            'ref': _('Shop costs %(order)s (%(shop)s)', order=order.name, shop=self.name),
            'line_ids': lines,
        })
        move.action_post()
        order.ecommerce_cost_move_id = move
        total = sum(move.line_ids.filtered(lambda l: l.amount_currency > 0).mapped('amount_currency'))
        order.message_post(body=_('Shop costs %(amount)s posted (%(move)s).',
                                  amount=currency.format(total), move=move.name))
        return move

    def _woo_product_order_line_values(self, line, product):
        values = super()._woo_product_order_line_values(line, product)
        if product:
            values['ecommerce_unit_cost'] = product.with_company(self.company_id).standard_price
        return values

    # ------------------------------------------------------ shop expenses --
    def action_add_shop_expense(self):
        """A vendor bill already on this shop's analytic account: advertising,
        a plugin subscription, … — counted in Net Profit by Shop once posted."""
        self.ensure_one()
        if not self.analytic_account_id:
            raise UserError(_('Set the Analytic Account of this shop first.'))
        return {
            'type': 'ir.actions.act_window', 'name': _('Shop Expense: %s', self.name),
            'res_model': 'account.move', 'view_mode': 'form', 'target': 'current',
            'context': {
                'default_move_type': 'in_invoice', 'default_company_id': self.company_id.id,
                'default_invoice_date': fields.Date.context_today(self),
                'default_ref': _('%s expense', self.name),
                'default_invoice_line_ids': [fields.Command.create({
                    'name': _('Advertising — %s', self.name), 'quantity': 1,
                    'analytic_distribution': {str(self.analytic_account_id.id): 100}})],
            },
        }

    def action_view_net_profit(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'dotbd_wordpress_connector.action_ecommerce_profit_report')
        action['domain'] = [('backend_id', '=', self.id)]
        action['display_name'] = _('Net Profit: %s', self.name)
        return action


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    ecommerce_cost_move_id = fields.Many2one('account.move', string='Shop Costs Entry', readonly=True, copy=False)

    def _action_cancel(self):
        result = super()._action_cancel()
        for order in self.filtered(lambda o: o.ecommerce_cost_move_id.state == 'posted'):
            move = order.ecommerce_cost_move_id
            if not move.reversal_move_ids:
                move.sudo()._reverse_moves([{'ref': _('Cancelled: %s', move.ref)}], cancel=True)
        return result


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    ecommerce_unit_cost = fields.Float(
        string='Shop Unit Cost', digits='Product Price', readonly=True, copy=False,
        help="The product's cost when the shop order came in, in the company "
             "currency: the cost of goods in Net Profit by Shop.")


class EcommerceProfitReport(models.Model):
    """Net profit by shop, revenue positive and costs negative, so the total
    is the shop's net profit:

    * posted journal items on the shop's analytic account (its share of
      them): income accounts are revenue, expense accounts are costs; tax
      lines and the invoices' own cost-of-goods lines (perpetual valuation)
      are left out;
    * cost of goods: invoiced quantity × the line's ``ecommerce_unit_cost``,
      on the order date."""
    _name = 'dotbd.ecommerce.profit.report'
    _description = 'Net Profit by Shop'
    _auto = False
    _order = 'date desc'

    backend_id = fields.Many2one('dotbd.ecommerce.backend', string='Shop', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    date = fields.Date(readonly=True)
    move_id = fields.Many2one('account.move', string='Journal Entry', readonly=True)
    account_id = fields.Many2one('account.account', string='Account', readonly=True)
    partner_id = fields.Many2one('res.partner', readonly=True)
    category = fields.Selection([
        ('1_revenue', 'Revenue'),
        ('2_cogs', 'Cost of goods sold'),
        ('3_cost', 'Shop costs & expenses'),
    ], readonly=True)
    amount = fields.Monetary(string='Net Profit', readonly=True, currency_field='currency_id')
    revenue = fields.Monetary(readonly=True, currency_field='currency_id')
    cost = fields.Monetary(string='Costs', readonly=True, currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', readonly=True)

    def init(self):
        drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT row_number() OVER () AS id, x.*,
                       CASE WHEN x.amount > 0 THEN x.amount ELSE 0 END AS revenue,
                       CASE WHEN x.amount < 0 THEN -x.amount ELSE 0 END AS cost
                FROM (
                    SELECT b.id AS backend_id, s.company_id, s.date_order::date AS date, NULL::integer AS move_id,
                           NULL::integer AS account_id, s.partner_id, c.currency_id, '2_cogs' AS category,
                           -(l.qty_invoiced * l.ecommerce_unit_cost::numeric) AS amount
                    FROM sale_order_line l
                    JOIN sale_order s ON s.id = l.order_id
                    JOIN dotbd_ecommerce_backend b ON b.id = s.ecommerce_backend_id
                    JOIN res_company c ON c.id = s.company_id
                    WHERE s.state = 'sale' AND b.analytic_account_id IS NOT NULL
                      AND l.qty_invoiced != 0 AND COALESCE(l.ecommerce_unit_cost, 0) != 0
                    UNION ALL
                    SELECT b.id AS backend_id, aml.company_id, aml.date, aml.move_id, aml.account_id,
                           aml.partner_id, aml.company_currency_id AS currency_id,
                           CASE WHEN acc.account_type IN ('income', 'income_other') THEN '1_revenue'
                                WHEN acc.account_type = 'expense_direct_cost' THEN '2_cogs'
                                ELSE '3_cost' END AS category,
                           -aml.balance * d.value::numeric / 100.0 AS amount
                    FROM account_move_line aml
                    JOIN account_account acc ON acc.id = aml.account_id
                    CROSS JOIN LATERAL jsonb_each_text(aml.analytic_distribution) d
                    JOIN dotbd_ecommerce_backend b
                      ON b.analytic_account_id::text = ANY(string_to_array(d.key, ','))
                    WHERE aml.parent_state = 'posted'
                      AND aml.analytic_distribution IS NOT NULL
                      AND COALESCE(aml.display_type, '') NOT IN ('tax', 'cogs')
                      AND acc.account_type IN ('income', 'income_other', 'expense', 'expense_other',
                                               'expense_direct_cost', 'expense_depreciation')
                ) x
            )""" % self._table)
