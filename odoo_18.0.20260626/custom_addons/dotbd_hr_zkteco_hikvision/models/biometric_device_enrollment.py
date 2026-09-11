# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Who a device user ID means **on one specific device**.

Why this model exists
---------------------
``hr.employee.device_id_num`` is a single value, unique per company, and it
answers the question "what is this person's ID?" — which is the right question
only while every device shares one numbering scheme. It stops being right the
moment a database holds devices from two vendors, because nobody coordinates
PINs across brands: the ZKTeco terminal's user 12 and the Hikvision terminal's
employeeNo 12 are simply two different people who both happen to be number 12.

Measured on live hardware: a ZKTeco F18 where 12 is *Md Junayed Hasan* and a
Hikvision DS-K1T320EFWX where 12 is *kabir*.

The previous guard (`_device_identity_matches`) stopped the punches being
mis-attributed, but it could only *drop* the loser's punches and tell the
admin to renumber a device — which means re-enrolling that person's face and
fingerprints on hardware, for a clash Odoo is perfectly capable of
representing. This model represents it instead:

    (device, device_user_id) -> employee

so ID 12 can mean one person on one device and somebody else on another, and
**both keep their attendance**. No renumbering, no re-enrolment.

What it does not change
-----------------------
The overwhelmingly common case is one person with one ID on every device they
badge at — the same employee using the front door (ZKTeco) and the back door
(Hikvision) under the same number. That needs no mapping row at all:
attribution still falls back to ``device_id_num``, exactly as before, so
existing single-vendor databases behave identically and nothing has to be
migrated.

A mapping row is only needed when a device disagrees with
``device_id_num`` — which is precisely the collision case.
"""
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class BiometricDeviceEnrollment(models.Model):
    _name = 'biometric.device.enrollment'
    _description = 'Device User ID → Employee (per device)'
    _order = 'device_id, device_user_id'
    _rec_name = 'device_user_id'

    device_id = fields.Many2one(
        'biometric.device.details', string='Device', required=True,
        ondelete='cascade', index=True,
        help='The device this ID belongs to. The same ID on a different '
             'device can belong to somebody else.')
    device_user_id = fields.Char(
        string='ID on Device', required=True, index=True,
        help="The number or string the device itself uses for this person — "
             "a ZKTeco PIN, or a Hikvision employeeNo.")
    employee_id = fields.Many2one(
        'hr.employee', string='Employee', required=True,
        ondelete='cascade', index=True)
    name_on_device = fields.Char(
        string='Name on Device', readonly=True,
        help='What the device called this user when the mapping was created. '
             'Kept for troubleshooting — devices truncate names, so this may '
             'differ slightly from the employee name.')
    vendor = fields.Selection(
        related='device_id.vendor', string='Vendor', store=True, readonly=True)
    company_id = fields.Many2one(
        related='device_id.company_id', string='Company', store=True,
        readonly=True)

    _sql_constraints = [
        ('device_user_unique', 'UNIQUE(device_id, device_user_id)',
         'One device cannot have the same user ID twice — each ID on a device '
         'identifies exactly one person.'),
    ]

    @api.constrains('device_user_id')
    def _check_device_user_id(self):
        for rec in self:
            if not (rec.device_user_id or '').strip():
                raise ValidationError(_('The ID on the device cannot be empty.'))

    def _compute_display_name(self):
        for rec in self:
            rec.display_name = '%s @ %s → %s' % (
                rec.device_user_id, rec.device_id.name or '?',
                rec.employee_id.name or '?')

    @api.model
    def _map(self, device, device_user_id):
        """The employee this ID means on this device, or an empty recordset.

        The authoritative answer when a row exists — it was written from the
        device's own roster, so it beats any guess based on
        ``device_id_num``.
        """
        if not device or not device_user_id:
            return self.env['hr.employee']
        row = self.sudo().search([
            ('device_id', '=', device.id),
            ('device_user_id', '=', str(device_user_id)),
        ], limit=1)
        return row.employee_id

    @api.model
    def _record(self, device, device_user_id, employee, name_on_device=None):
        """Create or update the mapping for one device user.

        Idempotent: re-importing the same roster updates the recorded device
        name rather than piling up rows or raising on the unique constraint.
        """
        if not (device and device_user_id and employee):
            return self.browse()
        device_user_id = str(device_user_id)
        row = self.sudo().search([
            ('device_id', '=', device.id),
            ('device_user_id', '=', device_user_id),
        ], limit=1)
        values = {'employee_id': employee.id}
        if name_on_device:
            values['name_on_device'] = name_on_device
        if row:
            row.write(values)
            return row
        return self.sudo().create(dict(
            values, device_id=device.id, device_user_id=device_user_id))
