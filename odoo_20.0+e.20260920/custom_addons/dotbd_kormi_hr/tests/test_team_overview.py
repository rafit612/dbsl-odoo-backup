# -*- coding: utf-8 -*-
"""The Team tab's summary: departments, employment status, gender."""
import json

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiTeam#2026'


@tagged('post_install', '-at_install')
class TestTeamOverview(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        cls.manager = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'kormi.team@example.com', 'login': 'kormi.team@example.com',
            'password': PASSWORD,
            field: [(6, 0, [cls.env.ref('base.group_user').id,
                            cls.env.ref('hr.group_hr_user').id])],
        })
        cls.dept = cls.env['hr.department'].create({'name': 'Kormi Team Dept'})
        Emp = cls.env['hr.employee']
        gender = next((f for f in ('sex', 'gender') if f in Emp._fields), None)
        cls.people = Emp.browse()
        for name, g in (('Kormi Team A', 'female'), ('Kormi Team B', 'male')):
            vals = {'name': name, 'department_id': cls.dept.id}
            if gender:
                vals[gender] = g
            cls.people |= Emp.create(vals)

    def _overview(self):
        self.authenticate(self.manager.login, PASSWORD)
        response = self.url_open(
            '/kormi/api/v1/team/overview', data=json.dumps({'params': {}}),
            headers={'Content-Type': 'application/json'})
        return response.json().get('result') or {}

    def test_shape_and_counts(self):
        result = self._overview()
        self.assertTrue(result.get('success'), result)
        data = result['data']
        dept = next(d for d in data['departments'] if d['id'] == self.dept.id)
        self.assertEqual(dept['count'], 2)
        self.assertEqual(sorted(p['id'] for p in dept['people']),
                         sorted(self.people.ids))
        self.assertEqual(sum(d['count'] for d in data['departments']), data['total'])
        if data['gender'] is not None:
            self.assertEqual(sum(g['count'] for g in data['gender']), data['total'])
            labels = {g['label'] for g in data['gender']}
            self.assertTrue({'Female', 'Male'} <= labels, labels)
        if data['employment'] is not None:
            self.assertEqual(sum(e['count'] for e in data['employment']), data['total'])
