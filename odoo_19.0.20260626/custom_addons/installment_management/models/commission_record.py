# -*- coding: utf-8 -*-

import logging

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

# v19.0.2.1.33: which stream_type values belong to which of the 4 balance
# categories an employee's commission can be split into for tracking and
# per-category withdrawal (see commission.withdrawal.balance_category and
# hr.employee's commission_balance_* fields). Every stream_type value above
# must appear in exactly one bucket here.
BALANCE_CATEGORY_STREAM_TYPES = {
    'direct': ('booking', 'down', 'installment', 'referral',
               'invest_sale', 'invest_renewal', 'royalty', 'legacy'),
    'incharge': ('incharge',),
    'special_bonus': ('special_bonus',),
    'extra_commission': ('extra_commission',),
}


class CommissionRecord(models.Model):
    """Commission Record - Track all commission earned by employees"""
    _name = 'commission.record'
    _check_company_auto = True   # v19.0.2.1.94: refuse cross-company references
    _description = 'Commission Record'
    _order = 'date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    _employee_state_idx = models.Index('(employee_id, state)')
    # v19.0.2.2.1: three foreign keys and `state` had no index at all, and
    # this table is 571,750 rows. Measured on odoo192 before adding them:
    # 12,875 sequential scans had read 3.55 BILLION rows, 275,822 per scan.
    # Counting one customer's commissions went from a full-table scan to
    # 0.226ms; grouping by state from a scan to a parallel index-only scan.
    _withdrawal_id_idx = models.Index('(withdrawal_id)')
    _partner_id_idx = models.Index('(partner_id)')
    _state_idx = models.Index('(state)')
    _plan_state_idx = models.Index('(installment_plan_id, state)')

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    date = fields.Date(string='Commission Date', required=True, default=fields.Date.today, tracking=True)

    # Employee Information
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        tracking=True,
        help='Employee who earned this commission. Empty for partner/investor royalty payouts.',
        check_company=True,
    )
    department_id = fields.Many2one(
        related='employee_id.department_id',
        string='Department',
        store=True
    )
    job_id = fields.Many2one(
        related='employee_id.job_id',
        string='Job Position',
        store=True
    )

    # Sale Information
    installment_plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        tracking=True
    )
    sale_order_id = fields.Many2one(
        'sale.order',
        string='Sales Order',
        tracking=True
    )
    invoice_id = fields.Many2one(
        'account.move',
        string='Invoice',
        tracking=True,
        help='Invoice that triggered this commission (Booking Money, Down Payment, Installment, etc.)'
    )
    installment_schedule_id = fields.Many2one(
        'installment.schedule',
        string='Installment Schedule',
        tracking=True,
        help='Specific installment schedule if commission is for monthly installment payment'
    )
    partner_customer_id = fields.Char(
        string='Customer ID', related='partner_id.maryland_customer_id',
        store=True, index=True, readonly=True,
        help='A2Z customer ID of the customer/investor on this commission or '
             'royalty row, so it can be searched by the same ID used elsewhere.')

    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        compute='_compute_partner_id',
        store=True,
        readonly=False,
    )

    # Product Information (for product-based commission)
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        help='Product for which commission is calculated (if product-based)'
    )
    product_category_id = fields.Many2one(
        'product.category',
        string='Product Category',
        help='Product category (if category-based commission)'
    )

    # Commission Calculation
    commission_type = fields.Selection([
        ('direct', 'Direct Sales'),
        ('investor_royalty', 'Investor Royalty'),
        ('hierarchy', 'Hierarchical Commission'),
        ('incharge', 'In-Charge Commission'),
        ('sb_bonus', 'SB Bonus'),
        ('extra', 'Extra Commission'),
        ('product', 'Product-Based Commission'),
        ('category', 'Category-Based Commission'),
        ('group', 'Group Commission'),
        ('mixed', 'Mixed Commission'),
    ], string='Commission Type', required=True, tracking=True)

    hierarchy_level = fields.Integer(
        string='Hierarchy Level',
        help='Level in hierarchy (1=Direct Sale, 2=Immediate Manager, 3=Senior Manager, etc.)'
    )
    hierarchy_level_name = fields.Char(
        string='Level Name',
        help='Name of hierarchy level (e.g., SM, ASM, Manager, GM, CEO)'
    )

    # The A2Z mother software classified every commission 29 ways in
    # `agentcommission.xdoctype` — Installment SB Bonus, Down Payment Company
    # Bonus, Booking Extra Rest Of Money, and so on. `stream_type` above comes
    # from `xcomtype`, which has only five values, so migrating that alone kept
    # every taka and lost the reason for it: SB Bonus and Company Bonus became
    # indistinguishable from ordinary installment commission. This holds the
    # original classification verbatim so those questions stay answerable.
    legacy_doctype = fields.Char(
        string='Legacy Commission Type',
        index=True,
        help="The mother software's own `xdoctype` for this commission, "
             "kept verbatim. Empty for commissions created in Odoo."
    )

    # Amounts
    base_amount = fields.Monetary(
        string='Base Amount',
        required=True,
        currency_field='currency_id',
        help='Base amount used for commission calculation (Revenue or Profit)'
    )
    commission_rate = fields.Float(
        string='Commission Rate (%)',
        required=True,
        digits='Product Price',
        help='Commission percentage applied'
    )
    commission_amount = fields.Monetary(
        string='Commission Amount',
        required=True,
        currency_field='currency_id',
        tracking=True,
        help='Actual commission earned (GROSS, before the agency deduction).'
    )

    # Agency deduction — frozen at the moment this commission is earned
    # (project > product > system default, resolved once at create time).
    # A later config change never touches already-earned commissions.
    deduction_percent = fields.Float(
        string='Agency Deduction %',
        digits='Commission Rate',
        readonly=True,
        help='Percentage retained from this commission, frozen when it was earned.',
    )
    deduction_amount = fields.Monetary(
        string='Agency Deduction',
        currency_field='currency_id',
        readonly=True,
        help='commission_amount × deduction_percent / 100, frozen when earned.',
    )
    administration_deduction_percent = fields.Float(
        string='Administration Deduction %',
        digits='Commission Rate',
        readonly=True,
        help='Percentage retained for Administration from this commission, frozen '
             'when it was earned (project > product > system default, same '
             'mechanism as the Agency Deduction above).',
    )
    administration_deduction_amount = fields.Monetary(
        string='Administration Deduction',
        currency_field='currency_id',
        readonly=True,
        help='commission_amount × administration_deduction_percent / 100, frozen when earned.',
    )
    net_amount = fields.Monetary(
        string='Net Payable',
        currency_field='currency_id',
        readonly=True,
        help='commission_amount − deduction_amount − administration_deduction_amount. '
             'This is what the employee/upline actually receives.',
    )

    # Calculation Details
    calculation_method = fields.Selection([
        ('revenue', 'Revenue-Based'),
        ('profit', 'Profit-Based'),
    ], string='Calculation Method')
    calculation_details = fields.Text(
        string='Calculation Details',
        help='Detailed explanation of how commission was calculated'
    )

    # Direct Sales Information
    is_direct_sale = fields.Boolean(
        string='Direct Sale',
        default=False,
        help='True if this employee made the direct sale'
    )
    direct_sales_boost = fields.Float(
        string='Direct Sales Boost (%)',
        help='Additional percentage for direct sales'
    )

    # Related Employees (for hierarchical commission)
    sales_employee_id = fields.Many2one(
        'hr.employee',
        string='Sales Representative',
        help='Employee who made the actual sale (for hierarchical commission)'
    )

    # Status
    state = fields.Selection([
        ('forecast', 'Forecast'),
        ('new', 'New'),
        ('pending', 'Pending'),
        # A renewal-year commission whose year is PARTIALLY royalty-paid
        # (e.g. 1 of 2 periods posted). Behaves like Pending everywhere
        # (not withdrawable, approvable only when the year completes) — it
        # exists so the admin can SEE the year progressing.
        ('partial', 'Partial'),
        ('approved', 'Approved'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='pending', required=True, tracking=True)
    active = fields.Boolean(
        default=True,
        help='Archive paid or cancelled commission history without deleting its audit links.',
    )

    # Withdrawal Information
    withdrawal_id = fields.Many2one(
        'commission.withdrawal',
        string='Withdrawal',
        readonly=True,
        help='Withdrawal request this commission is part of'
    )
    is_withdrawn = fields.Boolean(
        string='Withdrawn',
        compute='_compute_is_withdrawn',
        store=True
    )
    withdrawal_date = fields.Date(
        string='Withdrawal Date',
        related='withdrawal_id.payment_date',
        store=True
    )

    # Notes
    notes = fields.Text(string='Notes')

    # System Fields
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )

    # Phase A: Project linkage
    project_id = fields.Many2one(
        'project.project',
        string='Project',
        index=True,
        help='Real-estate / investment project this commission relates to.',
        check_company=True,
    )

    # Phase B: Multi-stream MLM commission
    stream_type = fields.Selection([
        ('booking', 'Booking Money'),
        ('down', 'Down Payment'),
        ('installment', 'Installment'),
        ('referral', 'Referral (Investor)'),
        ('invest_sale', 'Investment Sale'),
        ('invest_renewal', 'Renewal (Investment)'),
        ('incharge', 'In-charge'),
        ('special_bonus', 'Special Bonus (SB)'),
        ('extra_commission', 'Extra Commission'),
        ('royalty', 'Royalty (Investor)'),
        ('legacy', 'Legacy / Single-rate'),
    ], string='Stream', default='legacy', index=True,
        help='Which payment stream funded this commission.')

    designation_level = fields.Many2one(
        'hr.job',
        string='Designation at Time of Earn',
        help='Employee designation (Job Position) when this commission was generated. '
             'Useful for retro audits when employee gets promoted.',
    )

    extra_commission_source_employee_id = fields.Many2one(
        'hr.employee', string='Extra Commission Entitled To',
        help='Extra Commission rows only (v19.0.2.1.29). Whose personal Extra '
             'Commission %% entitlement produced this row — may differ from '
             '``employee_id`` (who was actually paid) when that employee has '
             'Extra Commission Recipients configured. Audit trail only.',
    )

    cascade_level = fields.Integer(
        string='Cascade Level',
        default=0,
        help='0 = direct salesperson; 1 = their manager; 2 = manager-of-manager; ...',
    )

    investment_record_id = fields.Many2one(
        'investment.record',
        string='Source Investment',
        ondelete='set null',
        index=True,
        help='Set when this commission originated from an investor (referral or royalty).',
    )

    investment_voucher = fields.Char(
        string='A2Z Invoice', related='investment_record_id.maryland_voucher',
        store=True, index=True, readonly=True,
        help='Invoice/voucher of the investment this came from, so it can be '
             'found by the same number used everywhere else.')

    royalty_line_id = fields.Many2one(
        'investment.royalty.line',
        string='Source Royalty Line',
        ondelete='set null',
        index=True,
    )

    renewal_line_id = fields.Many2one(
        'investment.renewal.line',
        string='Source Renewal Line',
        ondelete='set null',
        index=True,
    )

    # Who sold the investment this row came from. Needed on the Investor
    # Royalty page (the owner asked for "refered by" there) and useful as a
    # group-by everywhere else; stored so it can be grouped/filtered on.
    investment_referrer_id = fields.Many2one(
        'hr.employee',
        related='investment_record_id.referrer_employee_id',
        string='Referred By', store=True, index=True,
    )

    # ── Reporting helpers: "which year does THIS commission mature?" ───────
    # Stored so they can be grouped and filtered on directly in the list /
    # pivot, which is the whole point (an admin wants "all SB for project X
    # maturing in 2028"). Resolved from the most specific source available:
    # the renewal/royalty year this commission belongs to, falling back to
    # the investment's own maturity date.
    maturity_date = fields.Date(
        string='Maturity Date',
        compute='_compute_maturity_fields', store=True, index=True,
        help='When the year this commission belongs to matures.',
    )
    maturity_year = fields.Char(
        string='Maturity Year',
        compute='_compute_maturity_fields', store=True, index=True,
        help='Calendar year of the maturity date — group or filter by it.',
    )
    investment_year_number = fields.Integer(
        string='Investment Year #',
        compute='_compute_maturity_fields', store=True,
        help='Which year of the investment tenure this commission belongs to '
             '(0 = paid up-front at funding).',
    )

    @api.depends('renewal_line_id', 'renewal_line_id.due_date', 'renewal_line_id.year_number',
                 'royalty_line_id', 'royalty_line_id.due_date', 'royalty_line_id.year_number',
                 'investment_record_id', 'investment_record_id.end_date')
    def _compute_maturity_fields(self):
        for record in self:
            due = False
            year_no = 0
            if record.renewal_line_id:
                due = record.renewal_line_id.due_date
                year_no = record.renewal_line_id.year_number or 0
            elif record.royalty_line_id:
                due = record.royalty_line_id.due_date
                year_no = record.royalty_line_id.year_number or 0
            elif record.investment_record_id:
                due = record.investment_record_id.end_date
            record.maturity_date = due or False
            record.maturity_year = str(due.year) if due else False
            record.investment_year_number = year_no

    funding_source = fields.Selection([
        ('normal', 'Normal Commission Expense'),
        ('unallocated_incharge', 'Reserved In-charge Liability'),
    ], string='Funding Source', default='normal', readonly=True, copy=False,
        help='Reserved In-charge Liability means the amount was already recognized as a liability at funding; payout debits the payable account instead of creating commission expense again.')
    incharge_pool_allocation_id = fields.Many2one(
        'investment.incharge.pool.allocation', string='In-charge Pool Allocation',
        readonly=True, copy=False, ondelete='restrict', index=True,
    )
    balance_adjustment_id = fields.Many2one(
        'commission.balance.adjustment',
        string='Recovered By Adjustment',
        readonly=True,
        copy=False,
        index=True,
        help='Set when this commission was consumed by a balance adjustment (loan/'
             'purchase recovery) instead of being paid out through a withdrawal.',
    )

    @api.depends('installment_plan_id.partner_id', 'investment_record_id.partner_id')
    def _compute_partner_id(self):
        for record in self:
            if record.installment_plan_id:
                record.partner_id = record.installment_plan_id.partner_id
            elif record.investment_record_id:
                record.partner_id = record.investment_record_id.partner_id
            else:
                record.partner_id = record.partner_id

    @api.model
    def _resolve_commission_deduction_percent(self, project=None, product_tmpl=None):
        """Agency retention percent: project overrides product overrides the
        system-wide default (Settings > Installment Management)."""
        if project and project.commission_deduction_percent:
            return project.commission_deduction_percent
        if product_tmpl and product_tmpl.commission_deduction_percent:
            return product_tmpl.commission_deduction_percent
        return float(self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.commission_deduction_percent', '12.5'
        ) or 0.0)

    @api.model
    def _resolve_administration_deduction_percent(self, project=None, product_tmpl=None):
        """Administration retention percent: project overrides product overrides
        the system-wide default. Same resolution order as the Company
        deduction above, and independent of it — both are taken from the same
        gross commission_amount, not stacked on each other."""
        if project and project.administration_deduction_percent:
            return project.administration_deduction_percent
        if product_tmpl and product_tmpl.administration_deduction_percent:
            return product_tmpl.administration_deduction_percent
        return float(self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.administration_deduction_percent', '0.0'
        ) or 0.0)

    # Rounding policy (QA BUG_015): the agency deduction is rounded PER
    # COMMISSION RECORD (currency rounding on each record's gross), because
    # every record is a separately payable amount to a specific employee.
    # Summed deductions can therefore differ from "12.5% of the summed gross"
    # by a few cents — same behaviour as per-line tax rounding on invoices.
    # The Administration deduction follows the identical per-record policy.
    def _recompute_deduction_amounts(self):
        """Recompute deduction_amount/administration_deduction_amount/net_amount
        from the CURRENT commission_amount using the FROZEN deduction percents —
        used when commission_amount is adjusted after creation (e.g. splitting
        for a partial withdrawal). The percents themselves are never
        re-resolved; they stay what they were when earned.
        """
        for record in self:
            currency = record.currency_id
            deduction = currency.round(record.commission_amount * (record.deduction_percent or 0.0) / 100.0)
            admin_deduction = currency.round(
                record.commission_amount * (record.administration_deduction_percent or 0.0) / 100.0)
            record.write({
                'deduction_amount': deduction,
                'administration_deduction_amount': admin_deduction,
                'net_amount': currency.round(record.commission_amount - deduction - admin_deduction),
            })

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to generate sequence numbers and freeze the company
        commission + Administration deductions (project > product > system
        default) at the moment the commission is earned."""
        Project = self.env['project.project']
        Investment = self.env['investment.record']
        Plan = self.env['installment.plan']
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('commission.record') or 'New'

            if vals.get('deduction_percent') is None:
                project = Project.browse(vals['project_id']) if vals.get('project_id') else Project.browse()
                product_tmpl = self.env['product.template'].browse()
                if vals.get('investment_record_id'):
                    investment = Investment.browse(vals['investment_record_id'])
                    product_tmpl = investment.product_id.product_tmpl_id
                    project = project or investment.project_id
                elif vals.get('installment_plan_id'):
                    plan = Plan.browse(vals['installment_plan_id'])
                    if plan.product_line_ids:
                        product_tmpl = plan.product_line_ids[:1].product_id.product_tmpl_id
                    project = project or plan.project_id

                percent = self._resolve_commission_deduction_percent(project, product_tmpl)
                admin_percent = self._resolve_administration_deduction_percent(project, product_tmpl)
                commission_amount = vals.get('commission_amount') or 0.0
                currency = self.env['res.currency'].browse(vals.get('currency_id')) or self.env.company.currency_id
                deduction = currency.round(commission_amount * percent / 100.0) if currency else commission_amount * percent / 100.0
                admin_deduction = currency.round(commission_amount * admin_percent / 100.0) if currency else commission_amount * admin_percent / 100.0
                vals['deduction_percent'] = percent
                vals['deduction_amount'] = deduction
                vals['administration_deduction_percent'] = admin_percent
                vals['administration_deduction_amount'] = admin_deduction
                vals['net_amount'] = commission_amount - deduction - admin_deduction

        records = super(CommissionRecord, self).create(vals_list)
        records.filtered(lambda rec: rec.state in ('approved', 'paid'))._check_related_royalty_payment_confirmed()

        # Trigger recompute of invoice commission_generated field
        invoices = records.mapped('invoice_id')
        if invoices:
            invoices._compute_commission_generated()
            invoices._compute_commission_count()

        return records

    def write(self, vals):
        """Keep invoice flags in sync and enforce financial dependencies server-side."""
        target_state = vals.get('state')
        if target_state in ('approved', 'paid'):
            self._check_related_royalty_payment_confirmed()
        if vals.get('active') is False:
            if not (self.env.user.has_group('installment_management.group_installment_manager')
                    or self.env.user.has_group('installment_management.group_investment_manager')):
                raise ValidationError(_('Only an Installment or Investment Manager can archive commission records.'))
            blocked = self.filtered(lambda rec: rec.state not in ('paid', 'cancelled'))
            if blocked:
                raise ValidationError(_(
                    'Only Paid or Cancelled commission records can be archived. '
                    'Pending/approved payable commissions must remain active.'
                ))
        old_invoices = self.mapped('invoice_id') if 'invoice_id' in vals else self.env['account.move']
        result = super(CommissionRecord, self).write(vals)
        if 'royalty_line_id' in vals:
            self.filtered(lambda rec: rec.state in ('approved', 'paid'))._check_related_royalty_payment_confirmed()
        if 'invoice_id' in vals:
            invoices = old_invoices | self.mapped('invoice_id')
            if invoices:
                invoices._compute_commission_generated()
                invoices._compute_commission_count()
        return result

    def unlink(self):
        """Protect financial/audit-linked commissions from hard deletion."""
        blocked = self.filtered(lambda rec:
            rec.state in ('approved', 'paid')
            or rec.withdrawal_id
            or rec.balance_adjustment_id
            or (rec.royalty_line_id and (
                rec.royalty_line_id.state == 'paid'
                or (rec.royalty_line_id.payment_move_id and rec.royalty_line_id.payment_move_id.state == 'posted')
                or rec.royalty_line_id.accounting_move_ids
            ))
            or rec.incharge_pool_allocation_id
        )
        if blocked:
            raise ValidationError(_(
                'Approved, paid, withdrawn, royalty-linked, or reserved-pool commission records '
                'cannot be deleted. Reverse/cancel the originating financial transaction instead.'
            ))
        invoices = self.mapped('invoice_id')
        result = super(CommissionRecord, self).unlink()

        # Trigger recompute of invoice commission_generated field
        if invoices:
            invoices._compute_commission_generated()
            invoices._compute_commission_count()

        return result

    @api.depends('withdrawal_id', 'withdrawal_id.state')
    def _compute_is_withdrawn(self):
        for record in self:
            record.is_withdrawn = bool(record.withdrawal_id and record.withdrawal_id.state == 'paid')

    def action_set_new(self):
        """Advance commission from Forecast to New when an invoice is confirmed."""
        for record in self:
            if record.state == 'forecast':
                record.state = 'new'
                record.message_post(body=_('Commission advanced to new — invoice confirmed'))

    def action_set_pending(self):
        """Move commission from New to Pending when invoice payment is received."""
        for record in self:
            if record.state == 'new':
                record.state = 'pending'
                record.message_post(body=_('Commission moved to pending — invoice payment received'))

    def _check_related_royalty_payment_confirmed(self):
        for record in self.filtered(lambda rec: rec.employee_id and rec.royalty_line_id):
            line = record.royalty_line_id
            if line.state != 'paid' or not line.payment_move_id or line.payment_move_id.state != 'posted':
                raise ValidationError(_(
                    'Commission %(commission)s cannot be approved because royalty schedule '
                    '%(royalty)s has not been posted and confirmed. Post the royalty payment first.'
                ) % {'commission': record.display_name, 'royalty': line.display_name})
        # Renewal-year commissions without a direct royalty link are financed
        # by the royalty payment(s) of the same investment year: every active
        # royalty period of that year must be paid before they can be
        # approved (manual, bulk, import or RPC).
        for record in self.filtered(
            lambda rec: rec.employee_id and rec.renewal_line_id and not rec.royalty_line_id
        ):
            renewal = record.renewal_line_id
            unpaid = renewal.record_id.royalty_line_ids.filtered(
                lambda line: line.active and line.state not in ('cancelled', 'skipped', 'paid')
                and line.year_number <= renewal.year_number
            )
            if unpaid:
                raise ValidationError(_(
                    'Commission %(commission)s belongs to year %(year)s of %(record)s, '
                    'but royalty schedule %(royalty)s (years up to %(year)s) is not paid yet. '
                    'Post the royalty payment first — the commission is then approved automatically.'
                ) % {
                    'commission': record.display_name,
                    'year': renewal.year_number,
                    'record': renewal.record_id.display_name,
                    'royalty': ', '.join(unpaid.mapped('display_name')),
                })
        # Year-1 investment commissions (Investment Sale / referral / in-charge)
        # follow the same owner rule: they approve only when EVERY year-1
        # royalty payment of the investment is posted. Funding alone is not
        # enough. (Pool allocations are the admin's explicit decision and are
        # exempt; investments with no royalty schedule yet are not gated.)
        for record in self.filtered(
            lambda rec: rec.employee_id and rec.investment_record_id
            and not rec.renewal_line_id and not rec.royalty_line_id
            and not rec.incharge_pool_allocation_id
            # "Pay First Commission at Funding" investments deliberately pay
            # their year-1 commissions AT FUNDING, before any royalty exists —
            # that is the whole point of the setting, so the year-1 royalty
            # gate must not apply to them. Their renewal years (years 1..N)
            # are still gated normally by the loop above.
            and not rec.investment_record_id.upfront_commission_enabled
        ):
            year1 = record.investment_record_id.royalty_line_ids.filtered(
                lambda line: line.active and line.state not in ('cancelled', 'skipped')
                and line.year_number == 1
            )
            unpaid = year1.filtered(lambda line: line.state != 'paid')
            if unpaid:
                raise ValidationError(_(
                    'Commission %(commission)s of %(record)s cannot be approved yet: year-1 '
                    'royalty schedule %(royalty)s is not paid. Post the royalty payment '
                    'first — the commission is then approved automatically.'
                ) % {
                    'commission': record.display_name,
                    'record': record.investment_record_id.display_name,
                    'royalty': ', '.join(unpaid.mapped('display_name')),
                })

    def action_approve(self):
        """Approve commission record after its source financial event is confirmed."""
        self._check_related_royalty_payment_confirmed()
        for record in self:
            if record.state not in ('forecast', 'new', 'pending', 'partial'):
                raise ValidationError(_('Only forecast, new, pending or partial commissions can be approved!'))
            record.state = 'approved'
            record.message_post(body=_('Commission approved'))
        # Negative-balance auto-recovery: newly approved commissions first go
        # toward any OPEN debit adjustments (loan/purchase not yet fully
        # recovered) before they become withdrawable. Savepoint per employee so
        # a settlement problem never blocks the approval itself.
        Adjustment = self.env['commission.balance.adjustment'].sudo()
        for employee in self.mapped('employee_id'):
            try:
                with self.env.cr.savepoint():
                    Adjustment.settle_open_debits_for_employee(employee)
            except Exception:  # noqa: BLE001
                _logger.exception('Auto-settlement of open balance adjustments failed for employee %s', employee.id)

    def action_mark_paid(self):
        """Mark commission as paid after its withdrawal is actually paid."""
        for record in self:
            if record.state == 'paid':
                continue
            if record.state != 'approved':
                raise ValidationError(_('Only approved commission records can be marked paid!'))
            record.state = 'paid'
            record.message_post(body=_('Commission paid'))

    @api.model
    def _read_balance_totals(self, employee_ids, stream_types=None, include_adjustments=True):
        """Batched pending/earned/withdrawn/available commission balance
        totals per employee — the SINGLE source of truth for the balance
        formula. hr.employee._compute_commission_balance (unrestricted,
        grand total) and commission.withdrawal._compute_available_balance
        (restricted to one balance_category's stream types) both call this
        instead of independently duplicating the formula (v19.0.2.1.33 —
        see AGENTS.md's "change one, change both" note this replaces).

        :param employee_ids: iterable of hr.employee ids.
        :param stream_types: optional iterable of commission.record.stream_type
            codes to restrict to (see BALANCE_CATEGORY_STREAM_TYPES). None =
            every stream type (today's unrestricted grand total).
        :param include_adjustments: whether open commission.balance.adjustment
            credit/debit deltas are added into 'available'. Adjustments are
            not stream_type-tagged at the source, so callers computing a
            single category's breakdown should only pass True for the
            'direct' category (adjustments are attributed entirely to that
            bucket) to keep sum(categories) == grand total exactly true.
        :return: {employee_id: {'pending': f, 'earned': f, 'withdrawn': f, 'available': f}}
        """
        employee_ids = list(employee_ids)
        result = {eid: {'pending': 0.0, 'earned': 0.0, 'withdrawn': 0.0, 'available': 0.0}
                   for eid in employee_ids}
        if not employee_ids:
            return result

        # Multi-company (v19.0.2.1.94): scope every leg to the EMPLOYEE's own
        # company, not the reader's active companies. A commission is earned
        # inside one company and withdrawn through that company's journal, so
        # the pools must not merge; scoping by the reader instead would make
        # the same agent's balance change depending on who opened the form.
        #
        # Employees of different companies are read in separate passes rather
        # than one union domain: a union would let an employee of company A
        # pick up a row stamped company B whenever the same batch happened to
        # contain a company-B employee. Batches are normally one company, so
        # this is one pass in practice. A blank company_id (imported history)
        # counts for whoever the row names.
        by_company = {}
        for emp in self.env['hr.employee'].sudo().browse(employee_ids).exists():
            by_company.setdefault(emp.company_id.id, []).append(emp.id)
        missing = set(employee_ids) - {e for ids in by_company.values() for e in ids}
        if missing:
            by_company.setdefault(False, []).extend(sorted(missing))
        if len(by_company) > 1:
            for company_id, ids in by_company.items():
                for eid, totals in self._read_balance_totals_one_company(
                        ids, company_id, stream_types, include_adjustments).items():
                    result[eid] = totals
            return result
        company_id = next(iter(by_company), False)
        return self._read_balance_totals_one_company(
            employee_ids, company_id, stream_types, include_adjustments)

    @api.model
    def _read_balance_totals_one_company(self, employee_ids, company_id,
                                          stream_types=None, include_adjustments=True):
        """One company's slice of _read_balance_totals. Split out in
        v19.0.2.1.94 so a mixed-company batch cannot leak one company's
        commission into another company's balance."""
        employee_ids = list(employee_ids)
        result = {eid: {'pending': 0.0, 'earned': 0.0, 'withdrawn': 0.0, 'available': 0.0}
                   for eid in employee_ids}
        if not employee_ids:
            return result

        company_domain = ([('company_id', 'in', (False, company_id))]
                          if company_id else [])
        base_domain = [('employee_id', 'in', employee_ids)] + company_domain
        stream_domain = [('stream_type', 'in', list(stream_types))] if stream_types else []

        for employee, amount_sum in self._read_group(
            base_domain + stream_domain + [('state', '=', 'pending')],
            ['employee_id'], ['commission_amount:sum'],
        ):
            result[employee.id]['pending'] = amount_sum

        for employee, amount_sum in self._read_group(
            base_domain + stream_domain + [('state', 'in', ['approved', 'paid'])],
            ['employee_id'], ['commission_amount:sum'],
        ):
            result[employee.id]['earned'] = amount_sum

        if stream_types is None:
            # Unrestricted: withdrawn is the paid withdrawal amount itself —
            # unchanged from the pre-refactor formula, byte-identical.
            for employee, amount_sum in self.env['commission.withdrawal']._read_group(
                base_domain + [('state', '=', 'paid')],
                ['employee_id'], ['withdrawal_amount:sum'],
            ):
                result[employee.id]['withdrawn'] = amount_sum
        else:
            # Category-restricted: derive withdrawn from the commission.record
            # rows themselves (net_amount, state='paid', stream_type filter) —
            # NOT from withdrawal.balance_category, so this stays correct even
            # for withdrawals that predate this feature (which pooled every
            # stream type together).
            for employee, amount_sum in self._read_group(
                base_domain + stream_domain + [('state', '=', 'paid')],
                ['employee_id'], ['net_amount:sum'],
            ):
                result[employee.id]['withdrawn'] = amount_sum

        for employee, amount_sum in self._read_group(
            base_domain + stream_domain + [
                ('state', '=', 'approved'), ('withdrawal_id', '=', False),
                ('balance_adjustment_id', '=', False)],
            ['employee_id'], ['net_amount:sum'],
        ):
            result[employee.id]['available'] = amount_sum

        if include_adjustments:
            Adjustment = self.env['commission.balance.adjustment'].sudo()
            for adjustment_type, sign in (('credit', 1), ('debit', -1)):
                for employee, amount_sum in Adjustment._read_group(
                    [('employee_id', 'in', employee_ids),
                     ('adjustment_type', '=', adjustment_type), ('state', '=', 'confirmed')],
                    ['employee_id'], ['open_amount:sum'],
                ):
                    result[employee.id]['available'] += sign * amount_sum

        return result
