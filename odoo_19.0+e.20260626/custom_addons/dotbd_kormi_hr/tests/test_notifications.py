# -*- coding: utf-8 -*-
"""App notifications: leave request / decision events and holiday reminders."""
import json
from datetime import date, datetime, timedelta

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiNotify#2026'


@tagged('post_install', '-at_install')
class TestNotifications(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, *groups):
            email = login if '@' in login else '%s@example.com' % login
            ids = [cls.env.ref(g).id for g in groups]
            # 19.5 only lets a Time Off group create leaves; 18/19 have no such group.
            leave_employee = cls.env.ref('hr_holidays.group_hr_holidays_employee', raise_if_not_found=False)
            if leave_employee and 'base.group_user' in groups:
                ids.append(leave_employee.id)
            return Users.create({'name': login, 'login': login, 'password': PASSWORD, 'email': email,
                                 field: [(6, 0, ids)]})

        cls.boss_user = user('kormi.notify.boss', 'base.group_user',
                             'hr_holidays.group_hr_holidays_user')
        cls.staff_user = user('kormi.notify.staff', 'base.group_user')
        cls.portal_user = user('kormi.notify.portal@example.com', 'base.group_portal')
        Emp = cls.env['hr.employee']
        cls.dept = cls.env['hr.department'].create({'name': 'Kormi Notify Dept'})
        cls.other_dept = cls.env['hr.department'].create({'name': 'Kormi Notify Other'})
        cls.boss = Emp.create({'name': 'Kormi Notify Boss', 'user_id': cls.boss_user.id,
                               'department_id': cls.dept.id})
        cls.staff = Emp.create({'name': 'Kormi Notify Staff', 'user_id': cls.staff_user.id,
                                'parent_id': cls.boss.id, 'leave_manager_id': cls.boss_user.id,
                                'department_id': cls.dept.id, 'tz': 'Asia/Dhaka'})
        # A portal manager whose team (the boss's reports) covers the staff.
        cls.env['kormi.access.grant'].create({
            'user_id': cls.portal_user.id, 'employee_id': cls.boss.id,
            'scope_type': 'team', 'can_view_team': True, 'can_view_leave': True})
        # 19.5 moved leave types to hr.work.entry.type (field work_entry_type_id).
        Leave = cls.env['hr.leave']
        cls.type_field = 'holiday_status_id' if 'holiday_status_id' in Leave._fields else 'work_entry_type_id'
        Type = cls.env[Leave._fields[cls.type_field].comodel_name]
        vals = {'name': 'Kormi Notify Leave', 'leave_validation_type': 'manager'}
        req = Type._fields['requires_allocation']
        vals['requires_allocation'] = 'no' if req.type == 'selection' else False
        if 'employee_requests' in Type._fields:  # 18.0: 'yes'/'no'; 19.x: Boolean
            vals['employee_requests'] = 'yes' if Type._fields['employee_requests'].type == 'selection' else True
        defaults = Type.default_get(list(Type._fields))
        for name, fld in Type._fields.items():  # e.g. 19.5's required `code`
            if not fld.required or name in vals or defaults.get(name) not in (None, False) \
                    or fld.compute or fld.related:
                continue
            if fld.type == 'char':
                vals[name] = 'KNOTIFY'
            elif fld.type == 'selection':
                vals[name] = fld._description_selection(cls.env)[0][0]
            elif fld.type == 'many2one':
                vals[name] = cls.env[fld.comodel_name].search([], limit=1).id
        cls.leave_type = Type.create(vals)
        cls.cfg = cls.env['kormi.config'].get_singleton()
        # Next Monday at least a week away: a working day on the standard calendar.
        day = date.today() + timedelta(days=7)
        cls.day = day + timedelta(days=(7 - day.weekday()) % 7)

    def _request(self):
        # Created by the employee, as in real life: 19.5 auto-approves leaves
        # created by a Time Off officer (hr_leave.py, create), so a request
        # made as admin would never reach "To Approve".
        return self.env['hr.leave'].with_user(self.staff_user).create({
            'name': 'Kormi notify test', 'employee_id': self.staff.id,
            self.type_field: self.leave_type.id,
            'request_date_from': self.day, 'request_date_to': self.day})

    def _mine(self, user, kind=None):
        domain = [('user_id', '=', user.id)] + ([('kind', '=', kind)] if kind else [])
        return self.env['kormi.notification'].sudo().search(domain)

    def test_request_notifies_managers_not_employee(self):
        leave = self._request()
        boss = self._mine(self.boss_user, 'leave_request').filtered(lambda n: n.leave_id == leave)
        portal = self._mine(self.portal_user, 'leave_request').filtered(lambda n: n.leave_id == leave)
        self.assertTrue(boss and boss.can_act, 'internal manager is asked')
        self.assertTrue(portal and not portal.can_act, 'portal manager is told, not asked')
        self.assertFalse(self._mine(self.staff_user, 'leave_request'))
        self.assertIn('Kormi Notify Leave', boss.body)

    def test_approve_and_refuse_notify_employee(self):
        leave = self._request().sudo()
        leave.with_user(self.boss_user).action_approve()
        self.assertEqual(leave.state, 'validate')
        decision = self._mine(self.staff_user, 'leave_decision')
        self.assertEqual(decision.mapped('title'), ['Time off approved'])
        request = self._mine(self.boss_user, 'leave_request').filtered(lambda n: n.leave_id == leave)
        self.assertFalse(request.can_act, 'decided requests lose their buttons')

        other = self.env['hr.leave'].with_user(self.staff_user).create({
            'name': 'Kormi notify refuse', 'employee_id': self.staff.id,
            self.type_field: self.leave_type.id,
            'request_date_from': self.day + timedelta(days=1),
            'request_date_to': self.day + timedelta(days=1)})
        other.with_user(self.boss_user).action_refuse()
        self.assertIn('Time off refused', self._mine(self.staff_user, 'leave_decision').mapped('title'))

    def test_switches_off(self):
        self.cfg.write({'notify_leave_requests': False, 'notify_leave_decisions': False})
        leave = self._request()
        leave.with_user(self.boss_user).action_approve()
        self.assertFalse(self._mine(self.boss_user) | self._mine(self.staff_user))

    def test_holiday_reminders_day_before_and_last_workday(self):
        # A Monday holiday: day before is Sunday (weekend on the standard
        # calendar), so the second reminder lands on the Friday.
        monday = self.day
        start = datetime.combine(monday, datetime.min.time()) - timedelta(hours=6)  # 00:00 Dhaka
        self.env['resource.calendar.leaves'].create({
            'name': 'Kormi Test Holiday', 'resource_id': False, 'calendar_id': False,
            'date_from': start, 'date_to': start + timedelta(hours=23, minutes=59)})
        self.cfg.write({'holiday_notify_days_before': 1, 'holiday_notify_hour': 10.0,
                        'holiday_notify_last_workday': True, 'holiday_last_workday_hour': 15.0,
                        'holiday_popup_days': 7})
        items = self.env['kormi.notification']._reminders_for(self.staff, today=monday - timedelta(days=5))
        item = next(i for i in items if i['name'] == 'Kormi Test Holiday')
        self.assertEqual(item['date_from'], monday.isoformat())
        self.assertTrue(item['popup'])
        moments = [m['at'] for m in item['remind_at']]
        sunday, friday = monday - timedelta(days=1), monday - timedelta(days=3)
        self.assertIn('%sT10:00:00+06:00' % sunday.isoformat(), moments)
        self.assertIn('%sT15:00:00+06:00' % friday.isoformat(), moments)

    def test_mandatory_day_respects_department(self):
        if 'hr.leave.mandatory.day' not in self.env:
            self.skipTest('no mandatory days on this version')
        Mandatory = self.env['hr.leave.mandatory.day']
        Mandatory.create({'name': 'Kormi Ours', 'start_date': self.day, 'end_date': self.day,
                          'department_ids': [(6, 0, [self.dept.id])]})
        Mandatory.create({'name': 'Kormi Theirs', 'start_date': self.day, 'end_date': self.day,
                          'department_ids': [(6, 0, [self.other_dept.id])]})
        names = [i['name'] for i in self.env['kormi.notification']._reminders_for(
            self.staff, today=self.day - timedelta(days=2))]
        self.assertIn('Kormi Ours', names)
        self.assertNotIn('Kormi Theirs', names)

    def _call(self, login, path, params):
        self.authenticate(login, PASSWORD)
        body = self.url_open(path, data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'}).json()
        return body.get('result') or body

    def test_feed_and_act_over_http(self):
        leave = self._request()
        feed = self._call(self.boss_user.login, '/kormi/api/v1/notifications/feed', {})['data']
        item = next(n for n in feed['notifications'] if n['leave_id'] == leave.id)
        self.assertTrue(item['can_act'])
        self.assertGreaterEqual(feed['unread'], 1)

        portal_feed = self._call(self.portal_user.login, '/kormi/api/v1/notifications/feed', {})['data']
        portal_item = next(n for n in portal_feed['notifications'] if n['leave_id'] == leave.id)
        self.assertFalse(portal_item['can_act'])
        refused = self._call(self.portal_user.login, '/kormi/api/v1/notifications/act',
                             {'notification_id': portal_item['id'], 'action': 'approve'})
        self.assertEqual(refused['error'], 'capability_denied')

        done = self._call(self.boss_user.login, '/kormi/api/v1/notifications/act',
                          {'notification_id': item['id'], 'action': 'approve'})
        self.assertTrue(done['success'], done)
        self.assertEqual(leave.state, 'validate')
        staff_feed = self._call(self.staff_user.login, '/kormi/api/v1/notifications/feed', {})['data']
        self.assertIn('Time off approved', [n['title'] for n in staff_feed['notifications']])

        marked = self._call(self.staff_user.login, '/kormi/api/v1/notifications/read', {'all': True})
        self.assertGreaterEqual(marked['data']['marked'], 1)

    def test_feed_tabs(self):
        leave = self._request()
        login = self.boss_user.login
        path = '/kormi/api/v1/notifications/feed'
        leave_tab = self._call(login, path, {'tab': 'leave'})['data']
        self.assertIn(leave.id, [n.get('leave_id') for n in leave_tab['notifications']])
        self.assertTrue(all(n['category'] == 'leave' for n in leave_tab['notifications']))
        # General is everything — the default tab.
        general = self._call(login, path, {'tab': 'general'})['data']
        self.assertIn(leave.id, [n.get('leave_id') for n in general['notifications']])
        keys = [t['key'] for t in leave_tab['tabs']]
        self.assertEqual(keys[:2], ['general', 'leave'])
        counts = leave_tab['unread_by_tab']
        self.assertTrue(set(keys) <= set(counts))
        self.assertGreaterEqual(counts['leave'], 1)
        self.assertEqual(counts['general'], leave_tab['unread'])

        # Mark all read on the Leave tab clears it, and General with it.
        self._call(login, '/kormi/api/v1/notifications/read', {'all': True, 'tab': 'leave'})
        after = self._call(login, path, {'tab': 'leave'})['data']
        self.assertEqual(after['unread_by_tab']['leave'], 0)

    def test_odoo_inbox_and_activities(self):
        """What Odoo itself tells the person shows up, sorted into its tab."""
        self.boss_user.notification_type = 'inbox'
        leave = self._request()
        leave.sudo().message_post(body='Please look at this one',
                                  partner_ids=self.boss_user.partner_id.ids,
                                  message_type='comment', subtype_xmlid='mail.mt_comment')
        path = '/kormi/api/v1/notifications/feed'
        feed = self._call(self.boss_user.login, path, {'tab': 'leave'})['data']
        inbox = [n for n in feed['notifications'] if n['kind'] == 'odoo_message']
        self.assertTrue(inbox, feed['notifications'])
        self.assertEqual(inbox[0]['model'], 'hr.leave')
        self.assertIn('Please look', inbox[0]['body'])
        self.assertFalse(inbox[0]['read'])
        self.assertGreaterEqual(feed['unread_by_tab']['leave'], 1)
        self._call(self.boss_user.login, '/kormi/api/v1/notifications/read',
                   {'ids': [inbox[0]['id']]})
        notif = self.env['mail.notification'].sudo().browse(int(inbox[0]['id'][1:]))
        self.assertTrue(notif.is_read, 'read in the app = read in Odoo')
        # An Odoo activity assigned to the boss is listed as a to-do.
        self.env['mail.activity'].sudo().create({
            'res_model_id': self.env['ir.model']._get_id('hr.leave'),
            'res_id': leave.id, 'user_id': self.boss_user.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': 'Check the dates'})
        feed = self._call(self.boss_user.login, path, {})['data']
        todo = [n for n in feed['notifications'] if n['kind'] == 'odoo_activity']
        self.assertIn('Check the dates', [n['title'] for n in todo])
        # Someone else's inbox never leaks.
        staff = self._call(self.staff_user.login, path, {})['data']
        self.assertNotIn('Check the dates', [n['title'] for n in staff['notifications']])
