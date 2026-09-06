# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelChildPolicy(models.Model):
    """How a child of a given age is charged.

    Resorts publish this as a short list: under five free, six to ten a fixed
    amount including breakfast and pool, over ten counted as an adult. Age bands
    with an explicit charge mode reproduce that exactly, and the booking engine
    reads them instead of hard-coding ages.
    """

    _name = 'hotel.child.policy'
    _description = 'Child Policy'
    _order = 'property_id, age_from'

    name = fields.Char(compute='_compute_name', store=True)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(related='property_id.currency_id', readonly=True)

    age_from = fields.Integer(string='From Age', default=0, required=True)
    age_to = fields.Integer(string='To Age', default=5, required=True)

    charge_mode = fields.Selection(
        [
            ('free', 'No charge'),
            ('fixed', 'Fixed amount per night'),
            ('percent', 'Percentage of the extra adult charge'),
            ('as_adult', 'Charge as an adult'),
        ],
        default='free', required=True,
    )
    amount = fields.Monetary(
        help="The nightly amount for a fixed charge, or the percentage for a "
             "percentage charge.",
    )
    product_id = fields.Many2one(
        'product.product', string='Product',
        domain="[('type', '=', 'service')]",
        help="Service product used on the invoice line for this age band.",
    )

    includes_breakfast = fields.Boolean(
        default=True,
        help="Whether the charge already covers breakfast, so the restaurant "
             "does not bill it again.",
    )
    includes_pool = fields.Boolean(default=True)
    counts_toward_occupancy = fields.Boolean(
        default=True,
        help="Untick for infants who share a bed and should not consume room "
             "capacity.",
    )

    _age_band_ordered = models.Constraint(
        'CHECK (age_to >= age_from)',
        'A child policy band must end at or after the age it starts.',
    )

    @api.depends('age_from', 'age_to', 'charge_mode', 'amount')
    def _compute_name(self):
        mode_labels = dict(self._fields['charge_mode'].selection)
        for policy in self:
            policy.name = self.env._(
                "Ages %(low)s to %(high)s: %(mode)s",
                low=policy.age_from, high=policy.age_to,
                mode=mode_labels.get(policy.charge_mode, ''),
            )

    @api.constrains('age_from', 'age_to', 'property_id')
    def _check_no_overlap(self):
        """Overlapping bands would make the charge for an age ambiguous."""
        for policy in self:
            overlapping = self.search([
                ('id', '!=', policy.id),
                ('property_id', '=', policy.property_id.id),
                ('active', '=', True),
                ('age_from', '<=', policy.age_to),
                ('age_to', '>=', policy.age_from),
            ], limit=1)
            if overlapping:
                raise ValidationError(self.env._(
                    "Ages %(low)s to %(high)s overlap the existing band "
                    "%(other)s. Age bands must not overlap, or the charge for "
                    "a child would be ambiguous.",
                    low=policy.age_from, high=policy.age_to,
                    other=overlapping.name,
                ))

    @api.constrains('charge_mode', 'amount', 'product_id')
    def _check_charge(self):
        for policy in self:
            if policy.charge_mode in ('fixed', 'percent'):
                if policy.amount <= 0:
                    raise ValidationError(self.env._(
                        "%(name)s charges a %(mode)s amount, so the amount "
                        "must be greater than zero.",
                        name=policy.name, mode=policy.charge_mode,
                    ))
                if not policy.product_id:
                    raise ValidationError(self.env._(
                        "%(name)s charges the guest, so it needs a service "
                        "product.", name=policy.name,
                    ))
            if policy.charge_mode == 'percent' and policy.amount > 100:
                raise ValidationError(self.env._(
                    "A percentage charge cannot exceed 100 percent."
                ))

    @api.model
    def resolve_for_age(self, property_id, age):
        """The band covering ``age``, or an empty recordset."""
        return self.search([
            ('property_id', '=', property_id),
            ('active', '=', True),
            ('age_from', '<=', age),
            ('age_to', '>=', age),
        ], limit=1)

    def charge_per_night(self, extra_adult_price):
        """Nightly charge for one child under this band."""
        self.ensure_one()
        if self.charge_mode == 'free':
            return 0.0
        if self.charge_mode == 'fixed':
            return self.amount
        if self.charge_mode == 'percent':
            return extra_adult_price * (self.amount / 100.0)
        return extra_adult_price  # as_adult
