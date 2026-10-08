# -*- coding: utf-8 -*-
"""Kormi AI in Discuss: a chat with the bot is answered in the background,
with the same assistant; actions wait for "confirm"."""
import json

from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAiDiscuss(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        cls.hr = Users.create({'name': 'Disc Hr', 'login': 'kormi.disc.hr@example.com',
                               field: [(6, 0, [cls.env.ref('base.group_user').id,
                                               cls.env.ref('hr.group_hr_user').id,
                                               cls.env.ref('hr_holidays.group_hr_holidays_manager').id])]})
        cls.other = Users.create({'name': 'Disc Other', 'login': 'kormi.disc.other@example.com',
                                  field: [(6, 0, [cls.env.ref('base.group_user').id])]})
        cls.env['hr.employee'].create({'name': 'Disc Hr', 'user_id': cls.hr.id})
        cls.config = cls.env['kormi.config'].sudo().get_singleton()
        cls.config.with_context(active_test=False).ai_model_ids.unlink()
        cls.config.write({'ai_enabled': True, 'ai_hourly_limit': 0, 'ai_audience': 'managers',
                          'ai_api_key': False})
        cls.env['kormi.ai.model'].sudo().create({
            'config_id': cls.config.id, 'provider': 'groq', 'api_key': 'k', 'model': 'big',
            'for_chat': True})
        cls.bot = cls.env.ref('dotbd_kormi_ai.partner_kormi_ai')

    def _llm(self, *replies):
        """The model answers each call with the next reply (text or a tool call)."""
        queue = list(replies)

        def fake(self_, url, headers, body):
            reply = queue.pop(0) if queue else 'OK.'
            if isinstance(reply, tuple):
                name, args = reply
                return {'choices': [{'message': {'content': None, 'tool_calls': [{
                    'id': 't1', 'type': 'function',
                    'function': {'name': name, 'arguments': json.dumps(args)}}]}}]}
            return {'choices': [{'message': {'content': reply}}]}
        self.patch(type(self.env['kormi.ai.agent']), '_post', fake)

    def _say(self, channel, text):
        channel.with_user(self.hr).message_post(body=text, message_type='comment',
                                                subtype_xmlid='mail.mt_comment')
        self.env['kormi.ai.discuss.job']._cron_answer()
        return channel.message_ids.filtered(lambda m: m.author_id == self.bot)[:1]

    def test_answers_in_the_chat(self):
        chat = self.env['kormi.ai.discuss']._chat_for(self.hr)
        self.assertEqual(chat.channel_type, 'chat')
        self._llm('We have **3** people.')
        reply = self._say(chat, 'How many employees?')
        self.assertIn('<b>3</b>', reply.body)
        conversation = self.env['kormi.ai.conversation'].search(
            [('discuss_channel_id', '=', chat.id)])
        self.assertEqual(conversation.user_id, self.hr)
        self.assertEqual(len(conversation.message_ids), 2, 'question and answer kept')

    def test_tools_work_from_discuss(self):
        # The attendance tools reuse the app's helpers, which read the web
        # request; a Discuss answer runs in the background without one.
        chat = self.env['kormi.ai.discuss']._chat_for(self.hr)
        sent = []
        real = type(self.env['kormi.ai.agent'])._post

        def fake(self_, url, headers, body):
            sent.append(body)
            if len(sent) == 1:
                return {'choices': [{'message': {'content': None, 'tool_calls': [{
                    'id': 't1', 'type': 'function',
                    'function': {'name': 'late_arrivals', 'arguments': '{"date": "2026-09-24"}'}}]}}]}
            return {'choices': [{'message': {'content': 'Nobody was late.'}}]}
        self.patch(type(self.env['kormi.ai.agent']), '_post', fake)
        reply = self._say(chat, 'Who was late on 24 September?')
        self.assertIn('Nobody was late', reply.body)
        tool_result = json.loads(sent[1]['messages'][-1]['content'])
        self.assertNotIn('error', tool_result, tool_result)

    def test_action_waits_for_confirm(self):
        chat = self.env['kormi.ai.discuss']._chat_for(self.hr)
        self._llm(('propose_public_holiday', {'name': 'Kormi Disc Day', 'date_from': '2027-03-25',
                                              'working_schedule': 'all'}),
                  'Here is the holiday — press confirm.')
        reply = self._say(chat, 'Add Kormi Disc Day on 25 March 2027 for everyone')
        self.assertIn('confirm', reply.body)
        Leaves = self.env['resource.calendar.leaves']
        self.assertFalse(Leaves.search([('name', '=', 'Kormi Disc Day')]), 'nothing before confirm')
        reply = self._say(chat, 'confirm')
        self.assertIn('✓', reply.body)
        self.assertTrue(Leaves.search([('name', '=', 'Kormi Disc Day')]))

    def _every_day(self):
        vals = {'name': 'Kormi brief all week', 'attendance_ids': [(5, 0, 0)] + [
            (0, 0, {'dayofweek': str(d), 'hour_from': 9, 'hour_to': 17}) for d in range(7)]}
        if 'name' in self.env['resource.calendar.attendance']._fields:
            for _, _, line in vals['attendance_ids'][1:]:
                line['name'] = 'Day %s' % line['dayofweek']
        return self.env['resource.calendar'].create(vals)

    def test_daily_brief_employee_and_manager(self):
        from datetime import datetime, time, timedelta
        calendar = self._every_day()
        field = 'group_ids' if 'group_ids' in self.env['res.users']._fields else 'groups_id'
        staff = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Disc Staff', 'login': 'kormi.disc.staff@example.com',
            field: [(6, 0, [self.env.ref('base.group_user').id])]})
        emp = self.env['hr.employee'].create({'name': 'Disc Staff', 'user_id': staff.id,
                                              'tz': 'UTC', 'resource_calendar_id': calendar.id})
        self.env['hr.employee'].search([('user_id', '=', self.hr.id)]).write(
            {'resource_calendar_id': calendar.id, 'tz': 'UTC'})
        yesterday = datetime.combine(datetime.utcnow().date() - timedelta(days=1), time(9, 5))
        self.env['hr.attendance'].sudo().create({'employee_id': emp.id, 'check_in': yesterday,
                                                 'check_out': yesterday + timedelta(hours=8)})
        self._llm('{"items": [{"text": "Two people were late today.", "tone": "warn"}]}',
                  '{"items": []}')
        self.env['kormi.ai.discuss']._cron_daily_brief()
        bot_says = lambda user: self.env['kormi.ai.discuss']._chat_for(user).message_ids.filtered(
            lambda m: m.author_id == self.bot)[:1].body or ''
        mine = bot_says(staff)
        self.assertIn('your day', mine)
        self.assertIn('Yesterday you were', mine)
        team = bot_says(self.hr)
        self.assertIn('your team today', team)

    def test_other_chats_are_left_alone(self):
        Channel = self.env['discuss.channel'].with_user(self.hr)
        getter = getattr(Channel, '_get_or_create_chat', None)
        if getter:
            try:
                chat = getter([self.other.partner_id.id], pin=True)
            except TypeError:
                chat = getter([self.other.partner_id.id])
        else:
            chat = self.env['discuss.channel'].browse(
                Channel.channel_get([self.other.partner_id.id])['id'])
        chat.with_user(self.hr).message_post(body='Hi', message_type='comment',
                                             subtype_xmlid='mail.mt_comment')
        self.assertFalse(self.env['kormi.ai.discuss.job'].search([('channel_id', '=', chat.id)]))
