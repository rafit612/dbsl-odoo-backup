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

- ``investment.sb.line`` — the frozen recipient rows. Since v19.0.2.1.27,
  these are entirely SYSTEM-COMPUTED (no manual picking): at confirmation,
  ``mlm.commission.engine.generate_sb_lines()`` groups the frozen
  ``sb_candidate_ids`` by designation, resolves each designation's
  ``designation.sb.rule``, and splits that designation's rate equally among
  the eligible employees of that designation on this chain — each line's
  ``sb_rate`` is that already-divided, absolute percent of the base amount.

  Rows confirmed BEFORE v19.0.2.1.27 instead carry the OLD manually-picked
  ``share_percent`` (a share of a single flat pool, not an absolute rate) —
  that field and its old distribution formula are kept, untouched, purely so
  already-confirmed investments and in-flight installment plans keep paying
  EXACTLY what they always have. New rows never set ``share_percent``; old
  rows never have ``sb_rate``. ``mlm.commission.engine.distribute_sb_pool``
  branches per line on which field is populated — see that method's
  docstring for the two formulas.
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
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='record_id.maryland_voucher',
        store=True, index=True, readonly=True)
    employee_id = fields.Many2one(
        'hr.employee', string='Skipped Employee', required=True, index=True,
    )
    designation_id = fields.Many2one('hr.job', string='Designation')
    cascade_level = fields.Integer(string='Hierarchy Level')
    blocker_employee_id = fields.Many2one(
        'hr.employee', string='Commission Taken By',
        help='Duplicate skip: the nearer employee with the same designation who '
             'received the normal commission. Rank-inversion skip: the junior '
             'report immediately below this employee whose own hierarchy_level '
             'is more senior — the reason this employee was skipped.',
    )
    reason_type = fields.Selection([
        ('duplicate', 'Duplicate Designation'),
        ('rank_inversion', 'Rank Inversion'),
    ], string='Skip Reason', default='duplicate',
        help='Duplicate Designation: a nearer employee with the same designation '
             'already won the normal commission slot. Rank Inversion (v19.0.2.1.21): '
             'this employee\'s own hierarchy_level is more junior than the person '
             'immediately below them in this chain, so their title doesn\'t reflect '
             'real seniority here — they are skipped from normal commission and '
             'their designation is freed up for hierarchy-level-gap bridging.')
    reason = fields.Char(string='Eligibility Reason', compute='_compute_reason')
    company_id = fields.Many2one('res.company', related='record_id.company_id', store=True)

    @api.depends('employee_id', 'designation_id', 'blocker_employee_id', 'reason_type')
    def _compute_reason(self):
        for candidate in self:
            if candidate.reason_type == 'rank_inversion':
                candidate.reason = _(
                    'Skipped from %(desig)s commission — their own rank (level '
                    '%(level)s) is more junior than %(junior)s (level %(junior_level)s), '
                    'the person they manage in this chain, so it doesn\'t reflect real '
                    'seniority here.'
                ) % {
                    'desig': candidate.designation_id.name or _('their designation'),
                    'level': candidate.designation_id.hierarchy_level,
                    'junior': candidate.blocker_employee_id.name or _('their report'),
                    'junior_level': candidate.blocker_employee_id.job_id.hierarchy_level,
                }
            else:
                candidate.reason = _(
                    'Skipped from %(desig)s commission — %(blocker)s (nearer in the '
                    'hierarchy) already claims this designation slot in this chain.'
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
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='record_id.maryland_voucher',
        store=True, index=True, readonly=True)
    employee_id = fields.Many2one(
        'hr.employee', string='SB Employee', required=True, index=True,
    )
    designation_id = fields.Many2one(
        'hr.job', string='Designation', readonly=True,
        help='Which designation this line\'s rate was divided from. Only set '
             'on system-generated (post-v19.0.2.1.27) rows.',
    )
    sb_rule_id = fields.Many2one(
        'designation.sb.rule', string='Special Bonus Rule', readonly=True,
        ondelete='set null',
        help='Which Special Bonus rule resolved for this line\'s designation '
             'at generation time (audit trail). Only set on system-generated '
             '(post-v19.0.2.1.27) rows.',
    )
    sb_rate = fields.Float(
        string='Frozen SB Rate', digits='Commission Rate',
        help='This employee\'s frozen, absolute Special Bonus rate — this '
             'designation\'s configured SB %% (see Special Bonus Rules) '
             'divided by however many eligible employees of this designation '
             'exist on this specific chain. Computed automatically at '
             'confirmation; never manually edited.',
    )
    share_percent = fields.Float(
        string='Share % (legacy)', digits='Commission Rate',
        help='LEGACY field: share of a flat pool, used only by rows created '
             'before v19.0.2.1.27 (manual SB recipient picking). New rows use '
             '"Frozen SB Rate" instead. Kept so already-confirmed investments '
             'and in-flight installment plans keep paying exactly what they '
             'always have.',
    )
    company_id = fields.Many2one('res.company', related='record_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='record_id.currency_id', store=True)

    @api.constrains('share_percent')
    def _check_share_percent(self):
        for line in self:
            if line.share_percent and not (0 < line.share_percent <= 100):
                raise ValidationError(_(
                    'Special Bonus share %% must be between 0 and 100 (got %s).'
                ) % line.share_percent)

    @api.constrains('share_percent', 'record_id')
    def _check_group_total(self):
        """Legacy-row check only: the OLD manual-picking mechanism shared one
        flat pool, so those shares may total UP TO 100 (undistributed
        remainder goes to the company) but never MORE. System-generated rows
        (``sb_rate`` set) are independent per designation group and are never
        part of this check."""
        for record in self.mapped('record_id'):
            siblings = self.search([('record_id', '=', record.id), ('share_percent', '>', 0)])
            total = sum(siblings.mapped('share_percent'))
            if rate_compare(self.env, total, 100.0) > 0:
                raise ValidationError(_(
                    'Special Bonus shares on %(owner)s total %(total)s%% — they '
                    'cannot exceed 100%% of the SB pool. Leave the pool partly '
                    'undistributed (it stays with the company) or lower a share.'
                ) % {'owner': record.display_name, 'total': total})

    @api.constrains('employee_id', 'record_id')
    def _check_eligibility(self):
        """A SB recipient must be an eligible skipped same-designation upline
        for this investment, and must never be a normal-commission recipient
        on the same investment. Still enforced on system-generated rows as a
        safety net."""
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


class InvestmentRenewalSbLine(models.Model):
    """Frozen per-employee Special Bonus rate for a renewal year (Year 2
    onward), mirroring ``investment.sb.line`` but keyed to
    ``investment.renewal.line`` and always generated from
    ``designation.sb.rule.sb_renewal_rate`` (never the Year-1 rate). Generated
    once when the renewal schedule is created at confirmation — never
    regenerated later, same "paid as sold" guarantee as everything else in
    this module."""

    _name = 'investment.renewal.sb.line'
    _description = 'Investment Renewal Special Bonus Recipient'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    renewal_line_id = fields.Many2one(
        'investment.renewal.line', string='Renewal Line', required=True,
        ondelete='cascade', index=True,
    )
    employee_id = fields.Many2one(
        'hr.employee', string='SB Employee', required=True, index=True,
    )
    designation_id = fields.Many2one('hr.job', string='Designation', readonly=True)
    sb_rule_id = fields.Many2one(
        'designation.sb.rule', string='Special Bonus Rule', readonly=True,
        ondelete='set null',
    )
    sb_rate = fields.Float(
        string='Frozen SB Rate', digits='Commission Rate',
        help='This employee\'s frozen, absolute Special Bonus rate for this '
             'renewal year — this designation\'s configured renewal SB %% '
             'divided by however many eligible employees of this designation '
             'exist on this chain.',
    )
    company_id = fields.Many2one(
        'res.company', related='renewal_line_id.record_id.company_id', store=True,
    )
    currency_id = fields.Many2one(
        'res.currency', related='renewal_line_id.record_id.currency_id', store=True,
    )

    @api.constrains('employee_id')
    def _check_no_duplicate_employee(self):
        for line in self:
            dup = self.search_count([
                ('renewal_line_id', '=', line.renewal_line_id.id),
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
        help='Duplicate skip: the nearer employee with the same designation who '
             'received the normal commission. Rank-inversion skip: the junior '
             'report immediately below this employee whose own hierarchy_level '
             'is more senior — the reason this employee was skipped.',
    )
    reason_type = fields.Selection([
        ('duplicate', 'Duplicate Designation'),
        ('rank_inversion', 'Rank Inversion'),
    ], string='Skip Reason', default='duplicate')
    reason = fields.Char(string='Eligibility Reason', compute='_compute_reason')
    company_id = fields.Many2one('res.company', related='plan_id.company_id', store=True)

    @api.depends('employee_id', 'designation_id', 'blocker_employee_id', 'reason_type')
    def _compute_reason(self):
        for candidate in self:
            if candidate.reason_type == 'rank_inversion':
                candidate.reason = _(
                    'Skipped from %(desig)s commission — their own rank (level '
                    '%(level)s) is more junior than %(junior)s (level %(junior_level)s), '
                    'the person they manage in this chain, so it doesn\'t reflect real '
                    'seniority here.'
                ) % {
                    'desig': candidate.designation_id.name or _('their designation'),
                    'level': candidate.designation_id.hierarchy_level,
                    'junior': candidate.blocker_employee_id.name or _('their report'),
                    'junior_level': candidate.blocker_employee_id.job_id.hierarchy_level,
                }
            else:
                candidate.reason = _(
                    'Skipped from %(desig)s commission — %(blocker)s (nearer in the '
                    'hierarchy) already claims this designation slot in this chain.'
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
    designation_id = fields.Many2one(
        'hr.job', string='Designation', readonly=True,
        help='Which designation this line\'s rate was divided from. Only set '
             'on system-generated (post-v19.0.2.1.27) rows.',
    )
    sb_rule_id = fields.Many2one(
        'designation.sb.rule', string='Special Bonus Rule', readonly=True,
        ondelete='set null',
    )
    sb_rate = fields.Float(
        string='Frozen SB Rate', digits='Commission Rate',
        help='This employee\'s frozen, absolute Special Bonus rate, applied '
             'to every payment. Computed automatically at confirmation from '
             'Special Bonus Rules; never manually edited.',
    )
    share_percent = fields.Float(
        string='Share % (legacy)', digits='Commission Rate',
        help='LEGACY field: share of each payment\'s flat SB pool, used only '
             'by rows created before v19.0.2.1.27 (manual SB recipient '
             'picking). New rows use "Frozen SB Rate" instead.',
    )
    company_id = fields.Many2one('res.company', related='plan_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='plan_id.currency_id', store=True)

    @api.constrains('share_percent')
    def _check_share_percent(self):
        for line in self:
            if line.share_percent and not (0 < line.share_percent <= 100):
                raise ValidationError(_(
                    'Special Bonus share %% must be between 0 and 100 (got %s).'
                ) % line.share_percent)

    @api.constrains('share_percent', 'plan_id')
    def _check_group_total(self):
        for plan in self.mapped('plan_id'):
            siblings = self.search([('plan_id', '=', plan.id), ('share_percent', '>', 0)])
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
