# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Unified device model — Phase 2 of the ZKTeco+Hikvision merge (see PLAN.md).

Both source modules built this model independently: ~5300 lines (ZK) and
~4200 lines (Hikvision), ~250 methods combined, ~4000 diff lines between
them. A full method-by-method merge in one pass was not attempted — see
PLAN.md's "Update, found during Phase 1 implementation" section and
TODO.md's Phase 2 checklist for exactly what landed here vs what is still
vendor-specific business logic waiting to be ported (the ~250 methods
covering pyzk/TCP connection handling, ADMS handshake processing, ISAPI
calls, live capture, LCD/audio, door control, user CRUD, template
download/upload — none of that is in this file yet).

What THIS file delivers:
- The full, correct field schema: a `vendor` selection field, all fields
  that were byte-identical between the two source models (shared), and
  every vendor-exclusive field from both (side by side, never merged into
  one field — see PLAN.md's reasoning: ADMS and ISAPI/Push are different
  transports and forcing one field to serve both would be the complex
  version of this module).
- Compute methods that were safe to merge now: either genuinely identical
  business logic (only wording differed), or logic that only touches
  already-installed models (biometric.device.log, ir.config_parameter,
  stored fields on this record) rather than the still-missing
  zk.machine.attendance / hikvision.machine.attendance / adms.device.command
  models. Two fields (`device_attendance_count`, and the dropped
  `log_raw_count`) use a defensive `'model' in self.env` guard so they
  degrade to 0 instead of crashing until Phase 3 lands those models.
- This unblocks the six Phase-1 files that had a hard Many2one/Many2many/
  SQL-view dependency on this model (see TODO.md Phase 1 "two new classes
  of install-time blocker").

What this file deliberately does NOT include yet (Phase 3, itemized in
TODO.md): the device form view, `action_test_connection` and the rest of
the ~250 action/cron methods, pyzk/ADMS transport code, ISAPI transport
code, live capture, LCD/audio, door control.
"""
import datetime

import pytz

from odoo import api, fields, models, _


class BiometricDeviceDetails(models.Model):
    """Unified ZKTeco + Hikvision biometric device model. See module
    docstring above for what has and has not been ported to this file."""
    _name = 'biometric.device.details'
    _description = 'Biometric Device Details - Enhanced'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    _TZ_OFFSET_MAP = {
        -12.0: 'Etc/GMT+12', -11.0: 'Pacific/Midway', -10.0: 'Pacific/Honolulu',
        -9.0: 'America/Anchorage', -8.0: 'America/Los_Angeles', -7.0: 'America/Denver',
        -6.0: 'America/Chicago', -5.0: 'America/New_York', -4.0: 'America/Halifax',
        -3.5: 'America/St_Johns', -3.0: 'America/Sao_Paulo', -2.0: 'Etc/GMT+2',
        -1.0: 'Atlantic/Azores', 0.0: 'UTC', 1.0: 'Europe/Paris', 2.0: 'Europe/Helsinki',
        3.0: 'Asia/Riyadh', 3.5: 'Asia/Tehran', 4.0: 'Asia/Dubai', 4.5: 'Asia/Kabul',
        5.0: 'Asia/Karachi', 5.5: 'Asia/Kolkata', 5.75: 'Asia/Kathmandu', 6.0: 'Asia/Dhaka',
        6.5: 'Asia/Rangoon', 7.0: 'Asia/Bangkok', 8.0: 'Asia/Shanghai', 9.0: 'Asia/Tokyo',
        9.5: 'Australia/Adelaide', 10.0: 'Australia/Sydney', 11.0: 'Pacific/Guadalcanal',
        12.0: 'Pacific/Auckland',
    }
    _DOWNLOAD_FLAG_KEY = 'attendance.device.download.running'

    # ==================== VENDOR (NEW — the whole point of this module) ====
    vendor = fields.Selection([
        ('zk', 'ZKTeco'),
        ('hikvision', 'Hikvision'),
    ], string='Vendor', required=True, default='zk',
       help='Which device vendor this record talks to. Determines which '
            'connection fields and actions apply — see the Users/Connection '
            'tabs on this form.')

    # ==================== BASIC DEVICE INFORMATION (shared) ================
    name = fields.Char(string='Name', required=True, help='Device Name', tracking=True)
    device_ip = fields.Char(string='Device IP',
                            help='The IP address of the Device', tracking=True)
    address_id = fields.Many2one('res.partner', string='Working Address',
                                 help='Working address of the partner')
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.user.company_id.id,
                                 help='Current Company')
    last_download_time = fields.Datetime(string='Last Download Time',
                                         help='The last time the attendance data was downloaded')
    firmware_version = fields.Char(string='Firmware Version', readonly=True, copy=False,
                                   help='Device firmware version retrieved from device')
    serial_number = fields.Char(string='Serial Number', readonly=True, copy=False,
                               help='Unique device serial number')
    platform = fields.Char(string='Platform', readonly=True, copy=False,
                          help='Device platform/model')
    device_name_from_device = fields.Char(string='Device Name (from Device)', readonly=True, copy=False,
                                          help='Device name stored in the device itself')
    face_version = fields.Char(string='Face Recognition Version', readonly=True, copy=False,
                               help='Face recognition module version')
    fp_version = fields.Char(string='Fingerprint Version', readonly=True, copy=False,
                            help='Fingerprint module version')
    pin_width = fields.Integer(string='PIN Width', readonly=True, copy=False,
                               help='Maximum width of user PIN/password')
    network_ip = fields.Char(string='Network IP', readonly=True, copy=False)
    network_mask = fields.Char(string='Network Mask', readonly=True, copy=False)
    network_gateway = fields.Char(string='Network Gateway', readonly=True, copy=False)
    user_capacity = fields.Integer(string='User Capacity', readonly=True, copy=False, default=0,
                                   help='Maximum number of users device can store')
    user_count = fields.Integer(string='Users Enrolled', readonly=True, copy=False, default=0,
                                help='Current number of users enrolled')
    finger_capacity = fields.Integer(string='Fingerprint Capacity', readonly=True, copy=False, default=0,
                                     help='Maximum number of fingerprints device can store')
    finger_count = fields.Integer(string='Fingerprints Enrolled', readonly=True, copy=False, default=0,
                                  help='Current number of fingerprints stored')
    record_capacity = fields.Integer(string='Record Capacity', readonly=True, copy=False, default=0,
                                     help='Maximum number of attendance records device can store')
    record_count = fields.Integer(string='Records Stored', readonly=True, copy=False, default=0,
                                  help='Current number of attendance records')
    face_capacity = fields.Integer(string='Face Capacity', readonly=True, copy=False, default=0,
                                   help='Maximum number of face templates device can store')
    face_count = fields.Integer(string='Faces Enrolled', readonly=True, copy=False, default=0,
                                help='Current number of face templates stored')
    user_usage_percent = fields.Float(string='User Storage %', compute='_compute_usage_percent',
                                      store=True, help='Percentage of user capacity used')
    record_usage_percent = fields.Float(string='Record Storage %', compute='_compute_usage_percent',
                                        store=True, help='Percentage of record capacity used')
    storage_warning = fields.Boolean(string='Storage Warning', compute='_compute_storage_warning',
                                     store=True, help='True if device storage is >80% full')
    device_firmware_tz = fields.Char(
        string='Auto-Detected Firmware Timezone',
        readonly=True, copy=False,
        help='Auto-detected from live ATTLOG punches. When set, Odoo uses this timezone '
             'to interpret device timestamps — overriding the configured Custom Timezone. '
             'Clear to re-detect or revert.')
    attendance_mode = fields.Selection([
        ('traditional', 'Traditional Mode (Use Device Punch Type)'),
        ('auto', 'Auto Mode (Auto Check-in/Check-out)'),
        ('auto_per_day', 'Auto Per Day (First Punch = In, Last Punch = Out)'),
        ('traditional_per_day', 'Traditional Per Day (One Check-in & One Check-out Per Day)'),
    ], string='Attendance Mode', default='traditional', required=True,
       tracking=True,
       help='Traditional: Uses punch type from device (0=Check-in, 1=Check-out)\n'
            'Auto: Automatically determines Check-in/Check-out based on last attendance, '
            'ignores device punch type. Prevents HR mistakes.\n'
            'Auto Per Day: First punch of the day is check-in, every subsequent punch updates '
            'check-out (last punch = final check-out). One record per employee per day.\n'
            'Traditional Per Day: Uses device punch type but only allows one check-in and '
            'one check-out per employee per day. Subsequent punches are ignored.')
    duplicate_threshold = fields.Integer(
        string='Duplicate Prevention (Seconds)',
        default=5,
        help='Time window in seconds to ignore duplicate punches. '
             'If employee punches multiple times within this period, only first punch is counted. '
             'Default: 5 seconds')
    time_sync_method = fields.Selection([
        ('odoo', 'Odoo User Timezone'),
        ('server', 'Server Timezone (UTC)'),
        ('custom', 'Custom Timezone'),
        ('manual', 'Manual Time')
    ], string='Time Sync Method', default='odoo', required=True,
       help='Method to determine the correct time for this device.')
    custom_timezone = fields.Selection('_tz_get', string='Custom Timezone', default=lambda self: self.env.company.partner_id.tz or 'UTC',
                                       help='Select the timezone to use for this device.')
    manual_datetime = fields.Datetime(string='Manual Date & Time',
                                      help='Set an exact date and time to push to the device.')
    effective_timezone = fields.Char(
        string='Effective Device Timezone',
        readonly=True, copy=False,
        help='Timezone the device clock is currently set to. '
             'Auto-updated on every time sync and attendance download. '
             'Used to correctly interpret device timestamps.')
    cron_download_mode = fields.Selection([
        ('all', 'All Records (Full Download)'),
        ('current_month', 'Current Month Only'),
        ('weekly', 'Current Week Only'),
        ('today', 'Today Only'),
    ], string='Scheduled Download Mode',
        default='all',
        required=True,
        help='Controls how much data the automatic scheduled cron job downloads '
             'from this device each run.\n\n'
             '• All Records: Downloads everything every time (high DB load).\n'
             '• Current Month: Only this month\'s records (recommended after first use).\n'
             '• Current Week: Only this week\'s records (good balance).\n'
             '• Today: Only today\'s records (lowest load, daily use).')
    door_control_enabled = fields.Boolean(
        string='Enable Door Control',
        default=False,
        help='Enable door unlock control via device')
    default_unlock_duration = fields.Integer(
        string='Default Unlock Duration (seconds)',
        default=3,
        help='Default duration in seconds to keep door unlocked')
    current_lock_state = fields.Selection([
        ('locked', 'Locked'),
        ('unlocked', 'Unlocked'),
        ('unknown', 'Unknown')
    ], string='Door Lock State', default='unknown', readonly=True,
       help='Current door lock status')
    device_log_ids = fields.One2many(
        'biometric.device.log', 'device_id', string='Device Logs')
    device_log_count = fields.Integer(
        string='Log Count', compute='_compute_device_log_count')
    log_success_count = fields.Integer(
        string='Success Logs', compute='_compute_log_summary',
        help='Number of successful operations')
    log_failed_count = fields.Integer(
        string='Failed Logs', compute='_compute_log_summary',
        help='Number of failed operations')
    log_warning_count = fields.Integer(
        string='Warning Logs', compute='_compute_log_summary',
        help='Number of operations with warnings')
    # NOTE: log_raw_count (raw attendance record count) deliberately dropped
    # here — it needs zk.machine.attendance / hikvision.machine.attendance,
    # which don't exist until Phase 3. device_attendance_count below covers
    # the same idea with a defensive guard instead.
    device_attendance_count = fields.Integer(
        string='Attendance Count', compute='_compute_device_attendance_count')
    latitude = fields.Float(
        string='Latitude', digits=(10, 7),
        help='Physical latitude of the device. Used for map visualization and geofence validation.')
    longitude = fields.Float(
        string='Longitude', digits=(10, 7),
        help='Physical longitude of the device. Used for map visualization and geofence validation.')
    location_name = fields.Char(
        string='Location Name',
        help='Human-readable location name, such as Main Office Lobby or Factory Gate B.')
    geofence_radius = fields.Integer(
        string='Geofence Radius (meters)', default=100,
        help='Radius in meters around the device location for geofence validation. '
             'Mobile check-ins outside this radius can be reviewed.')
    has_location = fields.Boolean(
        string='Has Location', compute='_compute_has_location', store=True,
        help='Technical field to check if device has coordinates set.')
    device_status = fields.Selection([
        ('online', 'Online'),
        ('offline', 'Offline'),
        ('unknown', 'Unknown')
    ], string='Device Status', default='unknown', readonly=True, compute='_compute_device_status',
       store=True, help='Current device connection status')
    last_online_time = fields.Datetime(string='Last Online', readonly=True, copy=False)
    connectivity_warning = fields.Char(
        string='Connectivity Warning', compute='_compute_connectivity_warning',
        help='In Hybrid mode: which connection method is currently down.')
    company_timezone = fields.Char(
        string='Company Timezone',
        compute='_compute_company_timezone',
        help='The timezone configured on the company. Used when time_sync_method is set to company.')

    # ==================== MERGED FIELDS (same name, differed between
    # vendors only in wording/default/groups — see PLAN.md field-diff
    # research) ==============================================================
    active = fields.Boolean(
        string='Active', default=True, tracking=True,
        help='Uncheck to archive this device. Archived devices are hidden from '
             'lists and excluded from scheduled downloads and ADMS/Push processing.')
    device_serial = fields.Char(
        string='Device Serial Number',
        help='Serial number used for ADMS/Push device matching. '
             'Auto-filled on first heartbeat, or set manually.')
    _device_serial_unique = models.UniqueIndex(
        "(device_serial) WHERE device_serial IS NOT NULL AND device_serial != ''",
        'A device with this serial number already exists! '
        'Each ADMS/Push device must have a unique serial number.',
    )
    mac_address = fields.Char(string='MAC Address', copy=False,
                             help='Device MAC address. Filled automatically by '
                                  '"Test Connection", but editable by hand — a '
                                  'pushed event is matched back to this record '
                                  'by MAC first, so in Push-only setups where '
                                  'Odoo cannot reach the device (Odoo.sh, or any '
                                  'device behind NAT) you must type it in '
                                  'yourself, exactly as shown on the device '
                                  'under Network → Wired/Wi-Fi.')
    device_password = fields.Char(string='Password',
                                   groups='dotbd_hr_zkteco_hikvision.group_attendance_manager',
                                   help='ZKTeco: numeric communication password (0 = default). '
                                        'Hikvision: ISAPI login password (HTTP Digest '
                                        'authentication), the same one used on the device web '
                                        'interface.')
    connection_mode = fields.Selection([
        ('direct', 'Direct Connection (PyZK / ISAPI)'),
        ('adms', 'Cloud Connection (ZKTeco ADMS Push)'),
        ('push', 'Push Connection (Hikvision Event Notification)'),
        ('hybrid', 'Hybrid (Push/ADMS Attendance + Direct Control)'),
    ], string='Connection Mode', default='direct', required=True,
       help='Direct: Odoo connects to the device directly (pyzk/TCP for ZKTeco, '
            'ISAPI/HTTP for Hikvision) — same LAN or VPN required.\n'
            'Cloud (ADMS) [ZKTeco only]: device pushes data to Odoo via HTTP.\n'
            'Push [Hikvision only]: device sends each event to Odoo as it happens.\n'
            'Hybrid: push/ADMS for automatic attendance + direct connection for '
            'hardware control (LCD, voice, door for ZKTeco; door/enrolment for '
            'Hikvision).')
    # PHASE 5 TODO: default should follow vendor (4370 for zk, 80 for
    # hikvision) via an onchange('vendor') once the device form view lands.
    port_number = fields.Integer(string='Port Number', default=4370,
                                 help="TCP port for ZKTeco (default 4370) or HTTP/HTTPS port "
                                      "for Hikvision (default 80, or 443 for HTTPS).",
                                 tracking=True)

    # ==================== ZK-ONLY FIELDS (ADMS push, LCD/audio, live
    # capture, pyzk connection status) =======================================
    adms_auto_fill_serial = fields.Boolean(
        string='Auto-fill Serial on First Heartbeat',
        default=True,
        help='When enabled, the device serial number is automatically captured '
             'from the first ADMS handshake and saved to this record. '
             'Disable if you want to set the serial manually and prevent '
             'any automatic changes.')
    adms_receive_only = fields.Boolean(
        string='Receive Only (Block Time Sync)',
        default=True,
        help='When enabled, Odoo acts as a passive receiver:\n'
             '• Never sends ServerLocalTime or TimeZone to the device\n'
             '• Never queues set_time or other commands via getrequest\n'
             '• Never modifies device_firmware_tz (no auto-detection)\n'
             '• All ATTLOG timestamps are taken at face value and '
             'converted using the configured Custom Timezone\n\n'
             'Use this when you manage the device clock manually and '
             'do not want Odoo to interfere with the device time at all.')
    adms_server_url = fields.Char(
        string='ADMS Server Address', compute='_compute_adms_server_url',
        help='Paste into the ZKTeco firmware "Server Address" field '
             '(Menu → Comm → Cloud Server Setting). No protocol prefix.')
    adms_server_port = fields.Char(
        string='ADMS Server Port', compute='_compute_adms_server_url',
        help='Set this as the "Server Port" on the ZKTeco device firmware.')
    adms_server_url_raw = fields.Char(
        string='Raw Domain (no /db/ path)', compute='_compute_adms_server_url',
        help='Bare host with NO database path, for firmware that will not accept '
             'a path. Devices connecting this way auto-register as INACTIVE.')
    adms_server_host_ip = fields.Char(
        string='Server IP', compute='_compute_adms_server_url',
        help='Best-effort DNS resolution of the domain above.')
    adms_auto_registered = fields.Boolean(
        string='Auto-Registered via ADMS', readonly=True, default=False, copy=False,
        help='Set automatically when this device first contacted the server via '
             'ADMS push and was created without manual setup.')
    adms_pending_activation = fields.Boolean(
        string='Pending Activation', compute='_compute_adms_pending_activation',
        help='True for auto-registered devices that are still inactive.')
    adms_port_status_html = fields.Html(
        string='Server Port Status', readonly=True, sanitize=False, copy=False,
        help='Result of the last "Check Server Ports" run.')
    adms_last_heartbeat = fields.Datetime(
        string='Last ADMS Heartbeat', readonly=True,
        help='Last time this device contacted the server via ADMS push protocol.')
    adms_status = fields.Selection([
        ('offline', 'Offline'),
        ('online', 'Online'),
    ], string='ADMS Status', compute='_compute_adms_status', store=True,
       help='Online if heartbeat received within the configured offline threshold.')
    adms_offline_threshold = fields.Integer(
        string='ADMS Offline Threshold (min)', default=10,
        help='Minutes without a heartbeat before this device is marked ADMS Offline.')
    adms_push_count = fields.Integer(
        string='ADMS Records Pushed', readonly=True, default=0,
        help='Total attendance records received via ADMS push.')
    adms_command_count = fields.Integer(
        string='Pending Commands', compute='_compute_adms_command_count')
    adms_attlog_stamp = fields.Integer(
        string='ATTLOG Stamp', readonly=True, default=0, copy=False)
    adms_operlog_stamp = fields.Integer(
        string='OPERLOG Stamp', readonly=True, default=0, copy=False)
    adms_device_seen_time = fields.Datetime(
        string='ADMS Device Last Seen Time', readonly=True, copy=False)
    adms_device_seen_tz = fields.Char(
        string='ADMS Device Detected TZ', readonly=True, copy=False)
    adms_device_echo_time = fields.Datetime(
        string='ADMS Device Current Time (Echo)', readonly=True, copy=False)
    adms_custom_timezone = fields.Selection(
        '_tz_get', string='ADMS Timezone (Override)',
        help='[Hybrid Mode Only] Separate timezone for ADMS-pushed data.')
    adms_time_offset_hours = fields.Integer(
        string='ADMS Time Offset (hours)', default=0,
        help='Fixed hour correction applied to all ADMS-pushed attendance times.')
    live_capture_enabled = fields.Boolean(
        string='Enable Live Capture', default=False,
        help='Enable real-time attendance monitoring via pyzk.')
    live_capture_active = fields.Boolean(
        string='Live Capture Running', readonly=True, default=False, copy=False)
    live_capture_timeout = fields.Integer(
        string='Live Capture Timeout (seconds)', default=60)
    last_live_event_time = fields.Datetime(
        string='Last Live Event', readonly=True, copy=False)
    live_events_today = fields.Integer(
        string='Live Events Today', readonly=True,
        compute='_compute_live_events_today',
        help='Number of events captured today via live capture')
    lcd_enabled = fields.Boolean(string='Enable LCD Messages', default=False)
    lcd_welcome_message = fields.Char(string='Welcome Message', default='Welcome!')
    lcd_goodbye_message = fields.Char(string='Goodbye Message', default='Goodbye!')
    audio_enabled = fields.Boolean(string='Enable Audio Feedback', default=False)
    checkin_voice_index = fields.Integer(string='Check-in Voice', default=0)
    checkout_voice_index = fields.Integer(string='Check-out Voice', default=0)
    error_voice_index = fields.Integer(string='Error Voice', default=1)
    live_capture_log_count = fields.Integer(
        string='Live Capture Log Count', compute='_compute_live_capture_log_count')
    pyzk_status = fields.Selection([
        ('online', 'Online'), ('offline', 'Offline'), ('unknown', 'Unknown'),
    ], string='PyZK Status', default='unknown', readonly=True, copy=False,
       help='Last known result of a PyZK direct connection attempt.')
    pyzk_last_attempt = fields.Datetime(
        string='Last PyZK Attempt', readonly=True, copy=False)
    pyzk_last_success = fields.Datetime(
        string='Last PyZK Success', readonly=True, copy=False)

    # ==================== HIKVISION-ONLY FIELDS (ISAPI, Push, door,
    # location/capability detection) =========================================
    device_username = fields.Char(
        string='Username', default='admin', tracking=True,
        help='ISAPI login user. Hikvision terminals ship with "admin".')
    use_https = fields.Boolean(
        string='Use HTTPS', default=False, tracking=True,
        help='Connect over HTTPS instead of HTTP.')
    device_model = fields.Char(
        string='Model', readonly=True, copy=False,
        help='Hardware model reported by the device, e.g. DS-K1T320EFWX.')
    door_num = fields.Integer(
        string='Doors (electroLockNum)', readonly=True, copy=False)
    alarm_out_num = fields.Integer(string='Alarm Outputs', readonly=True, copy=False)
    alarm_in_num = fields.Integer(string='Alarm Inputs (localZoneNum)', readonly=True, copy=False)
    push_auto_fill_serial = fields.Boolean(
        string='Auto-fill Serial on First Heartbeat', default=True,
        help='Auto-captures the device serial from the first Push handshake.')
    push_receive_only = fields.Boolean(
        string='Receive Only (Block Time Sync)', default=True,
        help='When enabled, Odoo acts as a passive receiver for Push data.')
    db_scoped_server_url = fields.Char(
        string='Server Address (with DB name)', compute='_compute_db_scoped_server_url',
        help='Paste into the Hikvision firmware "Server Address" field.')
    push_server_port = fields.Char(
        string='Push Server Port', compute='_compute_db_scoped_server_url')
    push_server_url_raw = fields.Char(
        string='Raw Domain (no /db/ path)', compute='_compute_db_scoped_server_url')
    push_server_host_ip = fields.Char(
        string='Server IP', compute='_compute_db_scoped_server_url')
    push_auto_registered = fields.Boolean(
        string='Auto-Registered via Push', readonly=True, default=False, copy=False)
    push_pending_activation = fields.Boolean(
        string='Pending Activation', compute='_compute_push_pending_activation')
    push_port_status_html = fields.Html(
        string='Server Port Status', readonly=True, sanitize=False, copy=False)
    push_last_heartbeat = fields.Datetime(string='Last Push Heartbeat', readonly=True)
    push_status = fields.Selection([
        ('offline', 'Offline'), ('online', 'Online'),
    ], string='Push Status', compute='_compute_push_status', store=True)
    push_offline_threshold = fields.Integer(string='Push Offline Threshold (min)', default=10)
    push_record_count = fields.Integer(string='Push Records Pushed', readonly=True, default=0)
    push_attlog_stamp = fields.Integer(string='ATTLOG Stamp', readonly=True, default=0, copy=False)
    push_operlog_stamp = fields.Integer(string='OPERLOG Stamp', readonly=True, default=0, copy=False)
    push_device_seen_time = fields.Datetime(string='Push Device Last Seen Time', readonly=True, copy=False)
    push_device_seen_tz = fields.Char(string='Push Device Detected TZ', readonly=True, copy=False)
    push_device_echo_time = fields.Datetime(string='Push Device Current Time (Echo)', readonly=True, copy=False)
    auto_provision_employees = fields.Boolean(
        string='Auto-Create Employees from Unrecognized Punches', default=False,
        help='Create an employee automatically for unmapped device users.')
    push_custom_timezone = fields.Selection(
        '_tz_get', string='Push Timezone (Override)',
        help='[Hybrid Mode Only] Separate timezone for Push-pushed data.')
    push_time_offset_hours = fields.Integer(string='Push Time Offset (hours)', default=0)
    door_number = fields.Integer(
        string='Door Number', default=1,
        help='Which door on this controller to release.')
    push_log_count = fields.Integer(
        string='Push Log Count', compute='_compute_push_log_count')
    isapi_status = fields.Selection([
        ('online', 'Online'), ('offline', 'Offline'), ('unknown', 'Unknown'),
    ], string='ISAPI Status', default='unknown', readonly=True, copy=False)
    isapi_last_attempt = fields.Datetime(string='Last ISAPI Attempt', readonly=True, copy=False)
    isapi_last_success = fields.Datetime(string='Last ISAPI Success', readonly=True, copy=False)
    isapi_last_error = fields.Char(string='Last ISAPI Error', readonly=True, copy=False)
    device_tz_raw = fields.Char(string='Device Timezone (Detected)', readonly=True, copy=False)
    device_tz_offset = fields.Float(string='Device UTC Offset (Hours)', readonly=True, copy=False)
    device_tz_checked = fields.Datetime(string='Timezone Last Checked', readonly=True, copy=False)
    device_time_drift = fields.Float(string='Clock Drift (Minutes)', readonly=True, copy=False)
    device_tz_warning = fields.Char(
        string='Timezone Warning', compute='_compute_device_tz_warning')
    cap_checked = fields.Datetime(string='Capabilities Last Checked', readonly=True, copy=False)
    cap_face = fields.Boolean(string='Supports Face', readonly=True, copy=False)
    cap_fingerprint = fields.Boolean(string='Supports Fingerprint', readonly=True, copy=False)
    cap_card = fields.Boolean(string='Supports Card', readonly=True, copy=False)
    cap_user_info = fields.Boolean(string='Supports User Management', readonly=True, copy=False)
    cap_events = fields.Boolean(string='Supports Event Log', readonly=True, copy=False)
    cap_door_control = fields.Boolean(string='Supports Remote Door Unlock', readonly=True, copy=False)
    push_server_url = fields.Char(
        string='Odoo URL for the Device',
        help='Where the device should send its events, reachable from the device.')
    push_configured_on = fields.Datetime(string='Push Configured On', readonly=True, copy=False)
    push_last_event = fields.Datetime(string='Last Pushed Event', readonly=True, copy=False)
    push_event_count = fields.Integer(string='Events Received', readonly=True, copy=False)
    push_endpoint = fields.Char(
        string='Listening Endpoint', compute='_compute_push_endpoint')
    last_event_serial = fields.Integer(
        string='Last Imported Event Serial', readonly=True, copy=False)
    device_supplies_direction = fields.Boolean(
        string='Device Reports Check-in/out', readonly=True, copy=False)
    direction_source = fields.Char(
        string='Direction Decided By', compute='_compute_direction_source')

    # NOTE: PUSH_PATH is a plain class constant in the Hikvision source
    # module (not an Odoo field) — brought in here since _compute_push_endpoint
    # needs it.
    PUSH_PATH = '/hikvision/event'

    # ==================== SHARED COMPUTE / HELPER METHODS ==================

    def _tz_get(self):
        return [(x, x) for x in pytz.all_timezones]

    @api.depends('company_id')
    def _compute_company_timezone(self):
        for rec in self:
            rec.company_timezone = rec.company_id.partner_id.tz or self.env.company.partner_id.tz or 'UTC'

    def _compute_has_location(self):
        for rec in self:
            rec.has_location = bool(rec.latitude and rec.longitude)

    def _compute_device_log_count(self):
        """Count logs for each device"""
        log_data = self.env['biometric.device.log'].sudo()._read_group(
            [('device_id', 'in', self.ids)],
            groupby=['device_id'], aggregates=['__count'],
        )
        mapped = {device.id: count for device, count in log_data}
        for device in self:
            device.device_log_count = mapped.get(device.id, 0)

    def _compute_log_summary(self):
        """Compute success/failed/warning log counts.

        Raw attendance count (log_raw_count in the source modules) was
        dropped from this module — see the field-level NOTE above
        device_attendance_count. device_attendance_count below covers the
        same idea with a defensive vendor-model guard instead.
        """
        LogModel = self.env['biometric.device.log'].sudo()
        log_data = LogModel._read_group(
            [('device_id', 'in', self.ids),
             ('status', 'in', ['success', 'failed', 'warning'])],
            groupby=['device_id', 'status'],
            aggregates=['__count'],
        )
        status_map = {}
        for device, status, count in log_data:
            status_map.setdefault(device.id, {})[status] = count
        for device in self:
            counts = status_map.get(device.id, {})
            device.log_success_count = counts.get('success', 0)
            device.log_failed_count = counts.get('failed', 0)
            device.log_warning_count = counts.get('warning', 0)

    def _compute_device_attendance_count(self):
        """Count raw attendance records for each device.

        PHASE 3 TODO: dispatches to zk.machine.attendance /
        hikvision.machine.attendance, neither of which exists in this
        module yet. Defensively guarded with `in self.env` so this reads as
        0 (not a crash) until Phase 3 lands those models — safe to install
        and safe to view right now.
        """
        for device in self:
            model_name = 'zk.machine.attendance' if device.vendor == 'zk' else 'hikvision.machine.attendance'
            if model_name in self.env:
                device.device_attendance_count = self.env[model_name].sudo().search_count(
                    [('device_id', '=', device.id)])
            else:
                device.device_attendance_count = 0

    @api.depends('user_capacity', 'user_count', 'record_capacity', 'record_count')
    def _compute_usage_percent(self):
        """Calculate storage usage percentage"""
        for device in self:
            if device.user_capacity > 0:
                device.user_usage_percent = round((device.user_count / device.user_capacity) * 100, 2)
            else:
                device.user_usage_percent = 0.0
            if device.record_capacity > 0:
                device.record_usage_percent = round((device.record_count / device.record_capacity) * 100, 2)
            else:
                device.record_usage_percent = 0.0

    @api.depends('user_usage_percent', 'record_usage_percent')
    def _compute_storage_warning(self):
        """Check if device storage is critical (>80%)"""
        for device in self:
            device.storage_warning = (
                device.record_usage_percent > 80 or
                device.user_usage_percent > 80
            )

    @api.depends('connection_mode', 'vendor', 'adms_status', 'pyzk_status', 'push_status', 'isapi_status')
    def _compute_device_status(self):
        """Merged from both source modules' identically-shaped
        (mode-branching) implementations — see PLAN.md field-diff research.
        ZK dispatches on adms_status/pyzk_status, Hikvision on
        push_status/isapi_status; connection_mode's push-like value is
        'adms' for ZK and 'push' for Hikvision."""
        for device in self:
            mode = device.connection_mode
            if device.vendor == 'zk':
                push_like, direct_like, push_mode_name = device.adms_status, device.pyzk_status, 'adms'
            else:
                push_like, direct_like, push_mode_name = device.push_status, device.isapi_status, 'push'
            if mode == push_mode_name:
                device.device_status = push_like or 'unknown'
            elif mode == 'direct':
                device.device_status = direct_like or 'unknown'
            elif mode == 'hybrid':
                if push_like == 'online' or direct_like == 'online':
                    device.device_status = 'online'
                elif push_like == 'offline' and direct_like == 'offline':
                    device.device_status = 'offline'
                else:
                    device.device_status = 'unknown'
            else:
                device.device_status = 'unknown'

    @api.depends('connection_mode', 'vendor', 'adms_status', 'pyzk_status', 'push_status', 'isapi_status')
    def _compute_connectivity_warning(self):
        for device in self:
            if device.connection_mode != 'hybrid':
                device.connectivity_warning = False
                continue
            if device.vendor == 'zk':
                push_like, direct_like = device.adms_status, device.pyzk_status
                push_label, direct_label = 'ADMS push', 'PyZK direct connection'
            else:
                push_like, direct_like = device.push_status, device.isapi_status
                push_label, direct_label = 'Event Push', 'ISAPI direct connection'
            if push_like == 'online' and direct_like in ('offline', 'unknown'):
                device.connectivity_warning = _('%s is down — %s is active') % (direct_label, push_label)
            elif direct_like == 'online' and push_like in ('offline', 'unknown'):
                device.connectivity_warning = _('%s is offline — %s is active') % (push_label, direct_label)
            else:
                device.connectivity_warning = False

    def _get_device_timezone(self):
        """Return the timezone string this device's clock should be running in,
        and the timezone used to interpret incoming punches.

        Respects time_sync_method:
          server  → UTC
          odoo    → Odoo user / company timezone
          custom  → custom_timezone field (falls back to UTC)
          manual  → custom_timezone (for punch interpretation; actual clock
                    value is set via manual_datetime)

        NOTE: device_firmware_tz (auto-detected from ADMS/Push live punches)
        always wins over any configured method — it reflects the actual
        timezone the device hardware is operating in.
        """
        self.ensure_one()
        if self.device_firmware_tz:
            return self.device_firmware_tz
        method = self.time_sync_method or 'custom'
        if method == 'server':
            return 'UTC'
        elif method == 'odoo':
            return (self.env.context.get('tz')
                    or self.env.user.tz
                    or self.company_id.partner_id.tz
                    or 'UTC')
        else:
            return self.custom_timezone or 'UTC'

    def _detect_reachable_base_url(self):
        """Best-effort guess at an address the device could actually reach.

        The configured Web Base URL is often left at its installation
        default (e.g. http://localhost:8069), which no device on the LAN can
        ever dial. When this is computed while an admin has the form open in
        their browser, the address bar they used to reach Odoo is almost
        always on the same network as the device, so prefer that over the
        stored parameter.
        """
        try:
            from odoo.http import request
            if request and request.httprequest and request.httprequest.host:
                scheme = 'https' if request.httprequest.scheme == 'https' else 'http'
                return f'{scheme}://{request.httprequest.host}'
        except RuntimeError:
            pass
        return self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')

    def _detect_lan_ip(self, host_only):
        """Resolve host_only to an IP, auto-detecting this machine's own
        outbound-facing LAN IP if that would otherwise resolve to loopback."""
        import socket as _socket
        host_ip = ''
        if host_only:
            try:
                host_ip = _socket.gethostbyname(host_only)
            except Exception:
                host_ip = ''
        if not host_ip or host_ip.startswith('127.'):
            try:
                s = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
                try:
                    s.connect(('8.8.8.8', 80))
                    host_ip = s.getsockname()[0]
                finally:
                    s.close()
            except Exception:
                pass
        return host_ip

    def _split_server_url(self, base_url):
        """Shared host/port/ip splitting logic used by both the ADMS and
        Push server-address computes."""
        db_name = self.env.cr.dbname
        is_https = base_url.startswith('https://')
        host_part = base_url
        for prefix in ('https://', 'http://'):
            if host_part.startswith(prefix):
                host_part = host_part[len(prefix):]
                break
        host_segment = host_part.split('/')[0]
        if ':' in host_segment:
            host_only, port = host_segment.rsplit(':', 1)
        else:
            host_only = host_segment
            port = '443' if is_https else '80'
        server_address = f'{host_only}/db/{db_name}'
        host_ip = self._detect_lan_ip(host_only)
        return server_address, port, host_only, host_ip

    # ==================== ZK-ONLY COMPUTE METHODS ===========================

    @api.depends('company_id')
    def _compute_adms_server_url(self):
        base_url = self._detect_reachable_base_url()
        server_address, port, host_only, host_ip = self._split_server_url(base_url)
        for rec in self:
            rec.adms_server_url = server_address
            rec.adms_server_port = port
            rec.adms_server_url_raw = host_only
            rec.adms_server_host_ip = host_ip

    @api.depends('adms_auto_registered', 'active')
    def _compute_adms_pending_activation(self):
        for rec in self:
            rec.adms_pending_activation = bool(rec.adms_auto_registered and not rec.active)

    @api.depends('adms_last_heartbeat', 'adms_offline_threshold')
    def _compute_adms_status(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.adms_last_heartbeat:
                threshold_sec = max(1, rec.adms_offline_threshold or 10) * 60
                diff = (now - rec.adms_last_heartbeat).total_seconds()
                rec.adms_status = 'online' if diff < threshold_sec else 'offline'
            else:
                rec.adms_status = 'offline'

    def _compute_adms_command_count(self):
        """PHASE 3 TODO: needs adms.device.command, which doesn't exist in
        this module yet. Defensively guarded — reads as 0 until then."""
        for rec in self:
            if 'adms.device.command' in self.env:
                rec.adms_command_count = self.env['adms.device.command'].search_count([
                    ('device_id', '=', rec.id), ('status', '=', 'pending'),
                ])
            else:
                rec.adms_command_count = 0

    def _compute_live_capture_log_count(self):
        """Count live capture logs for each device"""
        log_data = self.env['biometric.device.log'].sudo()._read_group(
            [('device_id', 'in', self.ids), ('log_type', '=', 'live_capture')],
            groupby=['device_id'], aggregates=['__count'],
        )
        mapped = {device.id: count for device, count in log_data}
        for device in self:
            device.live_capture_log_count = mapped.get(device.id, 0)

    def _compute_live_events_today(self):
        """Count live events captured today.

        PHASE 3 TODO: needs zk.machine.attendance, which doesn't exist in
        this module yet. Defensively guarded — reads as 0 until then."""
        for device in self:
            if device.live_capture_enabled and 'zk.machine.attendance' in self.env:
                today_start = fields.Datetime.now().replace(hour=0, minute=0, second=0)
                device.live_events_today = self.env['zk.machine.attendance'].search_count([
                    ('address_id', '=', device.address_id.id if device.address_id else False),
                    ('punching_time', '>=', today_start),
                ])
            else:
                device.live_events_today = 0

    # ==================== HIKVISION-ONLY COMPUTE METHODS ====================

    @api.depends('company_id')
    def _compute_db_scoped_server_url(self):
        base_url = self._detect_reachable_base_url()
        server_address, port, host_only, host_ip = self._split_server_url(base_url)
        for rec in self:
            rec.db_scoped_server_url = server_address
            rec.push_server_port = port
            rec.push_server_url_raw = host_only
            rec.push_server_host_ip = host_ip

    @api.depends('push_auto_registered', 'active')
    def _compute_push_pending_activation(self):
        for rec in self:
            rec.push_pending_activation = bool(rec.push_auto_registered and not rec.active)

    @api.depends('push_last_heartbeat', 'push_offline_threshold')
    def _compute_push_status(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.push_last_heartbeat:
                threshold_sec = max(1, rec.push_offline_threshold or 10) * 60
                diff = (now - rec.push_last_heartbeat).total_seconds()
                rec.push_status = 'online' if diff < threshold_sec else 'offline'
            else:
                rec.push_status = 'offline'

    def _compute_push_log_count(self):
        """Count pushed-event logs for each device"""
        log_data = self.env['biometric.device.log'].sudo()._read_group(
            [('device_id', 'in', self.ids), ('log_type', '=', 'push')],
            groupby=['device_id'], aggregates=['__count'],
        )
        mapped = {device.id: count for device, count in log_data}
        for device in self:
            device.push_log_count = mapped.get(device.id, 0)

    def _push_base_url(self):
        """Base URL the device should dial, as seen from the device."""
        self.ensure_one()
        base = (self.push_server_url
                or self.env['ir.config_parameter'].sudo().get_param('web.base.url')
                or '')
        return base.strip().rstrip('/')

    @api.depends('push_server_url')
    def _compute_push_endpoint(self):
        for device in self:
            base = device._push_base_url()
            db = device.env.cr.dbname
            device.push_endpoint = (
                '%s%s/%s' % (base, device.PUSH_PATH, db) if base else '')

    def _compute_device_tz_warning(self):
        """Warn when the device clock's offset disagrees with Odoo's reading.

        This is the failure that silently shifts every punch by a fixed
        number of hours, and it is invisible unless surfaced.
        """
        for device in self:
            device.device_tz_warning = False
            if not device.device_tz_checked:
                continue
            try:
                configured = pytz.timezone(device._get_device_timezone())
            except Exception:  # noqa: BLE001 - unknown tz name
                continue
            now = datetime.datetime.now(pytz.utc)
            configured_offset = configured.utcoffset(now.replace(tzinfo=None)).total_seconds() / 3600.0
            if device.device_tz_offset and abs(configured_offset - device.device_tz_offset) > 0.5:
                device.device_tz_warning = _(
                    "Device clock reports UTC%(detected)+.1f but Odoo is set to "
                    "interpret it as UTC%(configured)+.1f — punches will be "
                    "shifted by %(diff).1f hour(s). Check Time Sync Method."
                ) % {
                    'detected': device.device_tz_offset,
                    'configured': configured_offset,
                    'diff': abs(configured_offset - device.device_tz_offset),
                }

    @api.depends('attendance_mode', 'device_supplies_direction')
    def _compute_direction_source(self):
        """Explain in plain words who decides check-in vs check-out."""
        for device in self:
            mode = device.attendance_mode
            if mode in ('traditional', 'traditional_per_day'):
                if device.device_supplies_direction:
                    device.direction_source = _(
                        'Device — punches carry a check-in/check-out status.')
                else:
                    device.direction_source = _(
                        'Odoo (automatic fallback) — this device does not stamp '
                        'a direction on its punches, so Traditional mode cannot '
                        'work. Enable Local T&A or Platform Attendance on the '
                        'device panel to change this.')
            else:
                device.direction_source = _('Odoo — %s decides check-in/out automatically.') % (
                    dict(device._fields['attendance_mode'].selection).get(mode, mode))
