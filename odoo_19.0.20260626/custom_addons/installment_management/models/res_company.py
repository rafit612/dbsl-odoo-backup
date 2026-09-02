# -*- coding: utf-8 -*-
"""Per-company accounting configuration for installment_management.

Every setting in this module used to live in `ir.config_parameter`, which is
system-wide. That is fine for a behaviour toggle, and wrong for anything that
names an account, a journal, a partner or a product: those belong to ONE
company. With a single global value, a second company either posted into the
first company's account or fell through to a searched default without anyone
being told.

The nineteen settings below therefore move onto `res.company` (v19.0.2.1.94).
`res.config.settings` shows them as related fields, so the Settings screen
automatically edits whichever company is selected there — the standard Odoo
pattern, and the reason no new UI is needed.

Nothing is lost on upgrade: `_installment_config_record` still falls back to
the old system-wide `ir.config_parameter` value when a company has not been
configured yet, so an existing single-company database keeps resolving exactly
the records it resolves today. What the fallback will NOT do any more is hand
back a record belonging to a different company.
"""
from odoo import fields, models

# ir.config_parameter key -> the res.company field that now holds it.
# Keys are unchanged so already-stored values stay readable as the fallback.
COMPANY_SETTING_FIELDS = {
    'installment_management.administration_payable_account_id':
        'installment_administration_payable_account_id',
    'installment_management.administration_retention_income_account_id':
        'installment_administration_retention_income_account_id',
    'installment_management.agency_payable_account_id':
        'installment_agency_payable_account_id',
    'installment_management.commission_adjustment_expense_account_id':
        'installment_commission_adjustment_expense_account_id',
    'installment_management.commission_adjustment_journal_id':
        'installment_commission_adjustment_journal_id',
    'installment_management.commission_expense_account_id':
        'installment_commission_expense_account_id',
    'installment_management.commission_journal_id':
        'installment_commission_journal_id',
    'installment_management.commission_retention_income_account_id':
        'installment_commission_retention_income_account_id',
    'installment_management.employee_advance_account_id':
        'installment_employee_advance_account_id',
    'installment_management.employee_balance_clearing_account_id':
        'installment_employee_balance_clearing_account_id',
    'installment_management.employee_commission_payable_account_id':
        'installment_employee_commission_payable_account_id',
    'installment_management.investment_liability_account_id':
        'installment_investment_liability_account_id',
    'installment_management.investment_receipt_journal_id':
        'installment_investment_receipt_journal_id',
    'installment_management.investor_royalty_payable_account_id':
        'installment_investor_royalty_payable_account_id',
    'installment_management.royalty_expense_account_id':
        'installment_royalty_expense_account_id',
    'installment_management.royalty_payment_journal_id':
        'installment_royalty_payment_journal_id',
    'installment_management.unallocated_incharge_payable_account_id':
        'installment_unallocated_incharge_payable_account_id',
    'installment_management.unsettled_agency_partner_id':
        'installment_unsettled_agency_partner_id',
    'installment_management.maryland_default_product_id':
        'installment_maryland_default_product_id',
}


class ResCompany(models.Model):
    _inherit = 'res.company'

    # ── Commission posting ────────────────────────────────────────────
    installment_commission_journal_id = fields.Many2one(
        'account.journal', string='Commission Purchase Journal',
        domain="[('type', '=', 'purchase'), ('company_id', '=', id)]")
    installment_commission_expense_account_id = fields.Many2one(
        'account.account', string='Commission Expense Account',
        domain="[('account_type', '=', 'expense'), ('active', '=', True)]")
    installment_employee_commission_payable_account_id = fields.Many2one(
        'account.account', string='Employee Commission Payable Account')
    installment_employee_balance_clearing_account_id = fields.Many2one(
        'account.account', string='Employee Balance Clearing Account')
    installment_employee_advance_account_id = fields.Many2one(
        'account.account', string='Employee Advances Account')
    installment_commission_adjustment_journal_id = fields.Many2one(
        'account.journal', string='Balance Adjustment Journal',
        domain="[('type', '=', 'general'), ('company_id', '=', id)]")
    installment_commission_adjustment_expense_account_id = fields.Many2one(
        'account.account', string='Employee Adjustment Expense Account')

    # ── Investment amount split ───────────────────────────────────────
    installment_agency_payable_account_id = fields.Many2one(
        'account.account', string='Agency Payable Account')
    installment_commission_retention_income_account_id = fields.Many2one(
        'account.account', string='Agency Retention Income Account')
    installment_administration_payable_account_id = fields.Many2one(
        'account.account', string='Administration Payable Account')
    installment_administration_retention_income_account_id = fields.Many2one(
        'account.account', string='Administration Retention Income Account')
    installment_unallocated_incharge_payable_account_id = fields.Many2one(
        'account.account', string='Unallocated In-charge Payable Account')
    installment_unsettled_agency_partner_id = fields.Many2one(
        'res.partner', string='Default Agency Partner')

    # ── Investment / royalty ──────────────────────────────────────────
    installment_investment_liability_account_id = fields.Many2one(
        'account.account', string='Investment Liability / Income Account')
    installment_investment_receipt_journal_id = fields.Many2one(
        'account.journal', string='Investment Receipt Journal',
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', id)]")
    installment_royalty_expense_account_id = fields.Many2one(
        'account.account', string='Royalty Expense Account')
    installment_royalty_payment_journal_id = fields.Many2one(
        'account.journal', string='Royalty Payment Journal',
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', id)]")
    installment_investor_royalty_payable_account_id = fields.Many2one(
        'account.account', string='Investor Royalty Payable Account')

    # ── External sync ─────────────────────────────────────────────────
    installment_maryland_default_product_id = fields.Many2one(
        'product.product', string='Default Investment Product')

    # ──────────────────────────────────────────────────────────────────

    def _belongs_to_company(self, record):
        """Is `record` usable by this company?

        Two shapes exist in Odoo 19 and both have to be handled: `account.account`
        is shared through `company_ids` (many2many), while journals, partners and
        products carry a single `company_id`. A record with no company at all is
        shared by everyone — that is Odoo's own convention, not an assumption.
        """
        self.ensure_one()
        if not record:
            return False
        if 'company_ids' in record._fields:
            companies = record.company_ids
            return not companies or self in companies
        if 'company_id' in record._fields:
            return not record.company_id or record.company_id == self
        return True

    def _installment_config_record(self, key, model_name):
        """Resolve one accounting setting for THIS company.

        Order: the company's own field, then the legacy system-wide
        ir.config_parameter value — and the legacy value only if the record it
        names actually belongs to this company. Returns an empty recordset when
        nothing applies, which every caller already handles by falling back to
        its own per-company search.
        """
        self.ensure_one()
        Model = self.env[model_name]
        field_name = COMPANY_SETTING_FIELDS.get(key)
        if field_name and field_name in self._fields:
            record = self[field_name]
            if record and self._belongs_to_company(record):
                return record
        value = self.env['ir.config_parameter'].sudo().get_param(key)
        if not value:
            return Model.browse()
        try:
            record = Model.browse(int(value)).exists()
        except (TypeError, ValueError):
            return Model.browse()
        if record and not self._belongs_to_company(record):
            # Configured globally, but it is another company's account or
            # journal. Refusing it here is the whole point: posting into it
            # would put this company's money in another company's books.
            return Model.browse()
        return record
