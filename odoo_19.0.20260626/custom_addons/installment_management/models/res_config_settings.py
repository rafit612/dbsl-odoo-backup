# -*- coding: utf-8 -*-

from odoo import fields, models, api, _
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    installment_industry_type = fields.Selection([
        ('land', 'Land'),
        ('real_estate', 'Real Estate/Housing'),
        ('shop', 'Shop'),
        ('loan', 'Loan'),
        ('finance', 'Finance'),
        ('employee_loan', 'Employee Loan'),
        ('others', 'Others'),
    ], string='Industry Type',
       config_parameter='installment_management.industry_type',
       help='Select the industry type to customize document structure and form fields')

    enable_first_year_royalty = fields.Boolean(
        string='Different Royalty Rate for First Year',
        config_parameter='installment_management.enable_first_year_royalty',
        help='ON: each real-estate project can declare a separate FIRST-YEAR royalty '
             'percentage for investors. Year 1 pays that rate; year 2 onward pays the '
             "project's normal royalty rate.\n"
             'OFF (default): every year pays the normal royalty rate, exactly as before. '
             'Already-confirmed investments never change either way — the rate is frozen '
             'onto each investment when it is confirmed.',
    )

    maryland_api_enabled = fields.Boolean(
        string='Enable Maryland API Sync',
        config_parameter='installment_management.maryland_api_enabled',
        default=True,
        help='Turn off to block all "Fetch from Maryland" lookups (Investment form).',
    )
    maryland_api_url = fields.Char(
        string='Maryland API URL',
        config_parameter='installment_management.maryland_api_url',
        default='https://app.marylandhomesltd.com/api/get-investment.php',
        help='Base URL of the mother-software customer/investment lookup endpoint.',
    )
    maryland_api_secret_key = fields.Char(
        string='Maryland API Secret Key',
        config_parameter='installment_management.maryland_api_secret_key',
        help='Sent as the X-Secret-Key header on every lookup request.',
    )

    maryland_collection_api_url = fields.Char(
        string='Invoice Lookup URL',
        config_parameter='installment_management.maryland_collection_api_url',
        default='https://app.marylandhomesltd.com/api/get-collection.php',
        help='Endpoint for the invoice/voucher lookup. Takes ?secret_key=&voucher=.',
    )
    maryland_default_product_id = fields.Many2one(
        'product.product',
        string='Default Investment Product',
        domain="[('product_tmpl_id.is_investment_product', '=', True)]",
        related='company_id.installment_maryland_default_product_id', readonly=False,
        help='Used when the A2Z collection type does not match an investment '
             'product by name. A2Z sends one collection type for the whole '
             'product line ("Investment Collection"), so without this the fetch '
             'asks the user to pick a product every single time.',
    )
    require_invoice_number = fields.Boolean(
        string='Invoice Number Mandatory',
        config_parameter='installment_management.require_invoice_number',
        help='Every investment must carry an A2Z invoice number before it can '
             'be confirmed. On by default whenever the invoice lookup is '
             'configured and selected as the lookup method.',
    )
    maryland_lookup_mode = fields.Selection([
        ('invoice', 'Get by Invoice / Voucher'),
        ('contact', 'Get by Investor / Customer ID'),
    ], string='Default Lookup Method', default='invoice',
        config_parameter='installment_management.maryland_lookup_mode',
        help='Which option is pre-selected when a user starts a new investment. '
             'Both remain available either way.',
    )

    installment_enable_signature = fields.Boolean(
        string='Enable Digital Signature',
        config_parameter='installment_management.enable_signature',
        help='Allow customers to digitally sign installment agreements'
    )

    installment_auto_create_folders = fields.Boolean(
        string='Auto-Create Document Folders',
        config_parameter='installment_management.auto_create_folders',
        default=True,
        help='Automatically create document folder structure for each installment plan'
    )

    installment_dashboard_on_login = fields.Boolean(
        string='Open Dashboard on Login',
        config_parameter='installment_management.dashboard_on_login',
        default=True,
        help='Make the Installment Management Dashboard the landing page (Home Action) '
             'for Installment users when they open Odoo. Turn off to keep the standard home.'
    )

    # Customer Validation Configuration
    require_customer_phone = fields.Boolean(
        string='Phone / Mobile Mandatory',
        config_parameter='installment_management.require_customer_phone',
        default=True,
        help='Customer must have a phone or mobile number before confirming an installment plan'
    )
    require_customer_email = fields.Boolean(
        string='Email Mandatory',
        config_parameter='installment_management.require_customer_email',
        default=False,
        help='Customer must have an email address before confirming an installment plan'
    )
    require_customer_address = fields.Boolean(
        string='Address Mandatory',
        config_parameter='installment_management.require_customer_address',
        default=True,
        help='Customer must have a street address before confirming an installment plan'
    )
    require_sales_person = fields.Boolean(
        string='Sales Representative Mandatory',
        config_parameter='installment_management.require_sales_person',
        default=True,
        help='Sales Representative must be selected before confirming an installment plan'
    )

    # SMS Configuration
    installment_enable_sms = fields.Boolean(
        string='Enable SMS Notifications',
        config_parameter='installment_management.enable_sms',
        default=True,
        help='Enable or disable SMS notifications for installment plans'
    )
    installment_log_sms = fields.Boolean(
        string='Log SMS Messages',
        config_parameter='installment_management.log_sms',
        default=True,
        help='Keep detailed log of all SMS messages sent'
    )
    installment_sms_confirmation = fields.Boolean(
        string='SMS on Plan Confirmation',
        config_parameter='installment_management.sms_confirmation',
        default=True,
        help='Send SMS when installment plan is confirmed'
    )
    installment_sms_payment = fields.Boolean(
        string='SMS on Payment',
        config_parameter='installment_management.sms_payment',
        default=True,
        help='Send SMS when payment is recorded'
    )
    installment_sms_reschedule = fields.Boolean(
        string='SMS on Rescheduling',
        config_parameter='installment_management.sms_reschedule',
        default=True,
        help='Send SMS when installment plan is rescheduled'
    )
    installment_sms_reminder = fields.Boolean(
        string='SMS Payment Reminders',
        config_parameter='installment_management.sms_reminder',
        default=False,
        help='Send SMS reminders before payment due date'
    )

    # Commission Configuration
    commission_method = fields.Selection([
        ('product', 'Product-Based Commission'),
        ('category', 'Category-Based Commission'),
        ('hierarchy', 'Hierarchical Commission (Main Method)'),
        ('mixed', 'Mixed (Product + Hierarchy)'),
    ], string='Commission Method',
       config_parameter='installment_management.commission_method',
       default='hierarchy',
       help='Select commission calculation method')

    commission_base = fields.Selection([
        ('revenue', 'Revenue (Sales Amount)'),
        ('profit', 'Profit (Sales - Cost)'),
    ], string='Commission Base',
       config_parameter='installment_management.commission_base',
       default='revenue',
       help='Calculate commission based on revenue or profit')

    enable_hierarchical = fields.Boolean(
        string='Enable Hierarchical Commission',
        config_parameter='installment_management.enable_hierarchical',
        default=True,
        help='Enable hierarchical commission distribution'
    )

    max_hierarchy_levels = fields.Integer(
        string='Max Hierarchy Levels',
        config_parameter='installment_management.max_hierarchy_levels',
        default=0,
        help='Maximum number of hierarchy levels for commission distribution. '
             'Set to 0 for unlimited (traverse the full reporting chain).'
    )

    enable_targets = fields.Boolean(
        string='Enable Sales Targets',
        config_parameter='installment_management.enable_targets',
        default=False,
        help='Enable sales target tracking for employees'
    )

    target_type = fields.Selection([
        ('amount', 'Sales Amount'),
        ('quantity', 'Total Quantity'),
        ('product', 'Product-wise Quantity'),
    ], string='Target Type',
       config_parameter='installment_management.target_type',
       default='amount',
       help='Type of sales target')

    min_withdrawal_amount = fields.Float(
        string='Minimum Withdrawal Amount',
        config_parameter='installment_management.min_withdrawal_amount',
        default=1000.0,
        help='Minimum commission amount that can be withdrawn'
    )

    enable_partial_withdrawal = fields.Boolean(
        string='Enable Partial Withdrawal',
        config_parameter='installment_management.enable_partial_withdrawal',
        default=True,
        help='Allow employees to withdraw partial commission amounts'
    )

    send_commission_sms = fields.Boolean(
        string='SMS on Commission Earned',
        config_parameter='installment_management.send_commission_sms',
        default=True,
        help='Send SMS notification when employee earns commission'
    )

    send_withdrawal_sms = fields.Boolean(
        string='SMS on Withdrawal Approved',
        config_parameter='installment_management.send_withdrawal_sms',
        default=True,
        help='Send SMS notification when withdrawal is approved'
    )

    auto_generate_invoice = fields.Boolean(
        string='Auto-Generate Withdrawal Invoice',
        config_parameter='installment_management.auto_generate_invoice',
        default=True,
        help='Automatically generate invoice when withdrawal is approved'
    )

    # Accounting Configuration
    commission_expense_account_id = fields.Many2one(
        'account.account',
        string='Commission Expense Account',
        domain="[('account_type', '=', 'expense'), ('active', '=', True)]",
        related='company_id.installment_commission_expense_account_id', readonly=False,
        help='Default expense account for commission withdrawals'
    )

    commission_journal_id = fields.Many2one(
        'account.journal',
        string='Commission Purchase Journal',
        domain="[('type', '=', 'purchase')]",
        related='company_id.installment_commission_journal_id', readonly=False,
        help='Default journal for commission withdrawal invoices'
    )

    investment_receipt_journal_id = fields.Many2one(
        'account.journal',
        string='Investment Receipt Journal',
        domain="[('type', 'in', ('bank', 'cash'))]",
        related='company_id.installment_investment_receipt_journal_id', readonly=False,
        help='Default cash/bank journal used when investor funding is posted from an investment contract.'
    )

    royalty_payment_journal_id = fields.Many2one(
        'account.journal',
        string='Royalty Payment Journal',
        domain="[('type', 'in', ('bank', 'cash'))]",
        related='company_id.installment_royalty_payment_journal_id', readonly=False,
        help='Default cash/bank journal used when paying royalty to investors.'
    )

    investment_liability_account_id = fields.Many2one(
        'account.account',
        string='Investment Liability / Income Account',
        domain="[('active', '=', True)]",
        related='company_id.installment_investment_liability_account_id', readonly=False,
        help='Account credited when investor funding is received.'
    )

    royalty_expense_account_id = fields.Many2one(
        'account.account',
        string='Royalty Expense Account',
        domain="[('account_type', '=', 'expense'), ('active', '=', True)]",
        related='company_id.installment_royalty_expense_account_id', readonly=False,
        help='Expense account debited when royalty is paid to investors.'
    )

    investor_royalty_payable_account_id = fields.Many2one(
        'account.account',
        string='Investor Royalty Payable Account',
        domain="[('account_type', 'in', ('liability_current', 'liability_payable')), ('active', '=', True)]",
        related='company_id.installment_investor_royalty_payable_account_id', readonly=False,
        help='Liability credited per investor when a royalty payment posts; '
             'debited when the investor collects through Royalty Withdraw.'
    )


    unallocated_incharge_payable_account_id = fields.Many2one(
        'account.account',
        string='Unallocated In-charge Payable Account',
        domain="[('account_type', 'in', ('liability_payable', 'liability_current')), ('active', '=', True)]",
        related='company_id.installment_unallocated_incharge_payable_account_id', readonly=False,
        help='Liability credited at investment funding when the configured in-charge pool has no assigned recipient.'
    )

    employee_commission_payable_account_id = fields.Many2one(
        'account.account',
        string='Employee Commission Payable Account',
        domain="[('account_type', 'in', ('liability_payable', 'liability_current')), ('active', '=', True)]",
        related='company_id.installment_employee_commission_payable_account_id', readonly=False,
        help='Liability used when an unallocated in-charge pool is later assigned to an employee.'
    )

    agency_payable_account_id = fields.Many2one(
        'account.account',
        string='Agency Payable Account',
        domain="[('account_type', 'in', ('liability_payable', 'liability_current')), ('active', '=', True)]",
        related='company_id.installment_agency_payable_account_id', readonly=False,
        help='Liability used when an unallocated in-charge pool is later assigned to the agency.'
    )

    # ── Skipped Designation Destination (v19.0.2.1.19) ──
    # When direct-sale stacking (v19.0.2.1.17) or hierarchy-level-gap
    # stacking (v19.0.2.1.18) finds a designation's commission with no
    # employee to pay in this sale's actual chain, this decides who gets it:
    # the employee who bridges the gap (default, unchanged prior behavior),
    # or routed to Company/Administration/Agency instead. Project/product
    # can override this system default.
    skipped_designation_destination = fields.Selection([
        ('employee', 'The Employee Who Bridges The Gap'),
        ('company', 'Company'),
        ('administration', 'Administration Cost'),
        ('agency', 'Agency'),
    ], string='Skipped Designation Destination', default='employee',
        config_parameter='installment_management.skipped_designation_destination',
        help='When a designation\'s commission has nobody to pay in a sale\'s actual '
             'referral chain (stacked or level-gap-bridged — see the TASKS.md '
             '19.0.2.1.17/.18 entries), route it here instead of the employee who '
             'bridges the gap. A project or product can override this system default.')

    # ── Unsettled amount routing (v19.0.2.1.5) ──
    # Where leftover pool money goes automatically, by default: Special Bonus
    # shares nobody was assigned (recipients' shares total < 100%), and the
    # In-charge pool when no employee is selected at all. Admin picks the
    # default destination once here; Company needs no extra setup, Agency
    # needs a Default Agency Partner configured below.
    unsettled_amount_destination = fields.Selection([
        ('company', 'Company'),
        ('agency', 'Agency'),
    ], string='Unsettled Amount Destination', default='company', required=True,
        config_parameter='installment_management.unsettled_amount_destination',
        help='Default destination for undistributed pool money: unassigned '
             'Special Bonus shares and the In-charge pool when no employee is '
             'selected. Company needs no extra setup. Agency requires the '
             'Default Agency Partner below.')

    # NOTE: do NOT name this field `default_*` — res.config.settings treats
    # any field starting with that prefix as a special "set a per-model
    # default value" field requiring a `default_model` attribute (see
    # odoo/addons/base/models/res_config.py `_get_classified_fields`), and
    # raises `Exception: Field ... without attribute 'default_model'` on
    # every settings screen load, regardless of `config_parameter=`. Real
    # bug hit in production (RPC_ERROR on Settings page) — keep this name.
    unsettled_agency_partner_id = fields.Many2one(
        'res.partner', string='Default Agency Partner',
        related='company_id.installment_unsettled_agency_partner_id', readonly=False,
        help='Used only when Unsettled Amount Destination is Agency, to post '
             'the automatic In-charge pool allocation to a specific partner ledger.')

    # Commission deduction (company retention) — system-wide default.
    # Project overrides product overrides this. Frozen per commission.record
    # at the moment it is earned; later changes here never touch past commissions.
    commission_deduction_percent = fields.Float(
        string='Agency Deduction %',
        digits='Commission Rate',
        config_parameter='installment_management.commission_deduction_percent',
        default=12.5,
        help='Percentage the company retains from every commission before payout '
             '(e.g. 12.5 means an employee earning 100 is paid 87.5). '
             'Applies to installment and investment commissions alike. '
             'A project or product can override this system default.'
    )
    commission_retention_income_account_id = fields.Many2one(
        'account.account',
        string='Agency Retention Income Account',
        domain="[('account_type', '=', 'income'), ('active', '=', True)]",
        related='company_id.installment_commission_retention_income_account_id', readonly=False,
        help='Income account credited with the amount the company retains from '
             'employee/upline commissions at withdrawal payout.'
    )

    # ── Administration Account (v19.0.2.1.14) ──
    # Two independent mechanisms, both project/product overridable:
    # 1) split_administration_percent — a bucket in the investment funding split
    #    (Company + Agency + Administration + Commission + In-charge + SB = 100),
    #    reclassified into its own payable account at funding.
    # 2) administration_deduction_percent — a commission-payout deduction that
    #    applies uniformly to installment AND investment commissions, same
    #    mechanism as Agency Deduction, posted to its own retention
    #    income account at withdrawal payout.
    administration_payable_account_id = fields.Many2one(
        'account.account',
        string='Administration Payable Account',
        domain="[('account_type', 'in', ('liability_payable', 'liability_current')), ('active', '=', True)]",
        related='company_id.installment_administration_payable_account_id', readonly=False,
        help='Liability credited with the Administration split amount at investment funding.'
    )
    administration_deduction_percent = fields.Float(
        string='Administration Deduction %',
        digits='Commission Rate',
        config_parameter='installment_management.administration_deduction_percent',
        default=0.0,
        help='Percentage retained for Administration from every commission before '
             'payout, same mechanism as Agency Deduction (applies to '
             'installment and investment commissions alike). A project or product '
             'can override this system default. Leave 0 to disable.'
    )
    administration_retention_income_account_id = fields.Many2one(
        'account.account',
        string='Administration Retention Income Account',
        domain="[('account_type', '=', 'income'), ('active', '=', True)]",
        related='company_id.installment_administration_retention_income_account_id', readonly=False,
        help='Income account credited with the Administration Deduction amount at '
             'commission withdrawal payout.'
    )

    # ── Employee balance adjustments (loans / purchases / bonuses / penalties) ──
    allow_negative_commission_balance = fields.Boolean(
        string='Allow Negative Commission Balance',
        config_parameter='installment_management.allow_negative_commission_balance',
        default=False,
        help='When enabled: (a) a debit adjustment (loan, ticket purchase, penalty) may '
             'push an employee\'s commission balance below zero, and (b) a withdrawal may '
             'exceed the available balance. The negative balance is settled automatically — '
             'future commissions raise it back toward zero before anything new is withdrawable.'
    )
    commission_adjustment_journal_id = fields.Many2one(
        'account.journal',
        string='Balance Adjustment Journal',
        domain="[('type', '=', 'general')]",
        related='company_id.installment_commission_adjustment_journal_id', readonly=False,
        help='Miscellaneous journal used for employee balance adjustment entries '
             '(loans/advances, purchases on the employee\'s behalf, bonuses, penalties).'
    )
    commission_adjustment_expense_account_id = fields.Many2one(
        'account.account',
        string='Employee Adjustment Expense Account',
        domain="[('account_type', '=', 'expense'), ('active', '=', True)]",
        related='company_id.installment_commission_adjustment_expense_account_id', readonly=False,
        help='Expense account debited for CREDIT adjustments (bonus/correction granted '
             'to the employee).'
    )
    employee_balance_clearing_account_id = fields.Many2one(
        'account.account',
        string='Employee Balance Clearing Account',
        domain="[('account_type', '=', 'liability_current'), ('active', '=', True)]",
        related='company_id.installment_employee_balance_clearing_account_id', readonly=False,
        help='Clearing account credited when a balance CREDIT (bonus/correction) is '
             'granted and debited when a withdrawal pays it out — nets to zero per '
             'employee once everything is settled.'
    )
    employee_advance_account_id = fields.Many2one(
        'account.account',
        string='Employee Advances Account',
        domain="[('account_type', 'in', ('asset_current', 'asset_receivable')), ('active', '=', True)]",
        related='company_id.installment_employee_advance_account_id', readonly=False,
        help='Asset account credited for DEBIT adjustments (loans/advances, purchases made '
             'on the employee\'s behalf) — it tracks what the company is owed back.'
    )

    # ── Commission Balance Split (per-category) — v19.0.2.1.33 ──
    use_combined_commission_balance = fields.Boolean(
        string='Use Combined Commission Balance',
        config_parameter='installment_management.use_combined_commission_balance',
        default=True,
        help='When enabled (default): Direct/Normal, In-charge, Special Bonus, and Extra '
             'Commission all share a single pooled balance and withdrawal, exactly as before '
             'this feature existed. When disabled: each employee\'s balance splits into 4 '
             'categories, shown and withdrawn separately, each subject to its own withdrawal '
             'cadence below. Does not retroactively change anything already withdrawn — only '
             'affects new balance displays and new withdrawals going forward.'
    )
    balance_cadence_direct = fields.Selection([
        ('anytime', 'Anytime'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('custom', 'Custom (N Days)'),
    ], string='Direct/Normal Commission Withdrawal Cadence',
        config_parameter='installment_management.balance_cadence_direct',
        default='anytime',
        help='How often an employee may submit a Direct/Normal Commission withdrawal. '
             'Only enforced when combined balance mode is off.')
    balance_cadence_direct_custom_days = fields.Integer(
        string='Direct/Normal Custom Days',
        config_parameter='installment_management.balance_cadence_direct_custom_days',
        default=1,
        help='Minimum days between Direct/Normal Commission withdrawals when cadence is Custom.')

    balance_cadence_incharge = fields.Selection([
        ('anytime', 'Anytime'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('custom', 'Custom (N Days)'),
    ], string='In-charge Withdrawal Cadence',
        config_parameter='installment_management.balance_cadence_incharge',
        default='monthly',
        help='How often an employee may submit an In-charge withdrawal. '
             'Only enforced when combined balance mode is off.')
    balance_cadence_incharge_custom_days = fields.Integer(
        string='In-charge Custom Days',
        config_parameter='installment_management.balance_cadence_incharge_custom_days',
        default=30,
        help='Minimum days between In-charge withdrawals when cadence is Custom.')

    balance_cadence_special_bonus = fields.Selection([
        ('anytime', 'Anytime'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('custom', 'Custom (N Days)'),
    ], string='Special Bonus Withdrawal Cadence',
        config_parameter='installment_management.balance_cadence_special_bonus',
        default='anytime',
        help='How often an employee may submit a Special Bonus withdrawal. '
             'Only enforced when combined balance mode is off.')
    balance_cadence_special_bonus_custom_days = fields.Integer(
        string='Special Bonus Custom Days',
        config_parameter='installment_management.balance_cadence_special_bonus_custom_days',
        default=1,
        help='Minimum days between Special Bonus withdrawals when cadence is Custom.')

    balance_cadence_extra_commission = fields.Selection([
        ('anytime', 'Anytime'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('custom', 'Custom (N Days)'),
    ], string='Extra Commission Withdrawal Cadence',
        config_parameter='installment_management.balance_cadence_extra_commission',
        default='anytime',
        help='How often an employee may submit an Extra Commission withdrawal. '
             'Only enforced when combined balance mode is off.')
    balance_cadence_extra_commission_custom_days = fields.Integer(
        string='Extra Commission Custom Days',
        config_parameter='installment_management.balance_cadence_extra_commission_custom_days',
        default=1,
        help='Minimum days between Extra Commission withdrawals when cadence is Custom.')

    @api.constrains(
        'balance_cadence_direct', 'balance_cadence_direct_custom_days',
        'balance_cadence_incharge', 'balance_cadence_incharge_custom_days',
        'balance_cadence_special_bonus', 'balance_cadence_special_bonus_custom_days',
        'balance_cadence_extra_commission', 'balance_cadence_extra_commission_custom_days',
    )
    def _check_balance_cadence_custom_days(self):
        for record in self:
            pairs = [
                (_('Direct/Normal Commission'), record.balance_cadence_direct, record.balance_cadence_direct_custom_days),
                (_('In-charge'), record.balance_cadence_incharge, record.balance_cadence_incharge_custom_days),
                (_('Special Bonus'), record.balance_cadence_special_bonus, record.balance_cadence_special_bonus_custom_days),
                (_('Extra Commission'), record.balance_cadence_extra_commission, record.balance_cadence_extra_commission_custom_days),
            ]
            for label, cadence, days in pairs:
                if cadence == 'custom' and (not days or days <= 0):
                    raise ValidationError(_(
                        'Set a positive number of days for the %s withdrawal cadence '
                        '(Custom cadence selected).'
                    ) % label)

    # Cron Job Settings
    enable_commission_cron = fields.Boolean(
        string='Enable Auto Commission Generation (Cron)',
        config_parameter='installment_management.enable_commission_cron',
        default=False,
        help='Enable scheduled commission generation via cron job for paid/in-payment invoices'
    )

    commission_cron_interval_days = fields.Integer(
        string='Commission Check Interval (Days)',
        config_parameter='installment_management.commission_cron_interval_days',
        default=1,
        help='How often to check for paid invoices and generate commissions (in days)'
    )

    # Customer Analytics Settings
    defaulter_overdue_threshold = fields.Integer(
        string='Defaulter Overdue Threshold',
        config_parameter='installment_management.defaulter_overdue_threshold',
        default=3,
        help='Number of overdue installments to classify a customer as a Defaulter (default: 3)')

    enable_customer_analytics_cron = fields.Boolean(
        string='Enable Customer Analytics Cron',
        config_parameter='installment_management.enable_customer_analytics_cron',
        default=True,
        help='Enable daily refresh of customer payment classifications')

    # Payment Sync Settings (Phase 3 - Real-time Sync from Accounting)
    enable_installment_payment_sync = fields.Boolean(
        string='Enable Auto-Check Installment Payments',
        config_parameter='installment_management.enable_installment_payment_sync',
        default=True,
        help='Automatically detect and mark installment schedules as paid when invoices are paid in Accounting module'
    )

    enable_structure_payment_sync = fields.Boolean(
        string='Enable Auto-Check Upfront Payments',
        config_parameter='installment_management.enable_structure_payment_sync',
        default=True,
        help='Automatically detect and mark upfront payments (booking money, down payment) as paid when invoices are paid in Accounting module'
    )

    enable_payment_sync_cron = fields.Boolean(
        string='Enable Payment Sync Cron Job',
        config_parameter='installment_management.enable_payment_sync_cron',
        default=True,
        help='Enable scheduled payment sync check via cron job (in addition to real-time sync). Useful as backup if real-time sync fails.'
    )

    payment_sync_cron_time = fields.Selection([
        ('0', 'Midnight (12:00 AM)'),
        ('1', '1:00 AM'),
        ('2', '2:00 AM'),
        ('3', '3:00 AM'),
        ('4', '4:00 AM'),
        ('5', '5:00 AM'),
        ('6', '6:00 AM'),
        ('7', '7:00 AM'),
        ('8', '8:00 AM'),
        ('9', '9:00 AM'),
        ('10', '10:00 AM'),
        ('11', '11:00 AM'),
        ('12', '12:00 PM'),
        ('13', '1:00 PM'),
        ('14', '2:00 PM'),
        ('15', '3:00 PM'),
        ('16', '4:00 PM'),
        ('17', '5:00 PM'),
        ('18', '6:00 PM'),
        ('19', '7:00 PM'),
        ('20', '8:00 PM'),
        ('21', '9:00 PM'),
        ('22', '10:00 PM'),
        ('23', '11:00 PM'),
    ], string='Payment Sync Cron Time',
       config_parameter='installment_management.payment_sync_cron_time',
       default='2',
       help='What time should the payment sync cron job run daily? (Server time)')

    payment_sync_cron_interval_days = fields.Integer(
        string='Payment Sync Check Interval (Days)',
        config_parameter='installment_management.payment_sync_cron_interval_days',
        default=1,
        help='How often to run payment sync cron job (in days). Default: 1 = daily'
    )

    # ====================================================================
    # PHASE 4: Portal Access & Payment Reminders
    # ====================================================================

    # Portal Auto-Creation Settings
    enable_auto_portal_creation = fields.Boolean(
        string='Enable Auto Portal Access (Customers)',
        config_parameter='installment_management.enable_auto_portal_creation',
        default=True,
        help='Automatically create portal access for customers when installment plan is confirmed. '
             'Portal invitation (email + SMS) will be sent only if customer does not already have a user account.'
    )

    enable_auto_portal_employee = fields.Boolean(
        string='Enable Auto Portal Access (Employees)',
        config_parameter='installment_management.enable_auto_portal_employee',
        default=True,
        help='Automatically create portal access for employees (non-users) when they make their first sale. '
             'This allows them to view their commission records via the portal.'
    )

    enable_portal_email_invitation = fields.Boolean(
        string='Send Email Invitation (Portal)',
        config_parameter='installment_management.enable_portal_email_invitation',
        default=True,
        help='Send email invitation when portal access is created (Odoo default behavior)'
    )

    enable_portal_sms_invitation = fields.Boolean(
        string='Send SMS Invitation (Portal)',
        config_parameter='installment_management.enable_portal_sms_invitation',
        default=True,
        help='Send SMS invitation with portal access details when portal user is created'
    )

    portal_sms_template = fields.Char(
        string='Portal Invitation SMS Template',
        config_parameter='installment_management.portal_sms_template',
        default='Hi {customer_name}, Your portal access is ready! Set password: {signup_url} Username: {email} - {company_name}',
        help='SMS template for portal invitation. Available variables: {customer_name}, {portal_url}, {signup_url}, {email}, {company_name}'
    )

    # Payment Terms Settings
    enable_payment_term_generation = fields.Boolean(
        string='Enable Auto Payment Terms Generation',
        config_parameter='installment_management.enable_payment_term_generation',
        default=True,
        help='Automatically generate Odoo payment terms from installment schedules for better integration with invoices'
    )

    # Payment Reminder Settings
    enable_payment_reminders = fields.Boolean(
        string='Enable Payment Reminders',
        config_parameter='installment_management.enable_payment_reminders',
        default=True,
        help='Enable automated payment reminders (SMS + Email) for upcoming and overdue installments'
    )

    enable_reminder_sms = fields.Boolean(
        string='Send Reminder via SMS',
        config_parameter='installment_management.enable_reminder_sms',
        default=True,
        help='Send payment reminders via SMS'
    )

    enable_reminder_email = fields.Boolean(
        string='Send Reminder via Email',
        config_parameter='installment_management.enable_reminder_email',
        default=True,
        help='Send payment reminders via Email'
    )

    reminder_cron_time = fields.Selection([
        ('0', 'Midnight (12:00 AM)'),
        ('1', '1:00 AM'),
        ('2', '2:00 AM'),
        ('3', '3:00 AM'),
        ('4', '4:00 AM'),
        ('5', '5:00 AM'),
        ('6', '6:00 AM'),
        ('7', '7:00 AM'),
        ('8', '8:00 AM'),
        ('9', '9:00 AM'),
        ('10', '10:00 AM'),
        ('11', '11:00 AM'),
        ('12', '12:00 PM'),
        ('13', '1:00 PM'),
        ('14', '2:00 PM'),
        ('15', '3:00 PM'),
        ('16', '4:00 PM'),
        ('17', '5:00 PM'),
        ('18', '6:00 PM'),
        ('19', '7:00 PM'),
        ('20', '8:00 PM'),
        ('21', '9:00 PM'),
        ('22', '10:00 PM'),
        ('23', '11:00 PM'),
    ], string='Reminder Cron Time',
       config_parameter='installment_management.reminder_cron_time',
       default='8',
       help='What time should the payment reminder cron job run daily? (Server time)')

    # SMS Templates for Different Reminder Types
    reminder_sms_3d_before = fields.Char(
        string='Reminder: 3 Days Before',
        config_parameter='installment_management.reminder_sms_3d_before',
        default='Hi {customer_name}, Reminder: Your installment payment of {amount} is due on {due_date} (3 days). Plan: {plan_name}. - {company_name}',
        help='SMS template for 3 days before due date. Variables: {customer_name}, {amount}, {due_date}, {plan_name}, {company_name}'
    )

    reminder_sms_1d_before = fields.Char(
        string='Reminder: 1 Day Before',
        config_parameter='installment_management.reminder_sms_1d_before',
        default='Hi {customer_name}, Reminder: Your installment payment of {amount} is due TOMORROW ({due_date}). Plan: {plan_name}. Please pay on time. - {company_name}',
        help='SMS template for 1 day before due date'
    )

    reminder_sms_due_date = fields.Char(
        string='Reminder: Due Date',
        config_parameter='installment_management.reminder_sms_due_date',
        default='Hi {customer_name}, Reminder: Your installment payment of {amount} is due TODAY ({due_date}). Plan: {plan_name}. Please pay immediately. - {company_name}',
        help='SMS template for due date'
    )

    reminder_sms_1d_overdue = fields.Char(
        string='Reminder: 1 Day Overdue',
        config_parameter='installment_management.reminder_sms_1d_overdue',
        default='Hi {customer_name}, OVERDUE: Your installment payment of {amount} was due on {due_date}. Plan: {plan_name}. Penalty: {penalty}. Please pay ASAP. - {company_name}',
        help='SMS template for 1 day overdue'
    )

    reminder_sms_3d_overdue = fields.Char(
        string='Reminder: 3 Days Overdue',
        config_parameter='installment_management.reminder_sms_3d_overdue',
        default='Hi {customer_name}, OVERDUE: Your installment payment of {amount} was due on {due_date} (3 days ago). Plan: {plan_name}. Total Due (with penalty): {total_due}. Please pay immediately. - {company_name}',
        help='SMS template for 3 days overdue'
    )

    reminder_sms_7d_overdue = fields.Char(
        string='Reminder: 7 Days Overdue',
        config_parameter='installment_management.reminder_sms_7d_overdue',
        default='Hi {customer_name}, OVERDUE: Your installment payment of {amount} was due on {due_date} (7 days ago). Plan: {plan_name}. Total Due: {total_due}. URGENT: Please contact us immediately. - {company_name}',
        help='SMS template for 7 days overdue'
    )

    def set_values(self):
        """Override to validate defaults and update scheduled jobs."""
        if (self.unsettled_amount_destination == 'agency'
                and not self.unsettled_agency_partner_id):
            raise ValidationError(_(
                'Select a Default Agency Partner before setting the global '
                'Unsettled Amount Destination to Agency.'
            ))
        res = super(ResConfigSettings, self).set_values()

        # Update commission generation cron job
        cron = self.env.ref('installment_management.ir_cron_generate_commissions', raise_if_not_found=False)
        if cron:
            # Enable/disable cron based on setting
            cron.active = self.enable_commission_cron

            # Update interval
            if self.commission_cron_interval_days:
                cron.interval_number = self.commission_cron_interval_days
                cron.interval_type = 'days'

        # Update payment sync cron job
        payment_sync_cron = self.env.ref('installment_management.ir_cron_sync_payment_status', raise_if_not_found=False)
        if payment_sync_cron:
            # Enable/disable cron based on setting
            payment_sync_cron.active = self.enable_payment_sync_cron

            # Update interval
            if self.payment_sync_cron_interval_days:
                payment_sync_cron.interval_number = self.payment_sync_cron_interval_days
                payment_sync_cron.interval_type = 'days'

            # Update execution time (nextcall)
            if self.payment_sync_cron_time:
                from datetime import datetime, timedelta
                now = datetime.now()
                hour = int(self.payment_sync_cron_time)

                # Calculate next execution time
                next_call = now.replace(hour=hour, minute=0, second=0, microsecond=0)

                # If the time has already passed today, schedule for tomorrow
                if next_call <= now:
                    next_call += timedelta(days=1)

                payment_sync_cron.nextcall = next_call

        # Update customer analytics cron job
        analytics_cron = self.env.ref('installment_management.ir_cron_refresh_payment_classification', raise_if_not_found=False)
        if analytics_cron:
            analytics_cron.active = self.enable_customer_analytics_cron

        # Update payment reminder cron job (Phase 4)
        reminder_cron = self.env.ref('installment_management.ir_cron_send_payment_reminders', raise_if_not_found=False)
        if reminder_cron:
            # Enable/disable cron based on setting
            reminder_cron.active = self.enable_payment_reminders

            # Update execution time (nextcall)
            if self.reminder_cron_time:
                from datetime import datetime, timedelta
                now = datetime.now()
                hour = int(self.reminder_cron_time)

                # Calculate next execution time
                next_call = now.replace(hour=hour, minute=0, second=0, microsecond=0)

                # If the time has already passed today, schedule for tomorrow
                if next_call <= now:
                    next_call += timedelta(days=1)

                reminder_cron.nextcall = next_call

        # Apply / revert the "open dashboard on login" home action
        self.env['res.config.settings']._apply_installment_home_action(
            self.installment_dashboard_on_login)

        return res

    # ── Lifecycle notifications (v19.0.2.1.60) ──
    # Owner: "when post funded it will go sms or email template to customer and
    # commission employee ... also in withdraw, also for mature."
    # Every one of these defaults to FALSE on purpose: deploying must not start
    # messaging real customers before the wording has been reviewed.
    notify_funding_sms = fields.Boolean(
        string='SMS on Post Funding', default=False,
        config_parameter='installment_management.notify_funding_sms')
    notify_funding_email = fields.Boolean(
        string='Email on Post Funding', default=False,
        config_parameter='installment_management.notify_funding_email')
    notify_maturity_sms = fields.Boolean(
        string='SMS on Maturity', default=False,
        config_parameter='installment_management.notify_maturity_sms')
    notify_maturity_email = fields.Boolean(
        string='Email on Maturity', default=False,
        config_parameter='installment_management.notify_maturity_email')
    notify_withdrawal_sms = fields.Boolean(
        string='SMS on Withdrawal Paid', default=False,
        config_parameter='installment_management.notify_withdrawal_sms')
    notify_withdrawal_email = fields.Boolean(
        string='Email on Withdrawal Paid', default=False,
        config_parameter='installment_management.notify_withdrawal_email')

    @api.model
    def _apply_installment_home_action(self, enabled):
        """Set (or clear) the Installment dashboard as the Home Action for
        Installment users, so it opens first when they log in."""
        action = self.env.ref('installment_management.action_commission_dashboard',
                              raise_if_not_found=False)
        if not action:
            return
        # Target everyone in either Installment group (Odoo 19: res.groups.user_ids).
        users = self.env['res.users']
        for xmlid in ('installment_management.group_installment_user',
                      'installment_management.group_installment_manager'):
            grp = self.env.ref(xmlid, raise_if_not_found=False)
            if grp:
                users |= grp.user_ids
        # Fallback: all internal users if the groups have no members yet.
        if not users:
            users = self.env['res.users'].search([('share', '=', False)])
        if not users:
            return
        if enabled:
            users.sudo().write({'action_id': action.id})
        else:
            # Only reset users currently landing on our dashboard.
            # Compare by id: user.action_id is an 'ir.actions.actions' record while
            # `action` is 'ir.actions.client', so `==` is always False across models.
            users.filtered(lambda u: u.action_id.id == action.id).sudo().write({'action_id': False})

    def action_setup_commission_account(self):
        """Create or repair every accounting default for the current company.

        The historical method name is kept so existing inherited views and
        bookmarks continue to work. Valid administrator-selected values are
        preserved; only missing/deleted records and empty settings are fixed.
        """
        self.ensure_one()
        from ..hooks import _setup_accounting_defaults_for_company
        company_env = self.env(context=dict(
            self.env.context, allowed_company_ids=[self.env.company.id]))
        _setup_accounting_defaults_for_company(company_env)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Accounting setup completed'),
                'message': _('Missing accounting journals, accounts and settings were created or repaired. Existing manual selections were preserved.'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            },
        }

    def action_fix_analytic_distribution(self):
        """
        Fix analytic distribution errors in existing payment journal entries
        Sets analytic_distribution to {} for all installment payment lines
        """
        self.ensure_one()

        # Get all account move lines from installment payments
        # These are lines where:
        # 1. The move is a payment (move_type = 'entry')
        # 2. The ref contains installment plan name (INS)
        # 3. analytic_distribution is NULL

        query = """
            UPDATE account_move_line
            SET analytic_distribution = '{}'::jsonb
            WHERE id IN (
                SELECT aml.id
                FROM account_move_line aml
                JOIN account_move am ON aml.move_id = am.id
                WHERE am.ref LIKE 'INS%'
                  AND am.move_type = 'entry'
                  AND (aml.analytic_distribution IS NULL OR aml.analytic_distribution::text = 'false')
            )
        """

        self.env.cr.execute(query)
        count = self.env.cr.rowcount

        # Also fix any draft invoices
        draft_query = """
            UPDATE account_move_line
            SET analytic_distribution = '{}'::jsonb
            WHERE id IN (
                SELECT aml.id
                FROM account_move_line aml
                JOIN account_move am ON aml.move_id = am.id
                WHERE am.name LIKE '%INS%'
                  AND am.state = 'draft'
                  AND (aml.analytic_distribution IS NULL OR aml.analytic_distribution::text = 'false')
            )
        """

        self.env.cr.execute(draft_query)
        draft_count = self.env.cr.rowcount

        total_fixed = count + draft_count

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Analytic Distribution Fixed'),
                'message': _('Fixed %d payment lines and %d draft invoice lines') % (count, draft_count),
                'type': 'success',
                'sticky': False,
            }
        }
