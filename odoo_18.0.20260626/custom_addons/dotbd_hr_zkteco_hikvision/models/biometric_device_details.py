# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Unified device model — Phases 2 & 3 of the ZKTeco+Hikvision merge (PLAN.md).

Both source modules built this model independently: ~5300 lines (ZK) and
~4200 lines (Hikvision), ~250 methods combined, ~4000 diff lines between
them. Phase 2 delivered the field schema; Phase 3 (this pass) ported the
full action/cron/transport method layer. See TODO.md for the exact
classification used for every one of the 69 same-named methods, generated
by AST-diffing both source files rather than eyeballing them:

- 36 were byte-identical (no vendor dependency at all) — copied once.
- 13 differed only in an `ir.config_parameter` key's module prefix
  (`dotbd_hr_zk_attendance_suite.x` vs `..._hikvision...x`) — merged once,
  repointed to this module's own namespace per CLAUDE.md rule #2.
- 13 differed only in a vendor-specific model/field name or cosmetic wording
  (e.g. `zk.machine.attendance` vs `hikvision.machine.attendance`,
  `adms_auto_registered` vs `push_auto_registered`) — merged into one method
  with a small inline `self.vendor` branch, same style as the pre-existing
  `_compute_device_status`.
- 7 were genuinely different transport code (pyzk/TCP vs ISAPI/HTTP —
  `action_download_attendance`, `action_test_connection`,
  `action_restart_device`, `action_set_timezone`,
  `action_sync_users_to_device`, `action_unlock_door`,
  `action_import_employees_from_device`) — kept as a dispatcher plus a
  `_zk_<name>`/`_hik_<name>` pair, ported verbatim from each source file.

Plus the 35 ZK-only methods (ADMS transport, pyzk, LCD/audio, live capture,
fingerprint templates) and 20 Hikvision-only methods (ISAPI transport, push
event handling, capability/timezone detection), both ported as-is — they are
only ever called on a record of their own vendor.

What THIS file delivers, in total:
- The full field schema: a `vendor` selection field, all shared fields, and
  every vendor-exclusive field from both (side by side, never merged into
  one field — see PLAN.md's reasoning: ADMS and ISAPI/Push are different
  transports and forcing one field to serve both would be the complex
  version of this module).
- The full action/cron/transport method layer described above.
- This unblocks the six Phase-1 files that had a hard Many2one/Many2many/
  SQL-view dependency on this model (see TODO.md Phase 1 "two new classes
  of install-time blocker"), and daily_attendance.py's UNION view.

What this file still does NOT include: the device form view (Phase 5),
`dotbd.biometric.transfer.wizard` / `hikvision.biometric.transfer.wizard`
(Phase 4), and the ZK/Hikvision "import users from device" wizard models
that `action_import_employees_from_device` creates records in — that action
is safe to install (runtime-only dependency, same pattern already used
elsewhere in this module) but will raise until those wizards land.
"""
import base64
import bisect
import datetime
import json
import logging
import re
import threading
import time as _time
from collections import defaultdict
from urllib.parse import urlparse

import pytz
from markupsafe import Markup

from odoo import api, fields, models, _, SUPERUSER_ID
from odoo.modules.registry import Registry as odoo_registry
from odoo.exceptions import UserError, ValidationError

from .zk_machine_attendance import ZkMachineAttendance
from .hikvision_isapi import (
    HikvisionISAPI,
    HikvisionError,
    HikvisionAuthError,
    HikvisionConnectionError,
    HikvisionNotSupported,
    HikvisionResponseError,
    parse_device_timezone,
)

_logger = logging.getLogger(__name__)
try:
    from zk import ZK, const
except ImportError:
    try:
        # pyzk2 is a maintained fork published on PyPI; it imports as 'pyzk2'
        # and exposes the same ZK class + const submodule as pyzk.
        from pyzk2 import ZK, const
    except ImportError:
        _logger.error("Please install the 'pyzk' or 'pyzk2' library — "
                      "direct-TCP (PyZK) features are disabled; ADMS still works.")


class BiometricDeviceDetails(models.Model):
    """Unified ZKTeco + Hikvision biometric device model. See module
    docstring above for what has and has not been ported to this file."""
    _name = 'biometric.device.details'
    _description = 'Biometric Device Details - Enhanced'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ─── Timezone offset → common timezone name mapping ───────────────────
    # A detected offset is a FIXED number of hours; it carries no DST rule.
    # Mapping it onto a DST-observing zone silently moves the device by an
    # hour for half the year — -6.0 used to map to America/Chicago, which is
    # UTC-6 in January and UTC-5 in July. Etc/GMT zones are fixed offsets.
    # NOTE the POSIX sign inversion in their NAMES: Etc/GMT+6 is UTC-6.
    #
    # Phase 8 completion pass: this replaces the city-name map inherited from
    # the ZKTeco source (America/Anchorage, America/Chicago, …), which had
    # exactly the DST drift described above. The Hikvision source module had
    # already fixed it and ships a test that walks every entry in January and
    # July asserting the offset does not move; that test now covers both
    # vendors here, since a ZKTeco device's detected offset is just as
    # DST-free as a Hikvision one's.
    _TZ_OFFSET_MAP = {
        float(_h): ('UTC' if _h == 0 else 'Etc/GMT%+d' % -_h)
        for _h in range(-12, 15)
    }
    # Half-hour and quarter-hour zones have no Etc/GMT equivalent, so these
    # stay as the canonical city zone. None of them observes DST.
    _TZ_OFFSET_MAP.update({
        3.5: 'Asia/Tehran',
        4.5: 'Asia/Kabul',
        5.5: 'Asia/Kolkata',
        5.75: 'Asia/Kathmandu',
        6.5: 'Asia/Yangon',
        9.5: 'Australia/Darwin',
        # -3.5 (Newfoundland) is deliberately absent: America/St_Johns is the
        # only half-hour zone that observes DST, so listing it would put the
        # DST drift straight back. An unmatched offset falls through to the
        # nearest entry instead.
    })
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
    log_raw_count = fields.Integer(
        string='Raw Records', compute='_compute_log_summary',
        help='Total raw attendance records downloaded from this device.')
    device_attendance_count = fields.Integer(
        string='Attendance Count', compute='_compute_device_attendance_count')
    # PHASE 3: re-enabled now that both vendor attendance models exist. Kept
    # as two vendor-specific One2many fields rather than one merged field —
    # a relational field's comodel_name can't vary per-record, and this
    # matches the side-by-side (not merged) design used for every other
    # ADMS/Push field pair on this model. Only the field matching a device's
    # own vendor will ever be populated for that record.
    device_zk_attendance_ids = fields.One2many(
        'zk.machine.attendance', 'device_id', string='ZK Attendance Records')
    device_hik_attendance_ids = fields.One2many(
        'hikvision.machine.attendance', 'device_id', string='Hikvision Attendance Records')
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
    def init(self):
        super().init()
        # Partial unique index (only when a serial is actually set) — Odoo 18
        # has no models.UniqueIndex helper, so this is the DB-level backstop;
        # _check_device_serial_unique below gives the friendly error message,
        # since Odoo's pg-error translator only recognizes named constraints
        # (pg_constraint), not a free-standing partial index like this one.
        self.env.cr.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS biometric_device_details_device_serial_unique
            ON biometric_device_details (device_serial)
            WHERE device_serial IS NOT NULL AND device_serial != ''
        """)

    @api.constrains('device_serial')
    def _check_device_serial_unique(self):
        for rec in self:
            if not rec.device_serial:
                continue
            duplicate = self.search([
                ('device_serial', '=', rec.device_serial),
                ('id', '!=', rec.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    "A device with this serial number already exists! "
                    "Each ADMS/Push device must have a unique serial number."))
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
    # Default follows vendor: the static default below is ZKTeco's 4370, and
    # create() (see _apply_vendor_default_port) swaps it for Hikvision's 80
    # whenever a Hikvision device is created without an explicit port. The
    # onchange further down does the same thing live in the form. Both are
    # needed — an onchange never fires for a record created from code, an
    # import, or the API, which is exactly how the ISAPI tests create theirs.
    port_number = fields.Integer(string='Port Number', default=4370,
                                 help="TCP port for ZKTeco (default 4370) or HTTP/HTTPS port "
                                      "for Hikvision (default 80, or 443 for HTTPS).",
                                 tracking=True)

    # ==================== ZK-ONLY FIELDS (ADMS push, LCD/audio, live
    # capture, pyzk connection status) =======================================
    adms_auto_fill_serial = fields.Boolean(
        string='ADMS: Auto-fill Serial on First Heartbeat',
        default=True,
        help='When enabled, the device serial number is automatically captured '
             'from the first ADMS handshake and saved to this record. '
             'Disable if you want to set the serial manually and prevent '
             'any automatic changes.')
    adms_receive_only = fields.Boolean(
        string='ADMS: Receive Only (Block Time Sync)',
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
        string='ADMS: Raw Domain (no /db/ path)', compute='_compute_adms_server_url',
        help='Bare host with NO database path, for firmware that will not accept '
             'a path. Devices connecting this way auto-register as INACTIVE.')
    adms_server_host_ip = fields.Char(
        string='ADMS: Server IP', compute='_compute_adms_server_url',
        help='Best-effort DNS resolution of the domain above.')
    adms_auto_registered = fields.Boolean(
        string='Auto-Registered via ADMS', readonly=True, default=False, copy=False,
        help='Set automatically when this device first contacted the server via '
             'ADMS push and was created without manual setup.')
    adms_pending_activation = fields.Boolean(
        string='ADMS: Pending Activation', compute='_compute_adms_pending_activation',
        help='True for auto-registered devices that are still inactive.')
    adms_port_status_html = fields.Html(
        string='ADMS: Server Port Status', readonly=True, sanitize=False, copy=False,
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
        string='ADMS: ATTLOG Stamp', readonly=True, default=0, copy=False)
    adms_operlog_stamp = fields.Integer(
        string='ADMS: OPERLOG Stamp', readonly=True, default=0, copy=False)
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
        string='Push: Auto-fill Serial on First Heartbeat', default=True,
        help='Auto-captures the device serial from the first Push handshake.')
    push_receive_only = fields.Boolean(
        string='Push: Receive Only (Block Time Sync)', default=True,
        help='When enabled, Odoo acts as a passive receiver for Push data.')
    db_scoped_server_url = fields.Char(
        string='Server Address (with DB name)', compute='_compute_db_scoped_server_url',
        help='Paste into the Hikvision firmware "Server Address" field.')
    push_server_port = fields.Char(
        string='Push Server Port', compute='_compute_db_scoped_server_url')
    push_server_url_raw = fields.Char(
        string='Push: Raw Domain (no /db/ path)', compute='_compute_db_scoped_server_url')
    push_server_host_ip = fields.Char(
        string='Push: Server IP', compute='_compute_db_scoped_server_url')
    push_auto_registered = fields.Boolean(
        string='Auto-Registered via Push', readonly=True, default=False, copy=False)
    push_pending_activation = fields.Boolean(
        string='Push: Pending Activation', compute='_compute_push_pending_activation')
    push_port_status_html = fields.Html(
        string='Push: Server Port Status', readonly=True, sanitize=False, copy=False)
    push_last_heartbeat = fields.Datetime(string='Last Push Heartbeat', readonly=True)
    push_status = fields.Selection([
        ('offline', 'Offline'), ('online', 'Online'),
    ], string='Push Status', compute='_compute_push_status', store=True)
    push_offline_threshold = fields.Integer(string='Push Offline Threshold (min)', default=10)
    push_record_count = fields.Integer(string='Push Records Pushed', readonly=True, default=0)
    push_attlog_stamp = fields.Integer(string='Push: ATTLOG Stamp', readonly=True, default=0, copy=False)
    push_operlog_stamp = fields.Integer(string='Push: OPERLOG Stamp', readonly=True, default=0, copy=False)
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
    device_tz_readable = fields.Char(
        string='Reads As', compute='_compute_device_tz_readable',
        help='The raw device timezone string translated into a plain UTC '
             'offset, so the inverted POSIX sign cannot be misread. '
             'Hikvision devices report a POSIX string with an inverted sign; '
             'ZKTeco devices report a plain offset.')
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

    @api.constrains('vendor', 'connection_mode')
    def _check_connection_mode_matches_vendor(self):
        """PHASE 5: connection_mode's selection has all 4 options
        (direct/adms/push/hybrid) on every record regardless of vendor —
        Odoo Selection widgets can't be domain-filtered per record the way
        Many2one fields can, so the radio buttons in each vendor's
        Configuration page show all 4 (see the view's own NOTE). Enforce
        the real rule server-side instead: 'adms' only makes sense for ZK,
        'push' only for Hikvision."""
        for rec in self:
            if rec.vendor == 'zk' and rec.connection_mode == 'push':
                raise ValidationError(_(
                    "Connection Mode 'Push' is a Hikvision-only mode. This "
                    "is a ZKTeco device — use Direct, ADMS, or Hybrid."))
            if rec.vendor == 'hikvision' and rec.connection_mode == 'adms':
                raise ValidationError(_(
                    "Connection Mode 'ADMS' is a ZKTeco-only mode. This is "
                    "a Hikvision device — use Direct, Push, or Hybrid."))

    _VENDOR_DEFAULT_PORT = {'zk': 4370, 'hikvision': 80}

    @api.model_create_multi
    def create(self, vals_list):
        """Give a Hikvision device port 80 instead of ZKTeco's 4370.

        The field's static default cannot depend on another field's value, and
        the onchange below only runs in the form — so a device created from
        code, an import, the API, or a test would otherwise be stored with
        4370 and fail its first ISAPI call against a port nothing listens on.
        An explicitly supplied port always wins.
        """
        for vals in vals_list:
            self._apply_vendor_default_port(vals)
        return super().create(vals_list)

    @api.model
    def _apply_vendor_default_port(self, vals):
        """Fill in the vendor's default port when none was given."""
        vendor = vals.get('vendor') or self.default_get(['vendor']).get('vendor')
        if not vals.get('port_number') and vendor in self._VENDOR_DEFAULT_PORT:
            vals['port_number'] = self._VENDOR_DEFAULT_PORT[vendor]

    @api.onchange('vendor')
    def _onchange_vendor_port_number(self):
        """PHASE 5: port_number defaulted to 4370 (ZK's port) regardless of
        vendor since Phase 2 — flagged there as a TODO, confirmed still true
        by Phase 3's smoke test (a Hikvision device's ISAPI probe tried port
        4370 instead of 80). Only touch it when it's still at either
        vendor's default, so a manually-set custom port (e.g. an HTTPS 443)
        survives switching vendor by mistake and back."""
        for rec in self:
            if rec.port_number in (0, False) or rec.port_number in self._VENDOR_DEFAULT_PORT.values():
                rec.port_number = self._VENDOR_DEFAULT_PORT.get(rec.vendor, 4370)

    # ==================== HIKVISION-ONLY: timezone decoding + event-push
    # configuration ====================
    # Brought over verbatim from the Hikvision source module during the
    # Phase 8 completion pass — an AST-level field/method diff of both source
    # models against this merged one found these eight methods and
    # device_tz_readable had been dropped in Phase 2's field-schema merge.
    # They are not optional extras: hikvision_push_config_wizard.py calls
    # four of them (push_addressing_for / push_xml_body /
    # push_config_defaults / apply_push_config), and _push_log_details exists
    # specifically so `_()` can resolve a language from a model frame — a
    # controller frame cannot, which is why calling `_()` inline there logged
    # a stack trace per pushed punch.

    @api.depends('effective_timezone', 'device_tz_raw', 'device_tz_offset')
    def _compute_device_tz_readable(self):
        """Decode the device's raw POSIX string into something readable.

        Shown next to the raw value everywhere it appears. Without this the
        form says "CST-6:00:00" and leaves the reader to work out that it is
        UTC+6, which nobody does — they read it as UTC-6 and go looking for a
        bug that is not there.
        """
        for device in self:
            raw = device.effective_timezone or device.device_tz_raw or ''
            offset = parse_device_timezone(raw) if raw else None
            if offset is None:
                device.device_tz_readable = (
                    _('UTC%+g (from punches)') % device.device_tz_offset
                    if device.device_tz_offset else False)
                continue
            device.device_tz_readable = _(
                'UTC%(hours)+g — "%(raw)s" is POSIX, sign inverted'
            ) % {'hours': offset.total_seconds() / 3600.0, 'raw': raw}
    @staticmethod
    def _utc_offset_hours(tz_name):
        """Hours east of UTC for an Olson timezone name, 0.0 if unknown."""
        try:
            offset = pytz.timezone(tz_name).utcoffset(
                datetime.datetime.now().replace(tzinfo=None))
        except Exception:  # noqa: BLE001 - unknown tz name
            return 0.0
        return offset.total_seconds() / 3600.0
    def _configured_timezone(self):
        """The timezone the USER asked for, ignoring anything auto-detected.

        Kept separate from :meth:`_get_device_timezone` because the two answer
        different questions. Interpreting a punch must use whatever zone the
        device is actually running in (detected wins). *Writing* a zone to the
        device must use the configured one — feeding the detected value back
        is circular: it can only ever re-assert the zone the device already
        has, so "Sync Time" would silently lock in a wrong zone instead of
        correcting it. That is exactly how a Dhaka device ended up on UTC-6:
        a detected offset of -6 was mapped to America/Chicago, stored as
        device_firmware_tz, and then written back on every sync.
        """
        self.ensure_one()
        method = self.time_sync_method or 'custom'

        if method == 'server':
            return 'UTC'
        elif method == 'odoo':
            return (self.env.context.get('tz')
                    or self.env.user.tz
                    or self.company_id.partner_id.tz
                    or 'UTC')
        else:
            # 'custom' and 'manual' both use custom_timezone for interpretation
            return self.custom_timezone or 'UTC'
    @staticmethod
    def push_addressing_for(host):
        """Which XML element the device wants this host in.

        The device keeps the address in one of two different elements and must
        be told which: ``<ipAddress>`` for a literal IP, ``<hostName>`` for a
        domain. Sending a domain inside ``<ipAddress>`` is rejected outright —
        ``statusCode=6, subStatusCode=badXmlContent, errorMsg=ipAddress`` — and
        the device then stores an empty host, so "Check Push Settings" reads
        back as ``https://:443/...``. Any cloud-hosted Odoo (Odoo.sh and
        friends) is reached by domain, so both forms have to be supported.

        Returns the ``addressingFormatType`` value and the matching tag name.
        """
        host = (host or '').strip()
        is_ipv4 = re.match(r'^\d{1,3}(\.\d{1,3}){3}$', host) is not None
        is_ipv6 = ':' in host
        if is_ipv4 or is_ipv6:
            return 'ipaddress', 'ipAddress'
        return 'hostname', 'hostName'
    @api.model
    def push_xml_body(self, host, port, protocol, path):
        """The exact ``HttpHostNotification`` payload to PUT into the device.

        Kept public and free of ``self`` state so the wizard can display it
        verbatim — what the user reads is byte-for-byte what gets sent, and
        what the standalone shell scripts send too.
        """
        addressing, tag = self.push_addressing_for(host)
        # Deliberately no <SubscribeEvent> block: on the reference firmware,
        # explicitly requesting eventMode 'list' demands every child tag under
        # <Event> be present (even empty) or the device rejects the whole PUT
        # with "MessageParametersLack". Omitting the block entirely lets the
        # device apply its own default, which is 'all' — already covering
        # AccessControllerEvent, verified against a live unit 2026-07-28.
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<HttpHostNotification version="2.0" '
            'xmlns="http://www.isapi.org/ver20/XMLSchema">'
            '<id>1</id>'
            '<url>%(path)s</url>'
            '<protocolType>%(proto)s</protocolType>'
            '<parameterFormatType>XML</parameterFormatType>'
            '<addressingFormatType>%(addressing)s</addressingFormatType>'
            '<%(tag)s>%(host)s</%(tag)s>'
            '<portNo>%(port)s</portNo>'
            '<httpAuthenticationMethod>none</httpAuthenticationMethod>'
            '</HttpHostNotification>'
        ) % {
            'path': path,
            'proto': 'HTTPS' if (protocol or 'http').lower() == 'https' else 'HTTP',
            'addressing': addressing,
            'tag': tag,
            'host': host,
            'port': port,
        }
    def push_config_defaults(self):
        """Best-effort listening settings, derived from the configured URL.

        Never raises — the wizard has to open even when nothing is configured
        yet, so it can show the user *what* is missing. Validation lives in
        :meth:`apply_push_config`, which runs when they press the button.
        """
        self.ensure_one()
        base = self._push_base_url()
        parsed = urlparse(base if '://' in base else 'http://' + base) \
            if base else None
        scheme = (parsed.scheme if parsed else '') or 'http'
        return {
            'host': (parsed.hostname if parsed else '') or '',
            'port': (parsed.port if parsed else 0)
                    or (443 if scheme == 'https' else 80),
            'protocol': 'https' if scheme == 'https' else 'http',
            'path': '%s/%s' % (self.PUSH_PATH, self.env.cr.dbname),
        }
    def apply_push_config(self, host, port, protocol, path):
        """Write one set of listening settings into the device.

        Shared by the wizard and by anything calling this directly. Raises
        UserError on anything the device would reject, so the caller does not
        have to pre-validate.
        """
        self.ensure_one()
        host = (host or '').strip()
        path = (path or '').strip()
        if not host:
            raise UserError(_(
                'No address to give the device.\n\nFill in "Odoo Host" — it '
                'has to be an address the device itself can reach, for example '
                '192.168.10.32 or attendance.example.com.'))
        if host in ('localhost', '127.0.0.1', '::1'):
            raise UserError(_(
                'The device cannot reach "%s".\n\nThat address means "this '
                'machine" to whoever asks, so the device would call itself. '
                'Use the LAN IP or public domain of the Odoo server instead.')
                % host)
        if not path.startswith('/'):
            raise UserError(_('The listening path must start with "/".'))
        # urlLen caps at 128 on the reference firmware.
        if len(path) > 128:
            raise UserError(_('The listening path is too long for the device '
                              '(%s characters, limit 128).') % len(path))
        if not port:
            raise UserError(_('Set the port the device should connect to.'))

        body = self.push_xml_body(host, port, protocol, path)
        try:
            with self._get_isapi(timeout=20) as api:
                api.put('/ISAPI/Event/notification/httpHosts/1', xml_body=body)
        except HikvisionNotSupported as error:
            raise UserError(_(
                'This device does not support event push.\n\n%(error)s\n\n'
                'Use Direct (ISAPI) connection mode instead.'
            ) % {'error': error})
        except HikvisionError as error:
            self._record_isapi_result(False, str(error))
            raise UserError(_(
                'Could not configure push on %(device)s.\n\n%(error)s'
            ) % {'device': self.name, 'error': error})

        self._record_isapi_result(True)
        self.sudo().write({'push_configured_on': fields.Datetime.now()})
        return '%s://%s:%s%s' % (
            'https' if (protocol or 'http').lower() == 'https' else 'http',
            host, port, path)
    def _push_log_details(self, row, outcome):
        """One-line audit summary of a pushed punch, for `biometric.device.log`.

        Lives on the model rather than in the controller purely so `_()` can
        find a language: it resolves one by inspecting its caller's frame for
        `self.env`, which a controller method does not have. Called from the
        controller this logged a full stack trace per punch.
        """
        self.ensure_one()
        return _(
            'Pushed punch at %(time)s for device user %(user)s '
            '(%(name)s): %(outcome)s.\n'
            'major=%(major)s minor=%(minor)s has_face_rect=%(face)s '
            'verify_mode=%(verify)s'
        ) % {
            'time': row['punch_time'],
            'user': row['employee_no'],
            'name': row['name'] or '—',
            'outcome': outcome,
            'major': row.get('major'),
            'minor': row.get('minor'),
            'face': row.get('has_face_rect'),
            'verify': row.get('verify_mode') or '—',
        }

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
        """Compute success/failed/warning log counts, plus the raw
        attendance record count (log_raw_count) — PHASE 3: re-enabled now
        that both vendor attendance models exist, dispatched via
        _raw_attendance_model() like device_attendance_count below."""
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
            device.log_raw_count = self.env[device._raw_attendance_model()].sudo().search_count(
                [('device_id', '=', device.id)])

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

    # Replaced during the Phase 8 completion pass with the Hikvision source
    # module's version of this compute, which is strictly better on three
    # counts and applies just as well to a ZKTeco device: it declares the
    # @api.depends the merged copy had lost (so the warning actually
    # recomputes when the timezone settings change), it warns from a 0.25h
    # gap instead of 0.5h (half-hour zones like Asia/Kolkata sit exactly on
    # the old threshold), and it reports a signed gap plus the two ways to
    # fix it rather than an absolute number.
    @api.depends('device_tz_offset', 'device_tz_raw', 'device_tz_checked',
                 'custom_timezone', 'time_sync_method', 'device_firmware_tz')
    def _compute_device_tz_warning(self):
        """Warn when the device clock's offset disagrees with Odoo's reading.

        This is the failure that silently shifts every punch by a fixed number
        of hours, and it is invisible unless surfaced.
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
            configured_hours = configured.utcoffset(
                now.replace(tzinfo=None)).total_seconds() / 3600.0
            detected_hours = device.device_tz_offset or 0.0
            gap = round(detected_hours - configured_hours, 2)
            if abs(gap) >= 0.25:
                device.device_tz_warning = _(
                    'Device clock runs at UTC%+g while Odoo interprets its punches '
                    'as UTC%+g — every punch would be off by %+g hours. '
                    'Either press Sync Time to move the device onto the Odoo '
                    'timezone, or set Custom Timezone to match the device.'
                ) % (detected_hours, configured_hours, gap)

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


    # ==================== PHASE 3: byte-identical business-logic methods

    # (auto-close / roster-window / duplicate-punch pairing engine — confirmed

    # byte-identical between both source modules, no vendor dependency at all).

    # =========================================================================

    def _auto_close_stale_per_day(self, employee, day_start_utc, hr_att_sudo,
                                  now_ref=None):
        """Close open attendance records left over from previous days.

        Night-shift-safe: a record whose check-in belongs to a genuine
        crossing-midnight shift (roster or fixed working schedule) is NEVER
        slammed shut at 23:59. While that overnight shift is still running (or
        just ended, within grace) it is left OPEN so the employee's next-morning
        check-out punch closes it naturally. Once its real end has passed and it
        was never closed, it is closed at the shift end on the NEXT day and
        flagged for HR review. Records with no overnight schedule keep the
        classic 23:59:59 end-of-day close.

        ``now_ref`` is the reference "now" (naive UTC) used to decide whether an
        overnight shift is still running — the triggering punch time when called
        from live pairing, else server time.
        """
        if now_ref is None:
            now_ref = fields.Datetime.now()
        if isinstance(now_ref, str):
            now_ref = fields.Datetime.from_string(now_ref)
        if now_ref.tzinfo is not None:
            now_ref = now_ref.astimezone(pytz.UTC).replace(tzinfo=None)
        grace = datetime.timedelta(hours=max(self._get_auto_close_offset(), 1))

        stale = hr_att_sudo.search([
            ('employee_id', '=', employee.id),
            ('check_out', '=', False),
            ('check_in', '<', day_start_utc),
        ])
        tz_str = self._get_device_timezone()
        try:
            local_tz = pytz.timezone(tz_str)
        except pytz.UnknownTimeZoneError:
            local_tz = pytz.UTC

        for rec in stale:
            checkin_utc = rec.check_in
            if checkin_utc.tzinfo is None:
                checkin_naive = checkin_utc
                checkin_utc = pytz.UTC.localize(checkin_utc)
            else:
                checkin_naive = checkin_utc.astimezone(pytz.UTC).replace(tzinfo=None)

            # ── Night-shift guard: never end-of-day an overnight shift ──────────
            night = self._definite_night_window(employee, checkin_naive)
            if night:
                if now_ref <= night[1] + grace:
                    # Shift is still running (or just ended within grace) — leave
                    # it open so the next-morning punch closes it.
                    continue
                # Overnight shift ended and was never closed → close at its real
                # end (next day), preferring a real punch, and flag for HR review.
                self._close_open_record_at_shift_end(rec, employee)
                continue

            # ── Classic day-worker end-of-day close at 23:59:59 ─────────────────
            checkin_local = checkin_utc.astimezone(local_tz)
            eod_local = local_tz.localize(
                datetime.datetime.combine(checkin_local.date(), datetime.time(23, 59, 59)))
            eod_utc = eod_local.astimezone(pytz.UTC).replace(tzinfo=None)

            # ── Plan 2 / Phase 2: prefer a REAL punch on that day over 23:59.
            real_punch = self._find_last_real_punch(employee, checkin_naive, eod_utc)
            if real_punch and real_punch > checkin_naive:
                check_out_utc = real_punch
                close_type = 'auto_last_punch'
                reason = None
                note = None
            else:
                check_out_utc = eod_utc
                close_type = 'auto_eod'
                reason = 'missing_check_out'
                note = _(
                    "Auto-closed at end of day %s (no check-out punch found). "
                    "Original check-in %s.") % (eod_utc, checkin_naive)

            rec.with_context(dotbd_sync=True).write({'check_out': check_out_utc})
            self._flag_attendance(rec, close_type, reason, note)
            _logger.warning(
                f"Per-Day mode: Auto-closed stale attendance for {employee.name} "
                f"(check-in: {rec.check_in}, check-out: {check_out_utc}, type: {close_type})")

    def _auto_close_stale_shift(self, employee, now_utc, hr_att_sudo):
        """Close any open attendance whose shift end is already in the past.

        Used by ``auto`` and ``traditional`` modes as a drop-in replacement for
        the calendar-day-based ``_auto_close_stale_per_day`` — it respects
        night shifts and flexible schedules.

        A DEFINITE schedule (roster or fixed working schedule — including
        overnight shifts) is always closed at its real end automatically, so a
        forgotten check-out is closed at the shift end and flagged for HR review
        even when ``enable_auto_close`` is off. The FABRICATED fallback close
        (flexible / no-schedule, where the end is only guessed from
        ``max_shift_hours``) stays gated behind ``enable_auto_close`` to preserve
        the opt-in behaviour for unscheduled staff.
        """
        auto_close_on = self._is_auto_close_enabled()
        if isinstance(now_utc, str):
            now_utc = fields.Datetime.from_string(now_utc)
        if now_utc.tzinfo is not None:
            now_utc = now_utc.astimezone(pytz.UTC).replace(tzinfo=None)

        # Coexistence: if Odoo native auto_check_out would handle this employee,
        # skip to avoid two different formulas writing different check_out times.
        company = employee.company_id
        calendar = self._get_employee_resource_calendar(employee)
        is_flexible = bool(
            calendar and (
                getattr(calendar, 'flexible_hours', False)
                or getattr(calendar, 'flexible', False)
            )
        )
        if (company and getattr(company, 'auto_check_out', False)
                and calendar and not is_flexible):
            return

        open_records = hr_att_sudo.search([
            ('employee_id', '=', employee.id),
            ('check_out', '=', False),
        ], order='check_in asc')

        for rec in open_records:
            check_in_utc = rec.check_in
            if isinstance(check_in_utc, str):
                check_in_utc = fields.Datetime.from_string(check_in_utc)
            if self._is_within_same_shift(employee, check_in_utc, now_utc):
                continue  # this punch still belongs to that open shift
            # Overtime check-out: the first punch just past the scheduled end
            # (e.g. leaving at 08:00 for a 06:00 night-shift end) that does NOT
            # start a new shift is this shift's real check-out. Leave the record
            # open so the caller pairs this punch as its check-out instead of
            # fabricating the shift end and flagging a false "missing check-out".
            s_start, s_end = self._get_employee_shift_window(employee, check_in_utc)
            if self._punch_is_overtime_checkout(employee, s_start, s_end, now_utc):
                continue
            # Past the shift end. Close automatically when the shift is DEFINITE
            # (real schedule); otherwise only when the global switch is on.
            definite = self._get_definite_shift_window(employee, check_in_utc)
            if definite is not None or auto_close_on:
                self._close_open_record_at_shift_end(rec, employee)

    def _auto_sync_time(self, conn):
        """Check device time and auto-sync if drifted beyond 30 seconds.
        Also persists the effective_timezone on the device record.
        Returns the timezone string the device clock is running in.
        """
        self.ensure_one()
        device_tz_str = self._get_device_timezone()
        expected_time = self._compute_expected_device_time()

        try:
            device_time = conn.get_time()
            if device_time:
                drift = abs((expected_time - device_time).total_seconds())
                if drift > 30:  # More than 30 seconds drift
                    _logger.info(
                        "Device %s time drift: %.1fs (device=%s, expected=%s). Auto-syncing...",
                        self.name, drift, device_time, expected_time)
                    conn.set_time(expected_time)
                    _logger.info("Device %s time auto-synced to %s (%s)",
                                 self.name, expected_time, device_tz_str)
                else:
                    _logger.debug(
                        "Device %s time OK (drift: %.1fs)", self.name, drift)
            else:
                # Can't read time, force sync
                conn.set_time(expected_time)
                _logger.info(
                    "Device %s time could not be read, forced sync to %s",
                    self.name, expected_time)
        except Exception as e:
            _logger.warning(
                "Device %s auto-sync time failed: %s. Proceeding with download.",
                self.name, e)

        # Persist the effective timezone
        try:
            with self.env.cr.savepoint():
                self.write({'effective_timezone': device_tz_str})
        except Exception as _tz_err:
            _logger.warning("Device %s: could not persist effective_timezone: %s", self.name, _tz_err)
        return device_tz_str

    def _calendar_night_window(self, employee, ref_utc, cal):
        """If the fixed calendar defines a night shift (an evening line ending at
        midnight plus a next-day early-morning line), return the stitched
        (start_utc, end_utc) window that contains ``ref_utc`` — checking the
        ref's local day and the previous day. Else None. Naive UTC."""
        tzname = cal.tz or (employee.tz if employee else False) or 'UTC'
        try:
            tz = pytz.timezone(tzname)
        except Exception:
            tz = pytz.UTC

        def _hm(v):
            h = int(v)
            m = int(round((v - h) * 60))
            if m == 60:
                h, m = h + 1, 0
            return min(h, 23), m

        ref_local = pytz.UTC.localize(ref_utc).astimezone(tz)
        for delta in (0, -1):
            shift_date = ref_local.date() + datetime.timedelta(days=delta)
            wd = str(shift_date.weekday())
            next_wd = str((shift_date.weekday() + 1) % 7)
            eve = [l for l in cal.attendance_ids if l.dayofweek == wd and l.hour_to >= 23.99]
            morn = [l for l in cal.attendance_ids if l.dayofweek == next_wd and l.hour_from < 12.0]
            if not eve or not morn:
                continue
            sh, sm = _hm(min(eve, key=lambda l: l.hour_from).hour_from)
            eh, em = _hm(max(morn, key=lambda l: l.hour_to).hour_to)
            start_local = tz.localize(datetime.datetime.combine(shift_date, datetime.time(sh, sm)))
            end_local = tz.localize(datetime.datetime.combine(
                shift_date + datetime.timedelta(days=1), datetime.time(eh, em)))
            start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
            end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
            if start_utc <= ref_utc <= end_utc:
                return start_utc, end_utc
        return None

    def _close_open_before(self, employee, cutoff_utc, hr_att_sudo):
        """Shift-aware close of any open records that started before ``cutoff_utc``
        (used instead of the 23:59 sweeper when night-per-day grouping applies)."""
        opens = hr_att_sudo.search([
            ('employee_id', '=', employee.id),
            ('check_out', '=', False),
            ('check_in', '<', cutoff_utc),
        ], order='check_in asc')
        for rec in opens:
            self._close_open_record_at_shift_end(rec, employee)

    def _close_open_record_at_shift_end(self, open_record, employee):
        """Close an open hr.attendance at its shift end (from schedule) or
        check-in + default_shift_hours if schedule cannot be used.

        The configurable ``auto_close_checkout_offset_hours`` is added to the
        shift end — 0 means strict shift-end checkout, positive values give
        the employee credit for brief overtime before the auto-close runs.

        Idempotent & safe:
        - Re-fetches the record from DB before writing to catch concurrent
          updates (Odoo native cron, another worker, manual edit).
        - No-op if the record is already closed, the employee is missing, or
          the check-in is corrupted.
        - Clamps check_out to strictly after check_in so Odoo's SQL constraint
          does not raise.
        """
        if not open_record or not employee:
            return False

        # Re-fetch fresh state to avoid clobbering a concurrent write by the
        # Odoo native cron or a parallel worker.
        open_record = open_record.exists()
        if not open_record:
            return False
        fresh = open_record.sudo().read(['check_in', 'check_out'])
        if not fresh:
            return False
        current_check_in = fresh[0]['check_in']
        current_check_out = fresh[0]['check_out']

        if current_check_out:
            # Already closed (by native cron, another worker, manual edit).
            return False
        if not current_check_in:
            _logger.warning(
                "Shift-aware auto-close: attendance %s has no check_in — skipping.",
                open_record.id)
            return False

        check_in_utc = current_check_in
        if isinstance(check_in_utc, str):
            check_in_utc = fields.Datetime.from_string(check_in_utc)
        if check_in_utc.tzinfo is not None:
            check_in_utc = check_in_utc.astimezone(pytz.UTC).replace(tzinfo=None)

        _shift_start, shift_end_utc = self._get_employee_shift_window(
            employee, check_in_utc)
        offset = datetime.timedelta(hours=self._get_auto_close_offset())
        fabricated_check_out = shift_end_utc + offset

        # ── Plan 2 / Phase 2: prefer a REAL device punch over a fabricated time.
        # Search out to the overtime grace so a genuine late/overtime check-out
        # punch (e.g. 08:00 for a shift ending 06:00) is used as the real
        # check-out instead of fabricating the shift end.
        grace = datetime.timedelta(hours=max(
            self._get_auto_close_offset(), self._get_overtime_grace_hours(), 1))
        real_punch = self._find_last_real_punch(
            employee, check_in_utc, shift_end_utc + grace)

        if real_punch and real_punch > check_in_utc:
            check_out_utc = real_punch
            close_type = 'auto_last_punch'
            reason = None
            note = None
        else:
            check_out_utc = fabricated_check_out
            close_type = 'auto_shift_end'
            reason = 'missing_check_out'
            note = _(
                "Auto-closed at shift end %s (no check-out punch found). "
                "Original check-in %s.") % (check_out_utc, check_in_utc)

        # Guard: must be strictly after check_in (Odoo SQL constraint).
        min_check_out = check_in_utc + datetime.timedelta(seconds=1)
        if check_out_utc < min_check_out:
            check_out_utc = min_check_out

        rec = open_record.sudo()
        rec.with_context(dotbd_sync=True).write({'check_out': check_out_utc})
        self._flag_attendance(rec, close_type, reason, note)
        _logger.warning(
            "Shift-aware auto-close: %s check-in %s -> check-out %s "
            "(type=%s, shift_end=%s, offset=%sh)",
            employee.name, check_in_utc, check_out_utc, close_type,
            shift_end_utc, offset)
        return True

    def _compute_expected_device_time(self):
        """Compute the naive datetime the device clock should show right now,
        based on the configured time_sync_method."""
        self.ensure_one()
        if self.time_sync_method == 'manual' and self.manual_datetime:
            return fields.Datetime.context_timestamp(
                self, self.manual_datetime).replace(tzinfo=None)
        device_tz = self._get_device_timezone()
        utc_now = pytz.utc.localize(fields.Datetime.now())
        local_now = utc_now.astimezone(pytz.timezone(device_tz))
        return local_now.replace(tzinfo=None)

    def _create_orphan_checkout_record(self, employee, checkout_time, hr_att_sudo):
        """Create a flagged attendance for a check-out punch with no check-in
        (Plan 2 / Scenario B). Returns the record, or False when HR review is
        off (caller keeps legacy behaviour)."""
        if not self._is_hr_review_enabled():
            return False
        if isinstance(checkout_time, str):
            checkout_dt = fields.Datetime.from_string(checkout_time)
        else:
            checkout_dt = checkout_time
        placeholder_in = self._guess_check_in_for_orphan_checkout(employee, checkout_dt)
        rec = hr_att_sudo.with_context(dotbd_sync=True).create({
            'employee_id': employee.id,
            'check_in': placeholder_in,
            'check_out': checkout_dt,
        })
        self._flag_attendance(
            rec, 'assumed_check_in', 'missing_check_in',
            _("Check-out %s had no check-in punch. Check-in guessed as %s — "
              "please confirm or correct.") % (checkout_dt, placeholder_in))
        _logger.warning(
            "Orphan check-out for %s: created flagged record (in=%s, out=%s)",
            employee.name, placeholder_in, checkout_dt)
        return rec

    def _definite_night_window(self, employee, check_in_utc):
        """Return the (start_utc, end_utc) naive-UTC window of a DEFINITE
        crossing-midnight shift (roster line or fixed working schedule) that
        ``check_in_utc`` belongs to, or None.

        This is the switch that makes auto-close night-shift-safe *automatically*
        — no global opt-in required — because it only ever returns a window when
        the employee genuinely has an overnight schedule for that punch. Flexible
        / no-schedule employees always yield None here, so the classic
        end-of-day behaviour is untouched for them."""
        win = self._get_definite_shift_window(employee, check_in_utc)
        if win and win[1].date() != win[0].date():
            return win
        return None

    def _employee_has_own_schedule(self, employee):
        """True if the employee has a PERSONALLY-assigned working schedule
        (not just the company default fallback). v19 keeps it on hr.version."""
        version = (getattr(employee, 'current_version_id', False)
                   or getattr(employee, 'version_id', False))
        if version and getattr(version, 'resource_calendar_id', False):
            return True
        if getattr(employee, 'resource_calendar_id', False):
            return True
        return False

    def _flag_attendance(self, record, close_type, reason, note=None):
        """Mark an attendance record as HR-reviewable (Plan 2).

        Stores close_type/reason, snapshots the original check-in/out for the
        audit trail, and posts a note on the employee's chatter. No-op on the
        review side when the feature is disabled (the close_type is still
        stamped so reports can tell real vs inferred times)."""
        if not record or not record.exists():
            return
        vals = {'dotbd_close_type': close_type}
        if self._is_hr_review_enabled() and reason:
            vals.update({
                'dotbd_flag_reason': reason,
                'dotbd_needs_review': True,
                'dotbd_review_state': 'pending',
                'dotbd_flag_note': note or '',
            })
            if not record.dotbd_original_check_in:
                vals['dotbd_original_check_in'] = record.check_in
            if not record.dotbd_original_check_out:
                vals['dotbd_original_check_out'] = record.check_out
        record.with_context(dotbd_sync=True).write(vals)
        if self._is_hr_review_enabled() and reason:
            try:
                record._dotbd_post_employee_note(note or _(
                    "Attendance flagged for HR review (%s).") % reason)
            except Exception as e:
                _logger.debug("Flag note skipped: %s", e)

    def _get_day_boundaries_utc(self, atten_time):
        """Convert punch time to local date and return (day_start_utc, day_end_utc, local_tz).
        day_start_utc and day_end_utc are naive datetimes for Odoo search domains."""
        # Parse the attendance time
        if isinstance(atten_time, str):
            atten_dt = fields.Datetime.from_string(atten_time)
        else:
            atten_dt = atten_time

        # Determine device timezone
        tz_str = self._get_device_timezone()
        try:
            local_tz = pytz.timezone(tz_str)
        except pytz.UnknownTimeZoneError:
            local_tz = pytz.UTC

        # Convert to local to find the calendar date
        if atten_dt.tzinfo is None:
            atten_dt_utc = pytz.UTC.localize(atten_dt)
        else:
            atten_dt_utc = atten_dt
        local_dt = atten_dt_utc.astimezone(local_tz)
        punch_date = local_dt.date()

        # Build start/end of local day in UTC (naive for Odoo)
        day_start_local = local_tz.localize(
            datetime.datetime.combine(punch_date, datetime.time.min))
        day_end_local = local_tz.localize(
            datetime.datetime.combine(punch_date, datetime.time(23, 59, 59)))
        day_start_utc = day_start_local.astimezone(pytz.UTC).replace(tzinfo=None)
        day_end_utc = day_end_local.astimezone(pytz.UTC).replace(tzinfo=None)

        return day_start_utc, day_end_utc, local_tz

    def _get_definite_shift_window(self, employee, check_in_utc):
        """Return (start_utc, end_utc) of a DEFINITE shift for ``check_in_utc`` —
        from the ROSTER (if enabled) or a fixed WORKING SCHEDULE. Returns None
        for flexible / no-schedule employees (so we never guess a night shift
        from the max-hours fallback). Naive UTC."""
        dt = check_in_utc
        if isinstance(dt, str):
            dt = fields.Datetime.from_string(dt)
        if dt.tzinfo is not None:
            dt = dt.astimezone(pytz.UTC).replace(tzinfo=None)
        # 1) roster / planning
        win = self._get_roster_window(employee, dt)
        if win:
            return win
        # 2) fixed working schedule (skip flexible / empty calendars)
        cal = self._get_employee_resource_calendar(employee)
        is_flexible = bool(cal and (
            getattr(cal, 'flexible_hours', False)
            or getattr(cal, 'flexible', False)
            or not cal.attendance_ids))
        if cal and not is_flexible:
            # night shift is stored as two lines (…–24:00 + 00:00–…); stitch them
            night = self._calendar_night_window(employee, dt, cal)
            if night:
                return night
            return self._get_employee_shift_window(employee, dt)
        return None

    def _get_device_password(self):
        """Get device password or return default value (0)"""
        self.ensure_one()
        if self.device_password:
            try:
                return int(self.device_password)
            except ValueError:
                return self.device_password
        return 0

    def _get_employee_resource_calendar(self, employee):
        """Return the employee's resource.calendar (handling Odoo 19 hr.version)."""
        try:
            if hasattr(employee, 'current_version_id') and employee.current_version_id:
                cal = employee.current_version_id.resource_calendar_id
                if cal:
                    return cal
        except Exception:
            pass
        if hasattr(employee, 'resource_calendar_id') and employee.resource_calendar_id:
            return employee.resource_calendar_id
        return employee.company_id.resource_calendar_id if employee.company_id else False

    def _get_roster_window(self, employee, check_in_utc):
        """Return (start_utc, end_utc) naive UTC of the rostered shift containing
        ``check_in_utc`` for ``employee``, or None. Checks our roster first, then
        Enterprise ``planning.slot`` if installed. No-op when roster disabled."""
        if not self._is_roster_enabled():
            return None
        if check_in_utc.tzinfo is not None:
            check_in_utc = check_in_utc.astimezone(pytz.UTC).replace(tzinfo=None)
        tz = self._roster_tz(employee)
        # 1) our roster
        if 'dotbd.roster.line' in self.env:
            win = self.env['dotbd.roster.line']._find_for_checkin(employee, check_in_utc, tz)
            if win:
                return win
        # 2) Enterprise Planning
        if 'planning.slot' in self.env:
            try:
                lo = check_in_utc - datetime.timedelta(hours=18)
                hi = check_in_utc + datetime.timedelta(hours=18)
                slot = self.env['planning.slot'].sudo().search([
                    ('employee_id', '=', employee.id),
                    ('start_datetime', '<=', check_in_utc),
                    ('end_datetime', '>=', check_in_utc),
                ], limit=1) or self.env['planning.slot'].sudo().search([
                    ('employee_id', '=', employee.id),
                    ('start_datetime', '>=', lo), ('start_datetime', '<=', hi),
                ], order='start_datetime', limit=1)
                if slot and slot.start_datetime and slot.end_datetime:
                    s = slot.start_datetime
                    e = slot.end_datetime
                    if s.tzinfo is not None:
                        s = s.astimezone(pytz.UTC).replace(tzinfo=None)
                    if e.tzinfo is not None:
                        e = e.astimezone(pytz.UTC).replace(tzinfo=None)
                    return s, e
            except Exception as ex:
                _logger.debug("planning.slot lookup skipped: %s", ex)
        return None

    @api.model
    def _is_download_running(self):
        """Return True if a cron download is currently in progress (and not stale)."""
        val = self.env['ir.config_parameter'].sudo().get_param(
            self._DOWNLOAD_FLAG_KEY, '')
        if not val:
            return False
        try:
            ts = datetime.datetime.fromisoformat(val)
            if (datetime.datetime.now() - ts).total_seconds() > 1800:
                # Stale flag — server likely restarted mid-download; clear it
                self.env['ir.config_parameter'].sudo().set_param(
                    self._DOWNLOAD_FLAG_KEY, '')
                return False
        except Exception:
            return False
        return True

    def _is_within_same_shift(self, employee, check_in_utc, candidate_punch_utc):
        """Return True if ``candidate_punch_utc`` belongs to the shift that
        started at ``check_in_utc``. The configurable auto-close offset is
        added past the shift end to accommodate punch-out variance and
        moderate overtime."""
        shift_start, shift_end = self._get_employee_shift_window(employee, check_in_utc)
        grace = datetime.timedelta(hours=self._get_auto_close_offset())
        if isinstance(candidate_punch_utc, str):
            candidate_punch_utc = fields.Datetime.from_string(candidate_punch_utc)
        if candidate_punch_utc.tzinfo is not None:
            candidate_punch_utc = candidate_punch_utc.astimezone(pytz.UTC).replace(tzinfo=None)
        return shift_start <= candidate_punch_utc <= (shift_end + grace)

    def _make_download_attachment(self, filename, json_bytes):
        """Create (or overwrite) an ir.attachment and return its download URL."""
        self.env['ir.attachment'].search([
            ('res_model', '=', 'biometric.device.details'),
            ('res_id', '=', self.id),
            ('name', '=', filename),
        ]).unlink()
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'datas': base64.b64encode(json_bytes),
            'type': 'binary',
            'res_model': 'biometric.device.details',
            'res_id': self.id,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'new',
        }

    def _maybe_flag_no_schedule(self, record, employee):
        """Soft-flag when an employee has no personally-assigned work schedule so
        HR adds one (Feature B). One open reminder per employee (deduped)."""
        if not record or not self._is_no_schedule_flag_enabled():
            return
        if self._employee_has_own_schedule(employee):
            return
        existing = self.env['hr.attendance'].sudo().search([
            ('employee_id', '=', employee.id),
            ('dotbd_flag_reason', '=', 'no_schedule'),
            ('dotbd_needs_review', '=', True),
        ], limit=1)
        if existing:
            return
        self._flag_attendance(
            record, record.dotbd_close_type or 'device', 'no_schedule',
            _("%s has no Working Schedule. Shift boundaries are being guessed — "
              "please assign a schedule.") % employee.name)

    def _maybe_flag_suspect_direction(self, record, employee, atten_time):
        """If enabled and the raw device punch says check-out while we recorded a
        check-in, soft-flag the record (Feature A). Hint only — no re-pairing."""
        if not record or not self._is_suspect_direction_enabled():
            return
        if self._raw_punch_type_at(employee, atten_time) == '1':
            self._flag_attendance(
                record, record.dotbd_close_type or 'device', 'suspect_direction',
                _("Recorded as check-in, but the device button said check-out — "
                  "possibly a forgotten check-in. Please verify."))

    def _perday_group_boundaries(self, employee, atten_time, hr_att_sudo):
        """Return (start_utc, end_utc) used by Per-Day modes to find the record a
        punch belongs to. When the employee has a genuine crossing-midnight shift
        (roster OR fixed working schedule) the punch is grouped by that shift
        window — so e.g. 9 PM–6 AM is ONE record spanning two calendar days.

        This night grouping is now AUTOMATIC (driven by the employee's real
        schedule) and no longer requires the global ``enable_night_per_day``
        switch: a non-overnight schedule simply yields no window below and falls
        through to the classic calendar-day grouping. Runs the appropriate
        stale-close first."""
        day_start_utc, day_end_utc, _local_tz = self._get_day_boundaries_utc(atten_time)
        atten_dt = atten_time
        if isinstance(atten_dt, str):
            atten_dt = fields.Datetime.from_string(atten_dt)
        if atten_dt.tzinfo is not None:
            atten_dt = atten_dt.astimezone(pytz.UTC).replace(tzinfo=None)
        grace = datetime.timedelta(hours=max(self._get_auto_close_offset(), 1))
        # (a) does this punch belong to an open night shift already in progress?
        open_rec = hr_att_sudo.search([
            ('employee_id', '=', employee.id), ('check_out', '=', False),
        ], order='check_in desc', limit=1)
        if open_rec and open_rec.check_in:
            ci = open_rec.check_in
            if isinstance(ci, str):
                ci = fields.Datetime.from_string(ci)
            win = self._definite_night_window(employee, ci)
            if win and (win[0] <= atten_dt <= win[1] + grace
                        or self._punch_is_overtime_checkout(
                            employee, win[0], win[1], atten_dt)):
                # Punch is inside the overnight shift or is a plausible overtime
                # check-out (not the start of a new shift) — group it with the
                # still-open record so it pairs as that shift's check-out.
                self._close_open_before(employee, win[0], hr_att_sudo)
                return win[0], win[1]
        # (b) does this punch START a night shift?
        win2 = self._definite_night_window(employee, atten_dt)
        if win2:
            self._close_open_before(employee, win2[0], hr_att_sudo)
            return win2[0], win2[1]
        self._auto_close_stale_per_day(
            employee, day_start_utc, hr_att_sudo, now_ref=atten_dt)
        return day_start_utc, day_end_utc

    def _process_auto_attendance(self, employee, atten_time, hr_attendance):
        """Process attendance in auto mode (ignores device punch type,
        auto-determines check-in/check-out).

        Shift-aware: if the last open record belongs to a shift that has
        already ended (based on employee's schedule or fallback window),
        close it at shift end and treat this punch as a new check-in —
        instead of blindly recording it as a cross-day check-out.
        """
        # Always use sudo() to bypass record rules — otherwise the search
        # may return empty and EVERY punch becomes a check-in.
        hr_att_sudo = hr_attendance.sudo()

        # Parse atten_time for comparisons
        if isinstance(atten_time, str):
            atten_dt = fields.Datetime.from_string(atten_time)
        else:
            atten_dt = atten_time

        # Auto-close any open records whose shift has already ended, so we
        # don't accidentally pair a fresh check-in to yesterday's forgotten
        # open record.
        self._auto_close_stale_shift(employee, atten_dt, hr_att_sudo)

        last_attendance = hr_att_sudo.search([
            ('employee_id', '=', employee.id)
        ], order='check_in desc', limit=1)

        if not last_attendance or last_attendance.check_out:
            new_rec = hr_att_sudo.create({
                'employee_id': employee.id,
                'check_in': atten_time
            })
            _logger.info(f"Auto mode: Check-in created for {employee.name} at {atten_time}")
            self._maybe_flag_suspect_direction(new_rec, employee, atten_time)
            self._maybe_flag_no_schedule(new_rec, employee)
            self._maybe_flag_off_schedule(new_rec, employee, atten_time)
            return new_rec

        # Open record still exists — it belongs to the same shift (otherwise
        # _auto_close_stale_shift would have closed it above).
        check_in_dt = fields.Datetime.from_string(last_attendance.check_in) \
            if isinstance(last_attendance.check_in, str) else last_attendance.check_in
        if atten_dt <= check_in_dt:
            _logger.warning(
                f"Auto mode: punch {atten_dt} is not after check-in "
                f"{check_in_dt} for {employee.name} — skipping")
            return False

        last_attendance.write({'check_out': atten_time})
        _logger.info(f"Auto mode: Check-out added for {employee.name} at {atten_time}")
        return last_attendance

    def _process_auto_per_day_attendance(self, employee, atten_time, hr_attendance):
        """Auto Per Day: first punch of the day = check-in,
        every subsequent punch updates check-out.
        Result: one hr.attendance per employee per day."""
        hr_att_sudo = hr_attendance.sudo()

        # Night-safe grouping: shift window (crosses midnight) or calendar day.
        win_start, win_end = self._perday_group_boundaries(employee, atten_time, hr_att_sudo)

        # Find the record this punch belongs to (within the grouping window)
        today_att = hr_att_sudo.search([
            ('employee_id', '=', employee.id),
            ('check_in', '>=', win_start),
            ('check_in', '<=', win_end),
        ], order='check_in asc', limit=1)

        if not today_att:
            # First punch of the day -> create check-in
            new_rec = hr_att_sudo.create({
                'employee_id': employee.id,
                'check_in': atten_time,
            })
            _logger.info(f"Auto Per Day: Check-in created for {employee.name} at {atten_time}")
            self._maybe_flag_suspect_direction(new_rec, employee, atten_time)
            self._maybe_flag_no_schedule(new_rec, employee)
            self._maybe_flag_off_schedule(new_rec, employee, atten_time)
            return new_rec
        else:
            # Subsequent punch -> update check-out (last punch wins)
            # Guard: check_out must be after check_in (Odoo constraint)
            if isinstance(atten_time, str):
                atten_dt = fields.Datetime.from_string(atten_time)
            else:
                atten_dt = atten_time
            check_in_dt = fields.Datetime.from_string(today_att.check_in) \
                if isinstance(today_att.check_in, str) else today_att.check_in
            if atten_dt <= check_in_dt:
                _logger.warning(
                    f"Auto Per Day: punch {atten_dt} is not after check-in "
                    f"{check_in_dt} for {employee.name} — skipping")
            else:
                today_att.write({'check_out': atten_time})
                _logger.info(f"Auto Per Day: Check-out updated for {employee.name} at {atten_time}")
                return today_att

    def _process_traditional_attendance(self, employee, atten_time, punch_type, hr_attendance):
        """Process attendance in traditional mode (uses device punch type).

        Shift-aware: respects the employee's work schedule (fixed or flexible)
        when deciding whether an old open record belongs to the same shift or
        is a stale leftover to auto-close.
        """
        # Always use sudo() to bypass record rules (multi-company, etc.)
        hr_att_sudo = hr_attendance.sudo()

        # Parse atten_time to datetime for comparisons
        if isinstance(atten_time, str):
            atten_dt = fields.Datetime.from_string(atten_time)
        else:
            atten_dt = atten_time

        # Auto-close any open attendance whose shift window has already ended.
        # Uses the employee's resource.calendar when available (night-shift safe).
        self._auto_close_stale_shift(employee, atten_dt, hr_att_sudo)

        if punch_type == 0:  # check-in from device
            # Only create a new check-in if there is no open record already
            open_record = hr_att_sudo.search([
                ('employee_id', '=', employee.id),
                ('check_out', '=', False),
            ], limit=1, order='check_in desc')
            if not open_record:
                new_rec = hr_att_sudo.create({
                    'employee_id': employee.id,
                    'check_in': atten_time
                })
                _logger.info(f"Traditional mode: Check-in created for {employee.name}")
                self._maybe_flag_no_schedule(new_rec, employee)
                self._maybe_flag_off_schedule(new_rec, employee, atten_time)
                return new_rec
        elif punch_type == 1:  # check-out from device
            # Always pick the most recent open record — avoids being stuck when
            # multiple open records exist due to missed previous check-outs.
            open_record = hr_att_sudo.search([
                ('employee_id', '=', employee.id),
                ('check_out', '=', False),
            ], limit=1, order='check_in desc')
            if open_record:
                # Guard: check_out must be after check_in (Odoo constraint)
                check_in_dt = fields.Datetime.from_string(open_record.check_in) \
                    if isinstance(open_record.check_in, str) else open_record.check_in
                if atten_dt <= check_in_dt:
                    _logger.warning(
                        f"Traditional mode: check-out {atten_dt} is not after "
                        f"check-in {check_in_dt} for {employee.name} — skipping")
                else:
                    open_record.write({'check_out': atten_time})
                    _logger.info(f"Traditional mode: Check-out added for {employee.name}")
                    return open_record
            else:
                # Scenario B: check-out punch with no open check-in. Create a
                # flagged record with a placeholder check-in for HR review
                # instead of dropping the punch (only when feature enabled).
                orphan = self._create_orphan_checkout_record(
                    employee, atten_time, hr_att_sudo)
                if orphan:
                    return orphan
                _logger.warning(
                    f"Traditional mode: check-out with no open check-in for "
                    f"{employee.name} — dropped (HR review disabled)")

    def _process_traditional_per_day_attendance(self, employee, atten_time, punch_type, hr_attendance):
        """Traditional Per Day: uses device punch type but only one check-in
        and one check-out per employee per day."""
        hr_att_sudo = hr_attendance.sudo()

        # Night-safe grouping: shift window (crosses midnight) or calendar day.
        win_start, win_end = self._perday_group_boundaries(employee, atten_time, hr_att_sudo)

        # Find the record this punch belongs to (within the grouping window)
        today_att = hr_att_sudo.search([
            ('employee_id', '=', employee.id),
            ('check_in', '>=', win_start),
            ('check_in', '<=', win_end),
        ], order='check_in asc', limit=1)

        if punch_type == 0:  # check-in from device
            if not today_att:
                new_rec = hr_att_sudo.create({
                    'employee_id': employee.id,
                    'check_in': atten_time,
                })
                _logger.info(f"Traditional Per Day: Check-in created for {employee.name}")
                self._maybe_flag_no_schedule(new_rec, employee)
                self._maybe_flag_off_schedule(new_rec, employee, atten_time)
                return new_rec
            else:
                _logger.info(
                    f"Traditional Per Day: Check-in already exists for {employee.name} today - skipping")
                return today_att
        elif punch_type == 1:  # check-out from device
            if today_att and not today_att.check_out:
                # Guard: check_out must be after check_in (Odoo constraint)
                if isinstance(atten_time, str):
                    atten_dt = fields.Datetime.from_string(atten_time)
                else:
                    atten_dt = atten_time
                check_in_dt = fields.Datetime.from_string(today_att.check_in) \
                    if isinstance(today_att.check_in, str) else today_att.check_in
                if atten_dt <= check_in_dt:
                    _logger.warning(
                        f"Traditional Per Day: check-out {atten_dt} is not after "
                        f"check-in {check_in_dt} for {employee.name} — skipping")
                else:
                    today_att.write({'check_out': atten_time})
                    _logger.info(f"Traditional Per Day: Check-out added for {employee.name}")
                    return today_att
            elif today_att and today_att.check_out:
                _logger.info(
                    f"Traditional Per Day: Check-out already recorded for {employee.name} today - skipping")
                return today_att
            else:
                # Scenario B: check-out with no check-in today. Create a flagged
                # record with a placeholder check-in for HR review instead of
                # silently dropping the punch (only when feature enabled).
                orphan = self._create_orphan_checkout_record(
                    employee, atten_time, hr_att_sudo)
                if orphan:
                    return orphan
                _logger.warning(
                    f"Traditional Per Day: No check-in today for {employee.name} - cannot add check-out")

    def _punch_begins_new_shift(self, employee, punch_utc, not_before_utc):
        """True when ``punch_utc`` sits at/near the START of a DEFINITE shift
        (roster line or fixed working schedule) that begins at or after
        ``not_before_utc`` — i.e. a genuinely new, later shift rather than
        overtime bleeding out of the previous one. Flexible / no-schedule
        employees (no definite window) always return False."""
        if isinstance(punch_utc, str):
            punch_utc = fields.Datetime.from_string(punch_utc)
        if punch_utc.tzinfo is not None:
            punch_utc = punch_utc.astimezone(pytz.UTC).replace(tzinfo=None)
        if self._is_roster_enabled():
            # Roster-driven staff: judge "new shift" from the ROSTER only, so a
            # company-default day calendar cannot make an overtime morning punch
            # look like the start of a day shift.
            win = self._get_roster_window(employee, punch_utc)
        else:
            win = self._get_definite_shift_window(employee, punch_utc)
        if not win:
            return False
        w_start, _w_end = win
        # Must be a genuinely later shift (starts at/after the prior shift end).
        if w_start < not_before_utc - datetime.timedelta(hours=1):
            return False
        # And the punch must actually be at/after (near) that new shift's start,
        # so a mid-afternoon overtime punch is not mistaken for the night shift.
        return punch_utc >= (w_start - datetime.timedelta(hours=3))

    def _punch_is_overtime_checkout(self, employee, shift_start_utc,
                                    shift_end_utc, punch_utc):
        """True when ``punch_utc`` should close the still-open shift as an
        OVERTIME check-out: it is after the scheduled shift end but within the
        overtime grace, and it does NOT begin a new definite shift. When True
        the caller leaves the record open so this punch pairs as its real
        check-out — instead of fabricating a check-out at the shift end and
        flagging it (the false auto-close this prevents)."""
        if isinstance(punch_utc, str):
            punch_utc = fields.Datetime.from_string(punch_utc)
        if punch_utc.tzinfo is not None:
            punch_utc = punch_utc.astimezone(pytz.UTC).replace(tzinfo=None)
        if punch_utc <= shift_end_utc or punch_utc <= shift_start_utc:
            return False
        grace = datetime.timedelta(hours=self._get_overtime_grace_hours())
        if punch_utc > shift_end_utc + grace:
            return False  # too far past the end to be plausible overtime
        return not self._punch_begins_new_shift(employee, punch_utc, shift_end_utc)

    def _roster_tz(self, employee):
        name = (getattr(employee, 'tz', False)
                or (employee.company_id.resource_calendar_id.tz
                    if employee.company_id and employee.company_id.resource_calendar_id else False)
                or (self and self._get_device_timezone())
                or 'UTC')
        try:
            return pytz.timezone(name)
        except Exception:
            return pytz.UTC

    def _set_download_flag(self, running):
        """Set or clear the cron-download in-progress flag.

        Uses a separate cursor committed immediately so the flag is visible
        to any concurrent HTTP request (e.g. button click status check).
        """
        db = self.env.cr.dbname
        uid = self.env.uid
        value = datetime.datetime.now().isoformat() if running else ''
        with odoo_registry(db).cursor() as cr:
            env2 = api.Environment(cr, uid, self.env.context)
            env2['ir.config_parameter'].set_param(self._DOWNLOAD_FLAG_KEY, value)
            cr.commit()

    @api.model
    def _sync_roster_calendars(self, employees):
        """Plan 1: build/refresh a PER-EMPLOYEE resource.calendar from the roster.
        Never touches shared/company calendars. Best-effort weekly snapshot: each
        weekday uses the most recent rostered shift for that weekday."""
        Cal = self.env['resource.calendar'].sudo()
        Line = self.env['dotbd.roster.line'].sudo()
        for emp in employees:
            lines = Line.search([('employee_id', '=', emp.id)], order='date desc', limit=60)
            if not lines:
                continue
            per_wd = {}
            for ln in lines:
                wd = ln.date.weekday()
                per_wd.setdefault(wd, ln)  # first seen = most recent (desc order)
            cal_name = 'Roster: %s' % (emp.name or emp.id)
            cal = Cal.search([('name', '=', cal_name)], limit=1)
            att_vals = []
            flex_days = []  # (weekday, total_hours) for flexible rostered days
            for wd, ln in sorted(per_wd.items()):
                # Flexible shift: no fixed clock line — record its target hours so
                # a flexible calendar can be built (where the version supports it).
                if getattr(ln, 'is_flexible', False) or (
                        ln.shift_template_id and ln.shift_template_id.is_flexible):
                    flex_days.append((wd, ln.flex_hours or (
                        ln.shift_template_id.flex_hours if ln.shift_template_id else 0.0)))
                    continue
                tpl = ln.shift_template_id
                shift_name = (tpl.name if tpl else False) or _('Roster')
                fh, th = ln.hour_from, ln.hour_to
                if ln.crosses_midnight:
                    # Night shift: stitch evening (…→24:00 on this weekday) plus
                    # the morning tail (00:00→end on the next weekday) so the
                    # Working Schedule shows the true span instead of splitting.
                    next_wd = (wd + 1) % 7
                    att_vals.append((0, 0, {
                        'name': shift_name, 'dayofweek': str(wd),
                        'hour_from': fh, 'hour_to': 24.0,
                        'day_period': 'afternoon',
                    }))
                    if th > 0.0:
                        att_vals.append((0, 0, {
                            'name': shift_name, 'dayofweek': str(next_wd),
                            'hour_from': 0.0, 'hour_to': th,
                            'day_period': 'morning',
                        }))
                else:
                    att_vals.append((0, 0, {
                        'name': shift_name, 'dayofweek': str(wd),
                        'hour_from': fh, 'hour_to': th,
                        'day_period': 'morning' if fh < 13.0 else 'afternoon',
                    }))
            vals = {'name': cal_name, 'tz': (emp.tz or 'UTC')}
            cal_fields = Cal._fields
            if att_vals:
                # At least one fixed shift → a normal (fixed) calendar. Flexible
                # days simply carry no clock line (they have no fixed time).
                vals['attendance_ids'] = [(5, 0, 0)] + att_vals
                if 'flexible_hours' in cal_fields:
                    vals['flexible_hours'] = False
            elif flex_days:
                # Purely flexible worker → a flexible calendar with the average
                # target hours/day, where the Odoo version supports it. On older
                # versions (no flexible_hours field) we leave the schedule alone.
                if 'flexible_hours' not in cal_fields:
                    continue
                avg = sum(h for _wd, h in flex_days) / max(1, len(flex_days))
                vals['flexible_hours'] = True
                vals['attendance_ids'] = [(5, 0, 0)]
                if 'hours_per_day' in cal_fields:
                    vals['hours_per_day'] = round(avg, 2)
                if 'full_time_required_hours' in cal_fields:
                    vals['full_time_required_hours'] = round(avg * len(flex_days), 2)
            else:
                # Nothing to sync.
                continue
            if cal:
                cal.write(vals)
            else:
                cal = Cal.create(dict(vals, company_id=emp.company_id.id))
            # assign to employee (per-employee, safe)
            try:
                emp.sudo().resource_calendar_id = cal.id
            except Exception as ex:
                _logger.debug("roster calendar assign skipped for %s: %s", emp.name, ex)

    def action_download_all(self):
        """Download all historical attendance from all devices via background cron."""
        return self.action_download_attendance_background(download_mode='all')

    def action_download_current_month(self):
        """Download this month's attendance from all devices via background cron."""
        return self.action_download_attendance_background(download_mode='current_month')

    def action_download_current_week(self):
        """Download this week's attendance from all devices via background cron."""
        return self.action_download_attendance_background(download_mode='weekly')

    def action_download_today(self):
        """Download today's attendance from all devices via background cron."""
        return self.action_download_attendance_background(download_mode='today')

    def action_view_device_logs(self):
        """View download/operation logs for this device"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Device Logs - {self.name}',
            'res_model': 'biometric.device.log',
            'view_mode': 'list,form',
            'domain': [('device_id', '=', self.id)],
            'context': {'default_device_id': self.id},
        }

    # ==================== PHASE 3: config-driven feature switches

    # (auto-close / roster / HR-review toggles — identical logic between vendors,

    # only differed in which module's ir.config_parameter namespace they read;

    # repointed to this module's, per CLAUDE.md rule #2).

    # =========================================================================

    def _get_auto_close_offset(self):
        """Configurable offset (hours) added to shift end when auto-closing."""
        val = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.auto_close_checkout_offset_hours', default='0')
        try:
            return int(val)
        except (TypeError, ValueError):
            return 0

    def _get_employee_shift_window(self, employee, check_in_utc):
        """Return (shift_start_utc, shift_end_utc) bounding the shift that began
        with ``check_in_utc`` for this employee.

        Logic:
        1. If employee has a fixed resource.calendar — use its attendance_ids
           for the check-in's local weekday; build shift end from hour_to of
           the latest-ending line (handles night shifts crossing midnight by
           also checking the next day's early-morning attendance lines).
        2. Otherwise (flexible calendar / no calendar) — fall back to a
           configurable max_shift_hours window.

        Returned datetimes are naive UTC (Odoo convention).
        """
        ICP = self.env['ir.config_parameter'].sudo()
        max_shift_hours = int(ICP.get_param(
            'dotbd_hr_zkteco_hikvision.max_shift_hours', default=16))
        default_shift_hours = int(ICP.get_param(
            'dotbd_hr_zkteco_hikvision.default_shift_hours', default=8))

        # Normalize check_in to naive UTC
        if isinstance(check_in_utc, str):
            check_in_utc = fields.Datetime.from_string(check_in_utc)
        if check_in_utc.tzinfo is not None:
            check_in_utc = check_in_utc.astimezone(pytz.UTC).replace(tzinfo=None)

        # ── Plan 3 Tier 0: rostered shift wins (and Enterprise Planning) ──────
        roster_window = self._get_roster_window(employee, check_in_utc)
        if roster_window:
            return roster_window

        calendar = self._get_employee_resource_calendar(employee)

        # ── Tier 2/3 fallback: flexible or missing calendar ──────────────────
        is_flexible = False
        if calendar:
            # Odoo 19 exposes `flexible_hours`; Odoo 17/18 has `flexible_*` variants
            is_flexible = bool(
                getattr(calendar, 'flexible_hours', False)
                or getattr(calendar, 'flexible', False)
                or not calendar.attendance_ids
            )

        if not calendar or is_flexible:
            shift_start = check_in_utc
            shift_end = check_in_utc + datetime.timedelta(hours=max_shift_hours)
            return shift_start, shift_end

        # ── Tier 1: fixed schedule — derive shift end from calendar lines ───
        cal_tz_name = calendar.tz or (employee.tz if employee else False) or 'UTC'
        try:
            local_tz = pytz.timezone(cal_tz_name)
        except pytz.UnknownTimeZoneError:
            local_tz = pytz.UTC

        check_in_local = pytz.UTC.localize(check_in_utc).astimezone(local_tz)
        check_in_weekday = str(check_in_local.weekday())  # '0'=Mon..'6'=Sun
        check_in_hour_float = check_in_local.hour + check_in_local.minute / 60.0

        # Current-day schedule lines that could contain this check-in
        today_lines = [
            s for s in calendar.attendance_ids
            if s.dayofweek == check_in_weekday
            and s.hour_from <= check_in_hour_float + 0.01
            and s.hour_to >= check_in_hour_float - 0.01
        ]

        shift_end_local = None

        if today_lines:
            # Pick the line containing the check-in, get its hour_to
            line = max(today_lines, key=lambda s: s.hour_to)
            end_h = int(line.hour_to)
            end_m = int(round((line.hour_to - end_h) * 60))
            if end_h >= 24:
                end_h -= 24
                shift_end_date = check_in_local.date() + datetime.timedelta(days=1)
            else:
                shift_end_date = check_in_local.date()
            shift_end_local = local_tz.localize(datetime.datetime.combine(
                shift_end_date, datetime.time(end_h, end_m)))
        else:
            # Check-in is after all of today's shifts — it's likely a night shift
            # that rolls into the next day. Look for next-day early lines.
            next_weekday = str((check_in_local.weekday() + 1) % 7)
            next_day_lines = [
                s for s in calendar.attendance_ids
                if s.dayofweek == next_weekday and s.hour_from < 12
            ]
            if next_day_lines:
                # Shift ends at the latest hour_to of morning lines on next day
                line = max(next_day_lines, key=lambda s: s.hour_to)
                end_h = int(line.hour_to)
                end_m = int(round((line.hour_to - end_h) * 60))
                shift_end_local = local_tz.localize(datetime.datetime.combine(
                    check_in_local.date() + datetime.timedelta(days=1),
                    datetime.time(end_h, end_m)))

        if not shift_end_local:
            # Calendar exists but no matching line — use default shift hours
            shift_end_utc = check_in_utc + datetime.timedelta(hours=default_shift_hours)
            return check_in_utc, shift_end_utc

        shift_end_utc = shift_end_local.astimezone(pytz.UTC).replace(tzinfo=None)
        # Sanity clamp: shift end cannot be before check-in
        if shift_end_utc <= check_in_utc:
            shift_end_utc = check_in_utc + datetime.timedelta(hours=default_shift_hours)

        return check_in_utc, shift_end_utc

    def _get_overtime_grace_hours(self):
        """Hours after a shift's scheduled end during which the FIRST punch is
        still treated as that shift's (overtime) check-out rather than the start
        of a new record. A punch that begins a new rostered/scheduled shift
        always starts fresh regardless of this value. Override via the
        ``dotbd_hr_zkteco_hikvision.auto_close_overtime_grace_hours``
        system parameter (default 6)."""
        val = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.auto_close_overtime_grace_hours', default='6')
        try:
            return max(int(val), 0)
        except (TypeError, ValueError):
            return 6

    def _guess_check_in_for_orphan_checkout(self, employee, checkout_utc):
        """Return a placeholder check-in (naive UTC) for a check-out punch with
        no matching check-in (Plan 2 / Scenario B).

        Priority: shift start from the employee's fixed schedule for that
        weekday, else check-out minus the configured default shift hours.
        Always strictly before ``checkout_utc``."""
        if isinstance(checkout_utc, str):
            checkout_utc = fields.Datetime.from_string(checkout_utc)
        if checkout_utc.tzinfo is not None:
            checkout_utc = checkout_utc.astimezone(pytz.UTC).replace(tzinfo=None)

        default_hours = int(self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.default_shift_hours', default=8)) or 8
        fallback = checkout_utc - datetime.timedelta(hours=default_hours)

        # Plan 3: prefer the rostered shift start when available.
        roster_window = self._get_roster_window(employee, checkout_utc)
        if roster_window and roster_window[0] < checkout_utc:
            return roster_window[0]

        calendar = self._get_employee_resource_calendar(employee)
        is_flexible = bool(calendar and (
            getattr(calendar, 'flexible_hours', False)
            or getattr(calendar, 'flexible', False)
            or not calendar.attendance_ids))
        if not calendar or is_flexible:
            return fallback

        cal_tz_name = calendar.tz or (employee.tz if employee else False) or 'UTC'
        try:
            local_tz = pytz.timezone(cal_tz_name)
        except pytz.UnknownTimeZoneError:
            local_tz = pytz.UTC

        checkout_local = pytz.UTC.localize(checkout_utc).astimezone(local_tz)
        weekday = str(checkout_local.weekday())
        day_lines = [s for s in calendar.attendance_ids if s.dayofweek == weekday]
        if not day_lines:
            return fallback

        start_hour_float = min(day_lines, key=lambda s: s.hour_from).hour_from
        start_h = int(start_hour_float)
        start_m = int(round((start_hour_float - start_h) * 60))
        start_local = local_tz.localize(datetime.datetime.combine(
            checkout_local.date(), datetime.time(start_h % 24, start_m)))
        start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
        if start_utc >= checkout_utc:
            return fallback
        return start_utc

    def _is_auto_close_enabled(self):
        """Master switch for the shift-aware auto-close feature."""
        val = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.enable_auto_close', default='False')
        return str(val) in ('True', 'true', '1', 'yes')

    def _is_hr_review_enabled(self):
        """Master switch for the HR review / flagging feature."""
        val = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.enable_hr_review', default='False')
        return str(val) in ('True', 'true', '1', 'yes')

    def _is_night_per_day_enabled(self):
        val = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.enable_night_per_day', default='False')
        return str(val) in ('True', 'true', '1', 'yes')

    def _is_no_schedule_flag_enabled(self):
        val = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.flag_no_schedule', default='False')
        return str(val) in ('True', 'true', '1', 'yes')

    def _is_off_schedule_flag_enabled(self):
        val = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.flag_off_schedule', default='False')
        return str(val) in ('True', 'true', '1', 'yes')

    def _is_roster_enabled(self):
        val = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.enable_roster', default='False')
        return str(val) in ('True', 'true', '1', 'yes')

    def _is_suspect_direction_enabled(self):
        val = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zkteco_hikvision.flag_suspect_direction', default='False')
        return str(val) in ('True', 'true', '1', 'yes')

    def _maybe_flag_off_schedule(self, record, employee, atten_time):
        """Soft-flag a check-in that lands well outside the rostered window."""
        if not record or not self._is_off_schedule_flag_enabled():
            return
        if not self._is_roster_enabled():
            return
        ci = atten_time
        if isinstance(ci, str):
            ci = fields.Datetime.from_string(ci)
        if ci.tzinfo is not None:
            ci = ci.astimezone(pytz.UTC).replace(tzinfo=None)
        window = self._get_roster_window(employee, ci)
        if not window:
            return  # no roster that day -> nothing to compare against
        start, end = window
        margin = datetime.timedelta(hours=int(self.env['ir.config_parameter'].sudo()
                                    .get_param('dotbd_hr_zkteco_hikvision.off_schedule_margin_hours',
                                               default=3) or 3))
        if ci < (start - margin) or ci > (end + margin):
            self._flag_attendance(
                record, record.dotbd_close_type or 'device', 'off_schedule',
                _("Check-in %s is outside the rostered shift %s–%s. Please verify.")
                % (ci, start, end))

    @api.model
    def cron_auto_close_stale_attendance(self):
        """Sweep open hr.attendance records whose shift window has ended but
        check_out is still missing, and close them at the shift end.

        Only records older than ``max_open_attendance_hours`` (default 18h) are
        considered — leaves ongoing shifts alone. Shift end is derived from the
        employee's resource.calendar when available (night-shift safe), else
        falls back to check_in + default_shift_hours.

        Safe to run hourly; idempotent — records already closed are skipped.
        """
        helper = self.env['biometric.device.details']
        if not helper._is_auto_close_enabled():
            _logger.info("Auto-Close Stale Attendance: master switch is OFF — skipping.")
            return

        ICP = self.env['ir.config_parameter'].sudo()
        max_open_hours = int(ICP.get_param(
            'dotbd_hr_zkteco_hikvision.max_open_attendance_hours', default=18))
        # Safety-net threshold: if Odoo native was supposed to handle a record
        # but didn't, we step in after this many hours. 0 = disabled (always defer).
        native_fallback_hours = int(ICP.get_param(
            'dotbd_hr_zkteco_hikvision.native_fallback_hours', default=36))

        now = fields.Datetime.now()
        cutoff = now - datetime.timedelta(hours=max_open_hours)
        stale = self.env['hr.attendance'].sudo().search([
            ('check_out', '=', False),
            ('check_in', '<', cutoff),
        ])
        if not stale:
            return

        closed = 0
        closed_as_safety_net = 0
        skipped_native = 0

        for rec in stale:
            # ── Coexistence with Odoo native `_cron_auto_check_out` ──────────
            # Odoo's built-in auto-checkout (res.company.auto_check_out) runs
            # on its own cron and explicitly handles employees with a
            # non-flexible resource.calendar. Two-tier handling:
            #
            #   1. Normal: skip these records, let Odoo handle them.
            #   2. Safety net: if the record is STILL open after
            #      ``native_fallback_hours`` past check-in, we assume native
            #      missed it (cron failure / manual edit / schedule flipped
            #      flexible→fixed mid-shift) and close it ourselves using the
            #      current work schedule.
            employee = rec.employee_id
            company = employee.company_id
            calendar = helper._get_employee_resource_calendar(employee)
            is_flexible = bool(
                calendar and (
                    getattr(calendar, 'flexible_hours', False)
                    or getattr(calendar, 'flexible', False)
                )
            )
            native_would_handle = bool(
                company and getattr(company, 'auto_check_out', False)
                and calendar and not is_flexible
            )

            if native_would_handle:
                check_in_dt = rec.check_in
                if isinstance(check_in_dt, str):
                    check_in_dt = fields.Datetime.from_string(check_in_dt)
                open_age_hours = (now - check_in_dt).total_seconds() / 3600.0
                if native_fallback_hours <= 0 or open_age_hours < native_fallback_hours:
                    # Still within native's reasonable window — let Odoo handle.
                    skipped_native += 1
                    continue
                # Fall-through: safety-net kicks in.
                try:
                    helper._close_open_record_at_shift_end(rec, employee)
                    closed_as_safety_net += 1
                    _logger.warning(
                        "Auto-Close SAFETY NET: attendance %s for %s was "
                        "open %.1fh (> %sh) and Odoo native didn't close it. "
                        "Closed via shift-aware fallback.",
                        rec.id, employee.name, open_age_hours, native_fallback_hours)
                except Exception as e:
                    _logger.warning(
                        "Auto-close SAFETY NET failed for attendance %s: %s",
                        rec.id, e)
                continue

            try:
                helper._close_open_record_at_shift_end(rec, employee)
                closed += 1
            except Exception as e:
                _logger.warning(
                    "Auto-close stale attendance failed for attendance %s: %s",
                    rec.id, e)

        if closed or skipped_native or closed_as_safety_net:
            _logger.info(
                "Auto-Close Stale Attendance: closed %s record(s) older than %sh; "
                "closed %s record(s) as safety-net (native missed); "
                "skipped %s record(s) currently handled by Odoo native.",
                closed, max_open_hours, closed_as_safety_net, skipped_native)

    # ==================== PHASE 3: single-implementation methods with a
    # small inline vendor branch (raw attendance model name, ADMS/Push-named
    # field pair, or cosmetic wording — see TODO.md for the ratio-based
    # classification that separated these from the true dispatch pairs below).
    # =========================================================================

    def _raw_attendance_model(self):
        """'zk.machine.attendance' or 'hikvision.machine.attendance',
        whichever matches this device's vendor. Shared by every merged
        method below that used to hard-code one vendor's raw-punch model."""
        self.ensure_one()
        return 'zk.machine.attendance' if self.vendor == 'zk' else 'hikvision.machine.attendance'

    def _find_last_real_punch(self, employee, after_utc, before_utc):
        """Return the latest RAW device punch time for ``employee`` strictly
        after ``after_utc`` and at/before ``before_utc`` (naive UTC), or None."""
        if isinstance(after_utc, str):
            after_utc = fields.Datetime.from_string(after_utc)
        if isinstance(before_utc, str):
            before_utc = fields.Datetime.from_string(before_utc)
        if after_utc.tzinfo is not None:
            after_utc = after_utc.astimezone(pytz.UTC).replace(tzinfo=None)
        if before_utc.tzinfo is not None:
            before_utc = before_utc.astimezone(pytz.UTC).replace(tzinfo=None)
        if before_utc <= after_utc:
            return None
        punch = self.env[self._raw_attendance_model()].sudo().search([
            ('employee_id', '=', employee.id),
            ('punching_time', '>', after_utc),
            ('punching_time', '<=', before_utc),
        ], order='punching_time desc', limit=1)
        return punch.punching_time if punch else None

    def _is_duplicate_punch(self, employee_id, punch_time, threshold_seconds):
        """Check if this punch is a duplicate within threshold time window"""
        if threshold_seconds <= 0:
            return False

        raw_attendance = self.env[self._raw_attendance_model()]
        # Odoo 19 requires naive (no tzinfo) datetimes in search domains
        naive_punch = punch_time.replace(tzinfo=None) if punch_time.tzinfo else punch_time
        time_from = naive_punch - datetime.timedelta(seconds=threshold_seconds)
        time_to = naive_punch + datetime.timedelta(seconds=threshold_seconds)

        duplicate = raw_attendance.search([
            ('employee_id', '=', employee_id),
            ('punching_time', '>=', time_from),
            ('punching_time', '<=', time_to),
        ], limit=1)

        return bool(duplicate)

    def _raw_punch_type_at(self, employee, atten_time):
        """Return the RAW device punch_type ('0'=in, '1'=out, ...) logged for
        ``employee`` at ``atten_time`` (matches the vendor's raw-attendance row
        stored before pairing), or None. Auto modes normally ignore this; it is
        used only as a soft-flag hint."""
        if isinstance(atten_time, str):
            atten_dt = fields.Datetime.from_string(atten_time)
        else:
            atten_dt = atten_time
        if atten_dt.tzinfo is not None:
            atten_dt = atten_dt.astimezone(pytz.UTC).replace(tzinfo=None)
        punch = self.env[self._raw_attendance_model()].sudo().search([
            ('employee_id', '=', employee.id),
            ('punching_time', '=', atten_dt),
        ], order='id desc', limit=1)
        return punch.punch_type if punch else None

    def action_view_attendance_records(self):
        """View all attendance records downloaded from this device"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Attendance Records - {self.name}',
            'res_model': self._raw_attendance_model(),
            'view_mode': 'list,form',
            'domain': [('device_id', '=', self.id)],
            'context': {'default_device_id': self.id},
        }

    def action_activate_device(self):
        """One-click approve: activate an auto-registered device so it starts
        accepting attendance pushes. Clears the auto-registered safety flag."""
        for rec in self:
            auto_reg_field = 'adms_auto_registered' if rec.vendor == 'zk' else 'push_auto_registered'
            push_label = 'ADMS' if rec.vendor == 'zk' else 'Push'
            rec.write({'active': True, auto_reg_field: False})
            rec.message_post(
                body=_("Device activated by %(user)s — %(push_label)s attendance pushes "
                       "are now accepted.") % {'user': self.env.user.name, 'push_label': push_label},
                message_type='notification')
        return True

    def action_check_server_ports(self):
        """Best-effort TCP reachability probe of the common ADMS/Push ports on
        the server's own public host. Helps the user pick a working Server Port
        for the device firmware. Runs from the Odoo server, so it reflects what
        the server itself can reach — a firewall in front may still block the
        device.
        """
        self.ensure_one()
        import socket as _socket

        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
        host = base_url
        for prefix in ('https://', 'http://'):
            if host.startswith(prefix):
                host = host[len(prefix):]
                break
        host = host.split('/')[0].split(':')[0]

        if not host:
            raise UserError(_('Could not determine the server host from '
                              'web.base.url. Set it in Settings → Technical → '
                              'System Parameters first.'))

        ports = [
            (80,   'HTTP (nginx/Apache proxy)'),
            (443,  'HTTPS (nginx/Apache proxy)'),
            (8069, 'Odoo HTTP (direct)'),
            (8081, 'Alternate HTTP (some proxies)'),
        ]
        rows = []
        for port, label in ports:
            state, color, icon = 'Closed / filtered', '#dc3545', 'fa-times-circle'
            try:
                sock = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
                sock.settimeout(3)
                result = sock.connect_ex((host, port))
                sock.close()
                if result == 0:
                    state, color, icon = 'Open', '#28a745', 'fa-check-circle'
            except Exception:
                state, color, icon = 'Error / unresolved', '#fd7e14', 'fa-exclamation-circle'
            rows.append(
                '<tr>'
                '<td style="padding:4px 10px;"><b>%s</b></td>'
                '<td style="padding:4px 10px;">%s</td>'
                '<td style="padding:4px 10px;color:%s;">'
                '<i class="fa %s"/> %s</td>'
                '</tr>' % (port, label, color, icon, state)
            )

        now_str = fields.Datetime.to_string(fields.Datetime.now())
        html = (
            '<div style="font-size:0.9em;">'
            '<div class="text-muted mb-1">Host probed: <code>%s</code> '
            '&nbsp;·&nbsp; checked %s UTC</div>'
            '<table class="table table-sm" style="width:auto;border-collapse:collapse;">'
            '<thead><tr>'
            '<th style="padding:4px 10px;">Port</th>'
            '<th style="padding:4px 10px;">Typical use</th>'
            '<th style="padding:4px 10px;">Status</th>'
            '</tr></thead><tbody>%s</tbody></table>'
            '<div class="text-muted mt-1" style="font-size:0.85em;">'
            'Probed from the Odoo server itself. "Open" means the server can reach '
            'that port locally — a device on another network may still be blocked '
            'by an external firewall. Use the lowest open proxy port (443 or 80) '
            'when available; <code>8069</code> only if Odoo is exposed directly.'
            '</div></div>'
        ) % (host, now_str, ''.join(rows))

        status_field = 'adms_port_status_html' if self.vendor == 'zk' else 'push_port_status_html'
        self[status_field] = Markup(html)
        return True

    def action_view_operation_logs(self):
        """View all operation logs (success/failed/warning) for this device."""
        self.ensure_one()
        mode_label = dict(self._fields['connection_mode'].selection).get(
            self.connection_mode, self.connection_mode)
        att_label = dict(self._fields['attendance_mode'].selection).get(
            self.attendance_mode, self.attendance_mode)
        push_label = 'ADMS' if self.vendor == 'zk' else 'Push'
        return {
            'type': 'ir.actions.act_window',
            'name': _('Operation Logs - %s') % self.name,
            'res_model': 'biometric.device.log',
            'view_mode': 'list,form',
            'domain': [('device_id', '=', self.id)],
            'context': {
                'default_device_id': self.id,
                'search_default_group_status': 1,
            },
            'help': Markup(f'''
                <div class="o_view_nocontent_smiling_face">
                    <h3>No Operation Logs Yet</h3>
                    <p>Logs appear here after the first attendance download or {push_label} heartbeat.</p>
                    <p><b>Device:</b> {self.name}<br/>
                       <b>Serial:</b> {self.device_serial or 'N/A'}<br/>
                       <b>IP:</b> {self.device_ip or 'N/A'}<br/>
                       <b>Mode:</b> {mode_label}<br/>
                       <b>Attendance:</b> {att_label}</p>
                </div>
            '''),
        }

    def action_download_attendance_background(self, download_mode='smart'):
        """Trigger attendance download via the scheduled cron (non-blocking UI).

        All download buttons (smart, today, current_month, all) funnel through
        here so they all run in the background across every active device.

        If a download is already running, shows a warning instead of queuing
        another job, so users are not confused when the UI returns quickly but
        the background process is still processing large datasets.
        """
        if self._is_download_running():
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Download In Progress'),
                    'message': _(
                        'Your attendance data is currently being downloaded and processed '
                        'in the background. Please wait for it to complete before '
                        'starting a new download.'
                    ),
                    'type': 'warning',
                    'sticky': True,
                },
            }

        cron_code = (
            'model.search([]).action_download_attendance(download_mode="%s")'
            % download_mode
        )
        existing_cron = self.env.ref(
            'dotbd_hr_zkteco_hikvision.ir_cron_biometric_download',
            raise_if_not_found=False)
        if existing_cron:
            existing_cron.sudo().write({
                'nextcall': fields.Datetime.now(),
                'code': cron_code,
                'active': True,
            })
        else:
            self.env['ir.cron'].sudo().create({
                'name': _('Biometric Attendance – One-shot Download'),
                'model_id': self.env['ir.model'].search(
                    [('model', '=', self._name)], limit=1).id,
                'state': 'code',
                'code': cron_code,
                'interval_number': 1,
                'interval_type': 'minutes',
                'nextcall': fields.Datetime.now(),
                'active': True,
            })

        mode_label = {
            'smart': 'smart (auto)',
            'today': "today's",
            'weekly': "this week's",
            'current_month': "this month's",
            'all': 'all historical',
        }.get(download_mode, download_mode)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Downloading in Background'),
                'message': _(
                    'Downloading %s attendance records from all devices. '
                    'It will run via the scheduled job. '
                    'Depending on device data volume and server/database speed, '
                    'this may take a few minutes.'
                ) % mode_label,
                'sticky': True,
                'type': 'info',
            },
        }

    def action_download_with_progress(self):
        """
        ═══════════════════════════════════════════════════════
        Open download wizard with mode selection and result summary.
        Shows download statistics after completion.
        Works for Direct/Hybrid mode only (ADMS/Push is push-based).
        ═══════════════════════════════════════════════════════
        """
        self.ensure_one()
        if self.connection_mode in ('adms', 'push'):
            push_label = 'ADMS' if self.vendor == 'zk' else 'Push'
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('%s Mode') % push_label,
                    'message': _(
                        '%s mode devices push data automatically. '
                        'No manual download needed. Check "Operation Logs" to see recent syncs.'
                    ) % push_label,
                    'type': 'info',
                    'sticky': False,
                },
            }
        return {
            'type': 'ir.actions.act_window',
            'name': _('Download Attendance - %s') % self.name,
            'res_model': 'attendance.download.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_device_id': self.id},
        }

    @api.model
    def cron_download(self):
        """Cron method for downloading attendance from all devices, both
        vendors. Each device uses its own ``cron_download_mode`` setting so
        admins can tune the load per device independently.

        Multi-database safety: when the same physical device IP is configured
        in more than one database, multiple cron instances could attempt a
        simultaneous connection to the device (TCP for ZKTeco, HTTP/ISAPI for
        Hikvision), causing conflicts and duplicate records. A PostgreSQL
        session-level advisory lock keyed on the device IP prevents this —
        only one database wins the lock and downloads; others skip silently.
        The lock is released automatically when this database's session ends.
        """
        import zlib as _zlib
        machines = self.env['biometric.device.details'].search([
            ('connection_mode', 'in', ['direct', 'hybrid']),
        ])
        if not machines:
            return
        self._set_download_flag(True)
        try:
            for machine in machines:
                if not machine.device_ip:
                    continue
                # Compute a stable cross-process lock key from the device IP.
                # zlib.crc32 is stable across processes (unlike Python's hash()).
                lock_key = _zlib.crc32(
                    f'biometric_device_{machine.device_ip}_{machine.port_number}'.encode()
                ) & 0x7FFFFFFF
                self.env.cr.execute(
                    "SELECT pg_try_advisory_lock(%s)", (lock_key,))
                got_lock = self.env.cr.fetchone()[0]
                if not got_lock:
                    _logger.info(
                        "Cron download: skipping device '%s' (%s) — another database "
                        "is already downloading from this device.",
                        machine.name, machine.device_ip)
                    continue
                try:
                    mode = machine.cron_download_mode or 'all'
                    machine.action_download_attendance(download_mode=mode)
                except Exception as e:
                    _logger.error(
                        "Cron download failed for device %s: %s", machine.name, e)
                finally:
                    self.env.cr.execute(
                        "SELECT pg_advisory_unlock(%s)", (lock_key,))
        finally:
            self._set_download_flag(False)

    @api.model
    def cron_refresh_device_info(self):
        """Cron method for refreshing device information, both vendors.

        ZKTeco refreshes over its own dedicated pyzk info call; Hikvision
        reuses action_test_connection since ISAPI's deviceInfo probe already
        doubles as its connectivity test — the two vendors never shared this
        method's body, only its name, in the source modules.
        """
        devices = self.search([('connection_mode', 'in', ['direct', 'hybrid', 'push'])])
        for device in devices:
            try:
                if device.vendor == 'zk':
                    device.action_refresh_device_info()
                else:
                    if device.connection_mode == 'push':
                        continue
                    device.action_test_connection()
            except Exception as e:
                _logger.error(f"Failed to refresh device info for {device.name}: {str(e)}")

    def _process_attendance_from_list(self, attendance, users, download_mode='smart'):
        """Process attendance from pre-fetched list (used by download wizard).
        Returns dict with statistics for display in wizard."""
        self.ensure_one()
        info = self
        raw_model_name = self._raw_attendance_model()

        # Reuse existing download logic but return stats
        start_time = __import__('time').time()
        device_log = self.env['biometric.device.log']
        raw_attendance = self.env[raw_model_name]
        hr_attendance = self.env['hr.attendance']
        attendance_mode = info.attendance_mode or 'traditional'
        duplicate_threshold = info.duplicate_threshold or 5

        # Get timezone for conversion
        device_tz_str = info._get_device_timezone()
        try:
            local_tz = pytz.timezone(device_tz_str)
        except pytz.UnknownTimeZoneError:
            local_tz = pytz.UTC

        # Filter by download mode
        since_dt = None
        _now_utc = datetime.datetime.utcnow()
        if download_mode == 'today':
            since_dt = _now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
        elif download_mode == 'weekly':
            _days_since_monday = _now_utc.weekday()
            since_dt = (_now_utc - datetime.timedelta(days=_days_since_monday)).replace(
                hour=0, minute=0, second=0, microsecond=0)
        elif download_mode == 'current_month':
            since_dt = _now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        elif download_mode == 'smart':
            _has_records = raw_attendance.sudo().search_count(
                [('device_id', '=', info.id)], limit=1)
            if _has_records:
                since_dt = _now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        if since_dt and attendance:
            _since_local = pytz.utc.localize(since_dt).astimezone(local_tz).replace(tzinfo=None)
            attendance = [a for a in attendance if a.timestamp >= _since_local]

        if not attendance:
            return {'records_found': 0, 'records_new': 0, 'records_duplicate': 0, 'records_failed': 0}

        # Build lookup maps
        user_map = {u.user_id: u for u in users} if users else {}
        _emp_recs = self.env['hr.employee'].sudo().search([
            ('device_id_num', '!=', False),
            ('company_id', '=', info.company_id.id)
        ])
        emp_map = {emp.device_id_num: emp for emp in _emp_recs}

        # Track statistics
        records_new = 0
        records_duplicate = 0
        records_failed = 0

        # Process each attendance record
        for each in attendance:
            try:
                with self.env.cr.savepoint():
                    atten_time = each.timestamp

                    # Timezone conversion
                    try:
                        local_dt = local_tz.localize(atten_time, is_dst=None)
                        utc_dt = local_dt.astimezone(pytz.utc)
                    except pytz.exceptions.NonExistentTimeError:
                        local_dt = local_tz.localize(atten_time, is_dst=False)
                        utc_dt = local_dt.astimezone(pytz.utc)
                    except pytz.exceptions.AmbiguousTimeError:
                        local_dt = local_tz.localize(atten_time, is_dst=True)
                        utc_dt = local_dt.astimezone(pytz.utc)

                    atten_time_str = fields.Datetime.to_string(utc_dt)

                    uid_match = user_map.get(each.user_id)
                    if not uid_match:
                        records_failed += 1
                        continue

                    get_user_id = emp_map.get(each.user_id)
                    if not get_user_id:
                        records_failed += 1
                        continue

                    # Check duplicates
                    existing = raw_attendance.search([
                        ('device_id_num', '=', each.user_id),
                        ('punching_time', '=', atten_time_str),
                    ], limit=1)
                    if existing:
                        records_duplicate += 1
                        continue

                    # Create raw attendance
                    raw_attendance.create({
                        'employee_id': get_user_id.id,
                        'device_id': info.id,
                        'device_id_num': each.user_id,
                        'attendance_type': self.env[raw_model_name]._sanitize_attendance_type(each.status),
                        'punch_type': self.env[raw_model_name]._sanitize_punch_type(each.punch),
                        'punching_time': atten_time_str,
                        'address_id': info.address_id.id if info.address_id else False,
                    })

                    # Process hr.attendance based on mode
                    try:
                        with self.env.cr.savepoint():
                            if attendance_mode == 'auto':
                                info._process_auto_attendance(get_user_id, atten_time_str, hr_attendance)
                            elif attendance_mode == 'auto_per_day':
                                info._process_auto_per_day_attendance(get_user_id, atten_time_str, hr_attendance)
                            elif attendance_mode == 'traditional_per_day':
                                info._process_traditional_per_day_attendance(get_user_id, atten_time_str, each.punch, hr_attendance)
                            else:
                                info._process_traditional_attendance(get_user_id, atten_time_str, each.punch, hr_attendance)
                    except Exception as hr_err:
                        _logger.warning("Wizard: HR Processing failed, but Raw Punch stored: %s", hr_err)

                    records_new += 1

            except Exception as rec_error:
                records_failed += 1
                _logger.error(f"Error processing record: {str(rec_error)}")

        # Create log entry
        elapsed = __import__('time').time() - start_time
        device_log.create({
            'device_id': info.id,
            'log_type': 'download',
            'status': 'success' if records_failed == 0 else 'warning',
            'records_found': len(attendance),
            'records_new': records_new,
            'records_duplicate': records_duplicate,
            'records_failed': records_failed,
            'duration': elapsed,
            'details': f"Wizard download. Mode: {download_mode}",
        })
        info.last_download_time = fields.Datetime.now()

        return {
            'records_found': len(attendance),
            'records_new': records_new,
            'records_duplicate': records_duplicate,
            'records_failed': records_failed,
        }

    def _suggest_timezone_if_mismatch(self, fresh_punches_utc):
        """Called after ADMS/Push processing with a list of (device_naive_dt,
        server_utc_naive_dt) tuples for punches that arrived within 10 minutes
        of now.

        Computes the device's apparent firmware timezone offset, compares with
        the configured timezone, and posts a chatter message if they differ.
        """
        self.ensure_one()
        if not fresh_punches_utc:
            return

        # Cooldown: don't spam chatter — post at most once per 6 hours
        last_posted = self.env['mail.message'].search([
            ('res_id', '=', self.id),
            ('model', '=', self._name),
            ('body', 'ilike', 'Device Firmware Timezone Mismatch'),
        ], order='date desc', limit=1)
        if last_posted:
            age_hours = (fields.Datetime.now() - last_posted.date).total_seconds() / 3600
            if age_hours < 6:
                return

        # Compute apparent offset for each fresh punch
        offsets = []
        for device_dt, server_utc_dt in fresh_punches_utc:
            diff_seconds = (device_dt - server_utc_dt).total_seconds()
            # Round to nearest 15 minutes — both vendors' offsets are always :00 or :30 or :45
            offset_hours = round(diff_seconds / 900) * 0.25
            if -14 <= offset_hours <= 14:
                offsets.append(offset_hours)

        if not offsets:
            return

        # Use median offset to avoid outliers
        offsets.sort()
        detected_offset = offsets[len(offsets) // 2]

        # Find timezone name for detected offset
        detected_tz = self._TZ_OFFSET_MAP.get(detected_offset)
        if not detected_tz:
            closest = min(self._TZ_OFFSET_MAP.keys(), key=lambda k: abs(k - detected_offset))
            if abs(closest - detected_offset) <= 0.5:
                detected_tz = self._TZ_OFFSET_MAP[closest]
            else:
                detected_tz = f'UTC{detected_offset:+.1f}'

        # Get configured timezone offset (ignoring device_firmware_tz — raw config only)
        configured_tz_str = self.custom_timezone or 'UTC'
        if self.time_sync_method == 'server':
            configured_tz_str = 'UTC'
        try:
            configured_offset = pytz.timezone(configured_tz_str).utcoffset(
                fields.Datetime.now()).total_seconds() / 3600
        except Exception:
            configured_offset = None

        # Always update the "last seen" fields regardless of mismatch
        device_naive_dt, server_utc_dt = fresh_punches_utc[-1]
        seen_time_field = 'adms_device_seen_time' if self.vendor == 'zk' else 'push_device_seen_time'
        seen_tz_field = 'adms_device_seen_tz' if self.vendor == 'zk' else 'push_device_seen_tz'
        try:
            with self.env.cr.savepoint():
                self.write({
                    seen_time_field: fields.Datetime.to_string(device_naive_dt),
                    seen_tz_field: detected_tz,
                })
        except Exception as e:
            _logger.warning("Device %s: could not update seen time: %s", self.name, e)

        # No mismatch — device clock is in the configured timezone
        if configured_offset is None or abs(detected_offset - configured_offset) < 1.0:
            if self.device_firmware_tz:
                try:
                    with self.env.cr.savepoint():
                        self.write({'device_firmware_tz': False})
                    self.message_post(
                        body=Markup(
                            f"✅ <b>Device Firmware TZ override cleared</b><br/>"
                            f"Device timestamps now match configured timezone "
                            f"<b>{configured_tz_str}</b> (UTC{configured_offset:+g}). "
                            f"Odoo will use <b>{configured_tz_str}</b> for ATTLOG conversion."
                        ),
                        message_type='notification', subtype_xmlid='mail.mt_note')
                except Exception:
                    pass
            return

        # ── Mismatch detected ──────────────────────────────────────────────────
        sign = '+' if detected_offset >= 0 else ''
        is_newly_detected = not self.device_firmware_tz or self.device_firmware_tz != detected_tz

        try:
            with self.env.cr.savepoint():
                self.write({'device_firmware_tz': detected_tz})
        except Exception as e:
            _logger.warning("Device %s: could not save device_firmware_tz: %s", self.name, e)

        if not is_newly_detected:
            return

        msg = (
            f"⚠️ <b>Device Firmware Timezone Mismatch Auto-Detected &amp; Fixed</b><br/>"
            f"Device firmware timezone: <b>UTC{sign}{detected_offset:g}</b> ({detected_tz})<br/>"
            f"Odoo configured timezone: <b>{configured_tz_str}</b> (UTC{configured_offset:+g})<br/>"
            f"Difference: <b>{detected_offset - configured_offset:+g} hour(s)</b><br/><br/>"
            f"<b>✅ Auto-correction applied:</b><ul>"
            f"<li>Odoo will convert ATTLOG timestamps using <b>{detected_tz}</b> → UTC</li>"
            f"<li>Attendance records stored in Odoo will be correct in <b>{configured_tz_str}</b></li>"
            f"</ul>"
        )
        try:
            self.message_post(body=Markup(msg), message_type='notification',
                              subtype_xmlid='mail.mt_note')
            _logger.info(
                "Device %s: firmware TZ mismatch — detected UTC%s%g (%s), "
                "configured %s (UTC%+g). device_firmware_tz saved.",
                self.name, sign, detected_offset, detected_tz,
                configured_tz_str, configured_offset)
        except Exception as e:
            _logger.warning("Device %s: could not post timezone chatter: %s", self.name, e)

    # ==================== PHASE 3: true vendor dispatch pairs

    # (genuinely different transport code — pyzk/TCP vs ISAPI/HTTP — not

    # mergeable into one implementation; same pattern as _compute_device_status).

    # =========================================================================

    def action_download_attendance(self, *args, **kwargs):
        self.ensure_one()
        if self.vendor == 'zk':
            return self._zk_action_download_attendance(*args, **kwargs)
        return self._hik_action_download_attendance(*args, **kwargs)

    def _zk_action_download_attendance(self, download_mode='smart'):
        """Download attendance records from the device with per-device logging.

        download_mode:
            'smart'         — First install (no records) → all; subsequent → current month
            'all'           — Full historical download, no date filter
            'current_month' — Records from 1st of current month only
            'today'         — Records from today only

        Note: only applies to pyzk (direct/hybrid). ADMS push protocol is
        unaffected — devices push records on their own schedule.
        """
        _logger.info("++++++++++++Download Attendance Executed [mode=%s]++++++++++++++++++++++", download_mode)
        zk_attendance = self.env['zk.machine.attendance']
        hr_attendance = self.env['hr.attendance']
        device_log = self.env['biometric.device.log'].sudo()

        for info in self:
            start_time = _time.time()
            records_found = 0
            records_new = 0
            records_duplicate = 0
            records_failed = 0
            employees_not_found = 0
            log_details = []

            machine_ip = info.device_ip
            zk_port = info.port_number
            device_password = info._get_device_password()
            attendance_mode = info.attendance_mode or 'traditional'
            duplicate_threshold = info.duplicate_threshold or 5
            
            try:
                zk = ZK(machine_ip, port=zk_port, timeout=15,
                        password=device_password,
                        force_udp=False, ommit_ping=True)
            except NameError:
                device_log.create({
                    'device_id': info.id,
                    'log_type': 'download',
                    'status': 'failed',
                    'error_message': 'pyzk module not found. Install with: pip3 install pyzk',
                })
                raise UserError(
                    _("Pyzk module not Found. Please install it with 'pip3 install pyzk'."))

            conn = info.device_connect(zk)
            if not conn:
                device_log.create({
                    'device_id': info.id,
                    'log_type': 'download',
                    'status': 'failed',
                    'duration': _time.time() - start_time,
                    'error_message': f'Unable to connect to device {info.name} ({machine_ip}:{zk_port})',
                    'details': 'Connection refused. Check: IP address, port, network, device power.',
                })
                if len(self) == 1:
                    raise UserError(_('Unable to connect, please check parameters'))
                else:
                    continue

            try:
                conn.disable_device()

                # Resolve device timezone for timestamp conversion (do NOT change device clock during download)
                device_tz_str = info._get_device_timezone()
                try:
                    with self.env.cr.savepoint():
                        info.write({'effective_timezone': device_tz_str})
                except Exception as _tz_err:
                    _logger.warning("Device %s: could not persist effective_timezone: %s", info.name, _tz_err)
                try:
                    local_tz = pytz.timezone(device_tz_str)
                except pytz.UnknownTimeZoneError:
                    local_tz = pytz.UTC

                # ── Determine download cutoff (UTC naive) ────────────────────
                since_dt = None  # None = no filter (download all)
                _now_utc = datetime.datetime.utcnow()
                if download_mode == 'today':
                    since_dt = _now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
                elif download_mode == 'weekly':
                    _days_since_monday = _now_utc.weekday()  # Monday=0, Sunday=6
                    since_dt = (_now_utc - datetime.timedelta(days=_days_since_monday)).replace(
                        hour=0, minute=0, second=0, microsecond=0)
                elif download_mode == 'current_month':
                    since_dt = _now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                elif download_mode == 'smart':
                    _has_records = self.env['zk.machine.attendance'].sudo().search_count(
                        [('device_id', '=', info.id)], limit=1)
                    if _has_records:
                        since_dt = _now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                    else:
                        _logger.info("Device %s: first install detected — downloading all records", info.name)
                # 'all' → since_dt stays None

                user = conn.get_users()
                attendance = self._safe_get_attendance(conn)

                # ── Filter attendance list by since_dt ───────────────────────
                if since_dt and attendance:
                    _since_local = pytz.utc.localize(since_dt).astimezone(local_tz).replace(tzinfo=None)
                    _before = len(attendance)
                    attendance = [a for a in attendance if a.timestamp >= _since_local]
                    _logger.info(
                        "Device %s: date filter [%s] reduced %d → %d records (since %s UTC / %s local)",
                        info.name, download_mode, _before, len(attendance), since_dt, _since_local
                    )

                # Sort by user_id so all transactions acquire per-employee advisory locks
                # in the same order, eliminating deadlock cycles across concurrent device downloads.
                if attendance:
                    attendance = sorted(attendance, key=lambda a: a.user_id)

                if not attendance:
                    device_log.create({
                        'device_id': info.id,
                        'log_type': 'download',
                        'status': 'warning',
                        'records_found': 0,
                        'records_new': 0,
                        'duration': _time.time() - start_time,
                        'details': 'Connected successfully but no attendance records found on device.',
                    })
                    conn.disconnect()
                    info.last_download_time = fields.Datetime.now()
                    return True

                records_found = len(attendance)
                # Build user lookup dict for faster matching
                user_map = {u.user_id: u for u in user} if user else {}

                # Pre-load employee map (one query)
                _emp_recs = self.env['hr.employee'].sudo().search([
                    ('device_id_num', '!=', False),
                    ('company_id', '=', info.company_id.id)
                ])
                emp_map = {emp.device_id_num: emp for emp in _emp_recs}

                # Pre-load existing punches for this device (one query)
                # Scope to since_dt window so the in-memory set stays small
                _existing_domain = [('device_id', '=', info.id)]
                if since_dt:
                    _existing_domain.append(
                        ('punching_time', '>=', fields.Datetime.to_string(since_dt)))
                _existing_raw = self.env['zk.machine.attendance'].sudo().search_read(
                    _existing_domain,
                    ['device_id_num', 'punching_time']
                )
                _punch_exact = {(r['device_id_num'], r['punching_time'].replace(tzinfo=None) if hasattr(r['punching_time'], 'tzinfo') and r['punching_time'].tzinfo else r['punching_time']) for r in _existing_raw}
                _punch_windows = defaultdict(list)
                for r in _existing_raw:
                    pt = r['punching_time'].replace(tzinfo=None) if hasattr(r['punching_time'], 'tzinfo') and r['punching_time'].tzinfo else r['punching_time']
                    _punch_windows[r['device_id_num']].append(pt)
                for uid in _punch_windows:
                    _punch_windows[uid].sort()

                _invalid_year_ids = set()   # track IDs with bad timestamps (batched log)
                _unrecognized_ids = set()   # track unrecognized user IDs (batched log)
                # (device_id, name on device, name in Odoo) for IDs this
                # device claims belong to somebody other than the employee
                # holding that device_id_num — a cross-vendor ID collision.
                _conflicting_ids = set()
                # Per-device mapping wins over device_id_num — see
                # _employee_for_device_user. Pre-loaded so the loop stays a
                # dict lookup.
                _mapped = {
                    m.device_user_id: m.employee_id
                    for m in self.env['biometric.device.enrollment'].sudo()
                    .search([('device_id', '=', info.id)])
                }

                for each in attendance:
                    try:
                        with self.env.cr.savepoint():
                            atten_time = each.timestamp

                            # ── Sanity check: reject timestamps from before 2010 ──
                            # ZKTeco devices with a dead RTC battery reset to Jan 1,
                            # 2000.  Importing those records pollutes the DB and
                            # confuses attendance sheets.  Skip and batch-log them.
                            if atten_time.year < 2010:
                                _invalid_year_ids.add(each.user_id)
                                employees_not_found += 1
                                continue

                            local_dt = local_tz.localize(atten_time, is_dst=None)
                            utc_dt = local_dt.astimezone(pytz.utc)
                            atten_time_dt = utc_dt
                            atten_time_str = fields.Datetime.to_string(utc_dt)

                            uid_match = user_map.get(each.user_id)
                            if not uid_match:
                                employees_not_found += 1
                                _unrecognized_ids.add(each.user_id)
                                continue

                            # This device's own mapping is authoritative.
                            get_user_id = _mapped.get(each.user_id)
                            if not get_user_id:
                                # Use pre-loaded employee map instead of per-record search
                                get_user_id = emp_map.get(each.user_id)
                                # Fallback: search across all companies if not found
                                if not get_user_id:
                                    get_user_id = self.env['hr.employee'].sudo().search([
                                        ('device_id_num', '=', each.user_id),
                                    ], limit=1)
                                    if get_user_id:
                                        emp_map[each.user_id] = get_user_id

                            # Compute naive UTC once for duplicate tracking (used in both branches)
                            naive_utc = utc_dt.replace(tzinfo=None) if utc_dt.tzinfo else utc_dt

                            # Only a device_id_num guess needs checking. A
                            # mapped employee came from this device's own
                            # roster, so it is already authoritative — the
                            # whole point of the mapping is that ID 12 here
                            # and ID 12 on another device may be two people.
                            #
                            # uid_match is the device's OWN roster entry for
                            # this ID, already fetched above, so the check
                            # costs nothing extra. If the device calls this ID
                            # somebody else, the punch is not theirs; dropping
                            # it (visible in the log below) beats putting one
                            # person's attendance, and their payroll, onto
                            # another.
                            if (get_user_id
                                    and each.user_id not in _mapped
                                    and not self._device_identity_matches(
                                        getattr(uid_match, 'name', ''), get_user_id)):
                                _conflicting_ids.add(
                                    (each.user_id, getattr(uid_match, 'name', ''),
                                     get_user_id.name))
                                employees_not_found += 1
                                continue

                            if get_user_id:
                                # In-memory exact duplicate check
                                if (each.user_id, naive_utc) in _punch_exact:
                                    records_duplicate += 1
                                    continue

                                # In-memory time-window duplicate check
                                _uid_punches = _punch_windows.get(each.user_id, [])
                                if _uid_punches:
                                    _idx = bisect.bisect_left(_uid_punches, naive_utc)
                                    _dup_found = False
                                    for _ci in (_idx - 1, _idx):
                                        if 0 <= _ci < len(_uid_punches):
                                            if abs((_uid_punches[_ci] - naive_utc).total_seconds()) <= duplicate_threshold:
                                                _dup_found = True
                                                break
                                    if _dup_found:
                                        records_duplicate += 1
                                        continue

                                # Serialize concurrent writes for the same employee across
                                # all devices — prevents "deadlock detected" and
                                # "could not serialize access due to concurrent update".
                                self.env.cr.execute(
                                    "SELECT pg_advisory_xact_lock(%s)",
                                    (get_user_id.id & 0x7FFFFFFF,))
                                zk_record = zk_attendance.create({
                                    'employee_id': get_user_id.id,
                                    'device_id': info.id,
                                    'device_id_num': each.user_id,
                                    'attendance_type': ZkMachineAttendance._sanitize_attendance_type(each.status),
                                    'punch_type': ZkMachineAttendance._sanitize_punch_type(each.punch),
                                    'punching_time': atten_time_str,
                                    'address_id': info.address_id.id
                                })

                                # Handle stale attendance (open > 24 hours)
                                att_var = hr_attendance.sudo().search([
                                    ('employee_id', '=', get_user_id.id),
                                    ('check_out', '=', False)
                                ])

                                if att_var:
                                    for old_att in att_var:
                                        # old_att.check_in is naive UTC (Odoo convention)
                                        checkin_naive = old_att.check_in
                                        checkin_utc_aware = pytz.UTC.localize(checkin_naive)
                                        # atten_time_dt may be aware or naive; normalise to aware UTC
                                        if atten_time_dt.tzinfo is None:
                                            cur_utc_aware = pytz.UTC.localize(atten_time_dt)
                                        else:
                                            cur_utc_aware = atten_time_dt.astimezone(pytz.UTC)
                                        hours_open = (cur_utc_aware - checkin_utc_aware).total_seconds() / 3600.0

                                        if hours_open > 24:
                                            # Convert check-in UTC → local to get the correct LOCAL date
                                            checkin_local = checkin_utc_aware.astimezone(local_tz)
                                            eod_local = local_tz.localize(
                                                datetime.datetime.combine(
                                                    checkin_local.date(),
                                                    datetime.time(23, 59, 59)))
                                            auto_checkout_naive = eod_local.astimezone(pytz.UTC).replace(tzinfo=None)
                                            old_att.sudo().write({'check_out': auto_checkout_naive})
                                            _logger.warning(
                                                f"Auto-closed stale attendance for {get_user_id.name} "
                                                f"(check-in: {checkin_naive}, auto check-out: {auto_checkout_naive})"
                                            )

                                # Wrap HR processing in a nested savepoint so if Odoo's rigid HR Attendance validation
                                # fails (e.g. Check Out earlier than Check In), we DON'T lose the raw zk_record!
                                try:
                                    with self.env.cr.savepoint():
                                        if attendance_mode == 'auto':
                                            hr_att = info._process_auto_attendance(get_user_id, atten_time_str, hr_attendance)
                                        elif attendance_mode == 'auto_per_day':
                                            hr_att = info._process_auto_per_day_attendance(get_user_id, atten_time_str, hr_attendance)
                                        elif attendance_mode == 'traditional_per_day':
                                            hr_att = info._process_traditional_per_day_attendance(get_user_id, atten_time_str, each.punch, hr_attendance)
                                        else:
                                            hr_att = info._process_traditional_attendance(get_user_id, atten_time_str, each.punch, hr_attendance)
                                        # Link the raw punch to the hr.attendance record so
                                        # Management view (zk.machine.attendance) and Overview
                                        # (hr.attendance) show the same data.
                                        if hr_att:
                                            zk_record.write({'hr_attendance_id': hr_att.id, 'processed': True})
                                except Exception as hr_err:
                                    _logger.warning("Cron Pull: HR Processing failed, but Raw Punch stored: %s", hr_err)

                                records_new += 1
                                # Update in-memory duplicate sets
                                _punch_exact.add((each.user_id, naive_utc))
                                bisect.insort(_punch_windows.setdefault(each.user_id, []), naive_utc)
                            else:
                                device_log.create({
                                    'device_id': info.id,
                                    'log_type': 'download',
                                    'status': 'warning',
                                    'error_message': f'Unknown Device User: {uid_match.name} (ID: {each.user_id})',
                                    'details': f'An attendance record was found for an unmapped device user. A new hr.employee record was auto-created to store this attendance.',
                                })
                                # Create new employee from device user under the device's company
                                employee = self.env['hr.employee'].sudo().with_company(info.company_id).create({
                                    'device_id_num': each.user_id,
                                    'name': uid_match.name,
                                    'company_id': info.company_id.id,
                                })
                                self.env.cr.execute(
                                    "SELECT pg_advisory_xact_lock(%s)",
                                    (employee.id & 0x7FFFFFFF,))
                                zk_record = zk_attendance.create({
                                    'employee_id': employee.id,
                                    'device_id': info.id,
                                    'device_id_num': each.user_id,
                                    'attendance_type': ZkMachineAttendance._sanitize_attendance_type(each.status),
                                    'punch_type': ZkMachineAttendance._sanitize_punch_type(each.punch),
                                    'punching_time': atten_time_str,
                                    'address_id': info.address_id.id
                                })
                                new_attendance = hr_attendance.create({
                                    'employee_id': employee.id,
                                    'check_in': atten_time_str
                                })
                                zk_record.write({
                                    'hr_attendance_id': new_attendance.id,
                                    'processed': True
                                })
                                records_new += 1
                                # Update in-memory duplicate sets and employee map
                                _punch_exact.add((each.user_id, naive_utc))
                                bisect.insort(_punch_windows.setdefault(each.user_id, []), naive_utc)
                                emp_map[each.user_id] = employee
                                log_details.append(f"New employee created: {uid_match.name} (Device ID: {each.user_id})")

                    except Exception as rec_error:
                        records_failed += 1
                        log_details.append(f"Failed record: User={each.user_id}, Time={each.timestamp}, Error={str(rec_error)}")
                        _logger.error(f"Error processing record from {info.name}: {str(rec_error)}")

                # ── Batched warning logs (one entry per issue type, not per record) ──
                if _invalid_year_ids:
                    device_log.create({
                        'device_id': info.id,
                        'log_type': 'download',
                        'status': 'warning',
                        'error_message': f'Skipped {len(_invalid_year_ids)} records with invalid timestamps (year < 2010)',
                        'details': (
                            'These records likely came from a device with a dead RTC battery '
                            '(clock reset to Jan 1, 2000). Please replace the device battery and '
                            'reset the device clock.\n'
                            f'Affected User IDs: {sorted(_invalid_year_ids)}'
                        ),
                    })
                if _unrecognized_ids:
                    device_log.create({
                        'device_id': info.id,
                        'log_type': 'download',
                        'status': 'warning',
                        'error_message': f'Skipped records for {len(_unrecognized_ids)} unrecognized User ID(s)',
                        'details': (
                            'These User IDs exist in attendance log but are not enrolled on the device '
                            '(not returned by get_users()). Records were skipped.\n'
                            f'Unrecognized IDs: {sorted(_unrecognized_ids)}'
                        ),
                    })
                if _conflicting_ids:
                    detail_lines = '\n'.join(
                        f'  ID {uid}: this device says "{dev_name}", '
                        f'Odoo has "{odoo_name}"'
                        for uid, dev_name, odoo_name in sorted(_conflicting_ids))
                    device_log.create({
                        'device_id': info.id,
                        'log_type': 'download',
                        'status': 'warning',
                        'error_message': (
                            f'Dropped records for {len(_conflicting_ids)} '
                            'User ID(s) that belong to a different person'),
                        'details': (
                            'These User IDs are held in Odoo by somebody other '
                            'than the person this device calls by that ID. '
                            'Their punches were DROPPED rather than recorded '
                            'against the wrong employee.\n\n'
                            f'{detail_lines}\n\n'
                            'To fix, tell Odoo who this device means — no '
                            'renumbering or re-enrolment needed:\n'
                            '  1. Press "Import Employees from Device" on this '
                            'device. Users whose ID clashes are listed and can '
                            'be imported as their own person, mapped to this '
                            'device only.\n'
                            '  2. If the user has since been DELETED from the '
                            'device (so the import cannot see them, but their '
                            'old punches remain), add the mapping by hand under '
                            'Biometric Devices > Device User Mapping: this '
                            'device, that ID, and the employee it belongs to.\n'
                            'Then download again — the dropped punches are '
                            'still on the device and will come through.'),
                    })
                    _logger.warning(
                        'Device %s: dropped punches for %s conflicting User '
                        'ID(s) — %s', info.name, len(_conflicting_ids),
                        ', '.join(sorted(uid for uid, _d, _o in _conflicting_ids)))

                elapsed = _time.time() - start_time
                info.last_download_time = fields.Datetime.now()

                # Determine log status
                if records_failed > 0 and records_new == 0:
                    log_status = 'failed'
                elif records_failed > 0:
                    log_status = 'warning'
                else:
                    log_status = 'success'

                details_text = (
                    f"Device: {info.name} ({machine_ip}:{zk_port})\n"
                    f"Mode: {attendance_mode}\n"
                    f"Download filter: {download_mode}"
                    + (f" (since {since_dt.strftime('%Y-%m-%d')} UTC)" if since_dt else " (all records)")
                    + f"\nUsers on device: {len(user) if user else 0}\n"
                    f"Duplicate threshold: {duplicate_threshold} sec"
                )
                if log_details:
                    details_text += "\n\nNotes:\n" + "\n".join(log_details)

                device_log.create({
                    'device_id': info.id,
                    'log_type': 'download',
                    'status': log_status,
                    'records_found': records_found,
                    'records_new': records_new,
                    'records_duplicate': records_duplicate,
                    'records_failed': records_failed,
                    'employees_not_found': employees_not_found,
                    'duration': elapsed,
                    'details': details_text,
                    'error_message': "\n".join(log_details) if records_failed > 0 else False,
                })

                _logger.info(
                    f"Download complete for {info.name}: "
                    f"found={records_found}, new={records_new}, "
                    f"dup={records_duplicate}, failed={records_failed}, "
                    f"unknown_emp={employees_not_found}, time={elapsed:.1f}s"
                )

            except Exception as e:
                elapsed = _time.time() - start_time
                device_log.create({
                    'device_id': info.id,
                    'log_type': 'download',
                    'status': 'failed',
                    'records_found': records_found,
                    'records_new': records_new,
                    'records_duplicate': records_duplicate,
                    'records_failed': records_failed,
                    'employees_not_found': employees_not_found,
                    'duration': elapsed,
                    'error_message': str(e),
                    'details': f"Exception during download from {info.name}",
                })
                _logger.error(f"Download failed for device {info.name}: {str(e)}")
                if len(self) == 1:
                    raise
            finally:
                try:
                    conn.disconnect()
                except Exception:
                    pass

        return True

    def _hik_action_download_attendance(self, download_mode='smart'):
        """Download attendance from the device.

        download_mode:
            'smart'         — first run pulls everything, later runs this month
            'all'           — full history, ignoring the high-water serial
            'current_month' — from the 1st of the current month
            'today'         — today only

        Push-only devices are skipped: they deliver their own records, so
        polling them would just duplicate work.
        """
        targets = self.filtered(lambda d: d.connection_mode != 'push')
        skipped = self - targets
        if skipped:
            _logger.info("Skipping ISAPI download for push-only device(s): %s",
                         ', '.join(skipped.mapped('name')))
        if not targets:
            return True
        return targets._download_attendance_isapi(download_mode=download_mode)

    def action_restart_device(self, *args, **kwargs):
        self.ensure_one()
        if self.vendor == 'zk':
            return self._zk_action_restart_device(*args, **kwargs)
        return self._hik_action_restart_device(*args, **kwargs)

    def _zk_action_restart_device(self):
        """Restart the device"""
        self.ensure_one()
        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=15,
                password=device_password, force_udp=False, ommit_ping=True)
        conn = self.device_connect(zk)
        if conn:
            try:
                conn.restart()
                self.message_post(body=f"Device {self.name} restarted successfully")
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'message': f'Device {self.name} is restarting...',
                        'type': 'warning',
                        'sticky': False
                    }
                }
            finally:
                try:
                    conn.disconnect()
                except Exception:
                    pass  # Device already rebooting — socket is gone, ignore

    def _hik_action_restart_device(self):
        """Reboot the device over ISAPI.

        Disruptive: the device stops answering — both attendance and door
        access — for the duration of its boot cycle. A connection drop right
        after issuing the command is the *expected* outcome, not a failure:
        the device often cuts the socket the instant it starts rebooting,
        before the HTTP response finishes.
        """
        self.ensure_one()
        try:
            with self._get_isapi(timeout=15, max_retries=0) as api:
                api.reboot()
        except HikvisionConnectionError:
            # Expected: the device dropped the connection because it is
            # already rebooting, not because the request failed to arrive.
            pass
        except HikvisionError as error:
            self._record_isapi_result(False, str(error))
            raise UserError(_('Could not reboot %(device)s.\n\n%(error)s')
                            % {'device': self.name, 'error': error})

        self.sudo().write({'isapi_status': 'unknown'})
        self.message_post(body=_('Reboot requested by %s.') % self.env.user.name)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Rebooting'),
                'message': _(
                    '%s is restarting. It will be unreachable for attendance, '
                    'door access and enrolment for about a minute.') % self.name,
                'type': 'warning',
                'sticky': False,
            }
        }

    def action_test_connection(self, *args, **kwargs):
        self.ensure_one()
        if self.vendor == 'zk':
            return self._zk_action_test_connection(*args, **kwargs)
        return self._hik_action_test_connection(*args, **kwargs)

    def _zk_action_test_connection(self):
        """Test connection and retrieve device info"""
        self.ensure_one()
        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=30,
                password=device_password, ommit_ping=True)
        try:
            conn = self.device_connect(zk)
            if conn:
                # Also fetch basic device info on successful connection
                try:
                    self.firmware_version = conn.get_firmware_version()
                    self.serial_number = conn.get_serialnumber()
                except Exception as e:
                    _logger.debug("Could not fetch device info for %s: %s", self.name, e)
                finally:
                    conn.disconnect()

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'message': f'Successfully Connected to {self.name}',
                        'type': 'success',
                        'sticky': False
                    }
                }
        except Exception as error:
            raise ValidationError(f'Connection failed: {error}')

    def _hik_action_test_connection(self):
        """Connect over ISAPI, then record identity, clock and capabilities.

        Deliberately does three things at once: a bare "connected OK" is not
        much use, and the clock and capability reads are exactly what the rest
        of the module needs before it can trust anything from this device.
        """
        self.ensure_one()
        try:
            with self._get_isapi(timeout=20) as api:
                info = api.test_connection()
                self._detect_capabilities(api)
                moment, tz_string, offset = self._detect_device_timezone(api)
                try:
                    user_count = api.count_users()
                except HikvisionError as exc:
                    _logger.debug("Device %s: could not read user count: %s",
                                  self.name, exc)
                    user_count = None
        except HikvisionAuthError as error:
            self._record_isapi_result(False, str(error))
            raise UserError(_(
                'Login rejected by %(device)s.\n\n%(error)s\n\n'
                'Check the Username and Password against the device web '
                'interface. Repeated failures can lock the account for a few '
                'minutes.'
            ) % {'device': self.name, 'error': error})
        except HikvisionConnectionError as error:
            self._record_isapi_result(False, str(error))
            hint = _(
                'Check the IP address and port (ISAPI is normally 80, or 443 '
                'for HTTPS), and that Odoo can reach the device network.'
            )
            if self.use_https and self.port_number == 80 and 'SSL' in str(error).upper():
                hint = _(
                    'HTTPS is enabled but the port is still 80 — HTTPS terminals '
                    'almost always listen on 443. Set Port Number to 443, or turn '
                    'Use HTTPS off if this device only serves plain HTTP.'
                )
            raise UserError(_(
                'Could not reach %(device)s at %(ip)s:%(port)s.\n\n%(error)s\n\n%(hint)s'
            ) % {'device': self.name, 'ip': self.device_ip,
                 'port': self.port_number, 'error': error, 'hint': hint})
        except HikvisionError as error:
            self._record_isapi_result(False, str(error))
            raise UserError(_('Device %(device)s refused the request:\n\n%(error)s')
                            % {'device': self.name, 'error': error})

        values = {}
        for field_name, key in (
            ('firmware_version', 'firmware_version'),
            ('serial_number', 'serial_number'),
            ('device_model', 'model'),
            ('mac_address', 'mac_address'),
        ):
            if field_name in self._fields and info.get(key):
                values[field_name] = info[key]
        # Counts are legitimately 0 (most access terminals report zero alarm
        # I/O), so these need an explicit None-check rather than truthiness —
        # `if info.get(key)` would skip writing a real zero every time.
        for field_name, key in (
            ('door_num', 'door_num'),
            ('alarm_out_num', 'alarm_out_num'),
            ('alarm_in_num', 'alarm_in_num'),
        ):
            if info.get(key) is not None:
                values[field_name] = info[key]
        if values:
            self.sudo().write(values)
        # Serial is how pushed events find their way back to this record, so
        # capture it here rather than waiting for the first heartbeat.
        if info.get('serial_number') and not self.device_serial:
            self.sudo().write({'device_serial': info['serial_number']})
        if user_count is not None:
            self.sudo().write({'user_count': user_count})
        self._record_isapi_result(True)

        message = _('Connected to %(model)s (firmware %(fw)s).') % {
            'model': info.get('model') or self.name,
            'fw': info.get('firmware_version') or '?',
        }
        if tz_string or offset is not None:
            message += _('\nDevice clock: %(time)s (%(tz)s).') % {
                'time': moment.strftime('%Y-%m-%d %H:%M:%S') if moment else '?',
                'tz': tz_string or _('offset UTC%+g') % (
                    offset.total_seconds() / 3600.0 if offset else 0),
            }
        warning = self.device_tz_warning
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Connection successful'),
                'message': message + (('\n\n' + warning) if warning else ''),
                'type': 'warning' if warning else 'success',
                'sticky': bool(warning),
            }
        }

    def action_set_timezone(self, *args, **kwargs):
        self.ensure_one()
        if self.vendor == 'zk':
            return self._zk_action_set_timezone(*args, **kwargs)
        return self._hik_action_set_timezone(*args, **kwargs)

    def _zk_action_set_timezone(self):
        """Sync server timezone to device using configured time_sync_method."""
        for info in self:
            machine_ip = info.device_ip
            zk_port = info.port_number
            device_password = info._get_device_password()
            try:
                zk = ZK(machine_ip, port=zk_port, timeout=15,
                        password=device_password,
                        force_udp=False, ommit_ping=True)
            except NameError:
                raise UserError(
                    _("Pyzk module not Found. Please install it with 'pip3 install pyzk'."))

            conn = self.device_connect(zk)
            if conn:
                try:
                    device_tz_str = info._get_device_timezone()
                    expected_time = info._compute_expected_device_time()
                    conn.set_time(expected_time)
                    try:
                        with self.env.cr.savepoint():
                            info.effective_timezone = device_tz_str
                    except Exception as _tz_err:
                        _logger.warning("Device %s: could not persist effective_timezone: %s", info.name, _tz_err)
                    _logger.info(
                        "Device %s time synced to %s (tz=%s)",
                        info.name, expected_time, device_tz_str)
                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'message': f'Time synchronized successfully on {self.name} ({device_tz_str})',
                            'type': 'success',
                            'sticky': False
                        }
                    }
                finally:
                    conn.disconnect()
            else:
                raise UserError(_("Unable to connect to device. Please check connection."))

    def _hik_action_set_timezone(self):
        """Sync server timezone to device using configured time_sync_method."""
        for info in self:
            device_tz_str = info._get_device_timezone()
            expected_time = info._compute_expected_device_time()
            # Hikvision wants a POSIX-style TZ string, where the sign is
            # inverted: Asia/Dhaka (UTC+6) must be sent as 'CST-6:00:00'.
            tz_string = info._posix_tz_string(device_tz_str)
            try:
                with info._get_isapi(timeout=20) as api:
                    api.set_device_time(expected_time, tz_string)
                    info._detect_device_timezone(api)
            except HikvisionError as error:
                info._record_isapi_result(False, str(error))
                raise UserError(_(
                    'Could not set the time on %(device)s.\n\n%(error)s'
                ) % {'device': info.name, 'error': error})
            info._record_isapi_result(True)
            _logger.info("Device %s time synced to %s (tz=%s / %s)",
                         info.name, expected_time, device_tz_str, tz_string)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Time synchronised'),
                'message': _('Device clock set to %(tz)s.') % {'tz': tz_string},
                'type': 'success',
                'sticky': False,
            }
        }

    def action_sync_users_to_device(self, *args, **kwargs):
        self.ensure_one()
        if self.vendor == 'zk':
            return self._zk_action_sync_users_to_device(*args, **kwargs)
        return self._hik_action_sync_users_to_device(*args, **kwargs)

    def _zk_action_sync_users_to_device(self):
        """
        Sync all Odoo employees to device
        Uses pyzk method: set_user()
        """
        self.ensure_one()
        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=30,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if not conn:
            raise UserError(_('Unable to connect to device'))

        try:
            conn.disable_device()

            # Get all employees with device ID
            employees = self.env['hr.employee'].search([
                ('device_id_num', '!=', False),
                ('company_id', '=', self.company_id.id)
            ])

            # Get all current users from device to map user_id -> uid
            try:
                device_users = conn.get_users()
                user_map = {str(u.user_id): u.uid for u in device_users} if device_users else {}
                
                # Log any users found on the device that aren't mapped in Odoo
                odoo_employee_ids = [str(e.device_id_num) for e in employees]
                for unknown_user in (device_users or []):
                    if str(unknown_user.user_id) not in odoo_employee_ids:
                        self.env['biometric.device.log'].sudo().create({
                            'device_id': self.id,
                            'log_type': 'sync',
                            'status': 'warning',
                            'error_message': f'Unmapped User on Device: {unknown_user.name} (ID: {unknown_user.user_id})',
                            'details': 'This user exists on the biometric device but has no linked hr.employee in Odoo.',
                        })
            except Exception as e:
                _logger.warning(f"Failed to fetch existing users prior to sync: {e}")
                user_map = {}

            enrolled_count = 0
            for employee in employees:
                try:
                    # Get existing internal uid if user already exists on device
                    internal_uid = user_map.get(str(employee.device_id_num))
                    
                    # Create/update user on device safely without destroying fingerprint links
                    conn.set_user(
                        uid=internal_uid,  # Use existing UID if present, otherwise let device auto-assign
                        name=employee.name[:24],  # Max 24 chars
                        privilege=0,  # 0=User, 14=Admin
                        password='',
                        group_id='',
                        user_id=str(employee.device_id_num),
                        card=0
                    )
                    enrolled_count += 1
                    _logger.info(f"Synced {employee.name} to device {self.name}")
                except Exception as e:
                    _logger.error(f"Failed to sync {employee.name}: {str(e)}")

            # Refresh device info to get updated user count
            sizes = conn.read_sizes()
            if sizes and isinstance(sizes, dict):
                self.write({
                    'user_count': sizes.get('users_cap', 0),
                })

            self.message_post(
                body=f"Successfully synced {enrolled_count} employees to device"
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': f'Synced {enrolled_count} employees to device',
                    'type': 'success',
                    'sticky': False
                }
            }

        finally:
            conn.enable_device()
            conn.disconnect()

    def _hik_action_sync_users_to_device(self):
        """Push every Odoo employee with a Device User ID onto this device.

        Existing enrolments (face/fingerprint/card) are untouched: creating a
        user that already exists is rejected by the device
        (``employeeNoAlreadyExist``, verified live) rather than silently
        overwritten, so this is safe to re-run.
        """
        self.ensure_one()
        employees = self.env['hr.employee'].search([
            ('device_id_num', '!=', False),
            ('company_id', '=', self.company_id.id),
        ])
        if not employees:
            raise UserError(_(
                'No employees have a Device User ID set. Set it on each '
                'employee\'s HR Settings tab first.'))

        try:
            with self._get_isapi(timeout=30) as api:
                on_device = {u['employee_no'] for u in
                            (api.parse_user(u) for u in api.iter_users())}
                unmapped = on_device - set(employees.mapped('device_id_num'))

                created = 0
                already_present = 0
                failed = []
                for employee in employees:
                    pin = employee.device_id_num
                    if pin in on_device:
                        already_present += 1
                        continue
                    try:
                        api.create_user(pin, employee.name)
                        created += 1
                    except HikvisionResponseError as error:
                        if error.sub_status == 'employeeNoAlreadyExist':
                            already_present += 1
                        else:
                            failed.append((employee.name, str(error)))
        except HikvisionError as error:
            self._record_isapi_result(False, str(error))
            raise UserError(_('Could not sync users to %(device)s.\n\n%(error)s')
                            % {'device': self.name, 'error': error})
        self._record_isapi_result(True)

        for pin in unmapped:
            self.env['biometric.device.log'].sudo().create({
                'device_id': self.id, 'log_type': 'sync', 'status': 'success',
                'details': _('Device user %s has no matching hr.employee '
                            '(Device User ID not set on any employee).') % pin,
            })

        message = _('%(created)s new employee(s) enrolled, %(existing)s already '
                    'present.') % {'created': created, 'existing': already_present}
        if failed:
            message += _('\n%s failed:\n%s') % (
                len(failed), '\n'.join('%s: %s' % f for f in failed[:10]))
        self.message_post(body=message.replace('\n', '<br/>'))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Sync complete'),
                'message': message,
                'type': 'warning' if failed else 'success',
                'sticky': bool(failed),
            }
        }

    def action_unlock_door(self, *args, **kwargs):
        self.ensure_one()
        if self.vendor == 'zk':
            return self._zk_action_unlock_door(*args, **kwargs)
        return self._hik_action_unlock_door(*args, **kwargs)

    def _zk_action_unlock_door(self):
        """
        Unlock door for configured duration
        Uses pyzk method: unlock(time)
        """
        self.ensure_one()

        if not self.door_control_enabled:
            raise UserError(_('Door control is not enabled for this device'))

        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=15,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if not conn:
            raise UserError(_('Unable to connect to device'))

        try:
            # Unlock door
            conn.unlock(time=self.default_unlock_duration)

            # Update lock state
            self.write({'current_lock_state': 'unlocked'})

            # Log activity
            self.message_post(
                body=f"Door unlocked by {self.env.user.name} for {self.default_unlock_duration} seconds"
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': f'Door unlocked for {self.default_unlock_duration} seconds',
                    'type': 'success',
                    'sticky': False
                }
            }
        finally:
            conn.disconnect()

    def _hik_action_unlock_door(self):
        """Release the door remotely.

        The unlock duration is configured on the device itself
        (``Door/param/N.openDuration``); ISAPI only issues the command, so the
        Odoo-side duration setting is not sent.
        """
        self.ensure_one()

        if not self.door_control_enabled:
            raise UserError(_('Door control is not enabled for this device.'))
        if self.cap_checked and not self.cap_door_control:
            raise UserError(_(
                'This device reports no support for remote door unlock.'))

        try:
            with self._get_isapi(timeout=15) as api:
                api.door_control(door_no=self.door_number or 1, command='open')
        except HikvisionNotSupported as error:
            self.sudo().write({'cap_door_control': False})
            raise UserError(_(
                'This device does not support remote door unlock.\n\n%s') % error)
        except HikvisionError as error:
            self._record_isapi_result(False, str(error))
            raise UserError(_('Could not unlock the door on %(device)s.\n\n%(error)s')
                            % {'device': self.name, 'error': error})

        self._record_isapi_result(True)
        self.sudo().write({'current_lock_state': 'unlocked'})
        self.message_post(body=_('Door released remotely by %s.')
                          % self.env.user.name)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Door released'),
                'message': _('The device opens the door for the duration '
                             'configured on the panel.'),
                'type': 'success',
                'sticky': False,
            }
        }

    @api.model
    def _names_look_like_the_same_person(self, device_name, employee_name):
        """Loose name match, for deciding whether a device ID collides.

        Deliberately forgiving, for the same reason the ZKTeco transfer
        wizard's conflict check is: devices truncate names (usually to 24
        characters), drop punctuation, and change case, so an exact
        comparison reports false collisions constantly. Prefix matching on
        casefolded alphanumerics catches the real thing — two different
        people on the same number — without flagging "Md. Monjurul Haque"
        against "Md Monjurul Haque".
        """
        def norm(value):
            return ''.join(c for c in (value or '').casefold() if c.isalnum())
        a, b = norm(device_name), norm(employee_name)
        if not a or not b:
            # No name to compare on either side — cannot claim a collision.
            return True
        shortest = min(len(a), len(b))
        return a[:shortest] == b[:shortest]

    def _employee_for_device_user(self, device_user_id, device_name=None):
        """Who this device means by ``device_user_id``. May be empty.

        Resolution order, and why:

        1. **An explicit per-device mapping** (``biometric.device.enrollment``).
           Written from the device's own roster at import time, so it is the
           only source that can distinguish "ID 12 on the ZKTeco" from "ID 12
           on the Hikvision" when those are two different people. Nothing
           overrides it.
        2. **``hr.employee.device_id_num``**, as before — the right answer for
           the ordinary case of one person carrying one ID across every device
           they badge at, and the reason no existing database needs migrating.

        Step 2 is still name-checked against what the device calls this ID
        (see :meth:`_device_identity_matches`): without a mapping row, a
        matching number is only a guess, and a wrong guess puts one person's
        attendance — and their pay — onto another. An empty recordset here
        means "this device's user is not mapped to anybody", which callers
        treat as unmapped rather than attributing anyway.
        """
        self.ensure_one()
        if not device_user_id:
            return self.env['hr.employee']
        device_user_id = str(device_user_id)

        mapped = self.env['biometric.device.enrollment']._map(self, device_user_id)
        if mapped:
            return mapped

        employee = self.env['hr.employee'].sudo().search(
            [('device_id_num', '=', device_user_id)], limit=1)
        if employee and not self._device_identity_matches(device_name, employee):
            return self.env['hr.employee']
        return employee

    @api.model
    def _device_identity_matches(self, device_name, employee):
        """Does the name the DEVICE attached to this ID match the employee?

        Attribution across vendors cannot be done on the ID alone. Both
        vendors write to one ``hr.employee.device_id_num``, and two terminals
        numbered independently reuse IDs for different people — so a punch
        arriving from a Hikvision terminal for employeeNo 12 is not
        necessarily the same "12" a ZKTeco terminal means.

        Measured on live hardware, not theorised: a ZKTeco F18 and a
        Hikvision DS-K1T320EFWX in one database attributed **158 real
        punches to the wrong people** — 49 of kabir's (Hikvision 12) landed
        on Md Junayed Hasan (ZKTeco 12), plus 110 more for IDs 1 and 2 that
        the Hikvision device still had history for.

        Both vendors hand us a name to check against, so no extra device
        round-trip is needed: ZKTeco's ``get_users()`` roster is already
        fetched before a bulk download, and every Hikvision event carries the
        person's name inline.

        Returns True when it cannot judge — an empty name on either side is
        not evidence of a collision, and refusing those punches would break
        every device that stores IDs without names.
        """
        if not employee:
            return False
        return self._names_look_like_the_same_person(device_name, employee.name)

    @api.model
    def _import_line_status(self, device_name, existing):
        """'new' | 'exists' | 'conflict' for one device user.

        'conflict' exists because this module runs both vendors against one
        ``hr.employee.device_id_num``, which is UNIQUE per company. Two
        devices numbered independently — the normal case, since nobody
        coordinates PINs across brands — will eventually both use, say, "12"
        for two different people. Without this check the importer reported
        the second one as 'exists', quietly linked it to the first one's
        employee, and every punch that person made from then on was recorded
        against somebody else.

        Found on live hardware (a ZKTeco F18 and a Hikvision DS-K1T320EFWX in
        the same database, both with a user 12) — it cannot happen in either
        standalone module, which is exactly why no earlier phase caught it.
        """
        if not existing:
            return 'new'
        if self._names_look_like_the_same_person(device_name, existing.name):
            return 'exists'
        return 'conflict'

    def action_import_employees_from_device(self, *args, **kwargs):
        self.ensure_one()
        if self.vendor == 'zk':
            return self._zk_action_import_employees_from_device(*args, **kwargs)
        return self._hik_action_import_employees_from_device(*args, **kwargs)

    def _zk_action_import_employees_from_device(self):
        """Connect to device, fetch user list, open import preview wizard."""
        self.ensure_one()
        if self.connection_mode != 'direct':
            raise UserError(_(
                'Import Employees from Device only works in Direct connection mode.\n\n'
                'This feature connects directly to the device over your local network to '
                'fetch the enrolled user list. It cannot reach devices that are on a remote '
                'site or connected via Cloud mode.\n\n'
                'To add employees for a Cloud/Hybrid device, please create them manually in '
                'Odoo (HR → Employees) and set each employee\'s Device ID Number to match '
                'the ID shown on the biometric device.'))
        zk = ZK(self.device_ip, port=self.port_number, timeout=15,
                password=self._get_device_password(), force_udp=False, ommit_ping=True)
        conn = None
        try:
            conn = zk.connect()
            users = conn.get_users()
        except Exception as e:
            raise UserError(_('Could not connect to device: %s') % str(e))
        finally:
            if conn:
                try:
                    conn.disconnect()
                except Exception:
                    pass

        if not users:
            raise UserError(_('No users found on device.'))

        hr_employee = self.env['hr.employee'].sudo()
        line_vals = []
        for user in users:
            pin = str(user.user_id)
            existing = hr_employee.search([('device_id_num', '=', pin)], limit=1)
            privilege_val = str(user.privilege) if str(user.privilege) in ('0', '14') else '0'
            line_vals.append((0, 0, {
                'pin': pin,
                'name': user.name or f'Device User {pin}',
                'privilege': privilege_val,
                'status': self._import_line_status(user.name, existing),
                'employee_id': existing.id if existing else False,
                'is_selected': False,
            }))

        wizard = self.env['zk.import.users.wizard'].create({
            'device_id': self.id,
            'line_ids': line_vals,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Employees from Device'),
            'res_model': 'zk.import.users.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _hik_action_import_employees_from_device(self):
        """Fetch the enrolled user list over ISAPI, open the import preview.

        Uses ``iter_users()``/``parse_user()``, so Users/Face/FP/Card counts
        shown to the picker come straight from the device (verified live:
        UserInfo.numOfFace/numOfFP/numOfCard), not guessed.
        """
        self.ensure_one()
        if self.connection_mode == 'push':
            raise UserError(_(
                'Import Employees from Device needs a direct connection to '
                'the device (Direct or Hybrid mode).\n\n'
                'In pure Push mode Odoo cannot reach the device to ask for its '
                'user list — it can only wait for pushed events.\n\n'
                'To add employees for a push-only device, create them manually '
                'in Odoo (Employees) and set each one\'s Device User ID to '
                'match the ID enrolled on the biometric device.'))

        try:
            with self._get_isapi(timeout=20) as api:
                users = [api.parse_user(u) for u in api.iter_users()]
        except HikvisionError as error:
            self._record_isapi_result(False, str(error))
            raise UserError(_('Could not fetch users from %(device)s.\n\n%(error)s')
                            % {'device': self.name, 'error': error})
        self._record_isapi_result(True)

        if not users:
            raise UserError(_('No users are enrolled on this device.'))

        hr_employee = self.env['hr.employee'].sudo()
        existing_map = {e.device_id_num: e for e in hr_employee.search(
            [('device_id_num', 'in', [u['employee_no'] for u in users])])}

        line_vals = []
        for user in users:
            existing = existing_map.get(user['employee_no'])
            line_vals.append((0, 0, {
                'pin': user['employee_no'],
                'name': user['name'] or _('Device User %s') % user['employee_no'],
                'privilege': '14' if user.get('user_type') == 'visitor' else '0',
                'has_face': bool(user.get('num_of_face')),
                'has_fingerprint': bool(user.get('num_of_fp')),
                'has_card': bool(user.get('num_of_card')),
                'status': self._import_line_status(user.get('name'), existing),
                'employee_id': existing.id if existing else False,
                'is_selected': False,
            }))

        wizard = self.env['hikvision.import.users.wizard'].create({
            'device_id': self.id,
            'line_ids': line_vals,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Employees from Device'),
            'res_model': 'hikvision.import.users.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    # ==================== PHASE 3: ZK-only methods (ADMS transport,

    # pyzk, LCD/audio, live capture, fingerprint templates) — ported as-is,

    # no dispatch needed, only ever called on vendor='zk' records.

    # =========================================================================

    def _display_attendance_lcd_message(self, employee, punch_type):
        """Display personalized LCD message on attendance"""
        if not self.lcd_enabled:
            return

        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=5,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if conn:
            try:
                # Check if LCD methods are available
                if hasattr(conn, 'write_lcd'):
                    # Display employee name and message
                    message = self.lcd_welcome_message if punch_type == 0 else self.lcd_goodbye_message
                    conn.write_lcd(1, employee.name[:20])
                    conn.write_lcd(2, message[:20])
            except Exception as e:
                _logger.debug("LCD write failed for device %s: %s", self.name, e)
            finally:
                conn.disconnect()

    def _live_capture_worker(self):
        """
        Background worker for live capture
        Runs in separate thread to capture real-time events
        IMPORTANT: This creates its own database cursor for thread safety
        """
        device_id = self.id
        device_name = self.name
        device_ip = self.device_ip
        port_number = self.port_number
        device_password = self._get_device_password()
        live_capture_timeout = self.live_capture_timeout

        # Guard: ADMS auto-registered devices have no IP — abort before ZK() crashes
        if not device_ip or device_ip in ('0.0.0.0', 'False', ''):
            _logger.error("Live capture aborted for %s: no device IP configured.", device_name)
            with self.pool.cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                env['biometric.device.details'].browse(device_id).write({'live_capture_active': False})
                cr.commit()
            return

        # Counters for session summary log
        start_time = _time.time()
        events_processed = 0
        events_duplicate = 0
        events_unknown = 0
        events_failed = 0
        session_error = None

        # Create ZK connection
        zk = ZK(device_ip, port=port_number, timeout=30,
                password=device_password, ommit_ping=True)

        # Connect to device
        try:
            conn = zk.connect()
            if not conn:
                _logger.error(f"Live capture failed: Unable to connect to {device_name}")
                # Log connection failure
                with self.pool.cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    device = env['biometric.device.details'].browse(device_id)
                    device.write({'live_capture_active': False})
                    env['biometric.device.log'].sudo().create({
                        'device_id': device_id,
                        'log_type': 'live_capture',
                        'status': 'failed',
                        'duration': _time.time() - start_time,
                        'error_message': f'Unable to connect to device {device_name} ({device_ip}:{port_number})',
                        'details': 'Connection refused. Check: IP address, port, network, device power.',
                    })
                    cr.commit()
                return
        except Exception as e:
            _logger.error(f"Live capture connection failed for {device_name}: {str(e)}")
            # Log connection exception
            with self.pool.cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                env['biometric.device.log'].sudo().create({
                    'device_id': device_id,
                    'log_type': 'live_capture',
                    'status': 'failed',
                    'duration': _time.time() - start_time,
                    'error_message': str(e),
                    'details': f'Connection exception for device {device_name}',
                })
                cr.commit()
            return

        try:
            # NOTE: Do NOT call conn.disable_device() here!
            # pyzk's live_capture() internally calls enable_device() and reg_event().
            # Calling disable_device() would put the device in "Communication..." mode
            # and block users from punching until live_capture() re-enables it.

            _logger.info(f"Live capture starting for device: {device_name}")

            # Check if live_capture method exists
            if not hasattr(conn, 'live_capture'):
                session_error = (f"Device {device_name} does not support live_capture() method. "
                                 "Ensure your PyZK version supports live_capture().")
                _logger.error(session_error)
                return

            # Start live capture — device pushes events in real-time via reg_event(EF_ATTLOG)
            # Timeout is per-receive, not total: if no event in {timeout}s, yields None and loops
            _logger.info(f"Live capture active for device: {device_name} (timeout={live_capture_timeout}s)")
            for attendance in conn.live_capture(new_timeout=live_capture_timeout):
                # Create new cursor for each event (thread-safe)
                with self.pool.cursor() as cr:
                    try:
                        env = api.Environment(cr, SUPERUSER_ID, {})
                        device = env['biometric.device.details'].browse(device_id)

                        # Check if we should stop
                        if not device.live_capture_enabled:
                            conn.end_live_capture = True
                            _logger.info(f"Live capture stop requested for {device_name}")
                            break

                        if attendance is None:
                            # No new events, continue listening
                            continue

                        _logger.info(f"Live event captured: User={attendance.user_id}, "
                                   f"Time={attendance.timestamp}, Punch={attendance.punch}")

                        # Process attendance event immediately
                        result = device._process_live_attendance_with_env(env, attendance)

                        # Track result
                        if result == 'success':
                            events_processed += 1
                        elif result == 'duplicate':
                            events_duplicate += 1
                        elif result == 'unknown_user':
                            events_unknown += 1

                        # Update last event time
                        device.write({'last_live_event_time': fields.Datetime.now()})

                        # Send real-time notification via bus
                        if result == 'success':
                            device._send_live_event_notification_with_env(env, attendance)

                        # Commit the transaction
                        cr.commit()

                    except Exception as e:
                        events_failed += 1
                        _logger.error(f"Error processing live event: {str(e)}")
                        cr.rollback()

        except AttributeError as e:
            session_error = f"Live capture not supported on {device_name}: {str(e)}"
            _logger.error(session_error)
        except Exception as e:
            session_error = f"Live capture error on {device_name}: {str(e)}"
            _logger.error(session_error)
        finally:
            try:
                # live_capture() already calls reg_event(0) and restores device state on exit.
                # We just need to disconnect.
                conn.disconnect()
            except Exception as e:
                _logger.debug("Error during live capture cleanup for %s: %s", device_name, e)

            # Create session summary log and update device status
            elapsed = _time.time() - start_time
            total_events = events_processed + events_duplicate + events_unknown + events_failed
            with self.pool.cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                device = env['biometric.device.details'].browse(device_id)
                device.write({'live_capture_active': False})

                # Determine log status
                if session_error:
                    log_status = 'failed'
                elif events_failed > 0 and events_processed == 0:
                    log_status = 'failed'
                elif events_failed > 0:
                    log_status = 'warning'
                else:
                    log_status = 'success'

                details_text = (
                    f"Device: {device_name} ({device_ip}:{port_number})\n"
                    f"Session duration: {elapsed:.1f}s\n"
                    f"Total events received: {total_events}\n"
                    f"Processed: {events_processed}\n"
                    f"Duplicates skipped: {events_duplicate}\n"
                    f"Unknown users: {events_unknown}\n"
                    f"Failed: {events_failed}"
                )

                env['biometric.device.log'].sudo().create({
                    'device_id': device_id,
                    'log_type': 'live_capture',
                    'status': log_status,
                    'records_found': total_events,
                    'records_new': events_processed,
                    'records_duplicate': events_duplicate,
                    'records_failed': events_failed,
                    'employees_not_found': events_unknown,
                    'duration': elapsed,
                    'error_message': session_error if session_error else False,
                    'details': details_text,
                })
                cr.commit()

            _logger.info(
                f"Live capture stopped for {device_name}: "
                f"processed={events_processed}, dup={events_duplicate}, "
                f"unknown={events_unknown}, failed={events_failed}, time={elapsed:.1f}s"
            )

    def _play_attendance_audio(self, punch_type):
        """Play audio feedback on attendance"""
        if not self.audio_enabled:
            return

        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=5,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if conn:
            try:
                if hasattr(conn, 'test_voice'):
                    voice_index = self.checkin_voice_index if punch_type == 0 else self.checkout_voice_index
                    conn.test_voice(index=voice_index)
            except Exception as e:
                _logger.debug("Voice feedback failed for device %s: %s", self.name, e)
            finally:
                conn.disconnect()

    def _process_live_attendance_with_env(self, env, attendance):
        """
        Process a single live attendance event
        This version accepts explicit environment for thread-safe operation
        Returns: 'success', 'unknown_user', or 'duplicate'
        """
        # Find employee by device ID
        employee = env['hr.employee'].search([
            ('device_id_num', '=', attendance.user_id)
        ], limit=1)

        if not employee:
            _logger.warning(f"Live capture: Unknown user ID {attendance.user_id}")
            return 'unknown_user'

        # ═══════════════════════════════════════════════════════
        # CRITICAL TIMEZONE CONVERSION (Live Capture)
        # ═══════════════════════════════════════════════════════
        # Device sends local time in ITS configured timezone — never
        # assume any single zone. _get_device_timezone() honours the
        # per-device setting (custom / odoo / server / manual). DST
        # transitions handled gracefully so spring-forward / fall-back
        # punches don't crash.
        # ═══════════════════════════════════════════════════════
        atten_time = attendance.timestamp
        try:
            local_tz = pytz.timezone(self._get_device_timezone())
        except pytz.UnknownTimeZoneError:
            local_tz = pytz.UTC

        try:
            local_dt = local_tz.localize(atten_time, is_dst=None)
            utc_dt = local_dt.astimezone(pytz.utc)
        except pytz.exceptions.NonExistentTimeError:
            _logger.warning(
                "Device %s: Non-existent time %s during DST spring-forward in live capture",
                self.name, atten_time)
            local_dt = local_tz.localize(atten_time, is_dst=False)
            utc_dt = local_dt.astimezone(pytz.utc)
        except pytz.exceptions.AmbiguousTimeError:
            _logger.warning(
                "Device %s: Ambiguous time %s during DST fall-back in live capture",
                self.name, atten_time)
            local_dt = local_tz.localize(atten_time, is_dst=True)
            utc_dt = local_dt.astimezone(pytz.utc)

        atten_time_str = fields.Datetime.to_string(utc_dt)

        # Duplicate prevention: check time-window duplicate
        duplicate_threshold = self.duplicate_threshold or 5
        if self._is_duplicate_punch(employee.id, utc_dt, duplicate_threshold):
            _logger.debug(f"Live capture: Skipping duplicate punch for {employee.name} "
                         f"within {duplicate_threshold} sec window")
            return 'duplicate'

        # Serialize concurrent writes for the same employee across devices
        env.cr.execute("SELECT pg_advisory_xact_lock(%s)", (employee.id & 0x7FFFFFFF,))
        # Create ZK attendance record (sanitize device values to prevent ValueError)
        zk_attendance = env['zk.machine.attendance'].sudo().create({
            'employee_id': employee.id,
            'device_id': self.id,
            'device_id_num': attendance.user_id,
            'attendance_type': ZkMachineAttendance._sanitize_attendance_type(attendance.status),
            'punch_type': ZkMachineAttendance._sanitize_punch_type(attendance.punch),
            'punching_time': atten_time_str,
            'address_id': self.address_id.id if self.address_id else False
        })

        # Create/update hr.attendance based on mode
        hr_attendance = env['hr.attendance'].sudo()
        if self.attendance_mode == 'auto':
            self._process_auto_attendance(employee, atten_time_str, hr_attendance)
        elif self.attendance_mode == 'auto_per_day':
            self._process_auto_per_day_attendance(employee, atten_time_str, hr_attendance)
        elif self.attendance_mode == 'traditional_per_day':
            self._process_traditional_per_day_attendance(
                employee, atten_time_str, attendance.punch, hr_attendance)
        else:
            self._process_traditional_attendance(employee, atten_time_str, attendance.punch, hr_attendance)

        _logger.info(f"Live attendance processed for employee: {employee.name}")

        # Display LCD message if enabled
        if self.lcd_enabled:
            self._display_attendance_lcd_message(employee, attendance.punch)

        # Play audio if enabled
        if self.audio_enabled:
            self._play_attendance_audio(attendance.punch)

        _logger.info(f"Live capture: Processed attendance for {employee.name} at {atten_time_str}")
        return 'success'

    def _safe_get_attendance(self, conn):
        """Download attendance from device, skipping corrupted records.

        pyzk / pyzk2's get_attendance() calls __decode_time() which can throw
        ValueError if the device has corrupted binary records (e.g. day=31 in a
        30-day month, month=0, etc.). This patches the decode function to return
        a sentinel for invalid records, then filters them out — so one bad record
        no longer aborts the whole download.
        """
        import datetime as dt_mod

        _logger.info("Device %s: Using safe attendance download (skipping corrupted records)", self.name)

        # Monkey-patch __decode_time to tolerate corrupted records. Works with
        # both pyzk (imports as 'zk') and the pyzk2 fork (imports as 'pyzk2').
        try:
            import zk.base as zk_base          # pyzk
        except ImportError:
            import pyzk2.base as zk_base        # pyzk2 fork

        _original_decode_time = zk_base.ZK._ZK__decode_time

        def _patched_decode_time(self_zk, t):
            try:
                return _original_decode_time(self_zk, t)
            except (ValueError, OverflowError):
                # Sentinel year-2000 date — filtered out after download
                return dt_mod.datetime(2000, 1, 1, 0, 0, 0)

        zk_base.ZK._ZK__decode_time = _patched_decode_time
        try:
            attendance = conn.get_attendance()
        except Exception as e:
            _logger.warning("Device %s: get_attendance() failed even with patch: %s. Returning empty list.", self.name, e)
            return []
        finally:
            zk_base.ZK._ZK__decode_time = _original_decode_time

        # Drop the sentinel year-2000 records produced by corrupted timestamps
        before = len(attendance)
        attendance = [a for a in attendance if a.timestamp.year >= 2010]
        if before != len(attendance):
            _logger.info("Device %s: Safe download filtered %d corrupted records, %d valid remain",
                         self.name, before - len(attendance), len(attendance))
        return attendance

    def _send_live_event_notification(self, attendance):
        """Send real-time notification via Odoo bus"""
        try:
            employee = self.env['hr.employee'].search([('device_id_num', '=', attendance.user_id)], limit=1)
            if employee:
                self.env['bus.bus']._sendone(
                    self.env.user.partner_id,
                    'attendance_live_event',
                    {
                        'device': self.name,
                        'employee': employee.name,
                        'time': str(attendance.timestamp),
                        'type': 'Check-in' if attendance.punch == 0 else 'Check-out'
                    }
                )
        except Exception as e:
            _logger.error(f"Failed to send live event notification: {str(e)}")

    def _send_live_event_notification_with_env(self, env, attendance):
        """
        Send real-time notification via Odoo bus
        This version accepts explicit environment for thread-safe operation
        """
        try:
            employee = env['hr.employee'].search([('device_id_num', '=', attendance.user_id)], limit=1)
            if employee:
                # Send bus notification to all users
                env['bus.bus']._sendmany([
                    (env.user.partner_id, 'attendance_live_event', {
                        'device': self.name,
                        'employee': employee.name,
                        'time': str(attendance.timestamp),
                        'type': 'Check-in' if attendance.punch == 0 else 'Check-out'
                    })
                ])
                _logger.info(f"Live event notification sent for {employee.name}")
        except Exception as e:
            _logger.error(f"Failed to send live event notification: {str(e)}")

    def _send_storage_alert(self):
        """Send storage warning notification"""
        self.ensure_one()
        self.message_post(
            subject='Device Storage Warning',
            body=f'Device {self.name} storage is critical!\n\n'
                 f'User Storage: {self.user_usage_percent:.1f}% '
                 f'({self.user_count}/{self.user_capacity})\n'
                 f'Record Storage: {self.record_usage_percent:.1f}% '
                 f'({self.record_count}/{self.record_capacity})\n\n'
                 f'Please clear old records to prevent data loss.',
            message_type='notification',
            subtype_xmlid='mail.mt_comment'
        )

    def action_adms_enroll_fingerprint(self):
        """Trigger fingerprint enrollment on ADMS-connected device.
        Queues an ENROLL_FP command for the device to pick up."""
        self.ensure_one()
        if self.connection_mode not in ('adms', 'hybrid'):
            raise UserError(_('Fingerprint enrollment via ADMS is only available '
                             'in Cloud (ADMS) or Hybrid connection mode.'))
        # Open wizard to select employee and finger
        return {
            'type': 'ir.actions.act_window',
            'name': _('Enroll Fingerprint'),
            'res_model': 'adms.device.command',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_device_id': self.id,
                'default_command_type': 'enroll_fp',
            },
        }

    def action_adms_reboot(self):
        """Queue a REBOOT command for ADMS device."""
        self.ensure_one()
        if self.connection_mode not in ('adms', 'hybrid'):
            raise UserError(_('ADMS commands are only available in Cloud (ADMS) or Hybrid mode.'))
        self.env['adms.device.command'].create({
            'device_id': self.id,
            'command_type': 'reboot',
        })
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': _('Reboot command queued. Device will reboot on next heartbeat.'),
                'type': 'info',
                'sticky': False,
            }
        }

    def action_adms_sync_users(self):
        """Queue user sync commands for every employee this device's
        company can see.

        Scoped by company: without this filter, syncing device A queued a
        DATA UPDATE USERINFO command for every employee in the whole
        database that has any Device User ID at all — including ones that
        belong to a completely different company's ZKTeco terminal, wasting
        a command slot and, once dispatched, writing a stranger's name onto
        this device's user table for no reason.
        """
        self.ensure_one()
        if self.connection_mode not in ('adms', 'hybrid'):
            raise UserError(_('ADMS commands are only available in Cloud (ADMS) or Hybrid mode.'))
        employees = self.env['hr.employee'].search([
            ('device_id_num', '!=', False),
            ('device_id_num', '!=', ''),
            ('company_id', '=', self.company_id.id),
        ])
        count = 0
        for emp in employees:
            self.env['adms.device.command'].create({
                'device_id': self.id,
                'command_type': 'sync_user',
                'employee_id': emp.id,
            })
            count += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': _(f'{count} user sync commands queued for {self.name}.'),
                'type': 'info',
                'sticky': False,
            }
        }

    def action_bulk_download_templates(self):
        """Download fingerprints from all selected devices as a combined JSON file."""
        if not self:
            raise UserError(_('Please select at least one device.'))

        all_user_data = {}
        errors = []

        for device in self:
            if device.connection_mode == 'adms':
                errors.append(f'{device.name}: skipped (ADMS mode — use ADMS Download instead)')
                continue
            device_password = device._get_device_password()
            zk = ZK(device.device_ip, port=device.port_number, timeout=60,
                    password=device_password, ommit_ping=True)
            conn = device.device_connect(zk)
            if not conn:
                errors.append(f'{device.name}: could not connect')
                continue
            try:
                users = conn.get_users() or []
                uid_to_user = {u.uid: {'user_id': str(u.user_id), 'name': u.name} for u in users}
                templates = conn.get_templates() or []
                for t in templates:
                    uid = getattr(t, 'uid', None)
                    fid = getattr(t, 'fid', 0)
                    raw = getattr(t, 'template', None) or getattr(t, 'data', None)
                    if uid is None or not raw:
                        continue
                    b64 = base64.b64encode(raw).decode('ascii') if isinstance(raw, bytes) else str(raw)
                    info = uid_to_user.get(uid, {})
                    key = info.get('user_id', str(uid))
                    if key not in all_user_data:
                        all_user_data[key] = {'user_id': key, 'name': info.get('name', f'User {uid}'), 'templates': []}
                    all_user_data[key]['templates'].append({'fid': fid, 'template_data': b64})
            except Exception as e:
                errors.append(f'{device.name}: error — {e}')
            finally:
                conn.disconnect()

        if not all_user_data:
            msg = 'No templates found.' + (' Errors: ' + '; '.join(errors) if errors else '')
            raise UserError(_(msg))

        export_data = list(all_user_data.values())
        json_bytes = json.dumps(export_data, indent=2).encode('utf-8')

        # Use first selected device as attachment host
        host = self[0]
        host.env['ir.attachment'].search([
            ('res_model', '=', 'biometric.device.details'),
            ('res_id', '=', host.id),
            ('name', 'like', 'bulk_fingerprints_'),
        ]).unlink()
        attachment = host.env['ir.attachment'].create({
            'name': f'bulk_fingerprints_{len(self)}_devices.json',
            'datas': base64.b64encode(json_bytes),
            'type': 'binary',
            'res_model': 'biometric.device.details',
            'res_id': host.id,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'new',
        }

    def action_bulk_upload_templates(self):
        """Open multi-device upload wizard pre-loaded with selected devices."""
        if not self:
            raise UserError(_('Please select at least one device.'))
        direct_devices = self.filtered(lambda d: d.connection_mode in ('direct', 'hybrid'))
        if not direct_devices:
            raise UserError(_('None of the selected devices support PyZK (requires Direct or Hybrid mode).'))
        wizard = self.env['bulk.template.wizard'].create({
            'device_ids': [(6, 0, direct_devices.ids)],
        })
        return {
            'name': _('Upload Fingerprints to Selected Devices'),
            'type': 'ir.actions.act_window',
            'res_model': 'bulk.template.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }

    def action_clear_lcd(self):
        """Clear LCD display"""
        self.ensure_one()
        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=15,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if not conn:
            raise UserError(_('Unable to connect to device'))

        try:
            if not hasattr(conn, 'clear_lcd'):
                raise UserError(_('LCD display is not supported by this device or PyZK version'))

            conn.clear_lcd()
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': 'LCD cleared successfully',
                    'type': 'success',
                    'sticky': False
                }
            }
        except AttributeError as e:
            raise UserError(_('LCD display is not supported by this device or PyZK version'))
        finally:
            conn.disconnect()

    def action_download_adms_for_device(self):
        """Download ADMS biometric templates stored for THIS device as JSON (instant)."""
        self.ensure_one()
        templates = self.env['biometric.fp.template'].search([('device_id', '=', self.id)])
        if not templates:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': _('No ADMS biometric templates stored for this device yet. '
                                 'Templates are saved automatically when the device sends BIODATA.'),
                    'type': 'warning',
                    'sticky': False,
                }
            }
        export_data = []
        for tmpl in templates:
            pin = tmpl.employee_id.device_id_num if tmpl.employee_id else None
            if not pin:
                continue
            export_data.append({
                'employee_name': tmpl.employee_id.name,
                'pin': pin,
                'template_type': tmpl.template_type,
                'finger_index': tmpl.finger_index,
                'template_size': tmpl.template_size,
                'template_data': tmpl.template_data,
            })
        if not export_data:
            raise UserError(_('No exportable templates — employees are missing PIN numbers.'))
        json_bytes = json.dumps(export_data, indent=2).encode('utf-8')
        filename = f'adms_templates_{self.name.replace(" ", "_")}.json'
        return self._make_download_attachment(filename, json_bytes)

    def action_download_templates(self):
        """Download all fingerprint templates from device and save to PC as JSON.

        Uses pyzk methods: get_users(), get_templates()
        Generates a JSON file using a wizard to directly download to the user PC.
        """
        self.ensure_one()
        if self.connection_mode == 'adms':
            raise UserError(_(
                'Template download requires Direct or Hybrid connection mode. '
                'ADMS devices push templates automatically via the BIODATA endpoint.'))

        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=60,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if not conn:
            raise UserError(_('Unable to connect to device'))

        try:
            # Step 1: Get users to map UID
            users = conn.get_users() or []
            uid_to_user = {}
            for u in users:
                uid_to_user[u.uid] = {
                    'user_id': str(u.user_id),
                    'name': u.name,
                }

            # Step 2: Get all templates
            templates = conn.get_templates()
            if not templates:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'message': _('No templates found on device.'),
                        'type': 'warning',
                        'sticky': False,
                    }
                }

            # Step 3: Package into JSON structure
            import base64
            import json
            
            user_data_map = {}

            for t in templates:
                uid = getattr(t, 'uid', None)
                fid = getattr(t, 'fid', 0)
                template_data = getattr(t, 'template', None) or getattr(t, 'data', None)
                template_size = getattr(t, 'size', 0)

                if uid is None or not template_data:
                    continue


                if isinstance(template_data, bytes):
                    template_b64 = base64.b64encode(template_data).decode('ascii')
                elif isinstance(template_data, str):
                    template_b64 = template_data
                else:
                    template_b64 = str(template_data)

                user_info = uid_to_user.get(uid, {})
                device_user_id = user_info.get('user_id', str(uid))
                name = user_info.get('name', f"User {uid}")
                
                if device_user_id not in user_data_map:
                    user_data_map[device_user_id] = {
                        "user_id": device_user_id,
                        "name": name,
                        "templates": []
                    }
                
                user_data_map[device_user_id]["templates"].append({
                    "fid": fid,
                    "size": template_size,
                    "template_data": template_b64
                })

            export_data = list(user_data_map.values())
            json_str = json.dumps(export_data, indent=2)
            out_file_encoded = base64.b64encode(json_str.encode('utf-8'))
            
            wizard = self.env['biometric.template.wizard'].create({
                'device_id': self.id,
                'state': 'download',
                'file_data': out_file_encoded,
                'file_name': f'templates_{self.name.replace(" ", "_")}.json',
            })
            
            return {
                'name': _('Download Templates'),
                'type': 'ir.actions.act_window',
                'res_model': 'biometric.template.wizard',
                'view_mode': 'form',
                'res_id': wizard.id,
                'target': 'new',
            }

        except AttributeError as e:
            raise UserError(_(
                'Template download not supported by this device or PyZK version: %s', str(e)))
        except Exception as e:
            _logger.exception("Template download failed for device %s", self.name)
            raise UserError(_('Failed to download templates: %s', str(e)))
        finally:
            conn.disconnect()

    # Keep old name as alias for backward compatibility (ZKTeco only —
    # this is the pyzk template dump; a Hikvision device has no
    # downloadable template store). Present in the ZKTeco source module
    # and restored here in the Phase 8 completion pass: any customer
    # automation or server action calling the old name would have hit
    # AttributeError after the merge.
    action_backup_templates = action_download_templates

    def action_get_lock_state(self):
        """
        Get current door lock state
        Uses pyzk method: get_lock_state()
        """
        self.ensure_one()
        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=15,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if not conn:
            raise UserError(_('Unable to connect to device'))

        try:
            if not hasattr(conn, 'get_lock_state'):
                raise UserError(_('Door lock status check is not supported by this device or PyZK version'))

            lock_state = conn.get_lock_state()
            state = 'locked' if lock_state else 'unlocked'
            self.write({'current_lock_state': state})

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': f'Door is currently: {state.upper()}',
                    'type': 'info',
                    'sticky': False
                }
            }
        except AttributeError as e:
            raise UserError(_('Door lock status check is not supported by this device or PyZK version'))
        finally:
            conn.disconnect()

    def action_open_transfer_wizard(self):
        """Open the device-to-device copy wizard, pre-filled with this device
        as the source.

        Dispatches on vendor. The device form gates its ZKTeco and Hikvision
        copy buttons separately, so the form never reached the wrong wizard —
        but this method is public and reachable from a server action, a menu
        or the API, where opening the ZKTeco wizard for a Hikvision source
        would immediately fail the wizard's own cross-vendor constraint with
        a confusing error instead of just opening the right wizard.
        """
        self.ensure_one()
        if self.vendor == 'hikvision':
            return {
                'name': _('Copy Users to Another Hikvision Device'),
                'type': 'ir.actions.act_window',
                'res_model': 'hikvision.biometric.transfer.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {'default_source_device_id': self.id},
            }
        return {
            'name': _('Copy Users & Fingerprints to Another Device'),
            'type': 'ir.actions.act_window',
            'res_model': 'dotbd.biometric.transfer.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_source_device_id': self.id},
        }

    def action_pull_templates_to_db(self):
        """Read fingerprint templates off this device and store them in Odoo.

        This is the 'source' half of the device-to-device transfer feature:
        templates land in ``biometric.fp.template`` linked to the employee, so
        they can later be pushed to another device (or back to a replacement
        unit) without the source device being online.

        Only users that map to an employee via ``device_id_num`` are stored —
        an unmatched template cannot be transferred later because we would not
        know whose finger it is.
        """
        self.ensure_one()
        if self.connection_mode == 'adms':
            raise UserError(_(
                'Pulling templates requires Direct or Hybrid connection mode. '
                'A Cloud (ADMS) device pushes its templates to Odoo on its own '
                'via the BIODATA endpoint.'))

        # ZK is only bound when pyzk/pyzk2 imported successfully at module load.
        if globals().get('ZK') is None:
            raise UserError(_(
                "The 'pyzk' (or 'pyzk2') Python library is not installed on "
                "this server, so Odoo cannot read fingerprints over a direct "
                "connection. Install it and restart Odoo, or use a Cloud "
                "(ADMS) device, which pushes its templates automatically."))

        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=60,
                password=device_password, ommit_ping=True)
        conn = self.device_connect(zk)
        if not conn:
            raise UserError(_('Unable to connect to device'))

        Template = self.env['biometric.fp.template'].sudo()
        Employee = self.env['hr.employee'].sudo()
        created = updated = skipped_no_emp = 0
        try:
            users = conn.get_users() or []
            # Map the device's internal uid -> its PIN (user_id). Templates are
            # keyed by uid, but employees are matched on the PIN.
            uid_to_pin = {u.uid: str(u.user_id) for u in users}

            templates = conn.get_templates() or []
            for tpl in templates:
                uid = getattr(tpl, 'uid', None)
                raw = getattr(tpl, 'template', None) or getattr(tpl, 'data', None)
                if uid is None or not raw:
                    continue
                pin = uid_to_pin.get(uid)
                if not pin:
                    continue

                employee = Employee.search(
                    [('device_id_num', '=', pin)], limit=1)
                if not employee:
                    skipped_no_emp += 1
                    continue

                if isinstance(raw, bytes):
                    payload = base64.b64encode(raw).decode('ascii')
                else:
                    payload = str(raw)

                fid = getattr(tpl, 'fid', 0) or 0
                existing = Template.search([
                    ('employee_id', '=', employee.id),
                    ('device_id', '=', self.id),
                    ('template_type', '=', 'finger'),
                    ('finger_index', '=', fid),
                ], limit=1)
                vals = {
                    'template_data': payload,
                    'template_size': getattr(tpl, 'size', 0) or len(payload),
                    'capture_time': fields.Datetime.now(),
                }
                if existing:
                    existing.write(vals)
                    updated += 1
                else:
                    Template.create(dict(
                        vals,
                        employee_id=employee.id,
                        device_id=self.id,
                        template_type='finger',
                        finger_index=fid,
                        template_version=self.fp_version or '',
                    ))
                    created += 1
        except AttributeError as e:
            raise UserError(_(
                'Reading templates is not supported by this device or the '
                'installed PyZK version: %s', str(e)))
        except Exception as e:
            _logger.exception("Template pull failed for device %s", self.name)
            raise UserError(_('Failed to read templates: %s', str(e)))
        finally:
            try:
                conn.disconnect()
            except Exception:
                pass

        message = _("Stored %(new)s new and updated %(upd)s existing "
                    "fingerprint template(s).", new=created, upd=updated)
        if skipped_no_emp:
            message += _(
                "\n\n%s template(s) were skipped because their device user ID "
                "does not match any employee's 'ZK Device User ID'. Set that "
                "field on the employee, then pull again.") % skipped_no_emp
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Fingerprints Pulled'),
                'message': message,
                'type': 'warning' if skipped_no_emp else 'success',
                'sticky': True,
            },
        }

    def action_refresh_device_info(self):
        """
        Refresh all device information from the device
        Uses pyzk methods: get_firmware_version, get_serialnumber, get_platform,
        get_mac, get_device_name, get_face_version, get_fp_version, get_pin_width,
        get_network_params, read_sizes
        """
        self.ensure_one()
        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=30,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if not conn:
            raise UserError(_('Unable to connect to device. Please check IP address and port.'))

        try:
            # Get device information
            firmware = conn.get_firmware_version()
            serial = conn.get_serialnumber()
            platform = conn.get_platform()
            mac = conn.get_mac()
            device_name = conn.get_device_name()
            pin_width = conn.get_pin_width()

            # Get face and fingerprint versions
            try:
                face_ver = conn.get_face_version()
            except Exception:
                face_ver = 'N/A'

            try:
                fp_ver = conn.get_fp_version()
            except Exception:
                fp_ver = 'N/A'

            # Get network parameters
            try:
                network_params = conn.get_network_params()
                if network_params and isinstance(network_params, dict):
                    network_ip = network_params.get('ip', '')
                    network_mask = network_params.get('mask', '')
                    network_gateway = network_params.get('gateway', '')
                else:
                    network_ip = self.device_ip
                    network_mask = 'N/A'
                    network_gateway = 'N/A'
            except Exception:
                network_ip = self.device_ip
                network_mask = 'N/A'
                network_gateway = 'N/A'

            # Get capacity information
            sizes = {}
            try:
                raw_sizes = conn.read_sizes()
                _logger.info(f"Device {self.name} read_sizes() returned: {raw_sizes}")

                if raw_sizes and isinstance(raw_sizes, dict):
                    sizes = raw_sizes
                else:
                    _logger.warning(f"Device {self.name} read_sizes() returned invalid data: {raw_sizes}")
            except Exception as e:
                _logger.error(f"Device {self.name} read_sizes() failed: {str(e)}")

            # Try to get user count from get_users if read_sizes failed
            users_list = []
            if not sizes:
                try:
                    users_list = conn.get_users()
                    if users_list:
                        _logger.info(f"Device {self.name} has {len(users_list)} users via get_users()")
                except Exception as e:
                    _logger.error(f"Device {self.name} get_users() failed: {str(e)}")

            # Update device record
            update_vals = {
                'firmware_version': firmware,
                'serial_number': serial,
                'platform': platform,
                'mac_address': mac,
                'device_name_from_device': device_name,
                'face_version': face_ver,
                'fp_version': fp_ver,
                'pin_width': pin_width,
                'network_ip': network_ip,
                'network_mask': network_mask,
                'network_gateway': network_gateway,
            }

            # Add capacity info if available
            if sizes:
                update_vals.update({
                    'user_count': sizes.get('users', 0) or len(users_list),
                    'user_capacity': sizes.get('users_cap', 0),
                    'finger_count': sizes.get('fingers', 0),
                    'finger_capacity': sizes.get('fingers_cap', 0),
                    'record_count': sizes.get('records', 0),
                    'record_capacity': sizes.get('records_cap', 0),
                    'face_count': sizes.get('faces', 0),
                    'face_capacity': sizes.get('faces_cap', 0),
                })
            elif users_list:
                # If read_sizes() failed but we got users, at least update user count
                update_vals['user_count'] = len(users_list)

            self.write(update_vals)

            # Send alert if storage is critical
            if self.storage_warning:
                self._send_storage_alert()

            # Log activity
            message_body = f"Device information refreshed successfully.\n" \
                          f"Firmware: {firmware}\n" \
                          f"Serial: {serial}\n"

            if sizes:
                message_body += f"Users: {sizes.get('users_cap', 0)}/{sizes.get('users', 0)}\n" \
                               f"Records: {sizes.get('records_cap', 0)}/{sizes.get('records', 0)}"
            elif users_list:
                message_body += f"Users: {len(users_list)} (capacity info not available)"
            else:
                message_body += "Capacity information not supported by this device"

            self.message_post(body=message_body)

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': f'Device information refreshed successfully!',
                    'type': 'success',
                    'sticky': False
                }
            }

        except Exception as e:
            raise UserError(_(f'Failed to retrieve device information: {str(e)}'))
        finally:
            conn.disconnect()

    def action_reset_adms_stamps(self):
        """Reset ADMS sync stamps so the device re-uploads its stored records.

        The handshake echoes ATTLOGStamp/OPERLOGStamp to the device, which then
        skips records older than the stamp. If a stamp was corrupted (e.g. the
        device was matched to the wrong record), the device wrongly believes
        its punches were already delivered. Resetting to 0 makes it resend
        everything still in its memory on the next connect — safe, because
        already-imported punches are filtered by the duplicate checks.
        """
        Command = self.env['adms.device.command']
        for rec in self:
            rec.write({
                'adms_attlog_stamp': 0,
                'adms_operlog_stamp': 0,
            })
            # Queue a CHECK command: the PUSH-protocol instruction telling the
            # device to verify its unsent data and upload it now. The device
            # picks it up on its next getrequest poll (~10s), so the stored
            # punches re-upload WITHOUT waiting for a reboot/re-handshake.
            # Drop any still-pending duplicate CHECKs first.
            Command.search([
                ('device_id', '=', rec.id),
                ('command_type', '=', 'custom'),
                ('command_body', '=', 'CHECK'),
                ('status', '=', 'pending'),
            ]).write({'status': 'failed', 'result': 'superseded by new stamp reset'})
            Command.create({
                'device_id': rec.id,
                'command_type': 'custom',
                'command_body': 'CHECK',
            })
            rec.message_post(
                body="ADMS sync stamps reset — a CHECK command was queued, so "
                     "the device will re-upload all attendance records still "
                     "stored in its memory within ~1 minute (no reboot needed). "
                     "Duplicates are filtered automatically.",
                message_type='notification',
            )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Sync Stamps Reset',
                'message': 'A CHECK command was queued — the device should '
                           're-upload its stored records within a minute.',
                'type': 'success',
                'sticky': False,
            },
        }

    def action_reset_live_capture(self):
        """Reset stale live_capture_active flag (e.g. after Odoo restart killed the thread)"""
        self.ensure_one()
        self.write({'live_capture_active': False, 'live_capture_enabled': False})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': f'Live capture flag reset for {self.name}',
                'type': 'info',
                'sticky': False
            }
        }

    def action_start_live_capture(self):
        """
        Start real-time attendance monitoring
        Uses pyzk method: live_capture()
        This captures attendance events in REAL-TIME as they happen.
        The device pushes events instantly — no polling needed.
        """
        self.ensure_one()

        if self.live_capture_active:
            raise UserError(_('Live capture is already running for this device!'))

        # Set both flags BEFORE starting the thread:
        # - live_capture_enabled=True: tells the worker to keep running
        # - live_capture_active=True: shows the status banner in UI
        self.write({
            'live_capture_enabled': True,
            'live_capture_active': True,
        })

        # Start live capture in background thread
        thread = threading.Thread(target=self._live_capture_worker)
        thread.daemon = True
        thread.start()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': f'Live capture started on {self.name}',
                'type': 'success',
                'sticky': False
            }
        }

    def action_stop_live_capture(self):
        """Stop live capture — sets live_capture_enabled=False so the worker thread exits gracefully"""
        self.ensure_one()
        self.write({'live_capture_enabled': False, 'live_capture_active': False})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': f'Live capture stopped on {self.name}',
                'type': 'warning',
                'sticky': False
            }
        }

    def action_test_lcd(self):
        """
        Test LCD display with custom message
        Uses pyzk methods: write_lcd(), clear_lcd()
        """
        self.ensure_one()
        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=15,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if not conn:
            raise UserError(_('Unable to connect to device'))

        try:
            # Check if LCD methods are available
            if not hasattr(conn, 'clear_lcd') or not hasattr(conn, 'write_lcd'):
                raise UserError(_('LCD display methods are not supported by this device or PyZK version'))

            # Clear LCD first
            conn.clear_lcd()

            # Write test message
            conn.write_lcd(line_number=1, text="Test Message")
            conn.write_lcd(line_number=2, text=f"From: {self.env.user.name[:15]}")

            self.message_post(body="LCD test message sent successfully")

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': 'Test message displayed on device LCD',
                    'type': 'success',
                    'sticky': False
                }
            }
        except AttributeError as e:
            raise UserError(_('LCD display is not supported by this device or PyZK version'))
        finally:
            conn.disconnect()

    def action_test_voice(self):
        """
        Test device voice/audio feedback
        Uses pyzk method: test_voice(index)
        Available indices: 0-55 (different sounds/voices)
        """
        self.ensure_one()
        device_password = self._get_device_password()
        zk = ZK(self.device_ip, port=self.port_number, timeout=15,
                password=device_password, ommit_ping=True)

        conn = self.device_connect(zk)
        if not conn:
            raise UserError(_('Unable to connect to device'))

        try:
            if not hasattr(conn, 'test_voice'):
                raise UserError(_('Audio/voice feedback is not supported by this device or PyZK version'))

            # Test with check-in voice
            conn.test_voice(index=self.checkin_voice_index)

            self.message_post(body=f"Voice test played (index: {self.checkin_voice_index})")

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': f'Playing voice index {self.checkin_voice_index}',
                    'type': 'success',
                    'sticky': False
                }
            }
        except AttributeError as e:
            raise UserError(_('Audio/voice feedback is not supported by this device or PyZK version'))
        finally:
            conn.disconnect()

    def action_upload_adms_for_device(self):
        """Open minimal file-picker popup — imports ADMS templates and syncs to THIS device."""
        self.ensure_one()
        wizard = self.env['adms.template.wizard'].create({
            'state': 'upload',
            'device_ids': [(4, self.id)],
            'single_device_mode': True,
        })
        return {
            'name': _('Upload ADMS Templates from PC'),
            'type': 'ir.actions.act_window',
            'res_model': 'adms.template.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }

    def action_upload_templates_to_device(self):
        """Upload fingerprint templates from PC to device.
        Opens a wizard to choose a JSON file to upload to the device.
        """
        self.ensure_one()
        if self.connection_mode == 'adms':
            raise UserError(_(
                'Template upload requires Direct or Hybrid connection mode.'))

        wizard = self.env['biometric.template.wizard'].create({
            'device_id': self.id,
            'state': 'upload',
        })
        
        return {
            'name': _('Upload Templates'),
            'type': 'ir.actions.act_window',
            'res_model': 'biometric.template.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }

    def action_verify_employee_biometric(self):
        """
        Verify employee biometric against device
        Uses pyzk method: verify_user()
        """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Verify Employee Biometric',
            'res_model': 'hr.employee',
            'view_mode': 'list',
            'domain': [('device_id_num', '!=', False), ('company_id', '=', self.company_id.id)],
            'context': {
                'default_company_id': self.company_id.id,
                'biometric_device_id': self.id,
            },
            'target': 'new',
        }

    def action_view_adms_commands(self):
        """View ADMS command queue for this device."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('ADMS Commands'),
            'res_model': 'adms.device.command',
            'view_mode': 'list,form',
            'domain': [('device_id', '=', self.id)],
            'context': {'default_device_id': self.id},
        }

    def action_view_enrolled_users(self):
        """Show employees mapped to users enrolled on this device.

        Reads the actual user list from the device (Direct mode) so the count
        matches what the device reports.  Falls back to Odoo punch history when
        a live connection is not available (ADMS/Cloud devices).
        """
        self.ensure_one()
        employee_ids = []

        if self.connection_mode == 'direct':
            try:
                try:
                    from zk import ZK
                except ImportError:
                    from pyzk2 import ZK
                zk = ZK(self.device_ip, port=self.port_number, timeout=10,
                        password=self._get_device_password(),
                        force_udp=False, ommit_ping=True)
                conn = zk.connect()
                try:
                    users = conn.get_users()
                    device_pins = {str(u.user_id) for u in users}
                    employees = self.env['hr.employee'].sudo().search([
                        ('device_id_num', 'in', list(device_pins)),
                    ])
                    employee_ids = employees.ids
                finally:
                    try:
                        conn.disconnect()
                    except Exception:
                        pass
            except Exception:
                pass

        if not employee_ids:
            # Fallback: employees who have ever punched on this device
            employee_ids = self.env['zk.machine.attendance'].search([
                ('device_id', '=', self.id),
            ]).mapped('employee_id').ids

        return {
            'type': 'ir.actions.act_window',
            'name': f'Enrolled Users - {self.name}',
            'res_model': 'hr.employee',
            'view_mode': 'list,form',
            'domain': [('id', 'in', employee_ids)],
            'context': {'default_company_id': self.company_id.id},
        }

    def action_view_fp_templates(self):
        """View fingerprint templates for this device."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Fingerprint Templates'),
            'res_model': 'biometric.fp.template',
            'view_mode': 'list,form',
            'domain': [('device_id', '=', self.id)],
        }

    def action_view_live_capture_logs(self):
        """View live capture logs for this device"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Live Capture Logs - {self.name}',
            'res_model': 'biometric.device.log',
            'view_mode': 'list,form',
            'domain': [('device_id', '=', self.id), ('log_type', '=', 'live_capture')],
            'context': {'default_device_id': self.id, 'default_log_type': 'live_capture'},
        }

    def device_connect(self, zk):
        """Connect to device"""
        try:
            conn = zk.connect()
            now = fields.Datetime.now()
            if conn:
                try:
                    with self.env.cr.savepoint():
                        self.write({
                            'last_online_time': now,
                            'pyzk_status': 'online',
                            'pyzk_last_success': now,
                            'pyzk_last_attempt': now,
                        })
                except Exception as _lo_err:
                    _logger.debug("Device %s: could not update pyzk status (concurrent write): %s", self.name, _lo_err)
            else:
                try:
                    with self.env.cr.savepoint():
                        self.write({'pyzk_status': 'offline', 'pyzk_last_attempt': now})
                except Exception:
                    pass
            return conn
        except Exception as e:
            _logger.error(f"Connection failed for device {self.name}: {str(e)}")
            try:
                with self.env.cr.savepoint():
                    self.write({'pyzk_status': 'offline', 'pyzk_last_attempt': fields.Datetime.now()})
            except Exception:
                pass
            return False

    def log_adms_handshake(self):
        """Post a simple one-line chatter note on every ADMS handshake.
        Throttled to once per hour to avoid spam.
        """
        self.ensure_one()

        # Cooldown: once per hour
        last = self.env['mail.message'].search([
            ('res_id', '=', self.id),
            ('model', '=', self._name),
            ('body', 'ilike', 'ADMS Handshake'),
        ], order='date desc', limit=1)
        if last:
            age_seconds = (fields.Datetime.now() - last.date).total_seconds()
            if age_seconds < 3600:
                return

        now_utc = fields.Datetime.now()
        device_tz_str = self.device_firmware_tz or self.custom_timezone or 'UTC'
        try:
            pytz.timezone(device_tz_str)
        except Exception:
            device_tz_str = 'UTC'

        method = self.time_sync_method or 'custom'
        if method == 'server':
            time_sync_note = 'ServerLocalTime sent (UTC — Odoo controls device clock)'
        elif self.device_firmware_tz:
            time_sync_note = f'Firmware TZ override active ({self.device_firmware_tz})'
        else:
            time_sync_note = f'Using configured timezone ({device_tz_str})'

        echo_display = (fields.Datetime.to_string(self.adms_device_echo_time)
                        if self.adms_device_echo_time else 'not yet received')
        msg = (
            f"📡 <b>ADMS Handshake</b> — {fields.Datetime.to_string(now_utc)} UTC<br/>"
            f"Device: <b>{self.name}</b> (S/N: {self.device_serial or 'N/A'})<br/>"
            f"Device current time (from OPERLOG): <b>{echo_display}</b><br/>"
            f"Detected TZ: <b>{self.adms_device_seen_tz or 'not yet detected'}</b><br/>"
            f"Firmware TZ override: <b>{self.device_firmware_tz or 'none (using custom timezone)'}</b><br/>"
            f"Last punch time: <b>{fields.Datetime.to_string(self.adms_device_seen_time) if self.adms_device_seen_time else 'N/A'}</b><br/>"
            f"⏰ {time_sync_note}"
        )
        try:
            self.message_post(body=Markup(msg), message_type='notification',
                              subtype_xmlid='mail.mt_note')
        except Exception as e:
            _logger.warning("Device %s: handshake chatter failed: %s", self.name, e)

    # ==================== PHASE 3: Hikvision-only methods (ISAPI

    # transport, push event handling, capability/timezone detection) —

    # ported as-is, no dispatch needed, only ever called on vendor='hikvision'

    # records.

    # =========================================================================

    def _auto_provision_employee(self, employee_no):
        """Create an ``hr.employee`` for a device user Odoo has never seen.

        Best-effort name lookup over ISAPI; falls back to a placeholder name
        if the device can't be reached synchronously (e.g. a push-only device
        with no ISAPI route, or a transient network hiccup) rather than
        blocking/failing the punch that triggered this. Queues a full
        ('all' mode) backfill afterwards so this employee's earlier punches —
        already sitting on the device but previously unmapped — get pulled
        in too, not just the punch that triggered the creation.
        """
        name = None
        try:
            with self._get_isapi(timeout=10) as api:
                for user in api.iter_users():
                    parsed = api.parse_user(user)
                    if parsed['employee_no'] == employee_no:
                        name = parsed['name']
                        break
        except Exception as exc:  # noqa: BLE001 - never fail the punch over a name
            # Deliberately broad. This lookup is cosmetic — it only upgrades the
            # placeholder name to the real one. Anything can go wrong here and
            # none of it justifies losing the punch that triggered us:
            # HikvisionError (device refused/unreachable), UserError from
            # _get_isapi (push-only device with no IP set — the normal case on
            # Odoo.sh), socket timeouts, malformed user records.
            _logger.info(
                "Device %s: could not look up name for device user %r "
                "during auto-provisioning (%s); using a placeholder name.",
                self.name, employee_no, exc)

        employee = self.env['hr.employee'].sudo().create({
            'name': name or _('Device User %s') % employee_no,
            'device_id_num': employee_no,
            'company_id': self.company_id.id,
        })
        _logger.info(
            "Device %s: auto-created employee %r (id=%s) for previously "
            "unmapped device user %r; queuing a full backfill.",
            self.name, employee.name, employee.id, employee_no)
        self.message_post(body=_(
            'Auto-created employee <b>%(name)s</b> for device user %(no)s '
            '(no matching employee existed). A full attendance backfill has '
            'been queued to pick up their earlier punches.'
        ) % {'name': employee.name, 'no': employee_no})
        try:
            self.action_download_attendance_background(download_mode='all')
        except Exception as exc:  # noqa: BLE001 - never abandon the live punch over this
            _logger.warning(
                "Device %s: could not queue backfill after auto-provisioning "
                "%r: %s", self.name, employee_no, exc)
        return employee

    def _detect_capabilities(self, api):
        """Store what this model can actually do, so the UI can hide the rest."""
        self.ensure_one()
        try:
            api.capabilities(refresh=True)
        except HikvisionError as exc:
            _logger.info("Device %s: capabilities unavailable: %s", self.name, exc)
            return
        self.sudo().write({
            'cap_checked': fields.Datetime.now(),
            'cap_face': api.supports('isSupportCaptureFace'),
            'cap_fingerprint': api.supports('isSupportFingerPrintCfg'),
            'cap_card': api.supports('isSupportCardInfo'),
            'cap_user_info': api.supports('isSupportUserInfo'),
            'cap_events': api.supports('isSupportAcsEvent'),
            'cap_door_control': api.supports('isSupportRemoteControlDoor'),
        })

    def _detect_device_timezone(self, api):
        """Read the device clock and store what was actually found.

        Never assumes a timezone. The reference terminal ships on CST-8:00:00
        (UTC+8) wherever it is installed, and its events carry that offset, so
        a hardcoded value would shift every punch. The user can still override
        the interpretation with Custom Timezone — this only records the truth.
        """
        self.ensure_one()
        moment, tz_string, offset = api.device_time()
        values = {'device_tz_checked': fields.Datetime.now()}
        if tz_string:
            values['device_tz_raw'] = tz_string
        if offset is not None:
            values['device_tz_offset'] = offset.total_seconds() / 3600.0
        if moment is not None:
            # Drift is measured against the same instant, so it isolates a
            # genuinely wrong clock from a merely different timezone.
            drift = (moment - datetime.datetime.now(datetime.timezone.utc))
            values['device_time_drift'] = drift.total_seconds() / 60.0
            values['effective_timezone'] = tz_string or self.effective_timezone
        self.sudo().write(values)
        return moment, tz_string, offset

    def _download_attendance_isapi(self, download_mode='smart'):
        """Download attendance over ISAPI and feed the existing pipeline.

        Raw punches land in ``hikvision.machine.attendance``; direction and
        pairing are then handled by the same ``_process_*_attendance`` helpers
        the rest of the module already uses, so roster, anomaly detection and
        payroll behave identically no matter how a punch arrived.
        """
        raw_model = self.env['hikvision.machine.attendance'].sudo()
        hr_attendance = self.env['hr.attendance']
        device_log = self.env['biometric.device.log'].sudo()

        for device in self:
            started = _time.time()
            start, end = device._isapi_download_window(download_mode)
            incremental = download_mode not in ('all',)

            try:
                punches, max_serial, any_direction = device._isapi_fetch_punches(
                    start, end, incremental=incremental)
            except HikvisionError as error:
                device._record_isapi_result(False, str(error))
                device_log.create({
                    'device_id': device.id,
                    'log_type': 'download',
                    'status': 'failed',
                    'duration': _time.time() - started,
                    'error_message': str(error)[:500],
                })
                if len(self) == 1:
                    raise UserError(_(
                        'Could not download attendance from %(device)s.\n\n%(error)s'
                    ) % {'device': device.name, 'error': error})
                _logger.warning("Device %s: attendance download failed: %s",
                                device.name, error)
                continue

            device._record_isapi_result(True)
            # Learned from real data, because whether a device stamps a
            # direction depends on panel settings ISAPI cannot read.
            if punches:
                device._note_direction_support(any_direction)
            mode = device._resolve_attendance_mode()

            # Per-device mappings win over device_id_num — see
            # _employee_for_device_user. Both are pre-loaded so the punch loop
            # below stays a dict lookup instead of a query per row.
            employees = self.env['hr.employee'].sudo().search([
                ('device_id_num', '!=', False)])
            by_device_id = {e.device_id_num: e for e in employees}
            mapped = {
                m.device_user_id: m.employee_id
                for m in self.env['biometric.device.enrollment'].sudo().search(
                    [('device_id', '=', device.id)])
            }

            new_records = 0
            duplicates = 0
            unmapped = set()
            # (device id, name on device, name in Odoo) for IDs this device
            # claims belong to somebody other than the employee holding that
            # device_id_num — a cross-vendor collision.
            conflicts = set()

            for row in punches:
                employee = mapped.get(row['employee_no'])
                if not employee:
                    employee = by_device_id.get(row['employee_no'])
                    # No mapping for this device, so a matching device_id_num
                    # is only a guess — check it against the name the device
                    # put on the event before trusting it. (This loop resolves
                    # the employee itself and passes it in, so _ingest_punch's
                    # own check never fires here.)
                    if employee and not device._device_identity_matches(
                            row.get('name'), employee):
                        conflicts.add((row['employee_no'],
                                       row.get('name') or '', employee.name))
                        continue
                if not employee and not device.auto_provision_employees:
                    unmapped.add(row['employee_no'])
                    continue
                # employee=None with auto-provisioning on: _ingest_punch does
                # its own lookup-or-create, and any employee it creates is
                # picked up by later rows in this same loop via by_device_id
                # (refreshed below) rather than re-provisioning per row.
                outcome = device._ingest_punch(
                    row, source='hikvision', employee=employee, mode=mode)
                if outcome == 'new':
                    new_records += 1
                    if not employee:
                        new_employee = self.env['hr.employee'].sudo().search(
                            [('device_id_num', '=', row['employee_no'])], limit=1)
                        if new_employee:
                            by_device_id[row['employee_no']] = new_employee
                elif outcome == 'duplicate':
                    duplicates += 1
                elif outcome == 'unmapped':
                    unmapped.add(row['employee_no'])
                elif outcome == 'conflict':
                    conflicts.add((row['employee_no'], row.get('name') or '', ''))

            if max_serial > (device.last_event_serial or 0):
                device.sudo().write({'last_event_serial': max_serial})
            device.sudo().write({'last_download_time': fields.Datetime.now()})

            details = _('Mode: %(mode)s. Window %(start)s → %(end)s.') % {
                'mode': mode,
                'start': start.strftime('%Y-%m-%d %H:%M'),
                'end': end.strftime('%Y-%m-%d %H:%M'),
            }
            if unmapped:
                details += _('\nUnmapped device users (set Device User ID on the '
                             'employee): %s') % ', '.join(sorted(unmapped)[:20])
            if conflicts:
                details += _(
                    '\n\nDROPPED — these device user IDs are held in Odoo by '
                    'somebody other than the person this device calls by that '
                    'ID, so their punches were dropped rather than recorded '
                    'against the wrong employee:\n%(rows)s\n'
                    'To fix, tell Odoo who this device means — no renumbering '
                    'or re-enrolment needed. Press "Import Employees from '
                    'Device" and import the clashing user as their own person '
                    '(they get mapped to this device only). If they have since '
                    'been deleted from the device, add the mapping by hand '
                    'under Biometric Devices > Device User Mapping. Then '
                    'download again — the punches are still on the device.'
                ) % {'rows': '\n'.join(
                    '  ID %s: this device says "%s"%s' % (
                        uid, dev_name,
                        ', Odoo has "%s"' % odoo_name if odoo_name else '')
                    for uid, dev_name, odoo_name in sorted(conflicts))}
                _logger.warning(
                    'Device %s: dropped punches for %s conflicting user ID(s) '
                    '— %s', device.name, len(conflicts),
                    ', '.join(sorted(uid for uid, _d, _o in conflicts)))
            device_log.create({
                'device_id': device.id,
                'log_type': 'download',
                'status': 'success',
                'duration': _time.time() - started,
                'records_found': len(punches),
                'records_new': new_records,
                'records_duplicate': duplicates,
                'employees_not_found': len(unmapped),
                'details': details,
            })
            _logger.info(
                "Device %s: %s new, %s duplicate, %s unmapped users (mode=%s, "
                "high-water serial=%s)", device.name, new_records, duplicates,
                len(unmapped), mode, max_serial)

        return True

    def _get_isapi(self, timeout=15, max_retries=2):
        """Build an ISAPI client for this device.

        Callers should use it as a context manager so the pooled HTTP
        connection is released even when a request fails.
        """
        self.ensure_one()
        if not self.device_ip:
            if self.connection_mode == 'push':
                # The normal, expected case on Odoo.sh and any cloud host: the
                # device dials out, Odoo can never dial in. Say so plainly
                # instead of showing a bare "no IP" error the user cannot act on.
                raise UserError(_(
                    'This device is in Push mode and has no IP address, so Odoo '
                    'cannot contact it.\n\n'
                    'That is normal on Odoo.sh and other cloud hosting — the '
                    'device sends punches out to Odoo, but Odoo cannot reach '
                    'back into your network. Buttons that talk to the device '
                    '(Test Connection, Configure Push on Device, Check Push '
                    'Settings, Sync Time, door control, enrolment) therefore '
                    'cannot work here.\n\n'
                    'Attendance still works. Set the device up by hand:\n'
                    '  1. Copy the "Listening Endpoint" from this form.\n'
                    '  2. On the device web interface: Configuration → Network '
                    '→ Advanced → HTTP Listening (not ISUP).\n'
                    '  3. Enter the MAC Address on this form so pushed punches '
                    'are recognised.\n\n'
                    'If Odoo can reach the device (same LAN, or over VPN), fill '
                    'in "Device IP" and these buttons will start working.'))
            raise UserError(_(
                'No IP address set for device "%s".\n\n'
                'Fill in "Device IP" on the Configuration tab, then press '
                'Test Connection.') % self.name)
        return HikvisionISAPI(
            self.device_ip,
            port=self.port_number or (443 if self.use_https else 80),
            username=self.device_username or 'admin',
            password=self.device_password or '',
            use_https=self.use_https,
            timeout=timeout,
            max_retries=max_retries,
        )

    def _ingest_punch(self, row, source='hikvision', employee=None, mode=None):
        """Store one normalised punch and pair it into ``hr.attendance``.

        Shared by the ISAPI download and the push controller so a punch is
        treated identically however it arrived — the two paths must never
        drift apart on de-duplication or direction handling.

        ``row`` is the dict returned by ``HikvisionISAPI.parse_acs_event()``.
        Returns ``'new'``, ``'duplicate'`` or ``'unmapped'``.
        """
        self.ensure_one()
        raw_model = self.env['hikvision.machine.attendance'].sudo()
        punch_time = row.get('punch_time')
        employee_no = row.get('employee_no')
        if not punch_time or not employee_no:
            return 'unmapped'

        if employee is None:
            # Per-device mapping first, then device_id_num with a name check.
            # See _employee_for_device_user for why that order matters: the
            # same ID can legitimately mean two different people on two
            # devices, and only the mapping can tell them apart.
            employee = self._employee_for_device_user(
                employee_no, device_name=row.get('name'))
            if not employee and self.env['hr.employee'].sudo().search_count(
                    [('device_id_num', '=', employee_no)]):
                # The ID exists in Odoo but belongs to somebody else, and this
                # device has no mapping saying otherwise. Dropping is the safe
                # outcome; the fix is to import this device's users so the
                # mapping exists.
                _logger.warning(
                    'Device %s: punch for ID %s DROPPED — this device calls '
                    'that ID "%s", which is not the employee holding that '
                    'Device User ID in Odoo. Import this device\'s users, or '
                    'add a row under Device User Mapping, to say who this '
                    'device means by %s.',
                    self.name, employee_no, row.get('name'), employee_no)
                return 'conflict'
        if not employee:
            if not self.auto_provision_employees:
                return 'unmapped'
            employee = self._auto_provision_employee(employee_no)
            if not employee:
                return 'unmapped'

        serial = row.get('serial_no') or 0
        # Layer 1: the device already told us this event once.
        if serial and raw_model.search_count([
                ('device_id', '=', self.id), ('event_serial_no', '=', serial)]):
            return 'duplicate'

        # Layer 2: the configured window, against what is already stored.
        window = self.duplicate_threshold or 5
        if raw_model.search_count([
                ('employee_id', '=', employee.id),
                ('device_id_num', '=', employee_no),
                ('punching_time', '>=', punch_time - datetime.timedelta(seconds=window)),
                ('punching_time', '<=', punch_time + datetime.timedelta(seconds=window)),
        ]):
            return 'duplicate'

        device_punch = self._isapi_punch_type(row)
        try:
            with self.env.cr.savepoint():
                raw_punch = raw_model.create({
                    'employee_id': employee.id,
                    'device_id': self.id,
                    'device_id_num': employee_no,
                    'event_serial_no': serial,
                    'punching_time': punch_time,
                    'punch_type': device_punch or '0',
                    # Only claim a method the device actually evidenced.
                    # currentVerifyMode is the configured policy and reads the
                    # same on every punch, so it cannot label the method.
                    'attendance_type': self._verify_method_from_event(row),
                    'address_id': self.address_id.id or False,
                    'company_id': self.company_id.id,
                    'source': source,
                })
        except Exception as exc:  # noqa: BLE001 - unique constraint race
            _logger.debug("Device %s: punch %s for %s rejected: %s",
                          self.name, punch_time, employee_no, exc)
            return 'duplicate'

        mode = mode or self._resolve_attendance_mode()
        hr_attendance = self.env['hr.attendance']
        time_str = fields.Datetime.to_string(punch_time)
        paired_attendance = False
        try:
            with self.env.cr.savepoint():
                if mode == 'auto':
                    paired_attendance = self._process_auto_attendance(employee, time_str, hr_attendance)
                elif mode == 'auto_per_day':
                    paired_attendance = self._process_auto_per_day_attendance(employee, time_str, hr_attendance)
                elif mode == 'traditional_per_day':
                    paired_attendance = self._process_traditional_per_day_attendance(
                        employee, time_str, int(device_punch or 0), hr_attendance)
                else:
                    paired_attendance = self._process_traditional_attendance(
                        employee, time_str, int(device_punch or 0), hr_attendance)
                # Link the raw punch to the hr.attendance it produced, so
                # attendance_source can correctly show "Biometric Device"
                # instead of falling back to "Manual" (no link = no signal).
                if paired_attendance:
                    raw_punch.hr_attendance_id = paired_attendance.id
        except Exception as exc:  # noqa: BLE001 - one unpairable punch
            # The raw punch is already stored; failing to pair it must not
            # discard it or abandon the rest of a batch.
            _logger.warning("Device %s: could not pair punch %s for %s: %s",
                            self.name, time_str, employee.name, exc)
        return 'new'

    def _isapi_download_window(self, download_mode='smart'):
        """Resolve a download mode into a concrete UTC datetime range."""
        self.ensure_one()
        now = datetime.datetime.now(datetime.timezone.utc)
        if download_mode == 'today':
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elif download_mode == 'current_month':
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        elif download_mode == 'all':
            start = now - datetime.timedelta(days=365 * 2)
        else:  # 'smart' — everything on first run, this month thereafter
            has_history = bool(self.env['hikvision.machine.attendance'].sudo()
                               .search_count([('device_id', '=', self.id)]))
            start = (now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                     if has_history else now - datetime.timedelta(days=365 * 2))
        # A minute of slack absorbs clock skew between Odoo and the device.
        return start, now + datetime.timedelta(minutes=1)

    def _isapi_fetch_punches(self, start, end, incremental=True):
        """Pull punches from the device and return them normalised.

        Two layers of de-duplication are applied here, because the device
        needs both:

        1. ``serialNo`` — skips events already imported on an earlier run.
        2. ``(employee, second)`` — a single physical punch can produce more
           than one authentication record with *different* serials (observed
           live: serials 36 and 37, same person, same second), so serial alone
           cannot collapse them.
        """
        self.ensure_one()
        high_water = self.last_event_serial or 0
        seen_keys = set()
        punches = []
        max_serial = high_water
        any_direction = False

        with self._get_isapi(timeout=30) as api:
            for event in api.iter_attendance_events(start, end):
                row = api.parse_acs_event(event)
                serial = row.get('serial_no')
                if not row.get('punch_time') or not row.get('employee_no'):
                    continue
                if incremental and serial and serial <= high_water:
                    continue
                if serial and serial > max_serial:
                    max_serial = serial
                # Collapse same-person-same-second duplicates within the batch.
                key = (row['employee_no'], row['punch_time'].replace(microsecond=0))
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                if row.get('attendance_status') not in (None, '', 'undefined'):
                    any_direction = True
                punches.append(row)

        punches.sort(key=lambda r: (r['punch_time'], r.get('serial_no') or 0))
        return punches, max_serial, any_direction

    @staticmethod
    def _isapi_punch_type(row):
        """Map a Hikvision ``attendanceStatus`` onto the stored punch type.

        Returns ``None`` when the device gave no direction, which is the normal
        case on access terminals — the caller then decides using the Odoo rule.
        """
        mapping = {
            'checkin': '0', 'checkout': '1',
            'breakout': '2', 'breakin': '3',
            'overtimein': '4', 'overtimeout': '5',
        }
        status = (row.get('attendance_status') or '').replace(' ', '').lower()
        return mapping.get(status)

    def _note_direction_support(self, seen):
        """Record whether real punches carried a direction.

        Detected from live data rather than configuration, because whether a
        device stamps ``attendanceStatus`` depends on panel settings that are
        not exposed over ISAPI.
        """
        self.ensure_one()
        if bool(seen) != bool(self.device_supplies_direction):
            self.sudo().write({'device_supplies_direction': bool(seen)})

    @api.onchange('use_https')
    def _onchange_use_https(self):
        """Nudge the port to the usual HTTPS/HTTP default when toggling.

        Only touches the port if it still looks like the other protocol's
        default (80/443) — a manually-set custom port is left alone so we
        never silently override a real device configuration.
        """
        for device in self:
            if device.use_https and device.port_number == 80:
                device.port_number = 443
            elif not device.use_https and device.port_number == 443:
                device.port_number = 80

    def _posix_tz_string(self, tz_name):
        """Render an Olson timezone as the POSIX string Hikvision expects.

        Hikvision inverts the sign relative to UTC: Asia/Dhaka (UTC+6) is
        written ``CST-6:00:00``. Sending ``CST+6`` would put the device twelve
        hours out.
        """
        try:
            offset = pytz.timezone(tz_name).utcoffset(
                datetime.datetime.now().replace(tzinfo=None))
        except Exception:  # noqa: BLE001 - unknown tz name
            offset = datetime.timedelta(0)
        total_minutes = int(offset.total_seconds() // 60)
        sign = '-' if total_minutes >= 0 else '+'
        total_minutes = abs(total_minutes)
        return 'CST%s%d:%02d:00' % (sign, total_minutes // 60, total_minutes % 60)

    def _record_isapi_result(self, success, error=None):
        """Store the outcome of an ISAPI attempt without aborting the caller.

        Written in a savepoint: a status update must never roll back the real
        work (an attendance download) that happened just before it.
        """
        now = fields.Datetime.now()
        values = {'isapi_last_attempt': now}
        if success:
            values.update({'isapi_status': 'online', 'isapi_last_success': now,
                           'isapi_last_error': False, 'last_online_time': now})
        else:
            values.update({'isapi_status': 'offline',
                           'isapi_last_error': (error or '')[:500]})
        try:
            with self.env.cr.savepoint():
                self.sudo().write(values)
        except Exception as exc:  # noqa: BLE001 - status must never break work
            _logger.debug("Device %s: could not record ISAPI status: %s",
                          self.name, exc)

    def _register_push_event(self, is_attendance=False):
        """Record that the device delivered something, for the health display."""
        self.ensure_one()
        values = {
            'push_event_count': (self.push_event_count or 0) + 1,
            'last_online_time': fields.Datetime.now(),
            'push_status': 'online',
        }
        if is_attendance:
            values['push_last_event'] = fields.Datetime.now()
        try:
            with self.env.cr.savepoint():
                self.sudo().write(values)
        except Exception as exc:  # noqa: BLE001 - telemetry must not break ingest
            _logger.debug("Device %s: could not record push event: %s",
                          self.name, exc)

    def _resolve_attendance_mode(self):
        """Return the attendance mode that can actually be honoured.

        Traditional mode needs the device to stamp a direction on each punch.
        Most Hikvision access terminals do not unless Local T&A or Platform
        Attendance is configured on the panel, so rather than silently
        recording every punch as a check-in, fall back to the automatic rule.
        """
        self.ensure_one()
        mode = self.attendance_mode or 'auto'
        if mode in ('traditional', 'traditional_per_day') \
                and not self.device_supplies_direction:
            fallback = 'auto_per_day' if mode == 'traditional_per_day' else 'auto'
            _logger.info(
                "Device %s: %s requested but the device reports no punch "
                "direction; using %s instead.", self.name, mode, fallback)
            return fallback
        return mode

    # Which credential the device used, keyed by the pushed event's `minor`
    # (subEventType). Brought over during the Phase 8 completion pass — the
    # merged model referenced this dict in _verify_method_from_event but never
    # defined it, so every pushed punch raised AttributeError inside
    # _ingest_punch's savepoint and was silently reported as 'duplicate'
    # instead of being stored. A class-level constant is neither a field nor a
    # method, which is why the Phase 2/3 field-and-method diffs missed it —
    # audit plain class attributes too when merging a model.
    _MINOR_EVENT_VERIFY_METHOD = {
        1: '4',     # card (documented from device caps, not live-confirmed —
                    # no card is enrolled on the test unit)
        104: '15',  # face (confirmed live — FaceRect present, mask reported)
        75: '1',    # fingerprint (confirmed live 2026-07-28 by a deliberate
                    # fingerprint-only punch; NOT "fingerprint+card" as first
                    # assumed — the test device has no card enrolled)
    }

    def _verify_method_from_event(self, row):
        """Best-effort guess at the verification method used for one punch.

        Only `minor` (subEventType) is used — `FaceRect` presence was tried
        first but proved unreliable (confirmed True on a fingerprint-only
        punch). Anything outside the confirmed codes stays 'other' — guessing
        at the undocumented range would just print a wrong label instead of
        an honest unknown. `minor=38` is deliberately absent: it is a real and
        frequently seen authentication code, but the two surviving accounts of
        which credential it represents contradict each other, so it stays an
        honest 'other' until someone re-probes the device.
        """
        return self._MINOR_EVENT_VERIFY_METHOD.get(row.get('minor'), 'other')

    def action_check_push_config(self):
        """Read back what the device currently has configured."""
        self.ensure_one()
        try:
            with self._get_isapi(timeout=15) as api:
                payload = api.get('/ISAPI/Event/notification/httpHosts')
        except HikvisionError as error:
            raise UserError(_('Could not read push settings.\n\n%s') % error)

        hosts = (payload.get('HttpHostNotificationList') or {}).get(
            'HttpHostNotification') or []
        if isinstance(hosts, dict):
            hosts = [hosts]
        lines = []
        for host in hosts:
            ip = host.get('ipAddress') or ''
            port = host.get('portNo') or ''
            url = host.get('url') or ''
            if ip in ('', '0.0.0.0') and not url:
                lines.append(_('Slot %s: not configured') % host.get('id'))
            else:
                lines.append('%s: %s://%s:%s%s' % (
                    _('Slot %s') % host.get('id'),
                    (host.get('protocolType') or 'HTTP').lower(), ip, port, url))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Device push settings'),
                'message': '\n'.join(lines) or _('No listening hosts reported.'),
                'type': 'info',
                'sticky': True,
            }
        }

    # Phase 8 completion pass: replaced with the Hikvision source module's
    # newer version, which opens the review wizard (now ported here) instead
    # of writing straight to the device. The old inline version this module
    # inherited could only ever work when Odoo can reach the device — on
    # Odoo.sh, or any device behind NAT, it raised UserError and left the
    # user with no way to see the settings they needed to enter by hand.
    def action_configure_push(self):
        """Open the review wizard for Odoo's listening address.

        Deliberately does *not* write straight away. Every value the device
        needs is shown first so it can be corrected — the Odoo URL guessed from
        ``web.base.url`` is wrong more often than it is right — and so that
        someone whose Odoo cannot reach the device at all (Odoo.sh, or any
        device behind NAT) can still read the settings off the screen and apply
        them by hand or with the bundled shell script.
        """
        self.ensure_one()
        defaults = self.push_config_defaults()
        wizard = self.env['hikvision.push.config.wizard'].create(dict(
            defaults, device_id=self.id))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Configure Event Push — %s') % self.name,
            'res_model': 'hikvision.push.config.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }

    def action_view_push_logs(self):
        """View pushed-event logs for this device"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Push Logs - {self.name}',
            'res_model': 'biometric.device.log',
            'view_mode': 'list,form',
            'domain': [('device_id', '=', self.id), ('log_type', '=', 'push')],
            'context': {'default_device_id': self.id, 'default_log_type': 'push'},
        }

    def log_push_handshake(self):
        """Post a simple one-line chatter note on every Push handshake.
        Throttled to once per hour to avoid spam.
        """
        self.ensure_one()

        # Cooldown: once per hour
        last = self.env['mail.message'].search([
            ('res_id', '=', self.id),
            ('model', '=', self._name),
            ('body', 'ilike', 'Push Handshake'),
        ], order='date desc', limit=1)
        if last:
            age_seconds = (fields.Datetime.now() - last.date).total_seconds()
            if age_seconds < 3600:
                return

        now_utc = fields.Datetime.now()
        device_tz_str = self.device_firmware_tz or self.custom_timezone or 'UTC'
        try:
            pytz.timezone(device_tz_str)
        except Exception:
            device_tz_str = 'UTC'

        method = self.time_sync_method or 'custom'
        if method == 'server':
            time_sync_note = 'ServerLocalTime sent (UTC — Odoo controls device clock)'
        elif self.device_firmware_tz:
            time_sync_note = f'Firmware TZ override active ({self.device_firmware_tz})'
        else:
            time_sync_note = f'Using configured timezone ({device_tz_str})'

        echo_display = (fields.Datetime.to_string(self.push_device_echo_time)
                        if self.push_device_echo_time else 'not yet received')
        msg = (
            f"📡 <b>Push Handshake</b> — {fields.Datetime.to_string(now_utc)} UTC<br/>"
            f"Device: <b>{self.name}</b> (S/N: {self.device_serial or 'N/A'})<br/>"
            f"Device current time (from OPERLOG): <b>{echo_display}</b><br/>"
            f"Detected TZ: <b>{self.push_device_seen_tz or 'not yet detected'}</b><br/>"
            f"Firmware TZ override: <b>{self.device_firmware_tz or 'none (using custom timezone)'}</b><br/>"
            f"Last punch time: <b>{fields.Datetime.to_string(self.push_device_seen_time) if self.push_device_seen_time else 'N/A'}</b><br/>"
            f"⏰ {time_sync_note}"
        )
        try:
            self.message_post(body=Markup(msg), message_type='notification',
                              subtype_xmlid='mail.mt_note')
        except Exception as e:
            _logger.warning("Device %s: handshake chatter failed: %s", self.name, e)
