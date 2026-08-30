# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""ISAPI attendance backfill (Phase 3).

The fixtures are the real punch burst captured from the reference device on
2026-07-28: five authentication records for three actual punches, where two
share a second under different serial numbers.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

# Serial 36 and 37 are the same physical punch: same employee, same second,
# different serials. Serial 35 is four seconds earlier, inside a 5s window.
AUTH_BURST = [
    {"major": 5, "minor": 38, "time": "2026-07-27T23:56:01+08:00",
     "employeeNoString": "1", "name": "rafit", "serialNo": 29, "doorNo": 1,
     "currentVerifyMode": "faceOrFpOrCardOrPw"},
    {"major": 5, "minor": 21, "time": "2026-07-27T23:56:01+08:00",
     "serialNo": 30, "doorNo": 1, "currentVerifyMode": "invalid"},
    {"major": 5, "minor": 38, "time": "2026-07-27T23:58:16+08:00",
     "employeeNoString": "1", "name": "rafit", "serialNo": 32, "doorNo": 1,
     "currentVerifyMode": "faceOrFpOrCardOrPw"},
    {"major": 5, "minor": 104, "time": "2026-07-28T00:00:16+08:00",
     "employeeNoString": "1", "name": "rafit", "serialNo": 35, "doorNo": 1,
     "currentVerifyMode": "faceOrFpOrCardOrPw", "mask": "no",
     "FaceRect": {"height": 0.659, "width": 0.373, "x": 0.191, "y": 0.245}},
    {"major": 5, "minor": 104, "time": "2026-07-28T00:00:20+08:00",
     "employeeNoString": "1", "name": "rafit", "serialNo": 36, "doorNo": 1,
     "currentVerifyMode": "faceOrFpOrCardOrPw", "mask": "no",
     "FaceRect": {"height": 0.664, "width": 0.375, "x": 0.21, "y": 0.168}},
    {"major": 5, "minor": 75, "time": "2026-07-28T00:00:20+08:00",
     "employeeNoString": "1", "name": "rafit", "serialNo": 37, "doorNo": 1,
     "currentVerifyMode": "faceOrFpOrCardOrPw", "mask": "no",
     "FaceRect": {"height": 0.632, "width": 0.358, "x": 0.284, "y": 0.196}},
]


@tagged('post_install', '-at_install')
class TestIsapiBackfill(TransactionCase):

    def setUp(self):
        super().setUp()
        self.employee = self.env['hr.employee'].create({
            'name': 'Rafit', 'device_id_num': '1'})
        self.device = self.env['biometric.device.details'].create({
            'vendor': 'hikvision',
            'name': 'Terminal', 'device_ip': '10.0.0.99',
            'device_username': 'admin', 'device_password': 'secret',
            'connection_mode': 'direct', 'attendance_mode': 'traditional',
            'duplicate_threshold': 5,
        })
        self.raw = self.env['hikvision.machine.attendance']

    def _run_download(self, events=None, mode='all'):
        """Run a download with the device replaced by a canned event list."""
        events = AUTH_BURST if events is None else events

        def _fake_events(self_api, start, end, **kw):
            from ..models.hikvision_isapi import is_attendance_event
            return (e for e in events if is_attendance_event(e))

        from ..models.hikvision_isapi import HikvisionISAPI
        with patch.object(HikvisionISAPI, 'iter_attendance_events', _fake_events), \
             patch.object(HikvisionISAPI, 'device_time',
                          return_value=(None, 'CST-8:00:00', timedelta(hours=8))):
            self.device.action_download_attendance(download_mode=mode)
        return self.raw.search([('device_id', '=', self.device.id)],
                               order='punching_time')

    # ── de-duplication ──────────────────────────────────────────────────────
    def test_door_companion_events_are_not_punches(self):
        """Serial 30 has no employee — importing it would invent a punch."""
        rows = self._run_download()
        self.assertNotIn(30, rows.mapped('event_serial_no'))

    def test_same_second_duplicates_collapse(self):
        """Serials 36 and 37 are one punch; serial alone cannot collapse them."""
        rows = self._run_download()
        self.assertEqual(len(rows.filtered(
            lambda r: r.event_serial_no in (36, 37))), 0 if len(rows) == 3 else 1)
        stamps = rows.mapped('punching_time')
        self.assertEqual(len(stamps), len(set(stamps)))

    def test_duplicate_window_suppresses_near_punches(self):
        """35 and 36 are four seconds apart, inside the 5s window."""
        rows = self._run_download()
        self.assertEqual(len(rows), 3)

    def test_wider_window_suppresses_more(self):
        """200s keeps 23:56:01 and 00:00:16, drops the two in between."""
        self.device.duplicate_threshold = 200
        rows = self._run_download()
        self.assertEqual(len(rows), 2)

    def test_window_wider_than_the_burst_keeps_only_the_first(self):
        """The burst spans 259s, so a 300s window collapses all of it."""
        self.device.duplicate_threshold = 300
        rows = self._run_download()
        self.assertEqual(len(rows), 1)

    def test_download_is_idempotent(self):
        first = self._run_download()
        second = self._run_download()
        self.assertEqual(len(first), len(second))

    # ── high-water mark ─────────────────────────────────────────────────────
    def test_high_water_serial_is_recorded(self):
        self._run_download()
        self.assertEqual(self.device.last_event_serial, 37)

    def test_incremental_skips_everything_already_seen(self):
        self._run_download()
        before = self.raw.search_count([('device_id', '=', self.device.id)])
        self._run_download(mode='smart')
        self.assertEqual(
            self.raw.search_count([('device_id', '=', self.device.id)]), before)

    def test_resetting_high_water_allows_reimport(self):
        self._run_download()
        self.raw.search([('device_id', '=', self.device.id)]).unlink()
        self.device.last_event_serial = 0
        self.assertTrue(len(self._run_download()) > 0)

    # ── timezone ────────────────────────────────────────────────────────────
    def test_punch_times_are_converted_from_the_device_offset(self):
        """23:56:01+08:00 must store as 15:56:01 UTC, not 23:56:01."""
        rows = self._run_download()
        self.assertEqual(rows[0].punching_time, datetime(2026, 7, 27, 15, 56, 1))

    # ── direction ───────────────────────────────────────────────────────────
    def test_direction_support_learned_as_absent(self):
        self._run_download()
        self.assertFalse(self.device.device_supplies_direction)

    def test_traditional_falls_back_to_auto_and_still_pairs(self):
        """Without the fallback every punch files as a check-in."""
        self._run_download()
        attendance = self.env['hr.attendance'].search(
            [('employee_id', '=', self.employee.id)], order='check_in')
        self.assertTrue(attendance)
        self.assertTrue(attendance[0].check_out,
                        "first punch pair should have been closed")

    def test_device_supplied_direction_is_used_when_present(self):
        events = [dict(AUTH_BURST[0], attendanceStatus='checkOut')]
        rows = self._run_download(events=events)
        self.assertEqual(rows[0].punch_type, '1')
        self.assertTrue(self.device.device_supplies_direction)

    def test_attendance_status_casing_is_tolerated(self):
        events = [dict(AUTH_BURST[0], attendanceStatus='CHECKOUT')]
        rows = self._run_download(events=events)
        self.assertEqual(rows[0].punch_type, '1')

    # ── verification method ─────────────────────────────────────────────────
    def test_face_is_claimed_only_when_the_device_evidenced_it(self):
        """currentVerifyMode is the policy — it must not label the method."""
        rows = self._run_download()
        with_rect = rows.filtered(lambda r: r.event_serial_no == 35)
        without_rect = rows.filtered(lambda r: r.event_serial_no == 29)
        self.assertEqual(with_rect.attendance_type, '15')
        self.assertEqual(without_rect.attendance_type, 'other')

    # ── unmapped employees ──────────────────────────────────────────────────
    def test_unknown_device_user_is_reported_not_crashed(self):
        events = [dict(AUTH_BURST[0], employeeNoString='999')]
        rows = self._run_download(events=events)
        self.assertEqual(len(rows), 0)
        log = self.env['biometric.device.log'].search(
            [('device_id', '=', self.device.id)], order='id desc', limit=1)
        self.assertEqual(log.status, 'success')
        self.assertEqual(log.employees_not_found, 1)
        self.assertIn('999', log.details)

    def test_alphanumeric_device_user_id_matches(self):
        self.employee.device_id_num = 'EMP-007A'
        events = [dict(AUTH_BURST[0], employeeNoString='EMP-007A')]
        rows = self._run_download(events=events)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows.device_id_num, 'EMP-007A')

    # ── routing ─────────────────────────────────────────────────────────────
    def test_push_only_devices_are_not_polled(self):
        self.device.connection_mode = 'push'
        with patch.object(type(self.device), '_download_attendance_isapi') as called:
            self.device.action_download_attendance()
        called.assert_not_called()

    def test_log_counts_add_up(self):
        self._run_download()
        log = self.env['biometric.device.log'].search(
            [('device_id', '=', self.device.id)], order='id desc', limit=1)
        self.assertEqual(log.records_new + log.records_duplicate,
                         log.records_found)
