# -*- coding: utf-8 -*-
"""The assistant end to end, with the provider replaced by a script."""
import json

from odoo.tests.common import HttpCase, tagged

from odoo.addons.dotbd_kormi_ai.models.ai_model_line import ProviderError, detect_provider

PASSWORD = 'KormiAi#2026'


@tagged('post_install', '-at_install')
class TestAi(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, *groups):
            return Users.create({'name': login.split('@')[0], 'login': login, 'email': login,
                                 'password': PASSWORD,
                                 field: [(6, 0, [cls.env.ref(g).id for g in groups])]})

        cls.hr = user('kormi.ai.hr@example.com', 'base.group_user', 'hr.group_hr_user')
        cls.boss = user('kormi.ai.boss@example.com', 'base.group_user')
        cls.staff = user('kormi.ai.staff@example.com', 'base.group_user')
        Emp = cls.env['hr.employee']
        cls.boss_emp = Emp.create({'name': 'Ai Boss', 'user_id': cls.boss.id})
        Emp.create({'name': 'Ai Report One', 'parent_id': cls.boss_emp.id})
        Emp.create({'name': 'Ai Report Two', 'parent_id': cls.boss_emp.id})
        Emp.create({'name': 'Ai Staff', 'user_id': cls.staff.id})
        cls.config = cls.env['kormi.config'].sudo().get_singleton()
        # Start from the one line made from the key below, whatever the
        # database already has.
        cls.config.with_context(active_test=False).ai_model_ids.unlink()
        cls.env['kormi.ai.knowledge'].sudo().with_context(active_test=False).search([]).unlink()
        cls.config.write({'ai_enabled': True, 'ai_api_key': 'test-key',
                          'ai_provider': 'anthropic', 'ai_hourly_limit': 30})

    def _call(self, user, path, **params):
        self.authenticate(user.login, PASSWORD)
        body = self.url_open('/kormi/api/v1/ai' + path, data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'}, timeout=60).json()
        return body.get('result') or body

    def _script(self, replies):
        """Replace the provider: each call returns the next reply and records
        the request it was sent."""
        sent = []

        def fake(self_, url, headers, body):
            sent.append(json.loads(json.dumps(body, default=str)))
            return replies[min(len(sent), len(replies)) - 1]
        self.patch(type(self.env['kormi.ai.agent']), '_post', fake)
        return sent

    def test_who_may_ask(self):
        self.assertTrue(self._call(self.hr, '/status')['data']['available'])
        self.assertTrue(self._call(self.boss, '/status')['data']['available'], 'managers may ask')
        self.assertEqual(self._call(self.staff, '/status')['data']['code'], 'ai_not_allowed')
        self.config.ai_audience = 'hr'
        self.assertEqual(self._call(self.boss, '/status')['data']['code'], 'ai_not_allowed')
        self.config.ai_model_ids.write({'active': False})
        self.assertEqual(self._call(self.hr, '/status')['data']['code'], 'ai_not_configured')
        self.config.ai_enabled = False
        self.assertEqual(self._call(self.hr, '/status')['data']['code'], 'ai_disabled')

    def test_anthropic_tool_loop_and_log(self):
        sent = self._script([
            {'stop_reason': 'tool_use', 'usage': {'input_tokens': 10, 'output_tokens': 5},
             'content': [{'type': 'tool_use', 'id': 't1', 'name': 'headcount', 'input': {}}]},
            {'stop_reason': 'end_turn', 'usage': {'input_tokens': 20, 'output_tokens': 7},
             'content': [{'type': 'text', 'text': 'You have 3 people.'}]},
        ])
        result = self._call(self.boss, '/ask', question='How many people are in my team?')
        self.assertTrue(result['success'], result)
        self.assertEqual(result['data']['answer'], 'You have 3 people.')
        self.assertEqual(result['data']['tools_used'], ['headcount'])
        # Scripted provider: the second request carries the tool's result.
        tool_result = sent[1]['messages'][-1]['content'][0]
        self.assertEqual(tool_result['type'], 'tool_result')
        counts = json.loads(tool_result['content'])
        # The same people the Employees app shows this manager, no more.
        visible = self.env['hr.employee'].with_user(self.boss).search_count(
            [('company_id', 'in', self.boss.company_ids.ids)])
        self.assertEqual(counts['total'], visible)
        self.assertIn('HR assistant', sent[0]['system'])
        log = self.env['kormi.ai.log'].sudo().search([('user_id', '=', self.boss.id)], limit=1)
        self.assertEqual(log.tools_used, 'headcount')
        self.assertEqual(log.input_tokens, 30)

    def test_openai_compatible_loop(self):
        self.config.write({'ai_provider': 'openai', 'ai_base_url': 'https://example.invalid/v1'})
        sent = self._script([
            {'choices': [{'message': {'content': None, 'tool_calls': [{
                'id': 'c1', 'type': 'function',
                'function': {'name': 'find_employees', 'arguments': '{"query": "Report"}'}}]}}]},
            {'choices': [{'message': {'content': 'Two people match.'}}]},
        ])
        result = self._call(self.hr, '/ask', question='Who is called Report?')
        self.assertEqual(result['data']['answer'], 'Two people match.')
        tool_msg = sent[1]['messages'][-1]
        self.assertEqual(tool_msg['role'], 'tool')
        names = [e['name'] for e in json.loads(tool_msg['content'])['employees']]
        self.assertEqual(sorted(names), ['Ai Report One', 'Ai Report Two'])

    def test_rate_limit_and_failure(self):
        self.config.ai_hourly_limit = 1
        self._script([{'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': 'ok'}]}])
        self.assertTrue(self._call(self.hr, '/ask', question='Hello?')['success'])
        self.assertEqual(self._call(self.hr, '/ask', question='Again?')['error'], 'rate_limited')

        self.config.ai_hourly_limit = 0

        def outage(self_, url, headers, body):
            raise ProviderError(529, 'overloaded', rest=0)
        self.patch(type(self.env['kormi.ai.agent']), '_post', outage)
        self.assertEqual(self._call(self.hr, '/ask', question='Anything?')['error'], 'ai_all_busy')

        def bad_key(self_, url, headers, body):
            raise ProviderError(401, 'invalid x-api-key', rest=0)
        self.patch(type(self.env['kormi.ai.agent']), '_post', bad_key)
        refused = self._call(self.hr, '/ask', question='Anything?')
        self.assertEqual(refused['error'], 'ai_key_invalid')
        self.assertIn('administrator', refused['message'])
        log = self.env['kormi.ai.log'].sudo().search([('user_id', '=', self.hr.id)], limit=1)
        self.assertEqual(log.state, 'failed')
        self.assertIn('401', log.error)

    def test_attendance_uses_attendance_rights(self):
        # The manager has no attendance rights: their attendance report may
        # only cover themselves, whatever the model asks for.
        sent = self._script([
            {'stop_reason': 'tool_use', 'content': [{'type': 'tool_use', 'id': 't1',
             'name': 'attendance_report',
             'input': {'date_from': '2026-01-01', 'date_to': '2026-01-31'}}]},
            {'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': 'Done.'}]},
        ])
        self._call(self.boss, '/ask', question='Attendance in January?')
        report = json.loads(sent[1]['messages'][-1]['content'][0]['content'])
        self.assertEqual([r['employee'] for r in report['rows']], ['Ai Boss'])

    def test_leave_balance_of_someone_else_is_refused(self):
        other = self.env['hr.employee'].search([('name', '=', 'Ai Staff')])
        sent = self._script([
            {'stop_reason': 'tool_use', 'content': [{'type': 'tool_use', 'id': 't1',
             'name': 'leave_balance', 'input': {'employee_id': other.id}}]},
            {'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': 'Not allowed.'}]},
        ])
        self._call(self.boss, '/ask', question="What is Ai Staff's balance?")
        result = json.loads(sent[1]['messages'][-1]['content'][0]['content'])
        self.assertIn('error', result)

    # ── Model lines: fallback, all out, setup from a key ────────────────────
    def _lines(self, *specs):
        self.config.ai_model_ids.unlink()
        self.config.write({'ai_api_key': False})
        Line = self.env['kormi.ai.model'].sudo()
        return [Line.create({'config_id': self.config.id, 'sequence': i, 'provider': p,
                             'api_key': 'k%d' % i, 'model': m, **caps})
                for i, (p, m, caps) in enumerate(specs, 1)]

    def test_next_line_answers_when_first_is_out(self):
        first, second = self._lines(('gemini', 'gemini-3.6-flash', {'for_chat': True}),
                                    ('groq', 'openai/gpt-oss-120b', {'for_chat': True}))
        asked = []

        def fake(self_, url, headers, body):
            asked.append(body['model'])
            if body['model'] == 'gemini-3.6-flash':
                raise ProviderError(429, 'quota exceeded per day', rest=3600)
            return {'choices': [{'message': {'content': 'From Groq.'}}]}
        self.patch(type(self.env['kormi.ai.agent']), '_post', fake)
        result = self._call(self.hr, '/ask', question='Hello?')
        self.assertEqual(result['data']['answer'], 'From Groq.')
        self.assertEqual(result['data']['model'], 'openai/gpt-oss-120b')
        self.assertEqual(asked, ['gemini-3.6-flash', 'openai/gpt-oss-120b'])
        first.invalidate_recordset()
        self.assertTrue(first.resting_until, 'the full line rests')
        # While it rests, questions go straight to the next line.
        asked.clear()
        self._call(self.hr, '/ask', question='Again?')
        self.assertEqual(asked, ['openai/gpt-oss-120b'])

    def test_all_lines_out_stops_with_a_warning(self):
        self._lines(('gemini', 'a', {'for_chat': True}), ('groq', 'b', {'for_chat': True}))

        def busy(self_, url, headers, body):
            raise ProviderError(503, 'high demand', rest=30)
        self.patch(type(self.env['kormi.ai.agent']), '_post', busy)
        result = self._call(self.hr, '/ask', question='Hello?')
        self.assertEqual(result['error'], 'ai_all_busy')
        self.assertIn('limit', result['message'])

    def test_detect_provider_from_key(self):
        self.assertEqual(detect_provider('gsk_abc'), 'groq')
        self.assertEqual(detect_provider('AIzaSyXX'), 'gemini')
        self.assertEqual(detect_provider('AQ.Ab8RN6'), 'gemini')
        self.assertEqual(detect_provider('sk-ant-api03'), 'anthropic')
        self.assertEqual(detect_provider('sk-proj-xyz'), 'openai')
        self.assertFalse(detect_provider('hello'))

    def test_setup_adds_recommended_models_in_quality_order(self):
        self._lines()
        from odoo.addons.dotbd_kormi_ai.models import ai_model_line as aml

        class Reply:
            status_code = 200

            def __init__(self, data):
                self._data = data

            def json(self):
                return self._data
        listed = ['models/gemini-3.6-flash', 'models/gemini-3.1-flash-lite',
                  'models/gemini-3.8-flash-tts', 'models/gemini-2.0-old']
        self.patch(aml.requests, 'get', lambda *a, **k: Reply({'data': [{'id': m} for m in listed]}))
        self.patch(aml, 'post', lambda url, headers, body=None, **k: Reply(
            {'choices': [{'message': {'tool_calls': [{'id': 'x'}]}}]}))
        wizard = self.env['kormi.ai.setup'].create({'config_id': self.config.id,
                                                    'api_key': 'AQ.testkey'})
        self.assertEqual(wizard.provider, 'gemini')
        wizard.action_add()
        lines = self.config.ai_model_ids.sorted('sequence')
        self.assertEqual(lines.mapped('model'),
                         ['gemini-3.8-flash-tts', 'gemini-3.6-flash', 'gemini-3.1-flash-lite'])
        chat = lines.filtered('for_chat')
        self.assertEqual(chat.mapped('model'), ['gemini-3.6-flash', 'gemini-3.1-flash-lite'],
                         'best answers first')
        tts = lines.filtered(lambda l: l.model == 'gemini-3.8-flash-tts')
        self.assertTrue(tts.for_speak and not tts.for_chat)
        self.assertTrue(chat[0].for_listen, 'Gemini 3.6 Flash also listens')
        self.assertIn('not offered', wizard.result)

    def test_setup_takes_two_keys_and_switches_on(self):
        self._lines()
        self.config.ai_enabled = False
        from odoo.addons.dotbd_kormi_ai.models import ai_model_line as aml

        class Reply:
            status_code = 200

            def __init__(self, data):
                self._data = data

            def json(self):
                return self._data
        groq_model = aml.RECOMMENDED['groq'][0][0]

        def listing(url, *a, **k):
            ids = [groq_model] if 'groq' in url else ['models/gemini-3.6-flash']
            return Reply({'data': [{'id': m} for m in ids]})
        self.patch(aml.requests, 'get', listing)
        self.patch(aml, 'post', lambda url, headers, body=None, **k: Reply(
            {'choices': [{'message': {'tool_calls': [{'id': 'x'}]}}]}))
        wizard = self.env['kormi.ai.setup'].create({
            'config_id': self.config.id, 'api_key': 'gsk_first', 'api_key_2': 'AQ.second'})
        wizard.action_add()
        lines = self.config.ai_model_ids
        self.assertEqual(set(lines.mapped('provider')), {'groq', 'gemini'})
        self.assertEqual(lines.filtered(lambda l: l.provider == 'gemini').api_key, 'AQ.second')
        self.assertTrue(self.config.ai_enabled, 'keys added: the assistant is on')

    # ── Knowledge: rules, skills, documents, audiences ──────────────────────
    def test_rules_skills_and_documents(self):
        K = self.env['kormi.ai.knowledge'].sudo()
        K.create({'name': 'No salaries', 'kind': 'rule', 'content': 'Never reveal salaries.'})
        K.create({'name': 'Monthly report', 'kind': 'skill',
                  'content': 'Use attendance_report for the whole month.'})
        K.create({'name': 'Leave Policy 2026', 'kind': 'policy',
                  'content': 'Casual leave: 10 days a year. Sick leave: 14 days.'})
        K.create({'name': 'HR salary bands', 'kind': 'reference', 'audience': 'hr',
                  'content': 'Band A: casual leave rules differ.'})
        sent = self._script([
            {'stop_reason': 'tool_use', 'content': [{'type': 'tool_use', 'id': 't1',
             'name': 'search_company_documents', 'input': {'query': 'casual leave'}}]},
            {'stop_reason': 'end_turn', 'content': [{'type': 'text',
             'text': 'You get 10 days [Leave Policy 2026].'}]},
        ])
        result = self._call(self.boss, '/ask', question='How much casual leave do I get?')
        system = sent[0]['system']
        self.assertIn('Never reveal salaries.', system)
        self.assertIn('Use attendance_report for the whole month.', system)
        self.assertIn('Leave Policy 2026', system)
        self.assertNotIn('HR salary bands', system, 'HR-only document hidden from a manager')
        found = json.loads(sent[1]['messages'][-1]['content'][0]['content'])['documents']
        self.assertEqual([d['title'] for d in found], ['Leave Policy 2026'])
        self.assertEqual(result['data']['references'][0]['title'], 'Leave Policy 2026')
        # HR sees the HR-only document too.
        self._script([{'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': 'ok'}]}])
        sent = self._script([{'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': 'ok'}]}])
        self._call(self.hr, '/ask', question='Bands?')
        self.assertIn('HR salary bands', sent[0]['system'])

    def test_pdf_policy_text_is_read(self):
        import base64
        text = b'Overtime policy: overtime is paid at 1.5x after 48 hours a week.'
        doc = self.env['kormi.ai.knowledge'].sudo().create({
            'name': 'Overtime', 'kind': 'policy', 'file': base64.b64encode(text).decode(),
            'file_name': 'overtime.txt'})
        self.assertIn('1.5x', doc.file_text)
        hits = self.env['kormi.ai.knowledge'].search_documents('manager', 'overtime paid')
        self.assertEqual(hits[0]['title'], 'Overtime')

    # ── Voice ───────────────────────────────────────────────────────────────
    def test_voice_turn_listens_answers_and_speaks(self):
        import base64
        self._lines(('groq', 'whisper-large-v3', {'for_chat': False, 'for_listen': True}),
                    ('gemini', 'gemini-3.6-flash', {'for_chat': True}),
                    ('gemini', 'gemini-3.8-flash-tts', {'for_chat': False, 'for_speak': True}))
        from odoo.addons.dotbd_kormi_ai.models import ai_model_line as aml
        from odoo.addons.dotbd_kormi_ai.models import ai_agent as agent_mod

        class Reply:
            status_code = 200

            def json(self):
                return {'text': 'আজ কতজন দেরিতে এসেছে?'}
        heard = {}

        def fake_post(url, headers, body=None, files=None, data=None, **k):
            heard.update(url=url, data=data)
            return Reply()
        self.patch(agent_mod, 'post', fake_post)
        pcm = base64.b64encode(b'\x00\x01' * 100).decode()

        def fake(self_, url, headers, body):
            if 'generateContent' in url:
                return {'candidates': [{'content': {'parts': [{'inlineData': {
                    'mimeType': 'audio/l16; rate=24000', 'data': pcm}}]}}]}
            self.assertIn('spoken', body['messages'][0]['content'])
            return {'choices': [{'message': {'content': 'আজ দুইজন দেরিতে এসেছেন।'}}]}
        self.patch(type(self.env['kormi.ai.agent']), '_post', fake)
        result = self._call(self.boss, '/voice', audio=base64.b64encode(b'RIFFfake').decode(),
                            format='wav', language='bn_BD')
        self.assertTrue(result['success'], result)
        self.assertEqual(heard['data']['language'], 'bn')
        self.assertIn('/audio/transcriptions', heard['url'])
        self.assertEqual(result['data']['question'], 'আজ কতজন দেরিতে এসেছে?')
        self.assertEqual(result['data']['speech']['mime'], 'audio/wav')
        self.assertTrue(base64.b64decode(result['data']['speech']['audio']).startswith(b'RIFF'))
        log = self.env['kormi.ai.log'].sudo().search([('user_id', '=', self.boss.id)], limit=1)
        self.assertEqual(log.channel, 'voice')

    def test_no_speak_line_means_the_phone_speaks(self):
        self._lines(('gemini', 'gemini-3.6-flash', {'for_chat': True}))
        result = self._call(self.hr, '/speak', text='Hello')
        self.assertTrue(result['success'])
        self.assertIsNone(result['data']['speech'])
        self.assertFalse(self._call(self.hr, '/status')['data']['voice_out'])
