import base64
import io
import json
import zipfile
from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWorkspaceSecurity(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        cls.portal = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Workspace Portal', 'login': 'workspace.portal@kormi.test', 'password': 'WorkspaceTest2026!',
            field: [(6, 0, cls.env.ref('base.group_portal').ids)]})
        cls.employee = cls.env['hr.employee'].create({'name': 'Allowed Workspace Employee'})
        cls.outside = cls.env['hr.employee'].create({'name': 'Forbidden Workspace Employee'})
        cls.grant = cls.env['kormi.access.grant'].create({'user_id': cls.portal.id, 'employee_id': cls.employee.id})

    def call(self, route, **params):
        self.authenticate(self.portal.login, 'WorkspaceTest2026!')
        return self.url_open('/kormi/api/v1/' + route, data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': params}), headers={'Content-Type': 'application/json'}).json()['result']

    def test_live_team_never_bypasses_scope(self):
        result = self.call('workforce/live', team=True)
        self.assertTrue(result['success'], result)
        self.assertEqual([r['employee_id'] for r in result['data']['records']], [self.employee.id])
        self.grant.can_view_attendance = False
        self.assertFalse(self.call('workforce/live', team=True)['success'])

    def test_unknown_models_and_missing_grant_are_denied(self):
        self.assertFalse(self.call('workspaces/records', key='res.users')['success'])
        self.assertFalse(self.call('workspaces/records', key='devices')['success'])
        self.grant.active = False
        self.assertFalse(self.call('workspaces/records', key='leave')['success'])
        self.assertEqual(self.call('workspaces/catalog')['data']['entries'], [])

    def test_time_off_scope_is_checked_even_with_a_record_id(self):
        type_model = 'hr.leave.type' if 'hr.leave.type' in self.env else 'hr.work.entry.type'
        type_field = 'holiday_status_id' if 'holiday_status_id' in self.env['hr.leave']._fields else 'work_entry_type_id'
        leave_type = self.env[type_model].create({'name': 'Workspace Leave', **({'code': 'WORKSPACE_TEST'} if type_model == 'hr.work.entry.type' else {}), 'requires_allocation': False if self.env[type_model]._fields['requires_allocation'].type == 'boolean' else 'no', 'leave_validation_type': 'no_validation'})
        leave = self.env['hr.leave'].with_context(leave_skip_state_check=True).create({'employee_id': self.outside.id, type_field: leave_type.id, 'request_date_from': '2026-10-05', 'request_date_to': '2026-10-05'})
        result = self.call('workspaces/records', key='leave', record_id=leave.id)
        self.assertTrue(result['success'], result)
        self.assertEqual(result['data']['records'], [])

    def test_public_days_lists_holidays_not_personal_time_off(self):
        # resource.calendar.leaves holds company holidays (no resource) AND
        # each employee's time off (resource set); only the first are holidays.
        calendar = self.env.company.resource_calendar_id
        Leaves = self.env['resource.calendar.leaves']
        Leaves.create({'name': 'Workspace Holiday', 'calendar_id': calendar.id,
                       'date_from': '2026-10-20 00:00:00', 'date_to': '2026-10-20 23:59:00'})
        Leaves.create({'name': 'Workspace Personal Leave', 'calendar_id': calendar.id,
                       'resource_id': self.employee.resource_id.id,
                       'date_from': '2026-10-21 00:00:00', 'date_to': '2026-10-21 23:59:00'})
        self.authenticate('admin', 'admin')
        result = self.url_open('/kormi/api/v1/workspaces/records', data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': {'key': 'public_days'}}),
            headers={'Content-Type': 'application/json'}).json()['result']
        self.assertTrue(result['success'], result)
        names = [r['name'] for r in result['data']['records']]
        self.assertIn('Workspace Holiday', names)
        self.assertNotIn('Workspace Personal Leave', names)

    def test_suite_report_requires_permission_and_scope(self):
        if 'attendance.report.wizard' not in self.env:
            self.skipTest('Optional attendance suite is not installed')
        self.assertFalse(self.call('workspaces/report/download', date_from='2026-09-01', date_to='2026-09-10')['success'])
        self.grant.can_download_reports = True
        for employee in (self.employee, self.outside):
            self.env['hr.attendance'].create({'employee_id': employee.id, 'check_in': '2026-09-07 03:00:00', 'check_out': '2026-09-07 11:00:00'})
        result = self.call('workspaces/report/download', date_from='2026-09-01', date_to='2026-09-10')
        self.assertTrue(result['success'], result)
        archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(result['data']['content'])))
        strings = archive.read('xl/sharedStrings.xml').decode()
        self.assertIn(self.employee.name, strings)
        self.assertNotIn(self.outside.name, strings)
