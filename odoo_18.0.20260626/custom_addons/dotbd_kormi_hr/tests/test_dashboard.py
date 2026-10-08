# -*- coding: utf-8 -*-
"""The manager Overview's numbers for external (portal) managers: their
team only, read only."""
import json
from datetime import datetime, time, timedelta

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiDash#2026'


@tagged('post_install', '-at_install')
class TestDashboardSummary(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        portal_group = cls.env.ref('base.group_portal').id
        cls.portal = Users.create({'name': 'Dash Portal', 'login': 'kormi.dash.portal@example.com',
                                   'password': PASSWORD, 'tz': 'UTC', field: [(6, 0, [portal_group])]})
        cls.stranger = Users.create({'name': 'Dash Nobody', 'login': 'kormi.dash.nobody@example.com',
                                     'password': PASSWORD, field: [(6, 0, [portal_group])]})
        Emp = cls.env['hr.employee']
        cls.boss = Emp.create({'name': 'Dash Boss', 'tz': 'UTC'})
        cls.worker = Emp.create({'name': 'Dash Worker', 'tz': 'UTC', 'parent_id': cls.boss.id})
        cls.outsider = Emp.create({'name': 'Dash Outsider', 'tz': 'UTC'})
        cls.env['kormi.access.grant'].create({
            'user_id': cls.portal.id, 'employee_id': cls.boss.id, 'role': 'manager_read',
            'scope_type': 'team', 'can_view_team': True, 'can_view_attendance': True})

    def _summary(self, user):
        self.authenticate(user.login, PASSWORD)
        response = self.url_open('/kormi/api/v1/dashboard/summary',
                                 data=json.dumps({'params': {}}),
                                 headers={'Content-Type': 'application/json'})
        return response.json().get('result') or {}

    def test_team_only(self):
        now = datetime.utcnow().replace(microsecond=0)
        if now - datetime.combine(now.date(), time.min) < timedelta(minutes=10):
            self.skipTest('too close to midnight UTC to stage a day')
        Att = self.env['hr.attendance'].sudo()
        Att.create({'employee_id': self.worker.id, 'check_in': now - timedelta(minutes=5)})
        Att.create({'employee_id': self.outsider.id, 'check_in': now - timedelta(minutes=5)})
        data = self._summary(self.portal)['data']
        self.assertEqual(data['employees'], 2, 'the boss and their report')
        self.assertEqual(data['present'], 1, 'the outsider is not counted')
        self.assertTrue(data['read_only'])
        self.assertEqual(data['user']['employee_id'], self.boss.id)

    def test_no_grant_is_refused(self):
        self.assertEqual(self._summary(self.stranger).get('error'), 'access_denied')
