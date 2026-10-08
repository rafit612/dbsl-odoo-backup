# -*- coding: utf-8 -*-
"""The Overview status board: everyone in the right bucket for today."""
import json
from datetime import datetime, time, timedelta

import pytz

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiBoard#2026'


@tagged('post_install', '-at_install')
class TestBoard(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        admin = cls.env.ref('hr_attendance.group_hr_attendance_manager',
                            raise_if_not_found=False)
        cls.manager = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'kormi.board@example.com', 'login': 'kormi.board@example.com',
            'password': PASSWORD, 'tz': 'UTC',
            field: [(6, 0, [cls.env.ref('base.group_user').id]
                     + ([admin.id] if admin else []))],
        })
        # Due in round the clock, every day, so "scheduled" holds whenever
        # the tests run.
        vals = {'name': 'Kormi board all day', 'attendance_ids': [(5, 0, 0)] + [
            (0, 0, {'dayofweek': str(d), 'hour_from': 0, 'hour_to': 23.99})
            for d in range(7)]}
        if 'name' in cls.env['resource.calendar.attendance']._fields:
            for _, _, line in vals['attendance_ids'][1:]:
                line['name'] = 'Day %s' % line['dayofweek']
        if 'tz' in cls.env['resource.calendar']._fields:
            vals['tz'] = 'UTC'
        cls.calendar = cls.env['resource.calendar'].create(vals)

        def emp(name):
            return cls.env['hr.employee'].create({
                'name': name, 'tz': 'UTC', 'resource_calendar_id': cls.calendar.id})
        cls.absent = emp('Kormi Board Absent')
        cls.present = emp('Kormi Board Present')
        cls.on_break = emp('Kormi Board Break')

    def _board(self):
        self.authenticate(self.manager.login, PASSWORD)
        response = self.url_open(
            '/kormi/api/v1/workforce/board', data=json.dumps({'params': {}}),
            headers={'Content-Type': 'application/json'})
        return response.json().get('result') or {}

    def _where(self, data, employee):
        for bucket in data['buckets']:
            if any(p['id'] == employee.id for p in bucket['people']):
                return bucket['key']
        return None

    def test_buckets_and_shape(self):
        now = datetime.utcnow().replace(microsecond=0)
        midnight = datetime.combine(now.date(), time.min)
        if now - midnight < timedelta(minutes=20):
            self.skipTest('too close to midnight UTC to stage a day')
        Att = self.env['hr.attendance'].sudo()
        Att.create({'employee_id': self.present.id,
                    'check_in': now - timedelta(minutes=10)})
        Att.create({'employee_id': self.on_break.id,
                    'check_in': now - timedelta(minutes=15),
                    'check_out': now - timedelta(minutes=5)})

        result = self._board()
        self.assertTrue(result.get('success'), result)
        data = result['data']
        keys = [b['key'] for b in data['buckets']]
        self.assertEqual(keys, ['not_in', 'in', 'break', 'back', 'out',
                                'leave', 'overtime_in', 'overtime_out'])
        self.assertEqual(self._where(data, self.absent), 'not_in')
        self.assertEqual(self._where(data, self.present), 'in')
        self.assertEqual(self._where(data, self.on_break), 'break')

        person = next(p for b in data['buckets'] for p in b['people']
                      if p['id'] == self.present.id)
        # UTC-marked, so the phone does not read it as local time.
        self.assertTrue(person['since'].endswith('+00:00'), person['since'])
        self.assertIsInstance(data['trends'], list)
        self.assertIsInstance(data['week'], list)

    def test_second_stint_is_after_break(self):
        now = datetime.utcnow().replace(microsecond=0)
        if now - datetime.combine(now.date(), time.min) < timedelta(minutes=30):
            self.skipTest('too close to midnight UTC to stage a day')
        Att = self.env['hr.attendance'].sudo()
        Att.create({'employee_id': self.on_break.id,
                    'check_in': now - timedelta(minutes=25),
                    'check_out': now - timedelta(minutes=15)})
        Att.create({'employee_id': self.on_break.id,
                    'check_in': now - timedelta(minutes=5)})
        self.assertEqual(self._where(self._board()['data'], self.on_break), 'back')
