# -*- coding: utf-8 -*-
"""
"Get by invoice" — the default way to start a new investment.

Two stages on purpose. Stage 1 fetches the voucher and shows the employee
exactly what the mother software returned; stage 2 creates the investment.
Between the two, anything that could not be resolved automatically (the
investment product, the bank/cash journal) is put in front of the user as a
picker — creatable by an Administrator or Sales Manager, and for a normal
user a plain "ask for permission" message instead of a dead end.

The fetched payload is parked on the wizard as JSON so stage 2 never hits the
API a second time — the employee acts on precisely the data they were shown.
"""

import json
import logging

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class MarylandInvoiceFetchWizard(models.TransientModel):
    _name = 'maryland.invoice.fetch.wizard'
    _description = 'New Investment from an A2Z Invoice'

    lookup_mode = fields.Selection([
        ('invoice', 'Get by Invoice / Voucher'),
        ('contact', 'Get by Investor / Customer ID'),
    ], string='Lookup Method', required=True,
        default=lambda self: self._default_lookup_mode())

    state = fields.Selection([
        ('search', 'Search'),
        ('review', 'Review'),
    ], default='search', readonly=True)

    voucher = fields.Char(
        string='Invoice / Voucher No.',
        help='With or without the prefix — "1323", "001323" and "INSV-001323" '
             'are all understood.',
    )
    search_value = fields.Char(
        string='Customer ID / Mobile / Name',
        help='Checked against your Contacts first; if nothing matches, it is '
             'sent to the A2Z software as a Customer ID.',
    )

    payload_json = fields.Text(readonly=True)

    # ── what came back (read-only, for the employee to eyeball) ───────────
    api_voucher = fields.Char('Invoice No.', readonly=True)
    api_customer_id = fields.Char('A2Z Customer ID', readonly=True)
    api_customer_name = fields.Char('Customer Name', readonly=True)
    api_collection_date = fields.Date('Collection / Funding Date', readonly=True)
    api_collection_type = fields.Char('Collection Type', readonly=True)
    api_collection_method = fields.Char('Collection Method', readonly=True)
    api_amount = fields.Monetary('Amount', readonly=True, currency_field='currency_id')
    api_status = fields.Char('Status', readonly=True)
    api_tenure = fields.Integer('Tenure (Years)', readonly=True)
    api_cheque_no = fields.Char('Cheque No.', readonly=True)
    api_bank_name = fields.Char('Bank', readonly=True)
    currency_id = fields.Many2one(
        'res.currency', readonly=True,
        default=lambda self: self.env.company.currency_id.id)

    # ── resolution ────────────────────────────────────────────────────────
    partner_id = fields.Many2one('res.partner', string='Investor', readonly=True)
    partner_is_new = fields.Boolean(readonly=True)

    product_id = fields.Many2one(
        'product.product', string='Investment Product',
        domain="[('product_tmpl_id.is_investment_product', '=', True)]",
        help='Matched from the collection type. Pick or create the right one if blank.',
    )
    product_resolved = fields.Boolean(readonly=True)
    journal_id = fields.Many2one(
        'account.journal', string='Receipt Journal',
        domain="[('type', 'in', ('bank', 'cash'))]",
        help='Cash collections go to a cash journal, cheques to a bank journal.',
    )
    journal_resolved = fields.Boolean(readonly=True)

    # The A2Z collection carries no referrer, but "Referred By" drives the whole
    # commission cascade and confirmation refuses without it — so it is asked
    # here rather than letting an auto-confirm blow up after the fact.
    referrer_employee_id = fields.Many2one(
        'hr.employee', string='Referred By',
        default=lambda self: self._default_referrer(),
        help='Not supplied by the A2Z software. Drives the designation and '
             'in-charge commission cascade.',
    )

    can_create_masters = fields.Boolean(compute='_compute_can_create_masters')
    notice = fields.Html(readonly=True)
    existing_investment_id = fields.Many2one('investment.record', readonly=True)

    @api.model
    def _default_lookup_mode(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.maryland_lookup_mode', 'invoice')

    @api.model
    def _default_referrer(self):
        return self.env['hr.employee'].search(
            [('user_id', '=', self.env.uid)], limit=1).id or False

    @api.depends('lookup_mode')
    def _compute_can_create_masters(self):
        allowed = self.env['maryland.collection.resolver']._can_create_masters()
        for wizard in self:
            wizard.can_create_masters = allowed

    # ── stage 1 ───────────────────────────────────────────────────────────
    def action_fetch(self):
        self.ensure_one()
        if self.lookup_mode == 'contact':
            return self._fetch_by_contact()
        return self._fetch_by_invoice()

    def _fetch_by_invoice(self):
        Partner = self.env['res.partner']
        Resolver = self.env['maryland.collection.resolver']

        voucher = Partner.normalise_voucher(self.voucher)
        if not voucher:
            raise UserError(_('Enter the invoice / voucher number.'))

        # A voucher already used means someone fetched it before — send the
        # user to that investment rather than quietly creating a second one.
        existing = self.env['investment.record'].search(
            [('maryland_voucher', '=', voucher)], limit=1)
        if existing:
            raise UserError(_(
                'Invoice %(voucher)s has already been used by investment '
                '%(name)s (investor: %(partner)s).\n\n'
                'Open that record instead of creating a second one.'
            ) % {'voucher': voucher, 'name': existing.display_name,
                 'partner': existing.partner_id.display_name})

        data = Partner._maryland_fetch_collection_payload(voucher)
        # Blocked BEFORE anything is created, so a wrong voucher leaves no trace.
        Resolver.check_is_investment(data)

        partner = Resolver.resolve_partner(data, create=False)
        partner_is_new = not partner
        if partner_is_new:
            partner = Resolver.resolve_partner(data, create=True)

        product, product_candidates = Resolver.find_product(data)
        journal, journal_candidates = Resolver.find_journal(data)

        self.write({
            'state': 'review',
            'voucher': voucher,
            'payload_json': json.dumps(data),
            'api_voucher': voucher,
            'api_customer_id': Resolver._clean(data.get('customer_id')),
            'api_customer_name': Resolver._clean(data.get('name')),
            'api_collection_date': Resolver._parse_date(data.get('collection_date')),
            'api_collection_type': Resolver._clean(data.get('collection_type')),
            'api_collection_method': Resolver._clean(data.get('collection_method')),
            'api_amount': Resolver._parse_float(data.get('amount')),
            'api_status': Resolver._clean(data.get('status')),
            'api_tenure': Resolver._parse_int(data.get('investment_tenure')),
            'api_cheque_no': Resolver._clean(data.get('cheque_no')),
            'api_bank_name': Resolver._clean(data.get('bank')),
            'partner_id': partner.id,
            'partner_is_new': partner_is_new,
            'product_id': product.id if product else False,
            'product_resolved': bool(product),
            'journal_id': journal.id if journal else False,
            'journal_resolved': bool(journal),
            'notice': self._build_notice(data, partner, partner_is_new, product,
                                         product_candidates, journal, journal_candidates),
        })
        return self._reopen()

    def _fetch_by_contact(self):
        """The pre-existing customer-ID path, unchanged in behaviour."""
        wizard = self.env['maryland.customer.fetch.wizard'].create({
            'search_value': self.search_value or '',
        })
        return wizard.action_fetch()

    def _build_notice(self, data, partner, partner_is_new, product,
                      product_candidates, journal, journal_candidates):
        Resolver = self.env['maryland.collection.resolver']
        can_create = Resolver._can_create_masters()
        lines = []

        if partner_is_new:
            lines.append(_('New contact <b>%s</b> was created from the A2Z data.') % partner.display_name)
        else:
            lines.append(_('Linked to the existing contact <b>%s</b>.') % partner.display_name)

        if not product:
            if product_candidates:
                lines.append(_(
                    'No investment product matches the collection type '
                    '<b>%(ctype)s</b>. Pick the correct one below%(create)s.'
                ) % {'ctype': Resolver._clean(data.get('collection_type')),
                     'create': _(' or use "Create Product"') if can_create else ''})
            else:
                lines.append(_('There are no investment products set up yet.'))
            if not can_create:
                lines.append(_(
                    '<b>You cannot create a new product.</b> If none of the '
                    'existing ones is right, ask your Administrator or Sales '
                    'Manager to add <b>%s</b>.'
                ) % Resolver._clean(data.get('collection_type')))

        if not journal:
            bank_name = Resolver._clean(data.get('bank'))
            jtype = Resolver.journal_type_for(data)
            if bank_name:
                lines.append(_(
                    'The bank <b>%(bank)s</b> could not be matched to exactly one '
                    'journal — choose the right one below%(create)s.'
                ) % {'bank': bank_name,
                     'create': _(' or use "Create Journal"') if can_create else ''})
            else:
                lines.append(_(
                    'More than one %s journal exists, so the right one could not '
                    'be picked automatically. Choose it below.'
                ) % jtype)
            if not can_create:
                lines.append(_(
                    '<b>You cannot create a new journal.</b> Ask your '
                    'Administrator or Sales Manager if the right one is missing.'))

        if Resolver.is_confirmed_upstream(data):
            lines.append(_(
                'The collection is <b>Confirmed</b> upstream, so the investment '
                'will be confirmed automatically.'))
        else:
            lines.append(_(
                'The collection status is <b>%s</b>, so the investment will be '
                'left in draft.') % (Resolver._clean(data.get('status')) or _('not set')))

        return '<ul>%s</ul>' % ''.join('<li>%s</li>' % line for line in lines)

    # ── on-the-fly master creation (permission-gated in the resolver) ─────
    def action_create_product(self):
        self.ensure_one()
        data = self._payload()
        product = self.env['maryland.collection.resolver'].create_product(data)
        self.write({'product_id': product.id, 'product_resolved': True})
        return self._reopen()

    def action_create_journal(self):
        self.ensure_one()
        data = self._payload()
        journal = self.env['maryland.collection.resolver'].create_journal(data)
        self.write({'journal_id': journal.id, 'journal_resolved': True})
        return self._reopen()

    # ── stage 2 ───────────────────────────────────────────────────────────
    def action_create_investment(self):
        self.ensure_one()
        data = self._payload()
        Resolver = self.env['maryland.collection.resolver']

        if not self.product_id:
            raise UserError(_(
                'Choose the investment product for collection type "%s" before '
                'creating the investment.'
            ) % Resolver._clean(data.get('collection_type')))
        if not self.product_id.product_tmpl_id.is_investment_product:
            raise UserError(_(
                'Blocked — "%s" is not an investment product. An investment '
                'plan can only be created against an investment-type product.'
            ) % self.product_id.display_name)
        if not self.journal_id:
            raise UserError(_(
                'Choose the receipt journal for this %s collection before '
                'creating the investment.'
            ) % (Resolver._clean(data.get('collection_method')) or _('payment')))

        if not self.referrer_employee_id:
            raise UserError(_(
                'Set "Referred By" before creating the investment. The A2Z '
                'software does not send it, and it drives the whole commission '
                'cascade.'))

        vals = Resolver.investment_vals(data, self.partner_id, self.product_id, self.journal_id)
        vals['referrer_employee_id'] = self.referrer_employee_id.id
        if not vals.get('project_id'):
            raise UserError(_(
                'Investment product "%s" is not linked to a real estate '
                'project, so an investment cannot be created from it. Fix the '
                'product configuration first.'
            ) % self.product_id.display_name)

        investment = self.env['investment.record'].create(vals)
        investment.message_post(body=Markup(_(
            'Created from A2Z invoice <b>%(voucher)s</b> by %(user)s. The amount, '
            'funding date and investor come from the mother software and are '
            'locked on this record.'
        )) % {'voucher': vals.get('maryland_voucher'), 'user': self.env.user.name})

        if Resolver.is_confirmed_upstream(data):
            # Upstream says the money is in and confirmed, so confirm here too.
            # But a confirmation failure (a project missing its designation
            # commission rules, a permission the user lacks) must NOT throw away
            # the investment we just built from the invoice — the employee would
            # lose the work and have to fetch again after someone else fixes the
            # configuration. Keep the draft and say plainly why it stopped.
            try:
                with self.env.cr.savepoint():
                    investment.action_confirm()
            except (UserError, ValidationError) as exc:
                investment.message_post(body=Markup(_(
                    '<b>Created from A2Z invoice %(voucher)s, but NOT confirmed.</b><br/>'
                    'The A2Z collection status is "Confirmed", so this investment '
                    'should have been confirmed automatically. It could not be, '
                    'and has been left in draft:<br/><br/>%(reason)s<br/><br/>'
                    'Fix that, then press Confirm on this record — there is no '
                    'need to fetch the invoice again.'
                )) % {'voucher': vals.get('maryland_voucher'),
                      'reason': Markup('<br/>').join(str(exc).split('\n'))})
                _logger.info('A2Z invoice %s: auto-confirm failed, left in draft: %s',
                             vals.get('maryland_voucher'), exc)

        return {
            'type': 'ir.actions.act_window',
            'name': _('Investment'),
            'res_model': 'investment.record',
            'res_id': investment.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # ── helpers ───────────────────────────────────────────────────────────
    def _payload(self):
        if not self.payload_json:
            raise UserError(_('Fetch the invoice first.'))
        return json.loads(self.payload_json)

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('New Investment from A2Z Invoice'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
