# -*- coding: utf-8 -*-
"""Attendance map endpoint: scope and payload."""
import json
from datetime import datetime, timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiGeo#2026'


@tagged('post_install', '-at_install')
class TestGeoOverview(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        Emp = cls.env['hr.employee']
        cls.portal = Users.create({'name': 'Kormi Geo Portal', 'login': 'kormi.geo.portal@example.com',
                                   'password': PASSWORD, field: [(6, 0, [cls.env.ref('base.group_portal').id])]})
        cls.officer = Users.create({'name': 'Kormi Geo Officer', 'login': 'kormi.geo.officer@example.com',
                                    'password': PASSWORD, field: [(6, 0, [
                                        cls.env.ref('base.group_user').id,
                                        cls.env.ref('hr_attendance.group_hr_attendance_officer').id])]})
        cls.boss = Emp.create({'name': 'Kormi Geo Boss'})
        cls.report = Emp.create({'name': 'Kormi Geo Report', 'parent_id': cls.boss.id})
        cls.stranger = Emp.create({'name': 'Kormi Geo Stranger'})
        cls.officer_emp = Emp.create({'name': 'Kormi Geo Officer Emp', 'user_id': cls.officer.id})
        if 'attendance_manager_id' in Emp._fields:
            cls.report.attendance_manager_id = cls.officer
        cls.site = cls.env['kormi.site'].create({'name': 'Kormi Geo HQ', 'latitude': 23.8103,
                                                 'longitude': 90.4125, 'radius': 200})
        now = fields.Datetime.now()
        Att = cls.env['hr.attendance']
        for emp in (cls.boss, cls.report, cls.stranger):
            Att.create({'employee_id': emp.id, 'check_in': now - timedelta(hours=2),
                        'check_out': now - timedelta(hours=1)})

    def _grant(self, **vals):
        base = {'user_id': self.portal.id, 'employee_id': self.boss.id}
        base.update(vals)
        return self.env['kormi.access.grant'].create(base)

    def _overview(self, login, team=False):
        self.authenticate(login, PASSWORD)
        response = self.url_open('/kormi/api/v1/geo/overview', data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': {'team': team}}),
            headers={'Content-Type': 'application/json'})
        body = response.json()
        result = body.get('result') or {}
        # Show the whole reply on failure: a JSON-RPC error has no 'result'.
        self.assertTrue(result.get('success'), body)
        return result['data']

    def test_portal_own_points_only(self):
        self._grant(scope_type='team', can_view_team=True)
        data = self._overview(self.portal.login)
        self.assertEqual({p['employee_id'] for p in data['points']}, {self.boss.id})
        self.assertIn(self.site.id, [f['id'] for f in data['fences']])

    def test_portal_team_excludes_strangers(self):
        self._grant(scope_type='team', can_view_team=True)
        ids = {p['employee_id'] for p in self._overview(self.portal.login, team=True)['points']}
        self.assertIn(self.report.id, ids)
        self.assertNotIn(self.stranger.id, ids)

    def test_internal_officer_sees_managed_team(self):
        ids = {p['employee_id'] for p in self._overview(self.officer.login, team=True)['points']}
        self.assertNotIn(self.stranger.id, ids)
        if 'attendance_manager_id' in self.env['hr.employee']._fields:
            self.assertIn(self.report.id, ids)
