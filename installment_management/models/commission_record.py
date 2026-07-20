# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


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
        ('hierarchy', 'Hierarchical Commission'),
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
        help='Actual commission earned'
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
        ('approved', 'Approved'),
        ('paid', 'Paid'),
    ], string='Status', default='pending', required=True, tracking=True)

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

    @api.depends('installment_plan_id.partner_id', 'investment_record_id.partner_id')
    def _compute_partner_id(self):
        for record in self:
            if record.installment_plan_id:
                record.partner_id = record.installment_plan_id.partner_id
            elif record.investment_record_id:
                record.partner_id = record.investment_record_id.partner_id
            else:
                record.partner_id = record.partner_id

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to generate sequence numbers"""
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('commission.record') or 'New'
        records = super(CommissionRecord, self).create(vals_list)

        # Trigger recompute of invoice commission_generated field
        invoices = records.mapped('invoice_id')
        if invoices:
            invoices._compute_commission_generated()
            invoices._compute_commission_count()

        return records

    def write(self, vals):
        """Keep invoice commission flags in sync when commissions are (re)linked.

        invoice_id is often set after create (e.g. the MLM engine links the
        invoice in a second write), and the invoice flags are stored computes
        without dependencies — they must be refreshed explicitly.
        """
        old_invoices = self.mapped('invoice_id') if 'invoice_id' in vals else self.env['account.move']
        result = super(CommissionRecord, self).write(vals)
        if 'invoice_id' in vals:
            invoices = old_invoices | self.mapped('invoice_id')
            if invoices:
                invoices._compute_commission_generated()
                invoices._compute_commission_count()
        return result

    def unlink(self):
        """Override unlink to update invoice commission status"""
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

    def action_approve(self):
        """Approve commission record"""
        for record in self:
            if record.state not in ('forecast', 'new', 'pending'):
                raise ValidationError(_('Only forecast, new or pending commissions can be approved!'))
            record.state = 'approved'
            record.message_post(body=_('Commission approved'))

    def action_mark_paid(self):
        """Mark commission as paid after its withdrawal is actually paid."""
        for record in self:
            if record.state == 'paid':
                continue
            if record.state != 'approved':
                raise ValidationError(_('Only approved commission records can be marked paid!'))
            record.state = 'paid'
            record.message_post(body=_('Commission paid'))
