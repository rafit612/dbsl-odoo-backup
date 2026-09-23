# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
import pytz

from .employee_type_compat import calendar_tz
from odoo import api, fields, models

from .dotbd_attendance_constants import (
    ATTENDANCE_TYPE_SELECTION,
    PUNCH_TYPE_SELECTION,
    _VALID_ATTENDANCE_TYPES,
    _VALID_PUNCH_TYPES,
)


class HikvisionMachineAttendance(models.Model):
    """Model to hold raw punch data from Hikvision devices"""
    _name = 'hikvision.machine.attendance'
    _description = 'Hikvision Machine Attendance Raw Data'
    _order = 'punching_time desc'

    employee_id = fields.Many2one('hr.employee', string='Employee',
                                   required=True, ondelete='cascade', index=True,
                                   help='Employee who punched')
    device_id = fields.Many2one('biometric.device.details', string='Source Device',
                                 ondelete='set null', index=True,
                                 help='The biometric device this punch was downloaded from')
    device_id_num = fields.Char(string='Device User ID',
                                 help="Employee number as enrolled on the device "
                                      "(Hikvision employeeNo — up to 32 characters, "
                                      "not necessarily numeric)")
    event_serial_no = fields.Integer(
        string='Device Event Serial', index=True, copy=False,
        help="Serial number the device assigned to this event. Monotonic per "
             "device, so it is the reliable key for skipping already-imported "
             "events on the next download.")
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
    # Stored keys are kept as-is so existing data and the push controller keep
    # working; only the labels moved to the Hikvision transports they now mean.
    source = fields.Selection([
        ('hikvision', 'ISAPI Download'),
        ('push', 'Event Push'),
    ], string='Source', default='hikvision',
       help='How this record reached Odoo: pulled over ISAPI on a schedule, '
            'pushed by the device as it happened, or captured live.')

    # Link to processed attendance record
    hr_attendance_id = fields.Many2one('hr.attendance', string='Linked Attendance',
                                       ondelete='set null', index=True,
                                       help='Reference to the hr.attendance record created from this punch')

    # Status tracking
    processed = fields.Boolean(string='Processed', default=False, index=True,
                               help='Whether this punch has been processed into hr.attendance')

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
                tz_name = calendar_tz(cal) or self.env.user.tz or 'UTC'
            try:
                tz = pytz.timezone(tz_name)
            except Exception:
                tz = pytz.UTC
            local_dt = pytz.utc.localize(rec.punching_time).astimezone(tz)
            rec.punch_date = local_dt.date()
            rec.punch_time = local_dt.strftime('%H:%M:%S')

    _unique_punch = models.Constraint(
        'UNIQUE(employee_id, punching_time, device_id_num)',
        'Duplicate punch detected! Same employee cannot punch at the exact same time.'
    )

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
