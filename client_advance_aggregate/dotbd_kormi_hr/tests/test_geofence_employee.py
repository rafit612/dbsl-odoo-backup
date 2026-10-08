# -*- coding: utf-8 -*-
"""Per-employee geofences, global fences, remote permission — one rule for
portal and internal check-in/out; internal enforced on Odoo's own route."""
import json

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiFence#2026'
# Two points ~1.1 km apart in Dhaka.
HQ = (23.8103, 90.4125)
FAR = (23.8203, 90.4125)


@tagged('post_install', '-at_install')
class TestEmployeeGeofence(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cfg = cls.env['kormi.config'].get_singleton()
        cls.cfg.geofence_enabled = True
        Site = cls.env['kormi.site']
        # Existing global sites in the DB must not decide these tests.
        Site.search([]).write({'active': False})
        cls.global_site = Site.create({'name': 'Kormi Global HQ', 'latitude': HQ[0],
                                       'longitude': HQ[1], 'radius': 200})
        cls.own_site = Site.create({'name': 'Kormi Branch', 'latitude': FAR[0],
                                    'longitude': FAR[1], 'radius': 200,
                                    'is_global': False})
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        cls.user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Kormi Fence User', 'login': 'kormi.fence@example.com',
            'password': PASSWORD, field: [(6, 0, [cls.env.ref('base.group_user').id])],
        })
        cls.employee = cls.env['hr.employee'].create({'name': 'Kormi Fence Employee',
                                                      'user_id': cls.user.id})

    def check(self, point):
        return self.employee._kormi_geofence_check(point[0], point[1], '127.0.0.1')[0]

    def test_global_fence_only_by_default(self):
        self.assertTrue(self.check(HQ))
        self.assertFalse(self.check(FAR), 'a non-global fence is not everyone\'s')

    def test_own_fence_counts(self):
        self.employee.kormi_fence_ids = [(6, 0, [self.own_site.id])]
        self.assertTrue(self.check(FAR))
        self.assertTrue(self.check(HQ))

    def test_without_global_only_own_fences(self):
        self.employee.write({'kormi_use_global_fences': False,
                             'kormi_fence_ids': [(6, 0, [self.own_site.id])]})
        self.assertTrue(self.check(FAR))
        self.assertFalse(self.check(HQ))

    def test_remote_allowed_anywhere(self):
        self.employee.kormi_allow_remote = True
        self.assertTrue(self.check((0.0, 0.0)))

    def test_enforcement_off_never_refuses(self):
        self.cfg.geofence_enabled = False
        self.assertTrue(self.check((0.0, 0.0)))

    def test_location_required_when_enforcing(self):
        allowed, payload = self.employee._kormi_geofence_check(None, None, '127.0.0.1')
        self.assertFalse(allowed)
        self.assertEqual(payload['error'], 'location_required')

    def _systray(self, point):
        self.authenticate(self.user.login, PASSWORD)
        response = self.url_open('/hr_attendance/systray_check_in_out', data=json.dumps({
            'jsonrpc': '2.0', 'method': 'call',
            'params': {'latitude': point[0], 'longitude': point[1]}}),
            headers={'Content-Type': 'application/json'})
        return response.json()

    def test_internal_systray_refused_outside(self):
        body = self._systray(FAR)
        self.assertIn('error', body)
        self.assertIn('allowed 200 m', body['error']['data']['message'])
        self.assertFalse(self.env['hr.attendance'].search_count(
            [('employee_id', '=', self.employee.id)]))

    def test_internal_systray_allowed_inside(self):
        body = self._systray(HQ)
        self.assertNotIn('error', body, body)
        self.assertEqual(self.env['hr.attendance'].search_count(
            [('employee_id', '=', self.employee.id)]), 1)
