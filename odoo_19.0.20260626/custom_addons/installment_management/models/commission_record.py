# -*- coding: utf-8 -*-

import logging

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class CommissionRecord(models.Model):
    """Commission Record - Track all commission earned by employees"""
    _name = 'commission.record'
    _description = 'Commission Record'
    _order = 'date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    _employee_state_idx = models.Index('(employee_id, state)')
    _plan_state_idx = models.Index('(installment_plan_id, state)')

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    date = fields.Date(string='Commission Date', required=True, default=fields.Date.today, tracking=True)

    # Employee Information
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        tracking=True,
        help='Employee who earned this commission. Empty for partner/investor royalty payouts.'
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
