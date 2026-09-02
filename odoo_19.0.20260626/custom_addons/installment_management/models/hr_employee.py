# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.osv import expression
from odoo.exceptions import UserError, ValidationError
import logging

from .precision_utils import rate_compare, rate_round
from .commission_record import BALANCE_CATEGORY_STREAM_TYPES

_logger = logging.getLogger(__name__)


class HrEmployeeExtraCommissionLine(models.Model):
    """One recipient of a slice of ``source_employee_id``'s Extra Commission %
    (v19.0.2.1.29). Lives on the EMPLOYEE, not on any one sale — configured
    once, reused on every future sale where ``source_employee_id`` is in the
    referral chain. If an employee has no lines here, the module falls back
    to today's original behavior (the employee is paid directly) — this is
    what makes the redesign zero-migration; see AGENTS.md gotcha #30/#31."""
    _name = 'hr.employee.extra.commission.line'
    _description = 'Extra Commission Recipient'

    source_employee_id = fields.Many2one(
        'hr.employee', string='Extra Commission Owner',
        required=True, index=True, ondelete='cascade',
    )
    employee_id = fields.Many2one(
        'hr.employee', string='Recipient', required=True,
        help='Who actually receives this slice of the Extra Commission. '
             'Searchable by name, mobile, or agent code, same as every '
             'other employee field in this module.',
    )
    percent = fields.Float('Percent (Year 1)', digits='Commission Rate', default=0.0)
    # v19.0.2.1.35: this recipient's share for Year 2 onward, when the owner's
    # extra_commission_scope is 'every_year'. 0/unset falls back to `percent`
    # (this recipient's Year-1 share repeats unchanged) — zero-migration
    # default, matching how extra_commission_renewal_percent falls back on
    # the owner record itself.
    renewal_percent = fields.Float(
        'Percent (Year 2+)', digits='Commission Rate', default=0.0,
        help='This recipient\'s share from Year 2 onward. Leave at 0 to reuse '
             'the Year 1 percent every year (only relevant when the owner\'s '
             '"Applies To" is Every Renewal/Royalty Year).',
    )
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company, required=True,
    )

    _no_self_recipient = models.Constraint(
        'CHECK(source_employee_id != employee_id)',
        'An Extra Commission recipient cannot be the same employee it is split from.',
    )

    @api.constrains('percent', 'renewal_percent')
    def _check_percent_range(self):
        for line in self:
            if line.percent < 0 or line.percent > 100:
                raise ValidationError(_('Extra Commission recipient percent must be between 0 and 100.'))
            if line.renewal_percent < 0 or line.renewal_percent > 100:
                raise ValidationError(_('Extra Commission recipient Year 2+ percent must be between 0 and 100.'))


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
            # private_email is group-restricted on the field itself (HR-only),
            # so only search it when the user could see it anyway.
            extra_fields.append('private_email')

        or_domain = expression.OR([[(fname, operator, name)] for fname in extra_fields])
        name_domain = expression.OR([[('display_name', operator, name)], or_domain])
        full_domain = expression.AND([name_domain, list(domain or [])])
        employees = self.search(full_domain, limit=limit)

        # Agent ID search for EVERYONE, not just HR users.
        #
        # legacy_agent_code carries groups="hr.group_hr_user", so searching it
        # directly raises AccessError for a Sales Manager — which is why
        # "search employee by agent ID" did not work on the commission
        # withdrawal picker. Resolved with sudo() to obtain IDs only, then
        # re-searched through the caller's own rights, so no restricted VALUE
        # is ever exposed: the same pattern res_partner.name_search already
        # uses to find a customer via their agent.
        if 'legacy_agent_code' in self._fields and len(employees) < limit:
            agent_domain = expression.AND([
                [('legacy_agent_code', operator, name)], list(domain or [])])
            agent_ids = self.sudo().search(agent_domain).ids
            extra_ids = [i for i in agent_ids if i not in employees.ids]
            if extra_ids:
                employees |= self.search(
                    [('id', 'in', extra_ids)], limit=max(limit - len(employees), 0))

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
        help='Entitlement size only — NOT paid to this employee. When this '
             'employee is anywhere in a sale\'s referral upline chain, this '
             'percentage of the sale amount is generated as an ADDITIONAL '
             'commission and split among the Recipients below. Add at least '
             'one Recipient for this percentage to actually be paid to '
             'anyone — with no Recipients, nobody receives it.',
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
    # v19.0.2.1.35: Year 2+ can now have its own rate, same idea as Special
    # Bonus's sb_rate/sb_renewal_rate and designation commission's
    # rate/next_rate — previously every_year scope silently repeated the
    # EXACT Year-1 percentage forever, with no way to configure a different
    # renewal rate (real bug: the owner has a real employee where Year 1 and
    # Year 2 are genuinely supposed to differ). 0/unset falls back to
    # extra_commission_percent (today's exact behavior) — zero migration.
    extra_commission_renewal_percent = fields.Float(
        string='Extra Commission % (Year 2+)',
        digits='Commission Rate',
        default=0.0,
        help='Only used when "Applies To" is Every Renewal/Royalty Year. The '
             'percentage used from Year 2 onward — can differ from the Year 1 '
             'percentage above. Leave at 0 to reuse the Year 1 percentage '
             'every year (today\'s behavior).',
    )
    # v19.0.2.1.32: Extra Commission is only ever paid to Recipients, never
    # to this employee — see extra_commission_percent's help text. (Until
    # v19.0.2.1.31, an employee with no Recipients was paid directly; that
    # fallback was removed at the owner's explicit request.)
    extra_commission_line_ids = fields.One2many(
        'hr.employee.extra.commission.line', 'source_employee_id',
        string='Extra Commission Recipients',
        help='This employee\'s Extra Commission percentage is split among '
             'these people. Required for the percentage to be paid at all — '
             'with no Recipients, nobody receives it, not even this employee.',
    )
    extra_commission_lines_total = fields.Float(
        string='Recipient Lines Total % (Year 1)',
        compute='_compute_extra_commission_lines_status',
        digits='Commission Rate',
    )
    extra_commission_lines_renewal_total = fields.Float(
        string='Recipient Lines Total % (Year 2+)',
        compute='_compute_extra_commission_lines_status',
        digits='Commission Rate',
    )
    extra_commission_lines_status = fields.Char(
        string='Extra Commission Recipients Status',
        compute='_compute_extra_commission_lines_status',
        help='Informational only — does not block saving.',
    )

    @api.depends('extra_commission_percent', 'extra_commission_renewal_percent',
                 'extra_commission_scope', 'extra_commission_line_ids.percent',
                 'extra_commission_line_ids.renewal_percent')
    def _compute_extra_commission_lines_status(self):
        """Non-blocking informational status: sum of the recipient lines'
        percents vs the employee's own declared Extra Commission %, for both
        Year 1 and (when relevant) Year 2+. Mirrors
        project.project._compute_designation_commission_status exactly —
        display-only, never blocks saving."""
        for employee in self:
            total = rate_round(employee.env, sum(employee.extra_commission_line_ids.mapped('percent')))
            renewal_total = rate_round(employee.env, sum(
                (line.renewal_percent or line.percent) for line in employee.extra_commission_line_ids))
            employee.extra_commission_lines_total = total
            employee.extra_commission_lines_renewal_total = renewal_total
            if not employee.extra_commission_line_ids:
                employee.extra_commission_lines_status = _(
                    'No Recipients added — this %(pct)s%% Extra Commission is NOT being '
                    'paid to anyone (not even this employee). Add Recipients below to '
                    'activate it.'
                ) % {'pct': employee.extra_commission_percent} if employee.extra_commission_percent else ''
                continue

            def _year_message(label, declared, lines_total):
                diff = rate_round(employee.env, declared - lines_total)
                comparison = rate_compare(employee.env, diff, 0.0)
                if comparison == 0:
                    return _('%(label)s: Recipient lines total %(total)s%%, matching exactly.') % {
                        'label': label, 'total': lines_total}
                elif comparison > 0:
                    return _(
                        '%(label)s: Recipient lines total %(total)s%%, %(diff)s%% BELOW the '
                        '%(pct)s%% declared.') % {
                        'label': label, 'total': lines_total, 'diff': diff, 'pct': declared}
                else:
                    return _(
                        '%(label)s: Recipient lines total %(total)s%%, %(diff)s%% ABOVE the '
                        '%(pct)s%% declared.') % {
                        'label': label, 'total': lines_total, 'diff': -diff, 'pct': declared}

            messages = [_year_message(_('Year 1'), employee.extra_commission_percent or 0.0, total)]
            if employee.extra_commission_scope == 'every_year' and employee.extra_commission_renewal_percent:
                messages.append(_year_message(
                    _('Year 2+'), employee.extra_commission_renewal_percent, renewal_total))
            employee.extra_commission_lines_status = '  |  '.join(messages)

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

    # v19.0.2.1.98: is this person ahead of or behind their earnings?
    #
    # `commission_balance` answers "what can they draw now", which is 0 both
    # for someone square and for someone who has already been overpaid — the
    # one case that needs chasing is invisible in it. The A2Z migration found
    # 38 salespeople who had drawn 1,152,756 more than they earned, eleven of
    # them having earned nothing at all, and nothing on the employee form said
    # so. These make it visible and searchable.
    commission_overdrawn_amount = fields.Monetary(
        string='Overdrawn By',
        compute='_compute_commission_drawn_status',
        currency_field='commission_currency_id',
        help='How much MORE has been withdrawn than earned. Zero unless the '
             'person is genuinely overdrawn.',
    )
    commission_undrawn_amount = fields.Monetary(
        string='Earned Not Yet Drawn',
        compute='_compute_commission_drawn_status',
        currency_field='commission_currency_id',
        help='Earned but never withdrawn. Zero if the person is overdrawn.',
    )
    commission_drawn_state = fields.Selection([
        ('overdrawn', 'Overdrawn — withdrawn more than earned'),
        ('settled', 'Settled — drawn exactly what was earned'),
        ('undrawn', 'Has earnings still to draw'),
        ('none', 'No commission history'),
    ], string='Commission Draw Status',
        compute='_compute_commission_drawn_status',
        search='_search_commission_drawn_state',
        help='Set against lifetime earnings, not the drawable balance: a '
             'balance of zero looks the same for someone square and someone '
             'already overpaid.')

    # v19.0.2.1.33: per-category available balance — only shown/used once an
    # admin disables "Use Combined Commission Balance" (Settings >
    # Installment Management). `commission_balance` above always stays the
    # unrestricted grand total; these 4 always sum back to it exactly.
    commission_balance_direct = fields.Monetary(
        string='Direct/Normal Commission Balance',
        compute='_compute_commission_balance_by_category',
        currency_field='commission_currency_id',
        help='Available balance from Direct/Normal designation commission '
             '(booking, down payment, installment, referral, investment sale, '
             'renewal, royalty).',
    )
    commission_balance_incharge = fields.Monetary(
        string='In-charge Balance',
        compute='_compute_commission_balance_by_category',
        currency_field='commission_currency_id',
    )
    commission_balance_special_bonus = fields.Monetary(
        string='Special Bonus Balance',
        compute='_compute_commission_balance_by_category',
        currency_field='commission_currency_id',
    )
    commission_balance_extra_commission = fields.Monetary(
        string='Extra Commission Balance',
        compute='_compute_commission_balance_by_category',
        currency_field='commission_currency_id',
    )
    use_combined_commission_balance = fields.Boolean(
        compute='_compute_use_combined_commission_balance',
        help='Mirrors Settings > Installment Management > Use Combined '
             'Commission Balance — drives whether the Balance by Category '
             'breakdown is shown on this form.',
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
        """Calculate commission balance and totals (batch-optimized).

        v19.0.2.1.33: delegates to commission.record._read_balance_totals(),
        the single shared formula also used by
        commission.withdrawal._compute_available_balance — unrestricted here
        (stream_types=None), so this stays the exact grand total across every
        commission type, unaffected by the balance-category split."""
        stored_employees = self.filtered(lambda e: e.id)
        totals = self.env['commission.record']._read_balance_totals(stored_employees.ids)
        for employee in self:
            t = totals.get(employee.id, {})
            employee.total_commission_pending = t.get('pending', 0.0)
            employee.total_commission_earned = t.get('earned', 0.0)
            employee.total_commission_withdrawn = t.get('withdrawn', 0.0)
            employee.commission_balance = t.get('available', 0.0)

    @api.depends('total_commission_earned', 'total_commission_withdrawn')
    def _compute_commission_drawn_status(self):
        """Lifetime earned against lifetime withdrawn.

        Deliberately compared on EARNED, not on the drawable balance. Someone
        who has drawn exactly what they earned and someone who has been paid
        far too much both show a drawable balance of zero, and only one of them
        needs a conversation.

        Rounded through the company currency before comparing, so a
        sub-paisa float residue does not label a settled person overdrawn.
        """
        for employee in self:
            currency = employee.commission_currency_id or employee.company_id.currency_id
            earned = employee.total_commission_earned or 0.0
            drawn = employee.total_commission_withdrawn or 0.0
            gap = currency.round(drawn - earned) if currency else round(drawn - earned, 2)
            employee.commission_overdrawn_amount = gap if gap > 0 else 0.0
            employee.commission_undrawn_amount = -gap if gap < 0 else 0.0
            if not earned and not drawn:
                employee.commission_drawn_state = 'none'
            elif gap > 0:
                employee.commission_drawn_state = 'overdrawn'
            elif gap < 0:
                employee.commission_drawn_state = 'undrawn'
            else:
                employee.commission_drawn_state = 'settled'

    def _search_commission_drawn_state(self, operator, value):
        """Make the draw status filterable.

        The field is computed and NOT stored — it is derived from two other
        computed totals, so it cannot be stored either — and Odoo refuses a
        search domain or group_by on such a field at view-validation time.
        A `search=` method is the supported way to keep the filter working:
        it resolves the condition to a plain list of ids.

        Note there is deliberately no group_by filter in the search view.
        Grouping needs a real column and cannot be faked this way; offering
        it would fail at runtime instead of at load time, which is worse.
        """
        if operator not in ('=', '!=', 'in', 'not in'):
            raise UserError(_('Commission Draw Status supports only =, !=, in and not in.'))

        # Odoo 19 NORMALISES the leaf before calling this: a domain written
        # `('field', '=', 'overdrawn')` arrives here as operator 'in' with
        # value OrderedSet(['overdrawn']). An OrderedSet is neither a list nor
        # a tuple, so testing for those two wrapped the whole set inside a
        # list, nothing ever compared equal, and the filter returned zero rows
        # while the field itself computed correctly — the field said
        # "overdrawn" on the form and the filter found nobody.
        if isinstance(value, str):
            wanted = {value}
        else:
            try:
                wanted = set(value)
            except TypeError:
                wanted = {value}
        if operator in ('!=', 'not in'):
            wanted = {'overdrawn', 'settled', 'undrawn', 'none'} - wanted

        # One pass over the whole population, then classify in Python. Doing
        # it per employee would be one query per row of the list view.
        employees = self.sudo().search([])
        totals = self.env['commission.record']._read_balance_totals(employees.ids)
        matched = []
        for employee in employees:
            t = totals.get(employee.id, {})
            earned = t.get('earned', 0.0) or 0.0
            drawn = t.get('withdrawn', 0.0) or 0.0
            currency = employee.commission_currency_id or employee.company_id.currency_id
            gap = currency.round(drawn - earned) if currency else round(drawn - earned, 2)
            if not earned and not drawn:
                state = 'none'
            elif gap > 0:
                state = 'overdrawn'
            elif gap < 0:
                state = 'undrawn'
            else:
                state = 'settled'
            if state in wanted:
                matched.append(employee.id)
        return [('id', 'in', matched)]

    def _compute_commission_balance_by_category(self):
        """v19.0.2.1.33: available balance split into the 4 balance
        categories. Always computed (cheap — 4 extra _read_balance_totals
        calls), regardless of the combined-balance toggle; the view's
        invisible= is what gates whether this is actually shown. Open
        balance adjustments (loans/bonuses aren't stream_type-tagged) are
        attributed entirely to the 'direct' bucket, so these 4 fields always
        sum back to commission_balance exactly."""
        stored_employees = self.filtered(lambda e: e.id)
        per_category = {}
        if stored_employees:
            CommissionRecord = self.env['commission.record']
            for category, stream_types in BALANCE_CATEGORY_STREAM_TYPES.items():
                totals = CommissionRecord._read_balance_totals(
                    stored_employees.ids, stream_types=stream_types,
                    include_adjustments=(category == 'direct'),
                )
                per_category[category] = {eid: t.get('available', 0.0) for eid, t in totals.items()}
        for employee in self:
            employee.commission_balance_direct = per_category.get('direct', {}).get(employee.id, 0.0)
            employee.commission_balance_incharge = per_category.get('incharge', {}).get(employee.id, 0.0)
            employee.commission_balance_special_bonus = per_category.get('special_bonus', {}).get(employee.id, 0.0)
            employee.commission_balance_extra_commission = per_category.get('extra_commission', {}).get(employee.id, 0.0)

    def _compute_use_combined_commission_balance(self):
        value = self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.use_combined_commission_balance', 'True')
        combined = str(value).lower() in ('true', '1')
        for employee in self:
            employee.use_combined_commission_balance = combined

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
        Split = self.env['investment.amount.split'].sudo()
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
