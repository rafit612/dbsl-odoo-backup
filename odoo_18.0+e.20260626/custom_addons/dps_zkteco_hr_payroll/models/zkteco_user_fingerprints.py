# -*- coding: utf-8 -*-
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2024 DOTSPRIME SYSTEM LLP
#    Email : sales@dotsprime.com / dotsprime@gmail.com
########################################################

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class ZktecoDeviceFingerprints(models.Model):
    """
    Model to store fingerprint templates for employees on ZKTeco biometric devices.

    Each record represents a fingerprint template for a specific employee linked
    to a particular device. The template is required for employee authentication
    on biometric devices.
    """
    _name = 'zkteco.device.fingerprints'
    _description = 'Employee Fingerprint Templates for ZKTeco Devices'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        related='zketco_duser_id.employee_id',
        store=True,
        readonly=True,
        help="Employee associated with this fingerprint template."
    )

    name = fields.Char(
        string="Employee Name",
        compute='_compute_fingerprint_name',
        store=True,
        help="Name of the employee linked to this fingerprint template."
    )

    @api.depends('employee_id.name', 'finger_number')
    def _compute_fingerprint_name(self):
        for record in self:
            finger_dict = dict(record._fields['finger_number'].selection)
            finger_name = finger_dict.get(record.finger_number, 'Unknown Finger')
            
            if record.employee_id.name and record.finger_number:
                record.name = f"{record.employee_id.name} - {finger_name}"
            elif record.employee_id.name:
                record.name = record.employee_id.name
            else:
                record.name = "Unknown"

    device_id = fields.Many2one('zkteco.device.setting', string="Device", ondelete='cascade',)

    zketco_duser_id = fields.Many2one(
        'zkteco.attendance.machine',
        string='Device User',
        help="The device user entry associated with this employee on the biometric device."
    )

    template_data = fields.Binary(
        string='Template Data',
        required=True,
        help="Binary data representing the employee's fingerprint template."
    )
    finger_number = fields.Selection(
        [
            ('0', 'Left Little Finger'),
            ('1', 'Left Ring Finger'),
            ('2', 'Left Middle Finger'),
            ('3', 'Left Index Finger'),
            ('4', 'Left Thumb'),
            ('5', 'Right Thumb'),
            ('6', 'Right Index Finger'),
            ('7', 'Right Middle Finger'),
            ('8', 'Right Ring Finger'),
            ('9', 'Right Little Finger'),
        ],
        string="Finger Number",
        help="Specifies which finger this template belongs to, as per ZKTeco MB360 numbering."
    )

