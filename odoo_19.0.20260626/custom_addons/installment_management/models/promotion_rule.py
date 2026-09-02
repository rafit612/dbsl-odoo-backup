# -*- coding: utf-8 -*-

import logging
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class PromotionRule(models.Model):
    _name = 'promotion.rule'
    _description = 'Promotion Rule (sales-threshold ladder)'
    _order = 'sequence, from_designation_id'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    from_designation_id = fields.Many2one(
        'hr.job', string='From Designation', required=True,
    )
    to_designation_id = fields.Many2one(
        'hr.job', string='To Designation', required=True,
    )

    # Multi-company (v19.0.2.1.94): a promotion ladder is per company.
    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company)

    min_plots_sold = fields.Integer(string='Minimum Plots Sold', default=10)
    min_installments_paid = fields.Integer(
        string='Minimum Installments Paid (per plot)', default=2,
        help='A plot only counts toward the threshold once this many of its installments have been paid.',
    )
    evaluation_window_months = fields.Integer(
        string='Evaluation Window (Months)', default=12,
        help='Look back this many months when counting plots sold. 0 = lifetime.',
    )

    auto_apply = fields.Boolean(
        string='Auto-Apply', default=False,
        help='If enabled, the cron promotes employees automatically. Otherwise an activity is created for the manager.',
    )
    requires_manager_approval = fields.Boolean(
        string='Requires Manager Approval', default=True,
    )

    note = fields.Html()

    # ==================== EVALUATION ====================

    @api.model
    def cron_evaluate_promotions(self):
        rules = self.search([('active', '=', True)])
        for rule in rules:
            rule._evaluate()

    def _evaluate(self):
        """Evaluate this rule across all employees currently at from_designation."""
        self.ensure_one()
        Employee = self.env['hr.employee']
        Plan = self.env['installment.plan']
        Schedule = self.env['installment.schedule']
        PromotionLog = self.env['promotion.log']

        cutoff = False
        if self.evaluation_window_months:
            cutoff = fields.Date.today() - relativedelta(months=self.evaluation_window_months)

        # v19.0.2.1.94: a promotion ladder belongs to one company, so it may
        # only promote that company's employees. The cron runs with every
        # company allowed, so without this leg a rule configured for company A
        # would promote company B's staff onto company A's designation.
        candidate_domain = [
            ('job_id', '=', self.from_designation_id.id),
            ('active', '=', True),
        ]
        if self.company_id:
            candidate_domain.append(('company_id', '=', self.company_id.id))
        candidates = Employee.search(candidate_domain)

        for employee in candidates:
            plan_domain = [('employee_id', '=', employee.id), ('state', 'in', ('confirmed', 'in_progress', 'completed'))]
            if self.company_id:
                plan_domain.append(('company_id', '=', self.company_id.id))
            if cutoff:
                plan_domain.append(('create_date', '>=', fields.Datetime.to_datetime(cutoff)))
            plans = Plan.search(plan_domain)

            qualifying = 0
            for plan in plans:
                paid_count = Schedule.search_count([
                    ('plan_id', '=', plan.id), ('state', '=', 'paid'),
                ])
                if paid_count >= self.min_installments_paid:
                    qualifying += 1
                if qualifying >= self.min_plots_sold:
                    break

            if qualifying < self.min_plots_sold:
                continue

            # Already promoted via this rule recently?
            already = PromotionLog.search([
                ('employee_id', '=', employee.id),
                ('triggered_by_rule_id', '=', self.id),
            ], limit=1)
            if already:
                continue

            if self.auto_apply and not self.requires_manager_approval:
                self._apply_promotion(employee, qualifying)
            else:
                self._request_approval(employee, qualifying)

    def _apply_promotion(self, employee, plots_at_promotion):
        old_designation = employee.job_id
        employee.job_id = self.to_designation_id.id
        self.env['promotion.log'].create({
            'employee_id': employee.id,
            'from_designation_id': old_designation.id if old_designation else False,
            'to_designation_id': self.to_designation_id.id,
            'triggered_by_rule_id': self.id,
            'plots_at_promotion': plots_at_promotion,
            'state': 'applied',
        })
        _logger.info('Auto-promoted %s from %s to %s', employee.name, old_designation.name, self.to_designation_id.name)

    def _request_approval(self, employee, plots_at_promotion):
        log = self.env['promotion.log'].create({
            'employee_id': employee.id,
            'from_designation_id': employee.job_id.id,
            'to_designation_id': self.to_designation_id.id,
            'triggered_by_rule_id': self.id,
            'plots_at_promotion': plots_at_promotion,
            'state': 'pending_approval',
        })
        if employee.parent_id and employee.parent_id.user_id:
            log.activity_schedule(
                'mail.mail_activity_data_todo',
                summary=_('Promotion approval needed: %s') % employee.name,
                user_id=employee.parent_id.user_id.id,
            )
