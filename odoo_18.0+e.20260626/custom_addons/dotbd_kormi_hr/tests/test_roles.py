# -*- coding: utf-8 -*-
"""Manager roles for portal users.

The point of these roles is that a team lead can manage their team without
becoming an internal (billable) user, so the tests that matter are: the preset
means what it says, read-only really cannot write, and neither role drags in
base.group_user.
"""
# Form is defined in odoo/tests/form.py on 18.0, 19.0 and 19.5. 19.5 stopped
# re-exporting it from odoo.tests.common, so import it from where it lives.
from odoo.tests.common import TransactionCase, tagged
from odoo.tests.form import Form


@tagged('post_install', '-at_install')
class TestKormiRoles(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Emp = cls.env['hr.employee']
        cls.lead = Emp.create({'name': 'Kormi Role Lead'})
        cls.member = Emp.create({'name': 'Kormi Role Member',
                                 'parent_id': cls.lead.id})
        cls.outsider = Emp.create({'name': 'Kormi Role Outsider'})

        groups_field = ('group_ids' if 'group_ids' in cls.env['res.users']._fields
                        else 'groups_id')
        cls.portal_group = cls.env.ref('base.group_portal')
        cls.user = cls.env['res.users'].create({
            'name': 'Kormi Role User',
            'login': 'kormi.role.test@example.com',
            groups_field: [(6, 0, [cls.portal_group.id])],
        })

    def _grant_via_form(self, role):
        """Create through a Form so the onchange actually fires — writing the
        role directly with create() would skip the preset, which is exactly the
        difference this needs to exercise."""
        with Form(self.env['kormi.access.grant']) as form:
            form.user_id = self.user
            form.employee_id = self.lead
            form.role = role
        return form.record

    def test_employee_role_is_self_scoped_and_cannot_edit(self):
        grant = self._grant_via_form('employee')
        self.assertEqual(grant.scope_type, 'self')
        self.assertFalse(grant.is_manager)
        self.assertTrue(grant.can_view_attendance)
        self.assertFalse(grant.can_edit_attendance)
        self.assertFalse(grant.can_view_team)
        self.assertFalse(grant.can_approve_leave)
        self.assertEqual(grant._scoped_employee_ids(), [self.lead.id])

    def test_read_only_manager_sees_the_team_but_cannot_write(self):
        grant = self._grant_via_form('manager_read')
        self.assertTrue(grant.is_manager)
        self.assertEqual(grant.scope_type, 'team')
        self.assertTrue(grant.can_view_team)
        self.assertTrue(grant.can_view_attendance)
        # The whole distinction between the two manager roles:
        self.assertFalse(grant.can_edit_attendance,
                         'a read-only manager must not be able to edit')
        self.assertFalse(grant.can_approve_leave,
                         'a read-only manager must not be able to approve')
        self.assertEqual(sorted(grant._scoped_employee_ids()),
                         sorted([self.lead.id, self.member.id]))

    def test_read_write_manager_can_edit_and_approve(self):
        grant = self._grant_via_form('manager_write')
        self.assertTrue(grant.is_manager)
        self.assertEqual(grant.scope_type, 'team')
        self.assertTrue(grant.can_edit_attendance)
        self.assertTrue(grant.can_approve_leave)
        self.assertTrue(grant.can_view_team)

    def test_manager_scope_still_excludes_outsiders(self):
        """A manager role widens the scope; it does not remove the boundary."""
        grant = self._grant_via_form('manager_write')
        self.assertTrue(grant._may_touch_employee(self.member.id))
        self.assertFalse(
            grant._may_touch_employee(self.outsider.id),
            'a manager must not reach an employee outside their team')

    def test_no_role_makes_the_user_internal(self):
        """The invariant the whole module exists for, asserted per role."""
        internal = self.env.ref('base.group_user')
        for role in ('employee', 'manager_read', 'manager_write'):
            grant = self._grant_via_form(role)
            grant.user_id.invalidate_recordset()
            self.assertFalse(
                grant.user_id._is_internal(),
                'role %r turned a portal user into an internal (billable) '
                'user' % role)
            self.assertNotIn(internal, grant.user_id.group_ids
                             if 'group_ids' in grant.user_id._fields
                             else grant.user_id.groups_id)
            grant.unlink()

    def test_presets_cover_every_selectable_role(self):
        """A role added to the selection without a preset would silently grant
        nothing, which looks like a permissions bug rather than a missing dict
        entry."""
        Grant = self.env['kormi.access.grant']
        selectable = {value for value, _label
                      in Grant._fields['role'].selection}
        self.assertEqual(
            selectable, set(Grant.ROLE_PRESETS),
            'every role in the selection needs an entry in ROLE_PRESETS')
