from datetime import datetime, timedelta
from unittest.mock import patch
import pytz
from odoo.tests.common import TransactionCase, tagged
from odoo.addons.dotbd_kormi_hr.controllers.workforce import workday


@tagged('post_install', '-at_install')
class TestWorkday(TransactionCase):
    def test_calendar_and_open_attendance(self):
        calendar = self.env['resource.calendar'].create({'name': 'Workday test', **({'tz': 'Asia/Dhaka'} if 'tz' in self.env['resource.calendar']._fields else {}),
            'attendance_ids': [(5, 0, 0), (0, 0, {k: v for k, v in {'name': 'Monday', 'dayofweek': '0', 'hour_from': 9, 'hour_to': 17, 'day_period': 'morning'}.items() if k in self.env['resource.calendar.attendance']._fields})]})
        employee = self.env['hr.employee'].create({'name': 'Live Employee', 'resource_calendar_id': calendar.id, 'tz': 'Asia/Dhaka'})
        now = pytz.UTC.localize(datetime(2026, 9, 7, 12, 0))
        attendance = self.env['hr.attendance'].create({'employee_id': employee.id, 'check_in': datetime(2026, 9, 7, 3, 30)})
        result = workday(employee, self.env['hr.attendance'], now)
        self.assertEqual(result['planned_seconds'], 8 * 3600)
        self.assertEqual(result['worked_seconds'], 8.5 * 3600)
        self.assertTrue(result['running'])
        self.assertTrue(result['overtime'])
        self.assertTrue(result['late'])
        self.assertEqual(result['status'], 'present')
        attendance.unlink()
        result = workday(employee, self.env['hr.attendance'], now)
        self.assertEqual(result['status'], 'absent')
        weekend = workday(employee, self.env['hr.attendance'], now + timedelta(days=1))
        self.assertEqual(weekend['status'], 'not_scheduled')

    def test_downline_switch(self):
        lead = self.env['hr.employee'].create({'name': 'Lead'})
        child = self.env['hr.employee'].create({'name': 'Child', 'parent_id': lead.id})
        grandchild = self.env['hr.employee'].create({'name': 'Grandchild', 'parent_id': child.id})
        grant = self.env['kormi.access.grant'].create({'user_id': self.env.user.id, 'employee_id': lead.id, 'scope_type': 'team'})
        self.assertNotIn(grandchild.id, grant._scoped_employee_ids())
        grant.include_descendants = True
        self.assertIn(grandchild.id, grant._scoped_employee_ids())
