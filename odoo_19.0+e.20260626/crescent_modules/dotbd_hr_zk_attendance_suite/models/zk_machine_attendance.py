# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
from datetime import datetime, time

import pytz

from odoo import api, fields, models

# ==================== ZKTeco Status Code Mappings ====================
# These are ALL known verification method codes returned by ZKTeco devices
# via the pyzk library's attendance.status field.
# Different device models (especially iFace series with palm/face) return
# different codes. We must handle ALL of them to avoid ValueError crashes.
ATTENDANCE_TYPE_SELECTION = [
    ('0', 'Password'),
    ('1', 'Finger'),
    ('2', 'Type_2'),
    ('3', 'Password'),
    ('4', 'Card'),
    ('5', 'Other'),
    ('6', 'Multi-Modal'),
    ('7', 'Palm'),
    ('8', 'Palm Vein'),
    ('9', 'Iris'),
    ('10', 'Voice'),
    ('15', 'Face'),
    ('20', 'Face + Finger'),
    ('21', 'Face + Password'),
    ('22', 'Finger + Password'),
    ('23', 'Face + Finger + Card'),
    ('24', 'Palm + Face'),
    ('25', 'Palm + Finger'),
    ('26', 'Palm + Face + Finger'),
    ('27', 'Card + Finger'),
    ('28', 'Card + Face'),
    ('100', 'Other Biometric'),
    ('200', 'Mixed Verification'),
    ('255', 'Duplicate'),
    ('other', 'Unknown Method'),
]

PUNCH_TYPE_SELECTION = [
    ('0', 'Check In'),
    ('1', 'Check Out'),
    ('2', 'Break Out'),
    ('3', 'Break In'),
    ('4', 'Overtime In'),
    ('5', 'Overtime Out'),
    ('255', 'Duplicate'),
    ('other', 'Unknown'),
]

# Build lookup sets for fast validation
_VALID_ATTENDANCE_TYPES = {code for code, _ in ATTENDANCE_TYPE_SELECTION}
_VALID_PUNCH_TYPES = {code for code, _ in PUNCH_TYPE_SELECTION}


class ZkMachineAttendance(models.Model):
    """Model to hold raw punch data from the biometric device"""
    _name = 'zk.machine.attendance'
    _description = 'ZK Machine Attendance Raw Data'
    _order = 'punching_time desc'

    employee_id = fields.Many2one('hr.employee', string='Employee',
                                   required=True, ondelete='cascade', index=True,
                                   help='Employee who punched')
    device_id = fields.Many2one('biometric.device.details', string='Source Device',
                                 ondelete='set null', index=True,
                                 help='The biometric device this punch was downloaded from')
    device_id_num = fields.Char(string='ZK Device User ID',
                                 help="The ID of the Biometric Device")
    punch_type = fields.Selection(PUNCH_TYPE_SELECTION,
                                  string='Punching Type',
                                  help='Punching type of the attendance')
    attendance_type = fields.Selection(ATTENDANCE_TYPE_SELECTION,
                                       string='Category',
                                       help="Attendance detecting methods")
    punching_time = fields.Datetime(string='Punching Time', required=True, index=True,
                                    help="Punching time in the device")
    punch_date = fields.Date(string='Punch Date', compute='_compute_punch_date_time',
                              store=True, index=True,
                              help='Local date of this punch (device/company timezone). '
                                   'Split out of Punching Time so reports and exports can '
                                   'have a clean date column.')
    punch_time = fields.Char(string='Punch Time', compute='_compute_punch_date_time',
                              store=True,
                              help='Local time (HH:MM:SS) of this punch, split out of '
                                   'Punching Time for readable reports/exports.')
    address_id = fields.Many2one('res.partner', string='Working Address',
                                 help="Working address of the employee")
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company,
                                 help='Company')
    source = fields.Selection([
        ('pyzk', 'PyZK Download'),
        ('adms', 'ADMS Push'),
        ('live', 'Live Capture'),
    ], string='Source', default='pyzk',
       help='How this record was captured: PyZK download, ADMS push, or Live capture')

    # Link to processed attendance record
    hr_attendance_id = fields.Many2one('hr.attendance', string='Linked Attendance',
                                       ondelete='set null', index=True,
                                       help='Reference to the hr.attendance record created from this punch')

    # Status tracking
    processed = fields.Boolean(string='Processed', default=False, index=True,
                               help='Whether this punch has been processed into hr.attendance')

    _unique_punch = models.Constraint(
        'UNIQUE(employee_id, punching_time, device_id_num)',
        'Duplicate punch detected! Same employee cannot punch at the exact same time.'
    )

    @api.depends('punching_time', 'device_id')
    def _compute_punch_date_time(self):
        """Split the raw UTC ``punching_time`` into a local Date + Time pair so
        exports (e.g. the Raw Biometric Data list) don't force users to read a
        combined datetime column. Uses the source device's own timezone when
        known (most accurate for what the device clock actually showed), else
        falls back to the company calendar / current user timezone."""
        for rec in self:
            if not rec.punching_time:
                rec.punch_date = False
                rec.punch_time = False
                continue
            tz_name = False
            if rec.device_id:
                try:
                    tz_name = rec.device_id._get_device_timezone()
                except Exception:
                    tz_name = False
            if not tz_name:
                cal = rec.company_id.resource_calendar_id
                tz_name = (cal.tz if cal else False) or self.env.user.tz or 'UTC'
            try:
                tz = pytz.timezone(tz_name)
            except Exception:
                tz = pytz.UTC
            local_dt = pytz.utc.localize(rec.punching_time).astimezone(tz)
            rec.punch_date = local_dt.date()
            rec.punch_time = local_dt.strftime('%H:%M:%S')

    @api.model
    def _dotbd_device_punches(self, devices, start_date, end_date, tz_name=None):
        """Punches recorded by ``devices`` between two LOCAL dates (inclusive).

        Reports filter on the day the employee saw on the clock, so the local
        day boundaries are converted to UTC before searching.
        """
        tz = pytz.timezone(tz_name or self.env.context.get('tz')
                           or self.env.user.tz or 'UTC')
        start_utc = tz.localize(datetime.combine(start_date, time.min)) \
            .astimezone(pytz.utc).replace(tzinfo=None)
        end_utc = tz.localize(datetime.combine(end_date, time.max)) \
            .astimezone(pytz.utc).replace(tzinfo=None)
        return self.sudo().search([
            ('device_id', 'in', devices.ids),
            ('punching_time', '>=', start_utc),
            ('punching_time', '<=', end_utc),
        ])

    @api.model
    def _dotbd_device_employee_ids(self, devices, start_date, end_date, tz_name=None):
        """Ids of the employees who punched on ``devices`` in the period —
        the people a device-filtered report must list, and nobody else."""
        return set(self._dotbd_device_punches(
            devices, start_date, end_date, tz_name).mapped('employee_id').ids)

    @classmethod
    def _sanitize_attendance_type(cls, raw_value):
        """Safely convert device status code to a valid selection value.
        If the code is unknown, returns 'other' instead of crashing."""
        val = str(raw_value) if raw_value is not None else 'other'
        return val if val in _VALID_ATTENDANCE_TYPES else 'other'

    @classmethod
    def _sanitize_punch_type(cls, raw_value):
        """Safely convert device punch code to a valid selection value.
        If the code is unknown, returns 'other' instead of crashing."""
        val = str(raw_value) if raw_value is not None else 'other'
        return val if val in _VALID_PUNCH_TYPES else 'other'
