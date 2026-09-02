# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.osv import expression
from odoo.tools import email_normalize
import logging

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Makes the code match in Odoo's own generic search paths as well, not
    # only through the name_search override below.
    _rec_names_search = ['complete_name', 'email', 'ref', 'vat',
                         'company_registry', 'customer_code']

    customer_code = fields.Char(
        string='Customer ID',
        index=True, copy=False, readonly=True,
        help='Unique ID issued when the contact is created (A2Z + year + month '
             '+ a running number, e.g. A2Z202610201). Searchable anywhere a '
             'customer or investor is picked, and printed on their paperwork.',
    )

    _customer_code_uniq = models.Constraint(
        'unique (customer_code)',
        'This Customer ID is already used by another contact.',
    )

    @api.model
    def _next_customer_code(self):
        return self.env['ir.sequence'].sudo().next_by_code('res.partner.customer.code')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Only real contacts get an ID. An address line under a company
            # ('invoice'/'delivery'/'private') is not a customer in its own
            # right, and issuing codes for those would make the numbering
            # meaningless. Never overwrite one supplied by an import.
            if not vals.get('customer_code') and vals.get('type', 'contact') == 'contact':
                code = self._next_customer_code()
                if code:
                    vals['customer_code'] = code
        return super().create(vals_list)

    @api.model
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        """Widen customer search: also match a customer via their REFERRING
        AGENT's mobile, work phone, or Agent ID (cross-checks
        investment.record.referrer_employee_id and installment.plan.employee_id).
        Never narrows the normal name/phone/email match; only adds results."""
        base_pairs = super().name_search(name=name, domain=domain, operator=operator, limit=limit)
        if not name:
            return base_pairs

        # Customer ID first: typing A2Z202610201 into ANY partner picker
        # (investor, customer, royalty, withdrawal) must find that contact.
        # Merged into the base result rather than replacing it, so the normal
        # name/phone/email matches are never lost.
        base_ids = {pid for pid, _dn in base_pairs}
        code_domain = expression.AND([
            [('customer_code', operator, name)], list(domain or [])])
        for partner in self.search(code_domain, limit=limit):
            if partner.id not in base_ids:
                base_pairs.append((partner.id, partner.display_name))
                base_ids.add(partner.id)

        if len(base_pairs) >= limit:
            return base_pairs

        Employee = self.env['hr.employee']
        agent_fields = ['mobile_phone', 'work_phone']
        if self.env.user.has_group('hr.group_hr_user') and 'legacy_agent_code' in Employee._fields:
            agent_fields.append('legacy_agent_code')
        agent_domain = expression.OR([[(fname, operator, name)] for fname in agent_fields])
        agents = Employee.search(agent_domain)
        if not agents:
            return base_pairs

        # sudo(): only used to derive a set of partner IDs from the agent match —
        # never exposes investment/plan field values to the caller — so a plain
        # sales user without Investment/Installment access can still find a
        # customer this way, same as they could by typing the customer's own name.
        referred_partner_ids = set(
            self.env['investment.record'].sudo().search([('referrer_employee_id', 'in', agents.ids)])
            .mapped('partner_id').ids
            + self.env['installment.plan'].sudo().search([('employee_id', 'in', agents.ids)])
            .mapped('partner_id').ids
        )
        referred_partner_ids -= base_ids
        if not referred_partner_ids:
            return base_pairs

        extra_domain = expression.AND([[('id', 'in', list(referred_partner_ids))], list(domain or [])])
        extra_partners = self.search(extra_domain, limit=max(limit - len(base_pairs), 0))
        return base_pairs + [(p.id, p.display_name) for p in extra_partners]

    installment_plan_ids = fields.One2many(
        'installment.plan',
        'partner_id',
        string='Installment Plans'
    )
    installment_plan_count = fields.Integer(
        string='Plan Count',
        compute='_compute_installment_plan_count'
    )

    # Portal Auto-Creation Fields (Phase 4)
    auto_portal_created = fields.Boolean(
        string='Portal Auto-Created',
        default=False,
        help='Portal user was automatically created by the system'
    )
    portal_created_from = fields.Selection([
        ('customer', 'Customer (Installment Plan)'),
        ('employee', 'Employee (Commission)'),
        ('manual', 'Manual'),
    ], string='Portal Creation Source', readonly=True)

    portal_creation_date = fields.Datetime(
        string='Portal Created On',
        readonly=True,
        help='Date when portal access was automatically created'
    )
    investor_transfer_permission = fields.Selection([
        ('project', 'Use Project/Product Rule'),
        ('allow', 'Always Allow'),
        ('block', 'Block'),
    ], string='Investor Transfer Permission', default='project',
       help='Customer-specific override for investor-visible investment transfers.')

    @api.depends('installment_plan_ids')
    def _compute_installment_plan_count(self):
        for partner in self:
            partner.installment_plan_count = len(partner.installment_plan_ids)

    def action_view_installment_plans(self):
        """View installment plans for this customer"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Plans'),
            'res_model': 'installment.plan',
            'domain': [('partner_id', '=', self.id)],
            'view_mode': 'list,form,kanban',
            'context': {'default_partner_id': self.id},
            'target': 'current',
        }

    # ── A2Z invoices held by this customer ───────────────────────────────
    a2z_invoice_count = fields.Integer(
        string='A2Z Invoices', compute='_compute_a2z_invoice_count')
    investment_voucher_search = fields.Char(
        string='A2Z Invoice', store=False, search='_search_investment_voucher',
        help='Search-only: finds the customer by the invoice/voucher number of '
             'any of their investments.')

    def _compute_a2z_invoice_count(self):
        counts = {}
        if self.ids:
            grouped = self.env['investment.record']._read_group(
                [('partner_id', 'in', self.ids), ('maryland_voucher', '!=', False)],
                groupby=['partner_id'], aggregates=['__count'])
            counts = {partner.id: count for partner, count in grouped}
        for partner in self:
            partner.a2z_invoice_count = counts.get(partner.id, 0)

    @api.model
    def _search_investment_voucher(self, operator, value):
        """Let a voucher typed in the Contacts search find its customer.

        The employee knows the invoice number, not necessarily the customer —
        so searching contacts by voucher has to reach through the investments.
        """
        if operator in ('=', 'ilike', 'like', '=like', '=ilike') and isinstance(value, str):
            value = self.env['res.partner'].normalise_voucher(value) or value
        investments = self.env['investment.record'].sudo().search(
            [('maryland_voucher', operator, value)])
        return [('id', 'in', investments.mapped('partner_id').ids)]

    def action_view_a2z_invoices(self):
        """The invoice list behind the smart button."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('A2Z Invoices — %s') % self.display_name,
            'res_model': 'investment.record',
            'domain': [('partner_id', '=', self.id), ('maryland_voucher', '!=', False)],
            'view_mode': 'list,form',
            'context': {'default_partner_id': self.id, 'search_default_group_by_voucher': 0},
            'target': 'current',
        }

    amount_split_count = fields.Integer(compute='_compute_amount_split_count')

    def _compute_amount_split_count(self):
        Split = self.env['investment.amount.split'].sudo()
        for partner in self:
            partner.amount_split_count = Split.search_count([
                ('partner_id', '=', partner.id),
            ])

    def action_view_amount_splits(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Amount Splits — %s') % self.name,
            'res_model': 'investment.amount.split',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)],
        }

    # ========================================================================
    # INVESTOR ROYALTY BALANCE (Royalty Withdraw page)
    # ========================================================================

    investment_ids = fields.One2many(
        'investment.record', 'partner_id', string='Investments',
    )
    royalty_accrued = fields.Monetary(
        string='Royalty Accrued', compute='_compute_royalty_balance',
        currency_field='royalty_currency_id',
        help='Total royalty credited to this investor on the Investor Royalty '
             'Payable account (posted royalty payments).',
    )
    royalty_withdrawn = fields.Monetary(
        string='Royalty Withdrawn', compute='_compute_royalty_balance',
        currency_field='royalty_currency_id',
    )
    royalty_ready = fields.Monetary(
        string='Royalty Ready', compute='_compute_royalty_balance',
        currency_field='royalty_currency_id',
        help='Accrued minus withdrawn — what the investor can collect right now.',
    )
    royalty_periods_remaining = fields.Integer(
        string='Royalties Remaining', compute='_compute_royalty_balance',
        help='Future royalty schedule periods of this investor not yet paid.',
    )
    royalty_withdrawal_count = fields.Integer(compute='_compute_royalty_balance')
    royalty_currency_id = fields.Many2one(
        'res.currency', compute='_compute_royalty_balance',
    )

    def _get_royalty_payable_account(self, company=None):
        """v19.0.2.1.94: resolved per company. `company` defaults to the
        active one; _get_royalty_payable_balance passes the company it is
        actually reporting on, so an investor's balance in company A is read
        from company A's payable account."""
        company = company or self.env.company
        return company._installment_config_record(
            'installment_management.investor_royalty_payable_account_id', 'account.account')

    def _get_royalty_payable_balance(self, company=None):
        """Ledger truth: payable credits − debits for this investor."""
        self.ensure_one()
        # v19.0.2.1.94: read the payable account of the company being reported
        # on, not whichever company the reader happens to have active.
        account = self._get_royalty_payable_account(company)
        if not account:
            return 0.0
        domain = [
            ('account_id', '=', account.id),
            ('partner_id', '=', self.id),
            ('parent_state', '=', 'posted'),
        ]
        if company:
            domain.append(('company_id', '=', company.id))
        result = self.env['account.move.line'].sudo()._read_group(
            domain, aggregates=['credit:sum', 'debit:sum'])
        credit, debit = result[0] if result else (0.0, 0.0)
        return (credit or 0.0) - (debit or 0.0)

    def _compute_royalty_balance(self):
        account = self._get_royalty_payable_account()
        AML = self.env['account.move.line'].sudo()
        RoyaltyLine = self.env['investment.royalty.line'].sudo()
        Withdrawal = self.env['investment.royalty.withdrawal'].sudo()
        currency = self.env.company.currency_id
        for partner in self:
            partner.royalty_currency_id = currency
            credit = debit = 0.0
            if account:
                result = AML._read_group([
                    ('account_id', '=', account.id),
                    ('partner_id', '=', partner.id),
                    ('parent_state', '=', 'posted'),
                ], aggregates=['credit:sum', 'debit:sum'])
                credit, debit = result[0] if result else (0.0, 0.0)
            partner.royalty_accrued = credit or 0.0
            partner.royalty_withdrawn = debit or 0.0
            partner.royalty_ready = (credit or 0.0) - (debit or 0.0)
            partner.royalty_periods_remaining = RoyaltyLine.search_count([
                ('partner_id', '=', partner.id),
                ('active', '=', True),
                ('state', 'in', ('pending', 'due')),
            ])
            partner.royalty_withdrawal_count = Withdrawal.search_count([
                ('partner_id', '=', partner.id),
            ])

    def action_view_royalty_withdrawals(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Royalty Withdrawals — %s') % self.name,
            'res_model': 'investment.royalty.withdrawal',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def action_withdraw_royalty(self):
        """Open a prefilled withdrawal for this investor's full ready balance."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Royalty Withdrawal — %s') % self.name,
            'res_model': 'investment.royalty.withdrawal',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_partner_id': self.id,
                'default_amount': self._get_royalty_payable_balance(),
            },
        }

    # ========================================================================
    # PORTAL AUTO-CREATION METHODS (Phase 4)
    # ========================================================================

    def _create_portal_user_auto(self, source='customer'):
        """
        Automatically create portal user for partner

        Args:
            source: 'customer' or 'employee'

        Returns:
            res.users record or False

        Logic:
            - Skip if already has user account (internal or portal)
            - Skip if already auto-created
            - Skip if no valid email
            - Skip if feature disabled in settings
            - Create portal user via Odoo wizard
            - Send email invitation (Odoo default)
            - Send SMS invitation (custom)
        """
        self.ensure_one()

        # Check 1: Already has user? SKIP (no duplicates)
        if self.user_ids:
            _logger.info(
                f"Partner '{self.name}' (ID: {self.id}) already has user account - "
                f"skipping portal creation"
            )
            return False

        # Removed old Check 2: Don't check flag - only check if actual user exists (line 86)
        # If flag is True but user doesn't exist (failed creation), we should retry!

        # Check 2: Valid email?
        email = email_normalize(self.email)
        if not email:
            _logger.warning(
                f"Partner '{self.name}' (ID: {self.id}) has no valid email - "
                f"cannot create portal"
            )
            return False

        # Check 3: Feature enabled in settings?
        ICP = self.env['ir.config_parameter'].sudo()
        auto_portal_enabled = ICP.get_param(
            'installment_management.enable_auto_portal_creation',
            'True'
        )

        if auto_portal_enabled != 'True':
            _logger.info("Auto portal creation disabled in settings - skipping")
            return False

        try:
            # Create portal user using Odoo's portal wizard
            _logger.info(
                f"Creating portal user for '{self.name}' (ID: {self.id}) "
                f"from source: {source}"
            )

            # Create wizard
            wizard = self.env['portal.wizard'].sudo().create({
                'partner_ids': [(4, self.id)]
            })

            # Get wizard user for this partner
            wizard_user = wizard.user_ids.filtered(lambda u: u.partner_id == self)

            if not wizard_user:
                _logger.error(f"Failed to create wizard user for partner {self.id}")
                return False

            # Grant portal access (this sends email invitation)
            wizard_user.action_grant_access()

            _logger.info(
                f"Portal user created successfully for '{self.name}' (ID: {self.id})"
            )

            # Send SMS invitation (if enabled)
            sms_enabled = ICP.get_param(
                'installment_management.enable_portal_sms_invitation',
                'True'
            )

            if sms_enabled == 'True':
                self._send_portal_invitation_sms()

            # Mark as auto-created
            self.sudo().write({
                'auto_portal_created': True,
                'portal_created_from': source,
                'portal_creation_date': fields.Datetime.now(),
            })

            # Return created user
            return self.user_ids[0] if self.user_ids else False

        except Exception as e:
            _logger.error(
                f"Error creating portal user for '{self.name}' (ID: {self.id}): {str(e)}"
            )
            return False

    def _send_portal_invitation_sms(self):
        """
        Send SMS invitation when portal user is created

        Uses template from settings or default template
        """
        self.ensure_one()

        # Check phone field (in Odoo 19, it's 'phone' not 'mobile')
        if not self.phone or not self.user_ids:
            _logger.warning(
                f"Cannot send portal SMS to '{self.name}' (ID: {self.id}): "
                f"Phone: {self.phone}, User IDs: {len(self.user_ids)}"
            )
            return False

        try:
            # Get SMS template from settings
            ICP = self.env['ir.config_parameter'].sudo()
            sms_template = ICP.get_param(
                'installment_management.portal_sms_template',
                None
            )

            if not sms_template:
                # Default SMS template
                sms_template = '''Welcome {customer_name}!

You now have access to our customer portal.

View your installment plans and payments:
{portal_url}

Set your password:
{signup_url}

- {company_name}'''

            # Get portal URLs
            user = self.user_ids[0]
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')

            # Prepare signup token and get proper signup URL
            # Use Odoo's built-in method to generate signup URL with token
            self.sudo().signup_prepare(signup_type='signup')

            # Get the signup URL using Odoo's method
            signup_url_dict = self.sudo().with_context(signup_valid=True)._get_signup_url_for_action()
            signup_url = signup_url_dict.get(self.id, f"{base_url}/web/login")

            portal_url = f"{base_url}/my"

            # Format SMS message
            sms_message = sms_template.format(
                customer_name=self.name,
                partner_name=self.name,
                portal_url=portal_url,
                signup_url=signup_url,
                email=self.email or '',
                company_name=self.env.company.name,
                plan_name='',  # Will be set by installment plan if available
            )

            # Actually send the SMS through Odoo's SMS gateway, then log it.
            self._message_sms(
                body=sms_message,
                partner_ids=self.ids,
            )

            sms_log = self.env['installment.sms.log'].create({
                'partner_id': self.id,
                'phone_number': self.phone,  # Use phone_number field in SMS log
                'message': sms_message,
                'sms_type': 'portal_invitation',
                'state': 'sent',
                'sent_date': fields.Datetime.now(),
            })

            _logger.info(
                f"Portal invitation SMS sent to '{self.name}' (ID: {self.id}) "
                f"at {self.phone} with signup URL: {signup_url}"
            )

            return sms_log

        except Exception as e:
            _logger.error(
                f"Error sending portal invitation SMS to '{self.name}': {str(e)}"
            )
            import traceback
            _logger.error(traceback.format_exc())
            return False
