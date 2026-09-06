# -*- coding: utf-8 -*-
"""In-charge commission.

A small pool (typically 1% — configurable on product, project overrides) cut
from every sale and distributed among the "in-charge" employees added on the
individual investment / installment plan. The per-record share percentages
must always total exactly 100 — each in-charge gets share% OF the pool.

Two pool methods (``incharge_type``):

- ``percent``: pool = incharge_percent% of the full amount. This percent is
  part of the 100% amount-split equation
  (Company + Agency + Commission + In-charge + Special Bonus = 100).
- ``above_base``: a base price is configured; the pool is incharge_percent%
  of the amount ABOVE the base price (the premium). Nothing is due when the
  sale doesn't exceed the base price. This variant lives on the premium and
  is NOT part of the 100% split equation.

On the investment side the pool can optionally DECLINE in renewal years
(year 2 → maturity) via a per-year rate table; the applicable rate and pool
base are frozen onto each renewal line at confirmation ("paid as sold").
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class InchargeYearRate(models.Model):
    """Declining in-charge rate for renewal years (year >= 2).

    Rows belong to either a product template or a project (project overrides,
    same precedence as every other setting). Missing years pay 0.
    """
    _name = 'incharge.year.rate'
    _description = 'In-charge Renewal Year Rate'
    _order = 'year_number'

    product_tmpl_id = fields.Many2one(
        'product.template', string='Product', ondelete='cascade', index=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project', ondelete='cascade', index=True,
    )
    year_number = fields.Integer(
        string='Year', required=True, default=2,
        help='Investment year (year 1 is the sale itself; renewals start at year 2).',
    )
    rate = fields.Float(
        string='In-charge %', digits=(5, 2), required=True,
        help='In-charge pool percent for this renewal year (of the same base as year 1).',
    )

    _product_year_uniq = models.Constraint(
        'UNIQUE(product_tmpl_id, year_number)',
        'Only one in-charge rate per year per product.',
    )
    _project_year_uniq = models.Constraint(
        'UNIQUE(project_id, year_number)',
        'Only one in-charge rate per year per project.',
    )

    @api.constrains('year_number', 'rate', 'product_tmpl_id', 'project_id')
    def _check_values(self):
        for row in self:
            if row.year_number < 2:
                raise ValidationError(_('In-charge year rates start at year 2 (year 1 is the sale itself).'))
            if row.rate < 0:
                raise ValidationError(_('In-charge year rate cannot be negative.'))
            if not row.product_tmpl_id and not row.project_id:
                raise ValidationError(_('An in-charge year rate must belong to a product or a project.'))


class InchargeLineMixin(models.AbstractModel):
    """Shared shape of the per-record in-charge distribution lines."""
    _name = 'incharge.line.mixin'
    _description = 'In-charge Line Mixin'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    employee_id = fields.Many2one(
        'hr.employee', string='In-charge Employee', required=True, index=True,
    )
    share_percent = fields.Float(
        string='Share %', digits=(5, 2), required=True,
        help='Share of the in-charge pool this employee receives. '
             'All lines on the record must total exactly 100%.',
    )

    @api.constrains('share_percent')
    def _check_share_percent(self):
        for line in self:
            if not (0 < line.share_percent <= 100):
                raise ValidationError(_('In-charge share %% must be between 0 and 100 (got %s).') % line.share_percent)

    @api.model
    def _validate_shares_total(self, lines, owner_label):
        """Blocking check: the share percentages must total exactly 100."""
        if not lines:
            return
        total = sum(lines.mapped('share_percent'))
        if abs(total - 100.0) > 0.01:
            raise ValidationError(_(
                'In-charge shares on %(owner)s must total exactly 100%% '
                '(currently %(total)s%%) — the pool is fully distributed, no less, no more.'
            ) % {'owner': owner_label, 'total': total})


class InvestmentInchargeLine(models.Model):
    _name = 'investment.incharge.line'
    _description = 'Investment In-charge Line'
    _inherit = ['incharge.line.mixin']

    record_id = fields.Many2one(
        'investment.record', string='Investment', required=True,
        ondelete='cascade', index=True,
    )
    company_id = fields.Many2one('res.company', related='record_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='record_id.currency_id', store=True)


class InstallmentPlanInchargeLine(models.Model):
    _name = 'installment.plan.incharge.line'
    _description = 'Installment Plan In-charge Line'
    _inherit = ['incharge.line.mixin']

    plan_id = fields.Many2one(
        'installment.plan', string='Installment Plan', required=True,
        ondelete='cascade', index=True,
    )
    company_id = fields.Many2one('res.company', related='plan_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='plan_id.currency_id', store=True)
