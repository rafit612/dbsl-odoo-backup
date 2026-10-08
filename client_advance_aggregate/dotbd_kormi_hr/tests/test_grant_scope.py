# -*- coding: utf-8 -*-
"""Grant scope resolution — the allowed AND the denied paths."""
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestGrantScope(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Emp = cls.env['hr.employee']
        cls.dept_a = cls.env['hr.department'].create({'name': 'Kormi Dept A'})
        cls.dept_b = cls.env['hr.department'].create({'name': 'Kormi Dept B'})

        cls.boss = Emp.create({'name': 'Kormi Boss', 'department_id': cls.dept_a.id})
        cls.report = Emp.create({'name': 'Kormi Report',
                                 'parent_id': cls.boss.id,
                                 'department_id': cls.dept_a.id})
        cls.stranger = Emp.create({'name': 'Kormi Stranger',
                                   'department_id': cls.dept_b.id})

        groups_field = ('group_ids' if 'group_ids' in cls.env['res.users']._fields
                        else 'groups_id')
        cls.portal_user = cls.env['res.users'].create({
            'name': 'Kormi Portal Test',
            'login': 'kormi.scope.test@example.com',
            groups_field: [(6, 0, [cls.env.ref('base.group_portal').id])],
        })

    def _grant(self, **vals):
        base = {'user_id': self.portal_user.id, 'employee_id': self.boss.id}
        base.update(vals)
        return self.env['kormi.access.grant'].create(base)

    def test_scope_self_sees_only_self(self):
        g = self._grant(scope_type='self')
        self.assertEqual(g._scoped_employee_ids(), [self.boss.id])
        self.assertTrue(g._may_touch_employee(self.boss.id))
        self.assertFalse(g._may_touch_employee(self.report.id))
        self.assertFalse(g._may_touch_employee(self.stranger.id))

    def test_scope_team_includes_direct_reports_only(self):
        g = self._grant(scope_type='team')
        ids = set(g._scoped_employee_ids())
        self.assertEqual(ids, {self.boss.id, self.report.id})
        self.assertFalse(g._may_touch_employee(self.stranger.id))

    def test_scope_department(self):
        g = self._grant(scope_type='department',
                        department_ids=[(6, 0, [self.dept_a.id])])
        ids = set(g._scoped_employee_ids())
        self.assertIn(self.boss.id, ids)
        self.assertIn(self.report.id, ids)
        self.assertNotIn(self.stranger.id, ids)

    def test_scope_custom_always_includes_own_employee(self):
        g = self._grant(scope_type='custom',
                        employee_ids=[(6, 0, [self.stranger.id])])
        ids = set(g._scoped_employee_ids())
        self.assertEqual(ids, {self.boss.id, self.stranger.id})

    def test_expired_grant_does_not_resolve(self):
        self._grant(scope_type='self', expires_on='2020-01-01')
        resolved = self.env['kormi.access.grant']._resolve_for_user(
            self.portal_user.id)
        self.assertFalse(resolved, 'an expired grant must not resolve')

    def test_archived_grant_does_not_resolve(self):
        g = self._grant(scope_type='self')
        g.active = False
        resolved = self.env['kormi.access.grant']._resolve_for_user(
            self.portal_user.id)
        self.assertFalse(resolved, 'an archived grant must not resolve')

    def test_ambiguous_grants_fail_closed(self):
        """Two active grants must resolve to nothing, not to an arbitrary one."""
        self._grant(scope_type='self', employee_id=self.boss.id)
        self._grant(scope_type='company', employee_id=self.report.id)
        resolved = self.env['kormi.access.grant']._resolve_for_user(
            self.portal_user.id)
        self.assertFalse(
            resolved,
            'ambiguous grants must fail closed rather than pick one')

    def test_capabilities_are_off_by_default(self):
        g = self._grant(scope_type='self')
        self.assertFalse(g.can_edit_attendance)
        self.assertFalse(g.can_approve_leave)
        self.assertFalse(g.can_view_team)
        self.assertFalse(g.can_view_payroll)
