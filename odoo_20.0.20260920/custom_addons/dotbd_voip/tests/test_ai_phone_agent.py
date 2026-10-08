# -*- coding: utf-8 -*-
import json
from unittest.mock import patch
from datetime import date, timedelta

from odoo import fields
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools.binary import BinaryBytes

SESSION = {'token': 'auth_tokens/test', 'model': 'gemini-live-test', 'config': {}, 'transcriptionEnabled': True}


class AiPhoneCommon:

    @classmethod
    def _setup_ai_phone(cls):
        cls.company = cls.env.company
        cls.company.sudo().write({'dotbd_voip_enable_ai_assistant': True,
                                  'dotbd_voip_enable_call_requests': True,
                                  'dotbd_voip_call_request_department_id': False})
        cls.rep = new_test_user(cls.env, login='ai_rep', name='AI Rep',
                                groups='base.group_user,dotbd_voip.group_voip_manager')
        cls.company.sudo().dotbd_voip_call_request_user_id = cls.rep
        cls.provider = cls.env['dotbd.voip.provider'].create({
            'name': 'Office line', 'mode': 'prod', 'ws_server': 'ws://127.0.0.1:8088/ws',
            'pbx_domain': '127.0.0.1', 'pbx_managed': True, 'company_id': cls.company.id,
            'trunk_host': '202.40.176.2', 'trunk_username': '09617171533', 'trunk_password': 'pw',
            'ai_agent_enabled': True, 'office_hours_enabled': True,
        })
        cls.rep.write({'dotbd_voip_provider_id': cls.provider.id, 'dotbd_voip_username': '1001',
                       'dotbd_voip_secret': 'secret-1001'})
        Line = cls.env['dotbd.voip.speech.profile'].with_context(dotbd_voip_no_detect=True)
        Line.search([('company_id', '=', cls.company.id)]).unlink()
        cls.gemini = Line.create({'provider': 'gemini', 'api_key': 'g', 'company_id': cls.company.id})

    def _start(self, reason):
        Call = self.env.registry['dotbd.voip.call']
        with patch.object(Call, '_dotbd_voip_ai_live_token', return_value=dict(SESSION)):
            session_id = self.provider._ai_agent_start('01711000111', reason)
        self.assertTrue(session_id, 'an AI session was opened')
        return self.env['dotbd.voip.call'].search([('ai_agent_uuid', '=', session_id)])


@tagged('post_install', '-at_install')
class TestAiPhoneDialplan(AiPhoneCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_ai_phone()

    def _inbound(self):
        conf = self.provider._asterisk_extensions_conf()
        return conf[conf.index('[dotbd-inbound]'):]

    def test_ai_takes_over_after_the_set_time(self):
        self.provider.ai_takeover_after = 60
        conf = self._inbound()
        self.assertIn('Set(DOTBD_WAIT_TIMEOUT=60)', conf)
        self.assertIn('n(ai_busy)', conf)
        self.assertIn('AudioSocket(', conf)
        self.assertNotIn('DOTBD_AI_REASON=first', conf)

    def test_closed_without_ai_does_not_hold_the_caller(self):
        self.gemini.job_ids = self.env.ref('dotbd_voip.ai_job_text')   # no "Live Call": no AI agent
        conf = self._inbound()
        self.assertNotIn('AudioSocket(', conf)
        closed = conf[conf.index('n(closed)'):]
        closed = closed[:closed.index('\n\n') if '\n\n' in closed else len(closed)]
        self.assertIn('Goto(wait_done)', closed)
        self.assertNotIn('Goto(wait)\n', closed + '\n')

    def test_live_ai_start_failure_can_fall_back_to_support(self):
        self.company.dotbd_voip_enable_support_routing = True
        self.provider.ai_agent_fallback_on_failure = True
        self.env['dotbd.voip.audio.prompt'].create({
            'name': 'AI unavailable busy greeting', 'audio_type': 'greeting',
            'audio_slot': 'busy_ai', 'audio_filename': 'busy-test.wav',
            'audio_binary': BinaryBytes(b'fake wav bytes', filename='busy-test.wav'),
        })
        conf = self._inbound()
        self.assertIn('n(ai_busy_fallback),NoOp(Route AI quota failure to support)', conf)
        self.assertIn('Set(DOTBD_AI_DISABLED=1)', conf)
        self.assertIn('Goto(route_agents)', conf)
        self.assertIn('GotoIf($["${DOTBD_AI_REASON}"="closed"]?closed_recorded)', conf)

    def test_live_ai_support_fallback_can_be_disabled(self):
        self.provider.ai_agent_fallback_on_failure = False
        conf = self._inbound()
        self.assertIn('n(ai_fallback),NoOp(AI unavailable - use configured fallback)', conf)
        self.assertIn('n,Goto(busy_recorded)', conf)
        fallback = conf[conf.index('n(ai_fallback)'):]
        self.assertIn('Goto(busy_recorded)', fallback)

    def test_ai_first_mode(self):
        self.provider.ai_agent_mode = 'first'
        conf = self._inbound()
        self.assertIn('Set(DOTBD_AI_REASON=first)', conf)
        self.assertIn('n(ai_transfer)', conf)
        self.assertIn('/next?db=', conf)
        self.assertIn('GotoIf($["${DOTBD_NEXT}"="agents"]?ai_transfer)', conf)
        # A caller the AI passed on is not sent back to it when nobody answers.
        self.assertIn('GotoIf($["${DOTBD_AI_TRANSFERRED}"="1"]?busy_recorded)', conf)

    def test_ai_first_live_greeting_skips_recorded_greetings_and_ivr_audio(self):
        self.company.write({'dotbd_voip_enable_greetings': True,
                            'dotbd_voip_ai_greeting_enabled': True})
        prompt = self.env['dotbd.voip.audio.prompt'].create({
            'name': 'Duplicate greeting regression test', 'audio_type': 'greeting',
            'audio_slot': 'general', 'audio_filename': 'test-greeting.wav',
            'audio_binary': BinaryBytes(b'fake wav bytes', filename='test-greeting.wav'),
        })
        self.provider.ai_agent_mode = 'first'
        conf = self._inbound()
        self.assertNotIn(f'; DOTBD-AUDIO|{prompt.id}|general|', conf)
        self.assertNotIn(f'Playback(dotbd_voip/prompt_{prompt.id})', conf)
        self.assertNotIn('Read(DOTBD_LANG', conf)
        self.assertIn('same => n,Goto(ai_agent)', conf)


@tagged('post_install', '-at_install')
class TestAiPhoneTools(AiPhoneCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_ai_phone()

    def _bot_messages_to_rep(self):
        channels = self.env['dotbd.voip.request'].sudo().search([
            ('assigned_user_id', '=', self.rep.id), ('notification_channel_id', '!=', False),
        ]).mapped('notification_channel_id')
        return channels.message_ids

    def test_live_business_tools_follow_company_switches(self):
        call = self._start('busy')
        self.company.write({
            'dotbd_voip_enable_ai_sales_actions': True,
            'dotbd_voip_enable_transcription': True,
            'dotbd_voip_ai_enable_inventory_lookup': False,
            'dotbd_voip_ai_enable_appointments': False,
        })
        names = {tool['name'] for tool in call._dotbd_voip_ai_tools(self.company)}
        self.assertIn('find_caller_records', names)
        self.assertIn('submit_confirmed_customer_order', names)
        self.assertNotIn('list_sale_products', names)
        self.company.write({'dotbd_voip_ai_enable_inventory_lookup': True,
                            'dotbd_voip_ai_enable_appointments': True})
        names = {tool['name'] for tool in call._dotbd_voip_ai_tools(self.company)}
        self.assertIn('list_sale_products', names)
        if 'calendar.event' in self.env:
            self.assertIn('book_customer_appointment', names)

    def test_invoice_lookup_switch_is_independent_of_sales_actions(self):
        self.company.write({'dotbd_voip_enable_ai_sales_actions': False,
                            'dotbd_voip_ai_enable_invoice_status': True})
        names = {tool['name'] for tool in self._start('busy')._dotbd_voip_ai_tools(self.company)}
        self.assertIn('find_caller_records', names)
        self.assertNotIn('submit_confirmed_customer_order', names)

    def test_bangla_greeting_uses_assalamu_alaikum(self):
        call = self._start('busy')
        bangla = self.env['dotbd.voip.language'].search([('code', '=', 'bn')], limit=1)
        self.assertTrue(bangla)
        call.ai_agent_language_id = bangla
        instructions = call._ai_agent_instruction()
        self.assertIn('আসসালামু আলাইকুম', instructions)
        self.assertIn('Do not say “নমস্কার”', instructions)
        self.assertIn('Speak only Bengali for the entire call', instructions)
        self.assertIn('Short replies such as “না”', instructions)
        self.assertIn('Change language only if the caller explicitly', instructions)

    def test_bangladesh_busy_call_has_situation_and_bangla_lock(self):
        call = self._start('busy')
        instructions = call._ai_agent_instruction(country_code='BD')
        self.assertIn('Situation: Every support representative is busy', instructions)
        self.assertIn('Speak only Bengali for the entire call', instructions)

    def test_bangladesh_caller_persists_bengali_live_language_and_stt_hint(self):
        Call = self.env.registry['dotbd.voip.call']
        self.provider.trunk_country_id = self.env.ref('base.bd')
        with patch.object(Call, '_dotbd_voip_ai_live_token', return_value=dict(SESSION)) as mint:
            session_id = self.provider._ai_agent_start('01558255612', 'busy')
        call = self.env['dotbd.voip.call'].search([('ai_agent_uuid', '=', session_id)])
        self.assertEqual(call.ai_agent_language_id.code, 'bn')
        self.assertEqual(json.loads(call.ai_agent_session)['session_language'], 'bn')
        self.assertEqual(mint.call_args.kwargs['transcription_language_code'], 'bn-BD')

    def test_live_token_forwards_bengali_stt_language_code(self):
        Profile = type(self.env['dotbd.voip.speech.profile'])
        model_name = 'gemini-2.5-flash-native-audio-latest'

        def run_job(_profile, company, task, job, preferred_model_id=None):
            return self.gemini, model_name, job(self.gemini, model_name)

        with patch.object(Profile, '_run', autospec=True, side_effect=run_job), \
                patch.object(Profile, '_post', autospec=True, return_value={'name': 'auth_tokens/test'}):
            session = self._start('busy')._dotbd_voip_ai_live_token(
                self.company, instruction='Stay in Bengali.', tools=[], transcribe=True,
                transcription_language_code='bn-BD')
        self.assertEqual(session['config']['inputAudioTranscription']['languageCodes'], ['bn-BD'])

    def test_live_setup_retry_uses_another_model_without_reissuing_token(self):
        call = self._start('busy')
        call.ai_agent_session = json.dumps({
            'token': 'auth_tokens/first', 'profile_id': self.gemini.id,
            'model': 'live-first', 'transcriptionEnabled': True,
            'session_language': 'bn',
            'config': {'systemInstruction': {'parts': [{'text': 'Stay in Bengali.'}]},
                       'inputAudioTranscription': {'languageCodes': ['bn-BD']},
                       'tools': []},
        })
        first = call._ai_agent_take_session()
        self.assertEqual(first['token'], 'auth_tokens/first')
        self.assertNotIn('token', json.loads(call.ai_agent_session))
        self.assertEqual(call._ai_agent_take_session(), {})
        Call = self.env.registry['dotbd.voip.call']
        second = {'token': 'auth_tokens/second', 'profile_id': self.gemini.id,
                  'model': 'live-second', 'transcriptionEnabled': True,
                  'config': first['config']}
        with patch.object(Call, '_dotbd_voip_ai_live_token', return_value=second) as mint:
            retry = call._ai_agent_retry_session()
        self.assertEqual(retry['model'], 'live-second')
        self.assertEqual(retry['session_language'], 'bn')
        self.assertEqual(mint.call_args.kwargs['exclude_models'],
                         [(self.gemini.id, 'live-first')])
        self.assertNotIn('token', json.loads(call.ai_agent_session))

    def test_product_lookup_reads_the_company_sales_catalog(self):
        call = self._start('busy')
        self.company.dotbd_voip_ai_enable_inventory_lookup = True
        template = self.env['product.template'].create({
            'name': 'AI phone agent catalog test', 'type': 'service', 'sale_ok': True,
            'list_price': 12, 'company_id': self.company.id,
        })
        result = call.action_live_ai_tool('list_sale_products', {'query': 'AI phone agent catalog test'})
        self.assertEqual([row['name'] for row in result['products']], [template.product_variant_id.display_name])

    def test_duplicate_product_lines_are_stopped_before_quote_edit(self):
        call = self._start('busy')
        self.company.dotbd_voip_enable_ai_sales_actions = True
        self.company.dotbd_voip_enable_transcription = True
        partner = self.env['res.partner'].create({'name': 'Verified Call Test', 'phone': '01711000111'})
        call.write({'partner_id': partner.id, 'phone_number': '01711000111',
                    'transcript': 'AI: Please confirm the duplicated product lines.\nCustomer: Yes, correct.'})
        template = self.env['product.template'].create({
            'name': 'AI phone agent duplicate test', 'type': 'service', 'sale_ok': True,
            'list_price': 12, 'company_id': self.company.id,
        })
        quote = self.env['sale.order'].create({'partner_id': partner.id, 'company_id': self.company.id})
        result = call.action_live_ai_tool('manage_draft_quotation', {
            'action': 'edit', 'spoken_name': partner.name, 'quotation_reference': quote.name,
            'items': [{'product_id': template.product_variant_id.id, 'quantity': 1},
                      {'product_id': template.product_variant_id.id, 'quantity': 2}],
            'confirmed': True,
        })
        self.assertEqual(result['status'], 'duplicate_product')

    def test_confirmed_customer_can_cancel_their_own_appointment(self):
        if 'calendar.event' not in self.env:
            self.skipTest('Calendar is not installed')
        call = self._start('busy')
        self.company.write({'dotbd_voip_ai_enable_appointments': True,
                            'dotbd_voip_enable_transcription': True})
        partner = self.env['res.partner'].create({'name': 'Appointment Test Caller', 'phone': '01711000111'})
        call.write({'partner_id': partner.id, 'phone_number': '01711000111',
                    'transcript': 'AI: Do you confirm the appointment cancellation?\nCustomer: Yes, correct.'})
        start = fields.Datetime.now() + timedelta(days=1)
        event = self.env['calendar.event'].create({
            'name': 'AI cancellation test', 'start': start,
            'stop': start + timedelta(minutes=30), 'user_id': self.rep.id,
            'partner_ids': [(4, partner.id)],
        })
        result = call.action_live_ai_tool('manage_customer_appointment', {
            'action': 'cancel', 'spoken_name': partner.name, 'appointment_id': event.id,
            'confirmed': True,
        })
        self.assertEqual(result['status'], 'appointment_cancelled')
        self.assertFalse(event.active)

    def test_appointment_availability_uses_office_hours_and_agent_calendar(self):
        call = self._start('busy')
        requested_day = date.today() + timedelta(days=1)
        day_key = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')[requested_day.weekday()]
        values = {'office_hours_enabled': True, 'office_timezone': 'Asia/Dhaka',
                  'inbound_user_ids': [(6, 0, [self.rep.id])]}
        values[f'office_{day_key}'] = True
        values[f'office_{day_key}_open'] = '10:30'
        values[f'office_{day_key}_close'] = '12:00'
        self.provider.write(values)
        self.company.dotbd_voip_ai_enable_appointments = True
        slots, error = call._dotbd_voip_ai_appointment_slots(requested_day.isoformat(), self.company)
        self.assertFalse(error)
        self.assertTrue(slots)
        self.assertEqual(slots[0]['assigned_person'], self.rep.name)
        self.assertEqual(slots[0]['time'], '10:30')

    def test_appointment_confirmation_requires_customer_turn_after_ai(self):
        call = self._start('busy')
        call.transcript = 'AI: I have 2026-10-01 at 10:30. Do you confirm?\nCustomer: Yes, that is correct.'
        self.assertTrue(call._dotbd_voip_ai_customer_confirmation())
        call.transcript = 'Customer: Yes.\nAI: Thank you.'
        self.assertFalse(call._dotbd_voip_ai_customer_confirmation())

    def test_message_staff_reaches_the_rep_via_odoobot(self):
        call = self._start('closed')
        result = call._ai_agent_tool('message_staff', {
            'topic': 'appointment', 'summary': 'Wants a meeting on Sunday 11am at the office'})
        self.assertEqual(result['status'], 'sent_to_staff')
        request = call.ai_agent_callback_id
        self.assertEqual(request.request_type, 'appointment')
        self.assertEqual(request.assigned_user_id, self.rep)
        call._ai_agent_end(status='completed')
        self.assertIn('Sunday 11am', ' '.join(self._bot_messages_to_rep().mapped('body')))

    def test_conversation_reaches_staff_when_the_call_ends(self):
        call = self._start('busy')
        call._ai_agent_add_turns([{'speaker': 'Customer', 'text': 'Where is your office?'},
                                  {'speaker': 'AI', 'text': 'We are in Naya Paltan.'}])
        call._ai_agent_end()
        request = call.ai_agent_callback_id
        self.assertEqual(request.request_type, 'question')
        self.assertIn('Where is your office?', request.transcript)
        self.assertIn('Where is your office?', ' '.join(self._bot_messages_to_rep().mapped('body')))

    def test_transfer_only_in_ai_first_mode(self):
        busy = self._start('busy')
        self.assertIn('error', busy._ai_agent_tool('transfer_to_human', {'summary': 'x'}))
        self.assertEqual(busy._ai_agent_next(), '')
        first = self._start('first')
        self.assertEqual(first._ai_agent_tool('transfer_to_human', {'summary': 'Billing'})['status'],
                         'transferring')
        self.assertEqual(first._ai_agent_next(), 'agents')
        first._ai_agent_end()
        self.assertFalse(first.ai_agent_callback_id, 'a transferred caller is not also a staff request')

    def test_department_external_first_route_and_recording_boundary(self):
        self.provider.office_hours_enabled = False
        self.rep.dotbd_voip_support_external_number = '+8801558255612'
        department = self.env['dotbd.voip.department'].create({
            'name': 'Support desk', 'company_id': self.company.id,
            'member_ids': [(6, 0, [self.rep.id])],
            'external_transfer_number': '+8801558255611',
            'external_transfer_numbers': '01558255613\n01558255614',
            'external_transfer_priority': 'external_first',
        })
        self.company.write({'dotbd_voip_call_request_department_id': department.id,
                            'dotbd_voip_enable_ai_external_transfer': True})
        call = self._start('first')
        destinations = call._ai_agent_external_destinations()
        self.assertEqual(set(destinations), {
            '+8801558255611', '01558255613', '01558255614', '+8801558255612',
        })
        self.assertEqual(call._ai_agent_tool('transfer_to_human', {'summary': 'Talk to support'})['status'],
                         'transferring')
        self.assertEqual(call._ai_agent_next(), 'external:+8801558255611')

        for destination in ('+8801558255611', '+8801558255612'):
            transfer_call = self._start('first')
            transfer_call.transcript = (
                f'AI: I can connect you to {destination}. Is that okay?\nCustomer: yes')
            result = transfer_call._ai_agent_tool('transfer_to_external_number', {
                'destination': destination,
            })
            self.assertEqual(result['status'], 'transferring')
            self.assertEqual(transfer_call._ai_agent_next(), f'external:{destination}')

        dialplan = self.provider._asterisk_extensions_conf()
        dialplan = dialplan[dialplan.index('[dotbd-inbound]'):]
        self.assertIn('n(ai_external)', dialplan)
        self.assertLess(dialplan.index('StopMixMonitor()'),
                        dialplan.index('Dial(PJSIP/${DOTBD_EXTERNAL}@carrier'))

    def test_ai_call_end_links_opportunity_without_reference_tracking_error(self):
        self.company.dotbd_voip_enable_ai_sales_actions = True
        call = self._start('busy')
        call._ai_agent_add_turns([{'speaker': 'Customer', 'text': 'I want to learn about your service.'},
                                  {'speaker': 'AI', 'text': 'Our team can help with that.'}])
        call._ai_agent_end(status='completed')
        self.assertTrue(call.ai_agent_callback_id.crm_lead_ref)


@tagged('post_install', '-at_install')
class TestAiPhoneRoutes(AiPhoneCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_ai_phone()

    def test_next_endpoint(self):
        call = self._start('first')
        url = f'/dotbd_voip/asterisk/{self.provider.config_token}/ai-agent/{call.ai_agent_uuid}/next'
        self.assertEqual(self.url_open(url).text, '')
        call._ai_agent_tool('transfer_to_human', {})
        self.assertEqual(self.url_open(url).text, 'agents')
        self.assertEqual(self.url_open(url.replace('/next', '/session')).status_code, 404)


@tagged('post_install', '-at_install')
class TestAiPhoneForwarding(AiPhoneCommon, TransactionCase):
    """Caller asks the AI for a department; its outside line is used when set up."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_ai_phone()
        cls.provider.office_hours_enabled = False
        Department = cls.env['dotbd.voip.department']
        cls.accounts = Department.create({
            'name': 'Accounts', 'company_id': cls.company.id, 'member_ids': [(6, 0, [cls.rep.id])],
            'external_transfer_number': '+8801558255621', 'external_transfer_priority': 'agents_first',
        })
        cls.sales = Department.create({
            'name': 'Sales and Quotations', 'company_id': cls.company.id,
            'member_ids': [(6, 0, [cls.rep.id])], 'external_transfer_priority': 'agents_first',
        })
        # Enabling needs an approved number to exist first (model constraint).
        cls.company.dotbd_voip_enable_ai_external_transfer = True

    def test_named_department_without_free_agent_is_forwarded_to_its_line(self):
        call = self._start('first')
        result = call._ai_agent_tool('transfer_to_human', {'summary': 'Invoice question', 'department': 'accounts'})
        self.assertEqual(result['forwarding'], 'external')
        self.assertIn('ফরোয়ার্ড করা হচ্ছে', result['customer_message'])
        self.assertEqual(call.ai_agent_department_id, self.accounts)
        self.assertEqual(call._ai_agent_next(), 'external:+8801558255621')

    def test_free_agent_takes_the_call_before_the_outside_line(self):
        call = self._start('first')
        with patch.object(type(self.provider), '_pick_inbound_agents', return_value=['1001']):
            result = call._ai_agent_tool('transfer_to_human', {'department': 'Accounts'})
        self.assertEqual(result['forwarding'], 'agents')
        self.assertIn('সংযুক্ত করছি', result['customer_message'])

    def test_department_without_line_goes_to_its_agents(self):
        call = self._start('first')
        result = call._ai_agent_tool('transfer_to_human', {'department': 'Sales and Quotations'})
        self.assertEqual(result['forwarding'], 'agents')
        self.assertEqual(call._ai_agent_next(), 'agents')

    def test_unknown_department_lists_the_real_ones(self):
        call = self._start('first')
        result = call._ai_agent_tool('transfer_to_human', {'department': 'Legal'})
        self.assertIn('Accounts', result['error'])
        self.assertFalse(call.ai_agent_transfer)

    def test_after_hours_uses_the_line_only_when_allowed(self):
        busy = self._start('closed')
        self.assertIn('error', busy._ai_agent_tool('transfer_to_human', {'department': 'Accounts'}))
        self.accounts.external_transfer_after_hours = True
        closed = self._start('closed')
        self.assertTrue(closed._ai_agent_can_forward())
        result = closed._ai_agent_tool('transfer_to_human', {'department': 'Accounts'})
        self.assertEqual(result['forwarding'], 'external')
        self.assertEqual(closed._ai_agent_next(), 'external:+8801558255621')

    def test_internal_routing_follows_the_requested_department(self):
        call = self._start('first')
        call.ai_agent_department_id = self.sales
        self.company.dotbd_voip_enable_support_routing = True
        extensions = self.provider._pick_inbound_agents(False, department=self.sales)
        self.assertIsInstance(extensions, list)
        conf = self.provider._asterisk_extensions_conf()
        self.assertIn('&ai=${DOTBD_AI}', conf)

    def test_noise_resistant_speech_detection_is_locked_in_the_session(self):
        config = self.env['dotbd.voip.call']._ai_agent_realtime_input(self.company)
        self.assertEqual(config['automaticActivityDetection']['startOfSpeechSensitivity'], 'START_SENSITIVITY_LOW')
        self.assertGreaterEqual(config['automaticActivityDetection']['prefixPaddingMs'], 300)
        self.assertEqual(config['activityHandling'], 'NO_INTERRUPTION')
        self.company.dotbd_voip_ai_allow_interruptions = True
        self.assertEqual(self.env['dotbd.voip.call']._ai_agent_realtime_input(self.company)['activityHandling'],
                         'START_OF_ACTIVITY_INTERRUPTS')

    def test_phone_session_token_survives_reconnects(self):
        """Gemini Live connections last ~10 min: the phone token must allow resumed connections."""
        sent = {}

        def fake_post(_self, url, headers, data, timeout=60, raw=False):
            sent.update(json.loads(data.decode()))
            return {'name': 'auth_tokens/test'}
        Profile = self.env.registry['dotbd.voip.speech.profile']
        with patch.object(Profile, '_post', fake_post):
            session = self.env['dotbd.voip.call']._dotbd_voip_ai_live_token(
                self.company, instruction='x', tools=[], transcribe=False,
                realtime_input=self.env['dotbd.voip.call']._ai_agent_realtime_input(self.company),
                session_minutes=60, uses=8)
        self.assertTrue(session)
        self.assertEqual(sent['uses'], 8)
        setup = sent['bidiGenerateContentSetup']
        self.assertEqual(setup['contextWindowCompression'], {'slidingWindow': {}})
        self.assertIn('sessionResumption', setup)
        self.assertEqual(setup['realtimeInputConfig']['automaticActivityDetection']['startOfSpeechSensitivity'],
                         'START_SENSITIVITY_LOW')
        expire = fields.Datetime.to_datetime(sent['expireTime'].replace('T', ' ').rstrip('Z'))
        self.assertGreater(expire, fields.Datetime.now() + timedelta(minutes=55))
