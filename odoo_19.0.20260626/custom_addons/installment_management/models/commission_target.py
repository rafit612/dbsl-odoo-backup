# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from dateutil.relativedelta import relativedelta


class CommissionTarget(models.Model):
    _name = 'commission.target'
    _description = 'Commission Target'
    _order = 'period_start desc, employee_id'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'

    name = fields.Char(
        string='Name',
        compute='_compute_name',
        store=True,
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        tracking=True,
    )
    department_id = fields.Many2one(
        related='employee_id.department_id',
        string='Department',
        store=True,
    )
    job_id = fields.Many2one(
        related='employee_id.job_id',
        string='Job Position',
        store=True,
    )
    period_start = fields.Date(
        string='Period Start',
        required=True,
        tracking=True,
    )
    period_end = fields.Date(
        string='Period End',
        required=True,
        tracking=True,
    )

    # Target & Achievement
    target_amount = fields.Monetary(
        string='Target Amount',
        required=True,
        currency_field='currency_id',
        tracking=True,
    )
    achieved_amount = fields.Monetary(
        string='Achieved Amount',
        compute='_compute_achievement',
        store=True,
        currency_field='currency_id',
    )
    achievement_rate = fields.Float(
        string='Achievement Rate (%)',
        compute='_compute_achievement',
        store=True,
    )

    # Tiered Commission Rates
    rate_0_50 = fields.Float(
        string='Rate 0-50%',
        default=1.0,
        help='Commission percentage when achievement is 0-50%',
    )
    rate_50_80 = fields.Float(
        string='Rate 50-80%',
        default=2.0,
        help='Commission percentage when achievement is 50-80%',
    )
    rate_80_100 = fields.Float(
        string='Rate 80-100%',
        default=3.0,
        help='Commission percentage when achievement is 80-100%',
    )
    rate_100_plus = fields.Float(
        string='Rate 100%+',
        default=5.0,
        help='Commission percentage when achievement exceeds 100%',
    )
    active_rate = fields.Float(
        string='Active Commission Rate (%)',
        compute='_compute_active_rate',
        store=True,
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('closed', 'Closed'),
    ], string='Status', default='draft', required=True, tracking=True)

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
    )

    @api.depends('employee_id', 'period_start', 'period_end')
    def _compute_name(self):
        for record in self:
            if record.employee_id and record.period_start:
                period = record.period_start.strftime('%b %Y')
                record.name = f"{record.employee_id.name} - {period}"
            else:
                record.name = _('New Target')

    @api.depends('employee_id', 'period_start', 'period_end', 'target_amount')
    def _compute_achievement(self):
        for record in self:
            if not record.employee_id or not record.period_start or not record.period_end:
                record.achieved_amount = 0.0
                record.achievement_rate = 0.0
                continue

            # Sum posted invoices linked to this employee's plans within the period
            invoices = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('installment_plan_id.employee_id', '=', record.employee_id.id),
                ('invoice_date', '>=', record.period_start),
                ('invoice_date', '<=', record.period_end),
                ('company_id', '=', record.company_id.id),
            ])
            record.achieved_amount = sum(invoices.mapped('amount_total'))
            record.achievement_rate = (
                (record.achieved_amount / record.target_amount * 100)
                if record.target_amount else 0.0
            )

    @api.depends('achievement_rate', 'rate_0_50', 'rate_50_80', 'rate_80_100', 'rate_100_plus')
    def _compute_active_rate(self):
        for record in self:
            rate = record.achievement_rate
            if rate >= 100:
                record.active_rate = record.rate_100_plus
            elif rate >= 80:
                record.active_rate = record.rate_80_100
            elif rate >= 50:
                record.active_rate = record.rate_50_80
            else:
                record.active_rate = record.rate_0_50

    @api.constrains('period_start', 'period_end')
    def _check_period(self):
        for record in self:
            if record.period_start and record.period_end:
                if record.period_start > record.period_end:
                    raise ValidationError(_('Period start must be before period end.'))

    @api.constrains('target_amount')
    def _check_target_amount(self):
        for record in self:
            if record.target_amount <= 0:
                raise ValidationError(_('Target amount must be greater than zero.'))

    def action_activate(self):
        for record in self:
            record.state = 'active'

    def action_close(self):
        for record in self:
            record.state = 'closed'

    def action_reset_to_draft(self):
        for record in self:
            record.state = 'draft'

    @api.model
    def cron_generate_monthly_targets(self):
        """Auto-create targets for all commission-enabled employees for the current month."""
        today = fields.Date.today()
        period_start = today.replace(day=1)
        period_end = (period_start + relativedelta(months=1, days=-1))

        employees = self.env['hr.employee'].search([
            ('job_id.enable_commission', '=', True),
        ])

        created = 0
        for employee in employees:
            existing = self.search([
                ('employee_id', '=', employee.id),
                ('period_start', '=', period_start),
                ('period_end', '=', period_end),
            ], limit=1)
            if existing:
                continue

            monthly_target = (
                employee.job_id.monthly_target
                if hasattr(employee.job_id, 'monthly_target')
                else 1000000
            )

            self.create({
                'employee_id': employee.id,
                'period_start': period_start,
                'period_end': period_end,
                'target_amount': monthly_target,
                'state': 'active',
            })
            created += 1

        return created
