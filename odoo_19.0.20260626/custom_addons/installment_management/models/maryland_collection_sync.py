# -*- coding: utf-8 -*-
"""
Invoice/voucher-driven lookup against the A2Z (Maryland) mother software.

The older integration is keyed by Customer ID (`maryland_api_sync.py`). This
one is keyed by the collection **voucher** — the employee types an invoice
number, and everything else (investor, funding date, amount, journal, product,
tenure) comes back from the mother software and is treated as authoritative:
those fields are locked on the resulting investment, because editing them here
would silently disagree with the accounting already recorded upstream.

Everything the API can hand us is a string, and `cheque_no`/`cheque_date`/
`bank` arrive as JSON null on cash collections — so every value is parsed
defensively rather than trusted.
"""

import logging
import re
from datetime import datetime

from markupsafe import Markup

from odoo import _, api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# `collection_type` values that may become an investment. Anything else (the
# live data is overwhelmingly "Installment Payment" / "Plot Sales") is a hard
# block — an installment collection is not an investment and must not silently
# create one.
# Matched as a SUBSTRING, because `collection_type` does double duty: it gates
# whether the voucher is an investment at all, AND it names the product. A
# future "Investment Collection (GBC)" must still be recognised as an
# investment and still be able to map to its own product.
INVESTMENT_COLLECTION_KEYWORD = 'investment'

CASH_METHODS = ('cash',)
BANK_METHODS = ('cheque', 'check', 'bank', 'bank transfer', 'bkash', 'nagad', 'rocket')


class MarylandCollectionResolver(models.AbstractModel):
    _name = 'maryland.collection.resolver'
    _description = 'A2Z Collection/Invoice → Investment Mapping'

    # ── permissions ───────────────────────────────────────────────────────
    @api.model
    def _can_create_masters(self):
        """Who may create a missing product / journal on the fly.

        The owner's rule: "admin and sales manager can do it create ... if
        normal user, it will ask to get permission".
        """
        user = self.env.user
        return (
            user.has_group('base.group_system')
            or user.has_group('installment_management.group_investment_admin')
            or user.has_group('installment_management.group_investment_manager')
            or user.has_group('installment_management.group_installment_admin')
            or user.has_group('installment_management.group_installment_manager')
        )

    # ── defensive parsing ─────────────────────────────────────────────────
    @api.model
    def _parse_float(self, value):
        if value in (None, False, ''):
            return 0.0
        try:
            return float(str(value).replace(',', '').strip())
        except (TypeError, ValueError):
            return 0.0

    @api.model
    def _parse_int(self, value):
        return int(self._parse_float(value))

    @api.model
    def _parse_date(self, value):
        """The API sends 'YYYY-MM-DD', sometimes with a time, sometimes null."""
        raw = (str(value or '')).strip()
        if not raw or raw.lower() in ('null', 'none', '0000-00-00'):
            return False
        for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y'):
            try:
                return datetime.strptime(raw[:len(fmt) + 2].strip(), fmt).date()
            except ValueError:
                continue
        _logger.info('A2Z collection: unparseable date %r', value)
        return False

    @api.model
    def _clean(self, value):
        raw = str(value or '').strip()
        return '' if raw.lower() in ('null', 'none') else raw

    # ── validation ────────────────────────────────────────────────────────
    @api.model
    def check_is_investment(self, data):
        """Block anything that is not an investment collection.

        The owner's rule: "if product is not investment type, it will show
        blocked warning". Raised BEFORE a contact or anything else is
        created, so a wrong voucher leaves no trace behind.
        """
        collection_type = self._clean(data.get('collection_type'))
        customer_type = self._clean(data.get('customer_type'))
        if INVESTMENT_COLLECTION_KEYWORD in collection_type.lower():
            return True
        raise UserError(_(
            'Blocked — invoice %(voucher)s is not an investment collection.\n\n'
            'Collection type: %(ctype)s\n'
            'Customer type: %(cust)s\n\n'
            'Only an "Investment Collection" voucher can create an investment '
            'plan. Nothing has been created.'
        ) % {
            'voucher': self._clean(data.get('voucher_no') or data.get('voucher')) or _('(unknown)'),
            'ctype': collection_type or _('(not set)'),
            'cust': customer_type or _('(not set)'),
        })

    # ── investor contact ──────────────────────────────────────────────────
    @api.model
    def resolve_partner(self, data, create=True):
        """Find the existing contact for this collection, or create it.

        Matched on the A2Z Customer ID first (the only stable key), then on an
        exact name — so a customer already in Contacts is reused rather than
        duplicated, which is the owner's "if it found previous save contact,
        that is there, it should connect with it".
        """
        Partner = self.env['res.partner']
        customer_id = self.env['investment.record']._normalise_customer_id(data.get('customer_id'))
        name = self._clean(data.get('name')) or self._clean(data.get('customer_name'))

        partner = Partner.browse()
        if customer_id:
            partner = Partner.search([('maryland_customer_id', '=', customer_id)], limit=1)
        if not partner and name:
            partner = self._adopt_by_name(data, name, customer_id)
        if partner or not create:
            return partner

        if not name:
            raise UserError(_(
                'The A2Z software returned no customer name for this invoice, '
                'so the investor contact cannot be created. Fix the collection '
                'in the A2Z panel and fetch again.'
            ))
        vals = {
            'name': name,
            'maryland_customer_id': customer_id or False,
            'customer_rank': 1,
        }
        for src, dest in (('mobile', 'phone'), ('phone', 'phone'), ('email', 'email')):
            value = self._clean(data.get(src))
            if value and not vals.get(dest):
                vals[dest] = value
        # sudo: the contact is created from authoritative upstream data keyed by
        # the A2Z Customer ID, on behalf of a salesperson who may hold no
        # res.partner create right. Same justification as the customer-ID sync.
        partner = Partner.sudo().create(vals)
        partner.message_post(body=Markup(_(
            'Contact created automatically from A2Z invoice <b>%(voucher)s</b> by %(user)s.'
        )) % {
            'voucher': self._clean(data.get('voucher_no') or data.get('voucher')),
            'user': self.env.user.name,
        })
        return partner

    @api.model
    def _adopt_by_name(self, data, name, customer_id):
        """Attach an A2Z customer to an existing contact created before the ID
        existed — but ONLY when it is safe to believe it is the same person.

        A name alone is not enough. Bangladeshi names repeat constantly, and on
        maryland_live a fetch for customer V6V3QGZ4EM "Md. Yousuf" adopted the
        contact of AGENT AG-000627, a different Md. Yousuf (mobile 01601111244
        vs 01609086804 upstream) and stamped the customer ID onto a
        salesperson. So:

          * a contact belonging to an EMPLOYEE is never adopted by name — an
            agent who also invests must be linked deliberately, not guessed;
          * when A2Z gives a mobile, it has to match;
          * with no mobile to check against, a bare name match is refused and a
            new contact is created instead. A duplicate contact is a nuisance;
            a customer ID on the wrong person corrupts the investor record.
        """
        Partner = self.env['res.partner']
        upstream_mobile = self._digits(self._clean(data.get('mobile'))
                                       or self._clean(data.get('phone')))
        candidates = Partner.search([
            ('maryland_customer_id', 'in', (False, '')),
            ('name', '=ilike', name),
        ], limit=20)
        for candidate in candidates:
            if self.env['hr.employee'].sudo().search_count([
                    '|', ('work_contact_id', '=', candidate.id),
                         ('name', '=ilike', candidate.name)]):
                _logger.info('A2Z: not adopting %s by name — it belongs to an employee',
                             candidate.display_name)
                continue
            if not upstream_mobile:
                continue
            for own in (candidate.phone, getattr(candidate, 'mobile', False)):
                if own and self._digits(own) == upstream_mobile:
                    if customer_id:
                        candidate.sudo().write({'maryland_customer_id': customer_id})
                    return candidate
        return Partner.browse()

    @api.model
    def _digits(self, value):
        """Bare digits, so 01609086804 and +8801609086804 compare equal."""
        digits = re.sub(r'\D', '', value or '')
        return digits[-9:] if len(digits) >= 9 else digits

    # ── product ───────────────────────────────────────────────────────────
    @api.model
    def find_product(self, data):
        """Resolve `collection_type` to an investment product, by name.

        Returns (product, candidates). An empty product means the caller must
        prompt — create it (admin/manager) or pick an existing one.
        """
        Product = self.env['product.product'].sudo()
        collection_type = self._clean(data.get('collection_type'))
        base_domain = [('product_tmpl_id.is_investment_product', '=', True)]
        if not collection_type:
            return Product.browse(), Product.search(base_domain, limit=20)
        product = Product.search(base_domain + [('name', '=ilike', collection_type)], limit=1)
        if product:
            return product, product
        candidates = Product.search(base_domain + [('name', 'ilike', collection_type)], limit=20)
        if len(candidates) == 1:
            return candidates, candidates
        # Nothing matched by name. Before asking the user on EVERY fetch, use the
        # default investment product from Settings — A2Z sends one collection
        # type for the whole product line ("Investment Collection"), so a
        # per-name match will normally miss and the prompt would fire every
        # single time.
        default = self._default_investment_product()
        if default:
            return default, (candidates | default) or default
        # Deliberately NO "if there is only one product, use it" shortcut: the
        # owner's rule is match-by-name and otherwise PROMPT, and silently
        # booking an unrecognised collection type against whatever single
        # product happens to exist is exactly the guess that rule forbids.
        # Settings > Default Investment Product is the explicit, visible way to
        # stop the prompting.
        return Product.browse(), candidates or Product.search(base_domain, limit=20)

    @api.model
    def _default_investment_product(self):
        """The product configured in Settings for A2Z invoice fetches."""
        product = self.env.company._installment_config_record(
            'installment_management.maryland_default_product_id', 'product.product')
        if not product:
            return self.env['product.product'].browse()
        # Never hand back something that stopped being an investment product.
        if product and product.product_tmpl_id.is_investment_product:
            return product
        return self.env['product.product'].browse()

    @api.model
    def create_product(self, data):
        """Create the missing investment product. Permission-gated."""
        if not self._can_create_masters():
            raise UserError(_(
                'You do not have permission to create a new investment product.\n\n'
                'Ask your Administrator or Sales Manager to create the product '
                '"%s", then fetch this invoice again.'
            ) % (self._clean(data.get('collection_type')) or _('(unnamed)')))
        name = self._clean(data.get('collection_type'))
        if not name:
            raise UserError(_('The A2Z software returned no collection type, so there is no product name to create.'))
        template = self.env['product.template'].sudo().create({
            'name': name,
            'is_investment_product': True,
            'type': 'service',
        })
        template.message_post(body=Markup(_(
            'Auto-created from A2Z invoice %(voucher)s by %(user)s. Review its '
            'royalty and commission configuration before relying on it.'
        )) % {
            'voucher': self._clean(data.get('voucher_no') or data.get('voucher')),
            'user': self.env.user.name,
        })
        return template.product_variant_id

    # ── journal / bank ────────────────────────────────────────────────────
    @api.model
    def journal_type_for(self, data):
        """Cash → cash journal, cheque → bank journal.

        The owner's mapping: "collection method is journal, cash and check,
        basically check is bank".
        """
        method = self._clean(data.get('collection_method')).lower()
        if method in CASH_METHODS:
            return 'cash'
        if method in BANK_METHODS:
            return 'bank'
        # Unknown method — a cheque number present is the strongest hint.
        return 'bank' if self._clean(data.get('cheque_no')) else 'cash'

    @api.model
    def find_journal(self, data):
        """Resolve the receipt journal. Returns (journal, candidates).

        An empty journal means "not found, or several plausible ones" — the
        owner's "if found or confused, it will prompt to create or link".
        """
        # sudo(): resolving WHICH journal an A2Z collection landed in is not a
        # security decision, and a salesperson holds no account.* group — this
        # raised AccessError and made the whole invoice fetch unusable for a
        # normal user. Same reasoning (and same fix) as
        # investment.record._default_receipt_journal. Only an id is taken; the
        # field's own domain still governs what the user may pick, and record
        # rules still apply to anything they open.
        Journal = self.env['account.journal'].sudo()
        jtype = self.journal_type_for(data)
        candidates = Journal.search([
            ('type', '=', jtype),
            ('company_id', '=', self.env.company.id),
        ])
        bank_name = self._clean(data.get('bank'))
        if jtype == 'bank' and bank_name:
            matches = candidates.filtered(
                lambda j, n=bank_name.lower(): n in (j.name or '').lower()
                or (j.bank_id and n in (j.bank_id.name or '').lower())
                or n in (j.code or '').lower()
            )
            if len(matches) == 1:
                return matches, candidates
            # Zero or several — "found or confused", so prompt. Deliberately NO
            # fallback to the configured default here: the collection names a
            # specific bank, and quietly booking it to a different one is worse
            # than asking.
            return Journal.browse(), candidates
        if len(candidates) == 1:
            return candidates, candidates
        # Several of the right type and no bank named (a cash collection, or a
        # transfer with no bank on it). Rather than asking every single time,
        # use the receipt journal this system is already configured to use for
        # investments — that IS the answer, and it is what a manual investment
        # would have defaulted to anyway.
        preferred = self.env.company._installment_config_record(
            'installment_management.investment_receipt_journal_id', 'account.journal')
        if preferred and preferred in candidates:
            return preferred, candidates
        return Journal.browse(), candidates

    @api.model
    def create_journal(self, data):
        """Create the missing bank/cash journal. Permission-gated."""
        if not self._can_create_masters():
            raise UserError(_(
                'You do not have permission to create a new bank or cash journal.\n\n'
                'Ask your Administrator or Sales Manager to set up the journal '
                'for "%s", then fetch this invoice again.'
            ) % (self._clean(data.get('bank')) or self._clean(data.get('collection_method')) or _('this payment')))
        jtype = self.journal_type_for(data)
        name = self._clean(data.get('bank')) or (
            _('Cash') if jtype == 'cash' else _('Bank'))
        code = re.sub(r'[^A-Z0-9]', '', name.upper())[:5] or ('CSH' if jtype == 'cash' else 'BNK')
        existing_codes = self.env['account.journal'].sudo().search([
            ('company_id', '=', self.env.company.id)]).mapped('code')
        suffix = 1
        unique_code = code
        while unique_code in existing_codes:
            suffix += 1
            unique_code = '%s%s' % (code[:4], suffix)
        journal = self.env['account.journal'].sudo().create({
            'name': name,
            'code': unique_code,
            'type': jtype,
            'company_id': self.env.company.id,
        })
        _logger.info('A2Z collection: created %s journal %s (%s) for %s',
                     jtype, name, unique_code, self.env.user.login)
        return journal

    # ── the full mapping ──────────────────────────────────────────────────
    @api.model
    def investment_vals(self, data, partner, product, journal):
        """Field values for the investment, straight off the payload.

        These are the API-authoritative fields: funding date, amount, tenure,
        journal and product all come from upstream and are locked on the form.
        """
        vals = {
            'partner_id': partner.id,
            'amount': self._parse_float(data.get('amount')),
            'maryland_voucher': self.env['res.partner'].normalise_voucher(
                data.get('voucher_no') or data.get('voucher')),
            'maryland_source': 'invoice',
            'maryland_customer_id': self.env['investment.record']._normalise_customer_id(
                data.get('customer_id')) or False,
        }
        collection_date = self._parse_date(data.get('collection_date'))
        if collection_date:
            # "here collection date is funding date"
            vals['funding_date'] = collection_date
            vals['start_date'] = collection_date
        tenure = self._parse_int(data.get('investment_tenure'))
        if tenure > 0:
            vals['duration_years'] = tenure
        if product:
            vals['product_id'] = product.id
            project = self.env['investment.record']._get_project_from_investment_product(product)
            if project:
                vals['project_id'] = project.id
        if journal:
            vals['receipt_journal_id'] = journal.id
        if self.journal_type_for(data) == 'bank':
            vals['funding_bank_method'] = 'cheque' if self._clean(data.get('cheque_no')) else 'other'
        return vals

    @api.model
    def is_confirmed_upstream(self, data):
        """"status if confirmed, then system will auto make investment to
        confirm stage"."""
        return self._clean(data.get('status')).lower() in ('confirmed', 'confirm', 'approved')
