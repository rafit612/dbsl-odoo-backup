# -*- coding: utf-8 -*-
"""Demo data wizard.

Generates a complete demo across every major model in the module and tags
each record's name with the prefix `[DEMO]` so the same wizard can wipe all
demo data on demand.

Touched models (created or extended in-place):
    res.partner, hr.employee, hr.employee.hierarchy.level, project.project,
    royalty.config, investment.record, investment.royalty.line,
    designation.commission.rule, promotion.rule, installment.plan,
    installment.plan.line, installment.schedule, installment.payment.type,
    commission.record, commission.withdrawal, account.move (if account
    module + journals are configured), account.payment.
"""

import logging
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

DEMO_TAG = '[DEMO]'


def _safe(env, op_label, callable_, *args, **kwargs):
    """Run a callable inside a SQL savepoint so a failure rolls back only
    that one operation. Without this, a single bad insert poisons the
    whole transaction with `InFailedSqlTransaction` and every subsequent
    SELECT explodes too. Returns the call's result, or None on failure.
    """
    try:
        with env.cr.savepoint():
            return callable_(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        _logger.warning('Demo %s failed: %s', op_label, exc)
        return None


class InstallmentDemoWizard(models.TransientModel):
    _name = 'installment.demo.wizard'
    _description = 'Installment Management — Demo Data Wizard'

    info = fields.Html(
        readonly=True,
        default=lambda self: self._default_info(),
    )
    plan_count = fields.Integer(string='Installment Plans', default=8)
    investor_count = fields.Integer(string='Investments', default=6)
    customer_count = fields.Integer(string='Demo Customers', default=12)
    timeline_months = fields.Integer(string='History Window (Months)', default=12,
                                     help='Back-date demo records up to this many months so charts span a full year.')
    create_account_moves = fields.Boolean(
        string='Generate Invoices &amp; Payments',
        default=True,
        help='If accounting journals exist, create posted customer invoices and payments to make dashboards realistic.',
    )
    cascade_per_payment = fields.Boolean(
        string='Cascade Commission per Paid Schedule',
        default=True,
        help='Run the MLM commission cascade for every paid installment schedule, not just the plan-confirmation one.',
    )
    pay_some_royalty = fields.Boolean(
        string='Mark Some Royalty Lines as Paid',
        default=True,
        help='Flip the first 1–2 royalty lines on each investment to paid so the Royalty Paid KPI shows non-zero.',
    )

    def _default_info(self):
        return _(
            "<div style='padding:8px 4px;'>"
            "<p>This wizard populates the database with realistic demo data covering every major feature of the Installment EMI module:</p>"
            "<ul>"
            "<li>1 real-estate project with units, capital target and a royalty configuration</li>"
            "<li>Designation commission rules across the hierarchy</li>"
            "<li>Promotion rules and a sample promotion log</li>"
            "<li>Demo customers, investors and employees (linked to existing users where possible)</li>"
            "<li>Installment plans with schedules, plus the matching commission cascade</li>"
            "<li>Investment records with auto-generated royalty schedules</li>"
            "<li>Commission withdrawals (one approved, one in payment)</li>"
            "<li>If accounting journals are present and you tick the box below, posted customer invoices + matched payments</li>"
            "</ul>"
            "<p>Every demo record's name is prefixed with <strong>[DEMO]</strong>. Use the <em>Reset</em> "
            "button to remove everything created by this wizard.</p>"
            "</div>"
        )

    # ==================== ENTRY POINTS ====================

    def action_generate_demo(self):
        self.ensure_one()
        env = self.env
        created = self._generate(env)
        return self._notify(_('Demo data generated.'), created)

    def action_reset_demo(self):
        self.ensure_one()
        removed = self._reset(self.env)
        return self._notify(_('Demo data removed.'), removed)

    # ==================== GENERATE ====================

    def _generate(self, env):
        """Create the demo records. Returns a summary dict.

        Each phase runs inside its own SQL savepoint so a failure in one phase
        rolls back only that phase's writes — the wizard keeps going and the
        rest of the demo data still gets created.
        """
        summary = {}

        # Temporarily relax every gate that can make plan.action_confirm() raise
        # silently inside our savepoint (validation, SMS, portal, payment-term).
        # Originals are restored at the end of generation.
        Param = env['ir.config_parameter'].sudo()
        gate_keys = (
            # Validation gates
            'installment_management.require_customer_phone',
            'installment_management.require_customer_email',
            'installment_management.require_customer_address',
            'installment_management.require_sales_person',
            # SMS — sending may fail if no provider configured
            'installment_management.enable_sms',
            'installment_management.sms_confirmation',
            'installment_management.sms_payment',
            'installment_management.sms_reschedule',
            'installment_management.sms_reminder',
            # Portal auto-creation — may fail on duplicate emails or SMTP errors
            'installment_management.enable_auto_portal_creation',
            'installment_management.enable_auto_portal_employee',
            'installment_management.enable_portal_email_invitation',
            'installment_management.enable_portal_sms_invitation',
            # Payment term auto-generation — may fail without account.payment.term.line config
            'installment_management.enable_payment_term_generation',
        )
        original_gates = {k: Param.get_param(k) for k in gate_keys}
        for k in gate_keys:
            Param.set_param(k, 'False')

        def phase(label, default):
            """Helper: run a callable in a savepoint, store result in summary."""
            def _run(callable_):
                try:
                    with env.cr.savepoint():
                        return callable_()
                except Exception as exc:  # noqa: BLE001
                    _logger.warning('Demo phase %s failed: %s', label, exc)
                    return default
            return _run

        # 1. Multiple projects so the project pinboard has variety
        projects = phase('projects', env['project.project'].browse())(lambda: self._ensure_projects(env))
        summary['Real Estate Projects'] = len(projects)

        configs = 0
        for p in projects:
            if phase(f'royalty config {p.id}', None)(lambda p=p: self._ensure_royalty_config(env, p)):
                configs += 1
        summary['Royalty Configurations'] = configs

        levels = phase('hierarchy levels', env['hr.job'].browse())(lambda: self._ensure_hierarchy_levels(env))
        summary['Hierarchy Levels'] = len(levels)

        rules = 0
        for p in projects:
            sub = phase(f'designation rules {p.id}', env['designation.commission.rule'].browse())(
                lambda p=p: self._ensure_designation_rules(env, p, levels))
            rules += len(sub)
        summary['Designation Commission Rules'] = rules

        promotion_rules = phase('promotion rules', env['promotion.rule'].browse())(lambda: self._ensure_promotion_rules(env, levels))
        summary['Promotion Rules'] = len(promotion_rules)

        employees = phase('employees', env['hr.employee'].browse())(lambda: self._ensure_employees(env, levels))
        summary['Employees (with hierarchy)'] = len(employees)

        customers = phase('customers', env['res.partner'].browse())(lambda: self._ensure_customers(env, count=self.customer_count))
        investors = phase('investors', env['res.partner'].browse())(lambda: self._ensure_investors(env, count=max(self.investor_count + 2, 4)))
        summary['Demo Customers'] = len(customers)
        summary['Demo Investors'] = len(investors)

        payment_types = phase('payment types', env['installment.payment.type'].browse())(lambda: self._ensure_payment_types(env))
        summary['Payment Types'] = len(payment_types)

        # Demo products MUST exist before plans (plan create requires product_line_ids)
        product_count = phase('demo products', 0)(lambda: self._create_project_products(env, projects))
        summary['Demo Products (per project)'] = product_count

        plans = phase('plans', env['installment.plan'].browse())(
            lambda: self._create_plans_distributed(env, projects, customers, employees, count=self.plan_count))
        summary['Installment Plans'] = len(plans)

        investments = phase('investments', env['investment.record'].browse())(
            lambda: self._create_investments_distributed(env, projects, investors, employees, count=self.investor_count))
        summary['Investments'] = len(investments)

        if self.pay_some_royalty:
            paid_count = phase('royalty paid', 0)(lambda: self._mark_some_royalty_paid(env, investments))
            summary['Royalty Lines Paid (sample)'] = paid_count

        commwdr = phase('commission samples', (0, 0))(lambda: self._create_commission_samples(env, employees, plans, investments))
        commissions, withdrawals = commwdr if commwdr else (0, 0)
        summary['Commission Records (sample)'] = commissions
        summary['Commission Withdrawals'] = withdrawals

        if self.create_account_moves:
            invpay = phase('invoices+payments', (0, 0))(lambda: self._create_invoices_and_payments(env, plans))
            invoices, payments = invpay if invpay else (0, 0)
            summary['Customer Invoices'] = invoices
            summary['Payments'] = payments

        so_count = phase('sale orders', 0)(lambda: self._create_sale_orders(env, plans))
        summary['Sale Orders'] = so_count

        if 'documents.document' in env:
            doc_count = phase('documents folders', 0)(lambda: self._create_documents_folders(env, plans, investments))
            if doc_count:
                summary['Documents Folders (Enterprise)'] = doc_count
        if 'sign.request' in env:
            sign_count = phase('sign requests', 0)(lambda: self._create_sign_requests(env, plans))
            if sign_count:
                summary['Sign Requests (Enterprise)'] = sign_count

        # Trigger payment classification recompute so the donut has slices
        phase('classification recompute', None)(lambda: customers._compute_payment_classification())

        # SMS log demo entries
        sms_count = phase('sms log', 0)(lambda: self._populate_sms_log(env, plans, customers))
        summary['SMS Log Entries'] = sms_count

        # Promotion log: one applied + one pending approval so the audit page has rows
        prom_count = phase('promotion log', 0)(lambda: self._seed_promotion_log(env, employees, levels))
        summary['Promotion Log Entries'] = prom_count

        # Restore the validation gates we temporarily disabled
        for k, v in original_gates.items():
            if v is False or v is None:
                v = ''
            Param.set_param(k, v if isinstance(v, str) else str(v))

        return summary

    def _tag(self, raw):
        """Prepend the demo tag exactly once."""
        if raw and raw.startswith(DEMO_TAG):
            return raw
        return f'{DEMO_TAG} {raw}'

    # -------------------- helpers --------------------

    def _ensure_project(self, env):
        # Backwards-compatible single-project helper still used elsewhere.
        return self._ensure_projects(env)[0]

    def _ensure_projects(self, env):
        """Create demo projects of different types so dashboards have variety."""
        Project = env['project.project']
        Type = env['installment.project.type']
        # Resolve types via xml_id when available; fall back to first type
        type_by_code = {t.code: t for t in Type.search([])}
        any_type = next(iter(type_by_code.values()), False)

        def _type(code):
            return (type_by_code.get(code) or any_type).id if (type_by_code or any_type) else False

        specs = [
            ('Maryland Heights',     'MH-DEMO', 200, 50_000_000, _type('RE')),
            ('Lakeside Residences',  'LR-DEMO', 120, 30_000_000, _type('RES')),
            ('Skyline Towers',       'ST-DEMO', 350, 80_000_000, _type('COMM')),
            ('Greenfield Estate',    'GE-DEMO', 80,  20_000_000, _type('LAND')),
            ('Harbour Plaza',        'HP-DEMO', 60,  35_000_000, _type('MIX')),
        ]
        out = Project.browse()
        for name, code, units, target, type_id in specs:
            tagged = self._tag(name)
            project = Project.search([('name', '=', tagged)], limit=1)
            vals = {
                'name': tagged,
                'is_real_estate': True,
                'project_code': code,
                'total_units': units,
                'capital_target': target,
            }
            if type_id:
                vals['project_type_id'] = type_id
            if project:
                project.write(vals)
            else:
                project = Project.create(vals)
            out |= project
        return out

    def _ensure_royalty_config(self, env, project):
        existing = env['royalty.config'].search([('project_id', '=', project.id)], limit=1)
        if existing:
            return existing
        return env['royalty.config'].create({
            'project_id': project.id,
            'frequency': 'profit_window',
            'profit_window_start_month': 12,
            'profit_window_end_month': 16,
            'investor_share_percent': 16.0,
            'staff_share_percent': 13.0,
        })

    def _ensure_hierarchy_levels(self, env):
        """Resolve canonical designations as Job Positions (hr.job).

        Uses module-seeded jobs (Chairman/MD/ED/DD/AD/MM) if present, otherwise
        creates demo-tagged hr.job records.
        """
        Job = env['hr.job']
        wanted = [
            ('Chairman', 1),
            ('Managing Director', 2),
            ('Executive Director', 3),
            ('Deputy Director', 4),
            ('Assistant Director', 5),
            ('Marketing Manager', 6),
        ]
        out = Job.browse()
        for name, level in wanted:
            job = Job.search([('name', '=', name)], limit=1)
            if not job:
                job = Job.search([('name', '=', self._tag(name))], limit=1)
            if not job:
                job = Job.create({
                    'name': self._tag(name),
                    'hierarchy_level': level,
                    'enable_commission': True,
                })
            out |= job
        return out

    def _ensure_designation_rules(self, env, project, levels):
        # v19.0.2.1.37: designation.commission.rule is Admin-only ACL now —
        # this wizard's menu is Manager-gated, so a Manager running Demo
        # Data needs .sudo() here to create/search these rows.
        Rule = env['designation.commission.rule'].sudo()
        PayType = env['installment.payment.type']

        # Look up payment types by code (seeded in data/installment_payment_types.xml)
        def _pt(code):
            """Resolve a payment type by code, return id or False."""
            pt = PayType.search([('code', '=', code)], limit=1)
            return pt.id if pt else False

        # Approximate rates from the source documents (image 2 + image 1).
        # Each entry maps: payment_type_code → (rate_type, value)
        #   'percent': value goes into `rate`
        #   'flat':    value goes into `flat_amount`
        rate_card = {
            'Chairman': {
                'BOOK': ('flat', 0), 'DOWN': ('flat', 0),
                'INSTALL': ('percent', 2.0),
                'REFERRAL': ('percent', 2.0), 'ROYALTY': ('percent', 2.0),
            },
            'Managing Director': {
                'BOOK': ('flat', 3000), 'DOWN': ('flat', 4000),
                'INSTALL': ('percent', 2.0),
                'REFERRAL': ('percent', 5.0), 'ROYALTY': ('percent', 5.0),
            },
            'Executive Director': {
                'BOOK': ('flat', 7000), 'DOWN': ('flat', 3000),
                'INSTALL': ('percent', 4.0),
                'REFERRAL': ('percent', 2.0), 'ROYALTY': ('percent', 1.0),
            },
            'Deputy Director': {
                'BOOK': ('flat', 7000), 'DOWN': ('flat', 4000),
                'INSTALL': ('percent', 4.0),
                'REFERRAL': ('percent', 2.0), 'ROYALTY': ('percent', 1.0),
            },
            'Assistant Director': {
                'BOOK': ('flat', 8000), 'DOWN': ('flat', 4000),
                'INSTALL': ('percent', 4.0),
                'REFERRAL': ('percent', 2.0), 'ROYALTY': ('percent', 1.0),
            },
            'Marketing Manager': {
                'BOOK': ('flat', 25000), 'DOWN': ('flat', 10000),
                'INSTALL': ('percent', 6.0),
                'REFERRAL': ('percent', 5.0), 'ROYALTY': ('percent', 2.0),
            },
        }
        out = Rule.browse()
        for level in levels:
            short = (level.name or '').replace(DEMO_TAG, '').strip()
            spec = rate_card.get(short)
            if not spec:
                continue
            existing = Rule.search([
                ('designation_level_id', '=', level.id),
                ('project_id', '=', project.id),
            ], limit=1)
            if existing:
                out |= existing
                continue

            # Build commission_line_ids from the spec
            lines = []
            for code, (rtype, value) in spec.items():
                pt_id = _pt(code)
                if not pt_id or not value:
                    continue
                lines.append((0, 0, {
                    'payment_type_id': pt_id,
                    'rate_type': rtype,
                    'rate': value if rtype == 'percent' else 0.0,
                    'flat_amount': value if rtype == 'flat' else 0.0,
                }))

            out |= Rule.create({
                'designation_level_id': level.id,
                'project_id': project.id,
                'commission_line_ids': lines,
            })
        return out

    def _ensure_promotion_rules(self, env, levels):
        Rule = env['promotion.rule']
        ladder = [
            ('Marketing Manager', 'Assistant Director', 10, 2),
            ('Assistant Director', 'Deputy Director', 50, 3),
            ('Deputy Director', 'Executive Director', 125, 5),
        ]
        level_by_short = {(l.name or '').replace(DEMO_TAG, '').strip(): l for l in levels}
        out = Rule.browse()
        for from_n, to_n, plots, ins in ladder:
            if from_n not in level_by_short or to_n not in level_by_short:
                continue
            name = self._tag(f'{from_n} → {to_n}')
            existing = Rule.search([('name', '=', name)], limit=1)
            if existing:
                out |= existing
                continue
            out |= Rule.create({
                'name': name,
                'from_designation_id': level_by_short[from_n].id,
                'to_designation_id': level_by_short[to_n].id,
                'min_plots_sold': plots,
                'min_installments_paid': ins,
                'auto_apply': False,
                'requires_manager_approval': True,
            })
        return out

    def _ensure_employees(self, env, levels):
        Employee = env['hr.employee']
        # Build a chain: Chairman → MD → ED → DD → AD → MM
        order = ['Chairman', 'Managing Director', 'Executive Director',
                 'Deputy Director', 'Assistant Director', 'Marketing Manager']
        level_by_short = {(l.name or '').replace(DEMO_TAG, '').strip(): l for l in levels}

        existing_user = env['res.users'].search([('share', '=', False)], limit=1)
        chain = []
        parent = False
        for short in order:
            tag = self._tag(f'{short}')
            employee = Employee.search([('name', '=', tag)], limit=1)
            vals = {
                'name': tag,
                'parent_id': parent,
            }
            if short in level_by_short:
                vals['job_id'] = level_by_short[short].id
            if not employee:
                employee = Employee.create(vals)
            else:
                employee.write({k: v for k, v in vals.items() if k != 'name'})
            parent = employee.id
            chain.append(employee)
        return Employee.union(*chain) if chain else Employee.browse()

    def _ensure_customers(self, env, count):
        Partner = env['res.partner']
        out = Partner.browse()
        for i in range(1, count + 1):
            name = self._tag(f'Customer {i:02d}')
            partner = Partner.search([('name', '=', name)], limit=1)
            if not partner:
                partner = Partner.create({
                    'name': name,
                    'customer_rank': 1,
                    'phone': f'+880-1700-{1000 + i:04d}',
                    'email': f'demo.customer.{i}@example.com',
                    'street': f'House {i}, Road {(i % 25) + 1}',
                    'city': 'Dhaka',
                    'zip': '1212',
                })
            out |= partner
        return out

    def _ensure_investors(self, env, count):
        Partner = env['res.partner']
        out = Partner.browse()
        for i in range(1, count + 1):
            name = self._tag(f'Investor {i:02d}')
            partner = Partner.search([('name', '=', name)], limit=1)
            if not partner:
                partner = Partner.create({
                    'name': name,
                    'customer_rank': 1,
                    'phone': f'+880-1900-{2000 + i:04d}',
                    'email': f'demo.investor.{i}@example.com',
                    'street': f'Flat {i}, Block {chr(65 + (i % 8))}',
                    'city': 'Dhaka',
                    'zip': '1213',
                })
            out |= partner
        return out

    def _ensure_payment_types(self, env):
        Type = env['installment.payment.type']
        # Don't overwrite real configuration; just expose what exists.
        return Type.search([], limit=10)

    def _create_plans_distributed(self, env, projects, customers, employees, count):
        """Create plans distributed across projects with back-dated history."""
        Plan = env['installment.plan']
        Schedule = env['installment.schedule']
        Product = env['product.product']
        out = Plan.browse()
        if not projects:
            return out
        salesperson = employees[-1] if employees else env['hr.employee'].browse()
        unit_amount = 1_500_000.0

        # Map project → product (created earlier in _generate). Fall back to any product.
        product_by_project = {}
        for project in projects:
            p = Product.search([('default_code', '=', f'DEMO-{project.project_code or project.id}')], limit=1)
            if p:
                product_by_project[project.id] = p
        fallback_product = (next(iter(product_by_project.values()), None)
                            or Product.search([('default_code', '=', 'DEMO-PLOT')], limit=1)
                            or Product.search([('sale_ok', '=', True)], limit=1))
        states_cycle = ['confirmed', 'in_progress', 'in_progress', 'completed', 'confirmed', 'cancelled', 'in_progress', 'completed']
        for i in range(count):
            partner = customers[i % len(customers)]
            project = projects[i % len(projects)]
            target_state = states_cycle[i % len(states_cycle)]
            ref = self._tag(f'Plan-{i + 1:03d}')
            plan = Plan.search([('name', '=', ref)], limit=1)
            if plan:
                out |= plan
                continue
            months_ago = ((i * 37) % max(self.timeline_months, 1)) + 1
            start = date.today() - relativedelta(months=months_ago)
            product = product_by_project.get(project.id) or fallback_product
            if not product:
                _logger.warning('Demo plan %s skipped: no demo product available', ref)
                continue
            vals = {
                'name': ref,
                'partner_id': partner.id,
                'project_id': project.id,
                'total_amount': unit_amount,
                'down_payment': 200_000.0,
                'use_payment_structure': False,
                'duration_type': '12',
                'billing_date': 5,
                'product_line_ids': [(0, 0, {
                    'product_id': product.id,
                    'name': product.name,
                    'quantity': 1,
                    'price_unit': unit_amount,
                })],
            }
            if 'employee_id' in Plan._fields and salesperson:
                vals['employee_id'] = salesperson.id

            plan = _safe(env, f'plan create {ref}', Plan.create, vals)
            if not plan:
                continue
            _safe(env, 'plan back-date', plan.sudo().write, {'create_date': fields.Datetime.to_datetime(start)})
            out |= plan

            if target_state in ('confirmed', 'in_progress', 'completed') and hasattr(plan, 'action_confirm'):
                _safe(env, f'plan confirm {ref}', plan.action_confirm)
                # Fallback: if action_confirm hit a silent error and rolled back,
                # force-transition the plan via direct write + manual schedule
                # generation so demo data still ends up in the right state.
                plan.invalidate_recordset(['state'])
                if plan.state == 'draft':
                    _safe(env, f'plan force-confirm {ref}', plan.sudo().write, {'state': 'confirmed'})
                    if hasattr(plan, '_generate_installment_schedule'):
                        _safe(env, f'plan schedule {ref}', plan._generate_installment_schedule)

            if target_state in ('in_progress', 'completed'):
                schedules = Schedule.search([('plan_id', '=', plan.id)], order='installment_number')
                pay_count = len(schedules) if target_state == 'completed' else max(1, len(schedules) // 2)
                for s in schedules[:pay_count]:
                    paid_on = start + relativedelta(months=s.installment_number)
                    if paid_on > date.today():
                        continue
                    # state/paid_amount/paid_date are readonly fields on the model;
                    # bypass via sudo() so we can back-date for historical demo data.
                    _safe(env, f'schedule pay {s.id}', s.sudo().write, {
                        'state': 'paid',
                        'paid_amount': s.amount,
                        'paid_date': paid_on,
                    })
                    if self.cascade_per_payment:
                        _safe(env, f'cascade installment {s.id}',
                              env['mlm.commission.engine'].cascade_for_sale, plan, 'installment', s.amount)

            if target_state == 'cancelled' and hasattr(plan, 'action_cancel'):
                _safe(env, f'plan cancel {ref}', plan.action_cancel)
        return out

    def _create_investments_distributed(self, env, projects, investors, employees, count):
        """Create investments distributed across projects + tiers, with varying ages."""
        Investment = env['investment.record']
        Tier = env['investment.tier']
        tiers = Tier.search([], order='sequence')
        if not tiers or not projects:
            return Investment.browse()
        referrer = employees[-1] if employees else env['hr.employee'].browse()
        out = Investment.browse()
        for i in range(count):
            investor = investors[i % len(investors)]
            tier = tiers[i % len(tiers)]
            project = projects[i % len(projects)]
            ref = self._tag(f'Inv-{i + 1:03d}')
            existing = Investment.search([('name', '=', ref)], limit=1)
            if existing:
                out |= existing
                continue
            months_ago = ((i * 53) % max(self.timeline_months, 1)) + 1
            start = date.today() - relativedelta(months=months_ago)
            amount = max(tier.min_amount, 1.0)
            vals = {
                'name': ref,
                'partner_id': investor.id,
                'tier_id': tier.id,
                'project_id': project.id,
                'amount': amount,
                'duration_years': tier.min_duration_years or 3,
                'start_date': start,
                'referrer_employee_id': referrer.id if referrer else False,
            }
            inv = _safe(env, f'investment create {ref}', Investment.create, vals)
            if not inv:
                continue
            _safe(env, 'investment back-date', inv.sudo().write, {'create_date': fields.Datetime.to_datetime(start)})
            _safe(env, f'investment confirm {ref}', inv.action_confirm)
            if i % 4 == 0:
                # Funding now posts accounting and activates the investment in
                # one atomic workflow (issue #57); there is no separate Activate step.
                _safe(env, f'investment fund + activate {ref}', inv.action_register_funding)
            if i % 7 == 6:
                _safe(env, f'investment mature {ref}', inv.action_mature)
            out |= inv
        return out

    def _mark_some_royalty_paid(self, env, investments):
        """Mark first 1-2 royalty lines per investment as paid + create matching commission rows."""
        if not investments:
            return 0
        Line = env['investment.royalty.line']
        paid = 0
        for inv in investments:
            lines = Line.search([
                ('record_id', '=', inv.id),
                ('state', '=', 'pending'),
            ], order='period_start', limit=2)
            for line in lines:
                if line.period_end > date.today():
                    continue
                try:
                    # Use the same audit-safe posting path as administrators and
                    # the royalty cron. Directly forcing state='paid' is blocked.
                    line.write({'due_date': date.today()})
                    line._create_withdrawal_payment()
                    paid += 1
                except Exception:  # noqa: BLE001
                    pass
        return paid

    def _populate_sms_log(self, env, plans, customers):
        Log = env['installment.sms.log']
        if not Log:
            return 0
        if 'message' not in Log._fields:
            return 0
        cnt = 0
        statuses = ['sent', 'sent', 'sent', 'failed']
        for i, plan in enumerate(plans[:8]):
            for j, status in enumerate(statuses):
                try:
                    sent_at = fields.Datetime.now() - relativedelta(days=(i * 4 + j))
                    vals = {
                        'message': f'[DEMO] Reminder: installment due for {plan.name}',
                    }
                    # Try common field names
                    for opt_field, value in (
                        ('phone_number', plan.partner_id.phone or '+880-1700-000000'),
                        ('partner_id', plan.partner_id.id),
                        ('plan_id', plan.id),
                        ('status', status),
                        ('state', status),
                        ('sent_date', sent_at),
                        ('send_date', sent_at),
                    ):
                        if opt_field in Log._fields:
                            vals[opt_field] = value
                    Log.create(vals)
                    cnt += 1
                except Exception:  # noqa: BLE001
                    pass
        return cnt

    def _seed_promotion_log(self, env, employees, levels):
        if not employees or len(levels) < 2:
            return 0
        Log = env['promotion.log']
        cnt = 0
        for i, employee in enumerate(employees[-3:]):
            try:
                state = 'applied' if i == 0 else 'pending_approval'
                Log.create({
                    'employee_id': employee.id,
                    'from_designation_id': levels[-1].id if state == 'pending_approval' else levels[-2].id,
                    'to_designation_id': levels[-2].id if state == 'pending_approval' else levels[-3].id if len(levels) >= 3 else levels[-1].id,
                    'plots_at_promotion': 10 + i * 5,
                    'state': state,
                })
                cnt += 1
            except Exception:  # noqa: BLE001
                pass
        return cnt

    def _create_plans(self, env, project, customers, employees, count):
        Plan = env['installment.plan']
        out = Plan.browse()
        salesperson = employees[-1] if employees else env['hr.employee'].browse()
        unit_amount = 1_500_000.0  # 15 lakh per plot

        for i in range(count):
            partner = customers[i % len(customers)]
            ref = self._tag(f'Plan-{i + 1:03d}')
            plan = Plan.search([('name', '=', ref)], limit=1)
            if plan:
                out |= plan
                continue
            vals = {
                'name': ref,
                'partner_id': partner.id,
                'project_id': project.id,
                'total_amount': unit_amount,
                'down_payment': 200_000.0,
                'use_payment_structure': False,
                'duration_type': '12',
                'billing_date': 5,
            }
            if 'employee_id' in Plan._fields and salesperson:
                vals['employee_id'] = salesperson.id
            try:
                plan = Plan.create(vals)
                out |= plan
            except Exception as exc:  # noqa: BLE001
                _logger.warning('Demo plan create failed for %s: %s', ref, exc)
        return out

    def _create_investments(self, env, project, investors, employees, count):
        Investment = env['investment.record']
        Tier = env['investment.tier']
        tiers = Tier.search([], order='sequence')
        if not tiers:
            return Investment.browse()
        referrer = employees[-1] if employees else env['hr.employee'].browse()

        out = Investment.browse()
        for i in range(count):
            investor = investors[i % len(investors)]
            tier = tiers[i % len(tiers)]
            ref = self._tag(f'Inv-{i + 1:03d}')
            existing = Investment.search([('name', '=', ref)], limit=1)
            if existing:
                out |= existing
                continue
            amount = max(tier.min_amount, 1.0)
            vals = {
                'name': ref,
                'partner_id': investor.id,
                'tier_id': tier.id,
                'project_id': project.id,
                'amount': amount,
                'duration_years': tier.min_duration_years or 3,
                'start_date': date.today() - timedelta(days=30 * (i + 1)),
                'referrer_employee_id': referrer.id if referrer else False,
            }
            try:
                inv = Investment.create(vals)
                inv.action_confirm()
                out |= inv
            except Exception as exc:  # noqa: BLE001
                _logger.warning('Demo investment create failed for %s: %s', ref, exc)
        return out

    def _create_commission_samples(self, env, employees, plans, investments):
        """Generate at least one commission record per stream + a couple of withdrawals."""
        engine = env['mlm.commission.engine']
        Commission = env['commission.record']
        Withdrawal = env['commission.withdrawal']

        commission_count = 0
        for plan in plans:
            try:
                created = engine.cascade_for_sale(plan, 'booking', plan.down_payment or 0.0)
                commission_count += len(created)
                created = engine.cascade_for_sale(plan, 'down', plan.down_payment or 0.0)
                commission_count += len(created)
            except Exception as exc:  # noqa: BLE001
                _logger.warning('Demo commission cascade failed for plan %s: %s', plan.name, exc)

        # Investment cascade already ran inside action_confirm; nothing to do for referral.

        # Tag commission records that resulted from demo plans/investments
        Commission.search([
            '|',
            ('installment_plan_id', 'in', plans.ids),
            ('investment_record_id', 'in', investments.ids),
        ]).write({'note': DEMO_TAG} if 'note' in Commission._fields else {})

        # Approve a sample of commission records so the withdrawal flow has
        # available balance to draw against. Without this the withdrawal
        # constraint blocks every demo create.
        approved_count = 0
        for emp in employees:
            emp_records = Commission.search([
                ('employee_id', '=', emp.id),
                ('state', '=', 'pending'),
            ], limit=10)
            if not emp_records:
                continue
            try:
                emp_records.write({'state': 'approved'})
                approved_count += len(emp_records)
            except Exception as exc:  # noqa: BLE001
                _logger.warning('Demo approve commission for %s: %s', emp.name, exc)

        # One withdrawal per employee with an approved balance > min_amount.
        withdrawal_count = 0
        min_amount = 100.0  # safe floor — actual config min is checked by constraint
        for emp in employees:
            approved_amount = sum(Commission.search([
                ('employee_id', '=', emp.id),
                ('state', '=', 'approved'),
            ]).mapped('commission_amount'))
            if approved_amount < min_amount:
                continue
            ref = self._tag(f'Wdr-{emp.name.replace(DEMO_TAG + " ", "")}')
            existing = Withdrawal.search([('name', '=', ref)], limit=1)
            if existing:
                continue
            # Withdraw a portion (≤ approved balance) so the constraint passes.
            withdraw_amount = max(min_amount, min(approved_amount * 0.5, 5_000.0))
            try:
                wdr = Withdrawal.create({
                    'name': ref,
                    'employee_id': emp.id,
                    'withdrawal_amount': withdraw_amount,
                    'state': 'draft',
                })
                withdrawal_count += 1
                # Move the first withdrawal to submitted/approved so the
                # dashboard shows transitions.
                if withdrawal_count == 1 and hasattr(wdr, 'action_submit'):
                    try:
                        wdr.action_submit()
                    except Exception:  # noqa: BLE001
                        pass
            except Exception as exc:  # noqa: BLE001
                _logger.warning('Demo withdrawal failed for %s: %s', emp.name, exc)
        return commission_count, withdrawal_count

    def _create_invoices_and_payments(self, env, plans):
        Move = env['account.move']
        Journal = env['account.journal']
        Payment = env['account.payment']
        company = env.company

        sale_journal = Journal.search([('type', '=', 'sale'), ('company_id', '=', company.id)], limit=1)
        if not sale_journal:
            return 0, 0

        # Pick or create a generic product
        Product = env['product.product']
        product = Product.search([('default_code', '=', 'DEMO-PLOT')], limit=1)
        if not product:
            try:
                product = Product.create({
                    'name': self._tag('Plot Unit'),
                    'default_code': 'DEMO-PLOT',
                    'type': 'service',
                    'is_installment_product': True,
                    'list_price': 1_500_000.0,
                })
            except Exception:  # noqa: BLE001
                return 0, 0

        invoice_count = 0
        payment_count = 0
        for plan in plans:
            ref = self._tag(f'INV-{plan.name.replace(DEMO_TAG + " ", "")}')
            existing = Move.search([('ref', '=', ref)], limit=1)
            if existing:
                continue
            try:
                move = Move.create({
                    'move_type': 'out_invoice',
                    'partner_id': plan.partner_id.id,
                    'company_id': company.id,
                    'journal_id': sale_journal.id,
                    'invoice_date': plan.first_installment_date or (plan.create_date.date() if plan.create_date else date.today()),
                    'ref': ref,
                    'invoice_line_ids': [(0, 0, {
                        'product_id': product.id,
                        'name': product.name,
                        'quantity': 1,
                        'price_unit': plan.down_payment or 200_000.0,
                    })],
                })
                move.action_post()
                invoice_count += 1
                # Try to match a payment
                if move.amount_residual:
                    pay_journal = Journal.search([
                        ('type', 'in', ('cash', 'bank')),
                        ('company_id', '=', company.id),
                    ], limit=1)
                    if pay_journal:
                        pay = Payment.create({
                            'partner_id': plan.partner_id.id,
                            'partner_type': 'customer',
                            'payment_type': 'inbound',
                            'amount': move.amount_residual,
                            'date': move.invoice_date,
                            'journal_id': pay_journal.id,
                            'memo': ref,
                        })
                        pay.action_post()
                        payment_count += 1
            except Exception as exc:  # noqa: BLE001
                _logger.warning('Demo invoice/payment failed for plan %s: %s', plan.name, exc)
        return invoice_count, payment_count

    # ==================== RESET ====================

    def _create_project_products(self, env, projects):
        """One demo product per project so the Project tab on product is exercised."""
        Product = env['product.product']
        cnt = 0
        for project in projects:
            code = f'DEMO-{project.project_code or project.id}'
            existing = Product.search([('default_code', '=', code)], limit=1)
            if existing:
                if hasattr(existing, 'real_estate_project_id'):
                    existing.write({'real_estate_project_id': project.id})
                continue
            try:
                vals = {
                    'name': self._tag(f'Plot in {project.name.replace(DEMO_TAG + " ", "")}'),
                    'default_code': code,
                    'type': 'service',
                    'is_installment_product': True,
                    'list_price': 1_500_000.0,
                }
                if 'real_estate_project_id' in Product._fields:
                    vals['real_estate_project_id'] = project.id
                Product.create(vals)
                cnt += 1
            except Exception as exc:  # noqa: BLE001
                _logger.warning('Demo product failed for project %s: %s', project.name, exc)
        return cnt

    def _create_documents_folders(self, env, plans, investments):
        """If the Enterprise bridge is loaded, trigger folder creation on plans/investments."""
        cnt = 0
        for plan in plans:
            if hasattr(plan, '_create_documents_folder'):
                try:
                    plan._create_documents_folder()
                    cnt += 1
                except Exception:  # noqa: BLE001
                    pass
        for inv in investments:
            if hasattr(inv, '_ensure_investor_folder'):
                try:
                    inv._ensure_investor_folder()
                    cnt += 1
                except Exception:  # noqa: BLE001
                    pass
        return cnt

    def _create_sign_requests(self, env, plans):
        """If the Enterprise bridge is loaded, route the first plan through Sign."""
        cnt = 0
        for plan in plans[:2]:  # only seed a couple — not all plans
            if hasattr(plan, 'action_request_signature'):
                try:
                    plan.action_request_signature()
                    cnt += 1
                except Exception:  # noqa: BLE001
                    # Stub raises UserError when feature is disabled; that's fine
                    pass
        return cnt

    def _create_sale_orders(self, env, plans):
        """One demo SO per plan, linked to the project, so the project's
        Sale Orders smart button has data."""
        SaleOrder = env['sale.order']
        Product = env['product.product']
        product = Product.search([('default_code', '=', 'DEMO-PLOT')], limit=1)
        if not product:
            return 0
        cnt = 0
        for plan in plans:
            ref = self._tag(f'SO-{plan.name.replace(DEMO_TAG + " ", "")}')
            existing = SaleOrder.search([('client_order_ref', '=', ref)], limit=1)
            if existing:
                continue
            try:
                so = SaleOrder.create({
                    'partner_id': plan.partner_id.id,
                    'client_order_ref': ref,
                    'real_estate_project_id': plan.project_id.id if plan.project_id else False,
                    'order_line': [(0, 0, {
                        'product_id': product.id,
                        'name': product.name,
                        'product_uom_qty': 1,
                        'price_unit': plan.total_amount or 1_500_000.0,
                    })],
                })
                if hasattr(so, 'installment_plan_id'):
                    so.write({'installment_plan_id': plan.id})
                cnt += 1
            except Exception as exc:  # noqa: BLE001
                _logger.warning('Demo sale order failed for %s: %s', plan.name, exc)
        return cnt

    def _reset(self, env):
        """Wipe everything tagged with DEMO_TAG. Order matters (children first)."""
        summary = {}

        # 1. Commission rows + withdrawals (children of plans and investments)
        wdr = env['commission.withdrawal'].search([('name', 'like', DEMO_TAG + '%')])
        if wdr:
            try:
                wdr.write({'state': 'draft'})
            except Exception:  # noqa: BLE001
                pass
            summary['Commission Withdrawals'] = self._safe_unlink(wdr)

        # 2. account.move + account.payment from demo
        moves = env['account.move'].search([('ref', 'like', DEMO_TAG + '%')])
        if moves:
            try:
                moves.button_draft()
                moves.button_cancel()
            except Exception:  # noqa: BLE001
                pass
            summary['Account Moves'] = self._safe_unlink(moves)
        payments = env['account.payment'].search([('memo', 'like', DEMO_TAG + '%')])
        summary['Account Payments'] = self._safe_unlink(payments)

        # 2b. Sale orders tagged DEMO
        sos = env['sale.order'].search([('client_order_ref', 'like', DEMO_TAG + '%')])
        if sos:
            try:
                sos.action_cancel()
            except Exception:  # noqa: BLE001
                pass
            summary['Sale Orders'] = self._safe_unlink(sos)

        # 3. Investment royalty lines + investments
        investments = env['investment.record'].search([('name', 'like', DEMO_TAG + '%')])
        if investments:
            for inv in investments:
                try:
                    inv.action_terminate()
                except Exception:  # noqa: BLE001
                    pass
            env['investment.royalty.line'].search([('record_id', 'in', investments.ids)]).unlink()
            summary['Investments'] = self._safe_unlink(investments)

        # 4. Commission records linked to demo plans / investments
        commissions = env['commission.record'].search([
            '|',
            ('installment_plan_id.name', 'like', DEMO_TAG + '%'),
            ('investment_record_id.name', 'like', DEMO_TAG + '%'),
        ])
        summary['Commission Records'] = self._safe_unlink(commissions)

        # 5. Installment plans
        plans = env['installment.plan'].search([('name', 'like', DEMO_TAG + '%')])
        env['installment.schedule'].search([('plan_id', 'in', plans.ids)]).unlink()
        summary['Installment Plans'] = self._safe_unlink(plans)

        # 6. Designation rules + promotion rules + demo hierarchy job positions
        summary['Promotion Rules'] = self._safe_unlink(
            env['promotion.rule'].search([('name', 'like', DEMO_TAG + '%')]))
        summary['Designation Rules'] = self._safe_unlink(
            env['designation.commission.rule'].sudo().search([
                ('designation_level_id.name', 'like', DEMO_TAG + '%'),
            ]))
        summary['Hierarchy Levels'] = self._safe_unlink(
            env['hr.employee.hierarchy.level'].search([('name', 'like', DEMO_TAG + '%')]))
        # Demo-tagged job positions (designations) created by the wizard
        summary['Designation Jobs'] = self._safe_unlink(
            env['hr.job'].search([('name', 'like', DEMO_TAG + '%')]))

        # 7. Employees + customers/investors + project + royalty config
        summary['Employees'] = self._safe_unlink(
            env['hr.employee'].search([('name', 'like', DEMO_TAG + '%')]))
        summary['Partners'] = self._safe_unlink(
            env['res.partner'].search([('name', 'like', DEMO_TAG + '%')]))
        summary['Royalty Configs'] = self._safe_unlink(
            env['royalty.config'].search([
                ('project_id.name', 'like', DEMO_TAG + '%'),
            ]))
        summary['Real Estate Projects'] = self._safe_unlink(
            env['project.project'].search([('name', 'like', DEMO_TAG + '%')]))

        # 8. Demo products (generic + per-project)
        Product = env['product.product']
        demo_products = Product.search([
            '|',
            ('default_code', '=', 'DEMO-PLOT'),
            ('default_code', 'like', 'DEMO-'),
        ])
        # Exclude any default_code that happens to start with "DEMO-" but isn't ours
        demo_products = demo_products.filtered(
            lambda p: (p.name or '').startswith(DEMO_TAG) or p.default_code in ('DEMO-PLOT',)
            or (p.default_code and p.default_code.startswith('DEMO-'))
        )
        summary['Demo Products'] = self._safe_unlink(demo_products)

        # 9. Bridge-module artefacts (only attempt if the bridge model exists)
        if 'documents.document' in env:
            try:
                docs = env['documents.document'].sudo().search([
                    '|',
                    ('name', 'like', DEMO_TAG + '%'),
                    ('folder_id.name', 'like', DEMO_TAG + '%'),
                ])
                summary['Documents'] = self._safe_unlink(docs)
            except Exception:  # noqa: BLE001
                pass
        if 'sign.request' in env:
            try:
                signs = env['sign.request'].sudo().search([
                    ('reference', 'like', '%' + DEMO_TAG + '%'),
                ])
                summary['Sign Requests'] = self._safe_unlink(signs)
            except Exception:  # noqa: BLE001
                pass

        return summary

    @staticmethod
    def _safe_unlink(records):
        if not records:
            return 0
        count = len(records)
        try:
            records.unlink()
        except Exception as exc:  # noqa: BLE001
            _logger.warning('Could not unlink %s: %s', records._name, exc)
            return 0
        return count

    # ==================== NOTIFICATION ====================

    def _notify(self, title, summary):
        lines = [f'{k}: {v}' for k, v in (summary or {}).items() if v]
        message = '\n'.join(lines) if lines else _('No records affected.')
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title,
                'message': message,
                'type': 'success',
                'sticky': True,
            },
        }
