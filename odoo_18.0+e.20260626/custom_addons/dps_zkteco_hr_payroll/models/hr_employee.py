# -*- coding: utf-8 -*-
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2024 DOTSPRIME SYSTEM LLP
#    Email : sales@dotsprime.com / dotsprime@gmail.com
########################################################

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from odoo import models, fields, _
from odoo.exceptions import UserError


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    ramadan_resource_calendar_id = fields.Many2one(
        'resource.calendar',
        string="Ramadan Working Schedule"
    )

    biometric_device_ids = fields.One2many(
        'zkteco.attendance.machine',
        'employee_id',
        string='Biometric Devices',
        help='List of biometric devices linked to this employee.'
    )



    leave_line_ids = fields.One2many('employee.leave.line', 'employee_id', string="Leave Lines", tracking=True)

    biometric_fingerprint_ids = fields.One2many(
        'zkteco.device.fingerprints',
        'employee_id',
        string='Fingerprints',
        help="Fingerprint templates linked to this employee from ZKTeco devices."
    )

    biometric_face_ids = fields.One2many(
        'zkteco.device.face',
        'employee_id',
        string='Face Templates',
        help="Face templates linked to this employee from ZKTeco devices."
    )

    biometric_card_ids = fields.One2many(
        'zkteco.device.card',
        'employee_id',
        string='RFID Cards',
        help="RFID card records linked to this employee from ZKTeco devices."
    )
    emp_id = fields.Integer(
        string="Employee Numeric ID",
        help="Numeric employee ID to be used as Biometric PIN"
    )

    def create_export_command(self, device_id):

        command = self.env['zkteco.dcmmand'].sudo().search([
            ('employee_id', '=', self.id),
            ('device_id', '=', device_id.id),
            ('name', '=', 'DATA'),
            ('status', '=', 'pending')
        ], limit=1)

        if command:
            raise UserError(_("Command already created."))

        # === SAME AS REF ===
        existing_ids = self.env['zkteco.attendance.machine'].sudo().search([]).mapped(
            'zkteco_device_attend_id'
        )
        existing_ids = [int(x) for x in existing_ids if x]

        pending_ids = self.env['zkteco.dcmmand'].sudo().search([
            ('status', '!=', 'success')
        ]).mapped('pin')

        all_ids = existing_ids + pending_ids
        next_pin = max(all_ids) + 1 if all_ids else 1

        command = self.env['zkteco.dcmmand'].sudo().create({
            'name': 'DATA',
            'device_id': device_id.id,
            'employee_id': self.id,
            'status': 'pending',
            'pin': next_pin,  # 🔥 CRITICAL
        })

        card_number = self.barcode or "0000000000"

        # 🔥 TAB SEPARATORS — EXACTLY LIKE REF
        command.execution_log = (
            f"C:{command.id}:DATA USER "
            f"PIN={next_pin}\t"
            f"Name={self.name}\t"
            f"Pri=0\t"
            f"Passwd=\t"
            f"Card=[{card_number}]\t"
            f"Grp=1\t"
            f"TZ=0000000000000000\n"
        )


        return command

    def employee_del_command(self, device_id):

        command = self.env['zkteco.dcmmand'].sudo().search([
            ('employee_id', '=', self.id),
            ('device_id', '=', device_id.id),
            ('name', '=', 'DEL'),
            ('status', '=', 'pending')
        ], limit=1)

        if command:
            raise UserError(_("User delete command already created."))

        # SAME AS REF: get mapped device user
        device_user = self.biometric_device_ids.filtered(
            lambda x: x.device_id == device_id
        )

        if not device_user:
            raise UserError(_("The employee is not registered on the device."))

        # SAME AS REF: create DEL command
        command = self.env['zkteco.dcmmand'].sudo().create({
            'name': 'DEL',
            'device_id': device_id.id,
            'employee_id': self.id,
            'status': 'pending',
        })

        # 🔥 Keep format SIMPLE and EXACT
        command.execution_log = (
            f"C:{command.id}:DATA DEL_USER "
            f"PIN={device_user.zkteco_device_attend_id}\n"
        )

        command.pin = device_user.zkteco_device_attend_id


        return command

    def update_export_command(self, device_id):

        command = self.env['zkteco.dcmmand'].sudo().search([
            ('employee_id', '=', self.id),
            ('device_id', '=', device_id.id),
            ('name', '=', 'UPDATE'),
            ('status', '=', 'pending')
        ], limit=1)

        if command:
            raise UserError(_("Command already created."))

        # SAME AS REF: get device user mapping
        device_user = self.biometric_device_ids.filtered(
            lambda x: x.device_id == device_id
        )

        if not device_user:
            raise UserError(_("Employee not registered on the device."))

        # SAME AS REF: create UPDATE command
        command = self.env['zkteco.dcmmand'].sudo().create({
            'name': 'UPDATE',
            'device_id': device_id.id,
            'employee_id': self.id,
            'status': 'pending',
        })

        # 🔥 TAB separator is CRITICAL (MB360 parsing)
        command.execution_log = (
            f"C:{command.id}:DATA USER "
            f"PIN={device_user.zkteco_device_attend_id}\t"
            f"Name={self.name}\n"
        )

        command.pin = device_user.zkteco_device_attend_id


        return command


class ZktecoAttendanceMachine(models.Model):
    """
    Model representing individual biometric attendance device users.

    Stores the link between an employee and their user ID on a specific
    biometric attendance device.
    """

    _name = 'zkteco.attendance.machine'
    _rec_name = 'zkteco_device_attend_id'

    zkteco_device_username = fields.Char(
        string='Device Username',
        help='The username associated with the employee on the biometric device.'
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        help='The employee linked to this biometric device user.'
    )
    zkteco_device_attend_id = fields.Char(
        string='Device User ID',
        required=True,
        help='Unique user ID on the ZKTeco attendance device.'
    )
    device_id = fields.Many2one(
        'zkteco.device.setting',
        string='ZKTeco Device',
        required=True,
        ondelete='cascade',
        help='The specific biometric attendance device for this user.'
    )
    employee_badge_barcode_id = fields.Char(
        string='Badge ID',
        store=True,
        related='employee_id.barcode',
        help='Employee badge barcode, automatically fetched from the employee record.'
    )


class ResourceCalendarInherit(models.Model):
    """
    Inherited resource calendar model to add custom working hours field.

    This allows tracking of working hours specifically configured for each calendar.
    """
    _inherit = 'resource.calendar'

    working_hours = fields.Float(
        string='Working Hours',
        copy=False,
        store=True,
        help='Total working hours defined for this resource calendar.'
    )
