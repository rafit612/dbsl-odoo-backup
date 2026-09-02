# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .precision_utils import rate_compare, rate_round


class ProductTemplate(models.Model):
    """Product-level investment / royalty configuration.

    A product can be flagged as an investment-eligible offering. The fields
    here are used as fallback defaults when an `investment.record` is created
    with this product. Project-level rules take priority when the product is
    linked to a real estate project.
    """
    _inherit = 'product.template'

    is_investment_product = fields.Boolean(
        string='Investment Product',
        help='Tick to expose this product as an investment offering with royalty + referral commission.',
    )

    is_installment_product = fields.Boolean(
        string='Installment Product',
        help='Tick to expose this product as an installment offering. This enables creating an installment plan directly from a sales quotation.',
    )

    type = fields.Selection(
        selection_add=[
            ('installment', 'Installment'),
            ('investment', 'Investment'),
        ],
        ondelete={
            'installment': 'set consu',
            'investment': 'set consu'
        },
        # QA feedback: this company's products are overwhelmingly installment
        # offerings; new products defaulted to plain "Goods" and had to be
        # switched every time. Default to Installment instead — still a
        # one-click change on the product form for the rare non-installment item.
        default='installment',
    )

    @api.onchange('type')
    def _onchange_type_sync_installment_investment(self):
        """Keep the Investment/Installment tab checkboxes in sync with the
        General Information Product Type, so users don't have to set both
        (issue: values could silently disagree if only one was updated)."""
        if self.type == 'installment':
            self.is_installment_product = True
        elif self.type == 'investment':
            self.is_investment_product = True

    @api.onchange('is_installment_product', 'is_investment_product')
    def _onchange_incharge_flags_sync_type(self):
        """Reverse direction of the sync above (QA feedback: new products
        stayed on the default "Goods" type when only the Installment/
        Investment tab checkbox was ticked, so they still showed up mixed
        into plain product pickers). Ticking either checkbox now also moves
        the General Information Product Type off Goods/Service/Combo."""
        if self.is_installment_product and self.type != 'installment':
            self.type = 'installment'
        elif self.is_investment_product and self.type != 'investment':
            self.type = 'investment'

    _ROYALTY_RATE_FIELDS = {'royalty_type', 'royalty_percent', 'fixed_royalty_amount'}

    def _check_royalty_rate_authorized(self, vals, creating=False):
        """Only an Investment Administrator may set/change Royalty Type,
        Royalty Percent, or Fixed Royalty Amount on a product — this is the
        preset that flows down onto every new investment via
        `investment.record._prepare_rule_vals_from_product`, so it must be
        gated here too, not just on the investment (closes the bypass where a
        non-admin edits the product instead of the investment directly).

        `royalty_type` alone (CREATE only) is exempt when it's exactly the
        field's own Python `default='percent'` with no non-zero rate/amount —
        the ORM silently injects that default into every create() vals dict
        regardless of whether the caller ever mentioned royalty. This
        exemption does NOT apply on WRITE — an explicit write() vals dict is
        never auto-populated, so flipping royalty_type alone (e.g. to
        silently activate an existing fixed_royalty_amount without touching
        a number) must still be blocked.
        """
        present = self._ROYALTY_RATE_FIELDS.intersection(vals)
        if creating and present == {'royalty_type'} and vals.get('royalty_type') == 'percent':
            return
        if not present:
            return
        if not self.env.user.has_group('installment_management.group_investment_admin'):
            raise UserError(_(
                'Only an Investment Administrator can set the Royalty Type, '
                'Royalty Percent, or Fixed Royalty Amount on a product.'
            ))

    @api.model_create_multi
    def create(self, vals_list):
        """Same checkbox->type sync as the onchange above, but for
        programmatic/API creation (imports, scripts, other modules) where
        onchange never fires."""
        for vals in vals_list:
            self._check_royalty_rate_authorized(vals, creating=True)
            if 'type' not in vals:
                if vals.get('is_installment_product'):
                    vals['type'] = 'installment'
                elif vals.get('is_investment_product'):
                    vals['type'] = 'investment'
        return super().create(vals_list)

    def write(self, vals):
        self._check_royalty_rate_authorized(vals)
        return super().write(vals)

    real_estate_project_id = fields.Many2one(
        'project.project',
        string='Real Estate Project',
        domain="[('is_real_estate', '=', True)]",
        help='Project this product belongs to. Used to scope investments and commission rules.',
    )

    investment_tier_id = fields.Many2one(
        'investment.tier',
        string='Legacy Default Investment Tier',
        help='Legacy fallback only. New investment products should use project/product investment rules.',
    )

    royalty_frequency = fields.Selection([
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('half_yearly', 'Half-Yearly'),
        ('yearly', 'Yearly'),
        ('profit_window', 'Profit Window (months 12–16 each year)'),
    ], string='Royalty Frequency', default='yearly')

    implementation_duration = fields.Integer(
        string='Implementation Duration',
        default=0,
        help='Waiting/setup period after funding before royalty counting starts.',
    )
    implementation_duration_unit = fields.Selection([
        ('days', 'Days'),
        ('months', 'Months'),
    ], string='Implementation Duration Unit', default='days')

    royalty_interval_value = fields.Integer(
        string='Royalty Interval',
        default=1,
        help='How often royalty is paid. Example: 6 Months for half-yearly payouts.',
    )
    royalty_interval_unit = fields.Selection([
        ('months', 'Months'),
        ('years', 'Years'),
    ], string='Royalty Interval Unit', default='years')

    royalty_tenure_value = fields.Integer(
        string='Royalty Tenure',
        default=3,
        help='Total royalty duration. Example: 6 Years.',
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
        help='Annual royalty percentage paid to the investor. Non-yearly intervals are prorated by interval length.',
    )

    fixed_royalty_amount = fields.Monetary(
        string='Fixed Royalty Amount',
        currency_field='currency_id',
        help='Fixed royalty amount paid for each generated royalty cycle.',
    )

    royalty_duration_years = fields.Integer(
        string='Legacy Royalty Duration (Years)',
        default=3,
        help='Legacy duration used by existing MLM rules. New investment contracts use Royalty Tenure.',
    )

    referral_commission_percent = fields.Float(
        string='Referral Commission %',
        digits='Commission Rate',
        help='One-time commission percent paid to the upline of the salesperson when an investor buys this product.',
    )

    investment_min_amount = fields.Monetary(
        string='Minimum Investment',
        currency_field='currency_id',
    )
    investment_max_amount = fields.Monetary(
        string='Maximum Investment',
        currency_field='currency_id',
    )

    # ── Investment amount split (Company / Agency / Commission) ──────
    # Percentages of the invested amount kept by the company, paid to the
    # agency, and reserved as the commission pool (designation commission +
    # special bonus + in-charge). Project values override these if set.
    split_company_percent = fields.Float(
        string='Company Amount %',
        digits='Commission Rate',
        help='Share of the invested amount the company keeps. Project value overrides this if set.',
    )
    split_agency_percent = fields.Float(
        string='Agency Amount %',
        digits='Commission Rate',
        help='Share of the invested amount paid to the agency/agent. Project value overrides this if set.',
    )
    split_administration_percent = fields.Float(
        string='Administration Cost %',
        digits='Commission Rate',
        help='Share of the invested amount retained for Administration Cost. Part of the '
             '100%% split (Company + Agency + Administration Cost + Commission + In-charge '
             '+ SB = 100). Posted to its own Administration Payable account at '
             'funding. Project value overrides this if set.',
    )
    split_commission_percent = fields.Float(
        string='Commission Amount %',
        digits='Commission Rate',
        compute='_compute_split_commission_percent', store=True, readonly=False,
        help='Designation commission pool — auto-computed as the remainder '
             '(100 - Company - Agency - Administration Cost - In-charge - Special '
             'Bonus), recomputed on every save regardless of how the record was '
             'edited (form, import, script). The designation commission rates '
             'must add up to this %. Project value overrides this if set.',
    )
    designation_commission_total = fields.Float(
        string='Designation Rules Total % (this project)', digits='Commission Rate',
        compute='_compute_designation_commission_status',
        help='Live, informational (non-blocking) sum of every designation\'s '
             'Investment Sale rate AS ACTUALLY RESOLVED for this product\'s '
             'real-estate project — a project-specific rule wins over the '
             'global one per designation.',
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
        help='Informational only — does not block saving this product.',
    )
    amount_split_ids = fields.One2many(
        'investment.amount.split', 'product_tmpl_id', string='Amount Splits',
    )
    amount_split_count = fields.Integer(compute='_compute_amount_split_count')

    # ── In-charge commission (project overrides; pool split among the
    #    in-charge employees added on each investment / plan) ──────────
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
        help='In-charge pool percent (typically 1). Leave 0 to disable. '
             'Project value overrides this when set.',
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
        'incharge.year.rate', 'product_tmpl_id', string='Legacy In-charge Year Rates',
        help='Legacy compatibility data; hidden from the current UI.',
    )

    # ── Special Bonus (SB) — DEFAULT % that pre-fills onto each sale and is
    #    part of the 100% split equation (Company + Agency + Commission +
    #    In-charge + SB = 100). Editable per sale on the investment/plan. ────
    split_special_bonus_percent = fields.Float(
        string='Special Bonus %',
        digits='Commission Rate',
        help='Default Year-1 Special Bonus pool %. Part of the 100%% split '
             '(Company + Agency + Commission + In-charge + SB = 100). Pre-fills '
             'onto each sale, where it can be adjusted. Project value overrides '
             'this when set.',
    )
    renewal_special_bonus_percent = fields.Float(
        string='Renewal Special Bonus % (Year 2 Onward)',
        digits='Commission Rate',
        help='Default Special Bonus pool % from Year 2 onward. Pre-fills onto '
             'each investment and is frozen at confirmation. Project value '
             'overrides this when set.',
    )
    sb_designation_total = fields.Float(
        string='Special Bonus Rules Total %', digits='Commission Rate',
        compute='_compute_sb_designation_status',
        help='Live, informational (non-blocking) sum of every designation\'s '
             'Special Bonus rate for this product\'s real-estate project.',
    )
    sb_designation_status = fields.Char(
        string='Special Bonus Rules vs Special Bonus %',
        compute='_compute_sb_designation_status',
        help='Informational only — does not block saving this product.',
    )
    skipped_designation_destination = fields.Selection([
        ('system', 'Use System Default'),
        ('employee', 'The Employee Who Bridges The Gap'),
        ('company', 'Company'),
        ('administration', 'Administration Cost'),
        ('agency', 'Agency'),
    ], string='Skipped Designation Destination', default='system',
        help='Where a stacked/level-gap-bridged designation\'s commission goes when '
             'nobody occupies that rank in a sale\'s actual referral chain. Project '
             'value overrides this when not "Use System Default".',
    )

    # ── Renewal commission timing (project overrides this; default 1 year) ──
    renewal_start_value = fields.Integer(
        string='Renewal Starts After',
        help='Waiting period between funding/sale and the first renewal-commission year (year 2). '
             'Project value overrides this; leave 0 for the 1-year default.',
    )
    renewal_start_unit = fields.Selection([
        ('months', 'Months'),
        ('years', 'Years'),
    ], string='Renewal Start Unit', default='years')

    # ── Agency deduction override (product beats system default) ──
    commission_deduction_percent = fields.Float(
        string='Agency Deduction %',
        digits='Commission Rate',
        help='Percentage the company retains from commissions earned on this product. '
             'Project value overrides this when set. Leave 0 to inherit the system default.',
    )
    administration_deduction_percent = fields.Float(
        string='Administration Deduction %',
        digits='Commission Rate',
        help='Percentage retained for Administration from commissions earned on this '
             'product (investment AND installment) — same mechanism as Agency '
             'Deduction, posted to its own Administration Retention '
             'Income account. Project value overrides this when set. Leave 0 to '
             'inherit the system default.',
    )

    royalty_notes = fields.Html(string='Royalty / Investment Notes')

    allow_investor_transfer = fields.Boolean(
        string='Allow Investor Transfer',
        default=True,
        help='Allow investor-visible transfer requests for contracts using this product.',
    )

    # ── Real Estate Product Specification ────────────────────────

    real_estate_type = fields.Selection([
        # Residential
        ('apartment', 'Apartment'),
        ('flat', 'Flat'),
        ('ready_flat', 'Ready Flat'),
        ('under_construction_flat', 'Under Construction Flat'),
        ('duplex', 'Duplex House'),
        ('villa', 'Villa'),
        ('condominium', 'Condominium'),
        # Plots
        ('residential_plot', 'Residential Plot'),
        ('commercial_plot', 'Commercial Plot'),
        ('gated_community', 'Gated Community'),
        ('farmhouse_plot', 'Farmhouse Plot'),
        ('resort_plot', 'Resort Plot'),
        ('industrial_plot', 'Industrial Plot'),
        # Land
        ('land', 'Land'),
        # Commercial Spaces
        ('commercial_space', 'Commercial Space'),
        ('office_space', 'Office Space'),
        ('shop_space', 'Shop Space'),
        ('showroom_space', 'Showroom Space'),
        ('warehouse_space', 'Warehouse Space'),
        # Other
        ('parking_space', 'Parking Space'),
    ], string='Property Type',
        help='Select the real estate property category to reveal relevant specification fields.')

    # ── Type group helpers (computed, used for conditional visibility) ──
    re_is_residential = fields.Boolean(compute='_compute_re_type_groups', store=False)
    re_is_plot = fields.Boolean(compute='_compute_re_type_groups', store=False)
    re_is_commercial_space = fields.Boolean(compute='_compute_re_type_groups', store=False)
    re_is_community = fields.Boolean(compute='_compute_re_type_groups', store=False)

    def action_open_uom_config(self):
        """Open the Units of Measure list. Falls back to Settings if uom is not installed."""
        try:
            action = self.env.ref('uom.product_uom_form_action').sudo().read()[0]
            action['target'] = 'new'
            return action
        except Exception:
            return {
                'type': 'ir.actions.act_url',
                'url': '/odoo/settings',
                'target': 'new',
            }

    def action_setup_land_uom(self):
        """Create missing land UoM units. Idempotent — skips existing ones."""
        if 'uom.uom' not in self.env.registry:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Units of Measure Not Available',
                    'message': 'Please install the "uom" module first.',
                    'type': 'warning',
                    'sticky': True,
                },
            }

        Uom = self.env['uom.uom'].sudo()

        def _get_or_create(name, relative_uom=None, relative_factor=1.0):
            """Get existing UoM by name or create it. Returns the record."""
            existing = Uom.search([('name', '=', name)], limit=1)
            if existing:
                return existing
            vals = {'name': name, 'relative_factor': relative_factor}
            if relative_uom:
                vals['relative_uom_id'] = relative_uom.id
            return Uom.create(vals)

        # ── Real Estate Area tree (root: Sq Ft) ──────────────────
        # relative_factor = how many of the parent are in 1 of this unit
        sqft    = _get_or_create('Sq Ft')                              # root
        _get_or_create('Sq Inch',  sqft,  1 / 144)                    # 1 sqin = 1/144 sqft
        _get_or_create('Sq Meter', sqft,  10.7639)                    # 1 sqm  = 10.7639 sqft
        _get_or_create('Katha',    sqft,  720.0)                      # 1 katha = 720 sqft
        _get_or_create('Decimal',  sqft,  435.6)                      # 1 decimal = 435.6 sqft
        _get_or_create('Bigha',    sqft,  14400.0)                    # 1 bigha = 14400 sqft
        _get_or_create('Acre',     sqft,  43560.0)                    # 1 acre  = 43560 sqft

        # ── Real Estate Length tree (root: Feet) ──────────────────
        feet = _get_or_create('Feet')                                  # root
        _get_or_create('Inch',  feet,  1 / 12)                        # 1 inch = 1/12 ft
        _get_or_create('Cm',    feet,  1 / 30.48)                     # 1 cm   = 1/30.48 ft
        _get_or_create('Meter', feet,  3.28084)                       # 1 m    = 3.28084 ft
        _get_or_create('Km',    feet,  3280.84)                       # 1 km   = 3280.84 ft

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Land Units Ready',
                'message': 'All land area and length units have been added (existing ones were skipped).',
                'type': 'success',
                'sticky': False,
            },
        }

    @api.depends('real_estate_type')
    def _compute_re_type_groups(self):
        RESIDENTIAL = {'apartment', 'flat', 'ready_flat', 'under_construction_flat',
                       'duplex', 'villa', 'condominium'}
        PLOT = {'residential_plot', 'commercial_plot', 'land', 'farmhouse_plot',
                'resort_plot', 'industrial_plot', 'gated_community'}
        COMMERCIAL = {'commercial_space', 'office_space', 'shop_space',
                      'showroom_space', 'warehouse_space', 'parking_space'}
        COMMUNITY = {'gated_community', 'villa', 'condominium'}
        for p in self:
            t = p.real_estate_type or ''
            p.re_is_residential = t in RESIDENTIAL
            p.re_is_plot = t in PLOT
            p.re_is_commercial_space = t in COMMERCIAL
            p.re_is_community = t in COMMUNITY

    # ── Payment Min/Max Overrides ─────────────────────────────────
    payment_min_max_ids = fields.One2many(
        'installment.payment.min.max.rule',
        'parent_product_tmpl_id',
        string='Payment Min/Max Overrides',
        help='Override project-level payment type limits for this specific product.',
    )

    # ── Selling Price History ─────────────────────────────────────
    selling_price_history_ids = fields.One2many(
        'product.selling.price.history',
        'product_tmpl_id',
        string='Selling Price History',
    )
    re_resale_count = fields.Integer(
        string='Resales',
        compute='_compute_re_resale_count',
        store=False,
    )

    def _compute_re_resale_count(self):
        for rec in self:
            rec.re_resale_count = self.env['installment.plan'].search_count([
                ('product_line_ids.product_id.product_tmpl_id', '=', rec.id),
                ('is_resale', '=', True),
            ])

    def action_view_resale_plans(self):
        plans = self.env['installment.plan'].search([
            ('product_line_ids.product_id.product_tmpl_id', '=', self.id),
            ('is_resale', '=', True),
        ])
        return {
            'type': 'ir.actions.act_window',
            'name': 'Resale Plans',
            'res_model': 'installment.plan',
            'view_mode': 'list,form',
            'domain': [('id', 'in', plans.ids)],
            'context': {},
        }

    # ── Common fields (all RE types) ─────────────────────────────
    re_size = fields.Float('Size', digits=(10, 2))
    re_size_unit_id = fields.Many2one(
        'uom.uom',
        string='Size Unit',
        default=lambda self: self.env.ref(
            'installment_management.uom_land_sqft', raise_if_not_found=False),
    )

    # Current selling price — computed from the latest selling_price_history_ids line ≤ today.
    # Read-only; to change it, add a new line in the history table.
    re_price_per_unit = fields.Monetary(
        'Current Selling Price / Unit',
        currency_field='currency_id',
        compute='_compute_re_price_from_history',
        store=True,
        readonly=True,
        help='Auto-updated from the latest Selling Price History entry. '
             'To change the price, add a new line in the history table below.',
    )
    re_price_effective_date = fields.Date(
        'Price Effective From',
        compute='_compute_re_price_from_history',
        store=True,
        readonly=True,
    )

    @api.depends('selling_price_history_ids.price_per_unit',
                 'selling_price_history_ids.effective_date',
                 'list_price', 're_size')
    def _compute_re_price_from_history(self):
        today = fields.Date.today()
        for rec in self:
            latest = rec.selling_price_history_ids.filtered(
                lambda h: h.effective_date <= today
            ).sorted('effective_date', reverse=True)[:1]
            if latest:
                rec.re_price_per_unit = latest.price_per_unit
                rec.re_price_effective_date = latest.effective_date
            else:
                # No Selling Price History line yet — derive the per-unit price
                # from the standard Sales Price (which is the TOTAL property
                # price) divided by the size. e.g. Sales Price 20,000 for a
                # 5-Katha plot -> 4,000 / Katha. We never overwrite the Sales
                # Price itself; per-unit is purely derived for display and for
                # building plan/sale lines. Add a history line to track price
                # changes over time.
                if rec.re_size and rec.re_size > 0:
                    rec.re_price_per_unit = rec.list_price / rec.re_size
                else:
                    rec.re_price_per_unit = rec.list_price
                rec.re_price_effective_date = False

    def _sync_list_price_from_history(self):
        """Push the current real-estate TOTAL selling price (per-unit × size)
        into the standard Sales Price so quotations / sale lines use it.

        Issue #5 fix: list_price represents the Total Selling Price of the
        property, NOT the per-unit rate.  The per-unit rate is derived from
        list_price / size for display only.
        """
        today = fields.Date.today()
        for tmpl in self:
            latest = tmpl.selling_price_history_ids.filtered(
                lambda h: h.effective_date <= today
            ).sorted('effective_date', reverse=True)[:1]
            if latest:
                total_price = latest.price_per_unit * (tmpl.re_size or 1.0)
                if tmpl.list_price != total_price:
                    tmpl.list_price = total_price

    # ── Company earning (Company tab) ─────────────────────────────
    company_earn_per_unit = fields.Monetary(
        'Company Earning / Unit',
        currency_field='currency_id',
        help='Amount the company earns per unit (e.g. per Katha) when this '
             'product is sold. Used to log company earnings on each sale.',
    )
    company_total_earn = fields.Monetary(
        'Total Earning (per full unit)',
        currency_field='currency_id',
        compute='_compute_company_total_earn',
        store=True,
        help='Company Earning / Unit × Size.',
    )
    company_earning_ids = fields.One2many(
        'installment.company.earning', 'product_tmpl_id',
        string='Company Earnings',
    )
    company_earning_count = fields.Integer(
        compute='_compute_company_earning_stats',
    )
    realized_company_earning = fields.Monetary(
        'Realized Company Earning',
        currency_field='currency_id',
        compute='_compute_company_earning_stats',
        help='Sum of all logged company earnings for this product.',
    )

    @api.depends('company_earn_per_unit', 're_size')
    def _compute_company_total_earn(self):
        for rec in self:
            rec.company_total_earn = (rec.company_earn_per_unit or 0.0) * (rec.re_size or 0.0)

    def _compute_company_earning_stats(self):
        for rec in self:
            rec.company_earning_count = len(rec.company_earning_ids)
            rec.realized_company_earning = sum(rec.company_earning_ids.mapped('total_earn'))

    def action_view_company_earnings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Company Earnings — %s') % (self.name or ''),
            'res_model': 'installment.company.earning',
            'view_mode': 'list,form',
            'domain': [('product_tmpl_id', '=', self.id)],
            'context': {'default_product_tmpl_id': self.id},
        }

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
        for tmpl in self:
            tmpl._validate_split_percents(
                tmpl.split_company_percent,
                tmpl.split_agency_percent,
                tmpl.split_commission_percent,
                _('product %s') % tmpl.display_name,
                incharge=tmpl.incharge_percent if tmpl.incharge_type == 'percent' else 0.0,
                special_bonus=tmpl.split_special_bonus_percent,
                administration=tmpl.split_administration_percent,
            )

    @api.constrains('incharge_type', 'incharge_percent', 'renewal_incharge_percent', 'incharge_base_price')
    def _check_incharge_config(self):
        for tmpl in self:
            if tmpl.incharge_percent < 0 or tmpl.incharge_percent > 100:
                raise ValidationError(_('In-charge %% on product %s must be between 0 and 100.') % tmpl.display_name)
            if tmpl.renewal_incharge_percent < 0 or tmpl.renewal_incharge_percent > 100:
                raise ValidationError(_('Renewal In-charge %% on product %s must be between 0 and 100.') % tmpl.display_name)
            if rate_compare(tmpl.env, tmpl.renewal_incharge_percent, tmpl.incharge_percent) > 0:
                raise ValidationError(_(
                    'Renewal In-charge %% on product %(product)s cannot exceed the Year-1 '
                    'In-charge %% (%(year1)s%%). The difference from Year 1 is retained by the company.'
                ) % {'product': tmpl.display_name, 'year1': tmpl.incharge_percent})
            if (tmpl.incharge_type == 'above_base' and tmpl.incharge_percent
                    and tmpl.incharge_base_price <= 0):
                raise ValidationError(_(
                    'Set a positive In-charge Base Price on product %s for the '
                    '"Above Base Price" in-charge method.') % tmpl.display_name)

    @api.depends('split_commission_percent', 'real_estate_project_id')
    def _compute_designation_commission_status(self):
        """Non-blocking informational status shown on the product form: how
        the designation rules currently compare to the auto-computed
        Commission %. DISPLAY ONLY, always — nothing on either the product,
        project, or the designation rule side blocks saving on this mismatch
        (v19.0.2.1.28: the previous hard balance constraint was removed;
        owner's explicit instruction: "don't block them, just soft warning")."""
        Rule = self.env['designation.commission.rule'].sudo()
        for tmpl in self:
            if not tmpl.real_estate_project_id:
                tmpl.designation_commission_total = 0.0
                tmpl.designation_commission_universal_total = Rule._invest_percent_total_global()
                tmpl.designation_commission_status = False
                continue
            total = Rule._invest_percent_total_for_project(tmpl.real_estate_project_id)
            universal_total = Rule._invest_percent_total_global()
            tmpl.designation_commission_total = total
            tmpl.designation_commission_universal_total = universal_total
            diff = rate_round(tmpl.env, (tmpl.split_commission_percent or 0.0) - total)
            comparison = rate_compare(tmpl.env, diff, 0.0)
            universal_note = _(' (universal/global rules alone total %s%%.)') % universal_total \
                if rate_compare(tmpl.env, universal_total, total) != 0 else ''
            if comparison == 0:
                tmpl.designation_commission_status = _(
                    'Designation Commission Rules total %(total)s%%, matching '
                    'Commission %% exactly.%(universal)s') % {'total': total, 'universal': universal_note}
            elif comparison > 0:
                tmpl.designation_commission_status = _(
                    'Designation Commission Rules total %(total)s%%, which is '
                    '%(diff)s%% BELOW Commission %% (%(commission)s%%). Add %(diff)s%% '
                    'more across the rules for this project, or lower Commission %%.%(universal)s'
                ) % {'total': total, 'diff': diff, 'commission': tmpl.split_commission_percent,
                     'universal': universal_note}
            else:
                tmpl.designation_commission_status = _(
                    'Designation Commission Rules total %(total)s%%, which is '
                    '%(diff)s%% ABOVE Commission %% (%(commission)s%%). Lower the rules '
                    'by %(diff)s%%, or raise Company/Agency/Administration Cost/In-charge/SB to reduce '
                    'Commission %% further.%(universal)s'
                ) % {'total': total, 'diff': -diff, 'commission': tmpl.split_commission_percent,
                     'universal': universal_note}

    @api.depends('split_special_bonus_percent', 'real_estate_project_id')
    def _compute_sb_designation_status(self):
        """Non-blocking informational status: sum of every designation's
        Special Bonus rate (designation.sb.rule) vs the flat Special Bonus %
        ceiling. Mirrors _compute_designation_commission_status exactly —
        display-only, never blocks saving."""
        Rule = self.env['designation.sb.rule'].sudo()
        for tmpl in self:
            if not tmpl.real_estate_project_id:
                tmpl.sb_designation_total = 0.0
                tmpl.sb_designation_status = False
                continue
            total = Rule._sb_percent_total_for_project(tmpl.real_estate_project_id)
            tmpl.sb_designation_total = total
            diff = rate_round(tmpl.env, (tmpl.split_special_bonus_percent or 0.0) - total)
            comparison = rate_compare(tmpl.env, diff, 0.0)
            if comparison == 0:
                tmpl.sb_designation_status = _(
                    'Special Bonus Rules total %(total)s%%, matching '
                    'Special Bonus %% exactly.') % {'total': total}
            elif comparison > 0:
                tmpl.sb_designation_status = _(
                    'Special Bonus Rules total %(total)s%%, which is '
                    '%(diff)s%% BELOW Special Bonus %% (%(sb)s%%). Add %(diff)s%% '
                    'more across the rules for this project, or lower Special Bonus %%.'
                ) % {'total': total, 'diff': diff, 'sb': tmpl.split_special_bonus_percent}
            else:
                tmpl.sb_designation_status = _(
                    'Special Bonus Rules total %(total)s%%, which is '
                    '%(diff)s%% ABOVE Special Bonus %% (%(sb)s%%). Lower the rules '
                    'by %(diff)s%%, or raise Special Bonus %% to match.'
                ) % {'total': total, 'diff': -diff, 'sb': tmpl.split_special_bonus_percent}

    @api.depends('split_company_percent', 'split_agency_percent', 'split_administration_percent',
                 'incharge_percent', 'incharge_type', 'split_special_bonus_percent')
    def _compute_split_commission_percent(self):
        """Commission % is the remainder of the 100% split — computed (not just
        onchange-suggested) so the admin sets Company / Agency / Administration /
        In-charge / Special Bonus and the total always makes 100:
        Commission = 100 - Company - Agency - Administration Cost - In-charge - SB.

        A REAL stored compute field (not a plain field + onchange): the ORM
        recomputes it on every write/create regardless of how the record is
        edited (form, `write()` from a script/migration, XML-RPC, import) —
        an onchange-only value can look right in the form but silently fail to
        persist, which is exactly the bug this replaces (readonly field values
        set only by onchange are not reliably included in the save payload).
        (Then the designation commission rates must add up to this Commission %.)
        """
        for tmpl in self:
            if not (tmpl.split_company_percent or tmpl.split_agency_percent):
                tmpl.split_commission_percent = 0.0
                continue
            inch = tmpl.incharge_percent if tmpl.incharge_type == 'percent' else 0.0
            remainder = 100.0 - (tmpl.split_company_percent or 0.0) \
                - (tmpl.split_agency_percent or 0.0) - (tmpl.split_administration_percent or 0.0) \
                - (inch or 0.0) - (tmpl.split_special_bonus_percent or 0.0)
            tmpl.split_commission_percent = max(0.0, rate_round(tmpl.env, remainder))

    @api.model
    def _validate_split_percents(self, company, agency, commission, owner_label,
                                 incharge=0.0, special_bonus=0.0, administration=0.0):
        """Shared validator: if any split percent is set, all buckets must be
        non-negative and total exactly 100:
        Company + Agency + Administration + Commission + In-charge + Special
        Bonus = 100.

        ``incharge`` only participates for the 'percent' in-charge method —
        the 'above_base' method is charged on the premium above base price and
        lives outside the 100% equation, so callers pass 0 for it.
        """
        values = [company or 0.0, agency or 0.0, commission or 0.0,
                  incharge or 0.0, special_bonus or 0.0, administration or 0.0]
        if not any(values[:3]):
            return
        if any(value < 0 for value in values):
            raise ValidationError(_('Amount split percentages cannot be negative on %s.') % owner_label)
        total = sum(values)
        if rate_compare(self.env, total, 100.0) != 0:
            raise ValidationError(_(
                'Company + Agency + Administration + Commission + In-charge + '
                'Special Bonus percentages must total 100%% on %(owner)s '
                '(currently %(total)s%%).'
            ) % {'owner': owner_label, 'total': total})

    @api.constrains('commission_deduction_percent')
    def _check_commission_deduction_percent(self):
        for tmpl in self:
            if not (0 <= tmpl.commission_deduction_percent <= 100):
                raise ValidationError(_('Agency Deduction %% on product %s must be between 0 and 100.') % tmpl.display_name)

    @api.constrains('administration_deduction_percent')
    def _check_administration_deduction_percent(self):
        for tmpl in self:
            if not (0 <= tmpl.administration_deduction_percent <= 100):
                raise ValidationError(_('Administration Deduction %% on product %s must be between 0 and 100.') % tmpl.display_name)

    def _compute_amount_split_count(self):
        for tmpl in self:
            tmpl.amount_split_count = len(tmpl.sudo().amount_split_ids)

    def action_view_amount_splits(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Amount Splits — %s') % (self.name or ''),
            'res_model': 'investment.amount.split',
            'view_mode': 'list,form',
            'domain': [('product_tmpl_id', '=', self.id)],
        }

    # Cost & margin — internal, hidden from junior staff
    re_cost_per_unit = fields.Monetary(
        'Cost Price / Unit',
        currency_field='currency_id',
        help='Internal company cost per size unit. Not shown to junior staff.',
    )
    re_total_selling_price = fields.Monetary(
        'Total Selling Price',
        currency_field='currency_id',
        compute='_compute_re_financials',
        store=True,
    )
    re_total_cost = fields.Monetary(
        'Total Cost',
        currency_field='currency_id',
        compute='_compute_re_financials',
        store=True,
    )
    re_margin_amount = fields.Monetary(
        'Margin Amount',
        currency_field='currency_id',
        compute='_compute_re_financials',
        store=True,
    )
    re_margin_percent = fields.Float(
        'Margin %',
        digits='Commission Rate',
        compute='_compute_re_financials',
        store=True,
    )

    @api.depends('re_size', 're_price_per_unit', 're_cost_per_unit')
    def _compute_re_financials(self):
        for rec in self:
            size = rec.re_size or 0.0
            sell = rec.re_price_per_unit or 0.0
            cost = rec.re_cost_per_unit or 0.0
            rec.re_total_selling_price = size * sell
            rec.re_total_cost = size * cost
            rec.re_margin_amount = rec.re_total_selling_price - rec.re_total_cost
            if rec.re_total_selling_price:
                rec.re_margin_percent = (rec.re_margin_amount / rec.re_total_selling_price) * 100
            else:
                rec.re_margin_percent = 0.0
    re_location = fields.Char('Location / Area')
    re_availability = fields.Selection([
        ('available', 'Available'),
        ('booked', 'Booked'),
        ('sold', 'Sold'),
        ('under_construction', 'Under Construction'),
    ], string='Availability', default='available')
    re_handover_date = fields.Date('Handover Date')
    re_ownership_type = fields.Selection([
        ('freehold', 'Freehold'),
        ('leasehold', 'Leasehold'),
    ], string='Ownership Type', default='freehold')
    re_facing = fields.Selection([
        ('north', 'North'), ('south', 'South'),
        ('east', 'East'), ('west', 'West'),
        ('north_east', 'North-East'), ('north_west', 'North-West'),
        ('south_east', 'South-East'), ('south_west', 'South-West'),
    ], string='Facing')
    re_road_width = fields.Float('Road Width', digits=(6, 1))
    re_road_width_uom_id = fields.Many2one(
        'uom.uom',
        string='Road Width Unit',
        default=lambda self: self.env.ref(
            'installment_management.uom_land_feet', raise_if_not_found=False),
    )

    # ── Residential fields ────────────────────────────────────────
    re_bedrooms = fields.Integer('Bedrooms')
    re_bathrooms = fields.Integer('Bathrooms')
    re_balcony = fields.Integer('Balconies')
    re_floor_number = fields.Integer('Floor Number')
    re_total_floors = fields.Integer('Total Floors in Building')
    re_unit_number = fields.Char('Unit / Flat Number')
    re_has_parking = fields.Boolean('Parking')
    re_has_lift = fields.Boolean('Lift / Elevator')
    re_has_generator = fields.Boolean('Generator')
    re_has_gas = fields.Boolean('Gas Line')

    # ── Plot / Land fields ────────────────────────────────────────
    re_plot_number = fields.Char('Plot / Survey Number')
    re_road_number = fields.Char(
        'Road Number',
        help='Road the plot sits on, e.g. "7/D". Distinct from Road Width. In the '
             'A2Z source this value lives in the item COLOUR column, so it must be '
             'mapped by value rather than by column name.')
    re_block_sector = fields.Char('Block / Sector')
    re_land_category = fields.Selection([
        ('residential', 'Residential'),
        ('commercial', 'Commercial'),
        ('agricultural', 'Agricultural'),
        ('industrial', 'Industrial'),
    ], string='Land Category')
    re_mouza = fields.Char('Mouza')
    re_khatian_no = fields.Char('Khatian No')
    re_dag_no = fields.Char('Dag No')
    re_is_rajuk_approved = fields.Boolean('RAJUK / Authority Approved')
    re_is_mutation_done = fields.Boolean('Mutation Done')
    re_is_deed_done = fields.Boolean('Deed / Registration Done')

    # ── Commercial / Space fields ─────────────────────────────────
    re_ceiling_height = fields.Float('Ceiling Height (Feet)', digits=(5, 1))
    re_front_width = fields.Float('Front Width (Feet)', digits=(5, 1))
    re_service_charge = fields.Monetary('Monthly Service Charge', currency_field='currency_id')
    re_has_truck_access = fields.Boolean('Truck / Loading Access')

    # ── Community / Facility fields ───────────────────────────────
    re_has_mosque = fields.Boolean('Mosque')
    re_has_school = fields.Boolean('School')
    re_has_park = fields.Boolean('Park / Garden')
    re_has_club = fields.Boolean('Club House')
    re_has_pool = fields.Boolean('Swimming Pool')
    re_has_security = fields.Boolean('24h Security / CCTV')
    re_maintenance_fee = fields.Monetary('Monthly Maintenance Fee', currency_field='currency_id')

    # ── Legal Due Diligence ───────────────────────────────────────
    re_deed_type = fields.Selection([
        ('sale', 'Sale Deed (কবলা দলিল)'),
        ('gift', 'Gift Deed (দানপত্র)'),
        ('inheritance', 'Inheritance / Warishan'),
        ('exchange', 'Exchange Deed'),
        ('partition', 'Partition Deed'),
    ], string='Deed Type')
    re_chain_years = fields.Integer(
        'Chain of Ownership (Years)',
        help='Number of years of verified ownership chain. 25+ years recommended.',
    )
    re_cs_verified = fields.Boolean('CS Khatian Verified')
    re_sa_verified = fields.Boolean('SA Khatian Verified')
    re_rs_verified = fields.Boolean('RS Khatian Verified')
    re_bs_verified = fields.Boolean('BS / City Jarip Verified')
    re_land_tax_paid_date = fields.Date('Land Tax Paid Up To')
    re_has_non_encumbrance = fields.Boolean('Non-Encumbrance Certificate Obtained')
    re_has_litigation = fields.Boolean('Under Court Litigation')
    re_has_injunction = fields.Boolean('Injunction Order Exists')
    re_is_mortgaged = fields.Boolean('Property Mortgaged')
    re_mortgage_bank = fields.Char('Mortgage Bank / Institution')
    re_bank_noc = fields.Boolean('Bank NOC Obtained')

    # ── Seller Verification ───────────────────────────────────────
    re_seller_nid_verified = fields.Boolean('Seller NID Verified')
    re_is_multiple_owners = fields.Boolean('Multiple Owners')
    re_all_owners_consented = fields.Boolean('All Owners Consented')
    re_has_warishan_cert = fields.Boolean('Warishan Certificate Available')
    re_has_poa = fields.Boolean('Power of Attorney (POA) Exists')
    re_poa_registered = fields.Boolean('POA Registered')
    re_poa_valid_until = fields.Date('POA Valid Until')

    # ── Special Land Status ───────────────────────────────────────
    re_is_khas_land = fields.Boolean('Khas Land (Govt.)')
    re_is_waqf = fields.Boolean('Waqf Property')
    re_is_lease_rajuk = fields.Boolean('RAJUK / CDA Lease Property')
    re_is_shikosthi = fields.Boolean('Shikosthi Jorip (River Eroded)')
    re_near_zone = fields.Selection([
        ('none', 'None'),
        ('water_body', 'Near Water Body'),
        ('railway', 'Near Railway'),
        ('highway', 'Near Highway'),
    ], string='Near Special Zone', default='none')

    # ── Survey & Registration ─────────────────────────────────────
    re_physical_survey_done = fields.Boolean('Physical Survey Done')
    re_surveyor_name = fields.Char('Licensed Surveyor / Amin')
    re_deed_reg_no = fields.Char('Deed Registration Number')
    re_deed_reg_date = fields.Date('Deed Registration Date')
    re_sub_registry = fields.Char('Sub-Registry Office')
    re_bs_recorded = fields.Boolean('Recorded in BS / City Jarip Survey')

    # ── Utilities & Risk ─────────────────────────────────────────
    re_has_electricity = fields.Boolean('Electricity Connection')
    re_has_water_supply = fields.Boolean('Water Supply')
    re_has_internet = fields.Boolean('Internet / Broadband')
    re_flood_risk = fields.Selection([
        ('none', 'None'),
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ], string='Flood Risk', default='none')
    re_waterlogging_risk = fields.Selection([
        ('none', 'None'),
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ], string='Waterlogging Risk', default='none')

    # ── Building / Developer (Apartment & Flat) ───────────────────
    re_building_plan_approved = fields.Boolean('Building Plan Approved (RAJUK / City Corp)')
    re_building_plan_no = fields.Char('Building Plan Approval Number')
    re_developer_name = fields.Char('Developer / Builder Name')
    re_construction_quality = fields.Selection([
        ('standard', 'Standard'),
        ('premium', 'Premium'),
        ('luxury', 'Luxury'),
    ], string='Construction Quality')
