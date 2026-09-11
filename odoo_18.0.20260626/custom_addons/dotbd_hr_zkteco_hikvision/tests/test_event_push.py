# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Event push receiver (Phase 4).

Payload parsing is tested directly, because firmware varies in how it wraps the
alert — JSON body, XML body, or a multipart post with a JPEG alongside — and a
receiver that only understands one shape silently drops attendance.
"""

import json
from datetime import datetime, timedelta

from odoo.tests import TransactionCase, tagged

from ..controllers.hikvision_event_controller import HikvisionEventController

ALERT_JSON = {
    "ipAddress": "192.168.10.89",
    "portNo": 80,
    "protocol": "HTTP",
    "macAddress": "04:03:12:2d:03:23",
    "channelID": 1,
    "dateTime": "2026-07-28T00:55:39+08:00",
    "activePostCount": 1,
    "eventType": "AccessControllerEvent",
    "eventState": "active",
    "eventDescription": "Access Controller Event",
    "AccessControllerEvent": {
        "deviceName": "Access Controller",
        "majorEventType": 5,
        "subEventType": 104,
        "cardReaderNo": 1,
        "doorNo": 1,
        "employeeNoString": "1",
        "name": "rafit",
        "serialNo": 100,
        "userType": "normal",
        "currentVerifyMode": "faceOrFpOrCardOrPw",
        "mask": "no",
        "FaceRect": {"height": 0.66, "width": 0.37, "x": 0.19, "y": 0.24},
    },
}

# Door-open companion: same major, but nobody authenticated.
ALERT_DOOR_JSON = {
    "macAddress": "04:03:12:2d:03:23",
    "dateTime": "2026-07-28T00:55:40+08:00",
    "eventType": "AccessControllerEvent",
    "AccessControllerEvent": {
        "majorEventType": 5, "subEventType": 21, "doorNo": 1, "serialNo": 101,
    },
}

ALERT_XML = """<?xml version="1.0" encoding="UTF-8"?>
<EventNotificationAlert version="2.0" xmlns="http://www.isapi.org/ver20/XMLSchema">
<ipAddress>192.168.10.89</ipAddress>
<macAddress>04:03:12:2d:03:23</macAddress>
<dateTime>2026-07-28T00:55:39+08:00</dateTime>
<eventType>AccessControllerEvent</eventType>
<eventState>active</eventState>
<AccessControllerEvent>
<majorEventType>5</majorEventType>
<subEventType>38</subEventType>
<employeeNoString>1</employeeNoString>
<name>rafit</name>
<serialNo>102</serialNo>
<doorNo>1</doorNo>
</AccessControllerEvent>
</EventNotificationAlert>"""


@tagged('post_install', '-at_install')
class TestPushPayloadParsing(TransactionCase):
    """The receiver must understand every shape the firmware sends."""

    def setUp(self):
        super().setUp()
        self.controller = HikvisionEventController()

    def test_json_body(self):
        alert = self.controller._parse_candidate(json.dumps(ALERT_JSON))
        self.assertEqual(alert['eventType'], 'AccessControllerEvent')
        self.assertEqual(alert['AccessControllerEvent']['employeeNoString'], '1')

    def test_json_wrapped_in_event_notification_alert(self):
        wrapped = json.dumps({"EventNotificationAlert": ALERT_JSON})
        alert = self.controller._parse_candidate(wrapped)
        self.assertEqual(alert['macAddress'], '04:03:12:2d:03:23')

    def test_xml_body(self):
        alert = self.controller._parse_candidate(ALERT_XML)
        self.assertEqual(alert['AccessControllerEvent']['employeeNoString'], '1')
        self.assertEqual(alert['AccessControllerEvent']['subEventType'], '38')

    def test_bytes_are_decoded(self):
        alert = self.controller._parse_candidate(json.dumps(ALERT_JSON).encode())
        self.assertIsNotNone(alert)

    def test_jpeg_part_is_skipped_not_parsed(self):
        """The image part of a multipart post must not be mistaken for the alert."""
        self.assertIsNone(self.controller._parse_candidate(b'\xff\xd8\xff\xe0junk'))

    def test_binary_noise_is_ignored(self):
        self.assertIsNone(self.controller._parse_candidate(b'\x00\x01\x02\x03'))

    def test_empty_and_malformed_input(self):
        for junk in (None, '', '   ', 'not json', '{bad', '<unclosed'):
            self.assertIsNone(self.controller._parse_candidate(junk))

    def test_unrelated_json_is_rejected(self):
        self.assertIsNone(self.controller._parse_candidate('{"hello": "world"}'))


@tagged('post_install', '-at_install')
class TestPushIngestion(TransactionCase):
    """Device matching and punch creation from pushed events."""

    def setUp(self):
        super().setUp()
        self.controller = HikvisionEventController()
        self.employee = self.env['hr.employee'].create({
            'name': 'Rafit', 'device_id_num': '1'})
        self.device = self.env['biometric.device.details'].create({
            'vendor': 'hikvision',
            'name': 'Terminal', 'device_ip': '192.168.10.89',
            'mac_address': '04:03:12:2d:03:23',
            'device_serial': 'DS-K1T320EFWX-TEST',
            'device_username': 'admin', 'device_password': 'x',
            'connection_mode': 'push', 'attendance_mode': 'traditional',
            'duplicate_threshold': 5, 'device_tz_offset': 8.0,
        })
        self.env['ir.config_parameter'].sudo().set_param(
            'web.base.url', 'http://192.168.10.32:8069')

    def _event(self, alert):
        """Normalise an alert the way _handle() does before ingestion."""
        event = dict(alert.get('AccessControllerEvent') or {})
        event.setdefault('major', event.get('majorEventType'))
        event.setdefault('minor', event.get('subEventType'))
        event.setdefault('time', alert.get('dateTime'))
        return event

    # ── device matching ─────────────────────────────────────────────────────
    def test_matched_by_mac(self):
        found = self.controller._find_device(self.env, ALERT_JSON, '10.0.0.1')
        self.assertEqual(found, self.device)

    def test_mac_match_is_case_insensitive(self):
        alert = dict(ALERT_JSON, macAddress='04:03:12:2D:03:23')
        self.assertEqual(
            self.controller._find_device(self.env, alert, ''), self.device)

    def test_falls_back_to_reported_ip(self):
        alert = dict(ALERT_JSON, macAddress='')
        self.assertEqual(
            self.controller._find_device(self.env, alert, ''), self.device)

    def test_falls_back_to_socket_ip(self):
        alert = {k: v for k, v in ALERT_JSON.items()
                 if k not in ('macAddress', 'ipAddress')}
        self.assertEqual(
            self.controller._find_device(self.env, alert, '192.168.10.89'),
            self.device)

    def test_per_event_serial_is_not_used_as_a_device_serial(self):
        """AccessControllerEvent.serialNo counts events, it does not identify
        the device — matching on it would attach punches to the wrong record."""
        other = self.env['biometric.device.details'].create({
            'vendor': 'hikvision',
            'name': 'Other', 'device_ip': '10.9.9.9', 'device_serial': '100'})
        alert = {"dateTime": ALERT_JSON['dateTime'],
                 "AccessControllerEvent": {"serialNo": 100, "majorEventType": 5}}
        self.assertNotEqual(
            self.controller._find_device(self.env, alert, ''), other)

    def test_unknown_device_returns_empty(self):
        alert = {"macAddress": "ff:ff:ff:ff:ff:ff", "ipAddress": "10.1.2.3"}
        self.assertFalse(self.controller._find_device(self.env, alert, '10.1.2.3'))

    # ── ingestion ───────────────────────────────────────────────────────────
    def test_pushed_punch_is_stored_and_paired(self):
        self.controller._ingest(self.env, self.device, self._event(ALERT_JSON))
        raw = self.env['hikvision.machine.attendance'].search(
            [('device_id', '=', self.device.id)])
        self.assertEqual(len(raw), 1)
        self.assertEqual(raw.event_serial_no, 100)
        self.assertEqual(raw.source, 'push')
        self.assertTrue(self.env['hr.attendance'].search(
            [('employee_id', '=', self.employee.id)]))

    def test_pushed_timestamp_is_converted_from_the_device_offset(self):
        """00:55:39+08:00 must store as 16:55:39 UTC the previous day."""
        self.controller._ingest(self.env, self.device, self._event(ALERT_JSON))
        raw = self.env['hikvision.machine.attendance'].search(
            [('device_id', '=', self.device.id)])
        self.assertEqual(raw.punching_time, datetime(2026, 7, 27, 16, 55, 39))

    def test_door_event_is_not_a_punch(self):
        self.assertFalse(self.controller._parse_candidate(
            json.dumps(ALERT_DOOR_JSON)) is None)
        from ..models.hikvision_isapi import is_attendance_event
        self.assertFalse(is_attendance_event(self._event(ALERT_DOOR_JSON)))

    def test_repeated_delivery_is_deduplicated(self):
        """Firmware retries on a slow response; the punch must not double."""
        for _ in range(3):
            self.controller._ingest(self.env, self.device, self._event(ALERT_JSON))
        self.assertEqual(self.env['hikvision.machine.attendance'].search_count(
            [('device_id', '=', self.device.id)]), 1)

    def test_face_method_recorded_from_minor_code(self):
        """minor=104 is the face code; FaceRect is not a method indicator."""
        self.controller._ingest(self.env, self.device, self._event(ALERT_JSON))
        raw = self.env['hikvision.machine.attendance'].search(
            [('device_id', '=', self.device.id)])
        self.assertEqual(raw.attendance_type, '15')

    def test_xml_push_is_ingested_too(self):
        alert = self.controller._parse_candidate(ALERT_XML)
        self.controller._ingest(self.env, self.device, self._event(alert))
        raw = self.env['hikvision.machine.attendance'].search(
            [('device_id', '=', self.device.id)])
        self.assertEqual(len(raw), 1)
        self.assertEqual(raw.attendance_type, 'other')

    def test_unknown_employee_is_skipped_quietly(self):
        event = self._event(ALERT_JSON)
        event['employeeNoString'] = '404'
        self.controller._ingest(self.env, self.device, event)
        self.assertFalse(self.env['hikvision.machine.attendance'].search(
            [('device_id', '=', self.device.id)]))

    def test_archived_device_does_not_record_attendance(self):
        """A registered-but-unapproved device must not feed payroll."""
        self.device.active = False
        self.controller._ingest(self.env, self.device, self._event(ALERT_JSON))
        self.assertFalse(self.env['hikvision.machine.attendance'].search(
            [('device_id', '=', self.device.id)]))

    def test_missing_timestamp_is_rejected(self):
        event = self._event(ALERT_JSON)
        event['time'] = None
        self.controller._ingest(self.env, self.device, event)
        self.assertFalse(self.env['hikvision.machine.attendance'].search(
            [('device_id', '=', self.device.id)]))

    def test_device_supplied_direction_is_learned(self):
        event = self._event(ALERT_JSON)
        event['attendanceStatus'] = 'checkOut'
        self.controller._ingest(self.env, self.device, event)
        self.assertTrue(self.device.device_supplies_direction)
        raw = self.env['hikvision.machine.attendance'].search(
            [('device_id', '=', self.device.id)])
        self.assertEqual(raw.punch_type, '1')

    def test_push_telemetry_updates(self):
        self.device._register_push_event(is_attendance=True)
        self.assertEqual(self.device.push_event_count, 1)
        self.assertTrue(self.device.push_last_event)
        self.assertEqual(self.device.push_status, 'online')


@tagged('post_install', '-at_install')
class TestPushConfiguration(TransactionCase):
    """Endpoint computation and the guards around configuring the device."""

    def setUp(self):
        super().setUp()
        self.device = self.env['biometric.device.details'].create({
            'vendor': 'hikvision',
            'name': 'Terminal', 'device_ip': '192.168.10.89',
            'device_username': 'admin', 'device_password': 'x',
            'connection_mode': 'push',
        })

    def test_endpoint_includes_the_database(self):
        self.device.push_server_url = 'http://192.168.10.32:8069'
        self.assertEqual(
            self.device.push_endpoint,
            'http://192.168.10.32:8069/hikvision/event/%s' % self.env.cr.dbname)

    def test_trailing_slash_does_not_double_up(self):
        self.device.push_server_url = 'http://192.168.10.32:8069/'
        self.assertNotIn('//hikvision', self.device.push_endpoint)

    def test_falls_back_to_web_base_url(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'web.base.url', 'http://10.0.0.5:8069')
        self.device.push_server_url = False
        self.assertIn('10.0.0.5', self.device.push_endpoint)

    def test_every_computed_field_can_be_read(self):
        """Read every computed field on the device, like opening the form does.

        Guards against a compute that references something not imported in
        this module. That shipped once: `device_tz_readable` called
        `parse_device_timezone` on four of the five Odoo versions without
        importing it, and the whole suite still passed because no test ever
        read the field — the form blew up with a NameError instead.
        """
        computed = [
            name for name, field in self.device._fields.items()
            if field.compute and not field.related
        ]
        self.assertTrue(computed, 'expected some computed fields')
        for name in computed:
            try:
                self.device[name]
            except Exception as exc:  # noqa: BLE001 - reported per field
                self.fail('reading computed field %r raised %s: %s'
                          % (name, type(exc).__name__, exc))

    def test_device_timezone_string_round_trips(self):
        """CST-6:00:00 is UTC+6, not UTC-6. Hikvision inverts the POSIX sign.

        Getting this backwards puts every offset-less punch twelve hours out,
        so pin the conversion in both directions.
        """
        for zone, posix, hours in (('Asia/Dhaka', 'CST-6:00:00', 6.0),
                                   ('Asia/Shanghai', 'CST-8:00:00', 8.0),
                                   ('Asia/Kolkata', 'CST-5:30:00', 5.5),
                                   ('America/Chicago', None, None),
                                   ('UTC', 'CST-0:00:00', 0.0)):
            got = self.device._posix_tz_string(zone)
            if posix is not None:
                self.assertEqual(got, posix, zone)
            self.device.effective_timezone = got
            if hours is not None:
                self.assertIn('UTC%+g' % hours, self.device.device_tz_readable)

    def test_sync_time_writes_the_configured_zone_not_the_detected_one(self):
        """Sync Time must correct the device, not echo it back.

        device_firmware_tz is auto-detected; letting it decide what gets
        WRITTEN makes the button self-reinforcing — a device wrongly detected
        as UTC-6 got that value written back on every sync, so Custom Timezone
        never took effect.
        """
        self.device.write({'time_sync_method': 'custom',
                           'custom_timezone': 'Asia/Dhaka',
                           'device_firmware_tz': 'America/Chicago'})
        # Detection still wins for interpreting punches...
        self.assertEqual(self.device._get_device_timezone(), 'America/Chicago')
        # ...but never for deciding what to write.
        self.assertEqual(self.device._configured_timezone(), 'Asia/Dhaka')
        self.assertEqual(
            self.device._posix_tz_string(self.device._configured_timezone()),
            'CST-6:00:00')

    def test_detected_offsets_map_to_fixed_zones(self):
        """A detected offset carries no DST rule, so its zone must not either.

        America/Chicago is UTC-6 in January and UTC-5 in July; using it for a
        detected -6 moved the device by an hour for half the year.
        """
        jan = datetime(2026, 1, 15)
        jul = datetime(2026, 7, 15)
        import pytz
        for offset, name in self.device._TZ_OFFSET_MAP.items():
            zone = pytz.timezone(name)
            self.assertEqual(zone.utcoffset(jan).total_seconds() / 3600.0,
                             offset, '%s (%s) in January' % (offset, name))
            self.assertEqual(zone.utcoffset(jul).total_seconds() / 3600.0,
                             offset, '%s (%s) in July — DST drift' % (offset, name))

    def test_localhost_is_rejected_with_a_useful_message(self):
        """The device dials this itself, so loopback can never work.

        The button opens the review wizard rather than writing straight away,
        so loopback has to be caught twice: flagged on screen before anything
        is sent, and refused outright if the user presses on regardless.
        """
        for bad in ('http://localhost:8069', 'http://127.0.0.1:8069'):
            self.device.push_server_url = bad
            action = self.device.action_configure_push()
            self.assertEqual(action['res_model'],
                             'hikvision.push.config.wizard')
            wizard = self.env[action['res_model']].browse(action['res_id'])
            self.assertIn('call its own web server',
                          wizard.warning_text or '')
            with self.assertRaises(Exception) as caught:
                wizard.action_apply()
            self.assertIn('cannot reach', str(caught.exception).lower())
