# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.dotbd_voip.models.dotbd_voip_speech_profile import (
    AiLimitReached, rank_elevenlabs, rank_gemini, rank_groq)


@tagged('post_install', '-at_install')
class TestAiProviders(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Line = cls.env['dotbd.voip.speech.profile']
        cls.company = cls.env.company
        cls.Line.search([('company_id', '=', cls.company.id)]).unlink()
        cls.gemini = cls.Line.create({'provider': 'gemini', 'api_key': 'g-key', 'sequence': 1,
                                      'text_models': 'g-best,g-second'})
        cls.groq = cls.Line.create({'provider': 'groq', 'api_key': 'q-key', 'sequence': 2,
                                    'text_models': 'q-best'})
        cls.eleven = cls.Line.create({'provider': 'elevenlabs', 'api_key': 'e-key', 'sequence': 3})

    def test_lines_start_with_default_models(self):
        self.assertEqual(self.eleven.name, 'ElevenLabs')
        self.assertTrue(self.eleven.speech_models)
        self.assertFalse(self.eleven.text_models)
        self.assertEqual(self.eleven.capabilities, 'Voice')
        self.assertEqual(self.Line._ready(self.company, 'speech'), self.gemini | self.groq | self.eleven)
        self.assertEqual(self.Line._ready(self.company, 'live'), self.gemini)

    def test_first_working_model_wins(self):
        tried = []

        def job(line, model):
            tried.append(model)
            return f'answer from {model}'
        line, model, result = self.Line._run(self.company, 'text', job)
        self.assertEqual((line, model, result), (self.gemini, 'g-best', 'answer from g-best'))
        self.assertEqual(tried, ['g-best'])

    def test_falls_back_to_next_model_then_next_line(self):
        tried = []

        def job(line, model):
            tried.append(model)
            if line.provider == 'gemini':
                raise AiLimitReached('RESOURCE_EXHAUSTED', exhausted=True)
            return 'ok'
        line, model, _result = self.Line._run(self.company, 'text', job)
        self.assertEqual(line, self.groq)
        self.assertEqual(tried, ['g-best', 'g-second', 'q-best'])
        # Gemini rests on its limit and is skipped next time.
        self.assertEqual(self.gemini.state, 'resting')
        self.assertEqual(self.Line._ready(self.company, 'text'), self.groq)
        self.gemini.action_clear_pause()
        self.assertEqual(self.gemini.state, 'ready')

    def test_live_retry_excludes_a_failed_profile_model_pair(self):
        self.gemini.write({'live_models': 'live-first,live-second'})
        tried = []

        def job(line, model):
            tried.append((line.id, model))
            return model

        done = self.Line._run(
            self.company, 'live', job,
            exclude_models=[(self.gemini.id, 'live-first')])
        self.assertEqual(done[1], 'live-second')
        self.assertEqual(tried, [(self.gemini.id, 'live-second')])

    def test_errors_move_on_and_are_reported(self):
        def job(line, model):
            if model == 'g-best':
                raise UserError('HTTP 503: overloaded')
            return 'ok'
        self.assertEqual(self.Line._run(self.company, 'text', job)[1], 'g-second')

        def broken(line, model):
            raise UserError('HTTP 400: bad key')
        with self.assertRaisesRegex(UserError, 'Every AI provider failed[\\s\\S]*bad key'):
            self.Line._run(self.company, 'text', broken)

    def test_all_resting_returns_none(self):
        def job(line, model):
            raise AiLimitReached('429', retry_after=120)
        self.assertIsNone(self.Line._run(self.company, 'text', job))
        # Nothing ready but providers exist: still None (Odoo retries later).
        self.assertIsNone(self.Line._run(self.company, 'text', job))

    def test_retry_time_uses_earliest_provider_reset(self):
        now = fields.Datetime.now()
        self.gemini.retry_after = now + timedelta(minutes=12)
        self.groq.retry_after = now + timedelta(minutes=4)
        retry_at = self.Line._next_retry_at(self.company, 'text')
        self.assertEqual(retry_at, self.groq.retry_after)

    def test_no_provider_for_the_job(self):
        with self.assertRaisesRegex(UserError, 'Phone agent'):
            self.Line._run(self.company, 'phone_agent', lambda line, model: 'x')
        vapi = self.Line.create({'provider': 'vapi', 'api_key': 'v', 'vapi_assistant_id': 'a',
                                 'vapi_phone_number_id': 'p'})
        self.assertEqual(self.Line._run(self.company, 'phone_agent', lambda line, model: line)[2], vapi)

    def test_character_budget_skips_the_line(self):
        self.eleven.write({'monthly_character_limit': 10})
        self.eleven._count_characters(10)
        self.assertNotIn(self.eleven, self.Line._ready(self.company, 'speech'))

    def test_rank_gemini(self):
        listing = [{'name': f'models/{name}', 'supportedGenerationMethods': methods} for name, methods in [
            ('gemini-2.5-flash', ['generateContent']), ('gemini-3.8-flash', ['generateContent']),
            ('gemini-3.5-flash-lite', ['generateContent']), ('gemini-3-flash-preview', ['generateContent']),
            ('gemini-3.1-pro-preview', ['generateContent']), ('gemini-3.1-flash-image', ['generateContent']),
            ('gemini-3.8-flash-tts', ['generateContent']), ('gemini-3.8-flash-lite-tts', ['generateContent']),
            ('gemini-3.5-transcribe', ['generateContent']), ('gemini-3.8-live', ['bidiGenerateContent']),
            ('gemini-3.5-transcribe-live', ['bidiGenerateContent']), ('gemini-embedding-2', ['embedContent']),
        ]]
        ranked = rank_gemini(listing)
        # Best first; the rest are kept (switched off) for the admin to pick.
        self.assertEqual(ranked['text'][:3], ['gemini-3.8-flash', 'gemini-3.5-flash-lite', 'gemini-2.5-flash'])
        self.assertEqual(ranked['transcribe'][0], 'gemini-3.8-flash')
        self.assertIn('gemini-3.5-transcribe', ranked['transcribe'])
        self.assertEqual(ranked['speech'], ['gemini-3.8-flash-tts', 'gemini-3.8-flash-lite-tts'])
        self.assertEqual(ranked['live'], ['gemini-3.8-live'])

    def test_rank_groq_and_elevenlabs(self):
        groq = rank_groq([{'id': name} for name in (
            'llama-3.1-8b-instant', 'openai/gpt-oss-120b', 'whisper-large-v3', 'whisper-large-v3-turbo',
            'canopylabs/orpheus-v1-english', 'meta-llama/llama-guard-4-12b')])
        self.assertEqual(groq['text'], ['openai/gpt-oss-120b', 'llama-3.1-8b-instant'])
        self.assertEqual(groq['transcribe'][0], 'whisper-large-v3-turbo')
        self.assertEqual(groq['speech'], ['canopylabs/orpheus-v1-english'])
        eleven = rank_elevenlabs([
            {'model_id': 'eleven_flash_v2_5', 'can_do_text_to_speech': True, 'languages': [{'language_id': 'en'}]},
            {'model_id': 'eleven_multilingual_v2', 'can_do_text_to_speech': True,
             'languages': [{'language_id': 'bn'}]},
            {'model_id': 'eleven_english_sts_v2', 'can_do_text_to_speech': False},
        ])
        self.assertEqual(eleven['speech'], ['eleven_multilingual_v2', 'eleven_flash_v2_5'])
