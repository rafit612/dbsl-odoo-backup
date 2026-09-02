# -*- coding: utf-8 -*-
"""
Maryland Mother-Software API Integration
=========================================
On-demand customer lookup against the client's external "mother software"
(app.marylandhomesltd.com). Triggered manually from the Investment Record
form (Maryland Customer ID field + Fetch button) — there is no background
discovery cron, because the API only supports single customer_id lookup
(no list/all-customers endpoint exists on the client's side).

Flow: admin types the external Customer ID -> POST to the API -> the
returned payload creates/updates a res.partner (matched by
maryland_customer_id, never duplicated) and finds-or-creates a
project.project (auto-created projects are flagged "Pending Review" and
cannot be used to confirm an investment until an admin approves them).
"""

import logging
import re

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression

_logger = logging.getLogger(__name__)

DEFAULT_API_URL = 'https://app.marylandhomesltd.com/api/get-investment.php'
# Invoice/voucher lookup — a DIFFERENT endpoint from the customer lookup, and it
# takes `voucher`, not `invoice` or `customer_id`.
DEFAULT_COLLECTION_API_URL = 'https://app.marylandhomesltd.com/api/get-collection.php'
VOUCHER_PREFIX = 'INSV-'
VOUCHER_DIGITS = 6


class ResPartnerMarylandSync(models.Model):
    _inherit = 'res.partner'

    # Base res.partner only searches complete_name/email/ref/vat/company_registry
    # (no phone, no our custom field) — add both so typing a mobile number or
    # the Maryland Customer ID in any partner_id picker finds an already-synced
    # contact directly, without needing an API call.
    _rec_names_search = ['complete_name', 'email', 'ref', 'vat', 'company_registry',
                          'phone', 'maryland_customer_id']

    maryland_customer_id = fields.Char(
        string='Maryland Customer ID', copy=False, index=True,
        help='External customer ID from the Maryland mother software. '
             'Used to avoid creating duplicate contacts on re-sync.',
    )
    maryland_last_synced = fields.Datetime(string='Maryland Last Synced', copy=False)
    fathers_name = fields.Char(string="Father's Name")
    mothers_name = fields.Char(string="Mother's Name")
    present_address = fields.Char(string='Present Address')
    permanent_address = fields.Char(string='Permanent Address')
    nid = fields.Char(string='NID')
    occupation = fields.Char(string='Occupation')
    date_of_birth = fields.Date(string='Date of Birth')
    religion = fields.Char(string='Religion')
    nationality = fields.Char(string='Nationality')
    district = fields.Char(string='District')
    # Standard Bangladeshi KYC alongside father's and mother's name. The A2Z
    # customer master carries these as xnoname / xnorelation ("Wife", "Son",
    # "Husband"), and they had nowhere to land until now.
    nominee_name = fields.Char(string='Nominee')
    nominee_relation = fields.Char(string='Nominee Relation')

    _sql_constraints = [
        ('maryland_customer_id_uniq', 'unique(maryland_customer_id)',
         'This Maryland Customer ID is already linked to another contact.'),
    ]

    @api.model
    def _maryland_api_config(self):
        ICP = self.env['ir.config_parameter'].sudo()
        enabled = ICP.get_param('installment_management.maryland_api_enabled', 'True') == 'True'
        base_url = ICP.get_param('installment_management.maryland_api_url', DEFAULT_API_URL)
        secret_key = ICP.get_param('installment_management.maryland_api_secret_key', '')
        return {'enabled': enabled, 'base_url': base_url, 'secret_key': secret_key}

    @api.model
    def _maryland_collection_api_config(self):
        ICP = self.env['ir.config_parameter'].sudo()
        enabled = ICP.get_param('installment_management.maryland_api_enabled', 'True') == 'True'
        base_url = ICP.get_param('installment_management.maryland_collection_api_url',
                                 DEFAULT_COLLECTION_API_URL)
        secret_key = ICP.get_param('installment_management.maryland_api_secret_key', '')
        return {'enabled': enabled, 'base_url': base_url, 'secret_key': secret_key}

    @api.model
    def normalise_voucher(self, value):
        """Turn whatever the user typed into the exact voucher the API accepts.

        Verified against the live endpoint: it does NOT normalise anything
        itself. "1323", "001323", "INSV1323" and "INSV-1323" all come back with
        an empty result; only "INSV-001323" matches (case-insensitively). So
        accepting "invoice with or without prefix" has to be done here —
        digits are extracted and re-padded to the canonical form.
        """
        raw = (value or '').strip().upper()
        if not raw:
            return ''
        digits = re.sub(r'\D', '', raw)
        if not digits:
            return raw          # nothing numeric — hand it over untouched
        # Strip leading zeros before re-padding, so "1323", "001323" and
        # "00001323" all land on the same canonical voucher. zfill never
        # truncates, so a genuine 7-digit voucher survives intact.
        digits = digits.lstrip('0') or '0'
        return '%s%s' % (VOUCHER_PREFIX, digits.zfill(VOUCHER_DIGITS))

    @api.model
    def _maryland_fetch_collection_payload(self, voucher):
        """Look one collection/invoice up in the mother software.

        Returns the single row dict, or raises UserError with something the
        user can act on.
        """
        voucher = self.normalise_voucher(voucher)
        if not voucher:
            raise UserError(_('Enter the invoice / voucher number first.'))

        config = self._maryland_collection_api_config()
        if not config['enabled']:
            raise UserError(_('A2Z API sync is disabled in Settings.'))
        if not config['base_url'] or not config['secret_key']:
            raise UserError(_(
                'A2Z API URL / Secret Key is not configured. '
                'Set it in Settings > Installment Management.'))

        try:
            response = requests.get(
                config['base_url'],
                params={'secret_key': config['secret_key'], 'voucher': voucher},
                timeout=20,
            )
        except requests.exceptions.RequestException as exc:
            _logger.warning('A2Z collection lookup failed for %s: %s', voucher, exc)
            raise UserError(_('Could not reach the A2Z software: %s') % exc)

        if response.status_code != 200:
            raise UserError(_(
                'A2Z software returned HTTP %(code)s for invoice %(voucher)s.'
            ) % {'code': response.status_code, 'voucher': voucher})

        try:
            payload = response.json()
        except ValueError:
            raise UserError(_('A2Z software returned an invalid (non-JSON) response.'))

        if not payload.get('success'):
            raise UserError(_(
                'A2Z software error for invoice %(voucher)s: %(msg)s'
            ) % {'voucher': voucher, 'msg': payload.get('message') or _('Unknown error')})

        rows = payload.get('data') or []
        if not rows:
            # NOTE: a missing voucher comes back as success=true with an EMPTY
            # data array, not as success=false. Checking only `success` would
            # treat a wrong invoice number as a successful fetch of nothing.
            raise UserError(_(
                'Invoice "%(voucher)s" was not found in the A2Z software.\n\n'
                'Check the number, or register the collection in the A2Z panel '
                'first. You can type it with or without the prefix — "1323" and '
                '"INSV-001323" are both understood.'
            ) % {'voucher': voucher})

        return rows[0]

    @api.model
    def _maryland_fetch_customer_payload(self, customer_id):
        """POST lookup against the mother software. Returns the single
        customer dict from the response's `data` array, or raises UserError
        with a clear message on any failure (never a raw traceback to the
        end user — this is called from a form button)."""
        customer_id = (customer_id or '').strip()
        if not customer_id:
            raise UserError(_('Enter a Maryland Customer ID first.'))

        config = self._maryland_api_config()
        if not config['enabled']:
            raise UserError(_('Maryland API sync is disabled in Settings.'))
        if not config['base_url'] or not config['secret_key']:
            raise UserError(_(
                'Maryland API URL / Secret Key is not configured. '
                'Set it in Settings > Installment Management.'
            ))

        try:
            response = requests.post(
                config['base_url'],
                headers={'X-Secret-Key': config['secret_key']},
                data={'customer_id': customer_id},
                timeout=15,
            )
        except requests.exceptions.RequestException as exc:
            _logger.warning('Maryland API request failed for customer_id=%s: %s', customer_id, exc)
            raise UserError(_('Could not reach the Maryland API: %s') % exc)

        if response.status_code != 200:
            raise UserError(_(
                'Maryland API returned HTTP %s for customer_id %s.'
            ) % (response.status_code, customer_id))

        try:
            payload = response.json()
        except ValueError:
            raise UserError(_('Maryland API returned an invalid (non-JSON) response.'))

        if not payload.get('success'):
            raise UserError(_(
                'Maryland API error for customer_id %s: %s'
            ) % (customer_id, payload.get('message') or _('Unknown error')))

        rows = payload.get('data') or []
        if not rows:
            raise UserError(_('No customer found on the Maryland system for ID "%s".') % customer_id)

        return rows[0]

    @api.model
    def maryland_fuzzy_search(self, query, limit=8):
        """Word-by-word contact search for the Maryland lookup widget.
        Plain ilike substring matching fails on real-world name entry
        quirks — e.g. typing "Md .Almas ali" (stray space before the
        period) won't substring-match a contact actually stored as
        "Md. Almas Ali". Splitting on whitespace/punctuation and requiring
        each word to appear somewhere (in any order) fixes that, matching
        how people actually expect name search to behave."""
        tokens = [t for t in re.split(r'[\s.,]+', (query or '').strip()) if t]
        if not tokens:
            return []
        token_domains = [
            expression.OR([
                [('name', 'ilike', token)],
                [('phone', 'ilike', token)],
                [('maryland_customer_id', 'ilike', token)],
            ])
            for token in tokens
        ]
        partners = self.search(expression.AND(token_domains), limit=limit)
        return [(p.id, p.display_name) for p in partners]

    @api.model
    def _maryland_upsert_from_payload(self, data):
        """Create-or-update a res.partner from one API row, matched by
        maryland_customer_id so a re-fetch never creates a duplicate
        contact — it just refreshes the existing one.

        Runs with sudo() deliberately. A salesperson is allowed to LOOK UP a
        customer ID but is not a contact manager, and the whole point of the
        feature is that the contact gets saved when it is missing. The
        elevation is narrow and safe because the user authors none of this
        data: every value comes from the A2Z mother software, keyed by the
        customer ID they typed, and the write target is matched on that same
        ID. A user cannot invent or edit an arbitrary contact through this
        path — they can only cause Odoo to mirror a customer that already
        exists upstream.
        """
        customer_id = data.get('customer_id')
        Partner = self.sudo()
        partner = Partner.search([('maryland_customer_id', '=', customer_id)], limit=1)

        vals = self._maryland_partner_vals(data)
        if partner:
            partner.write(vals)
            partner.message_post(body=_('Refreshed from Maryland API by %s.') % self.env.user.name)
        else:
            partner = Partner.create(vals)
            partner.message_post(body=_(
                'Created from Maryland API by %(user)s (Customer ID: %(cid)s).'
            ) % {'user': self.env.user.name, 'cid': customer_id})
        return partner

    def action_fetch_from_maryland(self):
        """Refresh THIS contact from the A2Z mother software.

        The counterpart to the fetch on the investment plan: for an existing
        contact that already has (or has just been given) a Customer ID, this
        pulls the customer's details — father's/mother's name, NID, addresses,
        occupation, religion, nationality, district, date of birth — onto the
        record. That is how a legacy contact created before the integration
        gets its extra information filled in.
        """
        self.ensure_one()
        customer_id = (self.maryland_customer_id or '').strip().upper()
        if not customer_id:
            raise UserError(_(
                'Enter the Customer ID first, then press Fetch from A2Z.'))
        try:
            data = self._maryland_fetch_customer_payload(customer_id)
        except UserError as exc:
            raise UserError(_(
                'No customer with ID "%(cid)s" exists in the A2Z mother software.\n\n'
                'Please register the customer from the A2Z panel first.\n\n'
                '(Lookup detail: %(err)s)'
            ) % {'cid': customer_id, 'err': str(exc)})
        # Write onto THIS record rather than going through the upsert, which
        # matches on customer_id and would otherwise update a different contact
        # if two records somehow carried the same ID.
        vals = self._maryland_partner_vals(data)
        vals.pop('maryland_customer_id', None)
        self.sudo().write(vals)
        self.message_post(body=_(
            'Customer details refreshed from A2Z (Customer ID: %(cid)s) by %(user)s.'
        ) % {'cid': customer_id, 'user': self.env.user.name})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Fetched from A2Z'),
                'message': _('%s has been updated from the mother software.') % self.display_name,
                'type': 'success',
                'sticky': False,
            },
        }

    @api.model
    def _maryland_partner_vals(self, data):
        def _s(key):
            val = data.get(key)
            return val.strip() if isinstance(val, str) else (val or False)

        vals = {
            'maryland_customer_id': _s('customer_id'),
            'name': _s('name') or _s('customer_id'),
            'phone': _s('mobile') or _s('contact'),
            'email': _s('email') or False,
            'city': _s('city'),
            'district': _s('district'),
            'nationality': _s('nationality'),
            'fathers_name': _s('fathers_name'),
            'mothers_name': _s('mothers_name'),
            'present_address': _s('present_address'),
            'permanent_address': _s('permanent_address'),
            'street': _s('present_address'),
            'nid': _s('nid'),
            'occupation': _s('occupation'),
            'religion': _s('religion'),
            'maryland_last_synced': fields.Datetime.now(),
            'customer_rank': 1,
        }
        dob = _s('dob')
        if dob:
            vals['date_of_birth'] = dob
        return vals


class ProjectProjectMarylandSync(models.Model):
    _inherit = 'project.project'

    maryland_auto_created = fields.Boolean(
        string='Auto-Created (Maryland API)', copy=False,
        help='This project was auto-created from a Maryland API fetch, not entered manually.',
    )
    maryland_pending_review = fields.Boolean(
        string='Pending Admin Review', copy=False,
        help='An investment referencing this project cannot be confirmed until an '
             'admin reviews and approves it (Confirm Project button).',
    )

    @api.model
    def _maryland_find_or_create_project(self, project_name):
        project_name = (project_name or '').strip()
        if not project_name:
            return self.browse()
        project = self.search([('name', '=', project_name)], limit=1)
        if project:
            return project
        project = self.create({
            'name': project_name,
            'maryland_auto_created': True,
            'maryland_pending_review': True,
        })
        project.message_post(body=_(
            'Auto-created from a Maryland API fetch. Review and confirm before '
            'this project can be used to confirm an investment.'
        ))
        return project

    def action_maryland_confirm_review(self):
        self.write({'maryland_pending_review': False})
        self.message_post(body=_('Project reviewed and confirmed by %s.') % self.env.user.name)
