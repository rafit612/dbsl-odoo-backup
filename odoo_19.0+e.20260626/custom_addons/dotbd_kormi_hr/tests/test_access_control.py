# -*- coding: utf-8 -*-
"""Functional ACL/rule behaviour — the outcome, not the mechanism.

Deliberately does not assert on ir.model.access vs ir.rule vs ir.access rows
directly: which schema backs this varies by server version (see
models/_access_setup.py). What must hold is the same on every version.
"""
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestKormiAccessControl(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups_field = ('group_ids' if 'group_ids' in cls.env['res.users']._fields
                        else 'groups_id')
        portal_group = cls.env.ref('base.group_portal')
        cls.portal_a = cls.env['res.users'].create({
            'name': 'Kormi ACL Portal A',
            'login': 'kormi.acl.a@example.com',
            groups_field: [(6, 0, [portal_group.id])],
        })
        cls.portal_b = cls.env['res.users'].create({
            'name': 'Kormi ACL Portal B',
            'login': 'kormi.acl.b@example.com',
            groups_field: [(6, 0, [portal_group.id])],
        })
        officer_group = cls.env.ref('dotbd_kormi_hr.group_kormi_officer')
        cls.officer = cls.env['res.users'].create({
            'name': 'Kormi ACL Officer',
            'login': 'kormi.acl.officer@example.com',
            groups_field: [(6, 0, [officer_group.id])],
        })

    def test_portal_user_cannot_read_grants(self):
        """A portal user has no reason to ever query kormi.access.grant
        directly — that model is for staff, not for the app's own user."""
        with self.assertRaises(AccessError):
            self.env['kormi.access.grant'].with_user(self.portal_a).search([])

    def test_officer_can_read_but_not_write_grants(self):
        Grant = self.env['kormi.access.grant']
        as_officer = Grant.with_user(self.officer)
        as_officer.search([])          # must not raise
        with self.assertRaises(AccessError):
            as_officer.create({'user_id': self.portal_a.id,
                              'employee_id': self.env['hr.employee'].create(
                                  {'name': 'x'}).id})

    def test_officer_cannot_write_config(self):
        """Officer sees settings, only Admin changes them."""
        cfg = self.env['kormi.config'].get_singleton()
        with self.assertRaises(AccessError):
            cfg.with_user(self.officer).write({'geofence_enabled': True})

    def test_portal_user_sees_only_own_device_not_others(self):
        """The one rule this module ships with a group AND a domain — the
        exact case that collapses two ir.rule/ACL rows into one ir.access
        row on 19.5. Must behave identically either way."""
        device_a, _ = self.env['kormi.device']._enrol(self.portal_a, label='A phone')
        device_b, _ = self.env['kormi.device']._enrol(self.portal_b, label='B phone')

        Device = self.env['kormi.device']
        own = Device.with_user(self.portal_a).search([])
        self.assertIn(device_a.id, own.ids)
        self.assertNotIn(device_b.id, own.ids,
                         "portal user can see another user's device")

        with self.assertRaises(AccessError):
            device_a.with_user(self.portal_a).write({'label': 'renamed'})
