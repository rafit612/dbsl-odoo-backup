# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RoyaltyConfig(models.Model):
    _name = 'royalty.config'
    _description = 'Royalty Configuration (per Project)'
    _order = 'project_id'

    project_id = fields.Many2one(
        'project.project', string='Project', required=True, ondelete='cascade',
        domain="[('is_real_estate', '=', True)]",
    )

    # Multi-company (v19.0.2.1.94): a royalty config follows its project.
    # Left blank when the config is global, which keeps it shared — the
    # same 'blank means every company' convention the isolation rules use.
    company_id = fields.Many2one(
        'res.company', string='Company', related='project_id.company_id',
        store=True, index=True, readonly=True)
    frequency = fields.Selection([
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('half_yearly', 'Half-Yearly'),
        ('yearly', 'Yearly'),
        ('profit_window', 'Profit Window (e.g., months 12–16)'),
    ], default='yearly', required=True)

    # Profit window fields (only when frequency = profit_window)
    profit_window_start_month = fields.Integer(
        string='Window Start Month',
        default=12,
        help='Within each investment year, month number when the payout window opens (1–24).',
    )
    profit_window_end_month = fields.Integer(
        string='Window End Month',
        default=16,
        help='Within each investment year, month number when the payout window closes (1–24).',
    )

    # Distribution split (image 1: 16-20% to investors + ~9-13% to staff hierarchy)
    investor_share_percent = fields.Float(
        string='Investor Share %', digits='Commission Rate', default=16.0,
        help='Percentage of yearly royalty pool that goes to the investor directly.',
    )
    staff_share_percent = fields.Float(
        string='Staff Hierarchy Share %', digits='Commission Rate', default=13.0,
        help='Percentage that gets distributed across the upline staff via designation rates.',
    )
    total_payout_percent = fields.Float(
        string='Total Payout %', compute='_compute_total_payout', store=True,
    )

    note = fields.Html()

    # Odoo 19 ignores _sql_constraints; table objects must be declared this way.
    _project_uniq = models.Constraint('UNIQUE(project_id)', 'Only one royalty configuration per project.')

    @api.depends('investor_share_percent', 'staff_share_percent')
    def _compute_total_payout(self):
        for record in self:
            record.total_payout_percent = (record.investor_share_percent or 0.0) + (record.staff_share_percent or 0.0)

    @api.constrains('profit_window_start_month', 'profit_window_end_month', 'frequency')
    def _check_window(self):
        for record in self:
            if record.frequency == 'profit_window':
                if not (1 <= record.profit_window_start_month <= 24):
                    raise ValidationError(_('Window start month must be between 1 and 24.'))
                if record.profit_window_end_month < record.profit_window_start_month:
                    raise ValidationError(_('Window end month must be >= start month.'))

    @api.constrains('investor_share_percent', 'staff_share_percent')
    def _check_payout_percentages(self):
        for record in self:
            if record.investor_share_percent < 0 or record.staff_share_percent < 0:
                raise ValidationError(_('Royalty share percentages cannot be negative.'))
            if record.total_payout_percent > 100:
                raise ValidationError(_('Total royalty payout percentage cannot exceed 100%.'))
