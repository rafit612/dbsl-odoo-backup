# -*- coding: utf-8 -*-
"""Offline check-in / check-out: queued on the phone, sent when back online."""
import json
from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiOffline#2026'


@tagged('post_install', '-at_install')
class TestOfflineSync(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        cls.user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Kormi Offline', 'login': 'kormi.offline', 'password': PASSWORD,
            'email': 'kormi.offline@example.com',
            field: [(6, 0, [cls.env.ref('base.group_user').id])]})
        cls.emp = cls.env['hr.employee'].create({
            'name': 'Kormi Offline Employee', 'user_id': cls.user.id, 'tz': 'Asia/Dhaka'})
        cls.cfg = cls.env['kormi.config'].get_singleton()
        cls.cfg.write({'offline_punch_enabled': True, 'offline_punch_max_hours': 72,
                       'geofence_enabled': False, 'mobile_checkin_enabled': True})

    def _sync(self, punches):
        self.authenticate(self.user.login, PASSWORD)
        body = self.url_open('/kormi/api/v1/attendance/offline_sync', data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': {'punches': punches}}),
            headers={'Content-Type': 'application/json'}).json()
        return body.get('result') or body

    def _t(self, hours_ago):
        return fields.Datetime.to_string(fields.Datetime.now() - timedelta(hours=hours_ago))

    def _punch(self, ref, action, hours_ago, **extra):
        return dict({'client_ref': ref, 'action': action, 'device_time': self._t(hours_ago)}, **extra)

    def test_check_in_and_out_are_recorded_and_marked(self):
        res = self._sync([
            # Sent out of order: the server applies oldest first.
            self._punch('out-1', 'check_out', 1, gps='unavailable'),
            self._punch('in-1', 'check_in', 3, latitude=23.81, longitude=90.41),
        ])['data']['results']
        self.assertEqual([r['status'] for r in res], ['applied', 'applied'], res)
        att = self.env['hr.attendance'].search([('employee_id', '=', self.emp.id)])
        self.assertEqual(len(att), 1)
        self.assertTrue(att.kormi_in_offline and att.kormi_out_offline and att.kormi_offline)
        self.assertEqual(att.kormi_source, 'mobile_offline')
        self.assertEqual((att.kormi_in_gps, att.kormi_out_gps), ('ok', 'unavailable'))
        self.assertTrue(att.kormi_in_synced_at and att.kormi_out_synced_at)
        # Two hours on the clock. Odoo 19+ takes the schedule's lunch break
        # out of worked_hours when the window crosses it, so depending on the
        # hour the suite runs this reads 2.0 or a little less — both prove the
        # punches were applied oldest first (reversed, it would be negative).
        self.assertGreater(att.worked_hours, 0.9)
        self.assertLessEqual(att.worked_hours, 2.05)
        self.assertAlmostEqual(
            (att.check_out - att.check_in).total_seconds() / 3600, 2.0, delta=0.05)
        self.assertIn('recorded offline', att.kormi_offline_note)
        self.assertIn('no GPS fix', att.kormi_offline_note)

    def test_retry_is_not_recorded_twice(self):
        punch = self._punch('in-dup', 'check_in', 2)
        self.assertEqual(self._sync([punch])['data']['results'][0]['status'], 'applied')
        self.assertEqual(self._sync([punch])['data']['results'][0]['status'], 'duplicate')
        self.assertEqual(self.env['hr.attendance'].search_count([('employee_id', '=', self.emp.id)]), 1)

    def test_bad_times_are_refused(self):
        res = self._sync([self._punch('future', 'check_in', -1),
                          self._punch('old', 'check_in', 100)])['data']['results']
        self.assertEqual({r['status'] for r in res}, {'refused'})
        self.assertFalse(self.env['hr.attendance'].search_count([('employee_id', '=', self.emp.id)]))

    def test_state_rules(self):
        self._sync([self._punch('in-a', 'check_in', 5)])
        again = self._sync([self._punch('in-b', 'check_in', 4)])['data']['results'][0]
        self.assertEqual(again['status'], 'refused')
        self.assertIn('already checked in', again['message'])
        early = self._sync([self._punch('out-early', 'check_out', 6)])['data']['results'][0]
        self.assertEqual(early['status'], 'refused')

    def test_switched_off(self):
        self.cfg.offline_punch_enabled = False
        res = self._sync([self._punch('in-off', 'check_in', 1)])
        self.assertEqual(res.get('error'), 'offline_disabled')
