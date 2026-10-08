# -*- coding: utf-8 -*-
"""Internal team workdays follow ATTENDANCE rights; the workspace catalog works
for non-admin internal users.

Found on device: an Attendance Officer was told "You do not have access to
these workdays"; HR / Time Off officers without attendance rights were shown
every employee (all counted absent); and the HR workspace showed an
AccessError traceback because non-admins may not read ir.actions.act_window.
"""
import json

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiTeam#2026'


@tagged('post_install', '-at_install')
class TestInternalTeamScope(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, *xmlids):
            groups = [cls.env.ref('base.group_user').id] + [cls.env.ref(x).id for x in xmlids]
            return Users.create({'name': login, 'login': login, 'password': PASSWORD,
                                 field: [(6, 0, groups)]})

        cls.officer = user('kormi.team.officer@example.com',
                           'hr_attendance.group_hr_attendance_officer')
        cls.hr_only = user('kormi.team.hr@example.com', 'hr.group_hr_user')
        Emp = cls.env['hr.employee']
        cls.officer_emp = Emp.create({'name': 'Kormi Team Officer', 'user_id': cls.officer.id})
        cls.hr_emp = Emp.create({'name': 'Kormi Team HR', 'user_id': cls.hr_only.id})
        cls.managed = Emp.create({'name': 'Kormi Team Managed'})
        if 'attendance_manager_id' in Emp._fields:
            cls.managed.attendance_manager_id = cls.officer
        cls.stranger = Emp.create({'name': 'Kormi Team Stranger'})

    def _call(self, path, params=None):
        response = self.url_open(path, data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': params or {}}),
            headers={'Content-Type': 'application/json'})
        return response.json().get('result') or response.json().get('error')

    def _team(self, login):
        self.authenticate(login, PASSWORD)
        result = self._call('/kormi/api/v1/workforce/live', {'team': True})
        self.assertTrue(result.get('success'), result)
        return {r['employee_id'] for r in result['data']['records']}

    def test_attendance_officer_sees_managed_team(self):
        ids = self._team(self.officer.login)
        self.assertIn(self.officer_emp.id, ids)
        if 'attendance_manager_id' in self.env['hr.employee']._fields:
            self.assertIn(self.managed.id, ids)
        self.assertNotIn(self.stranger.id, ids)

    def test_no_attendance_rights_means_only_self(self):
        has_attendance = any(self.hr_only.has_group(x) for x in (
            'hr_attendance.group_hr_attendance_officer',
            'hr_attendance.group_hr_attendance_manager'))
        ids = self._team(self.hr_only.login)
        if not has_attendance:
            self.assertEqual(ids, {self.hr_emp.id})

    def test_catalog_loads_for_non_admin(self):
        self.authenticate(self.officer.login, PASSWORD)
        result = self._call('/kormi/api/v1/workspaces/catalog')
        self.assertTrue(result.get('success'), result)
