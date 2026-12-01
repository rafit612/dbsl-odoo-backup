# -*- coding: utf-8 -*-
"""Tax mapping and the automatic invoice/payment workflow for WooCommerce
orders. See doc/features/04_orders.md §F-04.2 and 06_accounting.md.
"""
import logging

from odoo import _, fields, models
from odoo.exceptions import UserError

from odoo.addons.dotbd_wordpress_connector.models.ecommerce_backend import in_shop_company

_logger = logging.getLogger(__name__)

# WooCommerce order statuses that mean the shop itself considers the order
# paid — matches WOO_ORDER_STATE's own 'sale' mapping in the core module
# (ecommerce_backend.py), so a payment is only ever registered once the
# order is also the state the core module would confirm it to.
PAID_STATUSES = {'processing', 'completed'}


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    tax_map_ids = fields.One2many('dotbd.ecommerce.tax.map', 'backend_id', string='Tax Mapping')
    payment_map_ids = fields.One2many(
        'dotbd.ecommerce.payment.map', 'backend_id', string='Payment Method Mapping')
    refund_product_id = fields.Many2one(
        'product.product', string='Refund Product',
        default=lambda self: self.env.ref(
            'dotbd_wordpress_connector.product_ecommerce_refund', raise_if_not_found=False),
        help="Line on a partial (amount-only) refund credit note — see "
             "_woo_create_credit_note. A full refund mirrors the invoice's "
             "own lines instead and does not use this product.")

    # -------------------------------------------------------- tax mapping --
    # Every shop line gets its taxes written explicitly — mapped rates, or an
    # empty set. Leaving `tax_ids` out is NOT "no tax": sale.order.line and
    # account.move.line both recompute it from the product, and `account`
    # gives every new product the company's default sales tax
    # (account/models/product.py, taxes_id default). A tax-free WooCommerce
    # line would then be imported with that default tax on top.
    def _woo_product_order_line_values(self, line, product):
        values = super()._woo_product_order_line_values(line, product)
        values['tax_ids'] = [(6, 0, self._woo_tax_ids_for_line(line))]
        return values

    def _woo_shipping_order_line_values(self, shipping, amount):
        values = super()._woo_shipping_order_line_values(shipping, amount)
        values['tax_ids'] = [(6, 0, self._woo_tax_ids_for_line(shipping))]
        return values

    def _woo_fee_order_line_values(self, fee, amount):
        values = super()._woo_fee_order_line_values(fee, amount)
        values['tax_ids'] = [(6, 0, self._woo_tax_ids_for_line(fee))]
        return values

    def _woo_tax_ids_for_line(self, line):
        """Odoo tax ids for one WooCommerce line's `taxes` array.

        A rate with no mapping is left off the line (the line carries only
        the mapped taxes, or none) — the order still imports, and the core
        total-mismatch guard then flags it, the same way a missing
        shipping/fee product does. It does not fail the whole order: one
        unmapped rate among many orders in a bulk sync must not abort the
        batch.
        """
        rate_ids = [str(t.get('id')) for t in (line.get('taxes') or []) if t.get('id')]
        if not rate_ids:
            return []
        maps = self.env['dotbd.ecommerce.tax.map'].search([
            ('backend_id', '=', self.id),
            ('woo_rate_id', 'in', rate_ids),
            ('tax_id', '!=', False),
        ])
        return maps.tax_id.ids

    def _get_job_handlers(self):
        handlers = super()._get_job_handlers()
        if self.platform == 'woocommerce':
            handlers['credit_note'] = self._woo_export_credit_note
        return handlers

    def _woo_export_credit_note(self, move_id):
        """Queue handler for 'credit_note' lines (see account_move.py)."""
        move = self.env['account.move'].browse(int(move_id)).exists()
        if not move:
            return None
        return move._woo_export_refund_if_needed()

    # ------------------------------------------------------------- loaders --
    @in_shop_company
    def action_load_shop_taxes(self):
        """Read the shop's tax rates and map each one to an Odoo sales tax:
        an existing one with the same rate (and the same included/excluded
        price setting as the shop), or a new one in a tax group named after
        the WooCommerce tax class."""
        self.ensure_one()
        client = self._get_woo_client()
        rates = client.get_all('taxes')
        try:
            included = (client.get('settings/tax/woocommerce_prices_include_tax') or {}).get('value') == 'yes'
        except Exception:  # noqa: BLE001 - older shops: assume prices exclude tax
            included = False
        classes = {c.get('slug'): c.get('name') for c in client.get('taxes/classes') or []}
        Tax = self.env['account.tax'].with_company(self.company_id)
        TaxMap = self.env['dotbd.ecommerce.tax.map']
        mapped = created = 0
        for rate in rates:
            percent = self._to_float(rate.get('rate'))
            label = rate.get('name') or _('Tax')
            tax = Tax.search([
                ('type_tax_use', '=', 'sale'), ('amount_type', '=', 'percent'),
                ('amount', '=', percent), ('company_id', '=', self.company_id.id),
                ('price_include', '=', included)], limit=1)
            if not tax:
                group_name = 'WooCommerce: %s' % (classes.get(rate.get('class')) or rate.get('class') or 'Standard')
                group = self.env['account.tax.group'].with_company(self.company_id).search(
                    [('name', '=', group_name), ('company_id', '=', self.company_id.id)], limit=1) or \
                    self.env['account.tax.group'].with_company(self.company_id).create(
                        {'name': group_name, 'company_id': self.company_id.id})
                tax = Tax.create({
                    'name': '%s %s%%' % (label, ('%g' % percent)), 'amount': percent, 'amount_type': 'percent',
                    'type_tax_use': 'sale', 'company_id': self.company_id.id, 'tax_group_id': group.id,
                    'price_include_override': 'tax_included' if included else 'tax_excluded',
                })
                created += 1
            line = TaxMap.search([('backend_id', '=', self.id), ('woo_rate_id', '=', str(rate['id']))], limit=1)
            values = {'label': label, 'rate_percent': percent, 'tax_id': tax.id}
            if line:
                line.write(values)
            else:
                TaxMap.create(dict(values, backend_id=self.id, woo_rate_id=str(rate['id'])))
            mapped += 1
        return self._loader_notice(_('Shop taxes loaded'),
                                   _('%(n)s rate(s) mapped, %(c)s Odoo tax(es) created.', n=mapped, c=created))

    @in_shop_company
    def action_load_payment_gateways(self):
        """One mapping line per enabled shop gateway. Cash on delivery is
        set to confirm only; the others to confirm + invoice + payment, into
        the company's bank journal (change it per gateway if needed) — so a
        paid online order is invoiced and paid right after setup."""
        self.ensure_one()
        gateways = [g for g in self._get_woo_client().get('payment_gateways') or [] if g.get('enabled')]
        PM = self.env['dotbd.ecommerce.payment.map']
        bank = self.env['account.journal'].search(
            [('type', '=', 'bank'), ('company_id', '=', self.company_id.id)], limit=1)
        added = 0
        for gateway in gateways:
            if PM.search_count([('backend_id', '=', self.id), ('woo_gateway_id', '=', gateway['id'])], limit=1):
                continue
            PM.create({'backend_id': self.id, 'woo_gateway_id': gateway['id'],
                       'gateway_title': gateway.get('title') or gateway['id'],
                       'policy': 'confirm' if gateway['id'] == 'cod' else 'confirm_invoice_paid',
                       'journal_id': False if gateway['id'] == 'cod' else bank.id})
            added += 1
        return self._loader_notice(_('Payment gateways loaded'),
                                   _('%(n)s gateway(s) added (of %(t)s enabled on the shop).',
                                     n=added, t=len(gateways)))

    @staticmethod
    def _loader_notice(title, message):
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': title, 'message': message, 'type': 'success', 'sticky': False,
                           'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    # ------------------------------------------------------------ workflow --
    def _woo_import_order_record(self, remote):
        outcome = super()._woo_import_order_record(remote)
        if self.platform == 'woocommerce' and outcome in ('created', 'updated'):
            order = self.env['dotbd.ecommerce.binding'].find_odoo_record(
                self, 'sale.order', remote['id'])
            if order:
                self._woo_run_accounting_workflow(order, remote)
                self._woo_import_refunds(order, remote)
        return outcome

    def _woo_payment_map(self, remote):
        gateway = remote.get('payment_method') or ''
        return self.env['dotbd.ecommerce.payment.map'].search([
            ('backend_id', '=', self.id), ('woo_gateway_id', '=', gateway),
        ], limit=1)

    def _woo_run_accounting_workflow(self, order, remote):
        """Confirm → invoice → payment, only as far as the mapped gateway's
        policy allows, and only once the shop itself reports the order
        paid. Every step is idempotent — re-running it on an
        already-invoiced/already-paid order does nothing extra, so a
        webhook replay or the polling cron picking up the same order again
        is always safe.
        """
        if order.state != 'sale':
            return
        payment_map = self._woo_payment_map(remote)
        policy = payment_map.policy if payment_map else 'confirm_invoice_paid'
        if policy == 'confirm':
            return

        had_invoice = bool(order.invoice_ids.filtered(
            lambda m: m.move_type == 'out_invoice' and m.state == 'posted'))
        invoice = self._woo_ensure_invoice(order)
        if invoice and not had_invoice:
            self._woo_order_note(order, _('Invoice %(name)s posted in Odoo (%(amount)s).',
                                          name=invoice.name,
                                          amount=invoice.currency_id.format(invoice.amount_total)))
        if policy == 'confirm_invoice' or not invoice:
            return

        if (remote.get('status') or '') not in PAID_STATUSES:
            return
        if not payment_map or not payment_map.journal_id:
            _logger.info(
                'E-commerce backend %s: order %s is paid on the shop but no '
                'journal is mapped for gateway "%s" — no payment registered.',
                self.name, remote.get('id'), remote.get('payment_method'))
            return
        was_paid = invoice.payment_state in ('paid', 'in_payment')
        self._woo_ensure_payment(invoice, remote, payment_map)
        if not was_paid and invoice.payment_state in ('paid', 'in_payment'):
            self._woo_order_note(order, _('Payment registered in Odoo, journal %s.',
                                          payment_map.journal_id.name))

    def _woo_ensure_invoice(self, order):
        """The order's posted customer invoice, creating and posting one if
        there isn't one yet. Never creates a second invoice for an order
        that already has one, draft or posted."""
        existing = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        posted = existing.filtered(lambda m: m.state == 'posted')
        if posted:
            return posted[:1]
        draft = existing.filtered(lambda m: m.state == 'draft')
        if not draft:
            try:
                draft = order._create_invoices()
            except UserError as exc:
                _logger.warning(
                    'E-commerce backend %s: could not invoice order %s: %s',
                    self.name, order.name, exc)
                return self.env['account.move'].browse()
        try:
            draft.action_post()
        except UserError as exc:
            _logger.warning(
                'E-commerce backend %s: could not post the invoice for order '
                '%s: %s', self.name, order.name, exc)
            return self.env['account.move'].browse()
        return draft[:1]

    def _woo_ensure_payment(self, invoice, remote, payment_map):
        if invoice.payment_state in ('paid', 'in_payment', 'reversed'):
            return
        payment_date = self._parse_datetime(remote.get('date_paid_gmt'))
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({
            'journal_id': payment_map.journal_id.id,
            'payment_date': payment_date.date() if payment_date else fields.Date.context_today(self),
            'amount': self._to_float(remote.get('total')),
            'communication': remote.get('transaction_id') or remote.get('number') or invoice.name,
        })
        try:
            wizard._create_payments()
        except UserError as exc:
            _logger.warning(
                'E-commerce backend %s: could not register payment for order '
                '%s: %s', self.name, remote.get('id'), exc)

    # ------------------------------------------------------------- refunds --
    def _woo_import_refunds(self, order, remote):
        """WooCommerce refund(s) on this order → Odoo credit note(s).

        Only amount-only credit notes are built here: a "full" refund
        (amount ≈ the invoice total) mirrors the invoice's own lines via the
        standard reversal wizard; anything else — including a genuinely
        partial, specific-product refund — becomes a single line on
        `refund_product_id` for the refunded amount. Reconstructing exactly
        which original lines/quantities a partial refund covers is not
        built yet (WooCommerce's `orders/<id>/refunds/<refund_id>` endpoint
        carries that detail, this method does not fetch it) — deliberately
        deferred, same as image export and stock dirty-tracking were.

        Idempotent per refund id: an already-imported refund (bound to the
        credit note it created) is skipped, so a webhook replay or the
        polling cron re-reading the same order never double-refunds.
        """
        refunds = remote.get('refunds') or []
        if not refunds:
            return
        binding_model = self.env['dotbd.ecommerce.binding']
        invoice = order.invoice_ids.filtered(
            lambda m: m.move_type == 'out_invoice' and m.state == 'posted')[:1]
        payment_map = self._woo_payment_map(remote)
        for entry in refunds:
            refund_id = entry.get('id')
            if refund_id is None:
                continue
            if binding_model.find_odoo_record(self, 'account.move', refund_id):
                continue
            amount = abs(self._to_float(entry.get('total')))
            if not amount:
                continue
            if not invoice:
                # No posted invoice to refund against (e.g. a COD order
                # refunded before ever being invoiced) — track the amount,
                # skip the ids already seen so re-import can't double-count.
                seen = set(filter(None, (order.ecommerce_processed_refund_ids or '').split(',')))
                if str(refund_id) in seen:
                    continue
                seen.add(str(refund_id))
                order.write({
                    'ecommerce_processed_refund_ids': ','.join(seen),
                    'ecommerce_refunded_amount': order.ecommerce_refunded_amount + amount,
                })
                order.message_post(body=_(
                    'WooCommerce reports a refund of %(amount).2f for this order, '
                    'but it has no posted invoice to credit — recorded on the '
                    'order only.', amount=amount))
                continue
            credit_note = self._woo_create_credit_note(invoice, amount, entry.get('reason'), refund_id)
            if not credit_note:
                continue
            order.ecommerce_refunded_amount += amount
            if payment_map and payment_map.journal_id:
                self._woo_ensure_refund_payment(credit_note, payment_map)

    def _woo_create_credit_note(self, invoice, amount, reason, refund_id):
        """A posted credit note for `amount` against `invoice`, bound to
        `refund_id`. A "full" refund (amount within 10 rounding units of the
        invoice total) uses the standard reversal wizard, mirroring the
        invoice's own lines and taxes; anything else becomes one line on
        `refund_product_id`.

        The binding is created BEFORE `action_post()`, not after: posting
        runs `dotbd_wordpress_connector`'s own `account.move.action_post`
        override (see account_move.py), which exports an unbound out_refund
        move back to WooCommerce as if a user had created it in Odoo. A
        credit note created here IS the WooCommerce refund already, so it
        must already be bound by the time that hook checks — binding after
        posting would race it, and (worse) a second bind attempt for the
        same credit note would violate the binding's own uniqueness
        constraint the moment the export hook binds it first.
        """
        reversal = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({
            'move_ids': [(6, 0, invoice.ids)],
            'journal_id': invoice.journal_id.id,
            'reason': reason or _('WooCommerce refund'),
        })
        try:
            reversal.refund_moves()
        except UserError as exc:
            _logger.warning(
                'E-commerce backend %s: could not create a credit note for '
                'invoice %s: %s', self.name, invoice.name, exc)
            return self.env['account.move'].browse()
        credit_note = reversal.new_move_ids[:1]
        if not credit_note:
            return credit_note

        rounding = (invoice.currency_id.rounding or 0.01) * 10
        is_full_refund = abs(amount - invoice.amount_total) <= rounding
        if not is_full_refund:
            if not self.refund_product_id:
                _logger.warning(
                    'E-commerce backend %s: no refund product configured, '
                    'partial refund of %.2f for invoice %s recorded as a '
                    'full credit note instead.', self.name, amount, invoice.name)
            else:
                # sale.order.invoice_ids is computed from
                # order_line.invoice_lines (sale/models/sale_order.py,
                # _get_invoiced): it finds a credit note only through its
                # lines' own `sale_line_ids` back to the original order
                # line. Dropping that link (a plain new line has none) would
                # make this credit note invisible on the order's own invoice
                # list even though `reversed_entry_id` still points to the
                # right invoice — so it's carried over from the mirrored
                # lines onto the one replacement line.
                original_sale_lines = credit_note.invoice_line_ids.sale_line_ids
                credit_note.invoice_line_ids.unlink()
                credit_note.write({'invoice_line_ids': [(0, 0, {
                    'product_id': self.refund_product_id.id,
                    'name': reason or _('Refund'),
                    'quantity': 1.0,
                    'price_unit': amount,
                    # WooCommerce's refund total is the gross amount given
                    # back. Without an explicit empty tax set the line would
                    # take the refund product's default sales tax and credit
                    # amount + tax instead of the amount refunded.
                    'tax_ids': [(5, 0, 0)],
                    'sale_line_ids': [(6, 0, original_sale_lines.ids)],
                })]})

        self.env['dotbd.ecommerce.binding'].bind(
            self, credit_note, refund_id, external_ref=reason, direction='import')
        try:
            credit_note.action_post()
        except UserError as exc:
            _logger.warning(
                'E-commerce backend %s: could not post the credit note for '
                'invoice %s: %s', self.name, invoice.name, exc)
            return self.env['account.move'].browse()
        return credit_note

    def _woo_ensure_refund_payment(self, credit_note, payment_map):
        if credit_note.payment_state in ('paid', 'in_payment', 'reversed'):
            return
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=credit_note.ids,
        ).create({
            'journal_id': payment_map.journal_id.id,
            'payment_date': fields.Date.context_today(self),
            'amount': abs(credit_note.amount_total),
        })
        try:
            wizard._create_payments()
        except UserError as exc:
            _logger.warning(
                'E-commerce backend %s: could not register the outgoing '
                'refund payment for credit note %s: %s',
                self.name, credit_note.name, exc)
