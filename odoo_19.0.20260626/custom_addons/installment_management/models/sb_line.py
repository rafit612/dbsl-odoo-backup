# -*- coding: utf-8 -*-
"""Special Bonus (SB) — recipients and eligibility.

SB is a pool of the 100% amount-split (Year-1 rate + a Year-2-onward renewal
rate, both frozen at confirmation) distributed among the upline employees who
were SKIPPED from normal designation commission because a nearer employee with
the SAME designation already took that designation's single commission slot.

Two models:

- ``investment.sb.candidate`` — the FROZEN eligible list. At confirmation the
  cascade records, per skipped upline, who they are, their designation, and
  which nearer employee (the "blocker") took the normal commission for that
  designation. This is the paid-as-sold eligibility snapshot: later hierarchy
  or promotion changes never re-open or re-close an already-confirmed
  investment's SB eligibility.

- ``investment.sb.line`` — the admin's manual selection: which eligible
  employees receive SB and each one's share of the pool. Unlike In-charge
  (shares must total exactly 100), SB shares may total LESS than 100 — the
  undistributed remainder of the pool stays with the company. A selected
  employee must appear in the eligible candidate set and must never be a
  normal-commission recipient.
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .precision_utils import rate_compare


class InvestmentSbCandidate(models.Model):
    _name = 'investment.sb.candidate'
    _description = 'Investment Special Bonus Eligible Upline (frozen)'
    _order = 'cascade_level, id'

    record_id = fields.Many2one(
        'investment.record', string='Investment', required=True,
        ondelete='cascade', index=True,
    )
    employee_id = fields.Many2one(
        'hr.employee', string='Skipped Employee', required=True, index=True,
    )
    designation_id = fields.Many2one('hr.job', string='Designation')
    cascade_level = fields.Integer(string='Hierarchy Level')
    blocker_employee_id = fields.Many2one(
        'hr.employee', string='Commission Taken By',
        help='The nearer employee with the same designation who received the '
             'normal designation commission, causing this employee to be skipped.',
    )
    reason = fields.Char(string='Eligibility Reason', compute='_compute_reason')
    company_id = fields.Many2one('res.company', related='record_id.company_id', store=True)

    @api.depends('employee_id', 'designation_id', 'blocker_employee_id')
    def _compute_reason(self):
        for candidate in self:
            candidate.reason = _(
                'Skipped from %(desig)s commission — %(blocker)s (nearer in the '
                'hierarchy) already received it.'
            ) % {
                'desig': candidate.designation_id.name or _('their designation'),
                'blocker': candidate.blocker_employee_id.name or _('a nearer upline'),
            }


class InvestmentSbLine(models.Model):
    _name = 'investment.sb.line'
    _description = 'Investment Special Bonus Recipient'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    record_id = fields.Many2one(
        'investment.record', string='Investment', required=True,
        ondelete='cascade', index=True,
    )
    employee_id = fields.Many2one(
        'hr.employee', string='SB Employee', required=True, index=True,
    )
    share_percent = fields.Float(
        string='Share %', digits='Commission Rate', required=True,
        help='Share of the Special Bonus pool this employee receives. All SB '
             'lines together may total up to 100%%; any undistributed remainder '
             'stays with the company.',
    )
    company_id = fields.Many2one('res.company', related='record_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='record_id.currency_id', store=True)

    @api.constrains('share_percent')
    def _check_share_percent(self):
        for line in self:
            if not (0 < line.share_percent <= 100):
                raise ValidationError(_(
                    'Special Bonus share %% must be between 0 and 100 (got %s).'
                ) % line.share_percent)

    @api.constrains('share_percent', 'record_id')
    def _check_group_total(self):
        """SB pool is a ceiling, not an exact fill: the shares on a record may
        total UP TO 100 (undistributed remainder goes to the company), but
        never MORE than 100 — that would pay out more than the pool holds."""
        for record in self.mapped('record_id'):
            siblings = self.search([('record_id', '=', record.id)])
            total = sum(siblings.mapped('share_percent'))
            if rate_compare(self.env, total, 100.0) > 0:
                raise ValidationError(_(
                    'Special Bonus shares on %(owner)s total %(total)s%% — they '
                    'cannot exceed 100%% of the SB pool. Leave the pool partly '
                    'undistributed (it stays with the company) or lower a share.'
                ) % {'owner': record.display_name, 'total': total})

    @api.constrains('employee_id', 'record_id')
    def _check_eligibility(self):
        """A selected SB recipient must be an eligible skipped same-designation
        upline for this investment, and must never be a normal-commission
        recipient on the same investment."""
        for line in self:
            record = line.record_id
            if not record:
                continue
            eligible_ids = record._get_sb_eligible_employee_ids()
            if line.employee_id.id not in eligible_ids:
                raise ValidationError(_(
                    '%(emp)s is not eligible for Special Bonus on %(rec)s. Only '
                    'upline employees skipped from normal commission (because a '
                    'nearer same-designation employee was paid) may receive SB.'
                ) % {'emp': line.employee_id.display_name, 'rec': record.display_name})

    @api.constrains('employee_id')
    def _check_no_duplicate_employee(self):
        for line in self:
            dup = self.search_count([
                ('record_id', '=', line.record_id.id),
                ('employee_id', '=', line.employee_id.id),
                ('id', '!=', line.id),
            ])
            if dup:
                raise ValidationError(_(
                    '%s appears more than once in the Special Bonus recipients.'
                ) % line.employee_id.display_name)


class InstallmentPlanSbCandidate(models.Model):
    _name = 'installment.plan.sb.candidate'
    _description = 'Installment Plan Special Bonus Eligible Upline (frozen)'
    _order = 'cascade_level, id'

    plan_id = fields.Many2one(
        'installment.plan', string='Installment Plan', required=True,
        ondelete='cascade', index=True,
    )
    employee_id = fields.Many2one(
        'hr.employee', string='Skipped Employee', required=True, index=True,
    )
    designation_id = fields.Many2one('hr.job', string='Designation')
    cascade_level = fields.Integer(string='Hierarchy Level')
    blocker_employee_id = fields.Many2one(
        'hr.employee', string='Commission Taken By',
        help='The nearer employee with the same designation who received the '
             'normal designation commission, causing this employee to be skipped.',
    )
    reason = fields.Char(string='Eligibility Reason', compute='_compute_reason')
    company_id = fields.Many2one('res.company', related='plan_id.company_id', store=True)

    @api.depends('employee_id', 'designation_id', 'blocker_employee_id')
    def _compute_reason(self):
        for candidate in self:
            candidate.reason = _(
                'Skipped from %(desig)s commission — %(blocker)s (nearer in the '
                'hierarchy) already received it.'
            ) % {
                'desig': candidate.designation_id.name or _('their designation'),
                'blocker': candidate.blocker_employee_id.name or _('a nearer upline'),
            }


class InstallmentPlanSbLine(models.Model):
    _name = 'installment.plan.sb.line'
    _description = 'Installment Plan Special Bonus Recipient'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    plan_id = fields.Many2one(
        'installment.plan', string='Installment Plan', required=True,
        ondelete='cascade', index=True,
    )
    employee_id = fields.Many2one(
        'hr.employee', string='SB Employee', required=True, index=True,
    )
    share_percent = fields.Float(
        string='Share %', digits='Commission Rate', required=True,
        help='Share of each payment\'s Special Bonus pool this employee receives. '
             'All SB lines together may total up to 100%%; any undistributed '
             'remainder stays with the company.',
    )
    company_id = fields.Many2one('res.company', related='plan_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='plan_id.currency_id', store=True)

    @api.constrains('share_percent')
    def _check_share_percent(self):
        for line in self:
            if not (0 < line.share_percent <= 100):
                raise ValidationError(_(
                    'Special Bonus share %% must be between 0 and 100 (got %s).'
                ) % line.share_percent)

    @api.constrains('share_percent', 'plan_id')
    def _check_group_total(self):
        for plan in self.mapped('plan_id'):
            siblings = self.search([('plan_id', '=', plan.id)])
            total = sum(siblings.mapped('share_percent'))
            if rate_compare(self.env, total, 100.0) > 0:
                raise ValidationError(_(
                    'Special Bonus shares on %(owner)s total %(total)s%% — they '
                    'cannot exceed 100%% of the SB pool.'
                ) % {'owner': plan.display_name, 'total': total})

    @api.constrains('employee_id', 'plan_id')
    def _check_eligibility(self):
        for line in self:
            plan = line.plan_id
            if not plan:
                continue
            eligible_ids = plan._get_plan_sb_eligible_employee_ids()
            if line.employee_id.id not in eligible_ids:
                raise ValidationError(_(
                    '%(emp)s is not eligible for Special Bonus on %(rec)s. Only '
                    'upline employees skipped from normal commission (a nearer '
                    'same-designation employee was paid) may receive SB.'
                ) % {'emp': line.employee_id.display_name, 'rec': plan.display_name})

    @api.constrains('employee_id')
    def _check_no_duplicate_employee(self):
        for line in self:
            dup = self.search_count([
                ('plan_id', '=', line.plan_id.id),
                ('employee_id', '=', line.employee_id.id),
                ('id', '!=', line.id),
            ])
            if dup:
                raise ValidationError(_(
                    '%s appears more than once in the Special Bonus recipients.'
                ) % line.employee_id.display_name)
