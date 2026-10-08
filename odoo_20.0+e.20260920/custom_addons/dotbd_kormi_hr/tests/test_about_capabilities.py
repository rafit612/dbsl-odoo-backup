# -*- coding: utf-8 -*-
"""About metadata must describe real installation state and the caller's company."""
import json
from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestAboutCapabilities(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups_field = ('group_ids' if 'group_ids' in cls.env['res.users']._fields
                        else 'groups_id')
        cls.password = 'KormiAboutTest#2026'
        cls.portal = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'About Portal', 'login': 'about.portal@kormi.test',
            'password': cls.password,
            groups_field: [(6, 0, [cls.env.ref('base.group_portal').id])],
        })
        cls.employee = cls.env['hr.employee'].create({'name': 'About Employee'})
        cls.module_names = {
            'dotbd_hr_zk_attendance_suite',
            'dotbd_hr_hikvision_attendance_suite',
            'dotbd_hr_zkteco_hikvision',
            'dotbd_kormi_chat',
            'dotbd_kormi_ai',
        }

    def _capabilities(self):
        self.authenticate(self.portal.login, self.password)
        response = self.url_open('/kormi/api/v1/capabilities',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {}}),
            headers={'Content-Type': 'application/json'})
        result = response.json().get('result') or {}
        self.assertTrue(result.get('success'), result)
        return result['data']

    def test_exact_module_state_is_reported_without_grant_company(self):
        data = self._capabilities()
        installed = set(self.env['ir.module.module'].search([
            ('name', 'in', list(self.module_names)), ('state', '=', 'installed'),
        ]).mapped('name'))
        self.assertEqual(data['installed_modules'], {
            name: name in installed for name in self.module_names})
        self.assertIsNone(data['company'])

    def test_granted_portal_only_gets_public_company_contact_fields(self):
        self.env['kormi.access.grant'].create({
            'user_id': self.portal.id, 'employee_id': self.employee.id,
        })
        data = self._capabilities()
        company = data['company']
        self.assertEqual(company['name'], self.employee.company_id.name)
        self.assertEqual(set(company), {'name', 'address', 'email', 'phone', 'website'})
        self.assertTrue(all(isinstance(value, str) for value in company.values()))

    def test_platform_and_newer_odoo_features(self):
        from odoo import release
        data = self._capabilities()
        self.assertEqual(data['platform']['version'], release.version_info[0])
        enterprise = bool(self.env['ir.module.module'].search_count(
            [('name', '=', 'web_enterprise'), ('state', '=', 'installed')]))
        self.assertEqual(data['platform']['edition'], 'enterprise' if enterprise else 'community')
        features = data['odoo_features']
        # Present exactly where this Odoo has them.
        self.assertEqual(features['polls'], 'mail.poll' in self.env)
        self.assertEqual(features['favorite_channels'],
                         'is_favorite' in self.env['discuss.channel.member']._fields)
        self.assertEqual(features['leave_count_days_as'], 'hr.work.entry.type' in self.env
                         and 'count_days_as' in self.env['hr.work.entry.type']._fields)
        if 'in_image' in self.env['hr.attendance']._fields:
            self.env.company.attendance_capture_check_in = False
            self.assertFalse(self._capabilities()['odoo_features']['checkin_photo'])
            self.env.company.attendance_capture_check_in = True
            self.assertTrue(self._capabilities()['odoo_features']['checkin_photo'])
        else:
            self.assertFalse(features['checkin_photo'])
