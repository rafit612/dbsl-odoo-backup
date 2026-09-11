# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Device-model behaviour introduced by the ISAPI port (Phase 2).

Covers the decisions that silently corrupt attendance when wrong: which
timezone a punch is read in, and who decides check-in versus check-out.
"""

from datetime import timedelta

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDeviceIsapiConfig(TransactionCase):

    def setUp(self):
        super().setUp()
        self.device = self.env['biometric.device.details'].create({
            'vendor': 'hikvision',
            'name': 'Test Terminal',
            'device_ip': '10.0.0.99',
            'device_username': 'admin',
            'device_password': 'secret',
            'time_sync_method': 'custom',
            'custom_timezone': 'Asia/Dhaka',
        })

    # ── defaults ────────────────────────────────────────────────────────────
    def test_default_port_is_isapi_not_the_old_sdk_port(self):
        self.assertEqual(self.device.port_number, 80)

    def test_default_username(self):
        fresh = self.env['biometric.device.details'].create(
            {'name': 'Fresh', 'vendor': 'hikvision'})
        self.assertEqual(fresh.device_username, 'admin')

    def test_missing_ip_is_reported_clearly(self):
        self.device.device_ip = False
        with self.assertRaises(Exception):
            self.device._get_isapi()

    # ── POSIX timezone strings ──────────────────────────────────────────────
    def test_posix_tz_inverts_the_sign(self):
        """Hikvision writes UTC+6 as 'CST-6:00:00'.

        Emitting 'CST+6' would put the device twelve hours out.
        """
        self.assertEqual(self.device._posix_tz_string('Asia/Dhaka'),
                         'CST-6:00:00')
        self.assertEqual(self.device._posix_tz_string('Asia/Shanghai'),
                         'CST-8:00:00')

    def test_posix_tz_for_western_zones(self):
        self.assertTrue(
            self.device._posix_tz_string('America/New_York').startswith('CST+'))

    def test_posix_tz_round_trips_through_the_parser(self):
        from ..models.hikvision_isapi import parse_device_timezone
        for tz_name, hours in (('Asia/Dhaka', 6), ('Asia/Shanghai', 8)):
            emitted = self.device._posix_tz_string(tz_name)
            self.assertEqual(parse_device_timezone(emitted),
                             timedelta(hours=hours))

    def test_posix_tz_handles_unknown_zone(self):
        self.assertEqual(self.device._posix_tz_string('Not/AZone'),
                         'CST-0:00:00')

    # ── timezone mismatch warning ───────────────────────────────────────────
    def test_no_warning_before_the_device_is_read(self):
        self.assertFalse(self.device.device_tz_warning)

    def test_warning_when_device_offset_differs(self):
        """The reference case: terminal on UTC+8, site on UTC+6."""
        self.device.write({
            'device_tz_checked': '2026-07-27 18:00:00',
            'device_tz_offset': 8.0,
            'device_tz_raw': 'CST-8:00:00',
        })
        self.assertIn('+2', self.device.device_tz_warning)

    def test_no_warning_when_offsets_agree(self):
        self.device.write({
            'device_tz_checked': '2026-07-27 18:00:00',
            'device_tz_offset': 6.0,
            'device_tz_raw': 'CST-6:00:00',
        })
        self.assertFalse(self.device.device_tz_warning)

    def test_half_hour_zones_do_not_false_alarm(self):
        self.device.custom_timezone = 'Asia/Kolkata'
        self.device.write({
            'device_tz_checked': '2026-07-27 18:00:00',
            'device_tz_offset': 5.5,
        })
        self.assertFalse(self.device.device_tz_warning)

    # ── attendance direction ────────────────────────────────────────────────
    def test_traditional_falls_back_when_device_gives_no_direction(self):
        """Otherwise every punch would be filed as a check-in."""
        self.device.write({'attendance_mode': 'traditional',
                           'device_supplies_direction': False})
        self.assertEqual(self.device._resolve_attendance_mode(), 'auto')

    def test_traditional_per_day_falls_back_to_auto_per_day(self):
        self.device.write({'attendance_mode': 'traditional_per_day',
                           'device_supplies_direction': False})
        self.assertEqual(self.device._resolve_attendance_mode(), 'auto_per_day')

    def test_traditional_is_honoured_when_the_device_does_report(self):
        self.device.write({'attendance_mode': 'traditional',
                           'device_supplies_direction': True})
        self.assertEqual(self.device._resolve_attendance_mode(), 'traditional')

    def test_auto_modes_are_never_rewritten(self):
        for mode in ('auto', 'auto_per_day'):
            self.device.write({'attendance_mode': mode,
                               'device_supplies_direction': False})
            self.assertEqual(self.device._resolve_attendance_mode(), mode)

    def test_direction_source_explains_the_fallback(self):
        self.device.write({'attendance_mode': 'traditional',
                           'device_supplies_direction': False})
        self.assertIn('fallback', self.device.direction_source.lower())

    def test_direction_support_is_learned_from_real_punches(self):
        self.assertFalse(self.device.device_supplies_direction)
        self.device._note_direction_support(True)
        self.assertTrue(self.device.device_supplies_direction)
        self.device._note_direction_support(False)
        self.assertFalse(self.device.device_supplies_direction)

    # ── status bookkeeping ──────────────────────────────────────────────────
    def test_success_clears_a_previous_error(self):
        self.device._record_isapi_result(False, 'boom')
        self.assertEqual(self.device.isapi_status, 'offline')
        self.assertEqual(self.device.isapi_last_error, 'boom')
        self.device._record_isapi_result(True)
        self.assertEqual(self.device.isapi_status, 'online')
        self.assertFalse(self.device.isapi_last_error)
        self.assertTrue(self.device.isapi_last_success)

    def test_long_errors_are_truncated_to_fit(self):
        self.device._record_isapi_result(False, 'x' * 2000)
        self.assertLessEqual(len(self.device.isapi_last_error), 500)

    def test_device_status_follows_isapi_in_direct_mode(self):
        self.device.connection_mode = 'direct'
        self.device._record_isapi_result(True)
        self.assertEqual(self.device.device_status, 'online')

    # ── reboot ───────────────────────────────────────────────────────────────
    def test_reboot_sends_the_request(self):
        from unittest.mock import MagicMock, patch
        fake_api = MagicMock()
        fake_api.__enter__ = MagicMock(return_value=fake_api)
        fake_api.__exit__ = MagicMock(return_value=False)
        with patch.object(type(self.device), '_get_isapi', return_value=fake_api):
            self.device.action_restart_device()
        fake_api.reboot.assert_called_once()

    def test_reboot_treats_a_connection_drop_as_expected(self):
        """The device often cuts the socket the instant it reboots, before
        the HTTP response finishes — that must not be reported as failure."""
        from unittest.mock import MagicMock, patch
        from ..models.hikvision_isapi import HikvisionConnectionError
        fake_api = MagicMock()
        fake_api.reboot.side_effect = HikvisionConnectionError('connection reset')
        fake_api.__enter__ = MagicMock(return_value=fake_api)
        fake_api.__exit__ = MagicMock(return_value=False)
        with patch.object(type(self.device), '_get_isapi', return_value=fake_api):
            result = self.device.action_restart_device()
        self.assertEqual(result['params']['type'], 'warning')
        self.assertEqual(self.device.isapi_status, 'unknown')

    def test_reboot_still_raises_on_a_real_error(self):
        from unittest.mock import MagicMock, patch
        from ..models.hikvision_isapi import HikvisionNotSupported
        fake_api = MagicMock()
        fake_api.reboot.side_effect = HikvisionNotSupported(4, sub_status='notSupport')
        fake_api.__enter__ = MagicMock(return_value=fake_api)
        fake_api.__exit__ = MagicMock(return_value=False)
        with patch.object(type(self.device), '_get_isapi', return_value=fake_api):
            with self.assertRaises(Exception):
                self.device.action_restart_device()

    # ── health counts ────────────────────────────────────────────────────────
    def test_zero_alarm_counts_are_written_not_skipped(self):
        """0 is a legitimate, common value here (most access terminals report
        no alarm I/O) — a truthiness check would silently drop it."""
        from unittest.mock import patch
        with patch.object(type(self.device), '_get_isapi') as get_api:
            fake_api = get_api.return_value
            fake_api.__enter__ = lambda self_=None: fake_api
            fake_api.__exit__ = lambda *a: False
            fake_api.test_connection.return_value = {
                'model': 'DS-K1T320EFWX', 'firmware_version': 'V3.5.2',
                'serial_number': 'X1', 'mac_address': 'aa:bb:cc:dd:ee:ff',
                'door_num': 1, 'alarm_out_num': 0, 'alarm_in_num': 0,
            }
            fake_api.capabilities.return_value = {}
            fake_api.supports.return_value = False
            fake_api.device_time.return_value = (None, '', None)
            self.device.action_test_connection()
        self.assertEqual(self.device.door_num, 1)
        self.assertEqual(self.device.alarm_out_num, 0)
        self.assertEqual(self.device.alarm_in_num, 0)
