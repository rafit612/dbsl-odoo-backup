# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.osv import expression
import logging

_logger = logging.getLogger(__name__)


class HrEmployee(models.Model):
    """Extend Employee with Commission tracking"""
    _inherit = 'hr.employee'

    @api.model
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        """Let 'Referred By' / 'Sales Representative' pickers also match on
        mobile, work phone, work/private email, and — if
        ``employee_information_a2z`` is installed — the legacy Agent ID
        (``legacy_agent_code``). Falls back to the normal name search when no
        text is typed, or when nothing extra matches (never narrows results)."""
        if not name:
            return super().name_search(name=name, domain=domain, operator=operator, limit=limit)

        extra_fields = ['mobile_phone', 'work_phone', 'work_email']
        if self.env.user.has_group('hr.group_hr_user'):
            # These two are group-restricted on the field itself (HR-only);
            # only add them to the search when the user could see them anyway,
            # to avoid an AccessError for ordinary sales users.
            extra_fields.append('private_email')
            if 'legacy_agent_code' in self._fields:
                extra_fields.append('legacy_agent_code')

        or_domain = expression.OR([[(fname, operator, name)] for fname in extra_fields])
        name_domain = expression.OR([[('display_name', operator, name)], or_domain])
        full_domain = expression.AND([name_domain, list(domain or [])])

        employees = self.search(full_domain, limit=limit)
        return [(employee.id, employee.display_name) for employee in employees.sudo()]

    # MLM designation == Job Position. Drives commission cascade and promotion
    # ladder. Stored, related to job_id so the value follows automatically.
    hierarchy_level_id = fields.Many2one(
        'hr.job',
        string='MLM Designation',
        related='job_id', store=True, readonly=True, index=True,
        help='Designation in the MLM hierarchy (mirrors Job Position).',
    )
    designation_id = fields.Many2one(
        'hr.job',
        string='Designation',
        related='job_id', store=True, readonly=True,
    )

    # Commission Relations (One2many - must be defined before computed fields)
    commission_record_ids = fields.One2many(
        'commission.record',
        'employee_id',
        string='Commission Records'
    )
    commission_withdrawal_ids = fields.One2many(
        'commission.withdrawal',
        'employee_id',
        string='Withdrawal Requests'
    )

    # Portal Access Fields (Phase 4)
    portal_created = fields.Boolean(
        string='Portal Created',
        default=False,
        help='Portal access created for employee to view commissions'
    )
    portal_user_id = fields.Many2one(
        'res.users',
        string='Portal User',
        readonly=True,
        help='Portal user account for this employee'
    )

    # Target Settings (Stored fields - will create DB columns)
    enable_commission = fields.Boolean(
        string='Enable Commission',
        default=True,
        help='Enable commission tracking for this employee'
    )
    sales_target_amount = fields.Monetary(
        string='Sales Target Amount',
        currency_field='commission_currency_id',
        help='Monthly/Yearly sales target amount'
    )
    sales_target_quantity = fields.Integer(
        string='Sales Target Quantity',
        help='Target number of sales/products'
    )
    target_period = fields.Selection([
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('yearly', 'Yearly'),
    ], string='Target Period', default='monthly')

    commission_currency_id = fields.Many2one(
        'res.currency',
        string='Commission Currency',
        default=lambda self: self.env.company.currency_id
    )

    # Extra Commission (v19.0.2.1.22) — a personal, per-employee override,
    # independent of designation/project rules. When someone sells an
    # investment or installment product, EVERY employee in the referral
    # upline chain is checked (not just the ones who win normal designation
    # commission) — anyone with a percentage set here gets that percentage
    # of the sale amount as an ADDITIONAL commission, on top of whatever
    # they already earn. This is a genuine additional cost, not carved from
    # Company/Commission/etc. — the owner confirmed this deliberately can
    # push a sale's total payout above 100% of the investment amount.
    extra_commission_percent = fields.Float(
        string='Extra Commission %',
        digits='Commission Rate',
        default=0.0,
        help='Personal commission override, independent of designation/project '
             'rules. When this employee is anywhere in a sale\'s referral upline '
             'chain, they receive this percentage of the sale amount as an '
             'ADDITIONAL commission — on top of their normal designation '
             'commission (if any). 0 = no extra commission.',
    )
    extra_commission_scope = fields.Selection([
        ('initial', 'Initial Sale Only'),
        ('every_year', 'Every Renewal/Royalty Year'),
    ], string='Extra Commission Applies To', default='initial',
        help='Initial Sale Only: paid once, at the same time as the normal '
             'Investment Sale / Booking-Down-Installment commission. Every '
             'Renewal/Royalty Year: also repeats every renewal year for the '
             'life of the investment (Installment Plans have no renewal concept, '
             'so this only affects Investments).',
    )

    # Related fields from Job Position for easy display
    job_hierarchy_level = fields.Integer(
        string='Job Hierarchy Level',
        related='job_id.hierarchy_level',
        readonly=True,
        help='Hierarchy level from job position'
    )
    job_commission_enabled = fields.Boolean(
        string='Job Commission Enabled',
        related='job_id.enable_commission',
        readonly=True
    )

    # Commission Balance (Computed fields - no DB columns)
    commission_balance = fields.Monetary(
        string='Commission Balance',
        compute='_compute_commission_balance',
        currency_field='commission_currency_id',
        help='Available commission balance'
    )
    total_commission_earned = fields.Monetary(
        string='Total Earned',
        compute='_compute_commission_balance',
        currency_field='commission_currency_id',
        help='Total commission earned (lifetime)'
    )
    total_commission_withdrawn = fields.Monetary(
        string='Total Withdrawn',
        compute='_compute_commission_balance',
        currency_field='commission_currency_id',
        help='Total commission withdrawn (lifetime)'
    )
    total_commission_pending = fields.Monetary(
        string='Pending Commission',
        compute='_compute_commission_balance',
        currency_field='commission_currency_id',
        help='Commission pending approval'
    )

    # Commission Counts (Computed)
    commission_record_count = fields.Integer(
        string='Commission Count',
        compute='_compute_commission_counts'
    )
    commission_withdrawal_count = fields.Integer(
        string='Withdrawals',
        compute='_compute_commission_counts'
    )
    balance_adjustment_ids = fields.One2many(
        'commission.balance.adjustment', 'employee_id', string='Balance Adjustments',
    )
    balance_adjustment_count = fields.Integer(
        string='Adjustments', compute='_compute_balance_adjustment_count',
    )

    # Sales Tracking Counts (Computed)
    installment_plan_count = fields.Integer(
        string='Plan Count',
        compute='_compute_sales_counts',
        help='Total installment plans sold by this employee'
    )
    customer_count = fields.Integer(
        string='Customers',
        compute='_compute_sales_counts',
        help='Total unique customers'
    )
    invoice_count = fields.Integer(
        string='Invoices',
        compute='_compute_sales_counts',
        help='Total invoices for this employee\'s sales'
    )
    paid_invoice_count = fields.Integer(
        string='Paid Invoices',
        compute='_compute_sales_counts'
    )
    unpaid_invoice_count = fields.Integer(
        string='Unpaid Invoices',
        compute='_compute_sales_counts'
    )

    # Achievement Tracking (Computed)
    current_period_sales = fields.Monetary(
        string='Current Period Sales',
        compute='_compute_achievement',
        currency_field='commission_currency_id'
    )
    target_achievement_percentage = fields.Float(
        string='Target Achievement %',
        compute='_compute_achievement',
        help='Percentage of target achieved'
    )

    def _compute_commission_balance(self):
        """Calculate commission balance and totals (batch-optimized)"""
        pending_data = {}
        earned_data = {}
        withdrawn_data = {}
        available_data = {}

        stored_employees = self.filtered(lambda e: e.id)
        if stored_employees:
            CommissionRecord = self.env['commission.record']
            CommissionWithdrawal = self.env['commission.withdrawal']

            # Pending commissions (1 query)
            for employee, amount_sum in CommissionRecord._read_group(
                [('employee_id', 'in', stored_employees.ids), ('state', '=', 'pending')],
                ['employee_id'],
                ['commission_amount:sum'],
            ):
                pending_data[employee.id] = amount_sum

            # Earned commissions (1 query)
            for employee, amount_sum in CommissionRecord._read_group(
                [('employee_id', 'in', stored_employees.ids), ('state', 'in', ['approved', 'paid'])],
                ['employee_id'],
                ['commission_amount:sum'],
            ):
                earned_data[employee.id] = amount_sum

            # Withdrawn amounts (1 query)
            for employee, amount_sum in CommissionWithdrawal._read_group(
                [('employee_id', 'in', stored_employees.ids), ('state', '=', 'paid')],
                ['employee_id'],
                ['withdrawal_amount:sum'],
            ):
                withdrawn_data[employee.id] = amount_sum

            # Available balance - approved without withdrawal (1 query).
            # NET of the company deduction — this is what is actually
            # withdrawable, consistent with commission.withdrawal.
            for employee, amount_sum in CommissionRecord._read_group(
                [('employee_id', 'in', stored_employees.ids), ('state', '=', 'approved'),
                 ('withdrawal_id', '=', False), ('balance_adjustment_id', '=', False)],
                ['employee_id'],
                ['net_amount:sum'],
            ):
                available_data[employee.id] = amount_sum

            # Balance adjustments: open credits raise, open debits (negative
            # balance from loans/purchases) lower the available balance.
            Adjustment = self.env['commission.balance.adjustment'].sudo()
            for adjustment_type, sign in (('credit', 1), ('debit', -1)):
                for employee, amount_sum in Adjustment._read_group(
                    [('employee_id', 'in', stored_employees.ids),
                     ('adjustment_type', '=', adjustment_type), ('state', '=', 'confirmed')],
                    ['employee_id'],
                    ['open_amount:sum'],
                ):
                    available_data[employee.id] = available_data.get(employee.id, 0.0) + sign * amount_sum

        for employee in self:
            employee.total_commission_pending = pending_data.get(employee.id, 0.0)
            employee.total_commission_earned = earned_data.get(employee.id, 0.0)
            employee.total_commission_withdrawn = withdrawn_data.get(employee.id, 0.0)
            employee.commission_balance = available_data.get(employee.id, 0.0)

    def _compute_commission_counts(self):
        """Count commission records and withdrawals (batch-optimized)"""
        record_data = {}
        withdrawal_data = {}

        stored_employees = self.filtered(lambda e: e.id)
        if stored_employees:
            for employee, count in self.env['commission.record']._read_group(
                [('employee_id', 'in', stored_employees.ids)],
                ['employee_id'],
                ['__count'],
            ):
                record_data[employee.id] = count

            for employee, count in self.env['commission.withdrawal']._read_group(
                [('employee_id', 'in', stored_employees.ids)],
                ['employee_id'],
                ['__count'],
            ):
                withdrawal_data[employee.id] = count

        for employee in self:
            employee.commission_record_count = record_data.get(employee.id, 0)
            employee.commission_withdrawal_count = withdrawal_data.get(employee.id, 0)

    def _compute_sales_counts(self):
        """Count installment plans, customers, and invoices (batch-optimized)"""
        plan_data = {}
        plans_by_employee = {}
        invoices_by_employee = {}

        stored_employees = self.filtered(lambda e: e.id)
        if stored_employees:
            # Plan counts (1 query)
            for employee, count in self.env['installment.plan']._read_group(
                [('employee_id', 'in', stored_employees.ids)],
                ['employee_id'],
                ['__count'],
            ):
                plan_data[employee.id] = count

            # Batch fetch all plans for customer counting (1 query)
            all_plans = self.env['installment.plan'].search([
                ('employee_id', 'in', stored_employees.ids),
            ])
            for plan in all_plans:
                plans_by_employee.setdefault(plan.employee_id.id, self.env['installment.plan'])
                plans_by_employee[plan.employee_id.id] |= plan

            # Batch fetch all invoices (1 query)
            all_invoices = self.env['account.move'].search([
                ('installment_plan_id.employee_id', 'in', stored_employees.ids),
                ('move_type', '=', 'out_invoice'),
            ])
            for inv in all_invoices:
                emp_id = inv.installment_plan_id.employee_id.id
                invoices_by_employee.setdefault(emp_id, self.env['account.move'])
                invoices_by_employee[emp_id] |= inv

        for employee in self:
            employee.installment_plan_count = plan_data.get(employee.id, 0)

            emp_plans = plans_by_employee.get(employee.id, self.env['installment.plan'])
            employee.customer_count = len(emp_plans.mapped('partner_id')) if emp_plans else 0

            emp_invoices = invoices_by_employee.get(employee.id, self.env['account.move'])
            employee.invoice_count = len(emp_invoices) if emp_invoices else 0
            employee.paid_invoice_count = len(emp_invoices.filtered(
                lambda inv: inv._installment_is_operationally_paid()
            )) if emp_invoices else 0
            employee.unpaid_invoice_count = len(emp_invoices.filtered(
                lambda inv: inv.payment_state == 'not_paid'
            )) if emp_invoices else 0

    def _compute_achievement(self):
        """Calculate target achievement"""
        for employee in self:
            # Get current period date range
            today = fields.Date.today()
            if employee.target_period == 'monthly':
                start_date = today.replace(day=1)
            elif employee.target_period == 'quarterly':
                quarter = (today.month - 1) // 3
                start_date = today.replace(month=quarter * 3 + 1, day=1)
            else:  # yearly
                start_date = today.replace(month=1, day=1)

            # Sum sales for current period
            sales = self.env['installment.plan'].search([
                ('employee_id', '=', employee.id),
                ('state', 'in', ['confirmed', 'in_progress', 'completed']),
                ('create_date', '>=', start_date),
            ])
            employee.current_period_sales = sum(sales.mapped('total_amount'))

            # Calculate achievement percentage
            if employee.sales_target_amount > 0:
                employee.target_achievement_percentage = (employee.current_period_sales / employee.sales_target_amount) * 100
            else:
                employee.target_achievement_percentage = 0.0

    amount_split_count = fields.Integer(compute='_compute_amount_split_count')

    def _compute_amount_split_count(self):
        Split = self.env['investment.amount.split']
        for employee in self:
            employee.amount_split_count = Split.search_count([
                ('referrer_employee_id', '=', employee.id),
            ])

    def action_view_amount_splits(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Amount Splits — %s') % self.name,
            'res_model': 'investment.amount.split',
            'view_mode': 'list,form',
            'domain': [('referrer_employee_id', '=', self.id)],
        }

    def action_view_commission_records(self):
        """View employee's commission records"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Commission Records'),
            'res_model': 'commission.record',
            'domain': [('employee_id', '=', self.id)],
            'view_mode': 'list,form,pivot,graph',
            'target': 'current',
            'context': {'default_employee_id': self.id},
        }

    def _compute_balance_adjustment_count(self):
        for employee in self:
            employee.balance_adjustment_count = len(employee.balance_adjustment_ids)

    def action_view_balance_adjustments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Balance Adjustments'),
            'res_model': 'commission.balance.adjustment',
            'view_mode': 'list,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }

    def action_view_commission_withdrawals(self):
        """View employee's withdrawal requests"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Commission Withdrawals'),
            'res_model': 'commission.withdrawal',
            'domain': [('employee_id', '=', self.id)],
            'view_mode': 'list,form',
            'target': 'current',
            'context': {'default_employee_id': self.id},
        }

    def action_create_withdrawal(self):
        """Create new withdrawal request"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Create Withdrawal'),
            'res_model': 'commission.withdrawal',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_employee_id': self.id,
                'default_withdrawal_type': 'partial',
            },
        }

    def action_view_installment_plans(self):
        """View all installment plans sold by this employee"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('My Installment Plans'),
            'res_model': 'installment.plan',
            'domain': [('employee_id', '=', self.id)],
            'view_mode': 'list,form,kanban,pivot,graph',
            'target': 'current',
            'context': {'default_employee_id': self.id},
        }

    def action_view_customers(self):
        """View all customers who bought from this employee"""
        self.ensure_one()

        # Get unique customer IDs
        plans = self.env['installment.plan'].search([
            ('employee_id', '=', self.id),
        ])
        customer_ids = plans.mapped('partner_id').ids

        return {
            'type': 'ir.actions.act_window',
            'name': _('My Customers'),
            'res_model': 'res.partner',
            'domain': [('id', 'in', customer_ids)],
            'view_mode': 'list,form,kanban',
            'target': 'current',
        }

    def action_view_invoices(self):
        """View all invoices for this employee's sales"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('My Sales Invoices'),
            'res_model': 'account.move',
            'domain': [
                ('installment_plan_id.employee_id', '=', self.id),
                ('move_type', '=', 'out_invoice'),
            ],
            'view_mode': 'list,form,pivot,graph',
            'target': 'current',
        }

    def action_view_paid_invoices(self):
        """View paid invoices for this employee's sales"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Paid Invoices'),
            'res_model': 'account.move',
            'domain': [
                ('installment_plan_id.employee_id', '=', self.id),
                ('move_type', '=', 'out_invoice'),
                ('payment_state', 'in', ['in_payment', 'paid']),
            ],
            'view_mode': 'list,form,pivot,graph',
            'target': 'current',
        }

    def action_view_unpaid_invoices(self):
        """View unpaid invoices for this employee's sales"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Unpaid Invoices'),
            'res_model': 'account.move',
            'domain': [
                ('installment_plan_id.employee_id', '=', self.id),
                ('move_type', '=', 'out_invoice'),
                ('payment_state', '=', 'not_paid'),
            ],
            'view_mode': 'list,form,pivot,graph',
            'target': 'current',
        }

    def get_hierarchy_chain(self, max_levels=5):
        """
        Get employee hierarchy chain (upward)
        Returns list of tuples: [(employee, level), ...]
        Level 1 = self (direct sale)
        Level 2 = immediate manager
        Level 3 = manager's manager, etc.
        """
        self.ensure_one()

        hierarchy = [(self, 1)]
        current_employee = self
        level = 2
        seen_ids = {self.id}  # Track visited employees to prevent infinite loops

        while current_employee.parent_id and level <= max_levels:
            # Prevent infinite loop if parent points to self or already visited employee
            if current_employee.parent_id.id in seen_ids:
                break

            current_employee = current_employee.parent_id
            seen_ids.add(current_employee.id)
            hierarchy.append((current_employee, level))
            level += 1

        return hierarchy

    # ========================================================================
    # PORTAL AUTO-CREATION METHODS (Phase 4)
    # ========================================================================

    def _create_employee_portal(self):
        """
        Create portal access for employee (non-users only)

        Purpose: Allow employees to view their commission records and request withdrawals

        Logic:
            - Skip if employee already has user account (internal or portal)
            - Skip if portal already created
            - Skip if no work email
            - Skip if feature disabled in settings
            - Create partner if needed
            - Create portal user via res.partner method
        """
        self.ensure_one()

        # Check 1: Already has user account? SKIP (internal users have better access)
        if self.user_id:
            _logger.info(
                f"Employee '{self.name}' (ID: {self.id}) already has user account - "
                f"skipping portal creation"
            )
            return False

        # Check 2: Portal already created? SKIP
        if self.portal_created:
            _logger.info(
                f"Employee '{self.name}' (ID: {self.id}) portal already created - "
                f"skipping"
            )
            return False

        # Check 3: Has work email?
        if not self.work_email:
            _logger.warning(
                f"Employee '{self.name}' (ID: {self.id}) has no work email - "
                f"cannot create portal"
            )
            return False

        # Check 4: Feature enabled in settings?
        ICP = self.env['ir.config_parameter'].sudo()
        employee_portal_enabled = ICP.get_param(
            'installment_management.enable_auto_portal_employee',
            'True'
        )

        if employee_portal_enabled != 'True':
            _logger.info("Employee portal auto-creation disabled in settings")
            return False

        try:
            _logger.info(
                f"Creating portal access for employee '{self.name}' (ID: {self.id})"
            )

            # Get or create partner for employee
            partner = self.env['res.partner'].search([
                ('email', '=', self.work_email)
            ], limit=1)

            if not partner:
                # Create partner for employee
                partner = self.env['res.partner'].create({
                    'name': self.name,
                    'email': self.work_email,
                    'phone': self.mobile_phone or self.work_phone,
                    'company_id': self.company_id.id,
                })
                _logger.info(
                    f"Created partner (ID: {partner.id}) for employee '{self.name}'"
                )

            # Create portal user for partner
            user = partner._create_portal_user_auto(source='employee')

            if user:
                # Link portal user to employee
                self.write({
                    'portal_user_id': user.id,
                    'portal_created': True,
                })

                _logger.info(
                    f"Portal created successfully for employee '{self.name}' "
                    f"(Portal User ID: {user.id})"
                )

                return user
            else:
                _logger.warning(
                    f"Failed to create portal user for employee '{self.name}'"
                )
                return False

        except Exception as e:
            _logger.error(
                f"Error creating portal for employee '{self.name}': {str(e)}"
            )
            return False
