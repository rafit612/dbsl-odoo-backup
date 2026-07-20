# -*- coding: utf-8 -*-
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2024 DOTSPRIME SYSTEM LLP
#    Email : sales@dotsprime.com / dotsprime@gmail.com
########################################################

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ZktecoDeviceFace(models.Model):
    """
    Model to store face templates for employees on ZKTeco biometric devices.

    Each record represents a face template linked to a specific employee and device.
    Used for facial recognition authentication on ZKTeco devices.
    """

    _name = 'zkteco.device.face'
    _description = 'Employee Face Templates for ZKTeco Devices'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        related='zketco_duser_id.employee_id',
        store=True,
        readonly=True,
        help="Employee associated with this face template."
    )

    name = fields.Char(
        related='employee_id.name',
        string="Employee Name",
        store=True,
        copy=False,
        readonly=True,
        help="Name of the employee linked to this face template."
    )

    device_id = fields.Many2one(
        'zkteco.device.setting',
        string="Device",
        ondelete='cascade',
        help="The biometric device this face template belongs to."
    )

    zketco_duser_id = fields.Many2one(
        'zkteco.attendance.machine',
        string='Device User',
        help="The device user entry associated with this employee on the biometric device."
    )

    face_template = fields.Binary(
        string='Face Template Data',
        required=True,
        help="Binary data representing the employee's face template, typically Base64 encoded."
    )

    face_index = fields.Integer(
        string="Face Index",
        help="Index number of the face template on the ZKTeco device (used when multiple faces per user are stored)."
    )

    validity = fields.Boolean(
        string="Valid",
        default=True,
        help="Indicates if this face template is active and valid on the device."
    )

    enrollment_date = fields.Datetime(
        string="Enrollment Date",
        default=fields.Datetime.now,
        help="Date and time when the face template was enrolled."
    )
    face_template_128 = fields.Image(
        related='face_template',
        max_width=128,
        max_height=128,
        store=False
    )

    _sql_constraints = [
        (
            'unique_face_per_device_user',
            'unique(device_id, zketco_duser_id, face_index)',
            'Each employee can only have one face record per device and face index.'
        )
    ]
