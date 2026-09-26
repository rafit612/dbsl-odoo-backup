# -*- coding: utf-8 -*-
"""The employee form's smart buttons and Print menu, as the app receives them."""
import base64
import json

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiSummary#2026'


@tagged('post_install', '-at_install')
class TestEmployeeSummary(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        # The route reads with the caller's own rights, so the manager needs
        # attendance rights too, or Odoo shows them only their own records.
        attendance_admin = cls.env.ref(
            'hr_attendance.group_hr_attendance_manager', raise_if_not_found=False)
        cls.manager = Users.create({
            'name': 'kormi.summary.hr@example.com',
            'login': 'kormi.summary.hr@example.com', 'password': PASSWORD,
            field: [(6, 0, [cls.env.ref('base.group_user').id,
                            cls.env.ref('hr.group_hr_user').id]
                     + ([attendance_admin.id] if attendance_admin else []))],
        })
        cls.portal = Users.create({
            'name': 'kormi.summary.portal@example.com',
            'login': 'kormi.summary.portal@example.com', 'password': PASSWORD,
            field: [(6, 0, [cls.env.ref('base.group_portal').id])],
        })
        cls.employee = cls.env['hr.employee'].create({'name': 'Kormi Summary Person'})

    def _call(self, login, route, **params):
        self.authenticate(login, PASSWORD)
        response = self.url_open(
            '/kormi/api/v1%s' % route, data=json.dumps({'params': params}),
            headers={'Content-Type': 'application/json'})
        return response.json().get('result') or {}

    def test_buttons_come_from_what_is_installed(self):
        result = self._call(self.manager.login, '/employee/summary',
                            employee_id=self.employee.id)
        self.assertTrue(result.get('success'), result)
        keys = {b['key'] for b in result['data']['buttons']}
        # hr_attendance is a dependency of this module, so it always shows.
        self.assertIn('attendance', keys)
        for button in result['data']['buttons']:
            self.assertTrue(button['label'])
            self.assertIn('value', button)

    def test_attendance_hours_count_this_month(self):
        from datetime import datetime, timedelta
        start = datetime.utcnow().replace(hour=3, minute=0, second=0, microsecond=0)
        if start > datetime.utcnow():
            start -= timedelta(days=1)
        self.env['hr.attendance'].create({
            'employee_id': self.employee.id,
            'check_in': start, 'check_out': start + timedelta(hours=2),
        })
        result = self._call(self.manager.login, '/employee/summary',
                            employee_id=self.employee.id)
        attendance = next(b for b in result['data']['buttons']
                          if b['key'] == 'attendance')
        if start.day == 1 and start.month != datetime.utcnow().month:
            self.skipTest('the record fell in last month')
        self.assertNotEqual(attendance['value'], '0.0 h')

    def test_portal_users_are_refused(self):
        result = self._call(self.portal.login, '/employee/summary',
                            employee_id=self.employee.id)
        self.assertFalse(result.get('success'))
        self.assertEqual(result.get('error'), 'access_denied')

    def test_unknown_employee_is_refused(self):
        result = self._call(self.manager.login, '/employee/summary',
                            employee_id=999999999)
        self.assertFalse(result.get('success'))

    def test_print_lists_the_forms_reports_and_renders_a_pdf(self):
        result = self._call(self.manager.login, '/employee/summary',
                            employee_id=self.employee.id)
        reports = result['data']['reports']
        if not reports:
            self.skipTest('no printable employee report on this database')
        pdf = self._call(self.manager.login, '/employee/report',
                         employee_id=self.employee.id,
                         report_id=reports[0]['id'])
        self.assertTrue(pdf.get('success'), pdf)
        self.assertTrue(pdf['data']['filename'].endswith('.pdf'))
        # Under test Odoo renders reports as HTML rather than calling
        # wkhtmltopdf, so only check that a document came back.
        self.assertTrue(base64.b64decode(pdf['data']['content']))

    def test_a_report_not_in_the_list_cannot_be_printed(self):
        other = self.env['ir.actions.report'].search(
            [('model', '!=', 'hr.employee'), ('report_type', '=', 'qweb-pdf')],
            limit=1)
        if not other:
            self.skipTest('no other report to try')
        result = self._call(self.manager.login, '/employee/report',
                            employee_id=self.employee.id, report_id=other.id)
        self.assertFalse(result.get('success'))
        self.assertEqual(result.get('error'), 'access_denied')

    # ── what the buttons open ───────────────────────────────────────────────

    def test_every_button_opens_something(self):
        result = self._call(self.manager.login, '/employee/summary',
                            employee_id=self.employee.id)
        for button in result['data']['buttons']:
            self.assertTrue(button['action'], button)

    def test_time_off_records_come_back_shaped(self):
        leave_type_model = ('hr.work.entry.type'
                            if 'work_entry_type_id' in self.env['hr.leave']._fields
                            else 'hr.leave.type')
        leave_type = self.env[leave_type_model].search([], limit=1)
        if not leave_type:
            self.skipTest('no leave type on this database')
        result = self._call(self.manager.login, '/employee/records',
                            employee_id=self.employee.id, kind='time_off')
        self.assertTrue(result.get('success'), result)
        self.assertIn('records', result['data'])
        self.assertIn('total', result['data'])

    def test_team_lists_direct_reports(self):
        report = self.env['hr.employee'].create({
            'name': 'Kormi Summary Report', 'parent_id': self.employee.id})
        result = self._call(self.manager.login, '/employee/records',
                            employee_id=self.employee.id, kind='team')
        self.assertTrue(result.get('success'), result)
        titles = [r['title'] for r in result['data']['records']]
        self.assertIn(report.name, titles)
        for row in result['data']['records']:
            self.assertEqual(set(row), {'id', 'title', 'subtitle', 'status', 'trailing'})

    def test_unknown_kind_is_refused(self):
        result = self._call(self.manager.login, '/employee/records',
                            employee_id=self.employee.id, kind='nuclear_codes')
        self.assertFalse(result.get('success'))
        self.assertEqual(result.get('error'), 'not_available')

    def test_portal_cannot_list_records(self):
        result = self._call(self.portal.login, '/employee/records',
                            employee_id=self.employee.id, kind='team')
        self.assertFalse(result.get('success'))
        self.assertEqual(result.get('error'), 'access_denied')

    def test_every_kind_the_server_offers_loads(self):
        # Each list is built per version (Odoo 19's hr.version, 20's work
        # entry types …); none may fail on the database it runs on.
        for kind in ('time_off', 'contracts', 'skills', 'expenses',
                     'equipment', 'appraisals', 'timesheets', 'team'):
            result = self._call(self.manager.login, '/employee/records',
                                employee_id=self.employee.id, kind=kind)
            # Not installed, or not readable with this user's rights (Odoo
            # 20 keeps contracts to HR managers): both are honest answers.
            # Only a crash is wrong.
            self.assertTrue(
                result.get('success')
                or result.get('error') in ('not_available', 'access_denied'),
                '%s: %s' % (kind, result))
