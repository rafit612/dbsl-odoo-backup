# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class DesignationCommissionRule(models.Model):
    """Multi-stream commission rate per (designation × project).

    Rates are stored entirely in `designation.commission.line` rows linked
    via `commission_line_ids`. Each line ties a payment type
    (`installment.payment.type` — Booking, Down Payment, Installment,
    Referral, Royalty, or any custom code) to a rate (percent or flat).
    """

    _name = 'designation.commission.rule'
    _description = 'Designation Commission Rule (Multi-stream)'
    _order = 'sequence, designation_level_id'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Rule Name', compute='_compute_name', store=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    designation_level_id = fields.Many2one(
        'hr.job', string='Designation', required=True, index=True, tracking=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_real_estate', '=', True)]",
        help='Leave blank to apply globally; set to scope to a specific project.',
        index=True,
    )

    commission_line_ids = fields.One2many(
        'designation.commission.line', 'rule_id',
        string='Commission Lines',
        help='Commission rates per payment type for this designation.',
    )

    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company, required=True,
    )
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id',
    )

    note = fields.Html()

    # ── Analytics: who is in this designation, and how are they performing ──
    employee_ids = fields.Many2many(
        'hr.employee',
        compute='_compute_analytics',
        string='Assigned Employees',
    )
    employee_count = fields.Integer(compute='_compute_analytics')
    plan_count = fields.Integer(string='Plans Sold', compute='_compute_analytics')
    commission_count = fields.Integer(string='Commission Records', compute='_compute_analytics')
    total_earned = fields.Monetary(
        string='Total Earned (Approved/Paid)',
        compute='_compute_analytics', currency_field='currency_id',
    )
    total_pending = fields.Monetary(
        string='Pending Commissions',
        compute='_compute_analytics', currency_field='currency_id',
    )

    # Odoo 19 ignores _sql_constraints; table objects must be declared this way.
    _designation_project_uniq = models.Constraint(
        'UNIQUE(designation_level_id, project_id, company_id)',
        'A designation can only have one commission rule per project (or one global rule).',
    )

    def _populate_missing_commission_lines(self):
        """Auto-create zero-rate placeholder lines for any payment type not yet covered.

        This ensures admins can see all available payment types (Booking, Down Payment,
        Monthly Installment, Full Payment, Referral, Royalty…) and simply fill in the
        rates, rather than having to know which types to add manually.
        """
        self.ensure_one()
        existing_codes = set(self.commission_line_ids.mapped('payment_type_id.code'))
        PaymentType = self.env['installment.payment.type']
        domain = [('active', '=', True)]
        if 'company_id' in PaymentType._fields:
            domain.append(('company_id', 'in', [False, self.company_id.id]))
        all_types = PaymentType.search(domain, order='category, sequence')

        to_create = []
        for pt in all_types:
            # INVEST_TRAIL is a hidden legacy payment type. New configuration
            # keeps Year 1 and Year 2-onward values on the single INVEST line.
            if pt.code == 'INVEST_TRAIL':
                continue
            if pt.code not in existing_codes:
                to_create.append({
                    'rule_id': self.id,
                    'scope_type': 'all',
                    'payment_type_id': pt.id,
                    'rate_type': 'percent',
                    'rate': 0.0,
                    'sequence': pt.sequence,
                })
        if to_create:
            self.env['designation.commission.line'].create(to_create)

    def action_populate_commission_lines(self):
        """Button: add missing payment-type lines to this rule."""
        for rule in self:
            rule._populate_missing_commission_lines()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Commission Lines Updated'),
                'message': _('All missing payment type lines have been added. Set rates for the ones you want to enable.'),
                'type': 'success',
                'sticky': False,
            },
        }

    @api.depends('designation_level_id', 'project_id')
    def _compute_name(self):
        for rule in self:
            base = rule.designation_level_id.name or _('Unnamed')
            if rule.project_id:
                rule.name = f"{base} — {rule.project_id.name}"
            else:
                rule.name = f"{base} — Global"

    # ── Analytics ───────────────────────────────────────────────

    def _compute_analytics(self):
        Employee = self.env['hr.employee']
        Plan = self.env['installment.plan']
        Commission = self.env['commission.record']
        for rule in self:
            job = rule.designation_level_id
            if not job:
                rule.employee_ids = Employee.browse()
                rule.employee_count = 0
                rule.plan_count = 0
                rule.commission_count = 0
                rule.total_earned = 0.0
                rule.total_pending = 0.0
                continue

            employees = Employee.search([('job_id', '=', job.id)])
            rule.employee_ids = employees
            rule.employee_count = len(employees)

            plan_domain = [('employee_id', 'in', employees.ids)]
            if rule.project_id:
                plan_domain.append(('project_id', '=', rule.project_id.id))
            rule.plan_count = Plan.search_count(plan_domain)

            comm_domain = [('employee_id', 'in', employees.ids)]
            if rule.project_id:
                comm_domain.append(('project_id', '=', rule.project_id.id))
            rule.commission_count = Commission.search_count(comm_domain)
            rule.total_earned = sum(Commission.search(
                comm_domain + [('state', 'in', ('approved', 'paid'))]
            ).mapped('commission_amount'))
            rule.total_pending = sum(Commission.search(
                comm_domain + [('state', 'in', ('forecast', 'new', 'pending', 'partial'))]
            ).mapped('commission_amount'))

    def action_view_employees(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Employees — %s') % (self.designation_level_id.name or ''),
            'res_model': 'hr.employee',
            'view_mode': 'kanban,list,form',
            'domain': [('id', 'in', self.employee_ids.ids)],
        }

    def action_view_plans(self):
        self.ensure_one()
        domain = [('employee_id', 'in', self.employee_ids.ids)]
        if self.project_id:
            domain.append(('project_id', '=', self.project_id.id))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Plans — %s') % self.name,
            'res_model': 'installment.plan',
            'view_mode': 'list,form,kanban,pivot,graph',
            'domain': domain,
        }

    def action_view_commissions(self):
        self.ensure_one()
        domain = [('employee_id', 'in', self.employee_ids.ids)]
        if self.project_id:
            domain.append(('project_id', '=', self.project_id.id))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Commissions — %s') % self.name,
            'res_model': 'commission.record',
            'view_mode': 'list,form,pivot,graph',
            'domain': domain,
        }

    # ── Dynamic helpers ─────────────────────────────────────────

    def get_commission_line(self, payment_type_code, product=None, plan_project=None):
        """Return the best-matching line for a payment-type code and optional product/project.

        Priority (most specific wins):
          1. scope_type='product'          — exact product match
          2. scope_type='product_category' — product's internal category match
          3. scope_type='project'          — matches the PLAN's project (not the rule's)
          4. scope_type='all'              — global fallback

        :param payment_type_code: str  e.g. 'BOOK', 'DOWN', 'INSTALL', 'REFERRAL'
        :param product: product.product record (optional)
        :param plan_project: project.project record from the installment plan (optional)
        :returns: single designation.commission.line recordset (may be empty)
        """
        self.ensure_one()
        candidates = self.commission_line_ids.filtered(
            lambda l: l.payment_type_id.code == payment_type_code
        )
        if not candidates:
            return self.env['designation.commission.line']

        if product:
            # 1. Exact product match (product.product → product.template)
            tmpl = product.product_tmpl_id if hasattr(product, 'product_tmpl_id') else product
            line = candidates.filtered(
                lambda l: l.scope_type == 'product' and l.product_id == tmpl
            )[:1]
            if line:
                return line
            # 2. Product category match
            line = candidates.filtered(
                lambda l: l.scope_type == 'product_category'
                and l.product_categ_id == product.categ_id
            )[:1]
            if line:
                return line

        # 3. Project-scoped line — match against the PLAN's project, not the rule's
        effective_project = plan_project or self.project_id
        line = candidates.filtered(
            lambda l: l.scope_type == 'project' and l.line_project_id == effective_project
        )[:1]
        if line:
            return line

        # 4. Global fallback
        return candidates.filtered(lambda l: l.scope_type == 'all')[:1]

    def get_commission_line_by_type(self, payment_type):
        """Return the commission line matching a payment-type record, or empty.

        :param payment_type: installment.payment.type record
        :returns: single designation.commission.line recordset (may be empty)
        """
        self.ensure_one()
        if not payment_type:
            return self.env['designation.commission.line']
        return self.commission_line_ids.filtered(
            lambda l: l.payment_type_id.id == payment_type.id
        )[:1]

    @api.model
    def _rule_company(self, project=None, company=None):
        """Which company's rate table applies (v19.0.2.1.94).

        The project decides, because the project is what the sale belongs to;
        only when there is no project does the active company decide. Never
        the user's allowed-company list — a manager with two companies open
        must still be paid this sale's company rate, not whichever rule the
        search happened to reach first."""
        if company:
            return company
        if project and project.company_id:
            return project.company_id
        return self.env.company

    @api.model
    def find_rule(self, designation_level, project, company=None):
        """Find the most-specific applicable rule.

        Precedence, most specific first (v19.0.2.1.94 added the company axis):
            1. this project, this company
            2. this project, no company   (shared across companies)
            3. no project,   this company
            4. no project,   no company

        Before the company axis existed this searched with no company filter
        at all, so in a multi-company database a rule belonging to ANOTHER
        company could win and pay the wrong rate — a money bug, not a
        visibility one. A blank company still means "every company", which is
        why every already-configured rule keeps behaving exactly as it does
        today."""
        if not designation_level:
            return self.browse()
        company = self._rule_company(project, company)
        base = [('designation_level_id', '=', designation_level.id), ('active', '=', True)]
        project_ids = [project.id] if project else []
        for project_leg in ([('project_id', '=', pid) for pid in project_ids]
                            + [('project_id', '=', False)]):
            for company_leg in [('company_id', '=', company.id), ('company_id', '=', False)]:
                rule = self.search(base + [project_leg, company_leg], limit=1)
                if rule:
                    return rule
        return self.browse()

    # ==================== INVESTMENT AMOUNT-SPLIT BALANCE ====================
    # The investment amount split (Company/Agency/Commission %, see
    # investment.record._get_amount_split_percents) reserves "Commission %"
    # as the pool that pays designation commissions. That pool must always
    # equal the sum of every designation's Investment Sale (INVEST) rate for
    # the project, so the promised split never silently drifts from what the
    # designation rules actually pay out.

    @api.model
    def _invest_percent_total_for_project(self, project):
        """Sum of Investment Sale (INVEST) percent rates across every
        designation with an applicable rule for ``project`` (a project-specific
        rule wins over the global fallback for that designation, same as
        ``find_rule``). Flat-amount lines are excluded — they can't be
        expressed as a percent of the investment amount.
        """
        if not project:
            return 0.0
        # sudo() bypasses record rules, so the company isolation rule does NOT
        # apply here — the company has to be filtered explicitly or this sums
        # another company's rate table into this project's total.
        company = self._rule_company(project)
        Rule = self.sudo()
        scope = [('company_id', 'in', (False, company.id))]
        global_rules = Rule.search(scope + [('project_id', '=', False), ('active', '=', True)])
        project_rules = Rule.search(scope + [('project_id', '=', project.id), ('active', '=', True)])
        by_designation = {rule.designation_level_id.id: rule for rule in global_rules}
        by_designation.update({rule.designation_level_id.id: rule for rule in project_rules})
        total = 0.0
        for rule in by_designation.values():
            line = rule.get_commission_line('INVEST', plan_project=project)
            if line and line.rate_type == 'percent':
                total += line.rate or 0.0
        return total

    @api.model
    def _invest_percent_total_global(self):
        """Sum of Investment Sale (INVEST) percent rates across every GLOBAL
        rule (``project_id`` empty) only — ignoring any project-specific
        override. Shown alongside ``_invest_percent_total_for_project``'s
        per-project effective total so the admin can see both "what this
        project actually resolves to" and "what the universal/global rate
        table alone would give," side by side. Informational only — never
        used to block anything."""
        Rule = self.sudo()   # sudo bypasses the company isolation rule: filter explicitly
        global_rules = Rule.search([
            ('company_id', 'in', (False, self.env.company.id)),
            ('project_id', '=', False), ('active', '=', True)])
        total = 0.0
        for rule in global_rules:
            line = rule.get_commission_line('INVEST')
            if line and line.rate_type == 'percent':
                total += line.rate or 0.0
        return total
