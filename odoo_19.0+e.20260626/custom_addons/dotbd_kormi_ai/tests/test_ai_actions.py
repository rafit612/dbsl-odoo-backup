# -*- coding: utf-8 -*-
"""The assistant acting in Odoo: proposal → questions → Confirm → done."""
import base64
import json

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiAiAct#2026'


@tagged('post_install', '-at_install')
class TestAiActions(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, *groups):
            return Users.create({'name': login.split('@')[0], 'login': login, 'email': login,
                                 'password': PASSWORD,
                                 field: [(6, 0, [cls.env.ref(g).id for g in groups])]})

        cls.hr = user('kormi.act.hr@example.com', 'base.group_user', 'hr.group_hr_user',
                      'hr_holidays.group_hr_holidays_user',
                      'hr_attendance.group_hr_attendance_manager')
        cls.portal = user('kormi.act.portal@example.com', 'base.group_portal')
        cls.buddy = user('kormi.act.buddy@example.com', 'base.group_user')
        Emp = cls.env['hr.employee']
        cls.dev1 = cls.env['hr.department'].create({'name': 'Kormi Dev Web'})
        cls.dev2 = cls.env['hr.department'].create({'name': 'Kormi Dev Mobile'})
        cls.hr_emp = Emp.create({'name': 'Act Hr', 'user_id': cls.hr.id, 'department_id': cls.dev1.id})
        # Portal users reach their employee through the Kormi grant, not user_id.
        cls.boss = Emp.create({'name': 'Act Boss', 'department_id': cls.dev1.id})
        cls.worker = Emp.create({'name': 'Act Worker', 'parent_id': cls.boss.id,
                                 'department_id': cls.dev1.id})
        cls.buddy_emp = Emp.create({'name': 'Act Buddy', 'user_id': cls.buddy.id,
                                    'department_id': cls.dev1.id})
        cls.env['kormi.access.grant'].create({
            'user_id': cls.portal.id, 'employee_id': cls.boss.id, 'scope_type': 'team',
            'role': 'manager_write', 'can_view_attendance': True, 'can_view_team': True,
            'can_edit_attendance': True, 'can_request_leave': True})
        # Odoo 20 keeps time off types on work entry types.
        if 'holiday_status_id' in cls.env['hr.leave']._fields:
            cls.type_field = 'holiday_status_id'
            LType = cls.env['hr.leave.type']
            boolean = LType._fields['requires_allocation'].type == 'boolean'   # 19
            cls.ltype = LType.create({'name': 'Kormi Casual',
                                      'requires_allocation': False if boolean else 'no'})
        else:
            cls.type_field = 'work_entry_type_id'
            WType = cls.env['hr.work.entry.type']
            vals = {'name': 'Kormi Casual', 'code': 'KCAS', 'requires_allocation': False}
            if 'time_off_selectable' in WType._fields:
                vals['time_off_selectable'] = True
            cls.ltype = WType.create(vals)
        cls.config = cls.env['kormi.config'].sudo().get_singleton()
        cls.config.with_context(active_test=False).ai_model_ids.unlink()
        cls.config.write({'ai_enabled': True, 'ai_hourly_limit': 0, 'ai_audience': 'managers',
                          'ai_api_key': False})
        cls.env['kormi.ai.model'].sudo().create({
            'config_id': cls.config.id, 'provider': 'groq', 'api_key': 'k', 'model': 'big',
            'for_chat': True, 'for_image': True})

    def _call(self, user, path, **params):
        self.authenticate(user.login, PASSWORD)
        body = self.url_open('/kormi/api/v1/ai' + path, data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'}, timeout=90).json()
        return body.get('result') or body

    def _tool_then_say(self, tool, args, text='See the card.'):
        sent = []

        def fake(self_, url, headers, body):
            sent.append(json.loads(json.dumps(body, default=str)))
            if len(sent) == 1:
                return {'choices': [{'message': {'content': None, 'tool_calls': [{
                    'id': 't1', 'type': 'function',
                    'function': {'name': tool, 'arguments': json.dumps(args)}}]}}]}
            return {'choices': [{'message': {'content': text}}]}
        self.patch(type(self.env['kormi.ai.agent']), '_post', fake)
        return sent

    def _propose(self, user, tool, args, question='Do it'):
        sent = self._tool_then_say(tool, args)
        result = self._call(user, '/ask', question=question)
        self.assertTrue(result['success'], result)
        reply = json.loads(sent[1]['messages'][-1]['content'])
        return result['data'], reply

    # ── employee: ambiguity, then ready, then Confirm ───────────────────────
    def test_new_employee_asks_then_creates(self):
        data, reply = self._propose(self.hr, 'propose_employee', {
            'name': 'Nadia Karim', 'department': 'Kormi Dev', 'work_email': 'nadia@example.com'},
            'Add a new employee Nadia Karim in Kormi Dev')
        self.assertFalse(reply.get('ready', True), reply)
        self.assertEqual(reply['choices'][0]['field'], 'Department')
        self.assertIn('Kormi Dev Web', reply['choices'][0]['options'])
        self.assertTrue(any('Emergency contact' in w for w in reply['warnings']))
        card = data['actions'][0]
        self.assertEqual(card['state'], 'draft')
        # The person answers; the assistant updates the same proposal.
        data, reply = self._propose(self.hr, 'propose_employee', {
            'name': 'Nadia Karim', 'department': 'Kormi Dev Mobile',
            'work_email': 'nadia@example.com', 'action_id': reply['action_id']}, 'Mobile')
        self.assertTrue(reply['ready'])
        self.assertEqual(data['actions'][0]['id'], reply['action_id'])
        self.assertFalse(self.env['hr.employee'].search([('name', '=', 'Nadia Karim')]),
                         'nothing is written before Confirm')
        done = self._call(self.hr, '/action/confirm', action_id=reply['action_id'])['data']
        self.assertTrue(done['ok'], done)
        nadia = self.env['hr.employee'].search([('name', '=', 'Nadia Karim')])
        self.assertEqual(nadia.department_id, self.dev2)
        self.assertEqual(nadia.work_email, 'nadia@example.com')
        again = self._call(self.hr, '/action/confirm', action_id=reply['action_id'])
        self.assertEqual(again['error'], 'not_allowed', 'a proposal runs once')

    def test_someone_elses_proposal_cannot_be_confirmed(self):
        data, reply = self._propose(self.hr, 'propose_public_holiday', {
            'name': 'Kormi Day', 'date_from': '2027-03-25', 'working_schedule': 'all'})
        self.assertEqual(self._call(self.buddy, '/action/confirm',
                                    action_id=reply['action_id'])['error'], 'not_allowed')

    # ── public holiday: asks the schedule, then adds it ─────────────────────
    def test_public_holiday_asks_schedule(self):
        data, reply = self._propose(self.hr, 'propose_public_holiday', {
            'name': 'Kormi Victory Day', 'date_from': '2027-12-16'})
        self.assertIn('For all working schedules or one? (ask)', reply['missing'])
        data, reply = self._propose(self.hr, 'propose_public_holiday', {
            'name': 'Kormi Victory Day', 'date_from': '2027-12-16', 'working_schedule': 'all',
            'action_id': reply['action_id']})
        self.assertTrue(reply['ready'])
        self.assertTrue(self._call(self.hr, '/action/confirm',
                                   action_id=reply['action_id'])['data']['ok'])
        holiday = self.env['resource.calendar.leaves'].search([('name', '=', 'Kormi Victory Day')])
        self.assertTrue(holiday)
        self.assertFalse(holiday.calendar_id, 'for every working schedule')

    # ── time off: warnings about others off, then created ───────────────────
    def test_time_off_warns_and_creates(self):
        self.env['hr.leave'].sudo().create({
            'employee_id': self.buddy_emp.id, self.type_field: self.ltype.id,
            'request_date_from': '2027-02-10', 'request_date_to': '2027-02-11'})
        data, reply = self._propose(self.hr, 'propose_time_off', {
            'employee': 'Act Worker', 'leave_type': 'Kormi Casual',
            'date_from': '2027-02-10', 'date_to': '2027-02-10', 'reason': 'Family'})
        self.assertTrue(reply['ready'], reply)
        self.assertTrue(any('Act Buddy' in w for w in reply['warnings']), reply['warnings'])
        done = self._call(self.hr, '/action/confirm', action_id=reply['action_id'])['data']
        self.assertTrue(done['ok'], done)
        self.assertTrue(self.env['hr.leave'].search([('employee_id', '=', self.worker.id)]))

    # ── external manager: reads the scope, writes only their own ────────────
    def test_portal_manager_limits(self):
        data, reply = self._propose(self.portal, 'propose_employee', {'name': 'Nope Person'})
        self.assertIn('only view', reply['note'])
        self.assertNotIn('action_id', reply, 'no proposal to confirm')
        self.assertEqual(data['actions'], [])
        # Their own check-in (in the field, no internet) is allowed.
        data, reply = self._propose(self.portal, 'propose_check_in', {
            'employee': 'Act Boss', 'check_in': '2026-09-20 09:30', 'note': 'field, no internet'})
        self.assertTrue(reply['ready'], reply)
        done = self._call(self.portal, '/action/confirm', action_id=reply['action_id'])['data']
        self.assertTrue(done['ok'], done)
        self.assertTrue(self.env['hr.attendance'].search([('employee_id', '=', self.boss.id)]))
        # Not for anyone else — not even someone in their team.
        data, reply = self._propose(self.portal, 'propose_check_in', {
            'employee': 'Act Worker', 'check_in': '2026-09-20 09:30'})
        self.assertFalse(reply['ready'])
        self.assertTrue(any('only do this for Act Boss' in m for m in reply['missing']), reply)
        self.assertFalse(self.env['hr.attendance'].search([('employee_id', '=', self.worker.id)]))

    # ── arrivals: on time, within the grace period, late ────────────────────
    def test_arrivals_on_time_grace_late(self):
        from datetime import datetime, time, timedelta
        vals = {'name': 'Kormi arrivals day', 'attendance_ids': [(5, 0, 0)] + [
            (0, 0, {'dayofweek': str(d), 'hour_from': 9, 'hour_to': 17}) for d in range(7)]}
        if 'name' in self.env['resource.calendar.attendance']._fields:
            for _, _, line in vals['attendance_ids'][1:]:
                line['name'] = 'Day %s' % line['dayofweek']
        if 'tz' in self.env['resource.calendar']._fields:
            vals['tz'] = 'UTC'
        calendar = self.env['resource.calendar'].create(vals)
        # A 10-minute grace, wherever this database keeps it.
        from odoo.addons.dotbd_kormi_hr.controllers._lateness import installed_suite
        suite = installed_suite(self.env)
        if suite:
            self.env['ir.config_parameter'].sudo().set_param(
                '%s.late_check_in_after' % suite[0], '10')
        elif 'overtime_employee_threshold' in self.env.company._fields:
            self.env.company.overtime_employee_threshold = 10
        grace = bool(suite) or 'overtime_employee_threshold' in self.env.company._fields
        day = datetime.utcnow().date() - timedelta(days=1)
        nine = datetime.combine(day, time(9))
        people = {}
        for name, minutes in (('Arr OnTime', 0), ('Arr Grace', 5), ('Arr Late', 40)):
            emp = self.env['hr.employee'].create({
                'name': name, 'tz': 'UTC', 'resource_calendar_id': calendar.id,
                'department_id': self.dev1.id})
            self.env['hr.attendance'].sudo().create({
                'employee_id': emp.id, 'check_in': nine + timedelta(minutes=minutes),
                'check_out': nine + timedelta(hours=8)})
            people[name] = emp
        data, reply = self._propose(self.hr, 'arrivals', {
            'date_from': str(day), 'employee_ids': [e.id for e in people.values()]})
        got = {r['employee']: r for r in reply['rows']}
        self.assertEqual(got['Arr OnTime']['verdict'], 'on_time', reply)
        self.assertEqual(got['Arr OnTime']['first_check_in'], '09:00')
        self.assertEqual(got['Arr Late']['verdict'], 'late')
        self.assertEqual(got['Arr Late']['late_by'], '40 min')
        if grace:
            self.assertEqual(got['Arr Grace']['verdict'], 'in_grace', got['Arr Grace'])
            self.assertEqual(got['Arr Late']['past_grace_by'], '30 min')
        # A longer range: one summary line per person, same verdicts.
        data, reply = self._propose(self.hr, 'arrivals', {
            'date_from': str(day - timedelta(days=5)), 'date_to': str(day),
            'employee_ids': [e.id for e in people.values()]}, 'And the whole week?')
        summary = {r['employee']: r for r in reply['people']}
        self.assertEqual(summary['Arr Late']['late'], 1, reply)
        self.assertEqual(summary['Arr OnTime']['on_time'], 1)
        self.assertEqual(summary['Arr OnTime']['absent'], 5, 'scheduled every day, came once')
        if grace:
            self.assertEqual(summary['Arr Grace']['in_grace'], 1, summary['Arr Grace'])

    # ── check-out: closes, corrects an automatic one, never checks in ───────
    def test_check_out_never_checks_in(self):
        from datetime import datetime, timedelta
        Att = self.env['hr.attendance'].sudo()
        before = Att.search_count([('employee_id', '=', self.worker.id)])
        # Nothing open: refused, nothing created.
        data, reply = self._propose(self.hr, 'propose_check_in', {
            'employee': 'Act Worker', 'action': 'check_out'})
        self.assertFalse(reply['ready'], reply)
        self.assertTrue(any('not checked in' in m for m in reply['missing']), reply)
        self.assertEqual(Att.search_count([('employee_id', '=', self.worker.id)]), before)
        # Open: closed at the time asked.
        start = datetime.now().replace(microsecond=0) - timedelta(hours=3)
        open_att = Att.create({'employee_id': self.worker.id, 'check_in': start})
        data, reply = self._propose(self.hr, 'propose_check_in', {
            'employee': 'Act Worker', 'action': 'check_out'})
        self.assertTrue(reply['ready'], reply)
        done = self._call(self.hr, '/action/confirm', action_id=reply['action_id'])['data']
        self.assertTrue(done['ok'], done)
        self.assertTrue(open_att.check_out)
        self.assertEqual(Att.search_count([('employee_id', '=', self.worker.id)]), before + 1)
        # Closed by Odoo's automatic check-out: offered as a correction.
        if 'out_mode' in Att._fields:
            open_att.write({'out_mode': 'auto_check_out',
                            'check_out': start + timedelta(hours=1)})
            data, reply = self._propose(self.hr, 'propose_check_in', {
                'employee': 'Act Worker', 'action': 'check_out'})
            self.assertTrue(reply['ready'], reply)
            self.assertTrue(any('automatic check-out' in w for w in reply['warnings']), reply)
            self._call(self.hr, '/action/confirm', action_id=reply['action_id'])
            self.assertGreater(open_att.check_out, start + timedelta(hours=2))
            self.assertEqual(open_att.out_mode, 'manual')

    # ── expense: suggestions when the category is not found ─────────────────
    def test_expense_category_suggestions(self):
        if 'hr.expense' not in self.env:
            self.skipTest('hr_expense is not installed')
        self.env['product.product'].create({'name': 'Kormi Transport', 'can_be_expensed': True,
                                            'type': 'service'})
        data, reply = self._propose(self.hr, 'propose_expense', {
            'employee': 'Act Hr', 'category': 'Transprt', 'amount': 120})
        self.assertFalse(reply['ready'])
        options = next(c['options'] for c in reply['choices'] if c['field'] == 'Category')
        self.assertIn('Kormi Transport', options)
        # Not an expense administrator: cannot create a category.
        data, reply = self._propose(self.hr, 'propose_expense', {
            'employee': 'Act Hr', 'category': 'Kormi Fuel', 'amount': 50, 'new_category': True})
        self.assertTrue(any('only expense administrators' in m for m in reply['missing']), reply)

    # ── call: people resolved, the phone places the call ────────────────────
    def test_call_hands_over_to_the_phone(self):
        data, reply = self._propose(self.hr, 'propose_call', {'people': ['Act Buddy'], 'video': False})
        self.assertTrue(reply['ready'], reply)
        done = self._call(self.hr, '/action/confirm', action_id=reply['action_id'])['data']
        self.assertEqual(done['open']['kind'], 'call')
        self.assertEqual(done['open']['partner_ids'], [self.buddy.partner_id.id])
        self.assertFalse(done['open']['video'])

    # ── files: read into the message, kept for the record ──────────────────
    def test_attached_file_is_read_and_kept(self):
        sent = self._tool_then_say('propose_employee', {'name': 'Rina Das'})
        text = 'Name: Rina Das\nMobile: 01711000000\nEmail: rina@example.com'
        self._call(self.hr, '/ask', question='Add this person',
                   files=[{'name': 'cv.txt', 'mimetype': 'text/plain',
                           'data': base64.b64encode(text.encode()).decode()}])
        first = [m for m in sent[0]['messages'] if m['role'] == 'user'][-1]['content']
        self.assertIn('01711000000', first)
        self.assertIn('file_id=', first)
        names = [t['function']['name'] for t in sent[0]['tools']]
        self.assertIn('propose_employee', names)
