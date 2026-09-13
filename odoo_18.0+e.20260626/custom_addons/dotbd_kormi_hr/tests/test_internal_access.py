# -*- coding: utf-8 -*-
"""Internal users: what they see follows their own Odoo groups.

An internal user has no Kormi grant. Before `_internal_access` the app gave
every internal user the same treatment, so an Attendance Officer or a Time Off
Officer could not reach their team, and an HR Officer saw Approvals without
Time Off rights. These tests pin the mapping from groups to screens.

Assertions that depend on Odoo's group implications (which differ between
18.0, 19.0 and 19.5) are written against `has_group`, not hard-coded.
"""
import json

from odoo.tests.common import HttpCase, tagged

from odoo.addons.dotbd_kormi_hr.controllers.auth import _internal_access

PASSWORD = 'KormiInternal#2026'


@tagged('post_install', '-at_install')
class TestInternalAccess(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.groups_field = ('group_ids' if 'group_ids' in cls.env['res.users']._fields
                            else 'groups_id')
        cls.Users = cls.env['res.users'].with_context(no_reset_password=True)

    def _user(self, login, *xmlids):
        groups = [self.env.ref('base.group_user').id]
        groups += [self.env.ref(x).id for x in xmlids]
        return self.Users.create({
            'name': login, 'login': login, 'password': PASSWORD,
            self.groups_field: [(6, 0, groups)],
        })

    @staticmethod
    def _access(user):
        # No ZKTeco/Hikvision suite groups in play: only Odoo's own groups.
        return _internal_access(user, lambda name: False)

    def test_plain_employee_gets_self_service_only(self):
        a = self._access(self._user('kormi.int.emp@example.com'))
        self.assertFalse(a['is_manager'])
        self.assertFalse(a['can_view_team'])
        self.assertFalse(a['can_view_team_attendance'])
        self.assertFalse(a['can_approve_leave'])
        self.assertTrue(a['can_view_attendance'])
        self.assertTrue(a['can_checkin_mobile'])

    def test_attendance_officer_reaches_team_attendance(self):
        user = self._user('kormi.int.att@example.com',
                          'hr_attendance.group_hr_attendance_officer')
        a = self._access(user)
        self.assertTrue(a['can_view_team_attendance'])
        self.assertTrue(a['can_edit_attendance'])
        self.assertTrue(a['is_manager'])
        self.assertEqual(a['can_view_team'], user.has_group('hr.group_hr_user'))

    def test_time_off_officer_reaches_approvals(self):
        user = self._user('kormi.int.leave@example.com',
                          'hr_holidays.group_hr_holidays_user')
        a = self._access(user)
        self.assertTrue(a['can_approve_leave'])
        self.assertTrue(a['is_manager'])

    def test_hr_officer_reaches_directory(self):
        user = self._user('kormi.int.hr@example.com', 'hr.group_hr_user')
        a = self._access(user)
        self.assertTrue(a['can_view_team'])
        self.assertTrue(a['can_manage_employees'])
        self.assertTrue(a['is_manager'])
        # Approvals only when Odoo itself gives Time Off rights.
        self.assertEqual(a['can_approve_leave'], any(
            user.has_group(x) for x in (
                'hr_holidays.group_hr_holidays_responsible',
                'hr_holidays.group_hr_holidays_user',
                'hr_holidays.group_hr_holidays_manager')))

    def _capabilities(self):
        response = self.url_open(
            '/kormi/api/v1/capabilities',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {}}),
            headers={'Content-Type': 'application/json'},
        )
        result = response.json().get('result') or {}
        return result.get('data', result)

    def test_endpoint_sends_access_to_internal_users(self):
        self._user('kormi.int.ep@example.com',
                   'hr_attendance.group_hr_attendance_officer')
        self.authenticate('kormi.int.ep@example.com', PASSWORD)
        data = self._capabilities()
        self.assertEqual(data.get('plane'), 'internal')
        self.assertTrue((data.get('access') or {}).get('is_manager'), data)
        self.assertIsNone(data.get('grant'))

    def test_endpoint_sends_no_access_to_portal_users(self):
        self.Users.create({
            'name': 'Kormi Int Portal', 'login': 'kormi.int.portal@example.com',
            'password': PASSWORD,
            self.groups_field: [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        self.authenticate('kormi.int.portal@example.com', PASSWORD)
        data = self._capabilities()
        self.assertEqual(data.get('plane'), 'portal')
        self.assertIsNone(data.get('access'))
