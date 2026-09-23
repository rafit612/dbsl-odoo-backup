# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class DesignationCommissionYearRate(models.Model):
    """Per-year rate for a Renewal Commission (INVEST_TRAIL) line.

    The renewal commission declines year over year (e.g. Year 2: 2%,
    Year 3: 1.5%, Year 4: 1%), so a single Rate field is not enough — each
    designation's renewal line carries this table instead. Year 1 is the
    one-time Investment Sale commission and is configured separately, so
    year numbers here start at 2.
    """
    _name = 'designation.commission.year.rate'
    _description = 'Designation Renewal Commission Rate per Year'
    _order = 'line_id, year_number'

    line_id = fields.Many2one(
        'designation.commission.line',
        string='Commission Line',
        required=True,
        ondelete='cascade',
        index=True,
    )
    year_number = fields.Integer(
        string='Year',
        required=True,
        default=2,
        help='Investment year this rate applies to (year 1 is the one-time Investment Sale commission).',
    )
    rate = fields.Float(
        string='Rate (%)',
        digits=(5, 2),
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
