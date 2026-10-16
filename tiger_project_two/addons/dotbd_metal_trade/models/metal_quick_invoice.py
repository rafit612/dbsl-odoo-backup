from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .metal_customer_price import can_see_cost
from .metal_payment_method import DETAIL_FIELDS, check_payment_details
from .product import _fmt


class MetalQuickInvoice(models.AbstractModel):
    """Data for the Quick Invoice screen: a seller finds the customer, sees what is due, invoices what was delivered
    and takes a payment shared over the open invoices (client 2026-10-12).

    Sellers rarely hold accounting rights, so the screen works with sudo behind its own feature right, always inside
    the current company, and every invoice and payment it makes names the seller in its chatter."""
    _name = 'metal.quick.invoice'
    _description = 'Quick Invoice'

    def _check(self):
        require_feature(self.env, 'group_quick_invoice', self.env._('Quick Invoice'))

    def _company(self):
        return self.env.company

    @api.model
    def bootstrap(self):
        self._check()
        company = self._company()
        journals = self.env['account.journal'].sudo().search(
            [('company_id', '=', company.id), ('type', 'in', ('cash', 'bank'))], order='type, sequence, id')
        return {
            'company': company.display_name,
            'currency': {'symbol': company.currency_id.symbol, 'position': company.currency_id.position,
                         'digits': company.currency_id.decimal_places},
            'today': str(fields.Date.context_today(self)),
            'can_discount': self.env.su or self.env.user.has_group('dotbd_metal_trade.group_quick_discount'),
            'can_charge': self.env.su or self.env.user.has_group('dotbd_metal_trade.group_delivery_charges'),
            'journals': [{'id': j.id, 'name': j.name, 'type': j.type,
                          'kind': j.mt_method_kind or ('cash' if j.type == 'cash' else 'bank')} for j in journals],
        }

    # ------------------------------------------------------------------ the customer

    @api.model
    def search_customers(self, term=''):
        """By name, mobile / phone, reference, or a sales order or invoice number."""
        self._check()
        term = str(term or '').strip()[:100]
        Partner = self.env['res.partner'].sudo()
        company = self._company()
        partners = Partner.browse()
        if term:
            partners = Partner.search(['|', ('company_id', '=', False), ('company_id', '=', company.id),
                                       '|', '|', '|', ('name', 'ilike', term), ('phone', 'ilike', term),
                                       ('ref', 'ilike', term), ('email', 'ilike', term)], limit=12)
            orders = self.env['sale.order'].sudo().search(
                [('company_id', '=', company.id), ('name', 'ilike', term)], limit=6)
            invoices = self.env['account.move'].sudo().search(
                [('company_id', '=', company.id), ('move_type', '=', 'out_invoice'), ('name', 'ilike', term)], limit=6)
            partners |= orders.partner_id.commercial_partner_id | invoices.partner_id.commercial_partner_id
        pending = self._to_invoice_by_partner(partners.commercial_partner_id if term else None)
        if not term:
            # the biggest dues, and every customer whose goods left but are not invoiced yet (no due shows for them)
            dues = Partner._mt_partners_by_due(company)
            weight = {pid: due for pid, due in dues.items() if due > 0}
            for pid, row in pending.items():
                weight[pid] = weight.get(pid, 0.0) + row['amount']
            partners = Partner.browse([pid for pid, _w in sorted(weight.items(), key=lambda kv: -kv[1])][:15])
        currency = company.currency_id
        result = []
        for partner in partners.commercial_partner_id[:15]:
            amounts = partner._mt_receivable_amounts(company)
            waiting = pending.get(partner.id, {'amount': 0.0, 'count': 0})
            result.append({'id': partner.id, 'name': partner.display_name, 'phone': partner.phone or '',
                           'advance_text': currency.format(amounts['advance']) if amounts['advance'] else '',
                           'in_payment_text': currency.format(amounts['in_payment']) if amounts['in_payment'] else '',
                           'due': amounts['due'], 'due_text': currency.format(amounts['due']) if amounts['due'] else '',
                           'overdue': amounts['overdue'],
                           'to_invoice': waiting['amount'], 'to_invoice_count': waiting['count'],
                           'to_invoice_text': currency.format(waiting['amount']) if waiting['amount'] else ''})
        return result

    def _delivered_not_invoiced(self, partners=None, limit=None):
        """Confirmed orders with goods delivered and not invoiced yet, with the value of that part, oldest first."""
        company = self._company()
        domain = [('company_id', '=', company.id), ('state', '=', 'sale'), ('invoice_status', '=', 'to invoice')]
        if partners is not None:
            domain.append(('partner_id', 'child_of', partners.ids))
        rows = []
        for order in self.env['sale.order'].sudo().search(domain, order='date_order, id', limit=500):
            lines = order.order_line.filtered(lambda l: not l.display_type and l.product_id)
            amount = sum(max(self._mt_done_qty(l) - l.qty_invoiced, 0.0) * l.price_unit * (1 - l.discount / 100) for l in lines)
            if company.currency_id.is_zero(amount):
                continue
            rows.append((order, amount))
            if limit and len(rows) >= limit:
                break
        return rows

    def _to_invoice_by_partner(self, partners=None):
        result = {}
        for order, amount in self._delivered_not_invoiced(partners):
            row = result.setdefault(order.partner_id.commercial_partner_id.id, {'amount': 0.0, 'count': 0})
            row['amount'] += amount
            row['count'] += 1
        return result

    @api.model
    def pending_orders(self, limit=30):
        """The first screen: every order delivered and not invoiced yet, so a seller sees them before searching."""
        self._check()
        currency = self._company().currency_id
        rows = self._delivered_not_invoiced(limit=min(int(limit or 30), 100))
        return [{
            'id': order.id, 'name': order.name, 'date': str(order.date_order.date()),
            'partner': {'id': order.partner_id.commercial_partner_id.id,
                        'name': order.partner_id.commercial_partner_id.display_name,
                        'phone': order.partner_id.commercial_partner_id.phone or ''},
            'amount': amount, 'amount_text': currency.format(amount),
            'salesperson': order.user_id.name or '',
        } for order, amount in rows]

    def _partner(self, partner_id):
        partner = self.env['res.partner'].sudo().browse(int(partner_id or 0)).exists()
        if not partner:
            raise UserError(self.env._('Choose the customer first.'))
        return partner.commercial_partner_id

    @api.model
    def customer_overview(self, partner_id):
        """Everything the seller needs about one customer: due, open invoices, orders to invoice, last payments."""
        self._check()
        return self._overview(self._partner(partner_id))

    def _overview(self, partner):
        company = self._company()
        currency = company.currency_id
        amounts = partner._mt_receivable_amounts(company)
        today = fields.Date.context_today(self)
        invoices = []
        for move in partner._mt_open_invoices(company):
            orders = move.invoice_line_ids.sale_line_ids.order_id
            invoices.append({
                'id': move.id, 'name': move.name, 'date': str(move.invoice_date or ''),
                'due_date': str(move.invoice_date_due or ''),
                'overdue': bool(move.invoice_date_due and move.invoice_date_due < today),
                'total': move.amount_total_signed, 'residual': move.amount_residual_signed,
                'total_text': currency.format(move.amount_total_signed),
                'residual_text': currency.format(move.amount_residual_signed),
                'paid_text': currency.format(move.amount_total_signed - move.amount_residual_signed),
                'orders': ', '.join(orders.mapped('name')),
                'products': ', '.join('%s %s kg' % (line.product_id.display_name, _fmt(line.quantity))
                                      for line in move.invoice_line_ids.filtered('product_id')[:4]),
            })
        # what was paid before: invoices paid in full, and those paid by money still in process (client 2026-10-14)
        paid_invoices = []
        for move in self.env['account.move'].sudo().search([
                ('partner_id', 'child_of', partner.id), ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
                ('payment_state', 'in', ('paid', 'in_payment')), ('company_id', '=', company.id)],
                order='invoice_date desc, id desc', limit=10):
            payments = move._mt_received_payments()
            paid = move.amount_total_signed - (move.amount_residual_signed if move.payment_state == 'paid' else 0.0)
            paid_invoices.append({
                'id': move.id, 'name': move.name, 'date': str(move.invoice_date or ''),
                'total_text': currency.format(move.amount_total_signed),
                'paid_text': currency.format(paid if move.payment_state == 'paid' else move.amount_total_signed),
                'paid_on': str(max(payments.mapped('date'))) if payments else '',
                'paid_by': ', '.join(dict.fromkeys(payments.journal_id.mapped('name'))),
                'in_payment': move.payment_state == 'in_payment',
                'orders': ', '.join(move.invoice_line_ids.sale_line_ids.order_id.mapped('name')),
            })
        to_invoice = []
        see_cost = can_see_cost(self.env)  # the orders are read with sudo: the cost figure follows the user's right
        orders = self.env['sale.order'].sudo().search([
            ('partner_id', 'child_of', partner.id), ('company_id', '=', company.id), ('state', '=', 'sale'),
            ('invoice_status', 'in', ('to invoice', 'no'))], order='date_order, id')
        for order in orders:
            lines = order.order_line.filtered(lambda l: not l.display_type and l.product_id)
            delivered = sum(max(self._mt_done_qty(l) - l.qty_invoiced, 0.0) * l.price_unit * (1 - l.discount / 100) for l in lines)
            ordered = sum(max(l.product_uom_qty - l.qty_invoiced, 0.0) * l.price_unit * (1 - l.discount / 100) for l in lines)
            if not currency.is_zero(delivered) or not currency.is_zero(ordered):
                to_invoice.append({
                    'id': order.id, 'name': order.name, 'date': str(order.date_order.date()),
                    'delivered_amount': delivered, 'ordered_amount': ordered,
                    'has_charges': bool(order._mt_charge_lines()),
                    'delivered_text': currency.format(delivered), 'ordered_text': currency.format(ordered),
                    'products': ', '.join('%s: %s of %s kg delivered' % (
                        l.product_id.display_name, _fmt(l.qty_delivered), _fmt(l.product_uom_qty)) for l in lines[:4]),
                    # the price of each item next to what this customer paid before, and the ones below cost
                    'prices': [{
                        'product': l.product_id.display_name, 'price_text': order.currency_id.format(l.price_unit),
                        'last_text': l.mt_last_price_text or '', 'below_cost': l.mt_below_cost,
                        'note': self._price_note(l, see_cost),
                    } for l in lines if l.product_id.type == 'consu' and not l.mt_is_due_note],
                })
        payments = self.env['account.payment'].sudo().search(
            [('partner_id', 'child_of', partner.id), ('company_id', '=', company.id), ('payment_type', '=', 'inbound'),
             ('state', 'in', ('in_process', 'paid'))], order='date desc, id desc', limit=5)
        return {
            'partner': {'id': partner.id, 'name': partner.display_name, 'phone': partner.phone or ''},
            'due': amounts['due'], 'overdue': amounts['overdue'], 'advance': amounts['advance'],
            'due_text': currency.format(amounts['due']), 'overdue_text': currency.format(amounts['overdue']),
            'advance_text': currency.format(amounts['advance']),
            # received but not confirmed by accounting yet: shown, used once recognised (client 2026-10-14)
            'in_payment': amounts['in_payment'], 'in_payment_text': currency.format(amounts['in_payment']),
            'in_process_payments': [{
                'id': p.id, 'name': p.name, 'date': str(p.date), 'amount_text': currency.format(p.amount),
                'journal': p.journal_id.name, 'details': p.mt_payment_details or '',
            } for p in partner._mt_in_process_payments(company)],
            'can_recognise': self.env.user.has_group('account.group_account_manager'),
            'invoices': invoices, 'to_invoice': to_invoice, 'paid_invoices': paid_invoices,
            'payments': [{'id': p.id, 'name': p.name, 'date': str(p.date), 'amount_text': currency.format(p.amount),
                          'journal': p.journal_id.name} for p in payments],
        }

    def _statement_data(self, partner):
        """The due statement PDF: the same figures as the screen, with today's date."""
        data = self._overview(partner.commercial_partner_id)
        data['today'] = str(fields.Date.context_today(self))
        return data

    # ------------------------------------------------------------------ invoice what was delivered

    @api.model
    def create_invoice(self, order_id, basis='delivered', charges=None):
        """Invoice an order, by default only what was delivered and not invoiced yet, and post it."""
        self._check()
        order = self.env['sale.order'].sudo().browse(int(order_id or 0)).exists()
        if not order or order.company_id != self._company() or order.state != 'sale':
            raise UserError(self.env._('Only a confirmed order of this company can be invoiced.'))
        if charges and any(float(c.get('amount') or 0.0) > 0 for c in charges):
            # labour / transport asked before invoicing: on the order first, so the invoice carries them
            require_feature(self.env, 'group_delivery_charges', self.env._('Delivery Charges'))
            order._mt_add_charges(charges)
        invoice = self._invoice_order(order, basis, self.env._('Quick Invoice'))
        amounts = invoice.partner_id._mt_receivable_amounts(self._company())
        usable = min(amounts['advance'], invoice.amount_residual)
        return {'id': invoice.id, 'name': invoice.name, 'amount_text': invoice.currency_id.format(invoice.amount_total),
                # the screen asks whether to use the customer's advance on this new invoice
                'advance_available': usable if not invoice.currency_id.is_zero(usable) else 0.0,
                'advance_text': invoice.currency_id.format(usable),
                'in_payment_text': invoice.currency_id.format(amounts['in_payment']) if amounts['in_payment'] else ''}

    @api.model
    def apply_advance(self, invoice_id):
        """Use the customer's recognised advance on one of their invoices (asked after Invoice)."""
        self._check()
        invoice = self.env['account.move'].sudo().browse(int(invoice_id or 0)).exists()
        if not invoice or invoice.company_id != self._company() or invoice.move_type != 'out_invoice':
            raise UserError(self.env._('This invoice is not available.'))
        used = invoice._mt_apply_advance()
        return {'used_text': invoice.currency_id.format(used),
                'residual_text': invoice.currency_id.format(invoice.amount_residual)}

    @api.model
    def recognise_payment(self, payment_id):
        """Accounting administrator: confirm a payment that is still In Process, so it counts."""
        self._check()
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(self.env._('Only an accounting administrator can recognise payments.'))
        payment = self.env['account.payment'].browse(int(payment_id or 0)).exists()
        if not payment or payment.company_id != self._company():
            raise UserError(self.env._('This payment is not available.'))
        payment._mt_recognise()
        return True

    def _price_note(self, line, see_cost):
        notes = []
        if line.mt_below_cost:
            notes.append(self.env._('Below cost (%s)', line.company_id.currency_id.format(line.mt_cost_price))
                         if see_cost else self.env._('Below cost'))
        if line.mt_price_went_up:
            notes.append(self.env._('the product price went up since'))
        return ' · '.join(notes)

    @api.model
    def _mt_done_qty(self, line):
        """What a line has "delivered" for invoicing: goods count what left; a line invoiced on the ordered quantity
        (labour, transport and other charges added at delivery) counts in full, like Odoo's own invoicing."""
        if line.product_id.invoice_policy == 'order' and line.product_id.type == 'service':
            return line.product_uom_qty
        return line.qty_delivered

    def _invoice_order(self, order, basis, screen):
        """Post an invoice for what was delivered (or ordered) and not invoiced yet; shared with Quick Delivery."""
        lines = order.order_line.filtered(lambda l: not l.display_type and l.product_id)
        quantities = {}
        for line in lines:
            done = self._mt_done_qty(line) if basis == 'delivered' else line.product_uom_qty
            qty = done - line.qty_invoiced
            if line.product_uom_id.compare(qty, 0) > 0:
                quantities[line.id] = qty
        if not quantities:
            raise UserError(self.env._('Nothing to invoice: %s is invoiced up to what was %s.',
                                       order.name, self.env._('delivered') if basis == 'delivered' else self.env._('ordered')))
        invoice = order._create_invoices(final=True)
        for move_line in invoice.invoice_line_ids:
            sale_line = move_line.sale_line_ids[:1]
            if sale_line.id in quantities:
                move_line.quantity = quantities[sale_line.id]
            elif sale_line:
                move_line.unlink()  # nothing of this line to invoice on this basis
        if not invoice.invoice_line_ids.filtered('product_id'):
            invoice.unlink()
            raise UserError(self.env._('Nothing to invoice on %s.', order.name))
        invoice.action_post()
        invoice.message_post(body=self.env._('Invoiced on the %(screen)s screen by %(user)s, on the %(basis)s quantity.',
                                             screen=screen, user=self.env.user.name,
                                             basis=self.env._('delivered') if basis == 'delivered' else self.env._('ordered')))
        return invoice

    # ------------------------------------------------------------------ take a payment

    @api.model
    def propose_allocation(self, partner_id, amount):
        """Oldest invoice first: how a payment would be shared, for the seller to check or change."""
        self._check()
        partner = self._partner(partner_id)
        left = max(float(amount or 0.0), 0.0)
        rows = []
        for move in partner._mt_open_invoices(self._company()):
            take = min(left, move.amount_residual_signed)
            rows.append({'invoice_id': move.id, 'name': move.name, 'residual': move.amount_residual_signed,
                         'amount': round(take, move.currency_id.decimal_places)})
            left -= take
        return {'rows': rows, 'advance': round(max(left, 0.0), self._company().currency_id.decimal_places)}

    @api.model
    def register_payment(self, partner_id, amount, journal_id, allocations, date=False, memo='', details=None):
        """One payment per invoice for the amounts given; what is left stays as the customer's advance."""
        self._check()
        partner = self._partner(partner_id)
        company = self._company()
        currency = company.currency_id
        amount = float(amount or 0.0)
        # discounts given now come off the invoices first (an order line and an invoice line, or a credit note)
        discounts = [(int(row.get('invoice_id') or 0), float(row.get('discount') or 0.0), str(row.get('discount_note') or ''))
                     for row in allocations or [] if float(row.get('discount') or 0.0) > 0]
        if currency.compare_amounts(amount, 0) <= 0 and not discounts:
            raise UserError(self.env._('Type the amount the customer pays.'))
        if discounts:
            require_feature(self.env, 'group_quick_discount', self.env._('Discount at Payment'))
            for invoice_id, discount, note in discounts:
                invoice = partner._mt_open_invoices(company).filtered(lambda m: m.id == invoice_id)
                order = invoice.invoice_line_ids.sale_line_ids.order_id[:1]
                if not invoice or not order:
                    raise UserError(self.env._('A discount can only be given on an invoice of a sales order.'))
                order._mt_give_discount(invoice, discount, note)
        if currency.compare_amounts(amount, 0) <= 0:
            amounts = partner._mt_receivable_amounts(company)
            return {'payment_ids': [], 'paid_text': currency.format(0.0), 'allocated_text': currency.format(0.0),
                    'advance_text': currency.format(0.0), 'due_text': currency.format(amounts['due'])}
        journal = self.env['account.journal'].sudo().browse(int(journal_id or 0)).exists()
        if not journal or journal.company_id != company or journal.type not in ('cash', 'bank'):
            raise UserError(self.env._('Choose the cash or bank journal the money goes to.'))
        # cheque number, date, bank / wallet sender mobile, name, transaction ID: kept on every payment made here
        details = {name: str((details or {}).get(name) or '').strip()[:100] for name in DETAIL_FIELDS
                   if (details or {}).get(name)}
        if details.get('mt_cheque_date'):
            details['mt_cheque_date'] = fields.Date.to_date(details['mt_cheque_date'])
        check_payment_details(self.env, journal.mt_method_kind, details)
        open_invoices = partner._mt_open_invoices(company)
        shares = []
        for row in allocations or []:
            invoice = open_invoices.filtered(lambda m: m.id == int(row.get('invoice_id') or 0))
            share = float(row.get('amount') or 0.0)
            if not invoice or currency.compare_amounts(share, 0) <= 0:
                continue
            if currency.compare_amounts(share, invoice.amount_residual_signed) > 0:
                raise UserError(self.env._('%(invoice)s has only %(due)s left to pay.', invoice=invoice.name,
                                           due=currency.format(invoice.amount_residual_signed)))
            shares.append((invoice, share))
        allocated = sum(share for _invoice, share in shares)
        if currency.compare_amounts(allocated, amount) > 0:
            raise UserError(self.env._('The invoices get %(given)s but the customer pays %(paid)s.',
                                       given=currency.format(allocated), paid=currency.format(amount)))
        date = fields.Date.to_date(date) if date else fields.Date.context_today(self)
        note = self.env._('Taken on the Quick Invoice screen by %s', self.env.user.name)
        payments = self.env['account.payment']
        for invoice, share in shares:
            register = self.env['account.payment.register'].sudo().with_context(
                active_model='account.move', active_ids=invoice.ids, dont_redirect_to_payments=True).create({
                    'amount': share, 'journal_id': journal.id, 'payment_date': date,
                    'communication': memo or invoice.name, 'payment_difference_handling': 'open', **details})
            payments |= register._create_payments()
        advance = amount - allocated
        if currency.compare_amounts(advance, 0) > 0:
            payment = self.env['account.payment'].sudo().create({
                'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': partner.id,
                'amount': advance, 'journal_id': journal.id, 'date': date, 'memo': memo or self.env._('Advance'),
                'company_id': company.id, **details})
            payment.action_post()
            payments |= payment
        for payment in payments:
            payment.message_post(body=note)
        amounts = partner._mt_receivable_amounts(company)
        return {
            'payment_ids': payments.ids, 'paid_text': currency.format(amount),
            'allocated_text': currency.format(allocated), 'advance_text': currency.format(max(advance, 0.0)),
            'due_text': currency.format(amounts['due']),
            'invoices': [{'name': invoice.name, 'amount_text': currency.format(share)} for invoice, share in shares],
        }

    @api.model
    def document_action(self, kind, record_ids):
        """Print invoices or payment receipts, or open an invoice / order / a new invoice in its own screen."""
        self._check()
        ids = [int(i) for i in (record_ids if isinstance(record_ids, (list, tuple)) else [record_ids]) if i]
        if kind == 'print_invoice':
            return self.env.ref('account.account_invoices').report_action(self.env['account.move'].browse(ids))
        if kind == 'print_receipt':
            return self.env.ref('account.action_report_payment_receipt').report_action(
                self.env['account.payment'].browse(ids))
        if kind in ('open_invoice', 'open_order'):
            return {'type': 'ir.actions.act_window', 'res_model': 'account.move' if kind == 'open_invoice' else 'sale.order',
                    'res_id': ids[0], 'views': [(False, 'form')], 'target': 'current'}
        if kind == 'print_statement':
            return self.env.ref('dotbd_metal_trade.action_report_metal_due_statement').report_action(
                self.env['res.partner'].browse(ids))
        if kind == 'new_invoice':
            action = self.env['ir.actions.act_window']._for_xml_id('account.action_move_out_invoice_type')
            action.update({'views': [(False, 'form')], 'context': {
                'default_move_type': 'out_invoice', 'default_partner_id': ids[0] if ids else False}})
            return action
        raise UserError(self.env._('Unknown action.'))
