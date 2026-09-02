# -*- coding: utf-8 -*-

import base64
import logging
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from odoo.tools.misc import clean_context

from dateutil.relativedelta import relativedelta
from datetime import datetime

_logger = logging.getLogger(__name__)


class InstallmentPlan(models.Model):
    _name = 'installment.plan'
    _check_company_auto = True   # v19.0.2.1.94: refuse cross-company references
    _description = 'Installment Plan'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'
    _rec_name = 'name'

    _partner_state_idx = models.Index('(partner_id, state)')
    _employee_state_idx = models.Index('(employee_id, state)')

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        tracking=True
    )

    # Customer Information (Linked with Contact Module)
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
        tracking=True,
        domain=[('customer_rank', '>', 0)],
        check_company=True,
    )
    partner_email = fields.Char(
        related='partner_id.email',
        string='Email',
        readonly=False,
    )
    partner_phone = fields.Char(
        related='partner_id.phone',
        string='Phone',
        readonly=False,
    )
    partner_mobile = fields.Char(
        string='Mobile',
        compute='_compute_partner_mobile',
        inverse='_inverse_partner_mobile',
        readonly=False,
    )
    partner_street = fields.Char(
        related='partner_id.street',
        string='Address',
        readonly=False,
    )
    partner_address = fields.Char(
        string='Full Address',
        compute='_compute_partner_address',
        readonly=True,
    )

    # Employee & User (Employee can be selected, User is fixed)
    employee_id = fields.Many2one(
        'hr.employee',
        string='Sales Representative',
        tracking=True,
        help='Employee handling this installment plan',
        check_company=True,
    )
    referral_upline_ids = fields.Many2many(
        'hr.employee',
        compute='_compute_referral_upline',
        string='Referral Upline',
        help='The sales representative and their manager chain, nearest first. '
             'Computed live from the current org chart — not frozen, purely informational.',
    )
    referral_upline_display = fields.Char(
        string='Referral Upline',
        compute='_compute_referral_upline',
        help='Arrow-chain view of the sales representative and their upline managers.',
    )
    referrer_contact_search = fields.Char(
        string='Sales Rep (name / mobile / email / Agent ID)',
        compute='_compute_search_only_placeholder',
        search='_search_referrer_contact',
        store=False,
        help='Search-only field: matches the sales representative by name, '
             'mobile, work phone, email, or (if installed) Agent ID. The plain '
             '"Sales Representative" facet only matches by name — use this '
             'facet for contact search.',
    )
    customer_contact_search = fields.Char(
        string='Customer (name / mobile / email / referring Agent ID)',
        compute='_compute_search_only_placeholder',
        search='_search_customer_contact',
        store=False,
        help='Search-only field: matches the customer by name, phone, email, '
             'or via the mobile/Agent ID of the employee who referred them.',
    )

    def _compute_search_only_placeholder(self):
        for record in self:
            record.referrer_contact_search = False
            record.customer_contact_search = False

    @api.model
    def _search_referrer_contact(self, operator, value):
        if not value:
            return []
        employee_ids = [eid for eid, _dn in self.env['hr.employee'].name_search(
            name=value, operator=operator, limit=10000)]
        return [('employee_id', 'in', employee_ids)]

    @api.model
    def _search_customer_contact(self, operator, value):
        if not value:
            return []
        partner_ids = [pid for pid, _dn in self.env['res.partner'].name_search(
            name=value, operator=operator, limit=10000)]
        return [('partner_id', 'in', partner_ids)]

    @api.depends('employee_id', 'employee_id.parent_id')
    def _compute_referral_upline(self):
        for record in self:
            if not record.employee_id:
                record.referral_upline_ids = False
                record.referral_upline_display = False
                continue
            chain = record.employee_id.get_hierarchy_chain()
            employees = self.env['hr.employee'].browse([emp.id for emp, _level in chain])
            record.referral_upline_ids = employees
            record.referral_upline_display = ' → '.join(
                '%s (%s)' % (emp.name, emp.job_id.name) if emp.job_id else emp.name
                for emp in employees
            )

    user_id = fields.Many2one(
        'res.users',
        string='Plan Owner',
        default=lambda self: self.env.user,
        readonly=True,
        required=True,
        tracking=True,
        help='User who created this installment plan (Fixed)'
    )

    # Product Lines (From Inventory/Stock Module)
    product_line_ids = fields.One2many(
        'installment.plan.line',
        'plan_id',
        string='Products',
        required=True
    )

    # Installment Details
    total_amount = fields.Monetary(
        string='Total Amount',
        compute='_compute_total_amount',
        store=True,
        tracking=True,
        readonly=True
    )
    down_payment = fields.Monetary(
        string='Down Payment',
        tracking=True,
        default=0.0
    )
    # v19.0.2.2.3: how many installment ROWS the plan is short of.
    #
    # Counted in rows, deliberately not in money. My first attempt compared
    # `financed_amount` against the schedule total and reported an unscheduled
    # balance on 2,726 of 2,812 plans — because `financed_amount` equals
    # `total_amount` and does NOT subtract the down payment, so every plan's
    # booking and down payment looked unscheduled. On top of that the source's
    # own schedule totals only reconcile to total-minus-down on about 82% of
    # plans, so no money comparison here is trustworthy enough to drive a
    # button that writes hundreds of installments.
    #
    # Rows against `installment_months` is unambiguous. On this database it
    # isolates 74 plans: 3 with no schedule at all, 67 with fewer than five
    # rows against twelve months or more, and 4 otherwise short.
    missing_installment_count = fields.Integer(
        string='Missing Installments',
        compute='_compute_missing_installment_count',
        help='How many installment rows the plan is short of its own '
             'installment count. Zero on a normally confirmed plan.',
    )

    financed_amount = fields.Monetary(
        string='Financed Amount',
        compute='_compute_financed_amount',
        store=True,
        readonly=True,
        help='Amount to be paid in installments (Total - Down Payment - Other Payments)'
    )

    # Payment Structure (Booking, Down Payment, Construction Payments, etc.)
    payment_structure_ids = fields.One2many(
        'installment.payment.structure',
        'plan_id',
        string='Payment Structure',
        help='Define custom payment structure (Booking, Down Payment, Construction Payments, etc.)'
    )
    total_payment_structure = fields.Monetary(
        string='Total Payment Structure',
        compute='_compute_total_payment_structure',
        store=True,
        help='Total of all payment structure amounts'
    )
    use_payment_structure = fields.Boolean(
        string='Use Payment Structure',
        default=True,
        help='Enable to use custom payment structure instead of simple down payment'
    )

    # Duration Selection (3/6/12/24/36 + Custom)
    duration_type = fields.Selection(
        [
            ('3', '3 Months'),
            ('6', '6 Months'),
            ('12', '12 Months'),
            ('24', '24 Months'),
            ('36', '36 Months'),
            ('custom', 'Custom Duration')
        ],
        string='Installment Duration',
        required=True,
        default='12',
        tracking=True
    )
    custom_duration = fields.Integer(
        string='Custom Duration (Months)',
        help='Number of months for custom duration'
    )
    installment_months = fields.Integer(
        string='Total Months',
        compute='_compute_installment_months',
        store=True,
        readonly=True
    )

    # Interest Rate Configuration (Can be changed)
    interest_rate = fields.Float(
        string='Interest Rate (% per annum)',
        default=0.0,
        tracking=True,
        help='Annual interest rate percentage - Can be modified'
    )
    interest_type = fields.Selection(
        [
            ('flat', 'Flat Rate'),
            ('reducing', 'Reducing Balance (EMI)')
        ],
        string='Interest Type',
        default='reducing',
        required=True,
        tracking=True,
        help='Flat: Interest on original amount | Reducing: Interest on remaining balance'
    )

    # Calculated Fields
    monthly_installment = fields.Monetary(
        string='Monthly Installment',
        compute='_compute_monthly_installment',
        store=True,
        readonly=True,
        help='Amount to be paid each month'
    )
    total_interest = fields.Monetary(
        string='Total Interest',
        compute='_compute_total_interest',
        store=True,
        readonly=True
    )
    installments_total = fields.Monetary(
        string='Installments Total',
        compute='_compute_installments_total',
        store=True,
        readonly=True,
        help='Total amount paid through monthly installments (excluding down payment)'
    )
    total_with_interest = fields.Monetary(
        string='Grand Total Payable',
        compute='_compute_total_with_interest',
        store=True,
        readonly=True,
        help='Total amount customer pays (Down Payment + All Installments with Interest)'
    )

    # Billing Information (Changeable by user)
    billing_date = fields.Integer(
        string='Billing Day of Month',
        required=True,
        default=1,
        tracking=True,
        help='Day of the month when installment is due (1-28)'
    )
    first_installment_date = fields.Date(
        string='First Installment Date',
        compute='_compute_first_installment_date',
        store=True,
        readonly=True
    )

    # Terms and Conditions
    terms_conditions = fields.Html(
        string='Terms & Conditions',
        default=lambda self: self._default_terms(),
        help='Terms and conditions for this installment plan'
    )

    # Status
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('in_progress', 'In Progress'),
            ('completed', 'Completed'),
            ('cancelled', 'Cancelled')
        ],
        string='Status',
        default='draft',
        tracking=True,
        readonly=True,
        copy=False
    )

    # Linked Records
    sale_order_id = fields.Many2one(
        'sale.order',
        string='Sales Order',
        readonly=True,
        copy=False,
        tracking=True
    )
    payment_term_id = fields.Many2one(
        'account.payment.term',
        string='Payment Terms',
        readonly=True,
        copy=False,
        tracking=True,
        help='Odoo payment terms created from this installment plan'
    )
    installment_schedule_ids = fields.One2many(
        'installment.schedule',
        'plan_id',
        string='Installment Schedule',
        readonly=True
    )

    # Currency and Company
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True
    )
    project_id = fields.Many2one(
        'project.project',
        string='Project',
        index=True,
        tracking=True,
        domain="[('is_real_estate', '=', True)]",
        help='Real-estate / investment project this plan belongs to. Auto-filled '
             'from the first product line when a project-tagged product is added.',
        check_company=True,
    )

    # ── Selling Price History Link ────────────────────────────────
    selling_price_history_id = fields.Many2one(
        'product.selling.price.history',
        string='Price Used (at sale date)',
        readonly=True,
        help='The selling price history record active when this plan was created.',
    )

    # ── Resale / Transfer Fields ──────────────────────────────────
    original_plan_id = fields.Many2one(
        'installment.plan',
        string='Original Plan',
        readonly=True,
        index=True,
        help='If this is a resale, links back to the cancelled original plan.',
    )
    resale_plan_ids = fields.One2many(
        'installment.plan',
        'original_plan_id',
        string='Resale Plans',
        readonly=True,
    )
    is_resale = fields.Boolean(
        string='Is Resale',
        compute='_compute_is_resale',
        store=True,
    )
    cancellation_reason = fields.Text(string='Cancellation Reason')
    cancelled_date = fields.Datetime(string='Cancelled On', readonly=True)
    transfer_history_ids = fields.One2many(
        'installment.plan.transfer',
        'plan_id',
        string='Transfer History',
        readonly=True,
    )
    commission_structure_ids = fields.One2many(
        'installment.plan.commission.structure',
        'plan_id',
        string='Frozen Commission Structure',
        readonly=True,
        copy=False,
        help='Commission cascade frozen at the time of sale. Commissions for this '
             'plan are paid from these rates, regardless of later promotions.',
    )
    incharge_line_ids = fields.One2many(
        'installment.plan.incharge.line',
        'plan_id',
        string='In-charge Lines',
        help='Employees sharing the in-charge pool for this plan. Shares must total exactly 100%.',
    )
    incharge_rate = fields.Float(
        string='In-charge % (frozen)',
        digits='Commission Rate',
        readonly=True,
        copy=False,
        help='In-charge pool percent FROZEN at confirmation (paid as sold). For the '
             '"Above Base Price" method this is 0 unless the plan total exceeds the '
             'configured base price. Each payment generates in-charge commissions of '
             'this percent of the payment amount, split among the in-charge lines.',
    )
    incharge_commission_count = fields.Integer(compute='_compute_incharge_commission_count')

    # ── Special Bonus (SB) — entered per sale on the plan (NOT on product/
    #    project). Each payment carves an SB pool from the company residual and
    #    shares it among skipped same-designation uplines. ─────────────────
    sb_percent = fields.Float(
        string='Special Bonus %', digits='Commission Rate', copy=False,
        help='Special Bonus pool percent of each payment, entered at sale. '
             'Distributed among selected skipped same-designation uplines; any '
             'undistributed part stays with the company.',
    )
    sb_candidate_ids = fields.One2many(
        'installment.plan.sb.candidate', 'plan_id', string='SB Eligible Uplines',
        help='Upline employees skipped from normal commission (a nearer '
             'same-designation employee was paid). Frozen at confirmation.',
    )
    sb_line_ids = fields.One2many(
        'installment.plan.sb.line', 'plan_id', string='Special Bonus Recipients',
    )
    sb_eligible_preview_ids = fields.Many2many(
        'hr.employee', compute='_compute_sb_eligible_preview',
        string='SB Eligible (live)',
    )

    refund_pending_amount_old_customer = fields.Monetary(
        string='Refund Pending (Old Customer)',
        currency_field='currency_id',
        readonly=True,
        help='Amount to be refunded to the previous customer after a plan transfer.',
    )

    @api.depends('original_plan_id')
    def _compute_is_resale(self):
        for rec in self:
            rec.is_resale = bool(rec.original_plan_id)

    # ── RE Snapshot (copied from product at plan creation) ────────
    # These are plain (non-related) fields so edits here do NOT affect the product.
    plan_re_type = fields.Selection([
        ('apartment', 'Apartment'), ('flat', 'Flat'),
        ('ready_flat', 'Ready Flat'), ('under_construction_flat', 'Under Construction Flat'),
        ('duplex', 'Duplex House'), ('villa', 'Villa'), ('condominium', 'Condominium'),
        ('residential_plot', 'Residential Plot'), ('commercial_plot', 'Commercial Plot'),
        ('gated_community', 'Gated Community'), ('farmhouse_plot', 'Farmhouse Plot'),
        ('resort_plot', 'Resort Plot'), ('industrial_plot', 'Industrial Plot'),
        ('land', 'Land'), ('commercial_space', 'Commercial Space'),
        ('office_space', 'Office Space'), ('shop_space', 'Shop Space'),
        ('showroom_space', 'Showroom Space'), ('warehouse_space', 'Warehouse Space'),
        ('parking_space', 'Parking Space'),
    ], string='Property Type (Snapshot)')
    plan_re_size = fields.Float('Size (Snapshot)', digits=(10, 2))
    plan_re_size_unit_id = fields.Many2one('uom.uom', string='Size Unit (Snapshot)')
    plan_re_selling_price_per_unit = fields.Monetary(
        'Selling Price / Unit (at sale)', currency_field='currency_id')
    plan_re_total_price = fields.Monetary(
        'Total Property Price', currency_field='currency_id',
        compute='_compute_plan_re_total_price', store=True)
    plan_re_location = fields.Char('Location (Snapshot)')
    plan_re_unit_number = fields.Char('Unit / Flat No.')
    plan_re_floor_number = fields.Integer('Floor No.')
    plan_re_total_floors = fields.Integer('Total Floors')
    plan_re_bedrooms = fields.Integer('Bedrooms')
    plan_re_bathrooms = fields.Integer('Bathrooms')
    plan_re_balcony = fields.Integer('Balconies')
    plan_re_has_parking = fields.Boolean('Parking')
    plan_re_has_lift = fields.Boolean('Lift')
    plan_re_has_generator = fields.Boolean('Generator')
    plan_re_has_gas = fields.Boolean('Gas')
    plan_re_facing = fields.Selection([
        ('north', 'North'), ('south', 'South'), ('east', 'East'), ('west', 'West'),
        ('north_east', 'North-East'), ('north_west', 'North-West'),
        ('south_east', 'South-East'), ('south_west', 'South-West'),
    ], string='Facing')
    plan_re_road_width = fields.Float('Road Width', digits=(6, 1))
    plan_re_road_width_uom_id = fields.Many2one('uom.uom', string='Road Width Unit')
    plan_re_availability = fields.Selection([
        ('available', 'Available'), ('booked', 'Booked'),
        ('sold', 'Sold'), ('under_construction', 'Under Construction'),
    ], string='Availability (Snapshot)')
    plan_re_handover_date = fields.Date('Handover Date (Snapshot)')
    plan_re_ownership_type = fields.Selection([
        ('freehold', 'Freehold'), ('leasehold', 'Leasehold'),
    ], string='Ownership Type')
    # Plot fields
    plan_re_plot_number = fields.Char('Plot / Survey No.')
    plan_re_block_sector = fields.Char('Block / Sector')
    plan_re_mouza = fields.Char('Mouza')
    plan_re_khatian_no = fields.Char('Khatian No')
    plan_re_dag_no = fields.Char('Dag No')
    plan_re_land_category = fields.Selection([
        ('residential', 'Residential'), ('commercial', 'Commercial'),
        ('agricultural', 'Agricultural'), ('industrial', 'Industrial'),
    ], string='Land Category')
    plan_re_is_rajuk_approved = fields.Boolean('RAJUK Approved')
    plan_re_is_mutation_done = fields.Boolean('Mutation Done')
    plan_re_is_deed_done = fields.Boolean('Deed Done')
    # Legal
    plan_re_khatian_no_legal = fields.Char('Khatian No (Legal)')
    plan_re_deed_reg_no = fields.Char('Deed Reg. No')
    plan_re_deed_reg_date = fields.Date('Deed Reg. Date')
    plan_re_deed_type = fields.Selection([
        ('sale', 'Sale Deed'), ('gift', 'Gift Deed'),
        ('inheritance', 'Inheritance'), ('exchange', 'Exchange'), ('partition', 'Partition'),
    ], string='Deed Type')
    # Developer / Building
    plan_re_developer_name = fields.Char('Developer')
    plan_re_building_plan_approved = fields.Boolean('Building Plan Approved')
    plan_re_building_plan_no = fields.Char('Building Plan No.')
    plan_re_construction_quality = fields.Selection([
        ('standard', 'Standard'), ('premium', 'Premium'), ('luxury', 'Luxury'),
    ], string='Construction Quality')
    # Notes
    plan_re_custom_notes = fields.Text(
        'Customer-Specific Notes',
        help='Agreements specific to this customer (e.g. free tiles, extra parking). '
             'Does NOT affect the master product.',
    )

    # ── Total Area Conversions (computed from plan_re_size) ───────
    total_re_size_sqft = fields.Float('Total (Sq Ft)', digits=(12, 2),
        compute='_compute_total_re_area', store=True)
    total_re_size_katha = fields.Float('Total (Katha)', digits=(10, 4),
        compute='_compute_total_re_area', store=True)
    total_re_size_decimal = fields.Float('Total (Decimal)', digits=(10, 4),
        compute='_compute_total_re_area', store=True)
    total_re_size_bigha = fields.Float('Total (Bigha)', digits=(10, 6),
        compute='_compute_total_re_area', store=True)
    total_re_size_acre = fields.Float('Total (Acre)', digits=(10, 6),
        compute='_compute_total_re_area', store=True)
    total_re_size_sqmeter = fields.Float('Total (Sq Meter)', digits=(12, 2),
        compute='_compute_total_re_area', store=True)

    @api.depends('plan_re_size', 'plan_re_selling_price_per_unit')
    def _compute_plan_re_total_price(self):
        for rec in self:
            rec.plan_re_total_price = (rec.plan_re_size or 0.0) * (rec.plan_re_selling_price_per_unit or 0.0)

    def _re_specs_vals_from_product(self, product_tmpl):
        """Return a dict of plan_re_* values from product_tmpl. Safe to use in onchange (no write)."""
        if not product_tmpl:
            return {}
        history = self.env['product.selling.price.history'].search([
            ('product_tmpl_id', '=', product_tmpl.id),
            ('effective_date', '<=', fields.Date.today()),
        ], order='effective_date desc', limit=1)
        vals = {
            'plan_re_type': product_tmpl.real_estate_type or False,
            'plan_re_size': product_tmpl.re_size,
            'plan_re_size_unit_id': product_tmpl.re_size_unit_id.id or False,
            'plan_re_selling_price_per_unit': product_tmpl.re_price_per_unit,
            'plan_re_location': product_tmpl.re_location or '',
            'plan_re_unit_number': product_tmpl.re_unit_number or '',
            'plan_re_floor_number': product_tmpl.re_floor_number,
            'plan_re_total_floors': product_tmpl.re_total_floors,
            'plan_re_bedrooms': product_tmpl.re_bedrooms,
            'plan_re_bathrooms': product_tmpl.re_bathrooms,
            'plan_re_balcony': product_tmpl.re_balcony,
            'plan_re_has_parking': product_tmpl.re_has_parking,
            'plan_re_has_lift': product_tmpl.re_has_lift,
            'plan_re_has_generator': product_tmpl.re_has_generator,
            'plan_re_has_gas': product_tmpl.re_has_gas,
            'plan_re_facing': product_tmpl.re_facing or False,
            'plan_re_road_width': product_tmpl.re_road_width,
            'plan_re_road_width_uom_id': product_tmpl.re_road_width_uom_id.id or False,
            'plan_re_availability': product_tmpl.re_availability or False,
            'plan_re_handover_date': product_tmpl.re_handover_date or False,
            'plan_re_ownership_type': product_tmpl.re_ownership_type or False,
            'plan_re_plot_number': product_tmpl.re_plot_number or '',
            'plan_re_block_sector': product_tmpl.re_block_sector or '',
            'plan_re_mouza': product_tmpl.re_mouza or '',
            'plan_re_khatian_no': product_tmpl.re_khatian_no or '',
            'plan_re_dag_no': product_tmpl.re_dag_no or '',
            'plan_re_land_category': product_tmpl.re_land_category or False,
            'plan_re_is_rajuk_approved': product_tmpl.re_is_rajuk_approved,
            'plan_re_is_mutation_done': product_tmpl.re_is_mutation_done,
            'plan_re_is_deed_done': product_tmpl.re_is_deed_done,
            'plan_re_deed_type': product_tmpl.re_deed_type or False,
            'plan_re_deed_reg_no': product_tmpl.re_deed_reg_no or '',
            'plan_re_deed_reg_date': product_tmpl.re_deed_reg_date or False,
            'plan_re_developer_name': product_tmpl.re_developer_name or '',
            'plan_re_building_plan_approved': product_tmpl.re_building_plan_approved,
            'plan_re_building_plan_no': product_tmpl.re_building_plan_no or '',
            'plan_re_construction_quality': product_tmpl.re_construction_quality or False,
        }
        if history:
            vals['selling_price_history_id'] = history.id
        return vals

    def _copy_re_specs_from_product(self, product_tmpl):
        """Write RE spec snapshot from product.template into this plan.
        Use only when the record already exists in DB (e.g. resale wizard, post-create).
        For onchange use _re_specs_vals_from_product() instead.
        """
        vals = self._re_specs_vals_from_product(product_tmpl)
        if vals:
            self.write(vals)

    @api.onchange('product_line_ids')
    def _onchange_product_lines_set_project(self):
        """Auto-fill project from the first product that has a real_estate_project_id."""
        for plan in self:
            if plan.project_id:
                continue
            for line in plan.product_line_ids:
                product = line.product_id
                if not product:
                    continue
                project = (
                    getattr(product, 'real_estate_project_id', False)
                    or getattr(product.product_tmpl_id, 'real_estate_project_id', False)
                )
                if project:
                    plan.project_id = project
                    break

    def _get_plan_config_sb_percent(self):
        """Default Special Bonus % for this plan: the project's value overrides
        the product's (0 if neither is set)."""
        self.ensure_one()
        if self.project_id and self.project_id.split_special_bonus_percent:
            return self.project_id.split_special_bonus_percent
        tmpl = self.product_line_ids[:1].product_id.product_tmpl_id
        if tmpl and tmpl.split_special_bonus_percent:
            return tmpl.split_special_bonus_percent
        return 0.0

    @api.onchange('project_id', 'product_line_ids')
    def _onchange_prefill_sb_percent(self):
        """Pre-fill the plan's Special Bonus % from the project/product default.
        Editable per plan."""
        for plan in self:
            if not plan.sb_percent:
                default_sb = plan._get_plan_config_sb_percent()
                if default_sb:
                    plan.sb_percent = default_sb

    # Counts
    schedule_count = fields.Integer(
        string='Schedule Count',
        compute='_compute_schedule_count'
    )
    paid_installments = fields.Integer(
        string='Paid Installments',
        compute='_compute_paid_installments'
    )
    pending_installments = fields.Integer(
        string='Pending Installments',
        compute='_compute_pending_installments'
    )
    invoice_count = fields.Integer(
        string='Invoice Count',
        compute='_compute_invoice_count'
    )
    down_payment_invoice_id = fields.Many2one(
        'account.move',
        string='Down Payment Invoice',
        compute='_compute_down_payment_invoice',
        store=True,
        readonly=True,
        help='Down payment invoice linked to this plan'
    )
    installment_invoice_count = fields.Integer(
        string='Installment Invoice Count',
        compute='_compute_installment_invoice_count',
        help='Number of installment invoices (excluding down payment)'
    )
    payment_structure_count = fields.Integer(
        string='Upfront Payments Count',
        compute='_compute_payment_structure_count',
        help='Number of upfront payment lines (booking money, down payment, etc.)'
    )
    commission_count = fields.Integer(
        string='Commission Count',
        compute='_compute_commission_count',
        help='Number of commission records generated for this installment plan'
    )

    # NOTE: Document folder integration (documents_folder_id, document_count) and
    # digital signature integration (sign_request_id, sign_template_id, is_signed,
    # signed_document_id) are added by the optional bridge module
    # `installment_management_enterprise` when Odoo Documents and Sign are installed.

    # Customer Document Uploads
    customer_nid = fields.Binary(
        string='Customer NID',
        attachment=True,
        help='Upload customer National ID card'
    )
    customer_nid_filename = fields.Char(string='NID Filename')

    customer_photo = fields.Binary(
        string='Customer Photo',
        attachment=True,
        help='Upload customer photograph'
    )
    customer_photo_filename = fields.Char(string='Photo Filename')

    nominee_nid = fields.Binary(
        string='Nominee NID',
        attachment=True,
        help='Upload nominee National ID card'
    )
    nominee_nid_filename = fields.Char(string='Nominee NID Filename')

    nominee_photo = fields.Binary(
        string='Nominee Photo',
        attachment=True,
        help='Upload nominee photograph'
    )
    nominee_photo_filename = fields.Char(string='Nominee Photo Filename')

    proof_of_income = fields.Binary(
        string='Proof of Income',
        attachment=True,
        help='Upload income proof document'
    )
    proof_of_income_filename = fields.Char(string='Income Proof Filename')

    bank_statement = fields.Binary(
        string='Bank Statement',
        attachment=True,
        help='Upload bank statement'
    )
    bank_statement_filename = fields.Char(string='Bank Statement Filename')

    etin_document = fields.Binary(
        string='ETIN Certificate',
        attachment=True,
        help='Upload ETIN (Tax ID) certificate'
    )
    etin_document_filename = fields.Char(string='ETIN Filename')

    buyer_agreement = fields.Binary(
        string='Buyer-Developer Agreement',
        attachment=True,
        help='Upload signed buyer-developer agreement'
    )
    buyer_agreement_filename = fields.Char(string='Agreement Filename')

    # ==================== COMPUTE METHODS ====================

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('installment.plan') or _('New')
        records = super(InstallmentPlan, self).create(vals_list)
        # Document folder auto-creation is wired up in the
        # `installment_management_enterprise` bridge when Documents is installed.
        return records

    @api.depends('partner_id')
    def _compute_partner_mobile(self):
        mobile_field = 'mobile' in self.env['res.partner']._fields
        for record in self:
            if record.partner_id and mobile_field:
                record.partner_mobile = record.partner_id.mobile or ''
            else:
                record.partner_mobile = ''

    def _inverse_partner_mobile(self):
        mobile_field = 'mobile' in self.env['res.partner']._fields
        for record in self:
            if record.partner_id and mobile_field and record.partner_mobile:
                record.partner_id.mobile = record.partner_mobile

    @api.depends('partner_id')
    def _compute_partner_address(self):
        for record in self:
            if record.partner_id:
                address_parts = []
                if record.partner_id.street:
                    address_parts.append(record.partner_id.street)
                if record.partner_id.street2:
                    address_parts.append(record.partner_id.street2)
                if record.partner_id.city:
                    address_parts.append(record.partner_id.city)
                if record.partner_id.state_id:
                    address_parts.append(record.partner_id.state_id.name)
                if record.partner_id.zip:
                    address_parts.append(record.partner_id.zip)
                if record.partner_id.country_id:
                    address_parts.append(record.partner_id.country_id.name)
                record.partner_address = ', '.join(filter(None, address_parts))
            else:
                record.partner_address = ''

    @api.depends('product_line_ids.price_subtotal')
    def _compute_total_amount(self):
        for record in self:
            record.total_amount = sum(record.product_line_ids.mapped('price_subtotal'))

    @api.depends('plan_re_size', 'plan_re_size_unit_id')
    def _compute_total_re_area(self):
        SqFt = self.env['uom.uom'].search([('name', '=', 'Sq Ft')], limit=1)
        Katha = self.env['uom.uom'].search([('name', '=', 'Katha')], limit=1)
        Decimal = self.env['uom.uom'].search([('name', '=', 'Decimal')], limit=1)
        Bigha = self.env['uom.uom'].search([('name', '=', 'Bigha')], limit=1)
        Acre = self.env['uom.uom'].search([('name', '=', 'Acre')], limit=1)
        SqMeter = self.env['uom.uom'].search([('name', '=', 'Sq Meter')], limit=1)
        for rec in self:
            size = rec.plan_re_size or 0.0
            uom = rec.plan_re_size_unit_id
            rec.total_re_size_sqft = uom._compute_quantity(size, SqFt) if uom and SqFt else size
            rec.total_re_size_katha = uom._compute_quantity(size, Katha) if uom and Katha else 0.0
            rec.total_re_size_decimal = uom._compute_quantity(size, Decimal) if uom and Decimal else 0.0
            rec.total_re_size_bigha = uom._compute_quantity(size, Bigha) if uom and Bigha else 0.0
            rec.total_re_size_acre = uom._compute_quantity(size, Acre) if uom and Acre else 0.0
            rec.total_re_size_sqmeter = uom._compute_quantity(size, SqMeter) if uom and SqMeter else 0.0

    @api.depends('payment_structure_ids.amount')
    def _compute_total_payment_structure(self):
        for record in self:
            record.total_payment_structure = sum(record.payment_structure_ids.mapped('amount'))

    @api.depends('total_amount', 'down_payment', 'use_payment_structure', 'total_payment_structure')
    def _compute_financed_amount(self):
        for record in self:
            if record.use_payment_structure:
                # When using payment structure, financed amount = total - all payments in structure
                record.financed_amount = record.total_amount - record.total_payment_structure
            else:
                # Traditional: financed amount = total - down payment
                record.financed_amount = record.total_amount - record.down_payment

    @api.depends('duration_type', 'custom_duration')
    def _compute_installment_months(self):
        for record in self:
            if record.duration_type == 'custom':
                record.installment_months = record.custom_duration or 0
            else:
                record.installment_months = int(record.duration_type) if record.duration_type else 0

    @api.depends('financed_amount', 'installment_months', 'interest_rate', 'interest_type')
    def _compute_monthly_installment(self):
        for record in self:
            if record.installment_months > 0 and record.financed_amount > 0:
                if record.interest_rate > 0:
                    if record.interest_type == 'reducing':
                        # EMI Formula: P * r * (1+r)^n / ((1+r)^n - 1)
                        monthly_rate = record.interest_rate / 100 / 12
                        n = record.installment_months
                        if monthly_rate > 0:
                            emi = record.financed_amount * monthly_rate * (
                                    (1 + monthly_rate) ** n) / (((1 + monthly_rate) ** n) - 1)
                            record.monthly_installment = round(emi, 2)
                        else:
                            record.monthly_installment = round(record.financed_amount / n, 2)
                    else:  # flat rate
                        # Simple Interest: P + (P * r * n) / n
                        total_interest = record.financed_amount * (record.interest_rate / 100) * (
                                    record.installment_months / 12)
                        total_with_interest = record.financed_amount + total_interest
                        record.monthly_installment = round(total_with_interest / record.installment_months, 2)
                else:
                    record.monthly_installment = round(record.financed_amount / record.installment_months, 2)
            else:
                record.monthly_installment = 0.0

    @api.depends('monthly_installment', 'installment_months', 'financed_amount')
    def _compute_total_interest(self):
        for record in self:
            total_payable = record.monthly_installment * record.installment_months
            record.total_interest = total_payable - record.financed_amount

    @api.depends('monthly_installment', 'installment_months')
    def _compute_installments_total(self):
        for record in self:
            # Total paid through monthly installments only
            record.installments_total = record.monthly_installment * record.installment_months

    @api.depends('monthly_installment', 'installment_months', 'down_payment', 'use_payment_structure', 'total_payment_structure')
    def _compute_total_with_interest(self):
        for record in self:
            # Grand Total = upfront payments + all installments.
            upfront_amount = record.total_payment_structure if record.use_payment_structure else record.down_payment
            record.total_with_interest = upfront_amount + (record.monthly_installment * record.installment_months)

    @api.depends('billing_date')
    def _compute_first_installment_date(self):
        for record in self:
            today = fields.Date.today()
            billing_day = min(max(record.billing_date, 1), 28)

            # Start from next month
            first_date = today + relativedelta(months=1, day=billing_day)
            record.first_installment_date = first_date

    @api.depends('installment_schedule_ids')
    def _compute_schedule_count(self):
        for record in self:
            record.schedule_count = len(record.installment_schedule_ids)

    @api.depends('installment_schedule_ids.state')
    def _compute_paid_installments(self):
        for record in self:
            record.paid_installments = len(record.installment_schedule_ids.filtered(lambda s: s.state == 'paid'))

    @api.depends('installment_schedule_ids.state')
    def _compute_pending_installments(self):
        for record in self:
            record.pending_installments = len(
                record.installment_schedule_ids.filtered(lambda s: s.state in ['pending', 'overdue']))

    def _compute_invoice_count(self):
        """Compute total number of invoices linked to this plan"""
        for record in self:
            record.invoice_count = self.env['account.move'].search_count([
                ('installment_plan_id', '=', record.id),
                ('company_id', '=', record.company_id.id),
                ('state', '!=', 'cancel')
            ])

    @api.depends('state')
    def _compute_down_payment_invoice(self):
        """Compute down payment invoice for this plan"""
        for record in self:
            invoice = self.env['account.move'].search([
                ('installment_plan_id', '=', record.id),
                ('company_id', '=', record.company_id.id),
                ('is_down_payment_invoice', '=', True),
                ('state', '!=', 'cancel')
            ], limit=1)
            record.down_payment_invoice_id = invoice.id if invoice else False

    def _compute_installment_invoice_count(self):
        """Compute number of installment invoices (excluding down payment)"""
        for record in self:
            record.installment_invoice_count = self.env['account.move'].search_count([
                ('installment_plan_id', '=', record.id),
                ('company_id', '=', record.company_id.id),
                ('is_down_payment_invoice', '=', False),
                ('state', '!=', 'cancel')
            ])

    @api.depends('payment_structure_ids')
    def _compute_payment_structure_count(self):
        """Compute number of upfront payment lines"""
        for record in self:
            record.payment_structure_count = len(record.payment_structure_ids)

    def _compute_commission_count(self):
        for record in self:
            record.commission_count = self.env['commission.record'].search_count([
                ('installment_plan_id', '=', record.id)
            ])

    def _compute_incharge_commission_count(self):
        for record in self:
            record.incharge_commission_count = self.env['commission.record'].search_count([
                ('installment_plan_id', '=', record.id),
                ('stream_type', '=', 'incharge'),
            ])

    def _get_incharge_config(self):
        """Resolve the in-charge configuration owner for this plan (project
        overrides the first product's template — same precedence as the
        investment side). Returns the owner record or an empty recordset."""
        self.ensure_one()
        project = self.project_id
        if project and project.incharge_percent:
            return project
        for line in self.product_line_ids:
            tmpl = line.product_id.product_tmpl_id
            if tmpl and tmpl.incharge_percent:
                return tmpl
        return self.env['product.template'].browse()

    def _validate_and_freeze_incharge(self):
        """At confirmation: when in-charge is configured, require in-charge
        lines totalling exactly 100%% and FREEZE the applicable rate on the
        plan (paid as sold). For the 'above_base' method the rate only
        applies when the plan total exceeds the configured base price."""
        self.ensure_one()
        config = self._get_incharge_config()
        if not config:
            return
        if not self.incharge_line_ids:
            raise UserError(_(
                'In-charge is configured at %(percent)s%% for %(plan)s but no in-charge '
                'employees are added. Add them in the In-charge tab (shares must total 100%%).'
            ) % {'percent': config.incharge_percent, 'plan': self.display_name})
        self.env['incharge.line.mixin']._validate_shares_total(
            self.incharge_line_ids, self.display_name)
        rate = config.incharge_percent or 0.0
        if config.incharge_type == 'above_base' and \
                (self.total_amount or 0.0) <= (config.incharge_base_price or 0.0):
            rate = 0.0
        self.incharge_rate = rate

    # ==================== SPECIAL BONUS (SB) ====================

    def _get_plan_sb_eligible_employee_ids(self):
        """Employee ids eligible for Special Bonus on this plan. After confirm
        the frozen ``sb_candidate_ids`` are authoritative; in draft the eligible
        set is computed live from the current employee hierarchy (upline
        employees skipped from normal commission because a nearer
        same-designation employee with an active rule was paid)."""
        self.ensure_one()
        if self.sb_candidate_ids:
            return set(self.sb_candidate_ids.mapped('employee_id').ids)
        engine = self.env['mlm.commission.engine']
        chain = engine._get_upline(self.employee_id)
        _winners, skipped, _seen, _blocker = engine.resolve_designation_winners(chain, self.project_id)
        return {employee.id for _level, employee, _designation, _blocker_emp, _reason in skipped}

    def _get_skipped_designation_destination(self):
        """Resolve where a stacked/level-gap-bridged designation's commission
        goes when nobody occupies that rank in the actual referral chain:
        project overrides product overrides the system-wide setting
        (default 'employee'). Plans have no upfront amount-split like
        investments do, so anything other than 'employee' simply means the
        commission is never created (it stays as ordinary company revenue,
        same as it already implicitly does today) — no adjustment record."""
        self.ensure_one()
        project = self.project_id
        if project and project.skipped_designation_destination != 'system':
            return project.skipped_designation_destination
        for line in self.product_line_ids:
            tmpl = line.product_id.product_tmpl_id
            if tmpl and tmpl.skipped_designation_destination != 'system':
                return tmpl.skipped_designation_destination
        return self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.skipped_designation_destination', 'employee')

    def _generate_sb_lines_from_designation_rules(self):
        """Build installment.plan.sb.line rows from the FROZEN
        sb_candidate_ids (must already exist — call this only after
        ``_snapshot_commission_structure()``), grouping by designation and
        splitting each designation's configured Special Bonus rate equally
        among the eligible employees of that designation on THIS plan's
        chain. Plans have no Year-2-onward renewal concept — always uses the
        Year-1 rate (``sb_rate``), reapplied unchanged to every future
        payment. Fully replaces manual/auto SB-line picking (v19.0.2.1.27) —
        system-computed, never edited. Idempotent: no-op once sb_line_ids
        already exist."""
        engine = self.env['mlm.commission.engine']
        for plan in self:
            if plan.sb_line_ids or not plan.sb_candidate_ids:
                continue
            rows, unresolved = engine.generate_sb_lines(
                plan.sb_candidate_ids, plan.project_id, renewal=False)
            if rows:
                plan.sb_line_ids = [(0, 0, row) for row in rows]
            if unresolved:
                plan._post_sb_unresolved_designation_note(unresolved)

    def _post_sb_unresolved_designation_note(self, designations):
        """Non-blocking chatter note: an SB-eligible designation had no
        configured designation.sb.rule anywhere, so it received 0%. Never
        blocking — Special Bonus is deliberately a softer, optional pool."""
        self.ensure_one()
        self.message_post(body=_(
            'Special Bonus: no configured rate found for these SB-eligible '
            'designations, so they received 0%%: %(designations)s. Add a '
            'Special Bonus rule for them (MLM Configuration → Special Bonus '
            'Rules) if this was not intentional.'
        ) % {'designations': ', '.join(designations.mapped('name'))})

    @api.depends('employee_id', 'project_id', 'sb_candidate_ids')
    def _compute_sb_eligible_preview(self):
        for plan in self:
            plan.sb_eligible_preview_ids = [
                (6, 0, list(plan._get_plan_sb_eligible_employee_ids()))]

    @api.constrains('sb_percent')
    def _check_sb_percent(self):
        for plan in self:
            if not (0 <= plan.sb_percent <= 100):
                raise ValidationError(_(
                    'Special Bonus %% on %s must be between 0 and 100.') % plan.display_name)

    def _validate_sb_lines(self):
        """Confirm-time: recipients require an SB %, and every recipient must be
        an eligible skipped upline."""
        self.ensure_one()
        if not self.sb_line_ids:
            return
        legacy_lines = self.sb_line_ids.filtered(lambda line: not line.designation_id)
        if legacy_lines and not self.sb_percent:
            raise UserError(_(
                'Plan %s has Special Bonus recipients but the Special Bonus %% is 0. '
                'Enter it before confirming.') % self.display_name)
        eligible = self._get_plan_sb_eligible_employee_ids()
        bad = self.sb_line_ids.filtered(lambda line: line.employee_id.id not in eligible)
        if bad:
            raise UserError(_(
                'These Special Bonus recipients are not eligible skipped uplines on '
                '%(rec)s: %(names)s.'
            ) % {'rec': self.display_name,
                 'names': ', '.join(bad.mapped('employee_id.display_name'))})

    def _cascade_sb_for_payment(self, base_amount, invoice=None, schedule=None):
        """Generate Special Bonus commissions for a payment: sb_percent of the
        payment amount, split among the SB recipient lines (shares may total
        <100 — the undistributed part stays with the company). Mirrors the
        in-charge per-payment distribution."""
        self.ensure_one()
        if not self.sb_line_ids or not base_amount:
            return self.env['commission.record']
        created = self.env['mlm.commission.engine'].distribute_sb_pool(
            base_amount, self.sb_line_ids, {
                'partner_id': self.partner_id.id,
                'installment_plan_id': self.id,
                'sale_order_id': self.sale_order_id.id if self.sale_order_id else False,
                'installment_schedule_id': schedule.id if schedule else False,
                'project_id': self.project_id.id if self.project_id else False,
                'company_id': self.company_id.id,
                'currency_id': self.currency_id.id,
            }, legacy_pool_percent=self.sb_percent or 0.0)
        if created and invoice:
            created.write({'invoice_id': invoice.id})
        return created

    def _cascade_incharge_for_payment(self, base_amount, invoice=None, schedule=None):
        """Generate in-charge commissions for a payment: the FROZEN plan
        rate applied to the payment amount, split among the in-charge lines."""
        self.ensure_one()
        if not self.incharge_rate or not self.incharge_line_ids or not base_amount:
            return self.env['commission.record']
        pool = self.currency_id.round(base_amount * self.incharge_rate / 100.0)
        created = self.env['mlm.commission.engine'].distribute_incharge_pool(
            pool, self.incharge_line_ids, {
                'partner_id': self.partner_id.id,
                'installment_plan_id': self.id,
                'sale_order_id': self.sale_order_id.id if self.sale_order_id else False,
                'installment_schedule_id': schedule.id if schedule else False,
                'project_id': self.project_id.id if self.project_id else False,
                'company_id': self.company_id.id,
                'currency_id': self.currency_id.id,
            })
        if created and invoice:
            created.write({'invoice_id': invoice.id})
        return created

    # NOTE: _compute_document_count and _compute_is_signed live in the
    # `installment_management_enterprise` bridge module.

    # ==================== DEFAULT METHODS ====================

    def _default_terms(self):
        return """
        <h3>Terms and Conditions for Installment Plan</h3>
        <ol>
            <li>The customer agrees to pay the total amount in equal monthly installments as per the agreed schedule.</li>
            <li>Payment must be made on or before the billing date each month.</li>
            <li>Late payment may incur additional charges and penalties as per company policy.</li>
            <li>The product/property ownership will be transferred only after full payment of all installments.</li>
            <li>Interest rates mentioned are fixed for the entire installment period and cannot be changed.</li>
            <li>Early payment or prepayment of installments is allowed without any penalties.</li>
            <li>The customer must maintain updated contact information throughout the installment period.</li>
            <li>Non-payment of 3 consecutive installments may result in contract termination and legal action.</li>
            <li>The company reserves the right to repossess the product/property in case of default.</li>
            <li>All disputes are subject to the jurisdiction of local courts.</li>
        </ol>
        """

    # ==================== OVERRIDE METHODS ====================

    # NOTE: The write() override that auto-saved uploaded files to the Odoo
    # Documents module, and the helper _save_document_to_folder, are provided
    # by `installment_management_enterprise` when Odoo Documents is installed.

    # ==================== CONSTRAINT METHODS ====================

    @api.constrains('billing_date')
    def _check_billing_date(self):
        for record in self:
            if record.billing_date < 1 or record.billing_date > 28:
                raise ValidationError(_('Billing day must be between 1 and 28.'))

    @api.constrains('custom_duration')
    def _check_custom_duration(self):
        for record in self:
            if record.duration_type == 'custom' and (not record.custom_duration or record.custom_duration <= 0):
                raise ValidationError(_('Please enter a valid custom duration (greater than 0).'))

    @api.constrains('down_payment', 'total_amount', 'use_payment_structure', 'total_payment_structure')
    def _check_down_payment(self):
        for record in self:
            if record.down_payment < 0:
                raise ValidationError(_('Down payment cannot be negative.'))
            if record.down_payment > record.total_amount:
                raise ValidationError(_('Down payment cannot be greater than total amount.'))
            if record.use_payment_structure and record.total_payment_structure > record.total_amount:
                raise ValidationError(_('Total payment structure amount cannot be greater than total amount.'))

    @api.constrains('interest_rate')
    def _check_interest_rate(self):
        for record in self:
            if record.interest_rate < 0:
                raise ValidationError(_('Interest rate cannot be negative.'))

    @api.constrains('product_line_ids')
    def _check_product_lines(self):
        for record in self:
            if not record.product_line_ids:
                raise ValidationError(_('Please add at least one product to the installment plan.'))
            if any(not line.product_id for line in record.product_line_ids):
                raise ValidationError(_('All product lines must have a product selected. Please remove empty lines or select a product.'))

    # ==================== ONCHANGE METHODS ====================

    @api.onchange('duration_type')
    def _onchange_duration_type(self):
        if self.duration_type != 'custom':
            self.custom_duration = 0

    @api.onchange('duration_type', 'custom_duration')
    def _onchange_duration(self):
        # Auto-fill interest rate based on predefined rate tiers, so the rate
        # dynamically scales with plan duration (e.g. 1-60 months = 10%,
        # 61-120 months = 12%) instead of requiring a config row per exact
        # duration value.
        duration = self.custom_duration if self.duration_type == 'custom' else int(
            self.duration_type) if self.duration_type else 0
        if duration > 0:
            Rate = self.env['installment.interest.rate']
            base_domain = [
                ('active', '=', True),
                ('company_id', '=', self.company_id.id),
            ]
            # An exact-duration row (no upper bound) is more specific than a
            # range tier, so it wins when both cover the same duration — this
            # also keeps pre-range configurations behaving exactly as before.
            rate_config = Rate.search(base_domain + [
                ('duration_months_to', '=', False),
                ('duration_months', '=', duration),
            ], limit=1)
            if not rate_config:
                rate_config = Rate.search(base_domain + [
                    ('duration_months_to', '!=', False),
                    ('duration_months', '<=', duration),
                    ('duration_months_to', '>=', duration),
                ], limit=1)
            if rate_config:
                self.interest_rate = rate_config.interest_rate
                self.interest_type = rate_config.interest_type

    # ==================== SMS METHODS ====================

    def _send_sms_notification(self, message, sms_type='other', schedule_id=None):
        """
        Send SMS notification with settings check and logging

        :param message: SMS message text
        :param sms_type: Type of SMS (confirmation, payment, reminder, reschedule, etc.)
        :param schedule_id: Related installment schedule (optional)
        :return: True if sent successfully, False otherwise
        """
        self.ensure_one()

        # Check if SMS is enabled globally
        sms_enabled = self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.enable_sms', 'True'
        )
        if sms_enabled != 'True':
            self.message_post(
                body=_('SMS notification disabled in settings'),
                message_type='notification'
            )
            return False

        # Check specific SMS type setting
        sms_type_settings = {
            'confirmation': 'installment_management.sms_confirmation',
            'payment': 'installment_management.sms_payment',
            'reschedule': 'installment_management.sms_reschedule',
            'reminder': 'installment_management.sms_reminder',
        }

        if sms_type in sms_type_settings:
            type_enabled = self.env['ir.config_parameter'].sudo().get_param(
                sms_type_settings[sms_type], 'True'
            )
            if type_enabled != 'True':
                self.message_post(
                    body=_('SMS type "%s" is disabled in settings') % sms_type,
                    message_type='notification'
                )
                return False

        # Check if phone number exists
        phone_number = self.partner_id.phone or getattr(self.partner_id, 'mobile', False)
        if not phone_number:
            self.message_post(
                body=_('No phone number available for customer %s') % self.partner_id.name,
                message_type='notification'
            )
            # Log failed SMS
            if self._should_log_sms():
                self.env['installment.sms.log'].sudo().create({
                    'installment_plan_id': self.id,
                    'installment_schedule_id': schedule_id.id if schedule_id else False,
                    'partner_id': self.partner_id.id,
                    'phone_number': 'N/A',
                    'message': message,
                    'sms_type': sms_type,
                    'state': 'failed',
                    'error_message': 'No phone number available',
                })
            return False

        # Send SMS
        try:
            self._message_sms(
                body=message,
                partner_ids=self.partner_id.ids,
            )

            # Log success
            self.message_post(
                body=_('SMS notification sent to %s (%s)') % (self.partner_id.name, phone_number),
                message_type='notification'
            )

            # Log to SMS log
            if self._should_log_sms():
                self.env['installment.sms.log'].sudo().create({
                    'installment_plan_id': self.id,
                    'installment_schedule_id': schedule_id.id if schedule_id else False,
                    'partner_id': self.partner_id.id,
                    'phone_number': phone_number,
                    'message': message,
                    'sms_type': sms_type,
                    'state': 'sent',
                    'sent_date': fields.Datetime.now(),
                })

            return True

        except Exception as e:
            # Log failure
            error_msg = str(e)
            self.message_post(
                body=_('Failed to send SMS: %s') % error_msg,
                message_type='notification'
            )

            # Log to SMS log
            if self._should_log_sms():
                self.env['installment.sms.log'].sudo().create({
                    'installment_plan_id': self.id,
                    'installment_schedule_id': schedule_id.id if schedule_id else False,
                    'partner_id': self.partner_id.id,
                    'phone_number': phone_number,
                    'message': message,
                    'sms_type': sms_type,
                    'state': 'failed',
                    'error_message': error_msg,
                })

            return False

    def _should_log_sms(self):
        """Check if SMS logging is enabled"""
        log_enabled = self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.log_sms', 'True'
        )
        return log_enabled == 'True'

    # ==================== ACTION METHODS ====================

    def _validate_customer_info(self):
        """Validate customer contact info based on module settings"""
        get_param = self.env['ir.config_parameter'].sudo().get_param
        require_phone = get_param('installment_management.require_customer_phone', 'True') == 'True'
        require_email = get_param('installment_management.require_customer_email', 'False') == 'True'
        require_address = get_param('installment_management.require_customer_address', 'True') == 'True'

        partner = self.partner_id
        if require_phone and not (partner.phone or getattr(partner, 'mobile', False)):
            raise UserError(_(
                'Customer "%s" must have a phone or mobile number.\n'
                'You can fill it directly in the Phone or Mobile field on this form.'
            ) % partner.name)
        if require_email and not partner.email:
            raise UserError(_(
                'Customer "%s" must have an email address.\n'
                'You can fill it directly in the Email field on this form.'
            ) % partner.name)
        if require_address and not partner.street:
            raise UserError(_(
                'Customer "%s" must have a street address.\n'
                'You can fill it directly in the Address field on this form.'
            ) % partner.name)
        
        # Validate Sales Person
        require_sales_person = get_param('installment_management.require_sales_person', 'True') == 'True'
        if require_sales_person and not self.employee_id:
            raise UserError(_('Please select a Sales Representative before confirming the plan.'))

    def unlink(self):
        """Block hard deletion of plans that carry posted financial activity.

        Draft/cancelled plans have no linked invoices or commissions yet, so
        they are safe to delete outright. Anything else must go through
        ``action_cancel`` first so reverse entries are generated properly
        instead of leaving orphaned journal entries / commission records.
        """
        non_deletable = self.filtered(lambda plan: plan.state not in ('draft', 'cancelled'))
        if non_deletable:
            raise UserError(_(
                'You cannot delete installment plan(s) %s because they are confirmed or in '
                'progress. Cancel the plan first so linked invoices and commissions are '
                'reversed properly.'
            ) % ', '.join(non_deletable.mapped('name')))
        return super().unlink()

    def action_set_full_payment(self):
        """Quick "Full Pay" workaround so installment products can also be sold
        for cash upfront: collapses the plan to a single 1-month, 0-interest
        installment instead of forcing the standard multi-month flow.

        The resulting invoice/payment goes through the exact same
        installment invoicing and _invoice_paid_hook commission-generation
        path as any other installment, so commissions still trigger
        automatically on payment — no special-casing needed there.
        """
        for plan in self:
            if plan.state != 'draft':
                raise UserError(_('Full Payment mode can only be set on a draft plan.'))
            plan.write({
                'duration_type': 'custom',
                'custom_duration': 1,
                'interest_rate': 0.0,
            })
            plan.message_post(body=_(
                'Plan switched to Full Payment mode (1-month, 0%s interest): '
                'the full amount will be collected as a single installment.'
            ) % '%')

    @api.depends('installment_months', 'installment_schedule_ids')
    def _compute_missing_installment_count(self):
        for plan in self:
            have = len(plan.installment_schedule_ids)
            want = plan.installment_months or 0
            plan.missing_installment_count = max(want - have, 0)

    def action_create_sale_order_only(self):
        """Attach a sale order to a plan that already has a schedule.

        `action_confirm()` cannot be used on a migrated plan: it UNLINKS the
        existing schedule and regenerates it, which on this database would
        destroy 392,246 migrated lines and every paid amount recorded against
        them. That is why every migrated plan has no sale order.

        This does only the sale-order half. It never reads or writes
        `installment_schedule_ids`, so the schedule and its payments cannot be
        affected whatever happens here.
        """
        created = self.env['sale.order']
        for plan in self:
            if plan.sale_order_id:
                continue
            if not plan.product_line_ids:
                raise UserError(_(
                    'Plan %s has no product lines, so there is nothing to put '
                    'on a sale order.') % plan.display_name)
            before = len(plan.installment_schedule_ids)
            order = plan._create_sale_order()
            plan.sale_order_id = order.id
            after = len(plan.installment_schedule_ids)
            # Belt and braces. The schedule must be untouched; if a future
            # change to _create_sale_order ever regenerates it, fail loudly
            # here rather than silently lose migrated lines.
            if before != after:
                raise UserError(_(
                    'Refusing to continue: creating the sale order changed the '
                    'schedule of plan %s from %s lines to %s. The schedule '
                    'must not be touched.') % (plan.display_name, before, after))
            plan.message_post(body=_(
                'Sale order %s attached. The existing %s schedule lines were '
                'left untouched.') % (order.name, before))
            created |= order
        if not created:
            raise UserError(_('Every selected plan already has a sale order.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sale Orders'),
            'res_model': 'sale.order',
            'view_mode': 'list,form' if len(created) > 1 else 'form',
            'res_id': created.id if len(created) == 1 else False,
            'domain': [('id', 'in', created.ids)],
        }

    def action_generate_missing_schedule(self):
        """Add the installment rows the plan is short of.

        The A2Z migration found sales where booking and down payment money had
        arrived but the mother software had never created the installment
        schedule — `installmentmst` holds not one row for them. Odoo reproduced
        that faithfully, so those plans show nothing due while the
        application's own receipt says millions are owed.

        Each new row is priced at the plan's own `monthly_installment`, which
        is a stored computed field, rather than at a figure derived by
        subtracting the schedule from the contract. That subtraction is not
        reliable on this data: `financed_amount` does not exclude the down
        payment, and the source's schedule totals reconcile to
        total-minus-down on only about 82% of plans.

        ADDS ONLY. Rows already on the plan, and any money recorded as paid
        against them, are left exactly as they are — the opposite of
        `action_confirm()`, which begins by unlinking them.
        """
        for plan in self:
            missing = plan.missing_installment_count
            if not missing:
                raise UserError(_(
                    'Plan %s already has %s rows for %s installments. Nothing '
                    'to add.') % (plan.display_name,
                                  len(plan.installment_schedule_ids),
                                  plan.installment_months))
            per = plan.monthly_installment
            if per <= 0:
                raise UserError(_(
                    'Plan %s has no monthly installment amount, so new rows '
                    'would be priced at zero. Set the plan amounts first.')
                    % plan.display_name)

            existing = plan.installment_schedule_ids
            dates = [d for d in existing.mapped('due_date') if d]
            start = max(dates) if dates else plan.first_installment_date
            if not start:
                raise UserError(_(
                    'Plan %s has no start date and no existing due date, so '
                    'the new installments have nothing to count from.')
                    % plan.display_name)

            # `max()` on an empty sequence raises, and three of these plans
            # have no schedule row at all — which is exactly the case this
            # method exists for. Guard the empty set, not just the missing
            # date.
            numbers = [n for n in existing.mapped('installment_number') if n]
            first_number = (max(numbers) if numbers else 0) + 1
            rows = [{
                'plan_id': plan.id,
                'installment_number': first_number + i,
                'due_date': start + relativedelta(months=i + 1),
                'amount': per,
                'principal_amount': per,
                'interest_amount': 0.0,
                'state': 'pending',
            } for i in range(missing)]
            self.env['installment.schedule'].create(rows)
            plan.message_post(body=_(
                'Added %s installments of %s. The %s existing lines and their '
                'payments were not touched.')
                % (len(rows), per, len(existing)))
        return True

    def action_confirm(self):
        """Confirm installment plan and create sales quotation"""
        # Strip default_* keys (e.g. default_state='draft' from a create-form
        # action): they leak into every record the confirmation creates —
        # schedules, sale orders, commissions — whose state selections differ.
        self = self.with_context(clean_context(self.env.context))
        self.ensure_one()

        if not self.product_line_ids:
            raise UserError(_('Please add products before confirming.'))

        if any(not line.product_id for line in self.product_line_ids):
            raise UserError(_('All product lines must have a product selected. Please remove empty lines or select a product.'))

        if self.financed_amount <= 0:
            raise UserError(_('Financed amount must be greater than zero.'))

        # Auto-set project from product if not already set
        if not self.project_id:
            for line in self.product_line_ids:
                product = line.product_id
                project = (
                    getattr(product, 'real_estate_project_id', False)
                    or getattr(product.product_tmpl_id, 'real_estate_project_id', False)
                )
                if project:
                    self.project_id = project
                    break

        # Snapshot real-estate specs from the product if not already copied.
        # The product onchange only runs in the UI; plans created programmatically
        # (e.g. auto-created on Sales Order confirmation) need this so the
        # read-only "Property Specs" page is populated.
        if not self.plan_re_type:
            for line in self.product_line_ids:
                tmpl = line.product_id.product_tmpl_id
                if tmpl and getattr(tmpl, 'real_estate_type', False):
                    self._copy_re_specs_from_product(tmpl)
                    break

        # Validate customer contact info per module settings
        self._validate_customer_info()

        # In-charge: require lines totalling 100% and freeze the rate (paid as sold)
        self._validate_and_freeze_incharge()

        # Save paid/posted invoice links before deleting schedules
        # (deleting schedules clears invoice.installment_schedule_id via ondelete='set null')
        paid_invoice_map = {}  # {installment_number: invoice_record}
        for schedule in self.installment_schedule_ids:
            if schedule.invoice_id and schedule.invoice_id.state == 'posted':
                if schedule.invoice_id.payment_state in ('paid', 'in_payment'):
                    paid_invoice_map[schedule.installment_number] = schedule.invoice_id

        # Clear ALL schedules before generating to prevent duplicates.
        # Paid installments are safe: their invoice links were captured in
        # paid_invoice_map above and are restored onto the regenerated rows
        # (same approach as action_recalculate_schedule). Keeping paid rows
        # here would duplicate their installment numbers after regeneration.
        if self.installment_schedule_ids:
            self.installment_schedule_ids.unlink()

        # Force recompute first_installment_date so schedule uses today's date
        self._compute_first_installment_date()

        # Generate Installment Schedule
        self._generate_installment_schedule()

        # Restore paid invoice links to matching new schedules and sync their state
        if paid_invoice_map:
            for schedule in self.installment_schedule_ids:
                invoice = paid_invoice_map.get(schedule.installment_number)
                if invoice:
                    schedule.write({'invoice_id': invoice.id, 'state': 'paid',
                                    'paid_amount': invoice.amount_total,
                                    'paid_date': invoice.invoice_date})
                    invoice.write({'installment_schedule_id': schedule.id})

        # Generate payment terms before creating the Sales Order so the order
        # carries the intended installment term from the beginning.
        if not self.payment_term_id:
            self._create_or_update_payment_term()

        # Create Sales Quotation only if it was not created from an existing one
        if not self.sale_order_id:
            sale_order = self._create_sale_order()
            self.write({
                'state': 'confirmed',
                'sale_order_id': sale_order.id
            })
        else:
            self.write({'state': 'confirmed'})

        # NOTE: NO invoices are created automatically when confirming the plan!
        # All invoicing must be done from the Sales Order via "Create Invoice" button
        # This follows Odoo's standard workflow

        # NOTE: Commissions are intentionally NOT generated at plan confirmation.
        # Per management policy, commission is generated (and approved, ready to
        # withdraw) only when an invoice is actually collected — payment_state
        # 'in_payment' or 'paid'. See account.move._generate_commissions_for_invoice.

        # Freeze the commission cascade as it is at sale time, so later
        # promotions/transfers don't change this plan's payouts.
        self._snapshot_commission_structure()

        # Special Bonus: system-generate recipient lines from the frozen
        # sb_candidate_ids + Special Bonus Rules, then validate.
        self._generate_sb_lines_from_designation_rules()
        self._validate_sb_lines()

        # Log the company's earning for each sold product (Company tab).
        self._record_company_earnings()

        # Send SMS notification using helper method
        sms_body = _(
            'Dear %s, your installment plan %s has been confirmed. '
            'Total: %s %s. Monthly: %s %s. Thank you!'
        ) % (
            self.partner_id.name,
            self.name,
            self.total_with_interest,
            self.currency_id.symbol,
            self.monthly_installment,
            self.currency_id.symbol
        )
        self._send_sms_notification(sms_body, sms_type='confirmation')

        # ====================================================================
        # PHASE 4: Auto Portal Creation
        # ====================================================================

        # Create customer portal access (if not exists)
        if self.partner_id and not self.partner_id.user_ids:
            portal_user = self.partner_id._create_portal_user_auto(source='customer')
            if portal_user:
                _logger.info(
                    f"Portal access created for customer '{self.partner_id.name}' "
                    f"(Plan: {self.name})"
                )

        # Create employee portal access (if eligible)
        if self.employee_id and not self.employee_id.user_id and not self.employee_id.portal_created:
            employee_portal = self.employee_id._create_employee_portal()
            if employee_portal:
                _logger.info(
                    f"Portal access created for employee '{self.employee_id.name}' "
                    f"(First sale commission)"
                )

        # Post message in chatter
        message = _('Installment Plan confirmed. Sales Order %s created.\n'
                   'To create invoices: Go to Sales Order → Click "Create Invoice" button.\n'
                   'Options available:\n'
                   '- Payment Structure: For booking, down payment, construction payments\n'
                   '- Installments: For monthly installment invoices') % self.sale_order_id.name

        self.message_post(
            body=message,
            subject=_('Installment Plan Confirmed')
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Installment Plan confirmed and Sales Quotation created successfully!'),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.act_window',
                    'res_model': 'sale.order',
                    'res_id': self.sale_order_id.id,
                    'views': [[False, 'form']],
                    'target': 'current',
                }
            }
        }

    def action_set_to_draft(self):
        """Set installment plan back to draft"""
        self.ensure_one()
        self.write({'state': 'draft'})
        self.message_post(body=_('Installment Plan set back to draft.'))

    def action_reset_to_draft(self):
        """Reset a CONFIRMED plan back to Draft so its configuration
        (including in-charge lines) can be fixed and the plan re-confirmed —
        same "Reset to Draft" safety pattern as investment.record.

        Only managers may do this, and only while nothing has been paid or
        invoiced: no paid schedule, no paid/withdrawn commission, no posted
        invoice on the linked Sales Order. Plan confirmation always creates
        AND CONFIRMS a Sales Order (see ``_create_sale_order``), so — unlike
        investment funding — there is no "still draft" SO case to preserve:
        the old SO is cancelled and unlinked so re-confirming creates a
        fresh one, exactly like a normal first confirm does.
        """
        if not self.env.user.has_group('installment_management.group_installment_manager'):
            raise UserError(_('Only an Installment/Investment Manager can reset a plan to draft.'))
        Commission = self.env['commission.record'].sudo()
        for plan in self:
            if plan.state != 'confirmed':
                raise UserError(_(
                    'Only confirmed plans can be reset to draft (%s is %s). Plans already '
                    'in progress or completed must be cancelled instead.'
                ) % (plan.name, plan.state))
            if plan.installment_schedule_ids.filtered(lambda s: s.state == 'paid' or s.paid_amount):
                raise UserError(_(
                    'Cannot reset %s: one or more schedules are already paid.') % plan.name)
            commissions = Commission.search([('installment_plan_id', '=', plan.id)])
            blocked = commissions.filtered(lambda c: c.state == 'paid' or c.withdrawal_id)
            if blocked:
                raise UserError(_(
                    'Cannot reset %(plan)s: commission(s) %(commissions)s are already paid or '
                    'linked to a withdrawal.') % {
                        'plan': plan.name, 'commissions': ', '.join(blocked.mapped('name'))})
            posted_invoices = plan.sale_order_id.invoice_ids.filtered(lambda m: m.state == 'posted') \
                if plan.sale_order_id else self.env['account.move']
            if posted_invoices:
                raise UserError(_(
                    'Cannot reset %(plan)s: its Sales Order %(order)s already has posted '
                    'invoice(s) %(invoices)s.') % {
                        'plan': plan.name, 'order': plan.sale_order_id.name,
                        'invoices': ', '.join(posted_invoices.mapped('name'))})
            commissions.unlink()
            plan.commission_structure_ids.sudo().unlink()
            plan.installment_schedule_ids.unlink()
            old_sale_order = plan.sale_order_id
            if old_sale_order and old_sale_order.state != 'cancel':
                old_sale_order.sudo().action_cancel()
            plan.write({'state': 'draft', 'incharge_rate': 0.0, 'sale_order_id': False})
            plan.message_post(body=_(
                'Reset to draft: schedules, frozen commission structure and unpaid '
                'commissions were removed%(so)s. Adjust the configuration (including '
                'in-charge lines) and confirm again to regenerate them.'
            ) % {'so': _(' and Sales Order %s was cancelled') % old_sale_order.name if old_sale_order else ''})
        return True

    def action_cancel(self):
        """Cancel installment plan — sets cancelled_date and flips product availability."""
        self.ensure_one()
        self.write({
            'state': 'cancelled',
            'cancelled_date': fields.Datetime.now(),
        })
        # Flip product availability back to 'available'
        for line in self.product_line_ids:
            tmpl = line.product_id.product_tmpl_id
            if tmpl and tmpl.re_availability in ('booked', 'sold'):
                tmpl.re_availability = 'available'
        self.message_post(body=_('Installment Plan cancelled.'))

    def action_open_resale_wizard(self):
        """Open the resale wizard — cancels this plan and creates a new one for a new customer."""
        self.ensure_one()
        if self.state != 'cancelled':
            raise UserError(_('Only cancelled plans can be resold. Please cancel the plan first.'))
        return {
            'name': _('Resell — %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'installment.resale.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_original_plan_id': self.id,
            },
        }

    def action_open_transfer_wizard(self):
        """Open the transfer wizard — reassigns the plan to a new customer."""
        self.ensure_one()
        if self.state not in ('confirmed', 'in_progress'):
            raise UserError(_('Only confirmed or in-progress plans can be transferred.'))
        return {
            'name': _('Transfer Plan — %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'installment.transfer.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_plan_id': self.id,
                'default_from_partner_id': self.partner_id.id,
            },
        }

    def action_set_in_progress(self):
        """Set installment plan to in progress"""
        self.ensure_one()
        if self.state != 'confirmed':
            raise UserError(_('Only confirmed plans can be set to in progress.'))
        self.write({'state': 'in_progress'})
        self.message_post(body=_('Installment Plan is now in progress.'))

    def action_set_completed(self):
        """Mark installment plan as completed"""
        self.ensure_one()

        # Check if all installments are paid
        unpaid_schedules = self.installment_schedule_ids.filtered(lambda s: s.state != 'paid')
        if unpaid_schedules:
            raise UserError(_('Cannot complete plan. There are still unpaid installments.'))

        self.write({'state': 'completed'})
        self.message_post(body=_('Installment Plan completed successfully!'))

    def action_view_sale_order(self):
        """View linked sales order"""
        self.ensure_one()
        if not self.sale_order_id:
            raise UserError(_('No Sales Order linked to this Installment Plan.'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Sales Order'),
            'res_model': 'sale.order',
            'res_id': self.sale_order_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_installment_schedule(self):
        """View installment schedule"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Schedule'),
            'res_model': 'installment.schedule',
            'domain': [('plan_id', '=', self.id)],
            'view_mode': 'list,form,calendar,pivot,graph',
            'target': 'current',
            'context': {'default_plan_id': self.id}
        }

    def action_pay_installment(self):
        """Open installment schedule for payment"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Pay Installment - %s') % self.name,
            'res_model': 'installment.schedule',
            'domain': [('plan_id', '=', self.id)],
            'view_mode': 'list,form',
            'target': 'current',
            'context': {
                'default_plan_id': self.id,
                'search_default_unpaid': 1,  # Show unpaid installments by default
            }
        }

    def action_view_invoices(self):
        """View all invoices linked to this installment plan"""
        self.ensure_one()

        invoices = self.env['account.move'].search([
            ('installment_plan_id', '=', self.id),
            ('company_id', '=', self.company_id.id),
            ('state', '!=', 'cancel')
        ])

        list_view = self.env.ref(
            'installment_management.view_installment_invoice_list', raise_if_not_found=False
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('All Invoices'),
            'res_model': 'account.move',
            'domain': [('id', 'in', invoices.ids)],
            'view_mode': 'list,form',
            'views': [(list_view.id if list_view else False, 'list'), (False, 'form')],
            'target': 'current',
            'context': {
                'default_installment_plan_id': self.id,
                'default_partner_id': self.partner_id.id,
                'order': 'invoice_date_due asc',
            }
        }

    def action_view_commissions(self):
        """View all commission records for this installment plan"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Commissions'),
            'res_model': 'commission.record',
            'domain': [('installment_plan_id', '=', self.id)],
            'view_mode': 'list,kanban,form,pivot,graph',
            'target': 'current',
            'context': {
                'default_installment_plan_id': self.id,
                'search_default_group_by_employee': 1,
                'search_default_group_by_designation': 1,
            },
        }

    def action_view_incharge_commissions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('In-charge Commissions'),
            'res_model': 'commission.record',
            'domain': [('installment_plan_id', '=', self.id), ('stream_type', '=', 'incharge')],
            'view_mode': 'list,form,pivot,graph',
            'target': 'current',
        }

    def action_view_payment_structures(self):
        """View all upfront payment structures for this installment plan"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Upfront Payments'),
            'res_model': 'installment.payment.structure',
            'domain': [('plan_id', '=', self.id)],
            'view_mode': 'list,form',
            'target': 'current',
            'context': {
                'default_plan_id': self.id,
                'search_default_plan_id': self.id,
            }
        }

    def action_relink_invoices_to_schedules(self):
        """Re-link invoices to schedules by matching due date.
        Fixes orphaned invoice links caused by recalculate/confirm operations.
        """
        self.ensure_one()
        relinked = 0

        # Build map of due_date → schedule
        schedule_map = {}
        for schedule in self.installment_schedule_ids:
            if schedule.due_date:
                schedule_map[schedule.due_date] = schedule

        # Find all plan invoices with broken installment_schedule_id
        all_invoices = self.env['account.move'].search([
            ('installment_plan_id', '=', self.id),
            ('move_type', '=', 'out_invoice'),
            ('is_down_payment_invoice', '=', False),
            ('state', '!=', 'cancel'),
        ])

        for invoice in all_invoices:
            due = invoice.invoice_date_due
            schedule = schedule_map.get(due)
            if not schedule:
                continue

            # Re-link both directions
            if not invoice.installment_schedule_id or invoice.installment_schedule_id != schedule:
                invoice.write({'installment_schedule_id': schedule.id})
                relinked += 1

            if not schedule.invoice_id or schedule.invoice_id != invoice:
                vals = {'invoice_id': invoice.id}
                # Also sync state if invoice is paid
                if invoice.payment_state in ('paid', 'in_payment') and invoice.amount_residual == 0:
                    vals.update({'state': 'paid', 'paid_amount': invoice.amount_total,
                                 'paid_date': invoice.invoice_date})
                schedule.write(vals)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Re-link Complete'),
                'message': _('%d invoice(s) re-linked to schedules. Refresh the page to see updated data.') % relinked,
                'type': 'success',
                'sticky': False,
            }
        }

    def action_generate_commissions_for_paid_invoices(self):
        """
        Generate commissions for all paid invoices in this installment plan
        This is a manual action for admins to fix missing commissions
        """
        self.ensure_one()

        # Find all paid invoices without commissions
        paid_invoices = self.env['account.move'].search([
            ('installment_plan_id', '=', self.id),
            ('payment_state', 'in', ['in_payment', 'paid']),
            ('move_type', '=', 'out_invoice'),
        ])

        if not paid_invoices:
            raise UserError(_('No paid invoices found for this installment plan.'))

        # Filter invoices that don't have commissions yet
        invoices_needing_commission = paid_invoices.filtered(
            lambda inv: not self.env['commission.record'].search_count([('invoice_id', '=', inv.id)])
        )

        if not invoices_needing_commission:
            raise UserError(_(
                'All paid invoices already have commissions! '
                'Found %d paid invoice(s), all have commissions.'
            ) % len(paid_invoices))

        # Generate commissions for each invoice
        for invoice in invoices_needing_commission:
            invoice._generate_commissions_for_invoice()

        # Return success message
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Commissions Generated'),
                'message': _(
                    'Successfully generated commissions for %d invoice(s)!\n'
                    'Total paid invoices: %d'
                ) % (len(invoices_needing_commission), len(paid_invoices)),
                'type': 'success',
                'sticky': True,
            }
        }

    def action_view_down_payment_invoice(self):
        """View down payment invoice"""
        self.ensure_one()

        if not self.down_payment_invoice_id:
            raise UserError(_('No down payment invoice found for this plan.'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Down Payment Invoice'),
            'res_model': 'account.move',
            'res_id': self.down_payment_invoice_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_installment_invoices(self):
        """View installment invoices (excluding down payment)"""
        self.ensure_one()

        invoices = self.env['account.move'].search([
            ('installment_plan_id', '=', self.id),
            ('company_id', '=', self.company_id.id),
            ('is_down_payment_invoice', '=', False),
            ('state', '!=', 'cancel')
        ])

        list_view = self.env.ref(
            'installment_management.view_installment_invoice_list', raise_if_not_found=False
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Invoices'),
            'res_model': 'account.move',
            'domain': [('id', 'in', invoices.ids)],
            'view_mode': 'list,form',
            'views': [(list_view.id if list_view else False, 'list'), (False, 'form')],
            'target': 'current',
            'context': {
                'default_installment_plan_id': self.id,
                'default_partner_id': self.partner_id.id,
                'order': 'invoice_date_due asc',
            }
        }

    def action_recalculate_schedule(self):
        """Recalculate installment schedule"""
        self.ensure_one()

        if self.state not in ['draft', 'confirmed']:
            raise UserError(_('Cannot recalculate schedule for plans in progress or completed.'))

        # Save paid invoice links before deleting schedules
        paid_invoice_map = {}
        for schedule in self.installment_schedule_ids:
            if schedule.invoice_id and schedule.invoice_id.state == 'posted':
                if schedule.invoice_id.payment_state in ('paid', 'in_payment'):
                    paid_invoice_map[schedule.installment_number] = schedule.invoice_id

        # Delete existing schedules
        self.installment_schedule_ids.unlink()

        # Force recompute first_installment_date so schedule uses today's date
        self._compute_first_installment_date()

        # Generate new schedule
        self._generate_installment_schedule()

        # Restore paid invoice links
        if paid_invoice_map:
            for schedule in self.installment_schedule_ids:
                invoice = paid_invoice_map.get(schedule.installment_number)
                if invoice:
                    schedule.write({'invoice_id': invoice.id, 'state': 'paid',
                                    'paid_amount': invoice.amount_total,
                                    'paid_date': invoice.invoice_date})
                    invoice.write({'installment_schedule_id': schedule.id})

        self.message_post(body=_('Installment schedule recalculated.'))

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Installment schedule recalculated successfully!'),
                'type': 'success',
            }
        }

    def action_reschedule_plan(self):
        """Open reschedule wizard"""
        self.ensure_one()

        if self.state not in ['confirmed', 'in_progress']:
            raise UserError(_('Only confirmed or in-progress plans can be rescheduled.'))

        # Check if there are unpaid installments
        unpaid_schedules = self.installment_schedule_ids.filtered(lambda s: s.state != 'paid')
        if not unpaid_schedules:
            raise UserError(_('All installments are already paid. No rescheduling needed.'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Reschedule Installment Plan'),
            'res_model': 'installment.reschedule.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_plan_id': self.id,
            }
        }

    def action_create_down_payment_invoice(self):
        """Create down payment invoice (button action)"""
        self.ensure_one()

        if self.state not in ['confirmed', 'in_progress']:
            raise UserError(_('Only confirmed installment plans can have invoices created.'))

        if self.down_payment <= 0:
            raise UserError(_('No down payment configured for this plan.'))

        # Check if down payment invoice already exists
        existing_invoice = self.env['account.move'].search([
            ('installment_plan_id', '=', self.id),
            ('is_down_payment_invoice', '=', True),
            ('state', '!=', 'cancel')
        ], limit=1)

        if existing_invoice:
            raise UserError(_('Down payment invoice already exists: %s') % existing_invoice.name)

        # Create the invoice
        invoice = self._create_down_payment_invoice()

        # Force recompute of smart button fields after invoice creation
        self._compute_down_payment_invoice()
        self._compute_invoice_count()

        self.message_post(
            body=_('Down payment invoice %s created.') % invoice.name,
            subject=_('Down Payment Invoice Created')
        )

        return {
            'type': 'ir.actions.act_window',
            'name': _('Down Payment Invoice'),
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # ========================================
    # Helper Methods for Invoice Creation (Phase 2 - Odoo Core Integration)
    # ========================================

    def _get_or_create_service_product(self, product_name):
        """
        Get or create a service product for invoice lines
        Uses Odoo's standard product lookup and creation

        :param product_name: Name of the product to find/create
        :return: product.product record
        """
        self.ensure_one()

        # Search for existing service product
        product = self.env['product.product'].search([
            ('name', '=', product_name),
            ('type', '=', 'service')
        ], limit=1)

        if product:
            return product

        # Create new service product using Odoo defaults
        default_categ = self.env['product.category'].search([], limit=1)
        if not default_categ:
            default_categ = self.env['product.category'].create({'name': 'All'})

        product = self.env['product.product'].create({
            'name': product_name,
            'type': 'service',
            'list_price': 0.0,
            'invoice_policy': 'order',
            'categ_id': default_categ.id,
            'taxes_id': [(6, 0, [])],
            'supplier_taxes_id': [(6, 0, [])],
        })

        return product

    def _get_income_account_from_product(self, product):
        """
        Get income account from product using Odoo's standard account determination

        :param product: product.product record
        :return: account.account record
        """
        # Use Odoo's standard account determination
        account = product.property_account_income_id or product.categ_id.property_account_income_categ_id

        if not account:
            # Fallback to default income account (Odoo 19 uses many2many company_ids)
            account = self.env['account.account'].search([
                ('account_type', '=', 'income'),
                ('active', '=', True),
                '|',
                    ('company_ids', '=', False),
                    ('company_ids', 'in', [self.company_id.id])
            ], limit=1)

        if not account:
            raise UserError(
                _('Please configure an income account for product "%s" or create a default income account for company %s.')
                % (product.name, self.company_id.name)
            )

        return account

    def _prepare_invoice_line_vals(self, description, product, amount):
        """
        Prepare invoice line values using Odoo's standard structure

        :param description: Line description
        :param product: product.product record
        :param amount: Price unit
        :return: dict of invoice line values
        """
        self.ensure_one()

        # Get account from product (Odoo standard)
        account = self._get_income_account_from_product(product)

        # Issue #3 fix: Installment EMI formulas do not account for taxes.
        # Explicitly clear tax_ids so the invoice total matches the
        # installment schedule amount exactly (no surprise tax inflation).
        return {
            'name': description,
            'product_id': product.id,
            'account_id': account.id,
            'quantity': 1,
            'price_unit': amount,
            'tax_ids': [(5, 0, 0)],
        }

    def _create_down_payment_invoice(self):
        """
        Create down payment invoice using Odoo core methods (Phase 2 refactored)
        """
        self.ensure_one()

        # Check if down payment invoice already exists
        existing_invoice = self.env['account.move'].search([
            ('installment_plan_id', '=', self.id),
            ('is_down_payment_invoice', '=', True),
            ('state', '!=', 'cancel')
        ], limit=1)

        if existing_invoice:
            return existing_invoice

        # Get product using helper method (Phase 2)
        product = self._get_or_create_service_product('Down Payment Service')

        # Prepare invoice line using helper method (Phase 2)
        invoice_line_vals = self._prepare_invoice_line_vals(
            description=f'Down Payment - {self.name}',
            product=product,
            amount=self.down_payment
        )

        # Create invoice using Odoo's standard account.move.create() (Phase 2)
        invoice_vals = {
            'partner_id': self.partner_id.id,
            'move_type': 'out_invoice',
            'company_id': self.company_id.id,
            'invoice_date': fields.Date.today(),
            'invoice_date_due': fields.Date.today(),
            'installment_plan_id': self.id,
            'is_down_payment_invoice': True,
            'ref': f'{self.name}/DOWN-PMT',
            'invoice_payment_term_id': False,
            'narration': f'Down Payment for Installment Plan: {self.name}\n'
                        f'Product Price: {self.total_amount} {self.currency_id.symbol}\n'
                        f'Down Payment: {self.down_payment} {self.currency_id.symbol}\n'
                        f'Financed Amount: {self.financed_amount} {self.currency_id.symbol}\n'
                        f'Total Payable (Installments): {self.total_with_interest} {self.currency_id.symbol}',
            'invoice_line_ids': [(0, 0, invoice_line_vals)],
        }

        # Use Odoo core invoice creation (Phase 2)
        invoice = self.env['account.move'].create(invoice_vals)

        return invoice

    def _create_payment_structure_invoice(self, payment_line):
        """
        Create invoice for a payment structure line using Odoo core methods (Phase 2 refactored)

        :param payment_line: installment.payment.structure record
        :return: account.move record (invoice)
        """
        self.ensure_one()

        # Check if invoice already exists for this payment line
        if payment_line.invoice_id:
            return payment_line.invoice_id

        # Get product using helper method (Phase 2)
        product = self._get_or_create_service_product('Payment Service')

        # Prepare invoice line using helper method (Phase 2)
        invoice_line_vals = self._prepare_invoice_line_vals(
            description=f'{payment_line.payment_type_name} - {self.name}',
            product=product,
            amount=payment_line.amount
        )

        # Create invoice using Odoo's standard account.move.create() (Phase 2)
        due_date = payment_line.payment_date or fields.Date.today()

        invoice_vals = {
            'partner_id': self.partner_id.id,
            'move_type': 'out_invoice',
            'company_id': self.company_id.id,
            'invoice_date': payment_line.payment_date or fields.Date.today(),
            'invoice_date_due': due_date,
            'installment_plan_id': self.id,
            'is_down_payment_invoice': False,
            'ref': f'{payment_line.payment_type_name} - {self.name}',
            'invoice_payment_term_id': False,
            'narration': f'{payment_line.payment_type_name} for Installment Plan: {self.name}\n'
                        f'Due Date: {due_date.strftime("%d/%m/%Y") if due_date else "N/A"}',
            'invoice_line_ids': [(0, 0, invoice_line_vals)],
        }

        # Use Odoo core invoice creation (Phase 2)
        invoice = self.env['account.move'].create(invoice_vals)

        return invoice

    def action_create_all_payment_invoices(self):
        """
        Create invoices for ALL payment types (booking, down payment, construction, etc.) in one click
        This prevents having to click multiple buttons for each payment type
        """
        self.ensure_one()

        if self.state not in ['confirmed', 'in_progress']:
            raise UserError(_('Only confirmed installment plans can have invoices created.'))

        created_invoices = self.env['account.move']
        skipped_count = 0
        error_messages = []

        # 1. Create down payment invoice if exists and not already invoiced
        if self.down_payment > 0:
            existing_down_payment = self.env['account.move'].search([
                ('installment_plan_id', '=', self.id),
                ('is_down_payment_invoice', '=', True),
                ('state', '!=', 'cancel')
            ], limit=1)

            if existing_down_payment:
                skipped_count += 1
            else:
                try:
                    invoice = self._create_down_payment_invoice()
                    created_invoices |= invoice
                except Exception as e:
                    error_messages.append(f'Down Payment: {str(e)}')

        # 2. Create invoices for all payment structure lines (booking, construction, etc.)
        for payment_line in self.payment_structure_ids:
            # Skip if already has invoice
            if payment_line.invoice_id:
                skipped_count += 1
                continue

            try:
                invoice = self._create_payment_structure_invoice(payment_line)
                created_invoices |= invoice
                # Link invoice back to payment structure
                payment_line.write({'invoice_id': invoice.id})
            except Exception as e:
                error_messages.append(f'{payment_line.payment_type_name}: {str(e)}')

        # Build result message
        message_parts = []
        if created_invoices:
            message_parts.append(_('%d invoice(s) created successfully') % len(created_invoices))
        if skipped_count > 0:
            message_parts.append(_('%d payment(s) already invoiced (skipped)') % skipped_count)
        if error_messages:
            message_parts.append(_('Errors: %s') % ', '.join(error_messages))

        # Post message
        if created_invoices:
            # Draft invoices don't have name yet, use "Draft" as placeholder
            invoice_names = ', '.join([inv.name or 'Draft' for inv in created_invoices])
            self.message_post(
                body=_('%d payment invoice(s) created: %s') % (len(created_invoices), invoice_names),
                subject=_('Payment Invoices Created')
            )

        # Show result message
        if not created_invoices and not skipped_count:
            error_text = _('No payment structures configured or all already invoiced.')
            if error_messages:
                error_text += '\n\n' + '\n'.join(error_messages)
            raise UserError(error_text)

        # Force recompute smart button fields
        self._compute_down_payment_invoice()
        self._compute_invoice_count()

        # Return action to show created invoices
        if len(created_invoices) == 1:
            # Single invoice - open form view
            return {
                'type': 'ir.actions.act_window',
                'name': _('Created Invoice'),
                'res_model': 'account.move',
                'res_id': created_invoices.id,
                'view_mode': 'form',
                'target': 'current',
            }
        elif len(created_invoices) > 1:
            # Multiple invoices - open list view
            return {
                'type': 'ir.actions.act_window',
                'name': _('Created Invoices (%d)') % len(created_invoices),
                'res_model': 'account.move',
                'domain': [('id', 'in', created_invoices.ids)],
                'view_mode': 'list,form',
                'target': 'current',
                'context': {'create': False},
            }
        else:
            # Nothing created, but some skipped
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Invoice Creation Complete'),
                    'message': '\n'.join(message_parts),
                    'sticky': False,
                    'type': 'info',
                }
            }

    def action_create_all_installment_invoices(self):
        """Create invoices for all unpaid installments"""
        self.ensure_one()

        if self.state not in ['confirmed', 'in_progress']:
            raise UserError(_('Only confirmed installment plans can have invoices created.'))

        # Get unpaid schedules without invoices
        unpaid_schedules = self.installment_schedule_ids.filtered(
            lambda s: s.state != 'paid' and not s.invoice_id
        )

        if not unpaid_schedules:
            raise UserError(_('No unpaid installments found or all already have invoices.'))

        invoices = self.env['account.move']
        for schedule in unpaid_schedules:
            invoice = schedule._create_invoice()
            invoices |= invoice

        self.message_post(
            body=_('%d installment invoices created.') % len(invoices),
            subject=_('Installment Invoices Created')
        )

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Invoices'),
            'res_model': 'account.move',
            'domain': [('id', 'in', invoices.ids)],
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_view_documents(self):
        """Stub: provided by `installment_management_enterprise` bridge.

        On Community installs this raises so the user knows the Enterprise
        Documents module isn't available.
        """
        raise UserError(_(
            "Document folder management requires the Odoo Enterprise "
            "'Documents' module. Install 'installment_management_enterprise' "
            "to enable this feature."
        ))

    def action_request_signature(self):
        """Stub: provided by `installment_management_enterprise` bridge."""
        raise UserError(_(
            "Digital signature requires the Odoo Enterprise 'Sign' module. "
            "Install 'installment_management_enterprise' to enable this feature."
        ))

    def action_sync_payment_status(self):
        """
        Manual action to sync all installment schedules with their invoice payment status
        Useful when accountants reconcile payments from Accounting module
        """
        self.ensure_one()

        # Find all schedules with invoices that might need syncing
        schedules_to_sync = self.installment_schedule_ids.filtered(
            lambda s: s.invoice_id and s.state in ['pending', 'overdue', 'partial']
        )

        if not schedules_to_sync:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Sync Needed'),
                    'message': _('All installments are either already paid or have no invoices.'),
                    'type': 'info',
                    'sticky': False,
                }
            }

        synced_count = 0
        errors = []

        for schedule in schedules_to_sync:
            try:
                if schedule._sync_with_invoice_payment():
                    synced_count += 1
            except Exception as e:
                errors.append(f'Installment #{schedule.installment_number}: {str(e)}')

        # Build result message
        if synced_count > 0:
            message = _('Successfully synced %d installment(s) with invoice payment status.') % synced_count
            notification_type = 'success'
        else:
            message = _('No installments needed syncing.')
            notification_type = 'info'

        if errors:
            message += '\n\n' + _('Errors:') + '\n' + '\n'.join(errors[:3])
            if len(errors) > 3:
                message += '\n' + _('... and %d more errors') % (len(errors) - 3)
            notification_type = 'warning'

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Payment Status Sync'),
                'message': message,
                'type': notification_type,
                'sticky': True,
            }
        }

        # ==================== PRIVATE METHODS ====================

    # NOTE: _create_documents_folder is provided by
    # `installment_management_enterprise` when Odoo Documents is installed.

    def _create_or_update_payment_term(self):
        """
        Create or update Odoo payment term from installment plan

        NOTE: This payment term is created for REFERENCE ONLY
        - It documents the installment structure in Odoo's payment term format
        - It is NOT used on sales orders or invoices
        - All invoices use direct due dates (invoice_date_due) instead

        Why? Because payment terms don't support complex payment structures:
        - Booking money paid immediately
        - Down payment paid upfront
        - Construction payments at irregular intervals
        - Monthly installments with interest

        Payment terms expect all percentages to sum to 100% of ONE invoice,
        but we create MULTIPLE invoices with different purposes and amounts.
        """
        self.ensure_one()

        # Check if payment term already exists for this plan
        if self.payment_term_id:
            return self.payment_term_id

        # Search for existing payment term with same duration
        # Reuse if found to avoid duplicates
        existing_term = self.env['account.payment.term'].search([
            ('name', '=', f'Installment {self.installment_months}M'),
            ('company_id', '=', self.company_id.id),
        ], limit=1)

        if existing_term:
            # Reuse existing payment term
            self.write({'payment_term_id': existing_term.id})
            return existing_term

        # Create generic payment term name (no plan reference)
        term_name = f"Installment {self.installment_months}M"

        # Build payment term lines
        # Each line represents one installment payment
        term_lines = []

        # Calculate percentage per installment (must sum to exactly 100%)
        equal_percent = round(100.0 / self.installment_months, 2)
        total_percent = 0.0

        for i in range(self.installment_months):
            # Calculate days from invoice date to this installment's due date
            # For now, use simple month-based calculation
            days = (i + 1) * 30  # Approximate: 30 days per month

            # For the last line, use remaining percentage to ensure total = 100%
            if i == self.installment_months - 1:
                percent = round(100.0 - total_percent, 2)
            else:
                percent = equal_percent
                total_percent += percent

            term_lines.append((0, 0, {
                'value': 'percent',
                'value_amount': percent,
                'nb_days': days,
            }))

        # Create the payment term
        payment_term = self.env['account.payment.term'].create({
            'name': term_name,
            'note': f'Payment term for {self.installment_months} month installments\n'
                   f'Equal monthly payments over {self.installment_months} months',
            'line_ids': term_lines,
            'company_id': self.company_id.id,
        })

        # Link back to installment plan
        self.write({'payment_term_id': payment_term.id})

        return payment_term

    def _create_sale_order(self):
        """Create sales quotation from installment plan"""
        self.ensure_one()

        # Prepare order lines for products
        order_lines = []
        for line in self.product_line_ids:
            order_lines.append((0, 0, {
                'product_id': line.product_id.id,
                'product_uom_qty': line.quantity,
                'price_unit': line.price_unit,
                'tax_ids': [(6, 0, line.tax_ids.ids)],
            }))

        # Add installment interest charges as a separate line (if any interest)
        if self.total_interest > 0:
            # Find or create a service product for installment interest
            interest_product = self.env['product.product'].search([
                ('name', '=', 'Installment Interest Charges')
            ], limit=1)

            if not interest_product:
                # Get default product category
                default_categ = self.env['product.category'].search([], limit=1)
                if not default_categ:
                    # Create a default category if none exists
                    default_categ = self.env['product.category'].create({
                        'name': 'All'
                    })

                interest_product = self.env['product.product'].create({
                    'name': 'Installment Interest Charges',
                    'type': 'service',
                    'list_price': 0.0,
                    'invoice_policy': 'order',
                    'categ_id': default_categ.id,
                    'taxes_id': [(6, 0, [])],
                    'supplier_taxes_id': [(6, 0, [])],
                })

            # Add interest line
            order_lines.append((0, 0, {
                'product_id': interest_product.id,
                'name': f'Interest Charges ({self.interest_rate}% per annum over {self.installment_months} months)',
                'product_uom_qty': 1,
                'price_unit': self.total_interest,
                'tax_ids': [(6, 0, [])],  # No tax on interest
            }))

        # Subtract down payment if any (as a negative line)
        # Only in traditional mode — when use_payment_structure is True,
        # upfront payments are handled via the payment structure table.
        if not self.use_payment_structure and self.down_payment > 0:
            # Find or create down payment product
            down_payment_product = self.env['product.product'].search([
                ('name', '=', 'Down Payment Service')
            ], limit=1)

            if not down_payment_product:
                # Get default product category
                default_categ = self.env['product.category'].search([], limit=1)
                if not default_categ:
                    default_categ = self.env['product.category'].create({
                        'name': 'All'
                    })

                down_payment_product = self.env['product.product'].create({
                    'name': 'Down Payment Service',
                    'type': 'service',
                    'list_price': 0.0,
                    'invoice_policy': 'order',
                    'categ_id': default_categ.id,
                    'taxes_id': [(6, 0, [])],
                    'supplier_taxes_id': [(6, 0, [])],
                })

            # Add down payment as negative (deduction)
            order_lines.append((0, 0, {
                'product_id': down_payment_product.id,
                'name': f'Down Payment (Paid Separately)',
                'product_uom_qty': 1,
                'price_unit': -self.down_payment,  # Negative to subtract
                'tax_ids': [(6, 0, [])],  # No tax
            }))

        # Create sale order
        sale_order_vals = {
            'partner_id': self.partner_id.id,
            'user_id': self.user_id.id,
            'company_id': self.company_id.id,
            'order_line': order_lines,
            'payment_term_id': self.payment_term_id.id if self.payment_term_id else False,
            'note': f'Created from Installment Plan: {self.name}\n'
                    f'Payment Terms: {self.installment_months} monthly installments\n'
                    f'Monthly Payment: {self.monthly_installment} {self.currency_id.symbol}\n'
                    f'Interest Rate: {self.interest_rate}%\n'
                    f'Down Payment: {self.down_payment} {self.currency_id.symbol} (Paid Separately)\n'
                    f'Financed Amount: {self.financed_amount} {self.currency_id.symbol}\n'
                    f'Total Payable via Installments: {self.total_with_interest} {self.currency_id.symbol}',
        }
        if self.project_id and 'real_estate_project_id' in self.env['sale.order']._fields:
            sale_order_vals['real_estate_project_id'] = self.project_id.id

        sale_order = self.env['sale.order'].create(sale_order_vals)

        # Link the sales order back to this installment plan
        sale_order.write({'installment_plan_id': self.id})

        # Confirm the quotation
        sale_order.action_confirm()

        return sale_order

    def _generate_installment_schedule(self):
        """Generate installment schedule entries"""
        self.ensure_one()

        if self.installment_months <= 0:
            raise UserError(_('Invalid installment duration.'))

        schedule_vals = []
        billing_day = min(max(self.billing_date, 1), 28)

        # Calculate principal and interest for each installment
        remaining_principal = self.financed_amount
        scheduled_total = 0.0
        scheduled_principal = 0.0
        total_installment_payable = round(self.monthly_installment * self.installment_months, 2)

        for i in range(self.installment_months):
            # Calculate due date
            due_date = self.first_installment_date + relativedelta(months=i)
            is_last = i == self.installment_months - 1
            installment_amount = self.monthly_installment
            if is_last:
                installment_amount = round(total_installment_payable - scheduled_total, 2)

            # Calculate interest and principal portions
            if self.interest_type == 'reducing' and self.interest_rate > 0:
                monthly_rate = self.interest_rate / 100 / 12
                interest_amount = remaining_principal * monthly_rate
                principal_amount = installment_amount - interest_amount
                if is_last:
                    principal_amount = self.financed_amount - scheduled_principal
                    interest_amount = installment_amount - principal_amount
                remaining_principal -= principal_amount
            elif self.interest_type == 'flat' and self.interest_rate > 0:
                total_interest = self.financed_amount * (self.interest_rate / 100) * (self.installment_months / 12)
                interest_amount = total_interest / self.installment_months
                principal_amount = self.financed_amount / self.installment_months
                if is_last:
                    principal_amount = self.financed_amount - scheduled_principal
                    interest_amount = installment_amount - principal_amount
            else:
                interest_amount = 0.0
                principal_amount = installment_amount

            schedule_vals.append({
                'plan_id': self.id,
                'installment_number': i + 1,
                'due_date': due_date,
                'amount': installment_amount,
                'principal_amount': principal_amount,
                'interest_amount': interest_amount,
                'state': 'pending',
            })
            scheduled_total += installment_amount
            scheduled_principal += principal_amount

        # Create schedule records
        self.env['installment.schedule'].create(schedule_vals)

    def _send_confirmation_email(self):
        """Send confirmation email to customer"""
        self.ensure_one()

        template = self.env.ref('installment_management.email_template_installment_confirmation', False)
        if template:
            # Send email without logging the template in chatter
            template.with_context(mail_notify_author=True).send_mail(
                self.id,
                force_send=True,
                email_values={'body_html': template._render_field('body_html', [self.id])[self.id]}
            )
            # Post a clean message in chatter instead
            self.message_post(
                body=_('Confirmation email sent to customer: %s (%s) - Monthly Installment: %s%s') % (
                    self.partner_id.name,
                    self.partner_id.email,
                    self.currency_id.symbol,
                    f"{self.monthly_installment:,.2f}"
                ),
                subject=_('Confirmation Email Sent')
            )

        # ==================== CRON METHODS ====================

    @api.model
    def _cron_check_overdue_installments(self):
        """Cron job to check and update overdue installments"""
        today = fields.Date.today()

        overdue_schedules = self.env['installment.schedule'].search([
            ('state', '=', 'pending'),
            ('due_date', '<', today)
        ])

        if overdue_schedules:
            overdue_schedules.write({'state': 'overdue'})

            # Send reminder emails
            for schedule in overdue_schedules:
                schedule.plan_id.message_post(
                    body=_('Installment #%s is overdue. Due date was %s') % (
                        schedule.installment_number,
                        schedule.due_date.strftime('%Y-%m-%d')
                    ),
                    subject=_('Overdue Installment Alert'),
                    message_type='notification'
                )

    # NOTE: the old _cron_send_payment_reminders no-op was removed; reminders
    # are handled by installment.schedule.cron_send_payment_reminders
    # (data/installment_cron.xml → ir_cron_send_payment_reminders).

    def _snapshot_commission_structure(self):
        """Freeze the commission cascade (upline employees + their per-payment-type
        rates) as it stands at sale/confirmation time.

        Future installment commissions are then paid from this snapshot, so a
        later promotion or team transfer of any employee in the chain never
        changes the payout of a plan that was already sold.
        """
        self.ensure_one()
        if not self.employee_id or self.commission_structure_ids:
            return  # nothing to snapshot, or already frozen
        engine = self.env['mlm.commission.engine']
        Snap = self.env['installment.plan.commission.structure'].sudo()
        product = self.product_line_ids[:1].product_id if self.product_line_ids else None
        plan_project = self.project_id or None

        rows = []
        # Nearest-per-designation rule (same as investments): only the closest
        # upline employee of each designation is paid normal commission;
        # farther same-designation uplines, OR an upline whose own rank is
        # more junior than the person immediately below them (rank inversion
        # — see mlm.commission.engine.resolve_designation_winners), are
        # SKIPPED and become the Special Bonus pool.
        chain = engine._get_upline(self.employee_id)
        winners, skipped, seen_designations, blocker_by_designation = (
            engine.resolve_designation_winners(chain, self.project_id))
        skipped_candidates = [{
            'plan_id': self.id,
            'employee_id': employee.id,
            'designation_id': designation.id,
            'cascade_level': level,
            'blocker_employee_id': blocker_employee.id,
            'reason_type': reason_type,
        } for level, employee, designation, blocker_employee, reason_type in skipped]
        for level, employee, designation, rule in winners:
            # Freeze the best-matching rate for every payment type this rule covers.
            for code in set(rule.commission_line_ids.mapped('payment_type_id.code')):
                if not code:
                    continue
                line = rule.get_commission_line(code, product=product, plan_project=plan_project)
                if not line:
                    continue
                rows.append({
                    'plan_id': self.id,
                    'cascade_level': level,
                    'employee_id': employee.id,
                    'designation_id': designation.id,
                    'payment_type_id': line.payment_type_id.id,
                    'rate_type': line.rate_type,
                    'rate': line.rate,
                    'flat_amount': line.flat_amount,
                    'company_id': self.company_id.id,
                    'currency_id': self.currency_id.id,
                })
        # Direct-sale designation stacking: if the salesperson's own org
        # downline includes a designation that never actually appears
        # anywhere in THIS plan's referral chain (nobody at that rank took
        # part — they closed it personally), that designation's commission
        # has no one to pay. Fold it onto the salesperson instead of leaving
        # it unclaimed. Same rule as the investment side.
        def _stack_row_vals(employee, cascade_level, designation, line):
            return {
                'plan_id': self.id,
                'cascade_level': cascade_level,
                'employee_id': employee.id,
                'designation_id': designation.id,
                'payment_type_id': line.payment_type_id.id,
                'rate_type': line.rate_type,
                'rate': line.rate,
                'flat_amount': line.flat_amount,
                'company_id': self.company_id.id,
                'currency_id': self.currency_id.id,
            }

        # Where does a stacked/bridged designation's commission actually go?
        # Plans have no upfront Company/Agency/Administration split like
        # investments do, so anything other than 'employee' means it is
        # simply never created as a commission — it stays as ordinary
        # company revenue automatically, no adjustment record needed.
        destination = self._get_skipped_designation_destination()

        stacked = engine._get_stackable_designation_lines(
            self.employee_id, self.project_id, product, seen_designations)
        if destination == 'employee':
            for designation, line in stacked:
                rows.append(_stack_row_vals(self.employee_id, 0, designation, line))

        # Hierarchy-level-gap stacking (same rule as the investment side —
        # see mlm.commission.engine): a designation that sits numerically
        # between two directly-linked people in this plan's actual chain,
        # but nobody occupies that exact link, is folded onto the senior
        # party who bridges the gap (when routed to Employee).
        level_by_employee = {emp.id: lvl for lvl, emp in chain}
        level_gap_stacked = engine.get_level_gap_stacked_lines(
            chain, seen_designations, blocker_by_designation, self.project_id, product)
        if destination == 'employee':
            for bridging_employee, designation, line in level_gap_stacked:
                rows.append(_stack_row_vals(
                    bridging_employee, level_by_employee.get(bridging_employee.id, 0), designation, line))

        # Extra Commission (v19.0.2.1.22): a personal, per-employee override,
        # independent of designation/project rules — see the investment side
        # for the full rationale. Plans have no renewal concept, so this
        # applies once per payment-type stream already active on this plan
        # (whatever codes normal designation commission is using), not
        # repeated per scope like the investment side's INVEST_TRAIL.
        extra_recipients = []
        used_payment_type_ids = {row['payment_type_id'] for row in rows}
        if used_payment_type_ids:
            for level, employee in chain:
                if not employee.extra_commission_percent:
                    continue
                # v19.0.2.1.32: Extra Commission is only ever paid to
                # Recipients — never to the entitled employee themselves. No
                # recipient lines configured means nothing is paid for this
                # employee on this plan (see investment_record.py's identical
                # branch for the full rationale).
                recipient_lines = employee.extra_commission_line_ids
                if not recipient_lines:
                    continue
                for payment_type_id in used_payment_type_ids:
                    for line in recipient_lines:
                        rows.append({
                            'plan_id': self.id,
                            'cascade_level': level,
                            'employee_id': line.employee_id.id,
                            'source_employee_id': employee.id,
                            'designation_id': line.employee_id.job_id.id,
                            'payment_type_id': payment_type_id,
                            'rate_type': 'percent',
                            'rate': line.percent,
                            'is_extra_commission': True,
                            'company_id': self.company_id.id,
                            'currency_id': self.currency_id.id,
                        })
                extra_recipients.append(employee)

        if rows:
            Snap.create(rows)
            self.message_post(
                body=_('Commission structure frozen at sale: %d rate(s) across %d upline level(s). '
                       'Future commissions use these rates regardless of later promotions.')
                     % (len(rows), len({r["cascade_level"] for r in rows})),
                subject=_('Commission Structure Snapshot'),
            )
        if stacked:
            names = ', '.join(sorted({d.display_name for d, _l in stacked}))
            if destination == 'employee':
                self.message_post(body=_(
                    'Direct-sale stacking: %(seller)s personally closed this sale, and their '
                    'own downline designation(s) %(names)s never appear in the referral '
                    'chain. That commission is folded onto %(seller)s instead of going '
                    'unclaimed.'
                ) % {'seller': self.employee_id.display_name, 'names': names})
            else:
                self.message_post(body=_(
                    'Direct-sale stacking: %(seller)s personally closed this sale, and their '
                    'own downline designation(s) %(names)s never appear in the referral '
                    'chain. Per the Skipped Designation Destination setting, that '
                    'commission is not paid out — it stays as ordinary company revenue.'
                ) % {'seller': self.employee_id.display_name, 'names': names})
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
                    'Hierarchy-level-gap stacking: nobody in this plan\'s actual referral chain '
                    'occupies these rank(s), so their commission is folded onto whoever directly '
                    'bridges the gap instead of going unclaimed:<br/>%s'
                ) % '<br/>'.join(lines))
            else:
                all_names = sorted({n for names in by_bridge.values() for n in names})
                self.message_post(body=_(
                    'Hierarchy-level-gap stacking: nobody in this plan\'s actual referral chain '
                    'occupies rank(s) %(names)s. Per the Skipped Designation Destination '
                    'setting, that commission is not paid out — it stays as ordinary company '
                    'revenue.'
                ) % {'names': ', '.join(all_names)})
        if extra_recipients:
            names = ', '.join(sorted(
                '%s (%.2f%%)' % (e.display_name, e.extra_commission_percent) for e in extra_recipients
            ))
            self.message_post(body=_(
                'Extra Commission: %(names)s — personal commission override(s), paid IN '
                'ADDITION to whatever else they earn on this sale.'
            ) % {'names': names})
        if skipped_candidates and not self.sb_candidate_ids:
            self.env['installment.plan.sb.candidate'].sudo().create(skipped_candidates)
            self.message_post(body=_(
                '%(count)d upline employee(s) were skipped from normal commission '
                '(a nearer same-designation employee was paid) and are now eligible '
                'for Special Bonus.'
            ) % {'count': len(skipped_candidates)})

    def _record_company_earnings(self):
        """Log the company's earning for each product on this plan (Company tab)."""
        self.ensure_one()
        Earn = self.env['installment.company.earning']
        for line in self.product_line_ids:
            tmpl = line.product_id.product_tmpl_id
            if tmpl and tmpl.company_earn_per_unit:
                Earn._log_earning(
                    tmpl, line.quantity, partner=self.partner_id,
                    plan=self, source='installment',
                )

    # ========================================
    # COMMISSION CALCULATION METHODS
    # ========================================

    def _generate_forecast_commissions(self):
        """Create commission records in 'forecast' state at plan confirmation.

        These are plan-level estimates before any invoices are raised.
        They advance to 'new' when the first invoice is confirmed, then follow
        the normal pending → approved → paid lifecycle.
        """
        self.ensure_one()
        if not self.employee_id or not self.employee_id.enable_commission:
            return

        # Skip if forecast commissions already exist for this plan
        existing = self.env['commission.record'].search_count([
            ('installment_plan_id', '=', self.id),
            ('state', '=', 'forecast'),
        ])
        if existing:
            return

        config = self.env['commission.config'].get_active_config()
        base_amount = self._get_total_base_amount(
            config.commission_base if config else 'revenue'
        )

        created = self.env['mlm.commission.engine'].cascade_for_sale(
            self, 'INSTALL', base_amount
        )
        if created:
            # Engine creates in 'pending' — downgrade to 'forecast'
            created.write({'state': 'forecast'})
            self.message_post(
                body=_('Forecast commissions created for %d person(s) based on plan total.')
                     % len(created),
                subject=_('Forecast Commissions Created')
            )

    def _generate_commission_records(self):
        """
        Generate commission records for this installment plan
        Called when plan is confirmed (DEPRECATED - now manual only)
        """
        self.ensure_one()
        # Commission generation is now manual only via button or cron.
        # Kept for backward compatibility; intentionally a no-op.

    def _generate_commission_for_invoice(self, invoice, payment_structure=None, schedule=None):
        """
        Generate commission records for a specific invoice payment.

        :param invoice: account.move record (the paid invoice)
        :param payment_structure: installment.payment.structure record (if applicable)
        :param schedule: installment.schedule record (if this is a monthly installment invoice)
        """
        self.ensure_one()

        # Auto-detect linked installment schedule from invoice if not passed
        if not schedule and invoice.installment_schedule_id:
            schedule = invoice.installment_schedule_id

        # Check if employee is set and commission enabled
        if not self.employee_id or not self.employee_id.enable_commission:
            return

        # Get commission configuration
        config = self.env['commission.config'].get_active_config()
        if not config:
            return

        # Get commission method
        method = config.commission_method

        if method == 'hierarchy' or method == 'mixed':
            # Generate hierarchical commissions (most common)
            self._calculate_hierarchical_commission_for_invoice(invoice, payment_structure, schedule=schedule)

        if method == 'product' or method == 'mixed':
            # Could add product-based commission here if needed
            pass

    def _calculate_hierarchical_commission_for_invoice(self, invoice, payment_structure=None, schedule=None):
        """Generate commission records for an invoice via the unified MLM engine."""
        self.ensure_one()
        config = self.env['commission.config'].get_active_config()

        if not config or not config.enable_hierarchical:
            return

        # Resolve payment-type code from payment structure, invoice flags, or schedule.
        payment_type_code = 'INSTALL'
        if payment_structure and payment_structure.payment_type_id:
            payment_type_code = payment_structure.payment_type_id.code or 'INSTALL'
        elif invoice.is_down_payment_invoice:
            payment_type_code = 'DOWN'

        base_amount = invoice.amount_untaxed or invoice.amount_total

        engine = self.env['mlm.commission.engine']
        created = engine.cascade_for_sale(self, payment_type_code, base_amount, schedule=schedule)

        # Link commissions back to this invoice (sale_order_id and installment_schedule_id
        # are already set inside cascade_for_sale via the vals dict)
        if created:
            created.write({'invoice_id': invoice.id})

        # In-charge pool on the same payment (frozen plan rate, split among
        # the plan's in-charge lines).
        self._cascade_incharge_for_payment(base_amount, invoice=invoice, schedule=schedule)
        # Special Bonus pool on the same payment (skipped same-designation
        # uplines). Undistributed part stays with the company.
        self._cascade_sb_for_payment(base_amount, invoice=invoice, schedule=schedule)
        return

    def _calculate_product_commission(self):
        """Calculate product-based commission"""
        self.ensure_one()
        config = self.env['commission.config'].get_active_config()

        for line in self.product_line_ids:
            # Find product commission rate
            rate_record = self.env['commission.rate.product'].search([
                ('product_id', '=', line.product_id.id),
                ('active', '=', True),
                ('company_id', '=', self.company_id.id),
            ], limit=1)

            if not rate_record:
                continue

            # Calculate base amount (revenue or profit)
            base_amount = self._get_base_amount_for_line(line, config.commission_base)

            # Get commission rate (fixed or percentage)
            if rate_record.use_fixed:
                commission_amount = rate_record.fixed_amount
            else:
                commission_amount = base_amount * (rate_record.commission_rate / 100.0)

            if commission_amount > 0:
                # Create commission record
                self._create_commission_record(
                    employee=self.employee_id,
                    commission_type='product',
                    base_amount=base_amount,
                    commission_rate=rate_record.commission_rate,
                    commission_amount=commission_amount,
                    product=line.product_id,
                    calculation_details=f'Product-based commission: {line.product_id.name} at {rate_record.commission_rate}%'
                )

    def _calculate_category_commission(self):
        """Calculate category-based commission"""
        self.ensure_one()
        config = self.env['commission.config'].get_active_config()

        for line in self.product_line_ids:
            # Find category commission rate
            rate_record = self.env['commission.rate.category'].search([
                ('categ_id', '=', line.product_id.categ_id.id),
                ('active', '=', True),
                ('company_id', '=', self.company_id.id),
            ], limit=1)

            if not rate_record:
                continue

            # Calculate base amount (revenue or profit)
            base_amount = self._get_base_amount_for_line(line, config.commission_base)

            # Calculate commission
            commission_amount = base_amount * (rate_record.commission_rate / 100.0)

            if commission_amount > 0:
                # Create commission record
                self._create_commission_record(
                    employee=self.employee_id,
                    commission_type='category',
                    base_amount=base_amount,
                    commission_rate=rate_record.commission_rate,
                    commission_amount=commission_amount,
                    product=line.product_id,
                    product_category=line.product_id.categ_id,
                    calculation_details=f'Category-based commission: {line.product_id.categ_id.name} at {rate_record.commission_rate}%'
                )

    def _calculate_hierarchical_commission(self):
        """Generate hierarchical commissions for the whole plan via the MLM engine.

        Cascades the plan total as a single 'INSTALL' stream payment. For
        per-payment-type accuracy, prefer the per-invoice flow which receives
        the actual payment_type code.
        """
        self.ensure_one()
        config = self.env['commission.config'].get_active_config()
        if not config or not config.enable_hierarchical:
            return
        base_amount = self._get_total_base_amount(config.commission_base)
        self.env['mlm.commission.engine'].cascade_for_sale(self, 'INSTALL', base_amount)

    def _get_total_base_amount(self, base_type):
        """Calculate total base amount for commission (revenue or profit)"""
        self.ensure_one()

        if base_type == 'revenue':
            return self.total_amount
        else:  # profit
            # Calculate profit = revenue - cost
            total_cost = sum(line.product_id.standard_price * line.quantity for line in self.product_line_ids)
            return self.total_amount - total_cost

    def _get_base_amount_for_line(self, line, base_type):
        """Calculate base amount for a product line (revenue or profit)"""
        if base_type == 'revenue':
            return line.price_subtotal
        else:  # profit
            cost = line.product_id.standard_price * line.quantity
            return line.price_subtotal - cost

    def _create_commission_record(self, employee, commission_type, base_amount, commission_rate,
                                  commission_amount, product=None, product_category=None,
                                  hierarchy_level=None, is_direct_sale=False, sales_employee=None,
                                  calculation_details='', invoice=None, installment_schedule=None):
        """Create a commission record"""
        config = self.env['commission.config'].get_active_config()

        hierarchy_level_name = ''
        direct_sales_boost = 0.0

        values = {
            'employee_id': employee.id,
            'installment_plan_id': self.id,
            'sale_order_id': self.sale_order_id.id if self.sale_order_id else False,
            'partner_id': self.partner_id.id,
            'commission_type': commission_type,
            'base_amount': base_amount,
            'commission_rate': commission_rate,
            'commission_amount': commission_amount,
            'calculation_method': config.commission_base,
            'calculation_details': calculation_details,
            'hierarchy_level': hierarchy_level or 0,
            'hierarchy_level_name': hierarchy_level_name,
            'is_direct_sale': is_direct_sale,
            'direct_sales_boost': direct_sales_boost,
            'sales_employee_id': sales_employee.id if sales_employee else False,
            'invoice_id': invoice.id if invoice else False,
            'installment_schedule_id': installment_schedule.id if installment_schedule else False,
            'state': 'pending',
            'date': fields.Date.today(),
        }

        if product:
            values['product_id'] = product.id
        if product_category:
            values['product_category_id'] = product_category.id

        commission = self.env['commission.record'].create(values)

        # Post message in installment plan
        self.message_post(
            body=_('Commission record created for %s: %s %s (Rate: %s%%)') % (
                employee.name,
                commission_amount,
                self.currency_id.symbol,
                commission_rate
            )
        )

        return commission

    def _send_commission_sms(self, employee, commission_amount):
        """Send SMS notification to employee about commission earned"""
        phone = employee.mobile_phone or employee.work_phone
        if not phone:
            return

        message = f"Dear {employee.name}, You have earned a commission of {commission_amount} {self.currency_id.symbol} from sale {self.name}. Congratulations!"

        # Send SMS (placeholder - implement actual SMS gateway)
        # self.env['sms.api'].send_sms(phone, message)

        # Log SMS
        # In Odoo 19, use work_contact_id or user_partner_id instead of address_home_id
        partner_id = False
        if employee.work_contact_id:
            partner_id = employee.work_contact_id.id
        elif employee.user_partner_id:
            partner_id = employee.user_partner_id.id

        self.env['installment.sms.log'].create({
            'partner_id': partner_id,
            'phone_number': phone,
            'message': message,
            'sms_type': 'commission_earned',
            'state': 'sent',
        })

    def action_send_portal_invitation(self):
        """Simple one-click button to send portal invitation SMS to customer and/or employee"""
        self.ensure_one()

        sent_to = []
        errors = []

        # Check and send to customer
        if self.partner_id:
            # Check if customer has portal access
            has_portal = bool(self.partner_id.user_ids.filtered(lambda u: u.has_group('base.group_portal')))

            if not has_portal:
                if self.partner_id.phone:
                    try:
                        # Create portal if doesn't exist
                        self.partner_id._create_portal_user_auto(source='customer')
                        # Send SMS
                        self.partner_id._send_portal_invitation_sms()
                        sent_to.append(self.partner_id.name)
                    except Exception as e:
                        errors.append(f"Customer {self.partner_id.name}: {str(e)}")
                else:
                    errors.append(f"Customer {self.partner_id.name} has no phone number")

        # Check and send to employee
        if self.employee_id:
            employee_partner = False
            if self.employee_id.work_contact_id:
                employee_partner = self.employee_id.work_contact_id
            elif self.employee_id.user_partner_id:
                employee_partner = self.employee_id.user_partner_id

            if employee_partner:
                has_portal = bool(employee_partner.user_ids.filtered(lambda u: u.has_group('base.group_portal')))

                if not has_portal:
                    phone = employee_partner.phone or self.employee_id.mobile_phone
                    if phone:
                        try:
                            # Update phone if needed
                            if not employee_partner.phone and self.employee_id.mobile_phone:
                                employee_partner.phone = self.employee_id.mobile_phone
                            # Create portal if doesn't exist
                            employee_partner._create_portal_user_auto(source='employee')
                            # Send SMS
                            employee_partner._send_portal_invitation_sms()
                            sent_to.append(self.employee_id.name)
                        except Exception as e:
                            errors.append(f"Employee {self.employee_id.name}: {str(e)}")
                    else:
                        errors.append(f"Employee {self.employee_id.name} has no phone number")

        # Show result message
        if sent_to and not errors:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('SMS Sent Successfully!'),
                    'message': _('Portal invitation SMS sent to: %s') % ', '.join(sent_to),
                    'type': 'success',
                    'sticky': False,
                }
            }
        elif sent_to and errors:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Partially Sent'),
                    'message': _('Sent to: %s\n\nErrors:\n%s') % (', '.join(sent_to), '\n'.join(errors)),
                    'type': 'warning',
                    'sticky': True,
                }
            }
        elif errors and not sent_to:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Cannot Send SMS'),
                    'message': _('Errors:\n%s') % '\n'.join(errors),
                    'type': 'danger',
                    'sticky': True,
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Already Registered'),
                    'message': _('Customer and employee already have portal access.'),
                    'type': 'info',
                    'sticky': False,
                }
            }
