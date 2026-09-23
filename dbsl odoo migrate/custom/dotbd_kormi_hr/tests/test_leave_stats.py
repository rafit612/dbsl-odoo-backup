# -*- coding: utf-8 -*-
"""Time-off statistics on Approvals: who may see them, and for whom."""
import json
from datetime import date, timedelta

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiStats#2026'


@tagged('post_install', '-at_install')
class TestLeaveStats(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, *groups):
            ids = [cls.env.ref(g).id for g in groups]
            # 19.5 only lets a Time Off group create leaves; 18/19 have no such group.
            leave_employee = cls.env.ref('hr_holidays.group_hr_holidays_employee', raise_if_not_found=False)
            if leave_employee and 'base.group_user' in groups:
                ids.append(leave_employee.id)
            return Users.create({'name': login, 'login': login, 'password': PASSWORD,
                                 'email': login, field: [(6, 0, ids)]})

        cls.officer = user('kormi.stats.officer@example.com', 'base.group_user',
                           'hr_holidays.group_hr_holidays_user')
        cls.responsible = user('kormi.stats.responsible@example.com', 'base.group_user',
                               'hr_holidays.group_hr_holidays_responsible')
        cls.plain = user('kormi.stats.plain@example.com', 'base.group_user')
        cls.portal_manager = user('kormi.stats.manager@example.com', 'base.group_portal')
        cls.portal_employee = user('kormi.stats.employee@example.com', 'base.group_portal')

        Emp = cls.env['hr.employee']
        cls.dept = cls.env['hr.department'].create({'name': 'Kormi Stats Dept'})
        cls.boss = Emp.create({'name': 'Kormi Stats Boss', 'department_id': cls.dept.id})
        cls.staff = Emp.create({'name': 'Kormi Stats Staff', 'parent_id': cls.boss.id,
                                'department_id': cls.dept.id,
                                'leave_manager_id': cls.responsible.id})
        cls.stranger = Emp.create({'name': 'Kormi Stats Stranger'})

        Grant = cls.env['kormi.access.grant']
        Grant.create({'user_id': cls.portal_manager.id, 'employee_id': cls.boss.id,
                      'role': 'manager_read', 'scope_type': 'team', 'can_view_team': True})
        Grant.create({'user_id': cls.portal_employee.id, 'employee_id': cls.stranger.id,
                      'role': 'employee', 'scope_type': 'self'})

        # 19.5 moved leave types to hr.work.entry.type (field work_entry_type_id).
        Leave = cls.env['hr.leave']
        type_field = 'holiday_status_id' if 'holiday_status_id' in Leave._fields else 'work_entry_type_id'
        Type = cls.env[Leave._fields[type_field].comodel_name]
        vals = {'name': 'Kormi Stats Leave', 'leave_validation_type': 'no_validation'}
        req = Type._fields['requires_allocation']
        vals['requires_allocation'] = 'no' if req.type == 'selection' else False
        defaults = Type.default_get(list(Type._fields))
        for name, fld in Type._fields.items():  # e.g. 19.5's required `code`
            if not fld.required or name in vals or defaults.get(name) not in (None, False) \
                    or fld.compute or fld.related:
                continue
            if fld.type == 'char':
                vals[name] = 'KSTATS'
            elif fld.type == 'selection':
                vals[name] = fld._description_selection(cls.env)[0][0]
            elif fld.type == 'many2one':
                vals[name] = cls.env[fld.comodel_name].search([], limit=1).id
        leave_type = Type.create(vals)

        # Mondays well in the future: working days on the standard calendar.
        day = date.today() + timedelta(days=14)
        cls.monday = day + timedelta(days=(7 - day.weekday()) % 7)

        def leave(employee, start, end):
            return Leave.with_context(leave_skip_state_check=True).create({
                'employee_id': employee.id, type_field: leave_type.id,
                'request_date_from': start, 'request_date_to': end})

        # Staff: two approved days; stranger: one.
        cls.staff_leave = leave(cls.staff, cls.monday, cls.monday + timedelta(days=1))
        cls.stranger_leave = leave(cls.stranger, cls.monday, cls.monday)
        for rec in (cls.staff_leave, cls.stranger_leave):
            if rec.state != 'validate':
                rec.sudo().write({'state': 'validate'})
        cls.period = {'date_from': str(cls.monday - timedelta(days=7)),
                      'date_to': str(cls.monday + timedelta(days=7))}

    def _call(self, login, path='/kormi/api/v1/leave/stats', params=None):
        self.authenticate(login, PASSWORD)
        response = self.url_open(path, data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': params or {}}),
            headers={'Content-Type': 'application/json'})
        return response.json().get('result') or response.json().get('error')

    def _ranked(self, login, **params):
        result = self._call(login, params={**self.period, **params})
        self.assertTrue(result.get('success'), result)
        return result['data'], {r['employee_id']: r for r in result['data']['ranking']}

    def test_officer_sees_company_ranking(self):
        data, ranked = self._ranked(self.officer.login)
        self.assertEqual(data['scope'], 'company')
        self.assertIn(self.staff.id, ranked)
        self.assertIn(self.stranger.id, ranked)
        self.assertEqual(ranked[self.staff.id]['approved_days'], self.staff_leave.number_of_days)
        self.assertGreater(ranked[self.staff.id]['approved_days'],
                           ranked[self.stranger.id]['approved_days'])
        order = [r['employee_id'] for r in data['ranking']]
        self.assertLess(order.index(self.staff.id), order.index(self.stranger.id))
        self.assertGreaterEqual(data['totals']['approved_days'],
                                self.staff_leave.number_of_days + self.stranger_leave.number_of_days)
        self.assertTrue(data['by_type'])
        self.assertTrue(data['by_month'])

    def test_responsible_sees_only_their_employees(self):
        data, ranked = self._ranked(self.responsible.login)
        self.assertEqual(data['scope'], 'team')
        self.assertIn(self.staff.id, ranked)
        self.assertNotIn(self.stranger.id, ranked)

    def test_portal_manager_sees_only_grant_scope(self):
        data, ranked = self._ranked(self.portal_manager.login, sort='requests')
        self.assertEqual(data['scope'], 'grant')
        self.assertEqual(data['sort'], 'requests')
        self.assertIn(self.staff.id, ranked)
        self.assertNotIn(self.stranger.id, ranked)

    def test_without_access_is_refused(self):
        for login in (self.plain.login, self.portal_employee.login):
            result = self._call(login, params=self.period)
            self.assertFalse(result.get('success'), (login, result))
            self.assertEqual(result.get('error'), 'access_denied')

    def test_filters_narrow_the_scope(self):
        _, ranked = self._ranked(self.officer.login, employee_ids=[self.staff.id])
        self.assertEqual(set(ranked), {self.staff.id})
        _, ranked = self._ranked(self.officer.login, department_ids=[self.dept.id])
        self.assertIn(self.staff.id, ranked)
        self.assertNotIn(self.stranger.id, ranked)
        data, ranked = self._ranked(self.officer.login, leave_type_ids=[0])
        self.assertFalse(ranked)
        self.assertEqual(data['totals']['requests'], 0)

    def test_group_by(self):
        data, _ = self._ranked(self.officer.login, group_by='employee')
        self.assertEqual(data['group_by'], 'employee')
        keys = {g['key'] for g in data['groups']}
        self.assertIn(self.staff.id, keys)
        data, _ = self._ranked(self.officer.login, group_by='month')
        self.assertIn(self.monday.strftime('%Y-%m'), {g['key'] for g in data['groups']})
        data, _ = self._ranked(self.officer.login, group_by='nonsense')
        self.assertEqual(data['group_by'], 'leave_type')

    def test_portal_options_and_filters_stay_in_scope(self):
        data, ranked = self._ranked(self.portal_manager.login, with_options=True)
        people = {e['id'] for e in data['options']['employees']}
        self.assertIn(self.staff.id, people)
        self.assertNotIn(self.stranger.id, people)
        # Asking for someone outside the grant yields nothing, not their data.
        data, ranked = self._ranked(self.portal_manager.login, employee_ids=[self.stranger.id])
        self.assertFalse(ranked)
        self.assertEqual(data['totals']['employees_in_scope'], 0)

    def test_bad_period(self):
        result = self._call(self.officer.login, params={
            'date_from': self.period['date_to'], 'date_to': self.period['date_from']})
        self.assertEqual(result.get('error'), 'bad_period')

    def test_capabilities_flag(self):
        path = '/kormi/api/v1/capabilities'
        self.assertTrue(self._call(self.officer.login, path)['data']['access']['can_view_leave_stats'])
        self.assertTrue(self._call(self.responsible.login, path)['data']['access']['can_view_leave_stats'])
        self.assertFalse(self._call(self.plain.login, path)['data']['access']['can_view_leave_stats'])
        self.assertTrue(self._call(self.portal_manager.login, path)['data']['grant']['can_view_leave_stats'])
        self.assertFalse(self._call(self.portal_employee.login, path)['data']['grant']['can_view_leave_stats'])
