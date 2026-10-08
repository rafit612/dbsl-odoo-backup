# -*- coding: utf-8 -*-
"""Today's facts for one person, and lateness by the database's own rules."""
import json
from datetime import date, datetime, time, timedelta

import pytz

from odoo.tests.common import HttpCase, tagged

from ..controllers._lateness import installed_suite

PASSWORD = 'KormiToday#2026'


@tagged('post_install', '-at_install')
class TestAttendanceToday(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        cls.user = Users.create({
            'name': 'kormi.today@example.com', 'login': 'kormi.today@example.com',
            'password': PASSWORD, 'email': 'kormi.today@example.com',
            'tz': 'Asia/Dhaka',
            field: [(6, 0, [cls.env.ref('base.group_user').id])],
        })
        # A schedule with a known start every day, in the employee's own
        # zone, so "late" has one meaning whatever day the tests run.
        calendar_vals = {
            'name': 'Kormi today 09:00',
            'attendance_ids': [(5, 0, 0)] + [
                (0, 0, {'dayofweek': str(d), 'hour_from': 9, 'hour_to': 17})
                for d in range(7)],
        }
        # Lines had a required name until Odoo 20 dropped the field.
        if 'name' in cls.env['resource.calendar.attendance']._fields:
            for _, _, line in calendar_vals['attendance_ids'][1:]:
                line['name'] = 'Day %s' % line['dayofweek']
        # Odoo 20 removed resource.calendar.tz; the employee's zone applies.
        if 'tz' in cls.env['resource.calendar']._fields:
            calendar_vals['tz'] = 'Asia/Dhaka'
        cls.calendar = cls.env['resource.calendar'].create(calendar_vals)
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Kormi Today Employee', 'user_id': cls.user.id,
            'tz': 'Asia/Dhaka', 'resource_calendar_id': cls.calendar.id,
        })
        cls.tz = pytz.timezone('Asia/Dhaka')

    def _call(self, route):
        self.authenticate(self.user.login, PASSWORD)
        response = self.url_open(
            '/kormi/api/v1%s' % route, data=json.dumps({'params': {}}),
            headers={'Content-Type': 'application/json'})
        return response.json().get('result') or {}

    def _at(self, hour, minute=0):
        """Today at hour:minute in Dhaka, as naive UTC for hr.attendance."""
        today = datetime.now(self.tz).date()
        local = self.tz.localize(datetime.combine(today, time(hour, minute)))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def test_nothing_yet_is_neither_late_nor_checked_in(self):
        result = self._call('/attendance/today')
        self.assertTrue(result.get('success'), result)
        data = result['data']
        self.assertFalse(data['checked_in'])
        self.assertIsNone(data['first_check_in'])
        self.assertIsNone(data['last_check_out'])
        self.assertFalse(data['late']['is_late'],
                         'not having arrived is absent, not late')
        self.assertEqual(data['late']['scheduled_start'], '09:00')

    def test_first_check_in_and_last_check_out_of_the_day(self):
        Att = self.env['hr.attendance'].sudo()
        Att.create({'employee_id': self.employee.id,
                    'check_in': self._at(8, 55), 'check_out': self._at(12, 0)})
        Att.create({'employee_id': self.employee.id,
                    'check_in': self._at(13, 0), 'check_out': self._at(17, 30)})
        data = self._call('/attendance/today')['data']
        self.assertEqual(data['first_check_in'],
                         self._at(8, 55).strftime('%Y-%m-%d %H:%M:%S'))
        self.assertEqual(data['last_check_out'],
                         self._at(17, 30).strftime('%Y-%m-%d %H:%M:%S'))
        self.assertFalse(data['checked_in'])

    def test_while_checked_in_there_is_no_end_of_day_yet(self):
        Att = self.env['hr.attendance'].sudo()
        Att.create({'employee_id': self.employee.id,
                    'check_in': self._at(8, 55), 'check_out': self._at(12, 0)})
        # Still inside after lunch: the morning's check-out is not the end
        # of the day and must not be shown as one. The open record must not
        # start in the future, or Odoo refuses it.
        now_local = datetime.now(self.tz)
        if now_local.hour < 13:
            self.skipTest('needs the afternoon to have started in Dhaka')
        Att.create({'employee_id': self.employee.id, 'check_in': self._at(13, 0)})
        data = self._call('/attendance/today')['data']
        self.assertTrue(data['checked_in'])
        self.assertIsNone(data['last_check_out'])

    def test_lateness_follows_the_rules_in_force(self):
        self.env['hr.attendance'].sudo().create({
            'employee_id': self.employee.id,
            'check_in': self._at(9, 40), 'check_out': self._at(17, 0)})
        late = self._call('/attendance/today')['data']['late']
        suite = installed_suite(self.env)
        if suite:
            self.assertEqual(late['source'], suite[0])
        else:
            self.assertEqual(late['source'], 'odoo')
        self.assertTrue(late['checked_in'])
        self.assertEqual(late['late_minutes'], 40)
        self.assertEqual(
            late['counted_minutes'],
            max(0, 40 - late['tolerance_minutes']))
        self.assertEqual(late['is_late'], late['counted_minutes'] > 0)

    def test_on_time_is_not_late(self):
        self.env['hr.attendance'].sudo().create({
            'employee_id': self.employee.id,
            'check_in': self._at(8, 50), 'check_out': self._at(17, 0)})
        late = self._call('/attendance/today')['data']['late']
        self.assertFalse(late['is_late'])
        self.assertEqual(late['late_minutes'], 0)

    def test_next_day_off_says_whether_it_is_a_holiday(self):
        today = datetime.now(self.tz).date()
        day = today + timedelta(days=3)
        # The database may already have public holidays sooner than ours; the
        # route rightly reports the nearest. Inside the test transaction, so
        # nothing real is lost.
        self.env['resource.calendar.leaves'].sudo().search(
            [('resource_id', '=', False)]).unlink()
        # Given as local times, the way Odoo's own holiday form sends them:
        # creating a public holiday converts from the calendar's zone to UTC
        # itself, so passing UTC here would shift it a day earlier.
        self.env['resource.calendar.leaves'].sudo().create({
            'name': 'Kormi Test Holiday',
            'calendar_id': self.calendar.id,
            'date_from': datetime.combine(day, time.min),
            'date_to': datetime.combine(day, time(23, 59)),
        })
        nxt = self._call('/attendance/today')['data']['next_off']
        self.assertIsNotNone(nxt)
        self.assertEqual(nxt['kind'], 'holiday')
        self.assertEqual(nxt['name'], 'Kormi Test Holiday')
        self.assertEqual(nxt['date_from'], day.isoformat())
        self.assertEqual(nxt['days_until'], 3)

    def test_a_user_with_no_employee_is_told_so(self):
        field = 'group_ids' if 'group_ids' in self.env['res.users']._fields else 'groups_id'
        lonely = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'kormi.today.nobody@example.com',
            'login': 'kormi.today.nobody@example.com', 'password': PASSWORD,
            field: [(6, 0, [self.env.ref('base.group_user').id])],
        })
        self.authenticate(lonely.login, PASSWORD)
        response = self.url_open(
            '/kormi/api/v1/attendance/today', data=json.dumps({'params': {}}),
            headers={'Content-Type': 'application/json'})
        result = response.json().get('result') or {}
        self.assertFalse(result.get('success'))
        self.assertEqual(result.get('error'), 'no_employee')

    def test_team_late_count_uses_the_same_rules(self):
        self.env['hr.attendance'].sudo().create({
            'employee_id': self.employee.id,
            'check_in': self._at(9, 40), 'check_out': self._at(17, 0)})
        own = self._call('/attendance/today')['data']['late']
        team = self._call('/workforce/late_today')
        self.assertTrue(team.get('success'), team)
        mine = [r for r in team['data']['employees']
                if r['employee_id'] == self.employee.id]
        if own['is_late']:
            self.assertEqual(len(mine), 1)
            self.assertEqual(mine[0]['minutes'], own['counted_minutes'])
        else:
            self.assertEqual(mine, [])
