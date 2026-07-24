# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class DesignationCommissionLine(models.Model):
    """Dynamic commission rate per (designation rule × payment type).

    Each line says: "For this designation rule, when payment type X is
    invoiced, the employee earns Y% (or a flat ৳Z)."

    Fully dynamic, user-configurable: admins can add new payment types and
    designation rules pick them up automatically.

    NEW: Lines now support a category (Sale / Investment), an optional product
    link, and royalty-specific configuration fields that were previously on
    the product template.
    """

    _name = 'designation.commission.line'
    _description = 'Designation Commission Line'
    _order = 'sequence, id'

    rule_id = fields.Many2one(
        'designation.commission.rule',
        string='Commission Rule',
        required=True,
        ondelete='cascade',
        index=True,
    )

    # ── Step 1: Scope ─────────────────────────────────────────────
    scope_type = fields.Selection([
        ('all', 'All Products'),
        ('project', 'Project'),
        ('product_category', 'Product Category'),
        ('product', 'Specific Product'),
    ], string='Scope', required=True, default='all',
        help='All: applies globally to every product.\n'
             'Project: applies only when the sale belongs to the chosen project.\n'
             'Product Category: applies to products in the chosen category.\n'
             'Product: applies to one specific product.')

    line_project_id = fields.Many2one(
        'project.project',
        string='Project',
        domain="[('is_real_estate', '=', True)]",
        help='Scope this line to a specific real-estate project (visible when Scope = Project).',
    )
    product_categ_id = fields.Many2one(
        'product.category',
        string='Product Category',
        help='Scope this line to products in this internal category (visible when Scope = Product Category).',
    )

    # ── Step 2: Product ──────────────────────────────────────────
    product_id = fields.Many2one(
        'product.template',
        string='Product',
        help='Specific product this line applies to (visible when Scope = Specific Product).',
    )

    # ── Step 3: Payment Type ─────────────────────────────────────
    payment_type_id = fields.Many2one(
        'installment.payment.type',
        string='Payment Type',
        required=True,
        help='Which payment type triggers this commission line.',
    )

    # ── Step 4: Rate ─────────────────────────────────────────────
    rate_type = fields.Selection([
        ('percent', 'Percentage (%)'),
        ('flat', 'Flat Amount (৳)'),
    ], string='Rate Type', required=True, default='percent',
        help='Percent: commission = base_amount × rate / 100.\n'
             'Flat: commission = fixed flat_amount regardless of base.')

    rate = fields.Float(
        string='First Year Rate (%)',
        digits='Commission Rate',
        help='Commission percentage for the triggering payment. For Investment Sale, '
             'this rate applies only to Year 1.',
    )
    flat_amount = fields.Monetary(
        string='First Year Flat Amount',
        currency_field='currency_id',
        help='Fixed commission amount. For Investment Sale, this amount applies only to Year 1.',
    )
    next_rate = fields.Float(
        string='Next Year Rate (%)',
        digits='Commission Rate',
        help='Investment Sale only: commission percentage repeated from Year 2 through '
             'the final year of the investment or royalty tenure. This value is frozen '
             'when the investment is confirmed.',
    )
    next_flat_amount = fields.Monetary(
        string='Next Year Flat Amount',
        currency_field='currency_id',
        help='Investment Sale only: fixed commission amount repeated from Year 2 through maturity.',
    )
    sequence = fields.Integer(default=10)

    # ── Royalty-specific fields (visible when payment_type code = ROYALTY) ──
    is_royalty = fields.Boolean(
        compute='_compute_is_royalty',
        store=True,
        help='Technical: True when the payment type is ROYALTY.',
    )
    royalty_frequency = fields.Selection([
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('yearly', 'Yearly'),
        ('profit_window', 'Profit Window (months 12–16 each year)'),
    ], string='Royalty Frequency', default='yearly',
        help='How often royalty is distributed to the investor.')

    royalty_duration_years = fields.Integer(
        string='Royalty Duration (Years)',
        default=3,
        help='Number of years royalty is paid for this investment product.',
    )

    # ── Related / helper fields ──────────────────────────────────
    designation_level_id = fields.Many2one(
        related='rule_id.designation_level_id',
        store=True,
        readonly=True,
        string='Designation',
    )
    project_id = fields.Many2one(
        related='rule_id.project_id',
        string='Rule Project',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='rule_id.currency_id',
    )
    company_id = fields.Many2one(
        related='rule_id.company_id',
    )

    # ── Investment renewal fields ───────────────────────────────
    # ``rate`` / ``flat_amount`` are Year 1. ``next_rate`` /
    # ``next_flat_amount`` are the single frozen renewal structure repeated
    # from Year 2 through maturity. ``year_rate_ids`` is retained only for
    # backward-compatible migration of databases created by older builds.
    is_invest_sale = fields.Boolean(
        compute='_compute_is_invest_sale',
        store=True,
        help='Technical: True when the payment type is INVEST (Investment Sale).',
    )
    is_invest_trail = fields.Boolean(
        compute='_compute_is_invest_trail',
        store=True,
        help='Technical legacy flag for the hidden INVEST_TRAIL payment type.',
    )
    year_rate_ids = fields.One2many(
        'designation.commission.year.rate',
        'line_id',
        string='Legacy Yearly Renewal Rates',
        help='Legacy data from versions that allowed a different rate for every year. '
             'New contracts use the single Rate / Flat Amount configured on this line '
             'from Year 2 onward. This field is intentionally hidden from the current UI.',
    )

    @api.depends('payment_type_id', 'payment_type_id.code')
    def _compute_is_royalty(self):
        for line in self:
            line.is_royalty = (
                line.payment_type_id
                and line.payment_type_id.code == 'ROYALTY'
            )

    @api.depends('payment_type_id', 'payment_type_id.code')
    def _compute_is_invest_sale(self):
        for line in self:
            line.is_invest_sale = (
                line.payment_type_id
                and line.payment_type_id.code == 'INVEST'
            )

    @api.depends('payment_type_id', 'payment_type_id.code')
    def _compute_is_invest_trail(self):
        for line in self:
            line.is_invest_trail = (
                line.payment_type_id
                and line.payment_type_id.code == 'INVEST_TRAIL'
            )

    def get_renewal_amount(self, base_amount):
        """Return the static commission repeated from Year 2 onward.

        New configuration stores First Year and Next Year values on the same
        Investment Sale (INVEST) line. The hidden legacy INVEST_TRAIL line is
        still understood so existing databases can upgrade without losing data.
        """
        self.ensure_one()
        if self.payment_type_id.code == 'INVEST':
            if self.rate_type == 'flat':
                return self.next_flat_amount or 0.0
            return (base_amount or 0.0) * (self.next_rate or 0.0) / 100.0
        return self.compute_amount(base_amount)

    def get_year_rate(self, year_number):
        """Backward-compatible alias for old callers.

        Renewal is now one static percentage from Year 2 until maturity, so
        ``year_number`` no longer changes the result. Flat renewal lines return
        0 here because callers needing flat support must use
        :meth:`get_renewal_amount`.
        """
        self.ensure_one()
        if self.rate_type != 'percent' or year_number < 2:
            return 0.0
        if self.payment_type_id.code == 'INVEST':
            return self.next_rate or 0.0
        return self.rate or 0.0

    @api.onchange('scope_type')
    def _onchange_scope_type(self):
        """Clear scope-specific fields when scope type changes."""
        self.line_project_id = False
        self.product_categ_id = False
        self.product_id = False

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Auto-detect scope and royalty settings from the selected product."""
        if not self.product_id:
            return

        product = self.product_id
        self.scope_type = 'product'

        # Auto-fill royalty fields from product defaults
        if product.royalty_frequency:
            self.royalty_frequency = product.royalty_frequency
        if product.royalty_duration_years:
            self.royalty_duration_years = product.royalty_duration_years

        # Auto-fill rate based on current payment type
        self._autofill_rate_from_product()

    @api.onchange('payment_type_id')
    def _onchange_payment_type_id(self):
        """Auto-fill rate from product when payment type is selected."""
        if self.product_id:
            self._autofill_rate_from_product()

    def _autofill_rate_from_product(self):
        """Fill rate from product royalty/referral % based on payment type code."""
        if not self.product_id or not self.payment_type_id:
            return
        code = self.payment_type_id.code or ''
        if code == 'ROYALTY' and self.product_id.royalty_percent:
            self.rate_type = 'percent'
            self.rate = self.product_id.royalty_percent
        elif code == 'REFERRAL' and self.product_id.referral_commission_percent:
            self.rate_type = 'percent'
            self.rate = self.product_id.referral_commission_percent

    @api.constrains('rate', 'flat_amount', 'next_rate', 'next_flat_amount')
    def _check_non_negative(self):
        for line in self:
            if (line.rate or 0.0) < 0:
                raise ValidationError(_('First Year commission rate cannot be negative.'))
            if (line.flat_amount or 0.0) < 0:
                raise ValidationError(_('First Year flat amount cannot be negative.'))
            if (line.next_rate or 0.0) < 0:
                raise ValidationError(_('Next Year commission rate cannot be negative.'))
            if (line.next_flat_amount or 0.0) < 0:
                raise ValidationError(_('Next Year flat amount cannot be negative.'))
            if not line.is_invest_sale and ((line.next_rate or 0.0) or (line.next_flat_amount or 0.0)):
                raise ValidationError(_(
                    'Next Year Rate/Amount can only be configured on Investment Sale lines.'
                ))

    @api.constrains('payment_type_id', 'rate', 'next_rate', 'rate_type', 'scope_type', 'line_project_id')
    def _check_invest_rate_keeps_balance(self):
        """Editing an Investment Sale (INVEST) line's rate/scope can change the
        designation-commission total a project or product relies on for its
        Commission % split — re-validate every project/product that depends
        on this rule and block the change if it would break the balance.
        """
        rules = self.filtered(lambda l: l.payment_type_id.code == 'INVEST').mapped('rule_id')
        rules._check_affected_projects_still_balanced()

    @api.constrains('royalty_duration_years')
    def _check_royalty_duration(self):
        for line in self:
            if line.is_royalty and line.royalty_duration_years <= 0:
                raise ValidationError(
                    _('Royalty duration must be greater than zero.')
                )

    def compute_amount(self, base_amount):
        """Return the commission amount for a given base payment amount."""
        self.ensure_one()
        if self.rate_type == 'flat':
            return self.flat_amount or 0.0
        return (base_amount or 0.0) * (self.rate or 0.0) / 100.0
