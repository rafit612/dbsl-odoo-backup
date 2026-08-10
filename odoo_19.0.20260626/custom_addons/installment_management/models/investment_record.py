# -*- coding: utf-8 -*-

import logging
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import clean_context

from .precision_utils import rate_compare

_logger = logging.getLogger(__name__)


class InvestmentRecord(models.Model):
    _name = 'investment.record'
    _description = 'Investor Stake'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True,
        default=lambda self: _('New'),
    )
    partner_id = fields.Many2one(
        'res.partner', string='Investor', required=True, tracking=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Investment Product',
        tracking=True,
        domain="[('product_tmpl_id.is_investment_product', '=', True)]",
        help='Investment-enabled product/package selected by the investor.',
    )
    product_tmpl_id = fields.Many2one(
        'product.template',
        string='Product Template',
        related='product_id.product_tmpl_id',
        store=True,
        readonly=True,
    )
    tier_id = fields.Many2one(
        'investment.tier',
        string='Tier',
        tracking=True,
        help='Legacy/default tier. Product rules are used first when an investment product is selected.',
    )
    royalty_rate_id = fields.Many2one(
        'investment.royalty.rate',
        string='Royalty Rate',
        tracking=True,
        check_company=True,
        ondelete='restrict',
        domain="[('company_id', '=', company_id), ('active', '=', True)]",
        help='Reusable royalty preset selected by the user. Its values are copied to this investment and may be adjusted while the investment is in Draft.',
    )
    project_id = fields.Many2one(
        'project.project',
        string='Visible Project',
        required=True,
        tracking=True,
        domain="[('is_real_estate', '=', True)]",
        help='Project shown to the investor. Defaults from the selected investment product.',
    )
    original_project_id = fields.Many2one(
        'project.project',
        string='Original Project',
        domain="[('is_real_estate', '=', True)]",
        readonly=True,
        copy=False,
    )
    original_product_id = fields.Many2one(
        'product.product',
        string='Original Product',
        readonly=True,
        copy=False,
    )
    internal_project_id = fields.Many2one(
        'project.project',
        string='Current Internal Project',
        domain="[('is_real_estate', '=', True)]",
        tracking=True,
        help='Company-only allocation project. Private transfers update this without changing investor-visible project.',
    )
    internal_product_id = fields.Many2one(
        'product.product',
        string='Current Internal Product',
        tracking=True,
        help='Company-only allocation product. Private transfers update this without changing investor-visible product.',
    )

    amount = fields.Monetary(
        string='Investment Amount',
        required=True,
        currency_field='currency_id',
        tracking=True,
    )
    start_date = fields.Date(
        string='Investment Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    funding_date = fields.Date(
        string='Funding Date',
        tracking=True,
        help='Date investor money is received/confirmed. Royalty timing is calculated from this date.',
    )
    duration_years = fields.Integer(
        string='Legacy Duration (Years)',
        required=True,
        default=3,
        tracking=True,
        help='Legacy tier duration used by investments that do not use product royalty rules.',
    )
    end_date = fields.Date(
        string='Maturity Date',
        compute='_compute_end_date',
        store=True,
    )

    implementation_duration = fields.Integer(
        string='Implementation Duration',
        default=0,
        tracking=True,
    )
    implementation_duration_unit = fields.Selection([
        ('days', 'Days'),
        ('months', 'Months'),
    ], string='Implementation Duration Unit', default='days', tracking=True)
    implementation_start_date = fields.Date(
        string='Implementation Start',
        compute='_compute_contract_dates',
        store=True,
        readonly=False,
    )
    implementation_end_date = fields.Date(
        string='Implementation End',
        compute='_compute_contract_dates',
        store=True,
        readonly=False,
    )
    royalty_start_date = fields.Date(
        string='Royalty Start Date',
        compute='_compute_contract_dates',
        store=True,
        readonly=False,
    )
    first_royalty_due_date = fields.Date(
        string='First Royalty Due Date',
        compute='_compute_contract_dates',
        store=True,
        readonly=False,
    )

    # ── First-period delay compensation (owner follow-up, 2026-07-16):
    #    ``implementation_end_date`` above IS the standard/policy end date
    #    (driven by the product/project preset — 15 or 75 days). These
    #    fields hold the per-investment REALITY and DECISION, so they're
    #    naturally frozen: nothing here is recomputed from the project, and
    #    later project/preset edits never touch an already-decided contract.
    actual_implementation_end_date = fields.Date(
        string='Actual Implementation End Date',
        tracking=True,
        help='The real completion date, once known. Compared against the standard '
             'Implementation End (above, driven by the product/project preset) to '
             'compute Delayed Days.',
    )
    delayed_days = fields.Integer(
        string='Delayed Days',
        compute='_compute_delayed_days',
        store=True,
        help='Actual Implementation End Date minus the standard Implementation End Date '
             '(0 or negative delay shows as 0). Informational — does not set the extra '
             'percentage automatically; an administrator decides that below.',
    )
    first_period_extra_percent = fields.Float(
        string='First-Period Extra %',
        digits='Commission Rate',
        tracking=True,
        help='Administrator-approved compensation for a delayed implementation: an EXTRA '
             'percentage of the investment amount added to the FIRST royalty period only. '
             'Later periods keep the standard allocation. 0.00 means no compensation was '
             'approved. Frozen once the first period is distributed.',
    )
    first_period_extra_reason = fields.Char(
        string='First-Period Extra Reason',
        tracking=True,
        help='Why the first dividend period is increased (shown on the royalty line note).',
    )
    first_period_extra_approved_by = fields.Many2one(
        'res.users',
        string='Extra % Approved By',
        readonly=True,
        tracking=True,
    )
    first_period_extra_approved_date = fields.Date(
        string='Extra % Approved On',
        readonly=True,
        tracking=True,
    )

    royalty_interval_value = fields.Integer(
        string='Royalty Interval',
        default=1,
        tracking=True,
    )
    royalty_interval_unit = fields.Selection([
        ('months', 'Months'),
        ('years', 'Years'),
    ], string='Royalty Interval Unit', default='years', tracking=True)
    royalty_tenure_value = fields.Integer(
        string='Royalty Tenure',
        default=3,
        tracking=True,
    )
    royalty_tenure_unit = fields.Selection([
        ('months', 'Months'),
        ('years', 'Years'),
    ], string='Royalty Tenure Unit', default='years', tracking=True)
    royalty_type = fields.Selection([
        ('percent', 'Percentage'),
        ('fixed', 'Fixed Amount'),
    ], string='Royalty Type', default='percent', tracking=True)
    royalty_percentage = fields.Float(
        string='Annual Royalty Percent',
        digits='Commission Rate',
        tracking=True,
    )
    fixed_royalty_amount = fields.Monetary(
        string='Fixed Royalty Amount',
        currency_field='currency_id',
        tracking=True,
    )
    allow_investor_transfer = fields.Boolean(
        string='Allow Investor Transfer',
        default=True,
        tracking=True,
        help='Investor-visible transfer permission copied from customer/project/product rules.',
    )

    # Frozen project-level routing for undistributed pools. Draft investments
    # mirror their project; confirmation refreshes and freezes the final values
    # so later global/project edits cannot rewrite an existing contract.
    unsettled_amount_destination = fields.Selection([
        ('company', 'Company'),
        ('agency', 'Agency'),
    ], string='Unsettled Amount Destination', required=True, copy=False,
        default=lambda self: self._default_unsettled_amount_destination(),
        tracking=True,
        help='Frozen destination for undistributed Special Bonus and an unassigned '
             'In-charge pool. Copied from the project and frozen at confirmation.')
    unsettled_agency_partner_id = fields.Many2one(
        'res.partner',
        string='Unsettled Agency Partner',
        copy=False,
        tracking=True,
        default=lambda self: self._default_unsettled_agency_partner(),
        help='Frozen agency partner used when Unsettled Amount Destination is Agency.',
    )

    referrer_employee_id = fields.Many2one(
        'hr.employee',
        string='Referred By',
        help='Employee who brought this investor in. Drives the referral commission cascade.',
    )
    referral_upline_ids = fields.Many2many(
        'hr.employee',
        compute='_compute_referral_upline',
        string='Referral Upline',
        help='The referrer and their manager chain, nearest first. Computed live '
             'from the current org chart — not frozen, purely informational.',
    )
    referral_upline_display = fields.Char(
        string='Referral Upline',
        compute='_compute_referral_upline',
        help='Arrow-chain view of the referrer and their upline managers.',
    )
    referrer_contact_search = fields.Char(
        string='Referrer (name / mobile / email / Agent ID)',
        compute='_compute_search_only_placeholder',
        search='_search_referrer_contact',
        store=False,
        help='Search-only field: matches the referrer by name, mobile, work '
             'phone, email, or (if installed) Agent ID. The plain "Referred By" '
             'facet only matches by name — use this facet for contact search.',
    )
    investor_contact_search = fields.Char(
        string='Investor (name / mobile / email / referring Agent ID)',
        compute='_compute_search_only_placeholder',
        search='_search_investor_contact',
        store=False,
        help='Search-only field: matches the investor by name, phone, email, '
             'or via the mobile/Agent ID of the employee who referred them.',
    )

    def _compute_search_only_placeholder(self):
        for record in self:
            record.referrer_contact_search = False
            record.investor_contact_search = False

    @api.model
    def _search_referrer_contact(self, operator, value):
        if not value:
            return []
        employee_ids = [eid for eid, _dn in self.env['hr.employee'].name_search(
            name=value, operator=operator, limit=10000)]
        return [('referrer_employee_id', 'in', employee_ids)]

    @api.model
    def _search_investor_contact(self, operator, value):
        if not value:
            return []
        partner_ids = [pid for pid, _dn in self.env['res.partner'].name_search(
            name=value, operator=operator, limit=10000)]
        return [('partner_id', 'in', partner_ids)]

    @api.depends('referrer_employee_id', 'referrer_employee_id.parent_id')
    def _compute_referral_upline(self):
        for record in self:
            if not record.referrer_employee_id:
                record.referral_upline_ids = False
                record.referral_upline_display = False
                continue
            chain = record.referrer_employee_id.get_hierarchy_chain()
            employees = self.env['hr.employee'].browse([emp.id for emp, _level in chain])
            record.referral_upline_ids = employees
            record.referral_upline_display = ' → '.join(
                '%s (%s)' % (emp.name, emp.job_id.name) if emp.job_id else emp.name
                for emp in employees
            )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('active', 'Royalty Active'),
        ('matured', 'Matured'),
        ('terminated', 'Terminated'),
    ], default='draft', tracking=True)

    receipt_move_id = fields.Many2one(
        'account.move',
        string='Funding Receipt Entry',
        readonly=True,
        copy=False,
        help='Posted accounting entry recording investor funding.',
    )
    receipt_journal_id = fields.Many2one(
        'account.journal',
        string='Receipt Journal',
        domain="[('type', 'in', ('bank', 'cash'))]",
        help='Optional journal override for investor funding receipt.',
    )
    funding_status = fields.Selection([
        ('not_funded', 'Not Funded'),
        ('posted', 'Funded'),
        ('cancelled', 'Cancelled'),
    ], string='Funding Status', compute='_compute_funding_status', store=True)

    royalty_line_ids = fields.One2many(
        'investment.royalty.line', 'record_id', string='Royalty Schedule',
    )
    royalty_schedule_count = fields.Integer(
        string='Royalty Schedule',
        compute='_compute_royalty_schedule_count',
    )
    transfer_ids = fields.One2many(
        'investment.transfer', 'record_id', string='Transfer History',
    )
    transfer_count = fields.Integer(compute='_compute_transfer_count')
    amount_split_ids = fields.One2many(
        'investment.amount.split', 'investment_record_id', string='Amount Splits',
    )
    amount_split_count = fields.Integer(compute='_compute_amount_split_count')
    commission_structure_ids = fields.One2many(
        'investment.commission.structure', 'record_id',
        string='Commission Structure (frozen at sale)',
    )
    commission_record_ids = fields.One2many(
        'commission.record', 'investment_record_id', string='Commissions',
    )
    commission_count = fields.Integer(compute='_compute_commission_count')
    renewal_line_ids = fields.One2many(
        'investment.renewal.line', 'record_id', string='Renewal Commission Schedule',
    )
    incharge_line_ids = fields.One2many(
        'investment.incharge.line', 'record_id', string='In-charge Lines',
    )
    incharge_commission_count = fields.Integer(compute='_compute_incharge_commission_count')
    unallocated_incharge_pool_ids = fields.One2many(
        'investment.incharge.pool', 'record_id', string='Unallocated In-charge Pool',
    )
    unallocated_incharge_pool_count = fields.Integer(
        compute='_compute_unallocated_incharge_pool_count'
    )
    # Live (non-stored) preview of the in-charge pool: always recomputed from
    # the resolved project/product configuration and the current amount, so
    # the form shows the real figures BEFORE confirmation. After confirmation
    # the frozen snapshot/renewal-line values are the source of truth.
    incharge_rate_preview = fields.Float(
        string='In-charge % (Year 1)', digits='Commission Rate',
        compute='_compute_incharge_preview',
    )
    incharge_renewal_rate_preview = fields.Float(
        string='In-charge % (Year 2+)', digits='Commission Rate',
        compute='_compute_incharge_preview',
    )
    incharge_pool_preview = fields.Monetary(
        string='In-charge Pool (Year 1)',
        compute='_compute_incharge_preview',
        currency_field='currency_id',
    )
    incharge_config_source = fields.Char(
        string='In-charge Config From',
        compute='_compute_incharge_preview',
    )

    # ── Special Bonus (SB) — entered per sale on the investment itself
    #    (NOT configured on product/project like in-charge). ──────────────
    sb_percent = fields.Float(
        string='Special Bonus % (Year 1)', digits='Commission Rate',
        help='Special Bonus pool percent for Year 1, entered at sale. The pool '
             'is carved from the company amount and distributed among selected '
             'skipped same-designation uplines; any undistributed part stays '
             'with the company.',
    )
    sb_renewal_percent = fields.Float(
        string='Special Bonus % (Year 2 Onward)', digits='Commission Rate',
        help='Special Bonus pool percent repeated every renewal year from Year 2 '
             'until maturity, entered at sale and frozen at confirmation.',
    )
    sb_candidate_ids = fields.One2many(
        'investment.sb.candidate', 'record_id', string='SB Eligible Uplines',
        help='Upline employees skipped from normal commission (a nearer '
             'same-designation employee was paid). Frozen at confirmation.',
    )
    sb_line_ids = fields.One2many(
        'investment.sb.line', 'record_id', string='Special Bonus Recipients',
    )
    sb_rate_preview = fields.Float(
        string='SB % (Year 1)', digits='Commission Rate', compute='_compute_sb_preview',
    )
    sb_renewal_rate_preview = fields.Float(
        string='SB % (Year 2+)', digits='Commission Rate', compute='_compute_sb_preview',
    )
    sb_pool_preview = fields.Monetary(
        string='SB Pool (Year 1)', compute='_compute_sb_preview',
        currency_field='currency_id',
    )
    sb_config_source = fields.Char(
        string='SB Config From', compute='_compute_sb_preview',
    )
    sb_eligible_preview_ids = fields.Many2many(
        'hr.employee', compute='_compute_sb_preview',
        string='SB Eligible (live)',
        help='Live preview in draft of who is eligible for SB from the current '
             'referrer hierarchy; frozen into SB Eligible Uplines at confirm.',
    )

    total_royalty_paid = fields.Monetary(
        string='Royalty Paid',
        compute='_compute_royalty_totals',
        store=True,
        currency_field='currency_id',
    )
    total_royalty_pending = fields.Monetary(
        string='Royalty Pending',
        compute='_compute_royalty_totals',
        store=True,
        currency_field='currency_id',
    )

    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company, required=True,
    )
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id, required=True,
    )

    note = fields.Html(string='Notes')

    # ==================== COMPUTES / ONCHANGES ====================

    @api.depends(
        'start_date', 'duration_years', 'product_id', 'royalty_start_date',
        'royalty_tenure_value', 'royalty_tenure_unit',
    )
    def _compute_end_date(self):
        for record in self:
            if record.product_id and record.royalty_start_date and record.royalty_tenure_value:
                record.end_date = record._add_duration(
                    record.royalty_start_date,
                    record.royalty_tenure_value,
                    record.royalty_tenure_unit,
                )
            elif record.start_date and record.duration_years:
                record.end_date = record.start_date + relativedelta(years=record.duration_years)
            else:
                record.end_date = False

    @api.depends(
        'funding_date', 'start_date', 'implementation_duration',
        'implementation_duration_unit', 'royalty_interval_value',
        'royalty_interval_unit',
    )
    def _compute_contract_dates(self):
        for record in self:
            base_date = record.funding_date or record.start_date
            if not base_date:
                record.implementation_start_date = False
                record.implementation_end_date = False
                record.royalty_start_date = False
                record.first_royalty_due_date = False
                continue
            implementation_end = record._add_duration(
                base_date,
                record.implementation_duration or 0,
                record.implementation_duration_unit or 'days',
            )
            first_due = record._add_duration(
                implementation_end,
                record.royalty_interval_value or 1,
                record.royalty_interval_unit or 'years',
            )
            record.implementation_start_date = base_date
            record.implementation_end_date = implementation_end
            record.royalty_start_date = implementation_end
            record.first_royalty_due_date = first_due

    @api.depends('implementation_end_date', 'actual_implementation_end_date')
    def _compute_delayed_days(self):
        for record in self:
            if not record.implementation_end_date or not record.actual_implementation_end_date:
                record.delayed_days = 0
                continue
            delta = (record.actual_implementation_end_date - record.implementation_end_date).days
            record.delayed_days = max(delta, 0)

    @api.depends('receipt_move_id.state')
    def _compute_funding_status(self):
        for record in self:
            if not record.receipt_move_id:
                record.funding_status = 'not_funded'
            elif record.receipt_move_id.state == 'cancel':
                record.funding_status = 'cancelled'
            elif record.receipt_move_id.state == 'posted':
                record.funding_status = 'posted'
            else:
                record.funding_status = 'not_funded'

    @api.depends('royalty_line_ids.state', 'royalty_line_ids.expected_amount', 'royalty_line_ids.paid_amount')
    def _compute_royalty_totals(self):
        for record in self:
            paid = record.royalty_line_ids.filtered(lambda line: line.state == 'paid')
            pending = record.royalty_line_ids.filtered(lambda line: line.state in ('pending', 'due'))
            # Paid total reflects what was actually paid (partial/adjusted
            # payments included); expected_amount is only a fallback for
            # legacy lines marked paid without an amount.
            record.total_royalty_paid = sum(line.paid_amount or line.expected_amount for line in paid)
            record.total_royalty_pending = sum(pending.mapped('expected_amount'))

    def _compute_royalty_schedule_count(self):
        for record in self:
            record.royalty_schedule_count = len(record.royalty_line_ids.filtered(
                lambda line: line.active and line.state != 'cancelled'))

    def _compute_transfer_count(self):
        for record in self:
            record.transfer_count = len(record.transfer_ids)

    def _compute_amount_split_count(self):
        for record in self:
            record.amount_split_count = len(record.amount_split_ids)

    def _compute_commission_count(self):
        for record in self:
            record.commission_count = len(record.commission_record_ids)

    def _compute_incharge_commission_count(self):
        for record in self:
            record.incharge_commission_count = len(record.commission_record_ids.filtered(
                lambda c: c.stream_type == 'incharge'))

    @api.depends(
        'amount', 'product_id', 'project_id',
        'project_id.incharge_type', 'project_id.incharge_percent',
        'project_id.renewal_incharge_percent', 'project_id.incharge_base_price',
        'product_id.product_tmpl_id.incharge_type',
        'product_id.product_tmpl_id.incharge_percent',
        'product_id.product_tmpl_id.renewal_incharge_percent',
        'product_id.product_tmpl_id.incharge_base_price',
    )
    def _compute_incharge_preview(self):
        for record in self:
            config = record._get_incharge_config()
            if not config:
                record.incharge_rate_preview = 0.0
                record.incharge_renewal_rate_preview = 0.0
                record.incharge_pool_preview = 0.0
                record.incharge_config_source = False
                continue
            pool_base = record._get_incharge_pool_base(config)
            record.incharge_rate_preview = config.incharge_percent or 0.0
            record.incharge_renewal_rate_preview = record._get_incharge_renewal_rate(config)
            record.incharge_pool_preview = record.currency_id.round(
                pool_base * (config.incharge_percent or 0.0) / 100.0
            ) if record.currency_id else pool_base * (config.incharge_percent or 0.0) / 100.0
            record.incharge_config_source = _('Project: %s') % config.display_name \
                if config._name == 'project.project' else _('Product: %s') % config.display_name

    @api.depends(
        'amount', 'referrer_employee_id', 'project_id',
        'state', 'sb_candidate_ids', 'sb_percent', 'sb_renewal_percent',
    )
    def _compute_sb_preview(self):
        for record in self:
            record.sb_rate_preview = record.sb_percent or 0.0
            record.sb_renewal_rate_preview = record.sb_renewal_percent or 0.0
            pool = record._get_sb_pool_base() * (record.sb_percent or 0.0) / 100.0
            record.sb_pool_preview = record.currency_id.round(pool) \
                if record.currency_id else pool
            # SB is entered on the sale itself — there is no product/project source.
            record.sb_config_source = _('Entered on this investment')
            record.sb_eligible_preview_ids = [
                (6, 0, list(record._get_sb_eligible_employee_ids()))
            ]

    def _get_sb_config(self):
        """Resolve the SB configuration owner (project overrides product when
        the project's default Special Bonus % is set). Returns the owner record
        (project.project / product.template) or an empty recordset. Used to
        pre-fill the per-sale SB % and to keep the amount split at 100%."""
        self.ensure_one()
        project = self.project_id
        if project and project.split_special_bonus_percent:
            return project
        tmpl = self.product_id.product_tmpl_id
        if tmpl and tmpl.split_special_bonus_percent:
            return tmpl
        return self.env['product.template'].browse()

    def _get_config_sb_percent(self):
        """The default Year-1 SB % from project/product (0 if none)."""
        config = self._get_sb_config()
        return config.split_special_bonus_percent if config else 0.0

    def _get_sb_pool_base(self):
        """SB pool base is the full investment amount (percent method only)."""
        self.ensure_one()
        return self.amount or 0.0

    def _get_sb_renewal_rate(self):
        """Static SB rate repeated from Year 2 until maturity, frozen onto each
        renewal line at confirmation. Entered per sale on the investment."""
        self.ensure_one()
        return self.sb_renewal_percent or 0.0

    def _get_sb_eligible_employee_ids(self):
        """Employee ids eligible to receive Special Bonus on this investment.

        After confirmation the frozen ``sb_candidate_ids`` are authoritative
        (paid as sold). In draft (no frozen candidates yet) the eligible set is
        computed live from the current referrer hierarchy: upline employees
        skipped from normal commission because a nearer same-designation
        employee (with an active rule) was paid.
        """
        self.ensure_one()
        if self.sb_candidate_ids:
            return set(self.sb_candidate_ids.mapped('employee_id').ids)
        engine = self.env['mlm.commission.engine']
        chain = engine._get_upline(self.referrer_employee_id)
        _winners, skipped, _seen, _blocker = engine.resolve_designation_winners(chain, self.project_id)
        return {employee.id for _level, employee, _designation, _blocker_emp, _reason in skipped}

    def _get_skipped_designation_destination(self):
        """Resolve where a stacked/level-gap-bridged designation's commission
        goes when nobody occupies that rank in the actual referral chain:
        project overrides product overrides the system-wide setting
        (default 'employee' — the bridging employee keeps it, unchanged
        prior behavior)."""
        self.ensure_one()
        project = self.project_id
        if project and project.skipped_designation_destination != 'system':
            return project.skipped_designation_destination
        tmpl = self.product_id.product_tmpl_id
        if tmpl and tmpl.skipped_designation_destination != 'system':
            return tmpl.skipped_designation_destination
        return self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.skipped_designation_destination', 'employee')

    def _generate_sb_lines_from_designation_rules(self):
        """Build investment.sb.line rows from the FROZEN sb_candidate_ids
        (must already exist — call this only after
        ``_snapshot_commission_structure()``), grouping by designation and
        splitting each designation's configured Special Bonus rate (Year 1)
        equally among the eligible employees of that designation on THIS
        investment's chain. Fully replaces manual/auto SB-line picking
        (v19.0.2.1.27) — system-computed, never edited. Idempotent: no-op
        once sb_line_ids already exist for this record."""
        engine = self.env['mlm.commission.engine']
        for record in self:
            if record.sb_line_ids or not record.sb_candidate_ids:
                continue
            rows, unresolved = engine.generate_sb_lines(
                record.sb_candidate_ids, record.project_id, renewal=False)
            if rows:
                record.sb_line_ids = [(0, 0, row) for row in rows]
            if unresolved:
                record._post_sb_unresolved_designation_note(unresolved)

    def _post_sb_unresolved_designation_note(self, designations):
        """Non-blocking chatter note: an SB-eligible designation had no
        configured designation.sb.rule anywhere, so it received 0%. Mirrors
        the module's established silent-zero-with-a-note precedent
        (``_validate_designation_commission_resolvable``'s partial-shortfall
        note) — but this is NEVER blocking, even in a total-zero case,
        unlike Commission %'s hard block: Special Bonus is explicitly a
        softer, optional pool throughout this feature."""
        self.ensure_one()
        self.message_post(body=_(
            'Special Bonus: no configured rate found for these SB-eligible '
            'designations, so they received 0%%: %(designations)s. Add a '
            'Special Bonus rule for them (MLM Configuration → Special Bonus '
            'Rules) if this was not intentional.'
        ) % {'designations': ', '.join(designations.mapped('name'))})

    def _compute_unallocated_incharge_pool_count(self):
        for record in self:
            record.unallocated_incharge_pool_count = len(record.unallocated_incharge_pool_ids)

    def action_view_unallocated_incharge_pool(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Unallocated In-charge Pool'),
            'res_model': 'investment.incharge.pool',
            'view_mode': 'list,form',
            'domain': [('record_id', '=', self.id)],
            'context': {'default_record_id': self.id},
        }

    def action_view_incharge_commissions(self):
        self.ensure_one()
        return {
            'name': _('In-charge Commissions'),
            'type': 'ir.actions.act_window',
            'res_model': 'commission.record',
            'view_mode': 'list,form,pivot,graph',
            'domain': [('investment_record_id', '=', self.id), ('stream_type', '=', 'incharge')],
        }

    def action_view_commissions(self):
        self.ensure_one()
        return {
            'name': _('Commissions'),
            'type': 'ir.actions.act_window',
            'res_model': 'commission.record',
            'view_mode': 'list,form,pivot,graph',
            'domain': [('investment_record_id', '=', self.id)],
        }

    def action_view_amount_splits(self):
        self.ensure_one()
        return {
            'name': _('Amount Splits'),
            'type': 'ir.actions.act_window',
            'res_model': 'investment.amount.split',
            'view_mode': 'list,form',
            'domain': [('investment_record_id', '=', self.id)],
        }

    @api.model
    def _default_unsettled_amount_destination(self):
        value = self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.unsettled_amount_destination', 'company'
        )
        return value if value in ('company', 'agency') else 'company'

    @api.model
    def _default_unsettled_agency_partner(self):
        value = self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.unsettled_agency_partner_id'
        )
        try:
            partner = self.env['res.partner'].browse(int(value)).exists() if value else False
        except (TypeError, ValueError):
            partner = False
        return partner

    @api.model
    def _prepare_unsettled_routing_vals(self, project=False):
        """Return the routing copied from a project (or global fallback)."""
        if project:
            destination = project.unsettled_amount_destination or 'company'
            partner = project.unsettled_agency_partner_id
        else:
            destination = self._default_unsettled_amount_destination()
            partner = self._default_unsettled_agency_partner()
        if destination not in ('company', 'agency'):
            destination = 'company'
        return {
            'unsettled_amount_destination': destination,
            'unsettled_agency_partner_id': partner.id
                if destination == 'agency' and partner else False,
        }

    def _get_frozen_unsettled_routing(self):
        """Return the investment snapshot, with a safe legacy fallback."""
        self.ensure_one()
        destination = self.unsettled_amount_destination
        partner = self.unsettled_agency_partner_id
        if not destination:
            values = self._prepare_unsettled_routing_vals(self.project_id)
            destination = values['unsettled_amount_destination']
            partner = self.env['res.partner'].browse(
                values['unsettled_agency_partner_id']
            ) if values['unsettled_agency_partner_id'] else self.env['res.partner'].browse()
        return destination, partner

    def _freeze_unsettled_routing(self):
        """Refresh from the project and freeze before confirmation artifacts."""
        for record in self:
            values = record._prepare_unsettled_routing_vals(record.project_id)
            if (values['unsettled_amount_destination'] == 'agency'
                    and not values['unsettled_agency_partner_id']):
                raise UserError(_(
                    'Project %(project)s routes unsettled amounts to Agency, but no '
                    'Unsettled Agency Partner is configured. Set it on the project '
                    'before confirming investment %(investment)s.'
                ) % {
                    'project': record.project_id.display_name,
                    'investment': record.display_name,
                })
            record.with_context(skip_investment_sync=True).write(values)

    @api.onchange('project_id')
    def _onchange_project_unsettled_routing(self):
        for record in self:
            values = record._prepare_unsettled_routing_vals(record.project_id)
            record.unsettled_amount_destination = values['unsettled_amount_destination']
            record.unsettled_agency_partner_id = self.env['res.partner'].browse(
                values['unsettled_agency_partner_id']
            ) if values['unsettled_agency_partner_id'] else False

    @api.onchange('royalty_rate_id')
    def _onchange_royalty_rate_id(self):
        for record in self:
            if not record.royalty_rate_id:
                continue
            for field_name, value in record._prepare_royalty_rate_vals(record.royalty_rate_id).items():
                setattr(record, field_name, value)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for record in self:
            if record.product_id:
                project = record._get_project_from_investment_product(record.product_id)
                if not project:
                    product_name = record.product_id.display_name
                    record.product_id = False
                    record.project_id = False
                    return {
                        'warning': {
                            'title': _('Invalid Product'),
                            'message': _(
                                'The selected investment product "%s" is not linked to a real estate project. '
                                'Please update the product settings before creating an investment.'
                            ) % product_name,
                        }
                    }

                values = record._prepare_rule_vals_from_product(record.product_id)
                for field_name, value in values.items():
                    setattr(record, field_name, value)
                # When a user already chose a reusable Royalty Rate, keep that
                # preset as the final royalty rule even if the product changes.
                if record.royalty_rate_id:
                    for field_name, value in record._prepare_royalty_rate_vals(record.royalty_rate_id).items():
                        setattr(record, field_name, value)
                min_amount, _max_amount = record._get_product_amount_limits(record.product_id)
                if not record.amount and min_amount:
                    record.amount = min_amount
                # Show the project's default in-charge people IMMEDIATELY on
                # product selection (not only after the first save) so the
                # form reflects who will be paid in real time.
                if not record.incharge_line_ids and project.default_incharge_line_ids:
                    record.incharge_line_ids = [
                        (0, 0, {
                            'employee_id': line.employee_id.id,
                            'share_percent': line.share_percent,
                        })
                        for line in project.default_incharge_line_ids
                    ]
                # Pre-fill the Special Bonus % from the project/product default
                # (project overrides product). Editable per sale.
                config = record._get_sb_config()
                if config and not record.sb_percent:
                    record.sb_percent = config.split_special_bonus_percent or 0.0
                if config and not record.sb_renewal_percent:
                    record.sb_renewal_percent = config.renewal_special_bonus_percent or 0.0

    # ==================== CONSTRAINTS / CREATE ====================

    @api.constrains(
        'amount', 'tier_id', 'duration_years', 'product_id',
        'royalty_interval_value', 'royalty_tenure_value', 'royalty_type',
        'royalty_percentage', 'fixed_royalty_amount',
    )
    def _check_investment_rules(self):
        for record in self:
            if record.amount <= 0:
                raise ValidationError(_('Investment amount must be greater than zero.'))
            if record.product_id:
                tmpl = record.product_id.product_tmpl_id
                if not record._get_project_from_investment_product(record.product_id):
                    raise ValidationError(record._get_product_project_required_message(record.product_id))
                min_amount, max_amount = record._get_product_amount_limits(record.product_id)
                if min_amount and record.amount < min_amount:
                    raise ValidationError(_('Amount %s is below the minimum %s for product %s.') % (
                        record.amount, min_amount, tmpl.display_name))
                if max_amount and record.amount > max_amount:
                    raise ValidationError(_('Amount %s exceeds the maximum %s for product %s.') % (
                        record.amount, max_amount, tmpl.display_name))
                if record.royalty_interval_value <= 0:
                    raise ValidationError(_('Royalty interval must be greater than zero.'))
                if record.royalty_tenure_value <= 0:
                    raise ValidationError(_('Royalty tenure must be greater than zero.'))
                if record._get_tenure_months() < record._get_interval_months():
                    raise ValidationError(_('Royalty tenure cannot be shorter than the royalty interval.'))
                if record.royalty_type == 'percent' and record.royalty_percentage < 0:
                    raise ValidationError(_('Royalty percentage cannot be negative.'))
                if record.royalty_type == 'fixed' and record.fixed_royalty_amount <= 0:
                    raise ValidationError(_('Fixed royalty amount must be greater than zero.'))
            else:
                if record.duration_years <= 0:
                    raise ValidationError(_('Investment duration must be greater than zero.'))
                if record.tier_id:
                    if record.amount < record.tier_id.min_amount:
                        raise ValidationError(_('Amount %s is below the minimum %s for tier %s.') % (
                            record.amount, record.tier_id.min_amount, record.tier_id.name))
                    if record.tier_id.max_amount and record.amount > record.tier_id.max_amount:
                        raise ValidationError(_('Amount %s exceeds the maximum %s for tier %s.') % (
                            record.amount, record.tier_id.max_amount, record.tier_id.name))
                    if record.duration_years < record.tier_id.min_duration_years:
                        raise ValidationError(_('Duration must be at least %s years for tier %s.') % (
                            record.tier_id.min_duration_years, record.tier_id.name))

    _ROYALTY_RULE_FIELDS = {
        'royalty_interval_value', 'royalty_interval_unit',
        'royalty_tenure_value', 'royalty_tenure_unit',
        'royalty_type', 'royalty_percentage', 'fixed_royalty_amount',
        'royalty_rate_id',
    }

    _UNSETTLED_ROUTING_FIELDS = {
        'unsettled_amount_destination', 'unsettled_agency_partner_id',
    }

    def _check_royalty_rate_authorized(self, vals, creating=False):
        """Keep the final royalty rule editable only while the investment is Draft.

        Administrators manage the reusable ``investment.royalty.rate`` master
        records. Investment users select a preset and may adjust the copied
        values on their own draft investment. Once confirmed, the rule is
        frozen because royalty schedules and commissions already depend on it.
        Internal synchronization is exempt.
        """
        if self.env.context.get('skip_investment_sync') or creating:
            return
        present = self._ROYALTY_RULE_FIELDS.intersection(vals)
        if not present:
            return
        locked = self.filtered(lambda record: record.state != 'draft')
        if locked:
            raise UserError(_(
                'Royalty interval, tenure, type, percentage, and fixed amount can only be changed while the investment is in Draft. '
                'Reset the investment to Draft through the authorized workflow before changing its royalty rule.'
            ))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            explicit_fields = set(vals)
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('investment.record') or _('New')
            product = self.env['product.product'].browse(vals.get('product_id')) if vals.get('product_id') else False
            if product:
                if not self._get_project_from_investment_product(product):
                    raise ValidationError(self._get_product_project_required_message(product))
                defaults = self._prepare_rule_vals_from_product(product)
                self._check_royalty_rate_authorized(vals, creating=True)
                for field_name, value in defaults.items():
                    vals.setdefault(field_name, value)
                vals.setdefault('original_product_id', product.id)
                vals.setdefault('internal_product_id', product.id)
            else:
                self._check_royalty_rate_authorized(vals, creating=True)
            rate = self.env['investment.royalty.rate'].browse(vals.get('royalty_rate_id')) if vals.get('royalty_rate_id') else False
            if rate:
                rate_vals = self._prepare_royalty_rate_vals(rate)
                for field_name, value in rate_vals.items():
                    if field_name not in explicit_fields:
                        vals[field_name] = value
            if vals.get('project_id'):
                vals.setdefault('original_project_id', vals['project_id'])
                vals.setdefault('internal_project_id', vals['project_id'])
                project = self.env['project.project'].browse(vals['project_id'])
                vals.update(self._prepare_unsettled_routing_vals(project))
        records = super().create(vals_list)
        with_extra = records.filtered(lambda r: r.first_period_extra_percent)
        if with_extra:
            with_extra._check_first_period_extra_authorized({})
            with_extra.with_context(skip_investment_sync=True).write({
                'first_period_extra_approved_by': self.env.user.id,
                'first_period_extra_approved_date': fields.Date.context_today(self),
            })
        records._apply_project_default_incharge_lines()
        return records

    def write(self, vals):
        self._check_royalty_rate_authorized(vals)
        if (self._UNSETTLED_ROUTING_FIELDS.intersection(vals)
                and not self.env.context.get('skip_investment_sync')):
            # These are project-controlled snapshot fields. A readonly onchange
            # may still include them in a web-client payload, so silently discard
            # direct edits instead of raising; project changes are synchronized
            # below and confirmation refreshes/finalizes the snapshot.
            vals = dict(vals)
            for field_name in self._UNSETTLED_ROUTING_FIELDS:
                vals.pop(field_name, None)
        if 'first_period_extra_percent' in vals:
            self._check_first_period_extra_authorized(vals)
        res = super().write(vals)
        if 'first_period_extra_percent' in vals:
            for record in self:
                if record.first_period_extra_percent and not record.first_period_extra_approved_by:
                    record.with_context(skip_investment_sync=True).write({
                        'first_period_extra_approved_by': self.env.user.id,
                        'first_period_extra_approved_date': fields.Date.context_today(record),
                    })
                elif not record.first_period_extra_percent:
                    record.with_context(skip_investment_sync=True).write({
                        'first_period_extra_approved_by': False,
                        'first_period_extra_approved_date': False,
                    })
        if self.env.context.get('skip_investment_sync'):
            return res
        for record in self:
            sync_vals = {}
            if 'product_id' in vals and record.product_id:
                sync_vals.update(record._prepare_rule_vals_from_product(record.product_id))
                # Never overwrite a royalty value explicitly supplied by the
                # user in this same write call.
                for field_name in self._ROYALTY_RULE_FIELDS.intersection(vals):
                    sync_vals.pop(field_name, None)
            if 'project_id' in vals and record.project_id and record.state == 'draft':
                sync_vals.update(record._prepare_unsettled_routing_vals(record.project_id))
            if record.state != 'draft':
                for field_name in self._UNSETTLED_ROUTING_FIELDS:
                    sync_vals.pop(field_name, None)
            if record.product_id and not record.original_product_id:
                sync_vals['original_product_id'] = record.product_id.id
            if record.product_id and not record.internal_product_id:
                sync_vals['internal_product_id'] = record.product_id.id
            project_id = sync_vals.get('project_id') or record.project_id.id
            if project_id and not record.original_project_id:
                sync_vals['original_project_id'] = project_id
            if project_id and not record.internal_project_id:
                sync_vals['internal_project_id'] = project_id
            # Product/project defaults are applied first. A selected royalty
            # preset then wins, while any explicit values in the same write()
            # remain the user's per-investment override.
            if record.royalty_rate_id and ('royalty_rate_id' in vals or 'product_id' in vals):
                for field_name, value in record._prepare_royalty_rate_vals(record.royalty_rate_id).items():
                    if field_name not in vals:
                        sync_vals[field_name] = value
            if sync_vals:
                record.with_context(skip_investment_sync=True).write(sync_vals)
        return res

    # ==================== ACTIONS ====================

    def unlink(self):
        """Block hard deletion of investments with posted financial activity.

        Only draft (never funded) or terminated (already reversed) records are
        safe to delete outright. Anything confirmed/active/matured must be
        terminated first so linked royalty schedules and commissions are
        reversed properly instead of leaving orphaned journal entries.
        """
        Royalty = self.env['investment.royalty.line'].sudo().with_context(active_test=False)
        Pool = self.env['investment.incharge.pool'].sudo().with_context(active_test=False)
        non_deletable = self.filtered(lambda rec:
            rec.state != 'draft'
            or rec.receipt_move_id
            or Royalty.search_count([('record_id', '=', rec.id)])
            or rec.renewal_line_ids
            or rec.commission_structure_ids
            or Pool.search_count([('record_id', '=', rec.id)])
            or self.env['commission.record'].sudo().with_context(active_test=False).search_count([
                ('investment_record_id', '=', rec.id)
            ])
        )
        if non_deletable:
            raise UserError(_(
                'You cannot delete investment record(s) %s because they are confirmed or have '
                'financial/schedule history. Preserve the audit trail and use the authorized '
                'termination, reversal, cancellation, or archive workflow instead.'
            ) % ', '.join(non_deletable.mapped('display_name')))
        return super().unlink()

    def action_confirm(self):
        # Strip default_* keys from the caller's context (e.g. a create-form
        # action passing default_state='draft'): they would otherwise leak
        # into every record created by the confirmation cascade — royalty
        # lines, renewal lines, commissions — whose state selections differ.
        self = self.with_context(clean_context(self.env.context))
        for record in self:
            if record.state != 'draft':
                raise UserError(_('Only draft investments can be confirmed.'))
            if not record.referrer_employee_id:
                raise UserError(_(
                    'Investment %s has no "Referred By" employee. This drives the whole '
                    'commission cascade (designation + in-charge) — set it before confirming.'
                ) % record.display_name)
            record._sync_product_defaults(preserve_royalty=True)
            record._freeze_unsettled_routing()
            record._check_effective_royalty_configured()
            record._validate_incharge_lines()
            record._validate_designation_commission_resolvable()
            record._validate_renewal_commission_structure()
            record._generate_royalty_schedule()
            record._snapshot_commission_structure()
            record._generate_sb_lines_from_designation_rules()
            record._validate_sb_lines()
            record._reserve_unallocated_incharge_pool()
            record._cascade_investment_sale_commission()
            record._cascade_incharge_commission()
            record._cascade_sb_commission()
            record._generate_renewal_schedule()
            record._distribute_all_renewal_commissions()
            record.state = 'confirmed'
            record.message_post(body=_(
                'Investment confirmed. Royalty schedule generated and Investment Sale '
                'commission created from the frozen commission structure.'
            ))

    def _check_effective_royalty_configured(self):
        """An investment must never go royalty-active with a 0.00 royalty
        (QA BUG_010): percent type needs a positive percentage (or a tier
        default for legacy contracts), fixed type a positive amount."""
        self.ensure_one()
        if self.royalty_type == 'percent':
            effective = self.royalty_percentage or (
                self.tier_id.default_royalty_percent if self.tier_id else 0.0)
            if effective <= 0:
                raise UserError(_(
                    'Investment %s has a 0.00%% annual royalty. Set a valid Royalty '
                    'Percentage (on the record, product or project) before confirming — '
                    'otherwise the whole royalty schedule would generate at 0.00.'
                ) % self.display_name)
        elif self.royalty_type == 'fixed' and (self.fixed_royalty_amount or 0.0) <= 0:
            raise UserError(_(
                'Investment %s uses a fixed royalty of 0.00. Set a positive Fixed '
                'Royalty Amount before confirming.'
            ) % self.display_name)

    def action_regenerate_commission_structure(self):
        """Rebuild the frozen DESIGNATION commission for an already-confirmed
        investment whose structure came out empty or incomplete.

        Why this exists (real production need, 2026-08-06): an investment
        confirmed while its designation rates didn't resolve for its
        product/project froze an EMPTY structure and paid zero designation
        commission. ``_snapshot_commission_structure`` deliberately never
        re-runs on a record that already has rows, and the 19.0.2.1.17
        backfill migration only runs once — so after fixing the rate
        configuration there was no way to make those investments pay. This is
        that way: explicit, per-record, manager-only, and only where nothing
        has been paid yet.

        Scope is deliberately narrow — ONLY the designation streams
        (``invest_sale`` / ``invest_renewal``) and their frozen rows are
        rebuilt. In-charge, Special Bonus and royalty are driven by their own
        frozen lines/candidates and are left completely untouched, so this can
        never disturb money that was calculated by a different mechanism.
        """
        Commission = self.env['commission.record'].sudo()
        if not self.env.user.has_group('installment_management.group_investment_manager'):
            raise UserError(_('Only an Investment Manager can regenerate a commission structure.'))
        for record in self:
            if record.state not in ('confirmed', 'active', 'matured'):
                raise UserError(_(
                    'Only a confirmed/active/matured investment can have its commission '
                    'structure regenerated (%(name)s is %(state)s).'
                ) % {'name': record.name, 'state': record.state})
            designation_commissions = Commission.with_context(active_test=False).search([
                ('investment_record_id', '=', record.id),
                ('stream_type', 'in', ('invest_sale', 'invest_renewal', 'referral')),
            ])
            blocked = designation_commissions.filtered(
                lambda c: c.state == 'paid' or c.withdrawal_id or c.balance_adjustment_id)
            if blocked:
                raise UserError(_(
                    'Cannot regenerate %(name)s: designation commission(s) %(refs)s are '
                    'already paid, withdrawn or consumed by a balance adjustment. Reverse '
                    'those financial transactions first.'
                ) % {'name': record.name, 'refs': ', '.join(blocked.mapped('name'))})

            before_count = len(designation_commissions)
            before_total = sum(designation_commissions.mapped('commission_amount'))
            designation_commissions.unlink()
            record.commission_structure_ids.sudo().unlink()
            record.invalidate_recordset(['commission_structure_ids'])

            record._snapshot_commission_structure()
            record._cascade_investment_sale_commission()
            # Renewal years: re-distribute for every line whose year already
            # ran (state != pending), matching how funding backfills them.
            engine = self.env['mlm.commission.engine']
            for line in record.renewal_line_ids.filtered(lambda l: l.state != 'pending'):
                engine.distribute_renewal(line)
            record._backfill_skipped_designation_remainders()

            after = Commission.search([
                ('investment_record_id', '=', record.id),
                ('stream_type', 'in', ('invest_sale', 'invest_renewal', 'referral')),
            ])
            after_total = sum(after.mapped('commission_amount'))
            record.message_post(body=_(
                'Designation commission structure regenerated by %(user)s: %(rows)d frozen '
                'rate row(s); designation commission records %(before_count)d (%(before_total).2f) '
                '-> %(after_count)d (%(after_total).2f). In-charge, Special Bonus and royalty '
                'were not touched. Review the new Pending records before approving.'
            ) % {
                'user': self.env.user.name,
                'rows': len(record.commission_structure_ids),
                'before_count': before_count, 'before_total': before_total,
                'after_count': len(after), 'after_total': after_total,
            })
        return True

    def action_reset_to_draft(self):
        """Reset an eligible confirmed investment back to Draft so in-charge
        lines / terms can be fixed and the record re-confirmed (QA ENH_009).

        Only managers may do this, and only while nothing has been paid out:
        no posted funding, no paid/withdrawn commissions, no paid royalty.
        All confirm-time artifacts (frozen structure, unpaid commissions,
        royalty + renewal schedules) are removed so re-confirmation
        regenerates them cleanly from the edited configuration."""
        if not self.env.user.has_group('installment_management.group_investment_manager'):
            raise UserError(_('Only an Investment Manager can reset an investment to draft.'))
        Commission = self.env['commission.record'].sudo()
        for record in self:
            if record.state != 'confirmed':
                raise UserError(_(
                    'Only confirmed investments can be reset to draft (%s is %s). '
                    'Funded/active investments must be terminated instead.'
                ) % (record.name, record.state))
            if record.receipt_move_id and record.receipt_move_id.state == 'posted':
                raise UserError(_(
                    'Cannot reset %s: funding is already posted. Reverse the funding '
                    'entry first or terminate the investment.') % record.name)
            commissions = Commission.with_context(active_test=False).search([
                ('investment_record_id', '=', record.id)
            ])
            blocked = commissions.filtered(
                lambda c: c.state in ('paid',) or c.withdrawal_id)
            if blocked:
                raise UserError(_(
                    'Cannot reset %s: commission(s) %s are already paid or linked to a '
                    'withdrawal.') % (record.name, ', '.join(blocked.mapped('name'))))
            royalty_lines = self.env['investment.royalty.line'].sudo().with_context(
                active_test=False
            ).search([('record_id', '=', record.id)])
            if royalty_lines.filtered(lambda l: l.state == 'paid' or l.accounting_move_ids):
                raise UserError(_(
                    'Cannot reset %s: royalty lines already contain payment or reversal '
                    'accounting history.') % record.name)
            commissions.unlink()
            record.commission_structure_ids.sudo().unlink()
            self.env['investment.incharge.pool'].sudo().with_context(active_test=False).search([
                ('record_id', '=', record.id)
            ]).unlink()
            record.renewal_line_ids.sudo().unlink()
            royalty_lines.unlink()
            record.state = 'draft'
            record.message_post(body=_(
                'Reset to draft: unpaid commissions, frozen commission structure and '
                'royalty/renewal schedules were removed. Adjust the configuration '
                '(including in-charge lines) and confirm again to regenerate them.'))
        return True

    def action_register_funding(self):
        # Same context hygiene as action_confirm: funding regenerates the
        # royalty schedule and creates splits/commissions.
        self = self.with_context(clean_context(self.env.context))
        for record in self:
            # Serialize concurrent funding requests. A repeated RPC/click can
            # never create a second receipt entry or activate twice.
            self.env.cr.execute(
                'SELECT id FROM investment_record WHERE id = %s FOR UPDATE',
                (record.id,),
            )
            record.invalidate_recordset(['state', 'receipt_move_id', 'funding_status'])
            if record.state != 'confirmed':
                raise UserError(_(
                    'Funding can only be posted after the investment is confirmed (%s is %s).'
                ) % (record.name, record.state))
            if record.receipt_move_id and record.receipt_move_id.state == 'posted':
                raise UserError(_('Funding is already posted for %s.') % record.name)
            if record.royalty_line_ids.filtered(lambda line: line.state == 'paid'):
                raise UserError(_(
                    'Cannot re-register funding for %s: royalty lines were already paid. '
                    'Regenerating the schedule would duplicate the paid periods.'
                ) % record.name)
            payment_date = fields.Date.context_today(record)
            move = record._create_funding_receipt_move(payment_date)
            record.write({
                'receipt_move_id': move.id,
                # Show the journal actually used, even when it came from the
                # system configuration rather than a per-record override.
                'receipt_journal_id': move.journal_id.id,
                'funding_date': payment_date,
            })
            record._generate_royalty_schedule(force=True)
            split = self.env['investment.amount.split']._create_for_investment(record)
            # Renewal commissions are distributed at CONFIRM (whole tenure
            # visible from day one), but the per-year company-saving records
            # need the initial split, which only exists now: backfill them.
            engine = self.env['mlm.commission.engine']
            for renewal in record.renewal_line_ids.filtered(lambda line: line.state == 'due'):
                engine._record_renewal_company_saving(
                    renewal,
                    renewal.commission_record_ids.filtered(lambda c: c.state != 'cancelled'),
                )
                # Same reason: a renewal-year stacked/level-gap-bridged
                # designation routed to Company/Administration/Agency
                # creates no commission.record, so its amount is recomputed
                # from the frozen structure now that the split exists.
                diverted = engine._get_renewal_diverted_amounts(renewal)
                if diverted:
                    record._record_skipped_designation_adjustment(
                        renewal.year_number, diverted, renewal.due_date)
            # Undistributed Special Bonus (recipients selected for < 100% of the
            # pool, or none) is retained by the company — record it now that the
            # initial split exists.
            record._backfill_sb_company_remainders()
            # Year-1 stacked/level-gap-bridged designation commission routed
            # to Company/Administration/Agency (Skipped Designation
            # Destination setting) — also needs the initial split.
            record._backfill_skipped_designation_remainders()
            # An In-charge pool reserved at confirm (no recipient selected) now
            # that funding is posted: auto-allocate the full balance to the
            # configured default destination (Company or Agency) instead of
            # leaving it open awaiting manual allocation.
            record.unallocated_incharge_pool_ids.filtered(
                lambda pool: pool.state == 'open').sudo()._auto_route_default()
            if split:
                record.message_post(body=_(
                    'Funding receipt posted: %(move)s. Amount split recorded (%(split)s): '
                    'Company %(company)s / Agency %(agency)s / Administration '
                    '%(administration)s / Commission %(commission)s.'
                ) % {
                    'move': move.name,
                    'split': split.name,
                    'company': split.company_amount,
                    'agency': split.agency_amount,
                    'administration': split.administration_amount,
                    'commission': split.commission_amount,
                })
            else:
                record.message_post(body=_('Funding receipt posted: %s') % move.name)
            # Funding and activation are one atomic workflow. If any step above
            # fails, the transaction rolls back and the investment stays confirmed.
            record._cascade_investment_sale_commission()
            record.state = 'active'
            record.message_post(body=_(
                'Funding posted successfully. Investment automatically activated and royalty phase started. '
                'Year-1 commissions stay Pending until every year-1 royalty payment is posted.'
            ))
        return True

    def action_activate(self):
        for record in self:
            if record.state != 'confirmed':
                raise UserError(_('Only confirmed investments can be activated.'))
            if record.funding_status != 'posted':
                raise UserError(_('Post Funding first. Investments activate automatically after successful funding.'))
            # Sale commission is created at confirmation; this only starts the
            # royalty phase. The cascade call remains as a safety net for old
            # records confirmed before the confirm-time commission existed.
            record._cascade_investment_sale_commission()
            record.state = 'active'
            record.message_post(body=_('Investment activated. Royalty phase started.'))

    def action_mature(self):
        today = fields.Date.context_today(self)
        for record in self:
            if record.state != 'active':
                raise UserError(_('Only active investments can be matured (%s is %s).') % (record.name, record.state))
            if record.end_date and record.end_date > today:
                raise UserError(_(
                    'Investment %s only matures on %s. It cannot be matured before its maturity date.'
                ) % (record.name, record.end_date))
        self.write({'state': 'matured'})

    def action_terminate(self):
        for record in self:
            record.royalty_line_ids.filtered(lambda line: line.state in ('pending', 'due')).write({'state': 'cancelled'})
            record.renewal_line_ids.filtered(lambda line: line.state == 'pending').write({'state': 'cancelled'})
            record.state = 'terminated'
            record.message_post(body=_('Investment terminated; pending royalty and renewal lines cancelled.'))

    def action_view_royalty(self):
        self.ensure_one()
        return {
            'name': _('Royalty Schedule'),
            'type': 'ir.actions.act_window',
            'res_model': 'investment.royalty.line',
            'view_mode': 'list,form',
            'domain': [('record_id', '=', self.id)],
            # Cancelled lines stay reachable via the "Cancelled" filter but
            # are hidden by default (QA ENH_011).
            'context': {'default_record_id': self.id, 'search_default_active_lines': 1},
        }

    def action_view_transfers(self):
        self.ensure_one()
        return {
            'name': _('Investment Transfers'),
            'type': 'ir.actions.act_window',
            'res_model': 'investment.transfer',
            'view_mode': 'list,form',
            'domain': [('record_id', '=', self.id)],
            'context': {
                'default_record_id': self.id,
                'default_partner_id': self.partner_id.id,
            },
        }

    def action_view_receipt_move(self):
        self.ensure_one()
        if not self.receipt_move_id:
            raise UserError(_('No funding receipt is linked to this investment.'))
        return {
            'name': _('Funding Receipt'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': self.receipt_move_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # ==================== ROYALTY SCHEDULE ====================

    def _generate_royalty_schedule(self, force=False, from_date=False, product=False, transfer=False):
        for record in self:
            if force:
                record._cancel_unpaid_royalty_lines(from_date=from_date)
            elif record.royalty_line_ids.filtered(lambda line: line.state != 'cancelled'):
                continue

            if product or record.product_id:
                record._generate_product_royalty_schedule(
                    product=product,
                    from_date=from_date,
                    transfer=transfer,
                )
            else:
                record._generate_legacy_royalty_schedule()

    def _generate_product_royalty_schedule(self, product=False, from_date=False, transfer=False):
        RoyaltyLine = self.env['investment.royalty.line']
        for record in self:
            selected_product = product or record.product_id
            if not selected_product:
                continue
            record._sync_product_defaults(product=selected_product, keep_existing=True)
            interval_months = record._get_interval_months()
            tenure_months = record._get_tenure_months()
            base_start = record.royalty_start_date or record.implementation_end_date or record.start_date
            if not base_start or interval_months <= 0 or tenure_months <= 0:
                continue

            schedule_start = max(base_start, from_date) if from_date else base_start
            schedule_end = base_start + relativedelta(months=tenure_months)
            if schedule_start >= schedule_end:
                continue

            existing_count = len(record.royalty_line_ids.filtered(lambda line: line.state != 'cancelled'))
            sequence = existing_count + 1
            cursor = schedule_start
            product_project = record._get_project_from_investment_product(selected_product)
            if not product_project:
                raise ValidationError(record._get_product_project_required_message(selected_product))

            # Build the list of periods first so the *last* one can absorb any
            # rounding remainder, instead of rounding each period independently
            # (which drifts the total short of the true expected amount — see
            # account_payment_term._compute_terms for the same "last line is
            # always the balance" pattern in Odoo core).
            periods = []
            guard = 0
            while cursor < schedule_end and guard < 600:
                due_date = cursor + relativedelta(months=interval_months)
                if due_date > schedule_end:
                    due_date = schedule_end
                periods.append((cursor, due_date))
                cursor = due_date
                guard += 1

            # The correction total is based on the periods actually being
            # generated (each conceptually worth one full unrounded cycle
            # amount), NOT the full tenure: with ``from_date`` set (partial
            # regeneration after a transfer) only a window of the tenure is
            # regenerated, and a full-tenure total would wrongly dump the
            # missing earlier periods' value onto the final line.
            currency = record.currency_id
            total_royalty = None
            if record.royalty_type == 'percent' and periods:
                cycle_unrounded = record._compute_cycle_royalty_amount(interval_months)
                total_royalty = currency.round(cycle_unrounded * len(periods))

            line_values = []
            allocated = 0.0
            for idx, (period_start, due_date) in enumerate(periods):
                is_last = idx == len(periods) - 1
                if total_royalty is not None and is_last:
                    amount = currency.round(total_royalty - allocated)
                else:
                    amount = currency.round(record._compute_cycle_royalty_amount(interval_months))
                allocated += amount
                # Year number comes from the period's actual offset from the
                # royalty start, not from the running sequence: after a
                # partial regeneration (transfer) the sequence restarts from
                # the surviving-line count and would mislabel the years.
                offset = relativedelta(period_start, base_start)
                year_number = max((offset.years * 12 + offset.months) // 12 + 1, 1)
                line_values.append({
                    'record_id': record.id,
                    'partner_id': record.partner_id.id,
                    'project_id': (product_project or record.project_id).id,
                    'product_id': selected_product.id,
                    'year_number': year_number,
                    'period_number': sequence,
                    'period_start': period_start,
                    'period_end': due_date,
                    'due_date': due_date,
                    'royalty_rate': record.royalty_percentage if record.royalty_type == 'percent' else 0.0,
                    'expected_amount': amount,
                    'transfer_id': transfer.id if transfer else False,
                })
                sequence += 1
            if line_values:
                RoyaltyLine.create(line_values)
                record._apply_first_period_royalty_extra()

    def _apply_first_period_royalty_extra(self):
        """First-period dividend override for delayed implementations.

        The decision (percentage, reason, who approved it, when) lives on
        THIS record — not the project — so it's naturally frozen: later
        project/preset edits never touch an already-decided contract. Applied
        once per schedule generation (idempotent via the flag on the line)."""
        self.ensure_one()
        if not self.first_period_extra_percent:
            return
        first = self.royalty_line_ids.filtered(
            lambda l: l.state == 'pending' and not l.first_period_extra_applied
        ).sorted('due_date')[:1]
        if not first or first.period_number != 1:
            return
        extra = self.currency_id.round(self.amount * self.first_period_extra_percent / 100.0)
        if extra <= 0:
            return
        first.write({
            'expected_amount': first.expected_amount + extra,
            'first_period_extra_applied': True,
            'note': _(
                'First-period override: +%(percent).2f%% (%(extra).2f), approved by '
                '%(approver)s on %(date)s. Delayed %(days)d day(s) beyond the standard '
                'implementation date. Reason: %(reason)s'
            ) % {
                'percent': self.first_period_extra_percent,
                'extra': extra,
                'approver': self.first_period_extra_approved_by.name or _('not recorded'),
                'date': self.first_period_extra_approved_date or _('not recorded'),
                'days': self.delayed_days,
                'reason': self.first_period_extra_reason or _('not specified'),
            },
        })
        self.message_post(body=_(
            'First royalty period increased by %(percent).2f%% (+%(extra).2f) — '
            'delay compensation approved by %(approver)s. Later periods keep the standard rate.'
        ) % {
            'percent': self.first_period_extra_percent,
            'extra': extra,
            'approver': self.first_period_extra_approved_by.name or self.env.user.name,
        })

    def _check_first_period_extra_authorized(self, vals):
        """Only managers may set/change the First-Period Extra % (defense in
        depth beyond the view's group restriction — closes the API/RPC gap)."""
        if not self.env.user.has_group('installment_management.group_investment_manager'):
            raise UserError(_(
                'Only an Investment Manager can approve a First-Period Extra %.'
            ))

    @api.constrains('sb_percent', 'sb_renewal_percent')
    def _check_sb_percent(self):
        for record in self:
            for value, label in ((record.sb_percent, _('Special Bonus %% (Year 1)')),
                                 (record.sb_renewal_percent, _('Special Bonus %% (Year 2 Onward)'))):
                if not (0 <= value <= 100):
                    raise ValidationError(_(
                        '%(label)s on %(rec)s must be between 0 and 100.'
                    ) % {'label': label, 'rec': record.display_name})

    @api.constrains('first_period_extra_percent')
    def _check_first_period_extra_percent(self):
        for record in self:
            if not (0 <= record.first_period_extra_percent <= 100):
                raise ValidationError(_(
                    'First-Period Extra %% on %s must be between 0 and 100.') % record.display_name)
            cap = record.project_id.first_period_extra_max_percent if record.project_id else 0.0
            if cap and record.first_period_extra_percent > cap:
                raise ValidationError(_(
                    'First-Period Extra %% on %(record)s is %(percent).2f%%, which exceeds the '
                    '%(cap).2f%% policy cap configured on project %(project)s.'
                ) % {
                    'record': record.display_name,
                    'percent': record.first_period_extra_percent,
                    'cap': cap,
                    'project': record.project_id.display_name,
                })

    def _generate_legacy_royalty_schedule(self):
        """Create legacy investment.royalty.line rows based on royalty.config."""
        for record in self:
            config = self.env['royalty.config'].search([
                ('project_id', '=', record.project_id.id),
            ], limit=1)
            if not config:
                _logger.warning('No royalty.config for project %s; skipping schedule generation.', record.project_id.name)
                continue
            if not record.tier_id:
                raise UserError(_('Legacy investments without a product need an investment tier.'))

            currency = record.currency_id
            yearly_amount = record.amount * (record.tier_id.default_royalty_percent / 100.0)
            yearly_amount_rounded = currency.round(yearly_amount)
            lines = []
            for year in range(1, record.duration_years + 1):
                year_start = record.start_date + relativedelta(years=year - 1)

                # For sub-yearly frequencies, round each period but let the
                # last period of the year absorb the rounding remainder so
                # the periods always sum to the true yearly amount (same
                # "last line is the balance" pattern used in Odoo core's
                # account_payment_term._compute_terms).
                if config.frequency == 'monthly':
                    allocated = 0.0
                    for month in range(12):
                        period_start = year_start + relativedelta(months=month)
                        period_end = period_start + relativedelta(months=1, days=-1)
                        if month == 11:
                            amount = currency.round(yearly_amount_rounded - allocated)
                        else:
                            amount = currency.round(yearly_amount / 12.0)
                        allocated += amount
                        lines.append({
                            'record_id': record.id,
                            'partner_id': record.partner_id.id,
                            'project_id': record.project_id.id,
                            'year_number': year,
                            'period_number': month + 1,
                            'period_start': period_start,
                            'period_end': period_end,
                            'due_date': period_end,
                            'royalty_rate': record.tier_id.default_royalty_percent,
                            'expected_amount': amount,
                        })
                elif config.frequency == 'quarterly':
                    allocated = 0.0
                    for quarter in range(4):
                        period_start = year_start + relativedelta(months=quarter * 3)
                        period_end = period_start + relativedelta(months=3, days=-1)
                        if quarter == 3:
                            amount = currency.round(yearly_amount_rounded - allocated)
                        else:
                            amount = currency.round(yearly_amount / 4.0)
                        allocated += amount
                        lines.append({
                            'record_id': record.id,
                            'partner_id': record.partner_id.id,
                            'project_id': record.project_id.id,
                            'year_number': year,
                            'period_number': quarter + 1,
                            'period_start': period_start,
                            'period_end': period_end,
                            'due_date': period_end,
                            'royalty_rate': record.tier_id.default_royalty_percent,
                            'expected_amount': amount,
                        })
                elif config.frequency == 'half_yearly':
                    allocated = 0.0
                    for half in range(2):
                        period_start = year_start + relativedelta(months=half * 6)
                        period_end = period_start + relativedelta(months=6, days=-1)
                        if half == 1:
                            amount = currency.round(yearly_amount_rounded - allocated)
                        else:
                            amount = currency.round(yearly_amount / 2.0)
                        allocated += amount
                        lines.append({
                            'record_id': record.id,
                            'partner_id': record.partner_id.id,
                            'project_id': record.project_id.id,
                            'year_number': year,
                            'period_number': half + 1,
                            'period_start': period_start,
                            'period_end': period_end,
                            'due_date': period_end,
                            'royalty_rate': record.tier_id.default_royalty_percent,
                            'expected_amount': amount,
                        })
                elif config.frequency == 'yearly':
                    period_start = year_start
                    period_end = period_start + relativedelta(years=1, days=-1)
                    lines.append({
                        'record_id': record.id,
                        'partner_id': record.partner_id.id,
                        'project_id': record.project_id.id,
                        'year_number': year,
                        'period_number': 1,
                        'period_start': period_start,
                        'period_end': period_end,
                        'due_date': period_end,
                        'royalty_rate': record.tier_id.default_royalty_percent,
                        'expected_amount': yearly_amount,
                    })
                elif config.frequency == 'profit_window':
                    window_start = year_start + relativedelta(months=config.profit_window_start_month - 1)
                    window_end = year_start + relativedelta(months=config.profit_window_end_month - 1, days=-1)
                    lines.append({
                        'record_id': record.id,
                        'partner_id': record.partner_id.id,
                        'project_id': record.project_id.id,
                        'year_number': year,
                        'period_number': 1,
                        'period_start': window_start,
                        'period_end': window_end,
                        'due_date': window_end,
                        'royalty_rate': record.tier_id.default_royalty_percent,
                        'expected_amount': yearly_amount,
                    })

            if lines:
                self.env['investment.royalty.line'].create(lines)

    def _cancel_unpaid_royalty_lines(self, from_date=False):
        for record in self:
            lines = record.royalty_line_ids.filtered(lambda line: line.state not in ('paid', 'cancelled'))
            if from_date:
                # Strictly after: a line due exactly ON from_date belongs to the
                # old schedule (it accrued under the old terms). Cancelling it
                # while regeneration starts AT from_date would leave that whole
                # period uncovered — its royalty would silently vanish.
                lines = lines.filtered(lambda line: (line.due_date or line.period_end) > from_date)
            lines.write({'state': 'cancelled'})

    # ==================== ACCOUNTING ====================

    def _create_funding_receipt_move(self, payment_date):
        self.ensure_one()
        self._check_company_currency()
        journal = self._get_investment_receipt_journal()
        liability_account = self._get_investment_liability_account()
        liquidity_account = self._get_liquidity_account(journal)
        unallocated_pool = self.unallocated_incharge_pool_ids[:1]
        reserved_amount = unallocated_pool.original_amount if unallocated_pool else 0.0
        reserved_account = False
        if reserved_amount:
            reserved_account = self._get_config_record(
                'installment_management.unallocated_incharge_payable_account_id',
                'account.account',
            )
            if not reserved_account:
                raise UserError(_(
                    'Configure the Unallocated In-charge Payable account before posting '
                    'funding for an investment with an unassigned in-charge pool.'
                ))
        # Administration split bucket (Company + Agency + Administration +
        # Commission + In-charge + SB = 100) is reclassified out of the main
        # liability into its own payable account in this SAME funding entry —
        # same treatment as the unallocated in-charge reserved_amount above.
        percents, _source = self._get_amount_split_percents()
        administration_percent = (percents or {}).get('administration', 0.0)
        administration_amount = self.currency_id.round(self.amount * administration_percent / 100.0)
        administration_account = False
        if administration_amount:
            administration_account = self._get_config_record(
                'installment_management.administration_payable_account_id',
                'account.account',
            )
            if not administration_account:
                raise UserError(_(
                    'Configure the Administration Payable account before posting '
                    'funding for an investment with an Administration % configured.'
                ))
        main_liability = self.currency_id.round(self.amount - reserved_amount - administration_amount)
        ref = _('%s - Investment Funding') % self.name
        line_ids = [
            (0, 0, {
                'name': ref,
                'account_id': liquidity_account.id,
                'debit': self.amount,
                'credit': 0.0,
                'partner_id': self.partner_id.id,
                'analytic_distribution': {},
            }),
        ]
        if main_liability:
            line_ids.append((0, 0, {
                'name': ref,
                'account_id': liability_account.id,
                'debit': 0.0,
                'credit': main_liability,
                'partner_id': self.partner_id.id,
                'analytic_distribution': {},
            }))
        if reserved_amount:
            line_ids.append((0, 0, {
                'name': _('%s - Unallocated In-charge Pool') % self.name,
                'account_id': reserved_account.id,
                'debit': 0.0,
                'credit': reserved_amount,
                'partner_id': self.partner_id.id,
                'analytic_distribution': {},
            }))
        if administration_amount:
            line_ids.append((0, 0, {
                'name': _('%s - Administration Account') % self.name,
                'account_id': administration_account.id,
                'debit': 0.0,
                'credit': administration_amount,
                'partner_id': self.partner_id.id,
                'analytic_distribution': {},
            }))
        move_vals = {
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': payment_date,
            'ref': ref,
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'line_ids': line_ids,
        }
        if 'investment_record_id' in self.env['account.move']._fields:
            move_vals['investment_record_id'] = self.id
        move = self.env['account.move'].create(move_vals)
        move.action_post()
        return move

    def _get_investment_receipt_journal(self):
        self.ensure_one()
        journal = self.receipt_journal_id or self._get_config_record(
            'installment_management.investment_receipt_journal_id',
            'account.journal',
        )
        if not journal:
            journal = self.env['account.journal'].search([
                ('type', 'in', ('bank', 'cash')),
                ('company_id', '=', self.company_id.id),
            ], limit=1)
        if not journal:
            raise UserError(_('Configure an investment receipt journal before posting funding.'))
        return journal

    def _get_investment_liability_account(self):
        self.ensure_one()
        account = self._get_config_record(
            'installment_management.investment_liability_account_id',
            'account.account',
        )
        # No silent fallback: picking an arbitrary account from the chart
        # would post investor funding to the wrong place.
        if not account:
            raise UserError(_(
                'Configure the investment liability account before posting funding '
                '(Settings > Installment Management > Investment Liability Account).'
            ))
        return account

    def _check_company_currency(self):
        # Funding/royalty entries are posted in plain debit/credit without
        # amount_currency handling; refuse foreign-currency contracts instead
        # of posting wrong amounts.
        for record in self:
            if record.currency_id != record.company_id.currency_id:
                raise UserError(_(
                    'Investment %(name)s is in %(currency)s but the company currency is %(company_currency)s. '
                    'Multi-currency investment accounting is not supported yet.'
                ) % {
                    'name': record.name,
                    'currency': record.currency_id.name,
                    'company_currency': record.company_id.currency_id.name,
                })

    def _get_liquidity_account(self, journal):
        account = journal.default_account_id
        if not account:
            account = journal.company_id.account_journal_payment_debit_account_id or journal.company_id.account_journal_payment_credit_account_id
        if not account:
            raise UserError(_('Journal %s does not have a default liquidity account.') % journal.name)
        return account

    def _get_config_record(self, key, model_name):
        value = self.env['ir.config_parameter'].sudo().get_param(key)
        if not value:
            return self.env[model_name].browse()
        try:
            return self.env[model_name].browse(int(value)).exists()
        except (TypeError, ValueError):
            return self.env[model_name].browse()

    # ==================== HELPERS ====================

    def _get_project_from_investment_product(self, product):
        if not product:
            return self.env['project.project'].browse()
        return (
            getattr(product, 'real_estate_project_id', False)
            or product.product_tmpl_id.real_estate_project_id
        )

    def _get_product_project_required_message(self, product):
        return _(
            'Investment product "%s" must be linked to a real estate project before it can be used on an investment. '
            'Please open the product and set Product Settings > Real Estate Project.'
        ) % product.display_name

    def _sync_product_defaults(self, product=False, keep_existing=False, preserve_royalty=False):
        for record in self:
            selected_product = product or record.product_id
            if not selected_product:
                continue
            if not record._get_project_from_investment_product(selected_product):
                raise ValidationError(record._get_product_project_required_message(selected_product))
            values = record._prepare_rule_vals_from_product(selected_product)
            if preserve_royalty:
                values = {
                    field_name: value
                    for field_name, value in values.items()
                    if field_name not in self._ROYALTY_RULE_FIELDS
                }
            if record.state != 'draft':
                values = {
                    field_name: value
                    for field_name, value in values.items()
                    if field_name not in self._UNSETTLED_ROUTING_FIELDS
                }
            if keep_existing:
                values = {
                    field_name: value
                    for field_name, value in values.items()
                    if not record[field_name]
                }
            if values:
                record.with_context(skip_investment_sync=True).write(values)
            sync_vals = {}
            if not record.original_product_id:
                sync_vals['original_product_id'] = selected_product.id
            if not record.internal_product_id:
                sync_vals['internal_product_id'] = selected_product.id
            if not record.original_project_id and record.project_id:
                sync_vals['original_project_id'] = record.project_id.id
            if not record.internal_project_id and record.project_id:
                sync_vals['internal_project_id'] = record.project_id.id
            if sync_vals:
                record.with_context(skip_investment_sync=True).write(sync_vals)

    @api.model
    def _prepare_royalty_rate_vals(self, rate):
        return {
            'royalty_interval_value': rate.royalty_interval_value,
            'royalty_interval_unit': rate.royalty_interval_unit,
            'royalty_tenure_value': rate.royalty_tenure_value,
            'royalty_tenure_unit': rate.royalty_tenure_unit,
            'royalty_type': rate.royalty_type,
            'royalty_percentage': rate.royalty_percentage if rate.royalty_type == 'percent' else 0.0,
            'fixed_royalty_amount': rate.fixed_royalty_amount if rate.royalty_type == 'fixed' else 0.0,
        }

    def _prepare_rule_vals_from_product(self, product):
        tmpl = product.product_tmpl_id
        project = self._get_project_from_investment_product(product)
        frequency_map = {
            'monthly': (1, 'months'),
            'quarterly': (3, 'months'),
            'half_yearly': (6, 'months'),
            'yearly': (1, 'years'),
            'profit_window': (1, 'years'),
        }
        interval_value, interval_unit = frequency_map.get(tmpl.royalty_frequency or 'yearly', (1, 'years'))
        implementation_duration = project.implementation_duration if project and project.implementation_duration else tmpl.implementation_duration
        implementation_unit = project.implementation_duration_unit if project and project.implementation_duration else tmpl.implementation_duration_unit
        royalty_interval_value = project.royalty_interval_value if project and project.royalty_interval_value else (tmpl.royalty_interval_value or interval_value)
        royalty_interval_unit = project.royalty_interval_unit if project and project.royalty_interval_value else (tmpl.royalty_interval_unit or interval_unit)
        royalty_tenure_value = project.royalty_tenure_value if project and project.royalty_tenure_value else (tmpl.royalty_tenure_value or tmpl.royalty_duration_years or 1)
        royalty_tenure_unit = project.royalty_tenure_unit if project and project.royalty_tenure_value else (tmpl.royalty_tenure_unit or 'years')
        royalty_type = project.royalty_type if project and (project.royalty_percent or project.fixed_royalty_amount) else (tmpl.royalty_type or 'percent')
        royalty_percentage = project.royalty_percent if project and project.royalty_percent else (tmpl.royalty_percent or 0.0)
        fixed_amount = project.fixed_royalty_amount if project and project.fixed_royalty_amount else (tmpl.fixed_royalty_amount or 0.0)
        routing_values = self._prepare_unsettled_routing_vals(project)
        return {
            'project_id': project.id if project else False,
            'tier_id': tmpl.investment_tier_id.id if tmpl.investment_tier_id else False,
            'implementation_duration': implementation_duration or 0,
            'implementation_duration_unit': implementation_unit or 'days',
            'royalty_interval_value': royalty_interval_value,
            'royalty_interval_unit': royalty_interval_unit,
            'royalty_tenure_value': royalty_tenure_value,
            'royalty_tenure_unit': royalty_tenure_unit,
            'royalty_type': royalty_type,
            'royalty_percentage': royalty_percentage,
            'fixed_royalty_amount': fixed_amount,
            'allow_investor_transfer': project.allow_investor_transfer if project else tmpl.allow_investor_transfer,
            **routing_values,
        }

    def _get_product_amount_limits(self, product):
        self.ensure_one()
        tmpl = product.product_tmpl_id
        project = self._get_project_from_investment_product(product)
        min_amount = project.investment_min_amount if project and project.investment_min_amount else tmpl.investment_min_amount
        max_amount = project.investment_max_amount if project and project.investment_max_amount else tmpl.investment_max_amount
        return min_amount, max_amount

    def _get_amount_split_percents(self):
        """Resolve the Company/Agency/Administration/Commission/In-charge/
        Special-Bonus split percentages.

        Project wins when any of its three core split percents is set;
        otherwise the product template values are used. In-charge only counts
        as a split bucket for the 'percent' method — the 'above_base' method
        lives on the premium outside the 100% equation. Returns
        ``(percents, source)`` where percents is a dict or False when nothing
        is configured.
        """
        self.ensure_one()

        def _bucket_dict(owner):
            return {
                'company': owner.split_company_percent,
                'agency': owner.split_agency_percent,
                'administration': owner.split_administration_percent,
                'commission': owner.split_commission_percent,
                'incharge': owner.incharge_percent if owner.incharge_type == 'percent' else 0.0,
                # Special Bonus is NOT configured on product/project — it is
                # entered on the investment itself and carved from company below.
                'special_bonus': 0.0,
            }

        project = self.project_id
        percents = source = False
        if project and (
            project.split_company_percent
            or project.split_agency_percent
            or project.split_commission_percent
        ):
            percents, source = _bucket_dict(project), 'project'
        else:
            tmpl = self.product_id.product_tmpl_id
            if tmpl and (
                tmpl.split_company_percent
                or tmpl.split_agency_percent
                or tmpl.split_commission_percent
            ):
                percents, source = _bucket_dict(tmpl), 'product'
        if not percents:
            return False, False
        # The in-charge bucket must come from the SAME owner that actually
        # pays the in-charge pool (_get_incharge_config: project overrides
        # product whenever the project sets an In-charge %). Without this, a
        # project that only overrides In-charge % showed the product's
        # in-charge amount in the split while the pool paid the project rate.
        incharge_config = self._get_incharge_config()
        percents['incharge'] = (
            incharge_config.incharge_percent
            if incharge_config and incharge_config.incharge_type == 'percent'
            else 0.0
        )
        # Special Bonus is a config bucket (its default is on project/product,
        # already excluded from the auto-filled Commission %) that pre-fills the
        # sale and can be adjusted per sale. The amount split uses the SALE SB %;
        # the company absorbs any DIFFERENCE from the config default, so the
        # buckets still total exactly 100 (Company + Agency + Administration +
        # Commission + In-charge + SB = 100).
        config_sb = self._get_config_sb_percent()
        sale_sb = self.sb_percent or 0.0
        percents['special_bonus'] = sale_sb
        percents['company'] = max(0.0, (percents['company'] or 0.0) + config_sb - sale_sb)
        return percents, source

    def _get_incharge_config(self):
        """Resolve the in-charge configuration record (project overrides
        product when the project's In-charge % is set). Returns the owner
        record (project.project / product.template) or an empty recordset."""
        self.ensure_one()
        project = self.project_id
        if project and project.incharge_percent:
            return project
        tmpl = self.product_id.product_tmpl_id
        if tmpl and tmpl.incharge_percent:
            return tmpl
        return self.env['product.template'].browse()

    def _get_incharge_pool_base(self, config):
        """Amount the in-charge percent applies to: the full amount for the
        'percent' method, the premium above base price for 'above_base'."""
        self.ensure_one()
        if config.incharge_type == 'above_base':
            return max(0.0, (self.amount or 0.0) - (config.incharge_base_price or 0.0))
        return self.amount or 0.0

    def _get_incharge_renewal_rate(self, config):
        """Static in-charge rate repeated from Year 2 until maturity.

        The value is resolved from the same project/product owner as the
        Year-1 in-charge configuration and is frozen onto every renewal line
        at confirmation. Later promotion or configuration edits therefore do
        not rewrite an existing investment's payout.
        """
        if not config:
            return 0.0
        return config.renewal_incharge_percent or 0.0

    def _get_incharge_year_rate(self, config, year_number):
        """Backward-compatible alias for code written before 19.0.2.0.22."""
        if year_number < 2:
            return 0.0
        return self._get_incharge_renewal_rate(config)

    def _is_investor_transfer_allowed(self, partner=False):
        self.ensure_one()
        investor = partner or self.partner_id
        if investor.investor_transfer_permission == 'allow':
            return True
        if investor.investor_transfer_permission == 'block':
            return False
        return bool(self.allow_investor_transfer)

    def _compute_cycle_royalty_amount(self, interval_months):
        self.ensure_one()
        if self.royalty_type == 'fixed':
            return self.fixed_royalty_amount
        percentage = self.royalty_percentage
        if not percentage and self.tier_id:
            percentage = self.tier_id.default_royalty_percent
        annual_amount = self.amount * (percentage / 100.0)
        return annual_amount * (interval_months / 12.0)

    def _get_interval_months(self):
        self.ensure_one()
        value = self.royalty_interval_value or 1
        if self.royalty_interval_unit == 'years':
            return value * 12
        return value

    def _get_tenure_months(self):
        self.ensure_one()
        value = self.royalty_tenure_value or 1
        if self.royalty_tenure_unit == 'years':
            return value * 12
        return value

    @staticmethod
    def _add_duration(base_date, value, unit):
        value = value or 0
        if unit == 'days':
            return base_date + relativedelta(days=value)
        if unit == 'months':
            return base_date + relativedelta(months=value)
        if unit == 'years':
            return base_date + relativedelta(years=value)
        return base_date

    def _snapshot_commission_structure(self):
        """Freeze the commission cascade (upline employees + their per-stream
        rates) as it stands at confirmation time.

        Later commission events for this investment (the Investment Sale
        commission and each royalty cycle's staff share) are paid from this
        snapshot, so a promotion or team transfer of any employee in the chain
        never changes the payout of an investment that was already sold —
        same "paid as sold" behaviour as the installment side.
        """
        self.ensure_one()
        if not self.referrer_employee_id or self.commission_structure_ids:
            return  # nothing to snapshot, or already frozen
        engine = self.env['mlm.commission.engine']
        Snap = self.env['investment.commission.structure'].sudo()

        rows = []
        # Nearest-per-designation rule: only the closest upline employee of
        # each designation receives normal commission. Farther employees who
        # share a designation, OR whose own rank is more junior than the
        # person immediately below them in this chain (rank inversion — see
        # mlm.commission.engine.resolve_designation_winners), are SKIPPED and
        # become the Special Bonus (SB) eligible pool, frozen below as
        # investment.sb.candidate rows.
        chain = engine._get_upline(self.referrer_employee_id)
        winners, skipped, seen_designations, blocker_by_designation = (
            engine.resolve_designation_winners(chain, self.project_id))
        skipped_candidates = [{
            'record_id': self.id,
            'employee_id': employee.id,
            'designation_id': designation.id,
            'cascade_level': level,
            'blocker_employee_id': blocker_employee.id,
            'reason_type': reason_type,
        } for level, employee, designation, blocker_employee, reason_type in skipped]
        for level, employee, designation, rule in winners:
            codes = set(rule.commission_line_ids.mapped('payment_type_id.code'))
            # INVEST_TRAIL is a hidden legacy configuration. New rules keep
            # First Year and Next Year values on one INVEST line.
            codes.discard('INVEST_TRAIL')
            for code in codes:
                if not code:
                    continue
                line = rule.get_commission_line(code, product=self.product_id or None,
                                                plan_project=self.project_id or None)
                if not line:
                    continue
                base_row = {
                    'record_id': self.id,
                    'cascade_level': level,
                    'employee_id': employee.id,
                    'designation_id': designation.id,
                    'payment_type_id': line.payment_type_id.id,
                    'company_id': self.company_id.id,
                    'currency_id': self.currency_id.id,
                }
                rows.append(dict(base_row,
                                 rate_type=line.rate_type,
                                 rate=line.rate,
                                 flat_amount=line.flat_amount))
                if code == 'INVEST':
                    # Freeze a second row for Year 2 onward, but keep the same
                    # employee/designation and source rule snapshot. Internally
                    # this uses the legacy INVEST_TRAIL payment type so existing
                    # reporting/engine paths remain compatible.
                    trail_type = self.env.ref(
                        'installment_management.payment_type_investment_renewal',
                        raise_if_not_found=False,
                    )
                    if trail_type:
                        # Create the frozen row even when the configured Next
                        # Year value is zero. Absence would make the engine fall
                        # back to today's live rule later, violating paid-as-sold.
                        rows.append(dict(base_row,
                                         payment_type_id=trail_type.id,
                                         rate_type=line.rate_type,
                                         rate=line.next_rate,
                                         flat_amount=line.next_flat_amount,
                                         year_number=2,
                                         repeat_from_year=True))
        # Direct-sale designation stacking: if the referrer's own org downline
        # includes a designation that never actually appears anywhere in THIS
        # sale's referral chain (nobody at that rank took part — the referrer
        # closed it personally), that designation's commission has no one to
        # pay. Fold it onto the referrer instead of leaving it unclaimed.
        trail_type = self.env.ref(
            'installment_management.payment_type_investment_renewal',
            raise_if_not_found=False,
        )
        # Where does a stacked/bridged designation's commission actually go?
        # Default keeps prior behavior (the bridging employee); the admin can
        # route it to Company/Administration/Agency instead (Settings/
        # project/product "Skipped Designation Destination").
        destination = self._get_skipped_designation_destination()

        def _append_stack_row(employee, cascade_level, designation, line):
            row_employee_id = employee.id if destination == 'employee' else False
            base_row = {
                'record_id': self.id,
                'cascade_level': cascade_level,
                'employee_id': row_employee_id,
                'destination': destination,
                'designation_id': designation.id,
                'payment_type_id': line.payment_type_id.id,
                'company_id': self.company_id.id,
                'currency_id': self.currency_id.id,
            }
            rows.append(dict(base_row,
                             rate_type=line.rate_type,
                             rate=line.rate,
                             flat_amount=line.flat_amount))
            if line.payment_type_id.code == 'INVEST' and trail_type:
                rows.append(dict(base_row,
                                 payment_type_id=trail_type.id,
                                 rate_type=line.rate_type,
                                 rate=line.next_rate,
                                 flat_amount=line.next_flat_amount,
                                 year_number=2,
                                 repeat_from_year=True))

        stacked = engine._get_stackable_designation_lines(
            self.referrer_employee_id, self.project_id, self.product_id, seen_designations)
        for designation, line in stacked:
            _append_stack_row(self.referrer_employee_id, 0, designation, line)

        # Hierarchy-level-gap stacking: a designation that sits numerically
        # BETWEEN two people who are directly linked (immediate manager) in
        # this sale's actual chain, but that nobody in the chain occupies,
        # is folded onto the senior party who bridges that gap (or routed to
        # Company/Administration/Agency, per the setting above). See
        # mlm.commission.engine's "HIERARCHY LEVEL-GAP STACKING" section.
        level_by_employee = {emp.id: lvl for lvl, emp in chain}
        level_gap_stacked = engine.get_level_gap_stacked_lines(
            chain, seen_designations, blocker_by_designation, self.project_id, self.product_id)
        for bridging_employee, designation, line in level_gap_stacked:
            _append_stack_row(
                bridging_employee, level_by_employee.get(bridging_employee.id, 0), designation, line)

        # Extra Commission (v19.0.2.1.22): a personal, per-employee override
        # independent of designation/project rules. EVERY employee in the
        # referral chain (winners, duplicates, rank-inverted — all of them)
        # is checked; anyone with a percentage set gets it as an ADDITIONAL
        # commission on top of whatever else they earn. Not carved from the
        # 100%% split — a genuine extra cost, so it's frozen as its own rows
        # rather than folded into the stacking helpers above.
        invest_pt = self.env.ref('installment_management.payment_type_investment_sale', raise_if_not_found=False)
        extra_recipients = []
        if invest_pt:
            for level, employee in chain:
                if not employee.extra_commission_percent:
                    continue
                extra_row = {
                    'record_id': self.id,
                    'cascade_level': level,
                    'employee_id': employee.id,
                    'destination': 'employee',
                    'designation_id': employee.job_id.id,
                    'payment_type_id': invest_pt.id,
                    'rate_type': 'percent',
                    'rate': employee.extra_commission_percent,
                    'is_extra_commission': True,
                    'company_id': self.company_id.id,
                    'currency_id': self.currency_id.id,
                }
                rows.append(extra_row)
                extra_recipients.append(employee)
                if employee.extra_commission_scope == 'every_year' and trail_type:
                    rows.append(dict(extra_row,
                                     payment_type_id=trail_type.id,
                                     year_number=2,
                                     repeat_from_year=True))

        if rows:
            Snap.create(rows)
            self.message_post(body=_(
                'Commission structure frozen at sale: %(rates)d rate(s) across %(levels)d upline level(s). '
                'Future commissions use these rates regardless of later promotions.'
            ) % {
                'rates': len(rows),
                'levels': len({row['cascade_level'] for row in rows}),
            })
            self._warn_duplicate_commission_recipients(rows)
        destination_label = {
            'company': _('Company'), 'administration': _('Administration'), 'agency': _('Agency'),
        }.get(destination, destination)
        if stacked:
            names = ', '.join(sorted({d.display_name for d, _l in stacked}))
            if destination == 'employee':
                self.message_post(body=_(
                    'Direct-sale stacking: %(seller)s personally closed this sale, and their '
                    'own downline designation(s) %(names)s never appear in the referral '
                    'chain. That commission is folded onto %(seller)s instead of going '
                    'unclaimed.'
                ) % {'seller': self.referrer_employee_id.display_name, 'names': names})
            else:
                self.message_post(body=_(
                    'Direct-sale stacking: %(seller)s personally closed this sale, and their '
                    'own downline designation(s) %(names)s never appear in the referral '
                    'chain. Per the Skipped Designation Destination setting, that commission '
                    'is routed to %(dest)s instead of an employee.'
                ) % {
                    'seller': self.referrer_employee_id.display_name, 'names': names,
                    'dest': destination_label,
                })
        if level_gap_stacked:
            by_bridge = {}
            for bridging_employee, designation, _line in level_gap_stacked:
                by_bridge.setdefault(bridging_employee, set()).add(designation.display_name)
            if destination == 'employee':
                lines = [
                    _('%(bridge)s absorbs %(names)s (hierarchy level gap in this chain)') % {
                        'bridge': bridge.display_name, 'names': ', '.join(sorted(names)),
                    }
                    for bridge, names in by_bridge.items()
                ]
                self.message_post(body=_(
                    'Hierarchy-level-gap stacking: nobody in this sale\'s actual referral chain '
                    'occupies these rank(s), so their commission is folded onto whoever directly '
                    'bridges the gap instead of going unclaimed:<br/>%s'
                ) % '<br/>'.join(lines))
            else:
                all_names = sorted({n for names in by_bridge.values() for n in names})
                self.message_post(body=_(
                    'Hierarchy-level-gap stacking: nobody in this sale\'s actual referral chain '
                    'occupies rank(s) %(names)s. Per the Skipped Designation Destination '
                    'setting, that commission is routed to %(dest)s instead of an employee.'
                ) % {'names': ', '.join(all_names), 'dest': destination_label})
        if extra_recipients:
            names = ', '.join(sorted(
                '%s (%.2f%%%s)' % (
                    e.display_name, e.extra_commission_percent,
                    _(', every renewal year') if e.extra_commission_scope == 'every_year' else ''
                ) for e in extra_recipients
            ))
            self.message_post(body=_(
                'Extra Commission: %(names)s — personal commission override(s), paid IN '
                'ADDITION to whatever else they earn on this sale (not part of the 100%% split).'
            ) % {'names': names})
        # Freeze the SB-eligible skipped uplines (paid-as-sold eligibility) —
        # done even when a record already has some candidates cleared, so it is
        # idempotent per confirmation.
        if skipped_candidates and not self.sb_candidate_ids:
            self.env['investment.sb.candidate'].sudo().create(skipped_candidates)
            self.message_post(body=_(
                '%(count)d upline employee(s) were skipped from normal commission '
                '(a nearer same-designation employee was paid) and are now eligible '
                'for Special Bonus.'
            ) % {'count': len(skipped_candidates)})

    def _warn_duplicate_commission_recipients(self, rows):
        """Non-blocking heads-up when the same employee appears at several
        cascade levels of the frozen structure (QA ENH_014): show their
        combined Investment-Sale percentage so the admin can verify the
        double payout is intentional before the money goes out."""
        self.ensure_one()
        Employee = self.env['hr.employee']
        by_employee = {}
        for row in rows:
            pt = self.env['installment.payment.type'].browse(row['payment_type_id'])
            if pt.code != 'INVEST':
                continue
            info = by_employee.setdefault(row['employee_id'], {'levels': set(), 'percent': 0.0})
            info['levels'].add(row['cascade_level'])
            if row.get('rate_type') == 'percent':
                info['percent'] += row.get('rate') or 0.0
        duplicates = {emp_id: info for emp_id, info in by_employee.items() if len(info['levels']) > 1}
        if not duplicates:
            return
        lines = []
        for emp_id, info in duplicates.items():
            lines.append(_('%(employee)s appears at levels %(levels)s — combined Investment Sale rate %(percent).2f%%') % {
                'employee': Employee.browse(emp_id).name,
                'levels': ', '.join(str(l) for l in sorted(info['levels'])),
                'percent': info['percent'],
            })
        self.message_post(body=_(
            'Warning: repeated commission recipients in the frozen structure. '
            'Verify the combined payout is intentional:<br/>%s'
        ) % '<br/>'.join(lines))

    def _get_resolvable_designation_percent(self):
        """Total Year-1 INVEST percent that will ACTUALLY resolve to a frozen
        commission row for this investment's real product/project — winners,
        direct-sale stacking and hierarchy-level-gap bridging combined.

        This is deliberately computed the same way ``_snapshot_commission_structure``
        does, including ``get_commission_line``'s scope resolution, so it
        reflects what will really be paid rather than what the rules look like
        in the abstract. Returns ``(total_percent, unresolved_designations)``
        where ``unresolved_designations`` are winning designations whose rule
        exists but whose commission line does NOT apply to this
        product/project (the silent-zero-pay trap).
        """
        self.ensure_one()
        engine = self.env['mlm.commission.engine']
        chain = engine._get_upline(self.referrer_employee_id)
        winners, _skipped, seen_designations, blocker_by_designation = (
            engine.resolve_designation_winners(chain, self.project_id))
        total = 0.0
        unresolved = self.env['hr.job']
        for _level, _employee, designation, rule in winners:
            line = rule.get_commission_line(
                'INVEST', product=self.product_id or None,
                plan_project=self.project_id or None)
            if not line:
                line = rule.get_commission_line(
                    'INVEST_TRAIL', product=self.product_id or None,
                    plan_project=self.project_id or None)
            if line and line.rate_type == 'percent':
                total += line.rate or 0.0
            elif not line:
                unresolved |= designation
        for _designation, line in engine._get_stackable_designation_lines(
            self.referrer_employee_id, self.project_id, self.product_id, seen_designations
        ):
            if line.payment_type_id.code == 'INVEST' and line.rate_type == 'percent':
                total += line.rate or 0.0
        for _employee, _designation, line in engine.get_level_gap_stacked_lines(
            chain, seen_designations, blocker_by_designation, self.project_id, self.product_id
        ):
            if line.payment_type_id.code == 'INVEST' and line.rate_type == 'percent':
                total += line.rate or 0.0
        return total, unresolved

    def _validate_designation_commission_resolvable(self):
        """Blocking guard: never let an investment confirm that promises a
        Commission % pool but will silently pay NOBODY.

        Real production incident (2026-08-06, found auditing the maryland2
        database): every ``designation.commission.line`` was configured with
        Scope = "Project" pointing at one project, but two investments were
        created on a DIFFERENT project. ``find_rule`` still matched (the RULE
        is global) so the designations "won" their slots, but
        ``get_commission_line`` resolved nothing for that project — so the
        frozen structure came out empty and those investments paid ZERO
        designation commission, with no error and nothing on screen to
        indicate it. Two live investments sat like that unnoticed.

        A designation deliberately configured with no rate is legitimate, so
        a partial shortfall is only a non-blocking chatter warning. Resolving
        to ZERO while the project/product promises a positive Commission %
        is never intentional, so that is blocked outright with the exact
        cause named (which designations, and the Scope trap).
        """
        self.ensure_one()
        percents, _source = self._get_amount_split_percents()
        if not percents:
            return
        pool_percent = percents.get('commission', 0.0) or 0.0
        if rate_compare(self.env, pool_percent, 0.0) <= 0:
            return  # nothing promised, nothing to check
        total, unresolved = self._get_resolvable_designation_percent()
        if rate_compare(self.env, total, 0.0) <= 0:
            hint = ''
            if unresolved:
                hint = _(
                    ' These designations have a commission rule but no rate that applies '
                    'to this product/project: %(names)s. The usual cause is a Commission '
                    'Line whose Scope is set to a specific Project or Product other than '
                    'this one — set Scope to "All Products", or add a line for this '
                    'project.'
                ) % {'names': ', '.join(unresolved.mapped('name'))}
            raise UserError(_(
                'Cannot confirm %(record)s: it promises a Commission %% of %(pool).2f%% '
                '(%(amount).2f) but NO designation commission would actually be paid to '
                'anyone — every rate resolves to nothing for this product/project.%(hint)s'
            ) % {
                'record': self.display_name,
                'pool': pool_percent,
                'amount': (self.amount or 0.0) * pool_percent / 100.0,
                'hint': hint,
            })
        if rate_compare(self.env, total, pool_percent) < 0:
            currency = self.currency_id
            self.message_post(body=_(
                'Heads-up: this investment promises a Commission %% of %(pool).2f%% but only '
                '%(total).2f%% will actually be paid out to employees — %(gap).2f%% '
                '(%(gap_amount).2f) has no designation to pay and stays with the company. '
                'Check the designation rules and their Commission Line Scope if that is '
                'not intended.'
            ) % {
                'pool': pool_percent, 'total': total,
                'gap': pool_percent - total,
                'gap_amount': currency.round((self.amount or 0.0) * (pool_percent - total) / 100.0),
            })

    def _validate_renewal_commission_structure(self):
        """Ensure Year-2-onward payouts fit inside the Year-1 pools.

        The designation renewal structure may be lower than the original
        Commission Amount pool, and the renewal in-charge rate may be lower
        than the Year-1 in-charge rate. The saved difference belongs to the
        company. A renewal structure may never exceed either original pool.
        Validation uses the actual product/project scopes and the actual
        upline frozen for this investment, including flat-amount rules.
        """
        self.ensure_one()
        percents, _source = self._get_amount_split_percents()
        if not percents:
            return

        currency = self.currency_id
        available_designation = currency.round(
            (self.amount or 0.0) * (percents.get('commission', 0.0) or 0.0) / 100.0
        )
        renewal_designation = 0.0
        engine = self.env['mlm.commission.engine']
        chain = engine._get_upline(self.referrer_employee_id)
        winners, _skipped, seen_designations, blocker_by_designation = (
            engine.resolve_designation_winners(chain, self.project_id))
        for _level, _employee, _designation, rule in winners:
            line = rule.get_commission_line(
                'INVEST', product=self.product_id or None,
                plan_project=self.project_id or None,
            )
            # Upgrade fallback: if a database still has only the old hidden
            # INVEST_TRAIL line, honor it until migration copies the rate.
            if not line:
                line = rule.get_commission_line(
                    'INVEST_TRAIL', product=self.product_id or None,
                    plan_project=self.project_id or None,
                )
            if line:
                renewal_designation += line.get_renewal_amount(self.amount)
        # Direct-sale stacking + hierarchy-level-gap stacking (see
        # _snapshot_commission_structure) also freeze a Year-2-onward row for
        # any missing designation — include both here so the guard below
        # can't be bypassed by a stacked renewal rate.
        for _designation, line in engine._get_stackable_designation_lines(
            self.referrer_employee_id, self.project_id, self.product_id, seen_designations
        ):
            if line.payment_type_id.code == 'INVEST':
                renewal_designation += line.get_renewal_amount(self.amount)
        for _employee, _designation, line in engine.get_level_gap_stacked_lines(
            chain, seen_designations, blocker_by_designation, self.project_id, self.product_id
        ):
            if line.payment_type_id.code == 'INVEST':
                renewal_designation += line.get_renewal_amount(self.amount)
        renewal_designation = currency.round(renewal_designation)
        if renewal_designation > available_designation + currency.rounding:
            raise UserError(_(
                'The Year-2-onward designation commission for %(record)s is %(renewal).2f, '
                'but the original Commission Amount pool is only %(available).2f. '
                'Reduce the Renewal Commission rates under Designation Rules. The unused '
                'difference may go to the company, but renewal payouts cannot exceed the Year-1 pool.'
            ) % {
                'record': self.display_name,
                'renewal': renewal_designation,
                'available': available_designation,
            })

        incharge_config = self._get_incharge_config()
        if incharge_config:
            pool_base = self._get_incharge_pool_base(incharge_config)
            year1_incharge = currency.round(
                pool_base * (incharge_config.incharge_percent or 0.0) / 100.0
            )
            renewal_incharge = currency.round(
                pool_base * self._get_incharge_renewal_rate(incharge_config) / 100.0
            )
            if renewal_incharge > year1_incharge + currency.rounding:
                raise UserError(_(
                    'The Renewal In-charge Amount for %(record)s is %(renewal).2f, '
                    'which exceeds the Year-1 In-charge Amount of %(year1).2f. '
                    'Set Renewal In-charge %% to the same or a lower value.'
                ) % {
                    'record': self.display_name,
                    'renewal': renewal_incharge,
                    'year1': year1_incharge,
                })

    def _get_renewal_start_offset(self):
        """Waiting period between funding/sale and the FIRST renewal-commission
        year (year 2). Project overrides product; default 1 year."""
        self.ensure_one()
        project = self.project_id
        if project and project.renewal_start_value:
            return project.renewal_start_value, project.renewal_start_unit or 'years'
        tmpl = self.product_id.product_tmpl_id
        if tmpl and tmpl.renewal_start_value:
            return tmpl.renewal_start_value, tmpl.renewal_start_unit or 'years'
        return 1, 'years'

    def _generate_renewal_schedule(self):
        """One renewal line per year from year 2 until maturity (same tenure
        as the royalty schedule). Idempotent: records that already have a
        live schedule are skipped."""
        RenewalLine = self.env['investment.renewal.line']
        for record in self:
            if record.renewal_line_ids.filtered(lambda line: line.state != 'cancelled'):
                continue
            # Anchor renewal years on the SAME date the royalty years (and
            # end_date) are anchored on — royalty_start_date. Anchoring on
            # funding_date while end_date runs from royalty_start_date made
            # any implementation delay (e.g. 15 days) squeeze one extra
            # renewal year in before maturity — a year with no royalty
            # backing, so its commissions could never be approved.
            base_date = (record.royalty_start_date or record.funding_date
                         or record.start_date)
            end_date = record.end_date
            if not base_date or not end_date:
                continue
            offset_value, offset_unit = record._get_renewal_start_offset()
            due = record._add_duration(base_date, offset_value, offset_unit)
            # Hard cap: never more renewal years than the royalty schedule
            # actually has (royalty is generated first in the confirm
            # cascade). Renewal year N is only ever approved by royalty
            # year N, so a year beyond the last royalty year is dead weight.
            royalty_years = record.royalty_line_ids.filtered(
                lambda line: line.state != 'cancelled'
            ).mapped('year_number')
            max_year = max(royalty_years) if royalty_years else 0
            incharge_config = record._get_incharge_config()
            incharge_pool_base = record._get_incharge_pool_base(incharge_config) if incharge_config else 0.0
            renewal_incharge_rate = record._get_incharge_renewal_rate(incharge_config)
            sb_pool_base = record._get_sb_pool_base()
            renewal_sb_rate = record._get_sb_renewal_rate()
            lines = []
            year = 2
            guard = 0
            # Strictly before maturity: a due date exactly ON end_date would
            # be year tenure+1 (e.g. a 6th line on a 5-year contract), since
            # year 1 is the sale itself and each renewal is paid within its
            # year at base + (year-1) intervals.
            while due < end_date and (not max_year or year <= max_year) and guard < 100:
                lines.append({
                    'record_id': record.id,
                    'year_number': year,
                    'due_date': due,
                    'base_amount': record.amount,
                    # Freeze the single Year-2-onward in-charge rate and
                    # pool base on every schedule line ("paid as sold").
                    'incharge_rate': renewal_incharge_rate,
                    'incharge_pool_base': incharge_pool_base,
                    # Same for the Year-2-onward Special Bonus rate/base.
                    'sb_rate': renewal_sb_rate,
                    'sb_pool_base': sb_pool_base,
                })
                due = due + relativedelta(years=1)
                year += 1
                guard += 1
            if not lines:
                continue
            created_renewal_lines = RenewalLine.create(lines)
            # v19.0.2.1.27+ investments: also freeze per-designation renewal
            # SB rates (Year 2 onward) onto EVERY renewal line, generated
            # once here — never regenerated later. Legacy investments (whose
            # sb_line_ids use the old flat share_percent) keep using the flat
            # renewal_sb_rate/sb_pool_base fields set above instead.
            if record.sb_candidate_ids and record.sb_line_ids.filtered(lambda line: line.designation_id):
                engine = self.env['mlm.commission.engine']
                rows, unresolved = engine.generate_sb_lines(
                    record.sb_candidate_ids, record.project_id, renewal=True)
                if rows:
                    for renewal_line in created_renewal_lines:
                        renewal_line.sb_line_ids = [(0, 0, dict(row)) for row in rows]
                if unresolved:
                    record._post_sb_unresolved_designation_note(unresolved)

    def _distribute_all_renewal_commissions(self):
        """Owner rule: EVERY year's commission records exist from day one —
        the whole tenure is visible as Pending immediately (frozen snapshot
        rates, "paid as sold"). Approval still happens strictly year by year
        as each year's royalty payments complete."""
        engine = self.env['mlm.commission.engine']
        for record in self:
            for line in record.renewal_line_ids.filtered(
                lambda renewal: renewal.state == 'pending'
            ).sorted('year_number'):
                engine.distribute_renewal(line)

    def _apply_project_default_incharge_lines(self):
        """Copy the project's default in-charge distribution onto records
        created without their own lines (QA ENH_005) — editable in draft."""
        for record in self:
            project = record.project_id
            if record.incharge_line_ids or not project or not project.default_incharge_line_ids:
                continue
            record.incharge_line_ids = [
                (0, 0, {'employee_id': line.employee_id.id, 'share_percent': line.share_percent})
                for line in project.default_incharge_line_ids
            ]

    def _cascade_investment_sale_commission(self):
        """Generate the one-time Investment Sale commission (idempotent)."""
        engine = self.env['mlm.commission.engine']
        for record in self:
            existing = self.env['commission.record'].search_count([
                ('investment_record_id', '=', record.id),
                ('stream_type', 'in', ('invest_sale', 'referral')),
            ])
            if record.referrer_employee_id and not existing:
                engine.cascade_for_investment(record)

    def _validate_incharge_lines(self):
        """Blocking check at confirmation.

        Two independent rules, checked separately so neither can be bypassed:
        1. If in-charge is CONFIGURED (project/product), lines are required.
        2. If lines EXIST AT ALL — regardless of whether the live config is
           currently set — their shares must total exactly 100. This second
           check is intentionally NOT gated on ``config`` being truthy: stale
           lines (e.g. copied from a project's default distribution that
           itself added up to 110, or left over after the config was zeroed
           out) must never let a bad total slip through confirmation.
        """
        InchargeLine = self.env['incharge.line.mixin']
        for record in self:
            # No recipient is valid: the configured pool is frozen as an
            # Unallocated In-charge Pool and can be distributed later. When
            # recipients are supplied now, their shares must still total 100%.
            if record.incharge_line_ids:
                InchargeLine._validate_shares_total(
                    record.incharge_line_ids, record.display_name)

    def _reserve_unallocated_incharge_pool(self):
        """Freeze the configured first-year in-charge pool when no recipient exists."""
        Pool = self.env['investment.incharge.pool'].sudo()
        for record in self:
            config = record._get_incharge_config()
            if not config or record.incharge_line_ids or record.unallocated_incharge_pool_ids:
                continue
            pool_base = record._get_incharge_pool_base(config)
            amount = record.currency_id.round(
                pool_base * (config.incharge_percent or 0.0) / 100.0
            )
            if amount <= 0:
                continue
            pool = Pool.create({
                'record_id': record.id,
                'pool_base': pool_base,
                'first_year_rate': config.incharge_percent or 0.0,
                'next_year_rate': record._get_incharge_renewal_rate(config),
                'original_amount': amount,
                'note': _(
                    'Reserved at confirmation because no in-charge employee was selected. '
                    'The amount remains a liability until allocated or reversed.'
                ),
            })
            record.message_post(body=_(
                'No in-charge employee was selected. %(amount).2f was frozen as '
                'Unallocated In-charge Pool %(pool)s for later allocation.'
            ) % {'amount': amount, 'pool': pool.name})

    def _cascade_incharge_commission(self):
        """Distribute the year-1 in-charge pool among the record's in-charge
        lines at confirmation (idempotent)."""
        engine = self.env['mlm.commission.engine']
        Commission = self.env['commission.record']
        for record in self:
            config = record._get_incharge_config()
            if not config or not record.incharge_line_ids:
                continue
            existing = Commission.search_count([
                ('investment_record_id', '=', record.id),
                ('stream_type', '=', 'incharge'),
                ('renewal_line_id', '=', False),
            ])
            if existing:
                continue
            pool_base = record._get_incharge_pool_base(config)
            pool = record.currency_id.round(pool_base * (config.incharge_percent or 0.0) / 100.0)
            if pool <= 0:
                if config.incharge_type == 'above_base':
                    record.message_post(body=_(
                        'No in-charge commission: the amount does not exceed the '
                        'in-charge base price (%s).') % config.incharge_base_price)
                continue
            created = engine.distribute_incharge_pool(
                pool, record.incharge_line_ids, {
                    'partner_id': record.partner_id.id,
                    'investment_record_id': record.id,
                    'project_id': record.project_id.id,
                    'company_id': record.company_id.id,
                    'currency_id': record.currency_id.id,
                })
            if created:
                record.message_post(body=_(
                    'In-charge commission distributed (%(method)s, pool %(pool).2f = '
                    '%(rate)s%% of %(base).2f) among %(count)d in-charge employee(s).'
                ) % {
                    'method': dict(config._fields['incharge_type'].selection).get(config.incharge_type),
                    'pool': pool,
                    'rate': config.incharge_percent,
                    'base': pool_base,
                    'count': len(created),
                })

    # ==================== SPECIAL BONUS (SB) ====================

    def _validate_sb_lines(self):
        """Blocking checks at confirmation for Special Bonus recipients.

        The per-line constraints already enforce eligibility, the 0<share<=100
        range and the <=100 group total on every create/write. This is the
        second confirm-time layer: recipients require a configured SB pool, and
        no recipient may also be a normal-commission recipient (a skipped
        upline can never simultaneously hold that designation's paid slot, so
        the eligibility set already excludes them — this re-asserts it).
        """
        for record in self:
            # SB is carved from company, so it can never exceed the company
            # share — checked even without recipients (the pool still carves).
            percents, _src = record._get_amount_split_percents()
            if percents and (record.sb_percent or record.sb_renewal_percent):
                base_company = (percents.get('company', 0.0) or 0.0) + (record.sb_percent or 0.0)
                worst = max(record.sb_percent or 0.0, record.sb_renewal_percent or 0.0)
                if rate_compare(record.env, worst, base_company) > 0:
                    raise UserError(_(
                        'Special Bonus %% (%(sb)s) on %(rec)s exceeds the company '
                        'share (%(company)s%%) it is carved from. Lower the SB %% or '
                        'raise the company split.'
                    ) % {'sb': worst, 'rec': record.display_name, 'company': base_company})
            if not record.sb_line_ids:
                continue
            legacy_lines = record.sb_line_ids.filtered(lambda line: not line.designation_id)
            if legacy_lines and not record.sb_percent:
                raise UserError(_(
                    'Investment %s has Special Bonus recipients but the Special '
                    'Bonus %% (Year 1) on the investment is 0. Enter it before confirming.'
                ) % record.display_name)
            eligible = record._get_sb_eligible_employee_ids()
            bad = record.sb_line_ids.filtered(
                lambda line: line.employee_id.id not in eligible)
            if bad:
                raise UserError(_(
                    'These Special Bonus recipients are not eligible skipped '
                    'uplines on %(rec)s: %(names)s.'
                ) % {
                    'rec': record.display_name,
                    'names': ', '.join(bad.mapped('employee_id.display_name')),
                })

    def _cascade_sb_commission(self):
        """Distribute the year-1 Special Bonus pool among the record's SB
        recipient lines at confirmation (idempotent). The undistributed part of
        the pool is routed to the company by the funding-time remainder
        backfill (the initial split does not exist yet at confirm)."""
        engine = self.env['mlm.commission.engine']
        Commission = self.env['commission.record']
        for record in self:
            if not record.sb_line_ids:
                continue
            existing = Commission.search_count([
                ('investment_record_id', '=', record.id),
                ('stream_type', '=', 'special_bonus'),
                ('renewal_line_id', '=', False),
            ])
            if existing:
                continue
            pool_base = record._get_sb_pool_base()
            if pool_base <= 0:
                continue
            created = engine.distribute_sb_pool(
                pool_base, record.sb_line_ids, {
                    'partner_id': record.partner_id.id,
                    'investment_record_id': record.id,
                    'project_id': record.project_id.id,
                    'company_id': record.company_id.id,
                    'currency_id': record.currency_id.id,
                }, legacy_pool_percent=record.sb_percent or 0.0)
            if created:
                record.message_post(body=_(
                    'Special Bonus distributed among %(count)d skipped upline(s), '
                    'total %(paid).2f (base %(base).2f).'
                ) % {
                    'base': pool_base,
                    'count': len(created),
                    'paid': sum(created.mapped('commission_amount')),
                })

    def _backfill_sb_company_remainders(self):
        """Record the undistributed part of each year's Special Bonus pool as a
        company-amount addition (split type 'sb_adjustment'). Called at funding,
        when the initial split exists. Idempotent per year."""
        Split = self.env['investment.amount.split'].sudo()
        Commission = self.env['commission.record']
        for record in self:
            if not record.sb_percent and not record.sb_renewal_percent:
                continue
            currency = record.currency_id
            # Year 1
            year1_pool = currency.round(
                record._get_sb_pool_base()
                * (record.sb_percent or 0.0) / 100.0)
            year1_paid = currency.round(sum(Commission.search([
                ('investment_record_id', '=', record.id),
                ('stream_type', '=', 'special_bonus'),
                ('renewal_line_id', '=', False),
                ('state', '!=', 'cancelled'),
            ]).mapped('commission_amount')))
            record._record_sb_company_remainder(
                1, year1_pool, year1_paid,
                record.funding_date or fields.Date.context_today(record))
            # Renewal years — legacy lines carry their own flat frozen
            # renewal.sb_rate; v19.0.2.1.27+ lines instead use the record's
            # renewal ceiling (sb_renewal_percent) against renewal.sb_line_ids
            # (per-designation rates), same "ceiling minus actually paid"
            # remainder logic either way.
            for renewal in record.renewal_line_ids.filtered(lambda line: line.state != 'cancelled'):
                if renewal.sb_rate:
                    pool = currency.round(
                        (renewal.sb_pool_base or 0.0) * renewal.sb_rate / 100.0)
                elif renewal.sb_line_ids or record.sb_renewal_percent:
                    pool = currency.round(
                        (renewal.sb_pool_base or 0.0) * (record.sb_renewal_percent or 0.0) / 100.0)
                else:
                    continue
                paid = currency.round(sum(renewal.commission_record_ids.filtered(
                    lambda c: c.stream_type == 'special_bonus'
                    and c.state != 'cancelled').mapped('commission_amount')))
                record._record_sb_company_remainder(
                    renewal.year_number, pool, paid, renewal.due_date)

    def _record_sb_company_remainder(self, year_number, pool, distributed, due_date):
        """Create/refresh the 'sb_adjustment' split for one year: pool minus
        distributed = the retained Special Bonus. No journal entry — no cash
        moves; the company/agency simply pays out less SB that year (same
        rationale as the renewal-year company savings). Routes using the
        Company/Agency destination and agency partner frozen on this investment
        from its project at confirmation."""
        self.ensure_one()
        currency = self.currency_id
        remainder = currency.round((pool or 0.0) - (distributed or 0.0))
        Split = self.env['investment.amount.split'].sudo()
        existing = Split.search([
            ('investment_record_id', '=', self.id),
            ('split_type', '=', 'sb_adjustment'),
            ('year_number', '=', year_number),
        ], limit=1)
        if remainder <= 0:
            if existing:
                existing.unlink()
            return
        destination, agency_partner = self._get_frozen_unsettled_routing()
        to_agency = destination == 'agency'
        note = _(
            'Special Bonus year %(year)s of %(rec)s: pool %(pool).2f, distributed '
            '%(paid).2f, retained by the %(dest)s %(rem).2f. No journal entry — no '
            'cash moves; the %(dest)s simply pays out less Special Bonus this year.'
        ) % {
            'year': year_number, 'rec': self.display_name,
            'pool': pool, 'paid': distributed, 'rem': remainder,
            'dest': _('agency') if to_agency else _('company'),
        }
        vals = {
            'investment_record_id': self.id,
            'partner_id': self.partner_id.id,
            'referrer_employee_id': self.referrer_employee_id.id,
            'product_id': self.product_id.id,
            'project_id': self.project_id.id,
            'date': due_date or fields.Date.context_today(self),
            'split_type': 'sb_adjustment',
            'year_number': year_number,
            'total_amount': self.amount,
            'company_amount': 0.0 if to_agency else remainder,
            'agency_amount': remainder if to_agency else 0.0,
            'unsettled_destination': destination,
            'unsettled_agency_partner_id': agency_partner.id if to_agency and agency_partner else False,
            'note': note,
        }
        if existing:
            existing.write(vals)
        else:
            Split.create(vals)
        self.message_post(body=note)

    def _backfill_skipped_designation_remainders(self):
        """Record Year-1 stacked/level-gap-bridged designation commission
        that was routed to Company/Administration/Agency (not an employee —
        Skipped Designation Destination setting) since the initial split now
        exists. Called at funding. Idempotent."""
        for record in self:
            diverted = record.commission_structure_ids.filtered(
                lambda row: row.payment_type_id.code == 'INVEST' and not row.employee_id)
            if not diverted:
                continue
            by_destination = {}
            for row in diverted:
                by_destination[row.destination] = (
                    by_destination.get(row.destination, 0.0) + row.compute_amount(record.amount))
            record._record_skipped_designation_adjustment(
                1, by_destination, record.funding_date or fields.Date.context_today(record))

    def _record_skipped_designation_adjustment(self, year_number, amounts_by_destination, due_date):
        """Create/refresh the 'skipped_designation_adjustment' split for one
        year: a stacked/level-gap-bridged designation's commission that was
        routed to Company/Administration/Agency instead of an employee. No
        journal entry — no cash moves; the destination bucket simply keeps
        commission that would otherwise have been paid out (same rationale
        as the renewal-year company savings / SB unsettled adjustments).

        Renewal commissions are distributed at CONFIRM time (whole tenure
        visible from day one), but this adjustment needs the 'initial'
        amount split, which only exists after FUNDING — a no-op call at
        confirm is expected and harmless; the funding-time backfill (see
        _backfill_skipped_designation_remainders and the renewal-year loop
        in action_register_funding) does the real work once it exists."""
        self.ensure_one()
        initial = self.env['investment.amount.split'].sudo().search([
            ('investment_record_id', '=', self.id), ('split_type', '=', 'initial'),
        ], limit=1)
        if not initial:
            return
        currency = self.currency_id
        company_amt = currency.round(amounts_by_destination.get('company', 0.0))
        admin_amt = currency.round(amounts_by_destination.get('administration', 0.0))
        agency_amt = currency.round(amounts_by_destination.get('agency', 0.0))
        total = currency.round(company_amt + admin_amt + agency_amt)
        Split = self.env['investment.amount.split'].sudo()
        existing = Split.search([
            ('investment_record_id', '=', self.id),
            ('split_type', '=', 'skipped_designation_adjustment'),
            ('year_number', '=', year_number),
        ], limit=1)
        if total <= 0:
            if existing:
                existing.unlink()
            return
        parts = []
        if company_amt:
            parts.append(_('Company %.2f') % company_amt)
        if admin_amt:
            parts.append(_('Administration %.2f') % admin_amt)
        if agency_amt:
            parts.append(_('Agency %.2f') % agency_amt)
        note = _(
            'Year %(year)s of %(rec)s: designation commission for rank(s) missing from '
            'this sale\'s actual referral chain was routed per the Skipped Designation '
            'Destination setting instead of an employee. No journal entry — no cash '
            'moves; the destination bucket simply keeps commission that would otherwise '
            'have been paid out this year: %(parts)s.'
        ) % {'year': year_number, 'rec': self.display_name, 'parts': ', '.join(parts)}
        vals = {
            'investment_record_id': self.id,
            'partner_id': self.partner_id.id,
            'referrer_employee_id': self.referrer_employee_id.id,
            'product_id': self.product_id.id,
            'project_id': self.project_id.id,
            'date': due_date or fields.Date.context_today(self),
            'split_type': 'skipped_designation_adjustment',
            'year_number': year_number,
            'total_amount': self.amount,
            'company_amount': company_amt,
            'administration_amount': admin_amt,
            'agency_amount': agency_amt,
            'note': note,
        }
        if existing:
            existing.write(vals)
        else:
            Split.create(vals)
        self.message_post(body=note)
