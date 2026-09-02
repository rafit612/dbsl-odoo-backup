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

On the investment side a second in-charge rate applies from Year 2 onward.
That one rate repeats unchanged until maturity, and the rate plus pool base are
frozen onto each renewal line at confirmation ("paid as sold").
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .precision_utils import rate_compare


class InchargeYearRate(models.Model):
    """Legacy per-year in-charge rates retained for upgrade compatibility.

    New configuration uses ``renewal_incharge_percent`` on product/project.
    The 19.0.2.0.22 migration copies the old Year-2 value into that field;
    already-confirmed renewal lines remain frozen and are not rewritten.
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
    # Multi-company (v19.0.2.1.94): a renewal-year rate is per company. It can
    # hang off a product OR a project OR neither, so it carries its own company
    # rather than following a parent that may not be there.
    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company)
    year_number = fields.Integer(
        string='Year', required=True, default=2,
        help='Investment year (year 1 is the sale itself; renewals start at year 2).',
    )
    rate = fields.Float(
        string='In-charge %', digits='Commission Rate', required=True,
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

    # Subclasses set this to the Many2one field name pointing at their owner
    # record (e.g. 'record_id', 'project_id', 'plan_id') so the group-total
    # constraint below knows which sibling lines to sum.
    _parent_field_name = None

    sequence = fields.Integer(default=10)
    employee_id = fields.Many2one(
        'hr.employee', string='In-charge Employee', required=True, index=True,
    )
    share_percent = fields.Float(
        string='Share %', digits='Commission Rate', required=True,
        help='Share of the in-charge pool this employee receives. '
             'All lines on the record must total exactly 100%.',
    )

    @api.constrains('share_percent')
    def _check_share_percent(self):
        for line in self:
            if not (0 < line.share_percent <= 100):
                raise ValidationError(_('In-charge share %% must be between 0 and 100 (got %s).') % line.share_percent)

    @api.constrains('share_percent', 'employee_id')
    def _check_group_total(self):
        """Whenever ANY line is saved, its FULL sibling set must total
        exactly 100 — this is deliberately independent of whatever the live
        in-charge config happens to be at that moment (config vs. lines can
        drift), and independent of the confirm-time check on
        investment/plan, which only ran when a live config was truthy. That
        gap let stale/copied lines (e.g. a project's own default
        distribution that itself added up to 90 or 110) sit unvalidated and
        still let the parent record confirm. Fires on create/write of any
        line, so a bad total can never be persisted in the first place.
        """
        if not self._parent_field_name:
            return
        Model = self.env[self._name].sudo()
        for parent in self.mapped(self._parent_field_name):
            if not parent:
                continue
            siblings = Model.search([(self._parent_field_name, '=', parent.id)])
            self._validate_shares_total(siblings, parent.display_name)

    @api.model
    def _validate_shares_total(self, lines, owner_label):
        """Blocking check: the share percentages must total exactly 100."""
        if not lines:
            return
        total = sum(lines.mapped('share_percent'))
        if rate_compare(self.env, total, 100.0) != 0:
            raise ValidationError(_(
                'In-charge shares on %(owner)s must total exactly 100%% '
                '(currently %(total)s%%) — the pool is fully distributed, no less, no more.'
            ) % {'owner': owner_label, 'total': total})


class InvestmentInchargeLine(models.Model):
    _name = 'investment.incharge.line'
    _description = 'Investment In-charge Line'
    _inherit = ['incharge.line.mixin']
    _parent_field_name = 'record_id'

    record_id = fields.Many2one(
        'investment.record', string='Investment', required=True,
        ondelete='cascade', index=True,
    )

    # Invoice traceability: every money record that hangs off an investment
    # carries the A2Z voucher, so anything derived from a collection —
    # royalty, commission, journal entry, company/agency/administration split,
    # deduction — can be traced back to the invoice it came from.
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='record_id.maryland_voucher',
        store=True, index=True, readonly=True)
    company_id = fields.Many2one('res.company', related='record_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='record_id.currency_id', store=True)


class ProjectInchargeLine(models.Model):
    """Project-level DEFAULT in-charge distribution: copied onto every new
    investment under the project that doesn't define its own lines. The
    copy stays editable in draft (per-record lines remain the source of
    truth for the payout)."""
    _name = 'project.incharge.line'
    _description = 'Project Default In-charge Line'
    _inherit = ['incharge.line.mixin']
    _parent_field_name = 'project_id'

    project_id = fields.Many2one(
        'project.project', string='Project', required=True,
        ondelete='cascade', index=True,
    )
    # Multi-company (v19.0.2.1.94): follows the project, exactly as the
    # investment and plan in-charge lines follow their own parents below.
    company_id = fields.Many2one(
        'res.company', string='Company', related='project_id.company_id',
        store=True, index=True, readonly=True)


class InstallmentPlanInchargeLine(models.Model):
    _name = 'installment.plan.incharge.line'
    _description = 'Installment Plan In-charge Line'
    _inherit = ['incharge.line.mixin']
    _parent_field_name = 'plan_id'

    plan_id = fields.Many2one(
        'installment.plan', string='Installment Plan', required=True,
        ondelete='cascade', index=True,
    )
    company_id = fields.Many2one('res.company', related='plan_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='plan_id.currency_id', store=True)
