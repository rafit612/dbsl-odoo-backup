# -*- coding: utf-8 -*-
"""/portal/profile/update — a portal user edits their OWN contact, nothing else.

Exercised over real HTTP because the whole point is the controller's refusals:
another person's partner, a field outside the whitelist, and a user with no
grant must all be turned away, and the allowed edit must actually land.
"""
import json

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiProfile#2026'


@tagged('post_install', '-at_install')
class TestProfileUpdate(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups_field = ('group_ids' if 'group_ids' in cls.env['res.users']._fields
                        else 'groups_id')
        portal = cls.env.ref('base.group_portal')
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        cls.user = Users.create({
            'name': 'Kormi Profile Portal', 'login': 'kormi.profile@example.com',
            'password': PASSWORD, groups_field: [(6, 0, [portal.id])],
        })
        cls.no_grant = Users.create({
            'name': 'Kormi Profile NoGrant', 'login': 'kormi.profile.ng@example.com',
            'password': PASSWORD, groups_field: [(6, 0, [portal.id])],
        })
        cls.other_partner = cls.env['res.partner'].create({'name': 'Someone Else'})
        employee = cls.env['hr.employee'].create({'name': 'Kormi Profile Emp'})
        cls.env['kormi.access.grant'].create({
            'user_id': cls.user.id, 'employee_id': employee.id,
        })

    def _call(self, params):
        response = self.url_open(
            '/kormi/api/v1/portal/profile/update',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call',
                             'params': params}),
            headers={'Content-Type': 'application/json'},
        )
        return response.json().get('result') or {}

    def test_own_phone_is_saved(self):
        self.authenticate(self.user.login, PASSWORD)
        result = self._call({'values': {'phone': '+8801711000000'},
                             'partner_id': self.user.partner_id.id})
        self.assertTrue(result.get('success'), result)
        self.user.partner_id.invalidate_recordset()
        self.assertEqual(self.user.partner_id.phone, '+8801711000000')

    def test_someone_elses_partner_is_refused(self):
        self.authenticate(self.user.login, PASSWORD)
        result = self._call({'values': {'phone': '000'},
                             'partner_id': self.other_partner.id})
        self.assertEqual(result.get('error'), 'out_of_scope')
        self.other_partner.invalidate_recordset()
        self.assertFalse(self.other_partner.phone)

    def test_field_outside_whitelist_is_refused(self):
        """`name` and friends are not contact details; changing them from the
        app would bypass whatever HR controls those values."""
        self.authenticate(self.user.login, PASSWORD)
        result = self._call({'values': {'name': 'Renamed', 'phone': '1'}})
        self.assertEqual(result.get('error'), 'field_not_allowed')
        self.user.partner_id.invalidate_recordset()
        self.assertEqual(self.user.partner_id.name, 'Kormi Profile Portal')

    def test_user_without_grant_is_refused(self):
        self.authenticate(self.no_grant.login, PASSWORD)
        result = self._call({'values': {'phone': '1'}})
        self.assertEqual(result.get('error'), 'no_grant')
