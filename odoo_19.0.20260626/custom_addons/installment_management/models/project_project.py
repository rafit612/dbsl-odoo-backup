# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .precision_utils import rate_compare, rate_round


class Project(models.Model):
    _inherit = 'project.project'

    is_real_estate = fields.Boolean(
        string='Real Estate / Investment Project',
        help='Marks this project as a real-estate or investment scheme. '
             'Enables installment plans, investments, and MLM commission cascades.',
    )
    project_code = fields.Char(string='Project Code', copy=False, index=True)
    project_type_id = fields.Many2one(
        'installment.project.type', string='Project Type', tracking=True,
    )

    payment_min_max_ids = fields.One2many(
        'installment.payment.min.max.rule',
        'parent_project_id',
        string='Payment Min/Max Rules',
        help='Default payment type limits for all products in this project. '
             'Product-level overrides take priority.',
    )

    total_units = fields.Integer(
        string='Total Units / Plots',
        help='Total inventory available for sale (plots, flats, units).',
    )
    units_sold = fields.Integer(
        string='Units Sold',
        compute='_compute_unit_stats',
    )
    units_available = fields.Integer(
        string='Units Available',
        compute='_compute_unit_stats',
    )

    capital_target = fields.Monetary(
        string='Capital Target',
        currency_field='currency_id',
        help='Total capital to raise from investors for this project.',
    )
    investment_min_amount = fields.Monetary(
        string='Minimum Investment',
        currency_field='currency_id',
        help='Default minimum investment for products/contracts under this project.',
    )
    investment_max_amount = fields.Monetary(
        string='Maximum Investment',
        currency_field='currency_id',
        help='Default maximum investment for products/contracts under this project.',
    )
    implementation_duration = fields.Integer(
        string='Implementation Duration',
        default=0,
        help='Project-level waiting/setup period after funding before royalty starts.',
    )
    implementation_duration_unit = fields.Selection([
        ('days', 'Days'),
        ('months', 'Months'),
    ], string='Implementation Duration Unit', default='days')
    royalty_interval_value = fields.Integer(
        string='Royalty Interval',
        default=0,
        help='Project-level royalty payment interval. Product value is used if this is empty.',
    )
    royalty_interval_unit = fields.Selection([
        ('months', 'Months'),
        ('years', 'Years'),
    ], string='Royalty Interval Unit', default='months')
    royalty_tenure_value = fields.Integer(
        string='Royalty Tenure',
        default=0,
        help='Project-level total royalty duration. Product value is used if this is empty.',
    )
    royalty_tenure_unit = fields.Selection([
        ('months', 'Months'),
        ('years', 'Years'),
    ], string='Royalty Tenure Unit', default='years')
    royalty_type = fields.Selection([
        ('percent', 'Percentage'),
        ('fixed', 'Fixed Amount'),
    ], string='Royalty Type', default='percent')
    royalty_percent = fields.Float(
        string='Annual Royalty Percent',
        digits='Commission Rate',
        help='Project-level annual royalty percent. Product value is used if this is zero.',
    )
    fixed_royalty_amount = fields.Monetary(
        string='Fixed Royalty Amount',
        currency_field='currency_id',
        help='Project-level fixed royalty per cycle. Product value is used if this is zero.',
    )
    allow_investor_transfer = fields.Boolean(
        string='Allow Investor Transfer',
        default=True,
        help='Default investor-visible transfer permission for contracts under this project.',
    )

    # ── Investment amount split (Company / Agency / Commission) ──────
    # Project values override product values when any of the three is set.
    split_company_percent = fields.Float(
        string='Company Amount %',
        digits='Commission Rate',
        help='Share of the invested amount the company keeps. Overrides the product value if set.',
    )
    split_agency_percent = fields.Float(
        string='Agency Amount %',
        digits='Commission Rate',
        help='Share of the invested amount paid to the agency/agent. Overrides the product value if set.',
    )
    split_administration_percent = fields.Float(
        string='Administration Cost %',
        digits='Commission Rate',
        help='Share of the invested amount retained for Administration Cost. Part of the '
             '100%% split (Company + Agency + Administration Cost + Commission + In-charge '
             '+ SB = 100). Posted to its own Administration Payable account at '
             'funding. Overrides the product value if set.',
    )
    split_commission_percent = fields.Float(
        string='Commission Amount %',
        digits='Commission Rate',
        compute='_compute_split_commission_percent', store=True, readonly=False,
        help='Designation commission pool — auto-computed as the remainder '
             '(100 - Company - Agency - Administration Cost - In-charge - Special '
             'Bonus), recomputed on every save regardless of how the record was '
             'edited. The designation commission rates for this project must add '
             'up to this %. Overrides the product value if set.',
    )
    designation_commission_total = fields.Float(
        string='Designation Rules Total % (this project)', digits='Commission Rate',
        compute='_compute_designation_commission_status',
        help='Live, informational (non-blocking) sum of every designation\'s '
             'Investment Sale rate AS ACTUALLY RESOLVED for this project — a '
             'project-specific rule wins over the global one per designation.',
    )
    designation_commission_universal_total = fields.Float(
        string='Designation Rules Total % (universal/global)', digits='Commission Rate',
        compute='_compute_designation_commission_status',
        help='Sum of every GLOBAL (no project override) designation rule\'s '
             'Investment Sale rate — shown alongside the project-specific total '
             'so you can see both at a glance. Informational only.',
    )
    designation_commission_status = fields.Char(
        string='Designation Rules vs Commission %',
        compute='_compute_designation_commission_status',
        help='Informational only — does not block saving this project.',
    )
    amount_split_ids = fields.One2many(
        'investment.amount.split', 'project_id', string='Amount Splits',
    )
    sb_rule_ids = fields.One2many(
        'designation.sb.rule', 'project_id', string='Special Bonus Rules (this project)',
        help='Add a designation and its Special Bonus rate here, scoped to this project. '
             'Leave a designation unlisted to fall back to its global rate, if any.',
    )
    amount_split_count = fields.Integer(compute='_compute_amount_split_count')

    # ── In-charge commission (overrides product when In-charge % is set) ──
    incharge_type = fields.Selection([
        ('percent', 'Percent of Amount'),
        ('above_base', 'Above Base Price'),
    ], string='In-charge Method', default='percent',
        help='Percent of Amount: the in-charge pool is In-charge %% of the full amount '
             'and is part of the 100%% split equation. Above Base Price: the pool is '
             'In-charge %% of the amount ABOVE the configured base price (nothing when '
             'not above it) and lives outside the 100%% equation.')
    incharge_percent = fields.Float(
        string='In-charge %',
        digits='Commission Rate',
        help='In-charge pool percent (typically 1). Overrides the product value when set; '
             'leave 0 to inherit from the product.',
    )
    renewal_incharge_percent = fields.Float(
        string='Renewal In-charge % (Year 2 Onward)',
        digits='Commission Rate',
        help='In-charge pool percent repeated every renewal year from Year 2 until '
             'maturity. It is frozen when the investment is confirmed, so later '
             'configuration changes do not affect existing contracts. Set 0 for no '
             'in-charge commission after Year 1.',
    )
    incharge_base_price = fields.Monetary(
        string='In-charge Base Price',
        currency_field='currency_id',
        help='For the Above Base Price method: the in-charge pool is In-charge %% of the '
             'amount exceeding this price.',
    )
    incharge_declining = fields.Boolean(
        string='Legacy: In-charge Declines by Year',
        help='Legacy compatibility field. New investments use Renewal In-charge % '
             '(Year 2 Onward), repeated unchanged until maturity.',
    )
    incharge_year_rate_ids = fields.One2many(
        'incharge.year.rate', 'project_id', string='Legacy In-charge Year Rates',
        help='Legacy compatibility data; hidden from the current UI.',
    )

    # ── Investment presets (QA ENH_003/004/005): one click fills the
    #    implementation delay, split, service charge and in-charge defaults ──
    investment_preset = fields.Selection([
        ('normal', 'Normal Investment'),
        ('shareholder', 'Shareholder Investment'),
    ], string='Investment Type',
        help='Preset for investment projects. Normal: dividend starts after a 15-day '
             'implementation period; Shareholder: after 75 days. Selecting a preset '
             'also proposes the standard allocation (Company 82 / Agency 6 / '
             'Commission 11 / In-charge 1) and the 12.5%% service charge — all '
             'remain editable before saving.')
    default_incharge_line_ids = fields.One2many(
        'project.incharge.line', 'project_id',
        string='Default In-charge Distribution',
        help='Copied onto new investments of this project that have no in-charge '
             'lines of their own. Shares must total exactly 100%.',
    )

    # ── First-period dividend override POLICY (owner follow-up, 2026-07-16):
    #    the project only holds the standard duration presets (Normal 15 /
    #    Shareholder 75 days, see investment_preset) and an OPTIONAL cap on
    #    how much extra an admin may approve. The actual delay measurement
    #    and approval decision live on each investment.record — see
    #    investment.record.first_period_extra_percent — so they freeze per
    #    contract and are never affected by later project edits. ──
    first_period_extra_max_percent = fields.Float(
        string='First-Period Extra % Cap',
        digits='Commission Rate',
        tracking=True,
        help='Optional policy cap: the maximum First-Period Extra %% an admin may '
             'approve on an individual investment under this project. Leave 0 for no cap. '
             'This is a policy default, NOT an active compensation — the actual decision '
             'is made per investment.',
    )

    # ── Special Bonus (SB) — DEFAULT % that pre-fills onto each sale and is
    #    part of the 100% split equation. Overrides the product value. ──────
    split_special_bonus_percent = fields.Float(
        string='Special Bonus %',
        digits='Commission Rate',
        help='Default Year-1 Special Bonus pool %. Part of the 100%% split '
             '(Company + Agency + Commission + In-charge + SB = 100). Pre-fills '
             'onto each sale, where it can be adjusted. Overrides the product value.',
    )
    renewal_special_bonus_percent = fields.Float(
        string='Renewal Special Bonus % (Year 2 Onward)',
        digits='Commission Rate',
        help='Default Special Bonus pool % from Year 2 onward. Pre-fills onto '
             'each investment and is frozen at confirmation. Overrides the product value.',
    )
    sb_designation_total = fields.Float(
        string='Special Bonus Rules Total %', digits='Commission Rate',
        compute='_compute_sb_designation_status',
        help='Live, informational (non-blocking) sum of every designation\'s '
             'Special Bonus rate for this project.',
    )
    sb_designation_status = fields.Char(
        string='Special Bonus Rules vs Special Bonus %',
        compute='_compute_sb_designation_status',
        help='Informational only — does not block saving this project.',
    )
    skipped_designation_destination = fields.Selection([
        ('system', 'Use System Default'),
        ('employee', 'The Employee Who Bridges The Gap'),
        ('company', 'Company'),
        ('administration', 'Administration Cost'),
        ('agency', 'Agency'),
    ], string='Skipped Designation Destination', default='system',
        help='Where a stacked/level-gap-bridged designation\'s commission goes when '
             'nobody occupies that rank in a sale\'s actual referral chain. Overrides '
             'the system-wide setting when not "Use System Default".',
    )

    # ── First-year royalty override (investor side) ────────────────────────
    # Owner: "for first year he can give specific rate of percentage, so first
    # year his investor gets that rate, then next year rate will be according
    # to the given royalty rate." Only consulted when the global Settings
    # toggle installment_management.enable_first_year_royalty is on, and
    # frozen onto each investment at confirmation so later edits never change
    # an investment already sold.
    first_year_royalty_percent = fields.Float(
        string='First-Year Royalty %',
        digits='Commission Rate',
        help='Royalty percentage paid to the investor for YEAR 1 only. Year 2 onward '
             'uses the normal Royalty % above. Leave 0 to use the normal rate for every '
             'year. Requires "Different Royalty Rate for First Year" in Settings.',
    )

    # ── Pay the first commission at funding, not at the first royalty ──────
    # Owner rule (2026-08-19): normally a 5-year investment pays the employee
    # 5 commissions — year 1 when the year-1 royalty is posted, then one per
    # renewal year. With this ON the employee is paid a 6th time: the year-1
    # commission is approved the moment Post Funding is clicked (immediately
    # withdrawable), and EVERY royalty year 1..N then pays a further
    # next-year-rate commission. So tenure 5 -> 6 payouts.
    #
    # Frozen onto each investment at confirmation
    # (investment.record.upfront_commission_enabled), so flipping this later
    # never changes what an already-sold investment pays.
    investment_upfront_commission = fields.Boolean(
        string='Pay First Commission at Funding',
        help='ON: the employee is paid immediately when funding is posted (year-1 rate, '
             'instantly withdrawable) AND still earns a commission for every royalty year '
             'at the next-year rate — a 5-year investment pays 6 commissions instead of 5.\n'
             'OFF (default): the year-1 commission waits for the year-1 royalty payment, '
             'and a 5-year investment pays 5 commissions.\n'
             'Only an Investment Administrator can change this. Applies to investments '
             'confirmed after the change — already-confirmed ones keep what they were sold with.',
    )

    # ── Renewal commission timing (project overrides product; default 1 year) ──
    renewal_start_value = fields.Integer(
        string='Renewal Starts After',
        help='Waiting period between funding/sale and the first renewal-commission year (year 2). '
             'Overrides the product value; leave 0 to use the product (or the 1-year default).',
    )
    renewal_start_unit = fields.Selection([
        ('months', 'Months'),
        ('years', 'Years'),
    ], string='Renewal Start Unit', default='years')

    # ── Unsettled amount routing (project override) ──────────────────
    # The global Settings value is copied only when the project is created.
    # After that, each project is independent and can route its undistributed
    # Special Bonus / unassigned In-charge pool to Company or Agency.
    direct_sale_rank_stacking = fields.Boolean(
        string='Direct Sale: Pay All Lower Ranks',
        default=True,
        help='ON (default): when an employee closes a sale personally, every '
             'designation RANKED BELOW their own is paid to them as well — a '
             'Deputy Director selling directly collects Deputy Director + '
             'Assistant Director + Marketing Manager. Nobody below them worked '
             'on that sale, so none of those rates go unclaimed.\n\n'
             'OFF: only designations they actually employ someone at are folded '
             'onto them; any remaining lower rate stays with the company.\n\n'
             'Ranking comes from the Level on each Job Position (1 = most '
             'senior). Like every rate, this is frozen at confirmation, so '
             'changing it never affects an investment already sold.',
    )

    unsettled_amount_destination = fields.Selection([
        ('company', 'Company'),
        ('agency', 'Agency'),
    ], string='Unsettled Amount Destination', required=True, tracking=True,
        default=lambda self: self._default_unsettled_amount_destination(),
        help='Project-specific destination for undistributed Special Bonus and an '
             'In-charge pool with no selected employee. The value is copied from '
             'global settings only when this project is created, then remains '
             'independent. It is frozen on each investment at confirmation.')
    unsettled_agency_partner_id = fields.Many2one(
        'res.partner',
        string='Unsettled Agency Partner',
        tracking=True,
        default=lambda self: self._default_unsettled_agency_partner(),
        help='Agency partner used only when this project routes unsettled amounts '
             'to Agency. The partner is frozen on each investment at confirmation.',
    )

    # ── Agency deduction override (project beats product beats system) ──
    commission_deduction_percent = fields.Float(
        string='Agency Deduction %',
        digits='Commission Rate',
        help='Percentage the company retains from commissions earned on this project. '
             'Overrides the product and system-wide settings when set (>0). Leave 0 to inherit.',
    )
    administration_deduction_percent = fields.Float(
        string='Administration Deduction %',
        digits='Commission Rate',
        help='Percentage retained for Administration from commissions earned on this '
             'project (investment AND installment) — same mechanism as Agency '
             'Deduction, posted to its own Administration Retention '
             'Income account. Overrides the product and system-wide settings when '
             'set (>0). Leave 0 to inherit.',
    )
    capital_raised = fields.Monetary(
        string='Capital Raised',
        compute='_compute_capital_stats',
        currency_field='currency_id',
    )

    total_sales_amount = fields.Monetary(
        string='Total Sales',
        compute='_compute_sales_stats',
        currency_field='currency_id',
    )
    total_commission_paid = fields.Monetary(
        string='Commission Paid',
        compute='_compute_payout_stats',
        currency_field='currency_id',
    )
    total_royalty_paid = fields.Monetary(
        string='Royalty Paid',
        compute='_compute_payout_stats',
        currency_field='currency_id',
    )

    installment_plan_ids = fields.One2many(
        'installment.plan', 'project_id', string='Installment Plans',
    )
    investment_record_ids = fields.One2many(
        'investment.record', 'project_id', string='Investments',
    )
    royalty_config_id = fields.One2many(
        'royalty.config', 'project_id', string='Royalty Configuration',
    )


    plan_count = fields.Integer(compute='_compute_counts')
    investment_count = fields.Integer(compute='_compute_counts')
    commission_count = fields.Integer(compute='_compute_counts')
    investor_count = fields.Integer(compute='_compute_counts')
    customer_count = fields.Integer(compute='_compute_counts')
    salesman_count = fields.Integer(compute='_compute_counts')
    sale_order_count = fields.Integer(compute='_compute_counts')

    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )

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

    @api.constrains('is_real_estate', 'unsettled_amount_destination',
                    'unsettled_agency_partner_id')
    def _check_project_unsettled_routing(self):
        for project in self:
            if (project.is_real_estate
                    and project.unsettled_amount_destination == 'agency'
                    and not project.unsettled_agency_partner_id):
                raise ValidationError(_(
                    'Select an Unsettled Agency Partner on project %s because its '
                    'Unsettled Amount Destination is Agency.'
                ) % project.display_name)

    @api.constrains('split_company_percent', 'split_agency_percent', 'split_administration_percent',
                    'split_commission_percent', 'incharge_type', 'incharge_percent',
                    'split_special_bonus_percent')
    def _check_amount_split_percents(self):
        """Blocking on THIS side: the six buckets must total 100 (structurally
        guaranteed since Commission % is a computed remainder). Whether the
        designation rules match Commission % is NEVER blocking anywhere
        (v19.0.2.1.28 removed that hard constraint per owner's explicit
        instruction) — only shown as an informational status via
        `designation_commission_status`."""
        ProductTemplate = self.env['product.template']
        for project in self:
            ProductTemplate._validate_split_percents(
                project.split_company_percent,
                project.split_agency_percent,
                project.split_commission_percent,
                _('project %s') % project.display_name,
                incharge=project.incharge_percent if project.incharge_type == 'percent' else 0.0,
                special_bonus=project.split_special_bonus_percent,
                administration=project.split_administration_percent,
            )

    @api.depends('split_company_percent', 'split_agency_percent', 'split_administration_percent',
                 'incharge_percent', 'incharge_type', 'split_special_bonus_percent')
    def _compute_split_commission_percent(self):
        """Commission % = remainder of the 100% split, computed (not just
        onchange-suggested — see product_template's identical field for why):
        Commission = 100 - Company - Agency - Administration Cost - In-charge -
        Special Bonus. The designation commission rates must then add up to
        this Commission %."""
        for project in self:
            if not (project.split_company_percent or project.split_agency_percent):
                project.split_commission_percent = 0.0
                continue
            inch = project.incharge_percent if project.incharge_type == 'percent' else 0.0
            remainder = 100.0 - (project.split_company_percent or 0.0) \
                - (project.split_agency_percent or 0.0) - (project.split_administration_percent or 0.0) \
                - (inch or 0.0) - (project.split_special_bonus_percent or 0.0)
            project.split_commission_percent = max(0.0, rate_round(project.env, remainder))

    @api.onchange('investment_preset')
    def _onchange_investment_preset(self):
        """Fill the standard configuration for the chosen preset. Everything
        stays editable; the constraints re-validate on save."""
        if not self.investment_preset:
            return
        self.implementation_duration = 15 if self.investment_preset == 'normal' else 75
        self.implementation_duration_unit = 'days'
        if not (self.split_company_percent or self.split_agency_percent
                or self.incharge_percent):
            self.split_company_percent = 82.0
            self.split_agency_percent = 6.0
            # split_commission_percent is a computed field (100 - Company -
            # Agency - In-charge - SB) — no need to set it; it recomputes
            # automatically to 11.0 once Company/Agency/In-charge are set here.
            self.incharge_type = 'percent'
            self.incharge_percent = 1.0
            self.renewal_incharge_percent = 1.0
        if not self.commission_deduction_percent:
            self.commission_deduction_percent = 12.5

    @api.constrains('investment_preset', 'split_company_percent', 'split_agency_percent',
                    'split_commission_percent', 'incharge_percent')
    def _check_preset_configuration_complete(self):
        """Save-time validation for preset projects (QA ENH_006): a project
        that declares an investment type must have a complete allocation —
        no blank/zero core buckets. The 100% total and the designation-rate
        balance are enforced by the existing constraints."""
        for project in self:
            if not project.investment_preset:
                continue
            missing = []
            if project.split_company_percent <= 0:
                missing.append(_('Company Amount %'))
            if project.split_commission_percent <= 0:
                missing.append(_('Commission Amount %'))
            if project.incharge_type == 'percent' and project.incharge_percent <= 0:
                missing.append(_('In-charge %'))
            if missing:
                raise ValidationError(_(
                    'Project %(project)s is configured as "%(preset)s" but its investment '
                    'allocation is incomplete. Set the following field(s) before saving: %(fields)s.'
                ) % {
                    'project': project.display_name,
                    'preset': dict(project._fields['investment_preset'].selection).get(project.investment_preset),
                    'fields': ', '.join(missing),
                })

    @api.constrains('first_period_extra_max_percent')
    def _check_first_period_extra_max_percent(self):
        for project in self:
            if not (0 <= project.first_period_extra_max_percent <= 100):
                raise ValidationError(_('First-Period Extra %% Cap on project %s must be between 0 and 100.') % project.display_name)

    @api.constrains('incharge_type', 'incharge_percent', 'renewal_incharge_percent', 'incharge_base_price')
    def _check_incharge_config(self):
        for project in self:
            if project.incharge_percent < 0 or project.incharge_percent > 100:
                raise ValidationError(_('In-charge %% on project %s must be between 0 and 100.') % project.display_name)
            if project.renewal_incharge_percent < 0 or project.renewal_incharge_percent > 100:
                raise ValidationError(_('Renewal In-charge %% on project %s must be between 0 and 100.') % project.display_name)
            if rate_compare(project.env, project.renewal_incharge_percent, project.incharge_percent) > 0:
                raise ValidationError(_(
                    'Renewal In-charge %% on project %(project)s cannot exceed the Year-1 '
                    'In-charge %% (%(year1)s%%). The difference from Year 1 is retained by the company.'
                ) % {'project': project.display_name, 'year1': project.incharge_percent})
            if (project.incharge_type == 'above_base' and project.incharge_percent
                    and project.incharge_base_price <= 0):
                raise ValidationError(_(
                    'Set a positive In-charge Base Price on project %s for the '
                    '"Above Base Price" in-charge method.') % project.display_name)

    @api.depends('split_commission_percent')
    def _compute_designation_commission_status(self):
        """Non-blocking informational status (see product_template's identical
        compute for why this is display-only)."""
        Rule = self.env['designation.commission.rule'].sudo()
        for project in self:
            total = Rule._invest_percent_total_for_project(project)
            universal_total = Rule._invest_percent_total_global()
            project.designation_commission_total = total
            project.designation_commission_universal_total = universal_total
            diff = rate_round(project.env, (project.split_commission_percent or 0.0) - total)
            comparison = rate_compare(project.env, diff, 0.0)
            universal_note = _(' (universal/global rules alone total %s%%.)') % universal_total \
                if rate_compare(project.env, universal_total, total) != 0 else ''
            if comparison == 0:
                project.designation_commission_status = _(
                    'Designation Commission Rules total %(total)s%%, matching '
                    'Commission %% exactly.%(universal)s') % {'total': total, 'universal': universal_note}
            elif comparison > 0:
                project.designation_commission_status = _(
                    'Designation Commission Rules total %(total)s%%, which is '
                    '%(diff)s%% BELOW Commission %% (%(commission)s%%). Add %(diff)s%% '
                    'more across the rules for this project, or lower Commission %%.%(universal)s'
                ) % {'total': total, 'diff': diff, 'commission': project.split_commission_percent,
                     'universal': universal_note}
            else:
                project.designation_commission_status = _(
                    'Designation Commission Rules total %(total)s%%, which is '
                    '%(diff)s%% ABOVE Commission %% (%(commission)s%%). Lower the rules '
                    'by %(diff)s%%, or raise Company/Agency/Administration Cost/In-charge/SB to reduce '
                    'Commission %% further.%(universal)s'
                ) % {'total': total, 'diff': -diff, 'commission': project.split_commission_percent,
                     'universal': universal_note}

    @api.depends('split_special_bonus_percent')
    def _compute_sb_designation_status(self):
        """Non-blocking informational status: sum of every designation's
        Special Bonus rate (designation.sb.rule) vs the flat Special Bonus %
        ceiling. Mirrors _compute_designation_commission_status exactly —
        display-only, never blocks saving (see designation.sb.rule, which
        deliberately has no hard balance constraint, unlike
        designation.commission.rule)."""
        Rule = self.env['designation.sb.rule'].sudo()
        for project in self:
            total = Rule._sb_percent_total_for_project(project)
            project.sb_designation_total = total
            diff = rate_round(project.env, (project.split_special_bonus_percent or 0.0) - total)
            comparison = rate_compare(project.env, diff, 0.0)
            if comparison == 0:
                project.sb_designation_status = _(
                    'Special Bonus Rules total %(total)s%%, matching '
                    'Special Bonus %% exactly.') % {'total': total}
            elif comparison > 0:
                project.sb_designation_status = _(
                    'Special Bonus Rules total %(total)s%%, which is '
                    '%(diff)s%% BELOW Special Bonus %% (%(sb)s%%). Add %(diff)s%% '
                    'more across the rules for this project, or lower Special Bonus %%.'
                ) % {'total': total, 'diff': diff, 'sb': project.split_special_bonus_percent}
            else:
                project.sb_designation_status = _(
                    'Special Bonus Rules total %(total)s%%, which is '
                    '%(diff)s%% ABOVE Special Bonus %% (%(sb)s%%). Lower the rules '
                    'by %(diff)s%%, or raise Special Bonus %% to match.'
                ) % {'total': total, 'diff': -diff, 'sb': project.split_special_bonus_percent}

    @api.constrains('commission_deduction_percent')
    def _check_commission_deduction_percent(self):
        for project in self:
            if not (0 <= project.commission_deduction_percent <= 100):
                raise ValidationError(_('Agency Deduction %% on project %s must be between 0 and 100.') % project.display_name)

    @api.constrains('administration_deduction_percent')
    def _check_administration_deduction_percent(self):
        for project in self:
            if not (0 <= project.administration_deduction_percent <= 100):
                raise ValidationError(_('Administration Deduction %% on project %s must be between 0 and 100.') % project.display_name)

    _ROYALTY_RATE_FIELDS = {'royalty_type', 'royalty_percent', 'fixed_royalty_amount'}

    def _check_royalty_rate_authorized(self, vals, creating=False):
        """Only an Investment Administrator may set/change Royalty Type,
        Royalty Percent, or Fixed Royalty Amount on a project — this preset
        overrides the product and flows down onto every new investment via
        `investment.record._prepare_rule_vals_from_product`, so it must be
        gated here too (closes the bypass where a non-admin edits the
        project instead of the investment directly).

        `royalty_type` alone (CREATE only) is exempt when it's exactly the
        field's own Python `default='percent'` with no non-zero rate/amount
        (see product_template's identical guard for why). This exemption
        does NOT apply on WRITE — flipping royalty_type alone must still be
        blocked, since it can silently activate an existing
        fixed_royalty_amount without the caller ever touching a number.
        """
        present = self._ROYALTY_RATE_FIELDS.intersection(vals)
        if creating and present == {'royalty_type'} and vals.get('royalty_type') == 'percent':
            return
        if not present:
            return
        if not self.env.user.has_group('installment_management.group_investment_admin'):
            raise UserError(_(
                'Only an Investment Administrator can set the Royalty Type, '
                'Royalty Percent, or Fixed Royalty Amount on a project.'
            ))

    def _check_upfront_commission_authorized(self, vals, creating=False):
        """Only an Investment Administrator may switch "Pay First Commission
        at Funding" — it changes how many commissions every future
        investment on this project pays out (tenure vs tenure+1), so it is
        every bit as money-sensitive as the royalty rate above.

        On CREATE only a truthy value is gated: a form always posts every
        Boolean, so blocking a plain `False` would stop a manager from
        creating any project at all. On WRITE the key is only present when
        the value actually changed, so both directions are gated there.
        """
        if 'investment_upfront_commission' not in vals:
            return
        if creating and not vals.get('investment_upfront_commission'):
            return
        if not self.env.user.has_group('installment_management.group_investment_admin'):
            raise UserError(_(
                'Only an Investment Administrator can change "Pay First Commission '
                'at Funding" — it changes how many commissions every new investment '
                'on this project will pay.'
            ))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_royalty_rate_authorized(vals, creating=True)
            self._check_upfront_commission_authorized(vals, creating=True)
        return super().create(vals_list)

    def write(self, vals):
        self._check_royalty_rate_authorized(vals)
        self._check_upfront_commission_authorized(vals)
        return super().write(vals)

    def _compute_amount_split_count(self):
        for project in self:
            project.amount_split_count = len(project.sudo().amount_split_ids)

    def action_view_amount_splits(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Amount Splits — %s') % (self.name or ''),
            'res_model': 'investment.amount.split',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
        }

    # ==================== COMPUTES ====================

    def _compute_unit_stats(self):
        for project in self:
            sold = len(project.installment_plan_ids.filtered(
                lambda p: p.state in ('confirmed', 'in_progress', 'completed')
            ))
            project.units_sold = sold
            project.units_available = max(project.total_units - sold, 0)

    def _compute_capital_stats(self):
        for project in self:
            project.capital_raised = sum(
                project.investment_record_ids.filtered(
                    lambda i: i.state in ('confirmed', 'active', 'matured')
                ).mapped('amount')
            )

    def _compute_sales_stats(self):
        for project in self:
            project.total_sales_amount = sum(
                project.installment_plan_ids.mapped('total_amount')
            )

    def _compute_payout_stats(self):
        Commission = self.env['commission.record']
        for project in self:
            commissions = Commission.search([('project_id', '=', project.id)])
            project.total_commission_paid = sum(
                commissions.filtered(lambda c: c.stream_type != 'royalty').mapped('commission_amount')
            )
            project.total_royalty_paid = sum(
                commissions.filtered(lambda c: c.stream_type == 'royalty').mapped('commission_amount')
            )

    def _compute_counts(self):
        Commission = self.env['commission.record']
        SaleOrder = self.env['sale.order']
        for project in self:
            project.plan_count = len(project.installment_plan_ids)
            project.investment_count = len(project.investment_record_ids)
            project.commission_count = Commission.search_count([('project_id', '=', project.id)])
            project.investor_count = len(project.investment_record_ids.mapped('partner_id'))
            project.customer_count = len(project.installment_plan_ids.mapped('partner_id'))
            project.salesman_count = len(project.installment_plan_ids.mapped('employee_id'))
            project.sale_order_count = SaleOrder.search_count([('real_estate_project_id', '=', project.id)])

    # ==================== ACTIONS ====================

    def action_view_installment_plans(self):
        self.ensure_one()
        return {
            'name': _('Installment Plans'),
            'type': 'ir.actions.act_window',
            'res_model': 'installment.plan',
            'view_mode': 'list,form,kanban',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_view_investments(self):
        self.ensure_one()
        return {
            'name': _('Investments'),
            'type': 'ir.actions.act_window',
            'res_model': 'investment.record',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_view_commissions(self):
        self.ensure_one()
        return {
            'name': _('Commissions'),
            'type': 'ir.actions.act_window',
            'res_model': 'commission.record',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_view_investors(self):
        self.ensure_one()
        partner_ids = self.investment_record_ids.mapped('partner_id').ids
        return {
            'name': _('Investors of %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'view_mode': 'kanban,list,form',
            'domain': [('id', 'in', partner_ids)],
        }

    def action_view_customers(self):
        self.ensure_one()
        partner_ids = self.installment_plan_ids.mapped('partner_id').ids
        return {
            'name': _('Customers of %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'view_mode': 'kanban,list,form',
            'domain': [('id', 'in', partner_ids)],
        }

    def action_view_salesmen(self):
        self.ensure_one()
        emp_ids = self.installment_plan_ids.mapped('employee_id').ids
        return {
            'name': _('Salesmen on %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'hr.employee',
            'view_mode': 'kanban,list,form',
            'domain': [('id', 'in', emp_ids)],
        }

    def action_view_sale_orders(self):
        self.ensure_one()
        return {
            'name': _('Sale Orders for %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('real_estate_project_id', '=', self.id)],
            'context': {'default_real_estate_project_id': self.id},
        }

    # ==================== KPI HELPERS (used by the form's KPI tab) ====================

    def kpi_top_customers(self, limit=5):
        self.ensure_one()
        plans = self.installment_plan_ids.filtered(lambda p: p.state in ('confirmed', 'in_progress', 'completed'))
        agg = {}
        for plan in plans:
            partner = plan.partner_id
            if not partner:
                continue
            entry = agg.setdefault(partner.id, {'partner_id': partner.id, 'name': partner.name, 'amount': 0.0, 'count': 0})
            entry['amount'] += plan.total_amount or 0.0
            entry['count'] += 1
        return sorted(agg.values(), key=lambda r: -r['amount'])[:limit]

    def kpi_top_investors(self, limit=5):
        self.ensure_one()
        agg = {}
        for inv in self.investment_record_ids.filtered(lambda i: i.state in ('confirmed', 'active', 'matured')):
            partner = inv.partner_id
            if not partner:
                continue
            entry = agg.setdefault(partner.id, {'partner_id': partner.id, 'name': partner.name, 'amount': 0.0, 'count': 0})
            entry['amount'] += inv.amount or 0.0
            entry['count'] += 1
        return sorted(agg.values(), key=lambda r: -r['amount'])[:limit]

    def kpi_top_salesmen(self, limit=5):
        self.ensure_one()
        plans = self.installment_plan_ids.filtered(lambda p: p.state in ('confirmed', 'in_progress', 'completed'))
        agg = {}
        for plan in plans:
            emp = plan.employee_id
            if not emp:
                continue
            entry = agg.setdefault(emp.id, {'employee_id': emp.id, 'name': emp.name, 'amount': 0.0, 'count': 0})
            entry['amount'] += plan.total_amount or 0.0
            entry['count'] += 1
        return sorted(agg.values(), key=lambda r: -r['amount'])[:limit]
