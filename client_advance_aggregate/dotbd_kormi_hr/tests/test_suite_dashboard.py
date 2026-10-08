# -*- coding: utf-8 -*-
"""The attendance dashboard entry appears only for the suite's officers.
Skipped without a ZKTeco / Hikvision suite."""
import json

from odoo.tests.common import HttpCase, tagged

from odoo.addons.dotbd_kormi_hr.controllers.auth import SUITE_PREFIXES

PASSWORD = 'KormiDash#2026'


@tagged('post_install', '-at_install')
class TestSuiteDashboardEntry(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        installed = set(cls.env['ir.module.module'].search([
            ('name', 'in', list(SUITE_PREFIXES)), ('state', '=', 'installed')]).mapped('name'))
        cls.officer_group = next((cls.env.ref('%s.group_attendance_officer' % p, raise_if_not_found=False)
                                  for p in SUITE_PREFIXES if p in installed), None)
        if not cls.officer_group:
            return
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        base = cls.env.ref('base.group_user')
        cls.officer = Users.create({'name': 'Kormi Dash Officer', 'login': 'kormi.dash.officer@example.com',
                                    'password': PASSWORD, field: [(6, 0, [base.id, cls.officer_group.id])]})
        cls.plain = Users.create({'name': 'Kormi Dash Plain', 'login': 'kormi.dash.plain@example.com',
                                  'password': PASSWORD, field: [(6, 0, [base.id])]})

    def setUp(self):
        super().setUp()
        if not self.officer_group:
            self.skipTest('no attendance suite installed')

    def _keys(self, login):
        self.authenticate(login, PASSWORD)
        body = self.url_open('/kormi/api/v1/workspaces/catalog', data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': {}}),
            headers={'Content-Type': 'application/json'}).json()
        result = body.get('result') or {}
        self.assertTrue(result.get('success'), body)
        return {e['key'] for e in result['data']['entries']}

    def test_officer_sees_dashboard(self):
        self.assertIn('suite_dashboard', self._keys(self.officer.login))

    def test_plain_employee_does_not(self):
        self.assertNotIn('suite_dashboard', self._keys(self.plain.login))
