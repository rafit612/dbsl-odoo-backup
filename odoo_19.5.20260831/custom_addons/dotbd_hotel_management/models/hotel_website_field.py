# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError

# The guest-facing fields the booking form can ask for. Deliberately a fixed
# list rather than arbitrary field names: the template has to render each one,
# and letting an administrator name any field would only produce a blank form.
GUEST_FIELDS = [
    ('guest_name', 'Full name'),
    ('guest_email', 'Email'),
    ('guest_mobile', 'Mobile'),
    ('guest_address', 'Address'),
    ('guest_city', 'City'),
    ('guest_zip', 'Postcode'),
    ('guest_country_id', 'Country'),
    ('guest_nid', 'ID or passport number'),
    ('guest_dob', 'Date of birth'),
    ('arrival_flight', 'Arrival flight number'),
    ('expected_arrival_time', 'Expected arrival time'),
    ('remarks', 'Remarks'),
    ('adults', 'Adults'),
    ('children', 'Children'),
]


class HotelWebsiteField(models.Model):
    """Which fields the online booking form asks for, and which are required.

    Resorts differ wildly here. One asks for eleven fields including a flight
    number and a postcode; another asks for a name, a mobile and nothing else.
    Rather than shipping one form and arguing about it, the form is generated
    from these rows.
    """

    _name = 'hotel.website.field'
    _description = 'Website Booking Form Field'
    _order = 'property_id, sequence, id'

    property_id = fields.Many2one(
        'hotel.property', index=True, ondelete='cascade',
        help="Leave empty for the default configuration used by every "
             "property that has none of its own.",
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    sequence = fields.Integer(default=10)
    field_key = fields.Selection(GUEST_FIELDS, required=True)
    label = fields.Char(
        compute='_compute_label', store=True, readonly=False,
        help="Wording shown to the guest. Defaults to the standard label.",
    )
    placeholder = fields.Char()
    help_text = fields.Char()
    visible = fields.Boolean(default=True)
    required = fields.Boolean()

    _field_unique = models.Constraint(
        'unique (property_id, field_key)',
        'That field is already configured for this property.',
    )

    @api.depends('field_key')
    def _compute_label(self):
        labels = dict(GUEST_FIELDS)
        for rec in self:
            if not rec.label or rec.field_key:
                rec.label = labels.get(rec.field_key, rec.field_key or '')

    @api.constrains('visible', 'required', 'field_key')
    def _check_required_visible(self):
        for rec in self:
            if rec.required and not rec.visible:
                raise ValidationError(self.env._(
                    "%(label)s is marked required but hidden, so a guest could "
                    "never submit the form.", label=rec.label,
                ))
            if rec.field_key == 'guest_name' and not rec.visible:
                raise ValidationError(self.env._(
                    "The guest name cannot be hidden."
                ))

    @api.model
    def get_form_config(self, property_id=None):
        """Ordered field configuration for a property.

        Falls back to the shared default rows, so a new property gets a working
        form before anyone configures anything.
        """
        rows = self.search([
            ('property_id', '=', property_id),
            ('visible', '=', True),
        ], order='sequence, id')
        if not rows:
            rows = self.search([
                ('property_id', '=', False),
                ('visible', '=', True),
            ], order='sequence, id')
        return rows

    @api.model
    def validate_submission(self, values, property_id=None):
        """Check a posted form against the configuration.

        :return: dict of ``{field_key: message}``, empty when the form is good.
        """
        errors = {}
        for row in self.get_form_config(property_id):
            if not row.required:
                continue
            value = (values.get(row.field_key) or '')
            if isinstance(value, str):
                value = value.strip()
            if not value:
                errors[row.field_key] = self.env._(
                    "%(label)s is required.", label=row.label,
                )
        return errors
