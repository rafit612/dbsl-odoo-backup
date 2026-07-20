# -*- coding: utf-8 -*-
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2024 DOTSPRIME SYSTEM LLP
#    Email : sales@dotsprime.com / dotsprime@gmail.com
########################################################

import base64
from odoo import api, fields, models, _
from collections import defaultdict
from odoo.addons.base.models.res_partner import _tz_get
import pytz
from datetime import datetime
from ..zk import ZK
from odoo.exceptions import UserError, ValidationError
import re
from datetime import datetime, timedelta
from odoo.fields import Datetime




class ZktecoDeviceSetting(models.Model):
    """
    ZKTeco Device Configuration Model

    This model stores configuration details for ZKTeco biometric devices including
    connection settings, user assignments, attendance logs, operational parameters,
    and device state tracking.

    Fields:
        name: Name of the device configuration.
        zkteco_device_ip_address: IP address of the device.
        port: Connection port.
        password_configured: Boolean flag if the device password is set.
        zkteco_device_pass: Device password (optional).
        time_zone: Device timezone.
        company_id: Company linked to the device.
        delay: Standard polling delay for device data.
        error_delay: Delay used for error handling.
        zkteco_device_real_time: Enable real-time data fetching.
        device_t_interval: Interval between transactions fetched from the device.
        is_adms: Flag for ADMS-enabled devices.
        serial_number: Device serial number.
        zkteco_device_user_ids: Users mapped to the device.
        device_operation_stamplogs: Operation stamp logs.
        device_stamp_logs: Stamp logs.
        device_attendance_logs_no: Computed number of attendance logs.
        device_command_no_count: Computed number of device commands.
        state: Device connection state.
        zkteco_attendance_device_status_ids: Attendance state records for the device.
    """

    _name = 'zkteco.device.setting'
    _description = 'ZKTeco Device Setting Configuration'
    _inherit = ['mail.thread', 'mail.activity.mixin']


    name = fields.Char(
        string='Name',
        required=True,
        help='Enter a descriptive name for the ZKTeco device.',
        tracking=True
    )
    zkteco_device_ip_address = fields.Char(
        string='Device IP',
        help='IP address used to connect to the ZKTeco device.',
        tracking=True
    )
    port = fields.Integer(
        string='Port',
        help='Network port used for connecting to the device.',
        tracking=True
    )

    password_configured = fields.Boolean(
        string='Is Password Set',
        default=False,
        help='Indicates if a password has been configured for the device.',
        tracking=True
    )
    zkteco_device_pass = fields.Char(
        string='Device Password',
        help='Password required to connect to the device if configured.',
        tracking=False
    )

    time_zone = fields.Selection(
        _tz_get,
        string='Timezone',
        default=lambda self: self.env.user.tz or 'GMT',
        help='Timezone of the device for attendance logging.',
        tracking=True
    )
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        help='Company this device is linked to.',
        tracking=True
    )
    delay = fields.Integer(
        string="Delay",
        default=10,
        help='Delay interval (in seconds) for polling the device.',
        tracking=True
    )
    error_delay = fields.Integer(
        string="Error Delay",
        default=30,
        help='Delay interval (in seconds) when device errors occur.',
        tracking=True
    )
    zkteco_device_real_time = fields.Boolean(
        string="Real Time",
        help='Enable real-time attendance capture from the device.',
        tracking=True
    )
    device_t_interval = fields.Integer(
        string="Transaction Interval",
        default=2,
        help='Interval between transactions fetched from the device.',
        tracking=True
    )
    is_adms = fields.Boolean(
        string='ADMS',
        help='Indicates whether the device supports ADMS.',
        tracking=True
    )
    serial_number = fields.Char(
        string='Serial Number',
        help='Device serial number for identification.',
        tracking=True
    )

    zkteco_device_user_ids = fields.One2many(
        'zkteco.attendance.machine', 'device_id', string='Users',
        help='List of users registered on the device.'
    )
    device_operation_stamplogs = fields.One2many(
        'device.operation.stamplogs', 'device_id', string='Operation Stamp Logs',
        help='Operational stamp logs retrieved from the device.'
    )
    device_stamp_logs = fields.One2many(
        'device.stamp.logs', 'device_id', string='Stamp Log',
        help='Attendance stamp logs recorded by the device.'
    )

    device_attendance_logs_no = fields.Integer(
        string='Attendance Logs',
        compute='_compute_attendance_log_count',
        help='Total number of attendance logs captured by the device.',
        tracking=True
    )
    device_command_no_count = fields.Integer(
        string='Command Count',
        compute='_compute_device_no_count',
        help='Number of commands sent to the device.',
        tracking=True
    )

    state = fields.Selection(
        [('not_connected', 'Not Connected'), ('connected', 'Connected')],
        default='not_connected',
        help='Connection status of the device.',
        tracking=True
    )

    zkteco_attendance_device_status_ids = fields.One2many(
        'zkteco.device.states', 'device_id', string="Attendance States",
        help='Attendance state logs for the device.'
    )

    device_status = fields.Selection(
        [
            ('active', 'Active'),
            ('inactive', 'Inactive'),
            ('disconnected', 'Disconnected'),
        ],
        string="Device Status",
        default='inactive',
        tracking=True
    )

    last_seen = fields.Datetime(string="Last Seen", copy=False)


    check_option = fields.Selection(
        selection=[
            ('status_code', 'Status Code'),
            ('check_in', 'Check In'),
            ('check_out', 'Check Out'),
            ('both', 'Both (Check In & Check Out)'),
            ('both_multi', 'Both (Multiple Shifts – Check In/Out)'),

        ],
        string='Check Option',
        default='status_code',
        required=True
    )
    # =========================
    # Shift 1 (Morning)
    # =========================
    checkin_time_from = fields.Float(
        string='Check-In From',
        default=5.0,  # 05:00 AM
        help='Start time for first shift check-in (e.g. 9.5 = 09:30)'
    )

    checkin_time_to = fields.Float(
        string='Check-In To',
        default=11.0,  # 11:00 AM
        help='End time for first shift check-in'
    )

    checkout_time_from = fields.Float(
        string='Check-Out From',
        default=13.0,  # 01:00 PM
        help='Start time for first shift check-out'
    )

    checkout_time_to = fields.Float(
        string='Check-Out To',
        default=16.0,  # 04:00 PM
        help='End time for first shift check-out'
    )

    # =========================
    # Shift 2 (Evening)
    # =========================
    checkin_time_from_2 = fields.Float(
        string='Check-In From (Shift 2)',
        default=16.0,  # 04:00 PM
        help='Start time for second shift check-in'
    )

    checkin_time_to_2 = fields.Float(
        string='Check-In To (Shift 2)',
        default=19.0,  # 07:00 PM
        help='End time for second shift check-in'
    )

    checkout_time_from_2 = fields.Float(
        string='Check-Out From (Shift 2)',
        default=20.0,  # 08:00 PM
        help='Start time for second shift check-out'
    )

    checkout_time_to_2 = fields.Float(
        string='Check-Out To (Shift 2)',
        default=22.0,  # 10:00 PM
        help='End time for second shift check-out (same day)'
    )

    @api.model
    def cron_fetch_missing_logs_for_all_devices(self):
        """Scheduled job that fetches logs for all active devices silently."""
        devices = self.search([('device_status', '=', 'active')])

        today = fields.Date.today()
        yesterday = today - timedelta(days=1)

        for device in devices:
            try:
                wizard = self.env['add.missing.logs.wizard'].create({
                    'device_id': device.id,
                    'date_from': yesterday,
                    'date_to': today,
                })
                wizard.action_fetch_missing_logs()

            except Exception:
                continue

    @api.model
    def cron_update_device_connection_status(self):
        """
        Mark devices DISCONNECTED if they stop sending data.
        """

        now = fields.Datetime.now()
        timeout = timedelta(minutes=10)  # adjust if needed

        devices = self.search([
            ('state', '=', 'connected'),
            ('last_seen', '!=', False),
        ])

        for device in devices:
            if device.last_seen and (now - device.last_seen) > timeout:
                device.sudo().write({
                    'device_status': 'disconnected',
                    'state': 'not_connected',
                })

    @api.onchange('password_configured')
    def onchange_password_configured(self):

        for rec in self:
            if not rec.password_configured:
                rec.zkteco_device_pass = ''

    @api.constrains('is_adms')
    def _constraint_adms_setting(self):

        for rec in self:
            default_states = [
                (0, 0, {'name': 'Check-In', 'code': 1, 'activity_type': 'check_in'}),
                (0, 0, {'name': 'Check-Out', 'code': 2, 'activity_type': 'check_out'}),
            ]
            if rec.is_adms and not rec.zkteco_attendance_device_status_ids:
                rec.zkteco_attendance_device_status_ids = default_states

    def _find_employee_for_device_user(self, device_user_id):
        """Return the Odoo employee matching a ZKTeco PIN for this device.

        Priority:
        1) mapping on this device
        2) mapping on any other device with the same PIN
        3) hr.employee.emp_id = PIN
        4) hr.employee.barcode = PIN
        """
        self.ensure_one()
        device_user_id = str(device_user_id).strip()
        Machine = self.env['zkteco.attendance.machine'].sudo()

        mapped_user = Machine.search([
            ('device_id', '=', self.id),
            ('zkteco_device_attend_id', '=', device_user_id),
            ('employee_id', '!=', False),
        ], limit=1)
        if mapped_user.employee_id:
            return mapped_user.employee_id

        mapped_user = Machine.search([
            ('zkteco_device_attend_id', '=', device_user_id),
            ('employee_id', '!=', False),
        ], limit=1)
        if mapped_user.employee_id:
            return mapped_user.employee_id

        employee = False
        if device_user_id.isdigit():
            employee = self.env['hr.employee'].sudo().search([
                ('emp_id', '=', int(device_user_id))
            ], limit=1)
            if employee:
                return employee

        employee = self.env['hr.employee'].sudo().search([
            ('barcode', '=', device_user_id)
        ], limit=1)
        return employee

    def _get_or_create_device_user(self, device_user_id, device_user_name=False):
        """Get/create mapping using BOTH device and PIN.

        This is required because the same employee PIN can exist on multiple
        devices. Searching by PIN only can map a punch from Device A to the
        user row of Device B.
        """
        self.ensure_one()
        device_user_id = str(device_user_id).strip()
        Machine = self.env['zkteco.attendance.machine'].sudo()

        device_user = Machine.search([
            ('device_id', '=', self.id),
            ('zkteco_device_attend_id', '=', device_user_id),
        ], limit=1)

        employee = device_user.employee_id or self._find_employee_for_device_user(device_user_id)
        vals = {}
        if device_user_name:
            vals['zkteco_device_username'] = device_user_name
        if employee and not device_user.employee_id:
            vals['employee_id'] = employee.id

        if device_user:
            if vals:
                device_user.write(vals)
            return device_user

        vals.update({
            'zkteco_device_attend_id': device_user_id,
            'device_id': self.id,
        })
        return Machine.create(vals)

    @api.onchange('zkteco_device_pass')
    def _onchange_zkteco_device_password(self):

        for rec in self:
            password_value = rec.zkteco_device_pass or ''
            if password_value and not password_value.isdigit():
                raise UserError(
                    _("Invalid Device Password: The password must contain only numeric characters.")
                )

    def action_open_missing_logs_wizard(self):
        """Open wizard to fetch missing logs (ADMS-based)."""
        self.ensure_one()
        return {
            'name': _('Fetch Missing Logs'),
            'type': 'ir.actions.act_window',
            'res_model': 'add.missing.logs.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_device_id': self.id,
                'default_date_from': fields.Datetime.now() - timedelta(days=1),
                'default_date_to': fields.Datetime.now(),
            }
        }

    def action_validate_zkteco_connection(self):

        for rec in self:
            device_ip = rec.zkteco_device_ip_address
            device_port = rec.port
            device_password = rec.zkteco_device_pass

            zk_device = ZK(device_ip, device_port, password=device_password)

            try:
                connection_result = zk_device.connect()

                if connection_result:
                    zk_device.disconnect()
                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': _('Success'),
                            'message': _('ZKTeco Device connection established successfully.'),
                            'type': 'success',
                            'sticky': False,
                        }
                    }
                else:
                    raise UserError(_("Failed to establish connection with the ZKTeco device."))

            except Exception as e:
                raise UserError(_("Connection failed: %s") % str(e))

    def action_synchronize_employees(self):

        for rec in self:
            max_uid = 0
            next_user_id_str = '1'
            uid_list = []
            device_user_id_list = []

            all_employees = self.env['hr.employee'].search([])

            device_ip = rec.zkteco_device_ip_address
            device_port = rec.port
            device_password = rec.zkteco_device_pass

            zk_device = ZK(device_ip, device_port, password=device_password)

            try:
                connection_result = zk_device.connect()
                if not connection_result:
                    raise ValidationError(_("Failed to establish connection with the ZKTeco device."))

                existing_users = zk_device.get_users()
                print("USERS", existing_users)

                def generate_next_user_id(current_user_id):

                    pattern = r'(\d+)'

                    def increment(match):
                        number = match.group(0)
                        incremented_number = str(int(number) + 1)
                        return incremented_number

                    return re.sub(pattern, increment, current_user_id)

                if existing_users:
                    for user in existing_users:
                        uid_list.append(user.uid)
                        device_user_id_list.append(user.user_id)

                    uid_list.sort()
                    device_user_id_list.sort()
                    max_uid = uid_list[-1]
                    next_user_id_str = str(generate_next_user_id(device_user_id_list[-1]))

                    attempt_counter = 2
                    while True:
                        if next_user_id_str in device_user_id_list:
                            next_user_id_str = str(generate_next_user_id(device_user_id_list[-1 * attempt_counter]))
                            attempt_counter += 1
                        else:
                            for emp_index in range(len(all_employees)):
                                test_user_id = generate_next_user_id(next_user_id_str)
                                if test_user_id in device_user_id_list:
                                    next_user_id_str = test_user_id
                                    continue
                            break

                for employee in all_employees:
                    biometric_device_record = employee.biometric_device_ids.search([
                        ('employee_id', '=', employee.id),
                        ('device_id', '=', rec.id)
                    ])

                    if not biometric_device_record:
                        max_uid += 1
                        employee.biometric_device_ids = [(0, 0, {
                            'employee_id': employee.id,
                            'zkteco_device_attend_id': next_user_id_str,
                            'device_id': rec.id,
                        })]

                        zk_device.set_user(
                            max_uid, employee.name, 0, '', '', str(next_user_id_str)
                        )

                        next_user_id_str = generate_next_user_id(next_user_id_str)

                zk_device.disconnect()
                return {
                    'name': 'Success Message',
                    'type': 'ir.actions.act_window',
                    'res_model': 'employee.sync.wizard',
                    'view_mode': 'form',
                    'view_type': 'form',
                    'target': 'new'
                }

            except Exception as sync_exception:
                try:
                    zk_device.disconnect()
                except:
                    pass
                raise UserError(_(
                    f"An unexpected error occurred during employee synchronization: {sync_exception}"
                ))

    def action_fetch_user_face_data(self):
        """
        Trigger USERINFO command to fetch USERPIC (face images) from device.
        Face images are returned only via USERINFO response.
        """
        for rec in self:
            # Prevent duplicate pending USERINFO
            existing_cmd = self.env['zkteco.dcmmand'].sudo().search([
                ('device_id', '=', rec.id),
                ('name', '=', 'USERINFO'),
                ('status', '=', 'pending')
            ], limit=1)

            if existing_cmd:
                raise UserError(
                    _("A USERINFO request is already pending for this device.")
                )

            # Create USERINFO command
            command = self.env['zkteco.dcmmand'].sudo().create({
                'name': 'USERINFO',
                'device_id': rec.id,
                'status': 'pending',
            })

            # Execution log understood by ZKTeco device
            command.execution_log = (
                f"C:{command.id}:DATA QUERY USERINFO\n"
            )
    def action_pull_attendance_logs(self):

        for rec in self:
            attendance_model = self.env['zkteco.device.logs']

            device_ip = rec.zkteco_device_ip_address
            device_port = rec.port
            device_password = rec.zkteco_device_pass
            zk = ZK(device_ip, device_port, password=device_password)

            try:
                connection = zk.connect()
                if connection:
                    raw_attendance_records = zk.get_attendance()
                    device_name = rec.name
                    company = rec.company_id

                    if raw_attendance_records:
                        processed_attendance_list = []

                        for record in raw_attendance_records:
                            attendance_time = record.timestamp
                            attendance_time = datetime.strptime(
                                attendance_time.strftime('%Y-%m-%d %H:%M:%S'),
                                '%Y-%m-%d %H:%M:%S'
                            )
                            local_tz = pytz.timezone(rec.time_zone or 'GMT')
                            local_dt = local_tz.localize(attendance_time, is_dst=None)
                            utc_dt = local_dt.astimezone(pytz.utc)
                            utc_str = utc_dt.strftime("%Y-%m-%d %H:%M:%S")
                            attendance_time_utc = datetime.strptime(utc_str, "%Y-%m-%d %H:%M:%S")
                            attendance_time_utc = fields.Datetime.to_string(attendance_time_utc)

                            employee_records = self.env['zkteco.attendance.machine'].search([
                                ('zkteco_device_attend_id', '=', record.user_id),
                                ('device_id', '=', rec.id)
                            ])

                            if len(employee_records) > 1:
                                employee_names = employee_records.mapped('employee_id.name')
                                raise UserError(_(
                                    f"Duplicate Biometric User ID detected for employees: {', '.join(employee_names)}"
                                ))

                            if employee_records:
                                attendance_dict = {
                                    'user_id': record.user_id,
                                    'attendance_time': attendance_time_utc,
                                    'employee_id': employee_records.employee_id.id
                                }
                                processed_attendance_list.append(attendance_dict)

                        employee_status_tracker = defaultdict(list)
                        sorted_attendance = sorted(processed_attendance_list,
                                                   key=lambda x: (x['user_id'], x['attendance_time']))

                        for entry in sorted_attendance:
                            user_id = entry['user_id']
                            employee_id = entry['employee_id']
                            entry_time_str = entry['attendance_time']
                            entry_time_dt = datetime.strptime(entry_time_str, '%Y-%m-%d %H:%M:%S')

                            if not employee_status_tracker[user_id]:
                                status = 'Check-in'
                            else:
                                previous_status = employee_status_tracker[user_id][-1]['status']
                                status = 'Check-out' if previous_status == 'Check-in' else 'Check-in'

                            employee_status_tracker[user_id].append({
                                'status': status,
                                'time': entry_time_dt,
                                'employee_id': employee_id,
                                'entry_time': entry_time_str
                            })
                            entry['status'] = status

                            existing_log = attendance_model.search([
                                ('employee_id', '=', employee_id),
                                ('device_id', '=', rec.id),
                                ('user_punch_time', '=', entry_time_str)
                            ], limit=1)

                            attendance_status_value = '0' if status == 'Check-in' else '1'
                            vals = {
                                'employee_id': employee_id,
                                'device_id': rec.id,
                                'user_punch_time': entry_time_dt if not existing_log or not existing_log.user_punch_calculated else entry_time_str,
                                'status': attendance_status_value,
                                'device': str(device_name),
                                'company_id': company.id,
                                'user_punch_calculated': bool(existing_log and existing_log.user_punch_calculated)
                            }

                            if existing_log:
                                existing_log.write(vals)
                            else:
                                attendance_model.create(vals)

                        zk.disconnect()
                        return {
                            'name': 'Attendance Pull Success',
                            'type': 'ir.actions.act_window',
                            'res_model': 'zkteco_success',
                            'view_mode': 'form',
                            'view_type': 'form',
                            'target': 'new'
                        }
                    else:
                        raise UserError(_("No attendance records found on the device."))

                else:
                    raise ValidationError(
                        _("Unable to connect to the device. Please check the IP, port, and password."))

            except Exception as exc:
                try:
                    zk.disconnect()
                except:
                    pass
                raise UserError(_(f"An error occurred while fetching attendance logs: {str(exc)}"))

    def action_pull_attendance_logs_new(self):

        zkteco_devices = self.env["zkteco.device.setting"].search([])

        for zkteco_device in zkteco_devices:
            try:
                if zkteco_device.is_adms:
                    zkteco_device.action_pull_attendance_logs()
            except UserError as ue:
                raise UserError(
                    _(f"Failed to fetch attendance logs for device '{zkteco_device.name}': {ue}")
                )
            except Exception as ex:
                raise UserError(
                    _(f"An unexpected error occurred while fetching logs for device '{zkteco_device.name}': {ex}")
                )


    def _compute_attendance_log_count(self):

        for zkteco_device in self:
            zkteco_device.device_attendance_logs_no = self.env[
                'zkteco.device.event.log'
            ].search_count([
                ('device_id', '=', zkteco_device.id)
            ])

    def _compute_device_no_count(self):

        for zkteco_device in self:
            zkteco_device.device_command_no_count = self.env[
                'zkteco.dcmmand'
            ].search_count([
                ('device_id', '=', zkteco_device.id)
            ])

    def action_view_zkteco_attendance_logs(self):

        for rec in self:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Attendance Data Logs',
                'view_mode': 'list,form',
                'res_model': 'zkteco.device.event.log',
                'domain': [('device_id', '=', rec.id)],
                'context': dict(self.env.context, default_device_id=rec.id),
            }

    def action_device_fingerprint_open(self):

        for rec in self:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Fingerprint Templates',
                'view_mode': 'list,form',
                'res_model': 'zkteco.device.fingerprints',
                'domain': [('device_id', '=', rec.id)],  # Filter templates by current device
                'context': dict(self.env.context, default_device_id=rec.id),
            }

    def action_open_zkteco_device_commands(self):

        for rec in self:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Command To Device',
                'view_mode': 'list,form',
                'res_model': 'zkteco.dcmmand',
                'domain': [('device_id', '=', rec.id)],
                'context': dict(self.env.context, default_device_id=rec.id),
            }

    def create_oplog(self, log_values, op_stamp):

        for rec in self:
            combined_datetime = datetime.strptime(f"{log_values[3]} {log_values[4]}", "%Y-%m-%d %H:%M:%S")

            # Use the device's configured timezone, not a hard-coded one.
            local_timezone = pytz.timezone(rec.time_zone or 'UTC')
            localized_datetime = local_timezone.localize(combined_datetime)

            utc_datetime = localized_datetime.astimezone(pytz.utc)
            formatted_utc_datetime = utc_datetime.strftime('%Y-%m-%d %H:%M:%S')

            self.env['zkteco.device.event.log'].sudo().create({
                'device_id': rec.id,
                'log_code': log_values[1],
                'description': log_values[1],
                'operator': log_values[2],
                'op_time': formatted_utc_datetime,
                'value_1': log_values[5],
                'value_2': log_values[6],
                'value_3': log_values[7],
                'reserved': log_values[8],
                'opStamp': op_stamp,
            })

    def action_create_employee_device_user(self, raw_values):

        for rec in self:
            data = {}
            for value in raw_values:
                if '=' in value:
                    key, val = value.split('=', 1)
                    data[key.strip()] = val.strip().strip('[]')

            device_user_id = data.get('PIN')
            device_user_name = data.get('Name')

            if not device_user_id:
                continue

            return rec._get_or_create_device_user(device_user_id, device_user_name)

    def action_create_device_zkteco_logs(self, raw_data):
        import re
        import pytz
        from datetime import datetime

        for rec in self:

            # =====================================================
            # STEP 1: Detect wizard ATTLOG command
            # =====================================================
            date_from = date_to = None

            command = self.env['zkteco.dcmmand'].sudo().search([
                ('device_id', '=', rec.id),
                ('name', '=', 'ATTLOG'),
            ], order='id desc', limit=1)

            if command and command.execution_log:
                match = re.search(
                    r'FROM=(\d{4}-\d{2}-\d{2}).*TO=(\d{4}-\d{2}-\d{2})',
                    command.execution_log
                )
                if match:
                    date_from = datetime.strptime(match.group(1), "%Y-%m-%d").date()
                    date_to = datetime.strptime(match.group(2), "%Y-%m-%d").date()

            # =====================================================
            # STEP 2: Process raw device logs
            # =====================================================
            for record_line in raw_data.splitlines():

                if not record_line.strip():
                    continue

                line_values = record_line.split()
                if len(line_values) < 5:
                    continue

                device_user_id = line_values[0]
                punch_date = line_values[1]
                punch_time = line_values[2]
                punch_number = line_values[3]
                punch_status_code = int(line_values[4])

                local_datetime = datetime.strptime(
                    f"{punch_date} {punch_time}",
                    "%Y-%m-%d %H:%M:%S"
                )

                # -------------------------------------------------
                # DATE FILTER
                # -------------------------------------------------
                if date_from and local_datetime.date() < date_from:
                    continue

                if date_to and local_datetime.date() > date_to:
                    continue

                # -------------------------------------------------
                # Find or create device user
                # -------------------------------------------------
                device_user_record = rec._get_or_create_device_user(device_user_id)

                # -------------------------------------------------
                # Timezone conversion
                # -------------------------------------------------
                local_tz = pytz.timezone(rec.time_zone)
                localized_datetime = local_tz.localize(local_datetime)
                utc_datetime = localized_datetime.astimezone(pytz.utc)

                timestamp = local_datetime.timestamp()
                formatted_utc_datetime = utc_datetime.strftime('%Y-%m-%d %H:%M:%S')

                # -------------------------------------------------
                # Duplicate check
                # -------------------------------------------------
                existing_log = self.env['zkteco.device.logs'].sudo().search([
                    ('zketco_duser_id', '=', device_user_record.id),
                    ('timestamp', '=', timestamp)
                ], limit=1)

                if existing_log:
                    continue
                ###################################################

                # -------------------------------------------------
                # Helper: datetime → float hours (UTC → device timezone)
                # -------------------------------------------------


                def _datetime_to_float(dt):

                    # Convert string → datetime
                    if isinstance(dt, str):
                        dt = Datetime.from_string(dt)

                    # Ensure UTC
                    if dt.tzinfo is None:
                        dt = pytz.UTC.localize(dt)

                    # Get device timezone (safe fallback)
                    device_tz = device.time_zone or 'UTC'
                    try:
                        tz = pytz.timezone(device_tz)
                    except Exception:
                        tz = pytz.UTC

                    # Convert UTC → device timezone
                    local_dt = dt.astimezone(tz)

                    # Convert to float hours
                    time_float = (
                            local_dt.hour
                            + (local_dt.minute / 60.0)
                            + (local_dt.second / 3600.0)
                    )

                    return time_float


                punch_status = '2'  # default
                device = rec

                # =================================================
                # 1️⃣ USE STATE CODE ONLY IF check_option == 'status_code'
                # =================================================
                if device.check_option == 'status_code':
                    print("DEBUG ▶ Using STATUS CODE mapping logic")

                    state_record = self.env['zkteco.device.states'].search([
                        ('code', '=', punch_status_code),
                        ('device_id', '=', device.id)
                    ], limit=1)

                    print("DEBUG ▶ State record found:", bool(state_record))

                    if state_record:
                        print("DEBUG ▶ State activity_type:", state_record.activity_type)

                        if state_record.activity_type == 'check_in':
                            punch_status = '0'
                        elif state_record.activity_type == 'check_out':
                            punch_status = '1'
                        else:
                            punch_status = '2'
                    else:
                        punch_status = '2'

                # =================================================
                # 2️⃣ OTHERWISE USE DEVICE CHECK OPTION LOGIC
                # =================================================
                else:

                    if device.check_option == 'check_in':
                        punch_status = '0'

                    elif device.check_option == 'check_out':
                        punch_status = '1'

                    elif device.check_option == 'both':

                        punch_time_float = _datetime_to_float(formatted_utc_datetime)


                        # ---- Check-In Window ----
                        if (
                                device.checkin_time_from is not None
                                and device.checkin_time_to is not None
                                and device.checkin_time_from <= punch_time_float <= device.checkin_time_to
                        ):
                            punch_status = '0'

                        # ---- Check-Out Window ----
                        elif (
                                device.checkout_time_from is not None
                                and device.checkout_time_to is not None
                                and device.checkout_time_from <= punch_time_float <= device.checkout_time_to
                        ):
                            punch_status = '1'

                        else:
                            punch_status = '2'

                    elif device.check_option == 'both_multi':

                        punch_time_float = _datetime_to_float(formatted_utc_datetime)


                        # =========================
                        # Shift 1 – Check-In
                        # =========================
                        if (
                                device.checkin_time_from is not None
                                and device.checkin_time_to is not None
                                and device.checkin_time_from <= punch_time_float <= device.checkin_time_to
                        ):
                            punch_status = '0'

                        # =========================
                        # Shift 1 – Check-Out
                        # =========================
                        elif (
                                device.checkout_time_from is not None
                                and device.checkout_time_to is not None
                                and device.checkout_time_from <= punch_time_float <= device.checkout_time_to
                        ):
                            punch_status = '1'

                        # =========================
                        # Shift 2 – Check-In
                        # =========================
                        elif (
                                device.checkin_time_from_2 is not None
                                and device.checkin_time_to_2 is not None
                                and device.checkin_time_from_2 <= punch_time_float <= device.checkin_time_to_2
                        ):
                            punch_status = '0'

                        # =========================
                        # Shift 2 – Check-Out
                        # =========================
                        elif (
                                device.checkout_time_from_2 is not None
                                and device.checkout_time_to_2 is not None
                                and device.checkout_time_from_2 <= punch_time_float <= device.checkout_time_to_2
                        ):
                            punch_status = '1'

                        else:
                            punch_status = '2'


                    else:
                        punch_status = '2'


                # -------------------------------------------------
                # 3️⃣ CREATE LOG (UNCHANGED AS REQUESTED)
                # -------------------------------------------------
                self.env['zkteco.device.logs'].sudo().create({
                    'zketco_duser_id': device_user_record.id,
                    'device_id': device.id,
                    'company_id': device.company_id.id,
                    'user_punch_time': formatted_utc_datetime,  # ❗ unchanged
                    'status_number': punch_status_code,
                    'number': punch_number,
                    'status': punch_status,
                    'device': device.name,
                    'timestamp': timestamp,
                })


            # =====================================================
            # STEP 3: Mark command success
            # =====================================================
            if command:
                command.status = 'success'

    def action_create_device_user_fingerprint(self, values):
        """
        Handles fingerprint creation or update from device data.
        Supports multiple fingerprints per user by using FID (finger index).
        """
        for rec in self:


            try:
                # Parse User ID and Template
                user_device_id = values[1].split('=')[1]
                fingerprint_template = values[5].split('=')[1]

                # ✅ Extract FID (finger number)
                finger_number = None
                for v in values:
                    if v.startswith('FID='):
                        finger_number = v.split('=')[1]
                        break


            except Exception as e:
                continue  # Skip this loop iteration safely

            # --- Step 2: Fix Base64 padding ---
            fixed_template = rec._base64_fix_padding(fingerprint_template)

            # --- Step 3: Find or create the Device User ---
            db_user_device = rec._get_or_create_device_user(user_device_id)

            # --- Step 4: Check existing fingerprint for that finger ---
            existing_fp_domain = [
                ('device_id', '=', rec.id),
                ('zketco_duser_id', '=', db_user_device.id),
                ('finger_number', '=', finger_number)
            ]
            existing_fp = self.env['zkteco.device.fingerprints'].sudo().search(existing_fp_domain, limit=1)

            # --- Step 5: Create or Update record ---
            if existing_fp:
                existing_fp.template_data = fixed_template
            else:
                new_fp = self.env['zkteco.device.fingerprints'].sudo().create({
                    'zketco_duser_id': db_user_device.id,
                    'device_id': rec.id,
                    'template_data': fixed_template,
                    'finger_number': finger_number,
                })

    def action_create_device_user_picture(self, values):
        """
        USERPIC PIN=5233 FileName=5233.jpg Size=123 Content=base64
        Identification is done ONLY using:
        - zkteco_device_attend_id
        - device_id
        """
        for rec in self:
            try:


                # ---------------------------------------
                # Step 1: Parse values
                # ---------------------------------------
                data = dict(v.split('=', 1) for v in values if '=' in v)

                device_user_id = data.get('PIN')  # <-- THIS IS zkteco_device_attend_id
                image_b64 = data.get('Content')



                if not device_user_id or not image_b64:
                    print("❌ Missing device user id or image, skipping")
                    continue

                # ---------------------------------------
                # Step 2: Fix base64 padding
                # ---------------------------------------
                fixed_image = rec._base64_fix_padding(image_b64)

                # ---------------------------------------
                # Step 3: Find device user
                # ONLY by device + zkteco_device_attend_id
                # ---------------------------------------
                device_user = rec._get_or_create_device_user(device_user_id)


                # ---------------------------------------
                # Step 4: Face index (default = 0)
                # ---------------------------------------
                face_index = 0

                existing_face = self.env['zkteco.device.face'].sudo().search([
                    ('device_id', '=', rec.id),
                    ('zketco_duser_id', '=', device_user.id),
                    ('face_index', '=', face_index),
                ], limit=1)

                # ---------------------------------------
                # Step 5: Create / Update face
                # ---------------------------------------
                if existing_face:
                    existing_face.write({
                        'face_template': fixed_image,
                        'validity': True,
                    })
                else:
                    face = self.env['zkteco.device.face'].sudo().create({
                        'device_id': rec.id,
                        'zketco_duser_id': device_user.id,
                        'face_template': fixed_image,
                        'face_index': face_index,
                        'validity': True,
                    })


            except Exception as e:
                print("❌ USERPIC ERROR:", str(e))
                print("=========== USERPIC FAILED ===========\n")
                continue

    def action_create_device_user_card(self, values):
        """
        Handles RFID card creation or activation from USER data lines.
        Works exactly like fingerprint method — finds existing device user and
        creates or updates related zkteco.device.card record.
        """
        for rec in self:
            # --- Step 1: Parse line key-value pairs ---
            data_dict = {}
            for val in values:
                if '=' in val:
                    key, v = val.split('=', 1)
                    data_dict[key.strip()] = v.strip()

            user_device_id = data_dict.get('PIN')
            card_no = data_dict.get('Card', '').strip('[]')

            # Skip invalid or empty card numbers
            if not card_no or card_no in ('', '0', '0000000000', '[0000000000]'):
                continue

            # --- Step 2: Find/create device user using device + PIN ---
            device_user = rec._get_or_create_device_user(user_device_id)

            # --- Step 3: Check if card already exists ---
            existing_card = self.env['zkteco.device.card'].sudo().search([
                ('device_id', '=', rec.id),
                ('zketco_duser_id', '=', device_user.id),
                ('card_number', '=', card_no)
            ], limit=1)

            # --- Step 4: Create or update card ---
            if existing_card:
                existing_card.sudo().write({'active': True})
            else:
                self.env['zkteco.device.card'].sudo().create({
                    'device_id': rec.id,
                    'zketco_duser_id': device_user.id,
                    'card_number': card_no,
                })

    ########################################################################################################################

    def _base64_fix_padding(self, encoded_string):

        padding_needed = len(encoded_string) % 4
        if padding_needed:
            encoded_string += '=' * (4 - padding_needed)
        decoded_data = base64.b64decode(encoded_string)
        return base64.b64encode(decoded_data)

    def action_create_zkteco_device_user_commands(self):
        for rec in self:
            pending_commands = self.env['zkteco.dcmmand'].sudo().search([
                ('status', '=', 'pending'),
                ('device_id', '=', rec.id)
            ])
            combined_log = ""
            for cmd in pending_commands:
                combined_log += cmd.execution_log
                cmd.status = 'executed'
            return combined_log

    def action_check_zkteco_device_command_revert_res(self, command_record_id):


        if not command_record_id:
            print("No command_record_id received")
            return

        # EXACTLY like ref: get single command
        command_record = self.env['zkteco.dcmmand'].sudo().search(
            [('id', '=', command_record_id)],
            limit=1
        )

        if not command_record:
            print("Command not found")
            return


        # ==================================================
        # DATA
        # ==================================================
        if command_record.employee_id and command_record.name == "DATA":

            # SAME AS REF → parse ONLY NAME, PIN from field
            values = (command_record.execution_log or "").split()
            device_user_name = command_record.employee_id.name

            for v in values:
                if v.startswith("Name="):
                    device_user_name = v.split("=", 1)[1]
                    break

            device_user_id = str(command_record.pin)



            device_user = self.env['zkteco.attendance.machine'].sudo().search([
                ('zkteco_device_attend_id', '=', device_user_id),
                ('device_id', '=', self.id)
            ], limit=1)

            if not device_user:
                self.env['zkteco.attendance.machine'].sudo().create({
                    'zkteco_device_attend_id': device_user_id,
                    'device_id': self.id,
                    'zkteco_device_username': device_user_name,
                    'employee_id': command_record.employee_id.id,
                })
            else:
                device_user.write({
                    'employee_id': command_record.employee_id.id,
                    'zkteco_device_username': device_user_name,
                })

            command_record.status = 'success'

        # ==================================================
        # DEL
        # ==================================================
        elif command_record.employee_id and command_record.name == "DEL":

            device_user_id = str(command_record.pin)

            device_user = self.env['zkteco.attendance.machine'].sudo().search([
                ('zkteco_device_attend_id', '=', device_user_id),
                ('device_id', '=', self.id)
            ])

            device_user.unlink()
            command_record.status = 'success'

        # ==================================================
        # UPDATE
        # ==================================================
        elif command_record.employee_id and command_record.name == "UPDATE":

            device_user_id = str(command_record.pin)

            device_user = self.env['zkteco.attendance.machine'].sudo().search([
                ('zkteco_device_attend_id', '=', device_user_id),
                ('device_id', '=', self.id)
            ], limit=1)

            if device_user:
                device_user.zkteco_device_username = command_record.employee_id.name

            command_record.status = 'success'

        # ==================================================
        # OTHER
        # ==================================================
        elif command_record.name in ("USERINFO", "CHECK", "ATTLOG", "DATA UPDATE ATTLOG"):
            command_record.status = 'success'


        return command_record

    def action_export_device_employee(self):

        for rec in self:
            employees_to_export = self.env['hr.employee'].search([
                ('biometric_device_ids', '=', False)
            ])
            for employee in employees_to_export:
                employee.create_export_command(rec)

    def action_zkteco_device_user_data_download(self):
        for rec in self:
            pending_userinfo_cmd = self.env['zkteco.dcmmand'].sudo().search([
                ('device_id', '=', rec.id),
                ('name', '=', 'USERINFO'),
                ('status', '=', 'pending')
            ])

            if not pending_userinfo_cmd:
                pending_userinfo_cmd = self.env['zkteco.dcmmand'].sudo().create({
                    'name': 'USERINFO',
                    'device_id': rec.id,
                    'status': 'pending'
                })
                pending_userinfo_cmd.execution_log = f"C:{pending_userinfo_cmd.id}:DATA QUERY USERINFO\n"

    def action_check_device_connection(self):
        for rec in self:
            pending_check_cmd = self.env['zkteco.dcmmand'].sudo().search([
                ('device_id', '=', rec.id),
                ('name', '=', 'CHECK'),
                ('status', '=', 'pending')
            ])

            if not pending_check_cmd:
                pending_check_cmd = self.env['zkteco.dcmmand'].sudo().create({
                    'name': 'CHECK',
                    'device_id': rec.id,
                    'status': 'pending',
                })
                pending_check_cmd.execution_log = f"C:{pending_check_cmd.id}:CHECK\n"

    def action_sync_employees_all_devices(self):


        all_employees = self.env['hr.employee'].search([])
        all_devices = self.search([])

        for employee in all_employees:
            for device in all_devices:

                existing_record = self.env['zkteco.attendance.machine'].search([
                    ('employee_id', '=', employee.id),
                    ('device_id', '=', device.id),
                ])

                try:
                    if not existing_record:
                        if device.is_adms:
                            employee.create_export_command(device)
                        else:
                            device_user_id = ''
                            for line in employee.biometric_device_ids:
                                device_user_id = line.zkteco_device_attend_id

                            ip_address = device.zkteco_device_ip_address
                            port_number = device.port
                            device_password = device.zkteco_device_pass

                            zk_connection = ZK(ip_address, port_number, password=device_password)
                            connection = zk_connection.connect()

                            if connection:
                                device_users = zk_connection.get_users()

                                already_exists = any(
                                    user.user_id == device_user_id for user in device_users
                                )

                                if already_exists:
                                    continue
                                else:
                                    if device_user_id:
                                        zk_connection.set_user(
                                            int(device_user_id),
                                            employee.name,
                                            0,  # Privilege
                                            '', '',  # Empty password and card number
                                            device_user_id
                                        )
                                    else:
                                        employee.update_zkteco_device_emp()

                                zk_connection.disconnect()
                            else:
                                raise ValidationError(
                                    f"Failed to establish connection with the device {device.name} at {ip_address}:{port_number}."
                                )
                except Exception:
                    continue


