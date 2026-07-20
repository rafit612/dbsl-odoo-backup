# -*- coding: utf-8 -*-
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2024 DOTSPRIME SYSTEM LLP
#    Email : sales@dotsprime.com / dotsprime@gmail.com
########################################################

from odoo import api, fields, models, _

class ZktecoDeviceCard(models.Model):
    """
    Model to store card (RFID/proximity) data for employees on ZKTeco devices.
    Each record represents one card linked to a specific employee and device.
    """

    _name = 'zkteco.device.card'
    _description = 'Employee Card Data for ZKTeco Devices'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        related='zketco_duser_id.employee_id',
        store=True,
        readonly=True,
        help="Employee associated with this card."
    )

    name = fields.Char(
        related='employee_id.name',
        string="Employee Name",
        store=True,
        readonly=True,
        help="Name of the employee linked to this card record."
    )

    device_id = fields.Many2one(
        'zkteco.device.setting',
        string="Device",
        ondelete='cascade',
        help="The device this card is registered on."
    )

    zketco_duser_id = fields.Many2one(
        'zkteco.attendance.machine',
        string='Device User',
        help="The device user entry associated with this employee on the biometric device."
    )
    zketco_duser_name = fields.Char(
        string='Device User Name',
        related='zketco_duser_id.zkteco_device_username',
        store=True,
        readonly=True,
        help="Name of the device user linked to this card."
    )

    card_number = fields.Char(
        string='Card Number',
        required=True,
        help="Unique RFID card number assigned to the employee."
    )

    issue_date = fields.Date(
        string='Issue Date',
        default=fields.Date.context_today,
        help="Date when the card was issued to the employee."
    )

    expiry_date = fields.Date(
        string='Expiry Date',
        help="Optional expiry date for the card."
    )

    active = fields.Boolean(
        string='Active',
        default=True,
        help="If unchecked, this card is disabled and cannot be used for attendance or access."
    )

    _sql_constraints = [
        ('unique_card_per_device_user',
         'unique(device_id, zketco_duser_id, card_number)',
         'Each employee can only have one record per card number per device.')
    ]

    # def toggle_active(self):
    #     """Toggle active/inactive state of the card."""
    #     for rec in self:
    #         rec.active = not rec.active
