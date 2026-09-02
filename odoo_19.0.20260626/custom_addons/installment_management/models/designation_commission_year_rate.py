# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class DesignationCommissionYearRate(models.Model):
    """Legacy per-year renewal rates retained for upgrade compatibility.

    New configuration uses Next Year Rate / Next Year Flat Amount on the
    visible INVEST commission line as one Year-2-onward structure. Migration
    19.0.2.0.23 copies the old hidden INVEST_TRAIL Year-2 value into those
    fields. Already-confirmed investments keep their exact frozen year rows
    and are never rewritten.
    """
    _name = 'designation.commission.year.rate'
    _description = 'Legacy Designation Renewal Commission Rate per Year'
    _order = 'line_id, year_number'

    line_id = fields.Many2one(
        'designation.commission.line',
        string='Commission Line',
        required=True,
        ondelete='cascade',
        index=True,
    )

    # Multi-company (v19.0.2.1.94): traverses to the RULE, not the line —
    # designation.commission.line.company_id is a non-stored related field,
    # and a stored related cannot chain through one that is not stored.
    company_id = fields.Many2one(
        'res.company', string='Company', related='line_id.rule_id.company_id',
        store=True, index=True, readonly=True)
    year_number = fields.Integer(
        string='Year',
        required=True,
        default=2,
        help='Investment year this rate applies to (year 1 is the one-time Investment Sale commission).',
    )
    rate = fields.Float(
        string='Rate (%)',
        digits='Commission Rate',
        required=True,
        help='Percent of the FULL investment amount paid as renewal commission in this year.',
    )

    # Odoo 19 ignores _sql_constraints; table objects must be declared this way.
    _line_year_uniq = models.Constraint(
        'UNIQUE(line_id, year_number)',
        'Only one renewal rate per year is allowed on a commission line.',
    )

    @api.constrains('year_number', 'rate')
    def _check_values(self):
        for record in self:
            if record.year_number < 2:
                raise ValidationError(_(
                    'Renewal rates start at year 2 — year 1 is the one-time Investment Sale commission.'
                ))
            if record.rate < 0:
                raise ValidationError(_('Renewal commission rate cannot be negative.'))
