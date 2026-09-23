# -*- coding: utf-8 -*-
"""Payroll, timesheets and time-off balances: what the app may draw, and for whom."""
import json

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiPayTime#2026'


@tagged('post_install', '-at_install')
class TestPayTime(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, *groups):
            ids = [cls.env.ref(g).id for g in groups]
            leave_employee = cls.env.ref('hr_holidays.group_hr_holidays_employee',
                                         raise_if_not_found=False)
            if leave_employee and 'base.group_user' in groups:
                ids.append(leave_employee.id)
            return Users.create({'name': login, 'login': login, 'password': PASSWORD,
                                 'email': login, field: [(6, 0, ids)]})

        cls.internal = user('kormi.paytime.internal@example.com', 'base.group_user')
        cls.no_employee = user('kormi.paytime.nobody@example.com', 'base.group_user')
        cls.portal = user('kormi.paytime.portal@example.com', 'base.group_portal')
        cls.line_manager = user('kormi.paytime.boss@example.com', 'base.group_user')
        cls.portal_manager = user('kormi.paytime.pmanager@example.com', 'base.group_portal')

        Emp = cls.env['hr.employee']
        cls.employee = Emp.create({'name': 'Kormi PayTime Employee',
                                   'user_id': cls.internal.id})
        cls.portal_employee = Emp.create({'name': 'Kormi PayTime Portal'})
        cls.stranger = Emp.create({'name': 'Kormi PayTime Stranger'})
        cls.env['kormi.access.grant'].create({
            'user_id': cls.portal.id, 'employee_id': cls.portal_employee.id,
            'role': 'employee', 'scope_type': 'self'})
        # A line manager (internal) and a portal manager whose grant covers
        # the allocated employee, to prove managers see their team only.
        cls.boss = Emp.create({'name': 'Kormi PayTime Boss',
                               'user_id': cls.line_manager.id})
        cls.employee.sudo().write({'parent_id': cls.boss.id})
        cls.portal_boss = Emp.create({'name': 'Kormi PayTime Portal Boss'})
        cls.env['kormi.access.grant'].create({
            'user_id': cls.portal_manager.id, 'employee_id': cls.portal_boss.id,
            'role': 'manager_read', 'scope_type': 'custom', 'can_view_team': True,
            'employee_ids': [(6, 0, [cls.employee.id])]})

        # A leave type that needs an allocation, on whichever model this
        # version keeps them (hr.work.entry.type from 19.5).
        Leave = cls.env['hr.leave']
        type_field = ('holiday_status_id' if 'holiday_status_id' in Leave._fields
                      else 'work_entry_type_id')
        Type = cls.env[Leave._fields[type_field].comodel_name]
        vals = {'name': 'Kormi PayTime Casual', 'leave_validation_type': 'no_validation'}
        req = Type._fields['requires_allocation']
        vals['requires_allocation'] = 'yes' if req.type == 'selection' else True
        if 'request_unit' in Type._fields:
            vals['request_unit'] = 'day'
        defaults = Type.default_get(list(Type._fields))
        for name, fld in Type._fields.items():
            if not fld.required or name in vals or defaults.get(name) not in (None, False) \
                    or fld.compute or fld.related:
                continue
            if fld.type == 'char':
                vals[name] = 'KPTIME'
            elif fld.type == 'selection':
                vals[name] = fld._description_selection(cls.env)[0][0]
            elif fld.type == 'many2one':
                vals[name] = cls.env[fld.comodel_name].search([], limit=1).id
        cls.leave_type = Type.create(vals)

        Allocation = cls.env['hr.leave.allocation']
        alloc_field = ('holiday_status_id' if 'holiday_status_id' in Allocation._fields
                       else 'work_entry_type_id')
        allocation = Allocation.create({
            'name': 'Kormi PayTime allocation',
            'employee_id': cls.employee.id,
            alloc_field: cls.leave_type.id,
            'number_of_days': 5,
        })
        if allocation.state != 'validate':
            allocation.sudo().write({'state': 'validate'})

        cls.cfg = cls.env['kormi.config'].get_singleton()

    def _call(self, login, path, params=None):
        self.authenticate(login, PASSWORD)
        response = self.url_open(path, data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': params or {}}),
            headers={'Content-Type': 'application/json'})
        return response.json().get('result') or response.json().get('error')

    # ── settings ───────────────────────────────────────────────────────────
    def test_payroll_backend_follows_the_setting(self):
        native = bool(self.env['ir.module.module'].search_count([
            ('name', '=', 'hr_payroll'), ('state', '=', 'installed')]))
        dotbd = 'dotbd.payslip' in self.env
        self.cfg.payroll_source = 'off'
        self.assertFalse(self.cfg._payroll_backend())
        self.cfg.payroll_source = 'native'
        self.assertEqual(self.cfg._payroll_backend(), 'native' if native else False)
        self.cfg.payroll_source = 'dotbd'
        self.assertEqual(self.cfg._payroll_backend(), 'dotbd' if dotbd else False)
        self.cfg.payroll_source = 'auto'
        expected = 'native' if native else ('dotbd' if dotbd else False)
        self.assertEqual(self.cfg._payroll_backend(), expected)

    def test_capabilities_report_features(self):
        result = self._call(self.internal.login, '/kormi/api/v1/capabilities')
        self.assertTrue(result.get('success'), result)
        features = result['data']['features']
        self.assertEqual(set(features),
                         {'payroll', 'payroll_access', 'timesheets', 'leave_balance'})
        self.assertEqual(features['payroll'], self.cfg._payroll_backend())
        self.assertEqual(features['timesheets'], self.cfg._timesheets_enabled())

    # ── time-off balance ───────────────────────────────────────────────────
    def test_balance_shows_the_allocated_type(self):
        result = self._call(self.internal.login, '/kormi/api/v1/leave/balance')
        self.assertTrue(result.get('success'), result)
        self.assertEqual(result['data']['employee']['id'], self.employee.id)
        cards = {c['name']: c for c in result['data']['cards']}
        self.assertIn('Kormi PayTime Casual', cards)
        card = cards['Kormi PayTime Casual']
        self.assertIn(card['unit'], ('day', 'hour'))
        # Five days allocated. Odoo 20 counts every type in hours
        # (unit_of_measure) whatever it is requested in, and the card must say
        # so rather than show 40 "days".
        per_day = (self.employee.resource_calendar_id.hours_per_day or 8.0)
        expected = 5 if card['unit'] == 'day' else 5 * per_day
        self.assertEqual(card['allocated'], expected)
        self.assertEqual(card['available'], expected)
        for empty in result['data']['cards']:
            self.assertTrue(any(empty[k] for k in
                                ('allocated', 'approved', 'pending', 'available')))

    def test_balance_needs_an_employee(self):
        result = self._call(self.no_employee.login, '/kormi/api/v1/leave/balance')
        self.assertFalse(result.get('success'))
        self.assertEqual(result['error'], 'no_employee')

    def test_portal_user_gets_their_own_balance(self):
        # Portal employees and portal managers see their own cards; the grant's
        # employee is who "me" is on that plane.
        result = self._call(self.portal.login, '/kormi/api/v1/leave/balance')
        self.assertTrue(result.get('success'), result)
        self.assertEqual(result['data']['employee']['id'], self.portal_employee.id)

    def test_plain_internal_user_cannot_read_a_colleague(self):
        # A plain employee sees only their own cards, internal or portal.
        result = self._call(self.internal.login, '/kormi/api/v1/leave/balance',
                            {'employee_id': self.stranger.id})
        self.assertEqual(result.get('error'), 'access_denied', result)
        result = self._call(self.internal.login, '/kormi/api/v1/leave/balance/team')
        self.assertEqual(result.get('error'), 'access_denied', result)

    def test_line_manager_sees_their_team(self):
        result = self._call(self.line_manager.login, '/kormi/api/v1/leave/balance',
                            {'employee_id': self.employee.id})
        self.assertTrue(result.get('success'), result)
        self.assertEqual(result['data']['employee']['id'], self.employee.id)
        self.assertIn('Kormi PayTime Casual', [c['name'] for c in result['data']['cards']])
        # Their team, not the whole company.
        result = self._call(self.line_manager.login, '/kormi/api/v1/leave/balance',
                            {'employee_id': self.stranger.id})
        self.assertEqual(result.get('error'), 'access_denied', result)
        team = self._call(self.line_manager.login, '/kormi/api/v1/leave/balance/team')
        self.assertTrue(team.get('success'), team)
        ids = [r['employee']['id'] for r in team['data']['records']]
        self.assertIn(self.employee.id, ids)
        self.assertNotIn(self.stranger.id, ids)

    def test_portal_manager_sees_their_grant_team(self):
        result = self._call(self.portal_manager.login,
                            '/kormi/api/v1/leave/balance/team')
        self.assertTrue(result.get('success'), result)
        ids = [r['employee']['id'] for r in result['data']['records']]
        self.assertIn(self.employee.id, ids)
        self.assertNotIn(self.stranger.id, ids)

    def test_portal_employee_has_no_team(self):
        result = self._call(self.portal.login, '/kormi/api/v1/leave/balance/team')
        self.assertEqual(result.get('error'), 'access_denied', result)

    def test_portal_cannot_read_someone_elses_balance(self):
        result = self._call(self.portal.login, '/kormi/api/v1/leave/balance',
                            {'employee_id': self.stranger.id})
        self.assertFalse(result.get('success'))
        self.assertEqual(result['error'], 'access_denied')

    def test_balance_switched_off(self):
        self.cfg.show_leave_balance = False
        result = self._call(self.internal.login, '/kormi/api/v1/leave/balance')
        self.assertEqual(result.get('error'), 'disabled')

    # ── payroll ────────────────────────────────────────────────────────────
    def test_payroll_answers_only_with_a_backend(self):
        result = self._call(self.internal.login, '/kormi/api/v1/payroll/overview')
        backend = self.cfg._payroll_backend()
        if not backend:
            self.assertEqual(result.get('error'), 'module_missing')
            return
        model = {'native': 'hr.payslip', 'dotbd': 'dotbd.payslip'}[backend]
        if self.env[model].with_user(self.internal).has_access('read'):
            self.assertTrue(result.get('success'), result)
            self.assertEqual(result['data']['backend'], backend)
        else:
            # No payroll rights: a clear refusal, never a raw server error.
            self.assertEqual(result.get('error'), 'access_denied', result)

    def test_payroll_access_is_reported_per_user(self):
        result = self._call(self.internal.login, '/kormi/api/v1/capabilities')
        features = result['data']['features']
        backend = self.cfg._payroll_backend()
        if not backend:
            self.assertFalse(features['payroll_access'])
            return
        model = {'native': 'hr.payslip', 'dotbd': 'dotbd.payslip'}[backend]
        self.assertEqual(features['payroll_access'],
                         self.env[model].with_user(self.internal).has_access('read'))

    def test_payroll_off_hides_it(self):
        self.cfg.payroll_source = 'off'
        result = self._call(self.internal.login, '/kormi/api/v1/payroll/payslips')
        self.assertEqual(result.get('error'), 'module_missing')

    def test_portal_without_payroll_grant_is_refused(self):
        if not self.cfg._payroll_backend():
            self.skipTest('no payroll on this database')
        result = self._call(self.portal.login, '/kormi/api/v1/payroll/payslips')
        self.assertEqual(result.get('error'), 'access_denied')

    # ── timesheets ─────────────────────────────────────────────────────────
    def test_timesheets_follow_install_and_setting(self):
        result = self._call(self.internal.login, '/kormi/api/v1/timesheets')
        if self.cfg._timesheets_enabled():
            self.assertTrue(result.get('success'), result)
            self.assertIn('week', result['data'])
        else:
            self.assertEqual(result.get('error'), 'module_missing')
        self.cfg.show_timesheets = False
        result = self._call(self.internal.login, '/kormi/api/v1/timesheets')
        self.assertEqual(result.get('error'), 'module_missing')
