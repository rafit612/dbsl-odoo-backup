# -*- coding: utf-8 -*-
"""Memory, token savings and the AI features, with the provider scripted."""
import base64
import json

from odoo.tests.common import HttpCase, tagged

from odoo.addons.dotbd_kormi_ai.models.ai_agent import AiRefused, _compact_json
from odoo.addons.dotbd_kormi_ai.models.ai_model_line import ProviderError
from odoo.addons.dotbd_kormi_ai.models.ai_tools import tools_for

PASSWORD = 'KormiAiF#2026'


@tagged('post_install', '-at_install')
class TestAiFeatures(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, *groups):
            return Users.create({'name': login.split('@')[0], 'login': login, 'email': login,
                                 'password': PASSWORD,
                                 field: [(6, 0, [cls.env.ref(g).id for g in groups])]})

        cls.hr = user('kormi.aif.hr@example.com', 'base.group_user', 'hr.group_hr_user')
        cls.staff = user('kormi.aif.staff@example.com', 'base.group_user')
        cls.env['hr.employee'].create({'name': 'Aif Hr', 'user_id': cls.hr.id})
        cls.env['hr.employee'].create({'name': 'Aif Staff', 'user_id': cls.staff.id})
        cls.config = cls.env['kormi.config'].sudo().get_singleton()
        cls.config.with_context(active_test=False).ai_model_ids.unlink()
        cls.config.write({'ai_enabled': True, 'ai_api_key': False, 'ai_hourly_limit': 0,
                          'ai_user_daily_tokens': 0, 'ai_monthly_tokens': 0,
                          'ai_features_for_employees': True})
        Line = cls.env['kormi.ai.model'].sudo()
        cls.chat = Line.create({'config_id': cls.config.id, 'sequence': 1, 'provider': 'groq',
                                'api_key': 'k1', 'model': 'big', 'for_chat': True})
        cls.quick = Line.create({'config_id': cls.config.id, 'sequence': 2, 'provider': 'gemini',
                                 'api_key': 'k2', 'model': 'lite', 'for_chat': False,
                                 'for_quick': True, 'for_image': True})

    def _call(self, user, path, **params):
        self.authenticate(user.login, PASSWORD)
        body = self.url_open('/kormi/api/v1/ai' + path, data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'}, timeout=60).json()
        return body.get('result') or body

    def _script(self, replies):
        sent = []

        def fake(self_, url, headers, body):
            sent.append(json.loads(json.dumps(body, default=str)))
            reply = replies[min(len(sent), len(replies)) - 1]
            if isinstance(reply, Exception):
                raise reply
            return reply
        self.patch(type(self.env['kormi.ai.agent']), '_post', fake)
        return sent

    @staticmethod
    def _say(text):
        return {'choices': [{'message': {'content': text}}],
                'usage': {'prompt_tokens': 100, 'completion_tokens': 20}}

    # ── Token savings ───────────────────────────────────────────────────────
    def test_only_the_tools_a_question_needs(self):
        self.assertIn('late_arrivals', tools_for('Who was late today?'))
        self.assertNotIn('payroll', tools_for('Who was late today?'))
        self.assertIn('time_off', tools_for('আগামী সপ্তাহে কে ছুটিতে?'))
        self.assertIsNone(tools_for('Hello there'), 'unknown questions get every tool')
        sent = self._script([self._say('Nobody.')])
        self._call(self.hr, '/ask', question='Who was late today?')
        names = [t['function']['name'] for t in sent[0]['tools']]
        self.assertIn('late_arrivals', names)
        self.assertNotIn('payroll', names)
        self.assertLess(len(names), 10)

    def test_tool_results_are_compact(self):
        data = {'rows': [{'name': 'x%d' % i, 'empty': None, 'n': 1.23456} for i in range(40)],
                'total': 0, 'blank': ''}
        out = json.loads(_compact_json(data))
        self.assertEqual(len(out['rows']), 26)          # 25 + a note
        self.assertNotIn('empty', out['rows'][0])
        self.assertEqual(out['rows'][0]['n'], 1.23)
        self.assertIn('total', out)
        self.assertNotIn('blank', out)

    def test_fixed_prompt_first_person_last(self):
        sent = self._script([self._say('ok')])
        self._call(self.hr, '/ask', question='Hello there')
        system = sent[0]['messages'][0]['content']
        self.assertTrue(system.startswith('You are the HR assistant'))
        self.assertGreater(system.index('The person asking is'), system.index('Reply in the language'))

    def test_same_question_is_answered_once(self):
        sent = self._script([self._say('Ten days.')])
        first = self._call(self.hr, '/ask', question='How many casual leave days?')
        again = self._call(self.hr, '/ask', question='How many casual leave days?')
        self.assertEqual(len(sent), 1, 'the second came from the cache')
        self.assertTrue(again['data'].get('cached'))
        self.assertEqual(again['data']['answer'], first['data']['answer'])

    def test_budget_used_up_hides_everything(self):
        self.config.ai_user_daily_tokens = 50
        self.env['kormi.ai.log'].sudo().create({'user_id': self.hr.id, 'question': 'x',
                                                'input_tokens': 60})
        self.assertEqual(self._call(self.hr, '/ask', question='Hi?')['error'], 'ai_budget')
        features = self._call(self.hr, '/features')['data']
        self.assertFalse(any(features.values()))

    # ── Memory ──────────────────────────────────────────────────────────────
    def test_conversation_continues_on_the_server(self):
        sent = self._script([self._say('Nineteen people.'), self._say('Twelve of them.')])
        first = self._call(self.hr, '/ask', question='How many employees are there?')
        cid = first['data']['conversation_id']
        self._call(self.hr, '/ask', question='And in Software?', conversation_id=cid)
        texts = [m['content'] for m in sent[1]['messages'] if m['role'] != 'system']
        self.assertEqual(texts[0], 'How many employees are there?')
        self.assertIn('Nineteen people.', texts)
        conv = self._call(self.hr, '/conversation', conversation_id=cid)['data']
        self.assertEqual(len(conv['messages']), 4)
        # Nobody else can open it.
        self.assertEqual(self._call(self.staff, '/conversation', conversation_id=cid)['error'],
                         'not_found')

    def test_remember_and_forget(self):
        self._script([
            {'choices': [{'message': {'content': None, 'tool_calls': [{
                'id': 'r1', 'type': 'function', 'function': {
                    'name': 'remember', 'arguments': '{"fact": "Answer me in Bangla"}'}}]}}]},
            self._say('Saved.')])
        self._call(self.hr, '/ask', question='Remember that I want answers in Bangla')
        memories = self._call(self.hr, '/memories')['data']['memories']
        self.assertEqual([m['text'] for m in memories], ['Answer me in Bangla'])
        sent = self._script([self._say('ok')])
        self._call(self.hr, '/ask', question='Hello there again')
        self.assertIn('Answer me in Bangla', sent[0]['messages'][0]['content'])
        self.assertEqual(self._call(self.staff, '/memories')['data']['memories'], [],
                         'memories are personal')
        left = self._call(self.hr, '/memories', delete_id=memories[0]['id'])['data']['memories']
        self.assertEqual(left, [])

    # ── Features ────────────────────────────────────────────────────────────
    def test_availability_follows_role_and_lines(self):
        hr = self._call(self.hr, '/features')['data']
        self.assertTrue(hr['insights'] and hr['report'] and hr['digest'])
        staff = self._call(self.staff, '/features')['data']
        self.assertFalse(staff['insights'], 'insights are for HR and managers')
        self.assertTrue(staff['digest'], 'self-service for employees')
        # Every text line resting: nothing is offered.
        self.env['kormi.ai.model'].sudo().search([]).write(
            {'resting_until': '2099-01-01 00:00:00'})
        self.assertFalse(any(self._call(self.hr, '/features')['data'].values()))

    def test_insights_quick_line_first_and_cached(self):
        sent = self._script([self._say(json.dumps({'items': [
            {'text': '3 people were late today.', 'tone': 'warn', 'link': 'late'},
            {'text': 'bad', 'tone': 'weird', 'link': 'nowhere'}]}))])
        data = self._call(self.hr, '/insights', language='bn')['data']
        self.assertEqual(sent[0]['model'], 'lite', 'quick lines first')
        self.assertEqual(data['items'][0]['link'], 'late')
        self.assertEqual(data['items'][1]['tone'], 'info')
        self.assertIsNone(data['items'][1]['link'])
        self.assertIn('Bangla', sent[0]['messages'][1]['content'])
        self._call(self.hr, '/insights', language='bn')
        self.assertEqual(len(sent), 1, 'cached for the morning')

    def test_feature_hides_when_ai_fails(self):
        self._script([ProviderError(429, 'quota per day', rest=0)])
        result = self._call(self.hr, '/insights')
        self.assertFalse(result['success'])
        self.assertEqual(result['error'], 'ai_all_busy')

    def test_nonsense_reply_tries_the_next_line(self):
        sent = self._script([self._say('not json at all'),
                             self._say('{"items": [{"text": "All fine.", "tone": "good"}]}')])
        data = self._call(self.hr, '/insights')['data']
        self.assertEqual(data['items'][0]['text'], 'All fine.')
        self.assertEqual([b['model'] for b in sent], ['lite', 'big'])

    def test_receipt_reading(self):
        category = self.env['product.product'].create({
            'name': 'Aif Taxi', 'can_be_expensed': True, 'type': 'service'})
        sent = self._script([self._say(json.dumps({
            'amount': '1,250.50', 'currency': 'usd', 'date': '2026-09-20', 'vendor': 'Uber',
            'description': 'Ride to client', 'category_id': category.id}))])
        image = base64.b64encode(b'\xff\xd8\xff fake jpeg').decode()
        data = self._call(self.staff, '/receipt', image=image, mimetype='image/jpeg')['data']
        self.assertEqual(data['amount'], 1250.5)
        self.assertEqual(data['category_id'], category.id)
        self.assertEqual(data['date'], '2026-09-20')
        self.assertEqual(sent[0]['model'], 'lite', 'the Image line reads it')
        self.assertTrue(sent[0]['messages'][1]['content'][1]['image_url']['url']
                        .startswith('data:image/jpeg;base64,'))

    def test_plain_words_search_only_known_keys(self):
        if 'hr.expense' not in self.env:
            self.skipTest('no expenses')
        self._script([self._say(json.dumps({
            'search': 'taxi', 'search_in': 'name', 'filters': ['submitted', 'hack_me'],
            'group_by': 'employee'}))])
        data = self._call(self.hr, '/search', text='submitted taxi expenses by person',
                          target='expenses', scope='mine')['data']
        self.assertEqual(data['filters'], ['submitted'])
        self.assertEqual(data['group_by'], 'employee')

    def test_monthly_report_markdown_and_pdf_fallback(self):
        self._script([self._say('# September 2026\n\n| Name | Late |\n|---|---|\n| A | 2 |')])
        data = self._call(self.hr, '/report', month='2026-09', language='en', pdf=True)['data']
        self.assertIn('September 2026', data['markdown'])
        self.assertIn('pdf', data)               # a PDF, or None where wkhtmltopdf is missing

    def test_digest_of_unread(self):
        self.env['kormi.notification'].sudo().create({
            'user_id': self.staff.id, 'kind': 'leave_decision', 'title': 'Time off approved',
            'body': 'Your leave for 2 Oct is approved.'})
        self._script([self._say('{"items": [{"text": "Your leave is approved.", "tab": "leave"}]}')])
        data = self._call(self.staff, '/digest')['data']
        self.assertEqual(data['items'][0]['tab'], 'leave')
        self.assertGreaterEqual(data['unread'], 1)

    def test_voice_detects_any_language(self):
        Line = self.env['kormi.ai.model'].sudo()
        Line.create({'config_id': self.config.id, 'sequence': 5, 'provider': 'groq',
                     'api_key': 'k', 'model': 'whisper-large-v3-turbo', 'for_chat': False,
                     'for_listen': True})
        Line.create({'config_id': self.config.id, 'sequence': 9, 'provider': 'groq',
                     'api_key': 'k', 'model': 'whisper-large-v3', 'for_chat': False,
                     'for_listen': True})
        from odoo.addons.dotbd_kormi_ai.models import ai_agent as agent_mod
        used = []

        class Reply:
            status_code = 200

            def json(self):
                return {'text': 'आज कौन देर से आया?', 'language': 'hindi'}

        def fake_post(url, headers, body=None, files=None, data=None, **k):
            used.append(data)
            return Reply()
        self.patch(agent_mod, 'post', fake_post)
        self._script([self._say('आज कोई देर से नहीं आया।')])
        result = self._call(self.hr, '/voice', audio=base64.b64encode(b'RIFF').decode(),
                            format='wav', language='auto', speak=False)['data']
        self.assertEqual(result['language'], 'hi')
        self.assertNotIn('language', used[0], 'no hint: detected')
        self.assertEqual(used[0]['model'], 'whisper-large-v3', 'turbo only as a last resort')

    def test_admin_can_clean_ai_storage(self):
        self._script([self._say('Ten days.')])
        self._call(self.hr, '/ask', question='How many casual leave days?')
        self.assertTrue(self.env['kormi.ai.cache'].sudo().search_count([]))
        self.assertIn('cached answers', self.config.ai_storage_info)
        self.config.action_ai_clear_cache()
        self.assertFalse(self.env['kormi.ai.cache'].sudo().search_count([]))
        self.config.action_ai_clear_conversations()
        self.assertFalse(self.env['kormi.ai.conversation'].sudo().search_count([]))
        # Old history goes by itself.
        self.config.ai_keep_days = 30
        old = self.env['kormi.ai.conversation'].sudo().create({
            'user_id': self.hr.id, 'last_at': '2020-01-01 00:00:00'})
        self.env['kormi.ai.cache']._gc_expired()
        self.assertFalse(old.exists())
