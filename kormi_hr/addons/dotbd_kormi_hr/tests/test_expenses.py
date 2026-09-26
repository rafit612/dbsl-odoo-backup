# -*- coding: utf-8 -*-
"""Expenses for internal users: write, attach, submit, approve, refuse, reset.

Skipped where hr_expense is not installed. The app uses the Odoo 20 flow on
every version; on Odoo 18 the endpoints make and act on a one-expense report.
"""
import base64
import json
import unittest

from odoo.tests.common import HttpCase, tagged

from odoo.addons.dotbd_kormi_hr.controllers.expenses import expense_access

PW = 'KormiExpense#2026'
RECEIPT = base64.b64encode(b'%PDF-1.4 kormi receipt').decode()


def _people(cls):
    if 'hr.expense' not in cls.env:
        raise unittest.SkipTest('hr_expense is not installed')
    gf = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
    Users = cls.env['res.users'].with_context(no_reset_password=True)

    def user(login, *xmlids):
        groups = [cls.env.ref('base.group_user').id] + [cls.env.ref(x).id for x in xmlids]
        return Users.create({'name': login, 'login': login, 'email': login,
                             'password': PW, gf: [(6, 0, groups)]})

    cls.boss = user('kormi.exp.boss@example.com', 'hr_expense.group_hr_expense_team_approver')
    cls.staff = user('kormi.exp.staff@example.com')
    cls.other = user('kormi.exp.other@example.com')
    cls.portal = Users.create({'name': 'Exp Portal', 'login': 'kormi.exp.portal@example.com',
                               'password': PW,
                               gf: [(6, 0, [cls.env.ref('base.group_portal').id])]})
    Employee = cls.env['hr.employee']
    cls.boss_emp = Employee.create({'name': 'Exp Boss', 'user_id': cls.boss.id})
    emp_vals = {'parent_id': cls.boss_emp.id}
    if 'expense_manager_id' in Employee._fields:
        emp_vals['expense_manager_id'] = cls.boss.id
    cls.staff_emp = Employee.create(dict(emp_vals, name='Exp Staff', user_id=cls.staff.id))
    cls.other_emp = Employee.create({'name': 'Exp Other', 'user_id': cls.other.id})
    cls.category = cls.env['product.product'].create({
        'name': 'Kormi Taxi', 'can_be_expensed': True, 'standard_price': 0,
        'type': 'service'})
    cls.mileage = cls.env['product.product'].create({
        'name': 'Kormi Mileage', 'can_be_expensed': True, 'standard_price': 2,
        'type': 'service'})


def _call(self, user, route, **params):
    self.authenticate(user.login, PW)
    response = self.url_open(
        '/kormi/api/v1/expenses/' + route,
        data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': params}),
        headers={'Content-Type': 'application/json'})
    payload = response.json()
    self.assertIn('result', payload, 'server error on %s: %s' % (route, payload.get('error') or response.text[:500]))
    return payload['result']


@tagged('post_install', '-at_install')
class TestExpenses(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _people(cls)

    def call(self, user, route, **params):
        return _call(self, user, route, **params)

    def new(self, user=None, amount=120, name='Taxi to client', **extra):
        result = self.call(user or self.staff, 'save', data=dict(
            {'category_id': self.category.id, 'amount': amount, 'name': name,
             'date': '2026-09-20'}, **extra))
        self.assertTrue(result['success'], result)
        return result['data']

    # ── access ──────────────────────────────────────────────────────────────
    def test_access_flags(self):
        self.assertTrue(expense_access(self.staff)['can_use_expenses'])
        self.assertFalse(expense_access(self.staff)['can_approve_expenses'])
        self.assertTrue(expense_access(self.boss)['can_approve_expenses'])
        self.assertFalse(expense_access(self.portal)['can_use_expenses'])

    def test_portal_is_refused(self):
        result = self.call(self.portal, 'meta')
        self.assertEqual(result.get('error'), 'internal_only')

    def test_category_create_admin_only(self):
        refused = self.call(self.staff, 'category/create', name='Kormi Fuel')
        self.assertEqual(refused.get('error'), 'access_denied')
        admin = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Exp Admin', 'login': 'kormi.exp.admin@example.com', 'password': PW,
            ('group_ids' if 'group_ids' in self.env['res.users']._fields else 'groups_id'): [
                (6, 0, [self.env.ref('base.group_user').id,
                        self.env.ref('hr_expense.group_hr_expense_manager').id])]})
        self.env['hr.employee'].create({'name': 'Exp Admin', 'user_id': admin.id})
        made = self.call(admin, 'category/create', name='Kormi Fuel')['data']
        self.assertFalse(made['existing'])
        product = self.env['product.product'].browse(made['id'])
        self.assertTrue(product.can_be_expensed)
        again = self.call(admin, 'category/create', name='kormi fuel')['data']
        self.assertEqual(again['id'], made['id'], 'no duplicate')
        self.assertTrue(self.call(admin, 'meta')['data']['can_create_category'])

    def test_meta_lists_categories_and_flow(self):
        data = self.call(self.staff, 'meta')['data']
        names = [c['name'] for c in data['categories']]
        self.assertIn('Kormi Taxi', names)
        mileage = next(c for c in data['categories'] if c['name'] == 'Kormi Mileage')
        self.assertTrue(mileage['fixed_cost'])
        self.assertEqual(data['flow'], 'report' if 'hr.expense.sheet' in self.env else 'single')
        self.assertIn('own_account', [m['id'] for m in data['payment_modes']])

    # ── write ───────────────────────────────────────────────────────────────
    def test_create_with_receipt_and_list(self):
        result = self.call(self.staff, 'save', data={
            'category_id': self.category.id, 'amount': 75, 'name': 'Lunch taxi'},
            receipts=[{'name': 'r.pdf', 'data': RECEIPT, 'mimetype': 'application/pdf'}])
        row = result['data']
        self.assertEqual(row['state'], 'draft')
        self.assertEqual(row['total'], 75)
        self.assertTrue(row['can_edit'] and row['can_submit'])
        detail = self.call(self.staff, 'get', expense_id=row['id'])['data']
        self.assertEqual(len(detail['attachments']), 1)
        mine = self.call(self.staff, 'list', scope='mine', state='draft')['data']
        self.assertIn(row['id'], [e['id'] for e in mine['expenses']])

    def test_fixed_cost_uses_quantity(self):
        row = self.new(category_id=self.mileage.id, quantity=10)
        self.assertEqual(row['total'], 20)

    def test_edit_and_delete_draft(self):
        row = self.new()
        edited = self.call(self.staff, 'save', expense_id=row['id'], data={'amount': 99})['data']
        self.assertEqual(edited['total'], 99)
        self.assertTrue(self.call(self.staff, 'delete', expense_id=row['id'])['success'])
        self.assertFalse(self.env['hr.expense'].browse(row['id']).exists())

    def test_someone_else_cannot_open(self):
        row = self.new()
        result = self.call(self.other, 'get', expense_id=row['id'])
        self.assertFalse(result['success'])

    # ── approval ────────────────────────────────────────────────────────────
    def test_submit_then_manager_approves(self):
        row = self.new()
        submitted = self.call(self.staff, 'submit', expense_id=row['id'])['data']
        self.assertEqual(submitted['state'], 'submitted')
        self.assertFalse(submitted['can_edit'])
        self.assertFalse(submitted['can_approve'])            # own expense
        queue = self.call(self.boss, 'list', scope='to_approve')['data']['expenses']
        self.assertIn(row['id'], [e['id'] for e in queue])
        self.assertEqual(self.call(self.other, 'list', scope='to_approve').get('error'), 'access_denied')
        approved = self.call(self.boss, 'approve', expense_id=row['id'])
        self.assertTrue(approved['success'], approved)
        self.assertEqual(approved['data']['state'], 'approved')
        to_pay = self.call(self.staff, 'list', state='to_pay')['data']['expenses']
        self.assertEqual([e['id'] for e in to_pay], [row['id']])
        self.assertFalse(self.call(self.staff, 'list', state='submitted')['data']['expenses'])

    def test_refuse_needs_reason_then_reset(self):
        row = self.new()
        self.call(self.staff, 'submit', expense_id=row['id'])
        self.assertEqual(self.call(self.boss, 'refuse', expense_id=row['id']).get('error'),
                         'reason_required')
        refused = self.call(self.boss, 'refuse', expense_id=row['id'], reason='No receipt')
        self.assertTrue(refused['success'], refused)
        self.assertEqual(refused['data']['state'], 'refused')
        detail = self.call(self.staff, 'get', expense_id=row['id'])['data']
        self.assertIn('No receipt', detail['refused_reason'] or '')
        # Odoo 19/20 let only an approver reset a refused expense.
        reset = self.call(self.boss, 'reset', expense_id=row['id'])
        self.assertTrue(reset['success'], reset)
        self.assertEqual(reset['data']['state'], 'draft')

    def test_save_and_submit_in_one_call(self):
        result = self.call(self.staff, 'save', submit=True, data={
            'category_id': self.category.id, 'amount': 40, 'name': 'Bus'})
        self.assertEqual(result['data']['state'], 'submitted')

    def test_duplicate_asks_before_approving(self):
        first = self.new(amount=333, name='Hotel')
        second = self.new(amount=333, name='Hotel again')
        for row in (first, second):
            self.call(self.staff, 'submit', expense_id=row['id'])
        # 19 and 20 compare with submitted expenses too, so the very first
        # approval may already ask; 18 only compares with approved ones.
        first_ok = self.call(self.boss, 'approve', expense_id=first['id'])
        if not first_ok['success']:
            self.assertEqual(first_ok['error'], 'duplicates')
            self.assertTrue(first_ok['duplicates'])
            first_ok = self.call(self.boss, 'approve', expense_id=first['id'],
                                 confirm_duplicates=True)
        self.assertTrue(first_ok['success'], first_ok)
        self.assertEqual(first_ok['data']['state'], 'approved')
        result = self.call(self.boss, 'approve', expense_id=second['id'])
        self.assertFalse(result['success'])
        self.assertEqual(result['error'], 'duplicates')
        confirmed = self.call(self.boss, 'approve', expense_id=second['id'], confirm_duplicates=True)
        self.assertTrue(confirmed['success'], confirmed)
        self.assertEqual(confirmed['data']['state'], 'approved')

    def test_summary_counts(self):
        row = self.new(amount=50)
        self.call(self.staff, 'submit', expense_id=row['id'])
        mine = self.call(self.staff, 'summary')['data']
        self.assertGreaterEqual(mine['mine']['submitted']['count'], 1)
        self.assertNotIn('to_approve', mine)
        boss = self.call(self.boss, 'summary')['data']
        self.assertGreaterEqual(boss['to_approve']['count'], 1)
        self.assertNotIn('company', boss)                     # team approver only
        self.assertEqual(self.call(self.boss, 'list', scope='all').get('error'), 'access_denied')
        gf = 'group_ids' if 'group_ids' in self.env['res.users']._fields else 'groups_id'
        admin = self.env['res.users'].create({
            'name': 'Exp Admin', 'login': 'kormi.exp.admin@example.com', 'password': PW,
            gf: [(6, 0, [self.env.ref('base.group_user').id,
                         self.env.ref('hr_expense.group_hr_expense_manager').id])]})
        self.assertIn('company', self.call(admin, 'summary')['data'])
        every = self.call(admin, 'list', scope='all')['data']['expenses']
        self.assertIn(row['id'], [e['id'] for e in every])
        self.assertEqual(self.call(self.portal, 'summary').get('error'), 'internal_only')

    def test_search_filters_and_group_by(self):
        taxi = self.new(amount=11, name='Airport taxi')
        self.new(amount=22, name='Hotel night')
        self.call(self.staff, 'submit', expense_id=taxi['id'])
        meta = self.call(self.staff, 'meta')['data']['search']
        self.assertIn('submitted', [f['key'] for f in meta['filters']])
        self.assertIn('employee', [g['key'] for g in meta['group_bys']])
        found = self.call(self.staff, 'list', search='airport')['data']['expenses']
        self.assertEqual([e['id'] for e in found], [taxi['id']])
        waiting = self.call(self.staff, 'list', filters=['submitted'])['data']['expenses']
        self.assertEqual([e['id'] for e in waiting], [taxi['id']])
        # Same section OR-ed (draft or submitted), sections AND-ed (+ paid by employee).
        both = self.call(self.staff, 'list', filters=['draft', 'submitted', 'by_employee'])['data']
        self.assertEqual(both['count'], 2)
        grouped = self.call(self.staff, 'list', group_by='status')['data']['groups']
        by_state = {g['value']: g for g in grouped}
        self.assertEqual(by_state['submitted']['count'], 1)
        self.assertEqual(by_state['submitted']['total_amount'], 11)
        one = self.call(self.staff, 'list', group_by='status', group_value='submitted')['data']
        self.assertEqual([e['id'] for e in one['expenses']], [taxi['id']])
        month = self.call(self.staff, 'list', group_by='month')['data']['groups']
        self.assertEqual(month[0]['label'], 'September 2026')
        rows = self.call(self.staff, 'list', group_by='month', group_value=month[0]['value'])
        self.assertEqual(rows['data']['count'], 2)
        # The team manager's "My Team" filter on the approval queue.
        team = self.call(self.boss, 'list', scope='to_approve', filters=['my_team'])['data']
        self.assertIn(taxi['id'], [e['id'] for e in team['expenses']])
        self.assertEqual(self.call(self.staff, 'list', group_by='nope').get('error'), 'bad_request')

    def test_form_employee_manager_choices(self):
        # A plain employee files only for themself; an approver for the team.
        self.assertFalse(self.call(self.staff, 'meta')['data']['form']['choose_employee'])
        staff_pick = self.call(self.staff, 'choices', kind='employee')['data']['choices']
        self.assertEqual([c['id'] for c in staff_pick], [self.staff_emp.id])
        refused = self.call(self.staff, 'save', data={
            'category_id': self.category.id, 'amount': 5, 'employee_id': self.other_emp.id})
        self.assertFalse(refused['success'])
        boss_pick = [c['id'] for c in self.call(self.boss, 'choices', kind='employee')['data']['choices']]
        self.assertIn(self.staff_emp.id, boss_pick)
        filed = self.call(self.boss, 'save', data={
            'category_id': self.category.id, 'amount': 7, 'employee_id': self.staff_emp.id})
        self.assertTrue(filed['success'], filed)
        self.assertEqual(filed['data']['employee']['id'], self.staff_emp.id)
        if 'manager_id' in self.env['hr.expense']._fields:        # 19, 20
            managers = [c['id'] for c in self.call(self.staff, 'choices', kind='manager')['data']['choices']]
            self.assertIn(self.boss.id, managers)
            self.assertNotIn(self.other.id, managers)
            row = self.new()
            set_manager = self.call(self.staff, 'save', expense_id=row['id'],
                                    data={'manager_id': self.boss.id})
            self.assertEqual(set_manager['data']['manager_user_id'], self.boss.id)
            bad = self.call(self.staff, 'save', expense_id=row['id'],
                            data={'manager_id': self.other.id})
            self.assertFalse(bad['success'])

    def test_avatar_links_signed_for_visible_people(self):
        self.authenticate(self.staff.login, PW)
        reply = self.url_open('/kormi/api/v1/avatars', data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call',
             'params': {'employee_ids': [self.boss_emp.id], 'user_ids': [self.boss.id]}}),
            headers={'Content-Type': 'application/json'}).json()['result']['data']
        path = reply['employees'][str(self.boss_emp.id)]
        self.assertIn(str(self.boss.id), reply['users'])
        self.logout()
        self.assertEqual(self.url_open(path).status_code, 200)       # no session needed
        self.assertEqual(self.url_open(path[:-4] + 'abcd').status_code, 404)
        self.authenticate(self.portal.login, PW)
        portal = self.url_open('/kormi/api/v1/avatars', data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': {'employee_ids': [self.boss_emp.id]}}),
            headers={'Content-Type': 'application/json'}).json()['result']['data']
        self.assertEqual(portal['employees'], {})                 # no grant, no photos

    def test_capabilities_expose_expenses(self):
        self.authenticate(self.boss.login, PW)
        response = self.url_open('/kormi/api/v1/capabilities', data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': {}}),
            headers={'Content-Type': 'application/json'})
        data = response.json()['result']['data']
        self.assertTrue(data['models']['expenses'])
        self.assertTrue(data['access']['can_approve_expenses'])


@tagged('post_install', '-at_install')
class TestPortalManagerReadsExpenses(HttpCase):
    """A portal manager whose grant has "View Scoped Expenses" reads — never
    writes — the expenses of the people in the grant's scope."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _people(cls)
        cls.grant = cls.env['kormi.access.grant'].create({
            'user_id': cls.portal.id, 'employee_id': cls.boss_emp.id,
            'role': 'manager_read', 'scope_type': 'team', 'can_view_team': True,
            'can_view_expenses': True})
        Expense = cls.env['hr.expense']
        cls.team_expense = Expense.with_user(cls.staff).create({
            'name': 'Team taxi', 'product_id': cls.category.id,
            'employee_id': cls.staff_emp.id, 'total_amount_currency': 40})
        cls.outside_expense = Expense.with_user(cls.other).create({
            'name': 'Outside taxi', 'product_id': cls.category.id,
            'employee_id': cls.other_emp.id, 'total_amount_currency': 55})

    def call(self, user, route, **params):
        return _call(self, user, route, **params)

    def test_reads_team_only(self):
        self.assertTrue(expense_access(self.portal)['expenses_read_only'])
        meta = self.call(self.portal, 'meta')['data']
        self.assertTrue(meta['read_only'])
        rows = self.call(self.portal, 'list', scope='mine')['data']['expenses']
        ids = [r['id'] for r in rows]
        self.assertIn(self.team_expense.id, ids)
        self.assertNotIn(self.outside_expense.id, ids)
        row = next(r for r in rows if r['id'] == self.team_expense.id)
        self.assertFalse(any(v for k, v in row.items() if k.startswith('can_')))
        detail = self.call(self.portal, 'get', expense_id=self.team_expense.id)['data']
        self.assertEqual(detail['name'], 'Team taxi')
        self.assertEqual(self.call(self.portal, 'get', expense_id=self.outside_expense.id)
                         .get('error'), 'not_found')
        summary = self.call(self.portal, 'summary')['data']
        self.assertTrue(summary['read_only'])

    def test_never_writes(self):
        for route, params in (('save', {'data': {'category_id': self.category.id, 'amount': 5}}),
                              ('submit', {'expense_id': self.team_expense.id}),
                              ('approve', {'expense_id': self.team_expense.id}),
                              ('delete', {'expense_id': self.team_expense.id})):
            self.assertEqual(self.call(self.portal, route, **params).get('error'),
                             'internal_only', route)
        self.assertTrue(self.team_expense.exists())

    def test_switch_off_closes_it(self):
        self.grant.can_view_expenses = False
        self.assertEqual(self.call(self.portal, 'list').get('error'), 'internal_only')
