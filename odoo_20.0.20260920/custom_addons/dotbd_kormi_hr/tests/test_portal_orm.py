# -*- coding: utf-8 -*-
"""The read-only ORM window for external managers: their team only, reads
only, no probing of hidden fields."""
import json
from datetime import datetime, timedelta

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiOrm#2026'


@tagged('post_install', '-at_install')
class TestPortalOrm(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        cls.portal = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Orm Portal', 'login': 'kormi.orm.portal@example.com', 'password': PASSWORD,
            field: [(6, 0, [cls.env.ref('base.group_portal').id])]})
        Emp = cls.env['hr.employee']
        cls.boss = Emp.create({'name': 'Orm Boss'})
        cls.worker = Emp.create({'name': 'Orm Worker', 'parent_id': cls.boss.id})
        cls.outsider = Emp.create({'name': 'Orm Outsider'})
        cls.grant = cls.env['kormi.access.grant'].create({
            'user_id': cls.portal.id, 'employee_id': cls.boss.id, 'role': 'manager_read',
            'scope_type': 'team', 'can_view_team': True, 'can_view_attendance': True,
            'can_view_leave': True})
        Att = cls.env['hr.attendance'].sudo()
        start = datetime.now().replace(microsecond=0) - timedelta(days=2)
        for emp in (cls.worker, cls.outsider):
            Att.create({'employee_id': emp.id, 'check_in': start,
                        'check_out': start + timedelta(hours=8)})

    def orm(self, model, method, args=None, **kwargs):
        self.authenticate(self.portal.login, PASSWORD)
        response = self.url_open('/kormi/api/v1/portal/orm', data=json.dumps({'params': {
            'model': model, 'method': method, 'args': args or [], 'kwargs': kwargs}}),
            headers={'Content-Type': 'application/json'})
        return response.json().get('result') or {}

    def test_team_only(self):
        rows = self.orm('hr.attendance', 'search_read', [[]], fields=['employee_id', 'check_in'])
        ids = {r['employee_id'][0] for r in rows['data']['result']}
        self.assertIn(self.worker.id, ids)
        self.assertNotIn(self.outsider.id, ids)
        count = self.orm('hr.attendance', 'search_count', [[('employee_id', '=', self.outsider.id)]])
        self.assertEqual(count['data']['result'], 0)

    def test_my_filters_mean_the_grant_employee(self):
        # The app's "My team" filter: the boss's reports, not "nobody".
        rows = self.orm('hr.attendance', 'search_read',
                        [[('employee_id.parent_id.user_id', '=', self.portal.id)]],
                        fields=['employee_id'])
        self.assertEqual({r['employee_id'][0] for r in rows['data']['result']},
                         {self.worker.id})

    def test_hidden_fields_never_shown_or_filtered(self):
        rows = self.orm('hr.attendance', 'search_read', [[]], fields=['employee_id', 'create_uid'])
        self.assertNotIn('create_uid', rows['data']['result'][0])
        probe = self.orm('hr.attendance', 'search_read',
                         [[('employee_id.private_street', '!=', False)]], fields=['id'])
        self.assertEqual(probe.get('error'), 'bad_request')

    def test_reads_only(self):
        for method in ('write', 'create', 'unlink', 'action_approve'):
            self.assertEqual(self.orm('hr.attendance', method, [[1], {}]).get('error'),
                             'read_only', method)
        self.assertEqual(self.orm('res.partner', 'search_read', [[]]).get('error'),
                         'not_available')

    def test_switch_off_closes_it(self):
        self.grant.can_view_leave = False
        self.assertEqual(self.orm('hr.leave', 'search_read', [[]]).get('error'), 'access_denied')
        self.assertIn('result', self.orm('hr.department', 'search_read', [[]], fields=['name'])['data'])
