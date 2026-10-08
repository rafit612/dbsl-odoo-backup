# -*- coding: utf-8 -*-
import io
import json
import os
import subprocess
import tempfile
from unittest.mock import patch
from urllib.error import HTTPError

from odoo.tests import TransactionCase, tagged

from odoo import fields
from odoo.addons.dotbd_voip.models.dotbd_voip_speech_profile import QUOTA_REST, AiKeyRejected, AiLimitReached


def _http_429(body, retry_after=None):
    headers = {'Retry-After': retry_after} if retry_after else {}
    return HTTPError('https://example.test', 429, 'Too Many Requests', headers, io.BytesIO(body.encode()))


@tagged('post_install', '-at_install')
class TestAiFallbackUsage(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Line = cls.env['dotbd.voip.speech.profile']
        cls.company = cls.env.company
        cls.Line.search([('company_id', '=', cls.company.id)]).unlink()
        cls.gemini = cls.Line.create({'provider': 'gemini', 'api_key': 'g-key', 'sequence': 1,
                                      'text_models': 'g-best,g-second'})

    def _limit_from(self, error):
        with patch('odoo.addons.dotbd_voip.models.dotbd_voip_speech_profile.urlopen', side_effect=error):
            with self.assertRaises(AiLimitReached) as caught:
                self.Line._post('https://example.test', {}, b'{}')
        return caught.exception

    def test_quota_without_retry_hint_uses_long_rest(self):
        """A missing Retry-After must not turn a daily quota into a 10-second retry loop."""
        limit = self._limit_from(_http_429('{"error": {"status": "RESOURCE_EXHAUSTED"}}'))
        self.assertTrue(limit.exhausted)
        self.assertIsNone(limit.retry_after)

    def test_gemini_retry_delay_in_body_is_used(self):
        limit = self._limit_from(_http_429('{"error": {"details": [{"retryDelay": "37s"}]}}'))
        self.assertEqual(limit.retry_after, 38)

    def test_retry_after_header_is_used(self):
        limit = self._limit_from(_http_429('rate limit', retry_after='120'))
        self.assertEqual(limit.retry_after, 120)

    def test_overloaded_model_is_a_short_rest(self):
        error = HTTPError('https://example.test', 503, 'Service Unavailable', {},
                          io.BytesIO(b'{"error": {"message": "This model is currently experiencing high demand."}}'))
        limit = self._limit_from(error)
        self.assertFalse(limit.exhausted, 'Overload is not a used-up quota.')

    def test_limited_model_rests_alone(self):
        """Quotas are per model: the exhausted model is skipped, its sibling keeps working."""
        tried = []

        def job(line, model):
            tried.append(model)
            if model == 'g-best':
                raise AiLimitReached('RESOURCE_EXHAUSTED', exhausted=True)
            return 'ok'
        self.assertEqual(self.Line._run(self.company, 'text', job)[1], 'g-second')
        row = self.gemini.model_ids.filtered(lambda r: r.name == 'g-best' and r.task == 'text')
        self.assertTrue(row.retry_after)
        self.assertEqual(row.failure_kind, 'quota')
        tried.clear()
        self.assertEqual(self.Line._run(self.company, 'text', job)[1], 'g-second')
        self.assertEqual(tried, ['g-second'], 'The resting model must not be called again.')
        self.gemini.action_clear_pause()
        self.assertFalse(row.retry_after)

    def test_all_models_resting_reports_retry_time(self):
        def job(line, model):
            raise AiLimitReached('RESOURCE_EXHAUSTED', exhausted=True)
        self.assertIsNone(self.Line._run(self.company, 'text', job))
        retry_at = self.Line._next_retry_at(self.company, 'text')
        self.assertTrue(retry_at)
        # The default quota rest applies, not a few seconds.
        self.assertGreater((retry_at - self.gemini.model_ids[:1].write_date).total_seconds(), QUOTA_REST - 120)

    def test_usage_rows_cover_every_job(self):
        Usage = self.env['dotbd.voip.ai.usage']
        Usage._record_units(self.company, 'elevenlabs', 'eleven_multilingual_v2', 'speech', characters=120)
        Usage._record_units(self.company, 'gemini', 'gemini-live', 'live', prompt=900, response=100)
        Usage._record_units(self.company, 'groq', 'whisper', 'transcription', total='not-a-number')
        live = Usage.search([('purpose', '=', 'live')], limit=1)
        self.assertEqual(live.total_tokens, 1000)
        self.company.dotbd_voip_enable_call_dashboard = True
        data = self.env['dotbd.voip.call'].get_call_dashboard_data(30)
        jobs = {row['job']: row for row in data['ai_job_usage']}
        self.assertEqual(jobs['Voice Generation']['characters'], 120)
        self.assertEqual(jobs['Live Phone Call']['total_tokens'], 1000)
        self.assertEqual(jobs['Transcription']['requests'], 1)


@tagged('post_install', '-at_install')
class TestAuditHardening(TransactionCase):

    def test_ai_agent_has_one_source(self):
        """The PBX and middleware copies of the AI agent must not drift apart again."""
        root = os.path.join(os.path.dirname(__file__), '..', 'pbx')
        with open(os.path.join(root, 'asterisk', 'managed', 'odoo-ai-agent.py'), 'rb') as managed, \
                open(os.path.join(root, 'middleware', 'assets', 'odoo-ai-agent.py'), 'rb') as middleware:
            self.assertEqual(managed.read(), middleware.read(),
                             'Edit pbx/middleware/assets/odoo-ai-agent.py and copy it to pbx/asterisk/managed/.')

    def test_empty_allowed_ips_trusts_only_this_server(self):
        provider = self.env['dotbd.voip.provider'].create({'name': 'IP test', 'config_allowed_ips': False})
        self.assertTrue(provider._check_config_source('127.0.0.1'))
        self.assertTrue(provider._check_config_source('::1'))
        self.assertFalse(provider._check_config_source('203.0.113.7'))
        self.assertFalse(provider._check_config_source(''))
        provider.config_allowed_ips = '203.0.113.7'
        self.assertTrue(provider._check_config_source('203.0.113.7'))
        self.assertFalse(provider._check_config_source('127.0.0.1'))

    def test_browser_live_usage_is_capped_and_merged(self):
        call = self.env['dotbd.voip.call'].create({'phone_number': '+8801700000001', 'user_id': self.env.uid})
        call.action_record_live_ai_usage({'prompt': 800, 'response': 200, 'model': 'gemini-live-x'})
        call.action_record_live_ai_usage({'total': 10 ** 12})
        rows = self.env['dotbd.voip.ai.usage'].search([('call_id', '=', call.id)])
        self.assertEqual(len(rows), 1, 'Repeated reports for one call add to one row.')
        self.assertEqual(rows.model, 'gemini-live-x')
        self.assertEqual(rows.total_tokens, 1000 + 2_000_000, 'One report adds at most 2M tokens.')
        self.assertFalse(call.action_record_live_ai_usage({'total': 'abc'}))

    def test_middleware_unit_wrapper_refuses_other_services(self):
        script = os.path.join(os.path.dirname(__file__), '..', 'pbx', 'middleware', 'dotbd-unit-control')
        with open(script, encoding='utf-8') as handle:
            body = handle.read().replace('exec /usr/bin/systemctl', 'echo OK')
        with tempfile.NamedTemporaryFile('w', suffix='.sh', delete=False) as stub:
            stub.write(body)
        try:
            def run(*args):
                return subprocess.run(['sh', stub.name, *args], capture_output=True, text=True).returncode
            self.assertEqual(run('restart', 'dotbd-asterisk@acme.service'), 0)
            self.assertEqual(run('start', 'dotbd-ai@my-co.service'), 0)
            for args in (('stop', 'sshd.service'), ('stop', 'dotbd-asterisk@a.service', 'ssh.service'),
                         ('start', 'dotbd-asterisk@a.service\nssh.service'), ('kill', 'dotbd-ai@a.service'),
                         ('reload', 'dotbd-ai@a.service'), ('start', 'dotbd-asterisk@a b.service')):
                self.assertEqual(run(*args), 64, args)
        finally:
            os.unlink(stub.name)


@tagged('post_install', '-at_install')
class TestProviderErrorRules(TransactionCase):
    """Error handling follows each provider's documented status codes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Line = cls.env['dotbd.voip.speech.profile']
        cls.company = cls.env.company
        cls.Line.search([('company_id', '=', cls.company.id)]).unlink()
        cls.gemini = cls.Line.create({'provider': 'gemini', 'api_key': 'g', 'sequence': 1,
                                      'text_models': 'g-best,g-second'})
        cls.groq = cls.Line.create({'provider': 'groq', 'api_key': 'q', 'sequence': 2, 'text_models': 'q-best'})

    def _raise(self, code, body):
        error = HTTPError('https://example.test', code, 'x', {}, io.BytesIO(body.encode()))
        with patch('odoo.addons.dotbd_voip.models.dotbd_voip_speech_profile.urlopen', side_effect=error):
            self.Line._post('https://example.test', {}, b'{}')

    def test_402_prepaid_credits_used_up_is_a_quota(self):
        with self.assertRaises(AiLimitReached) as caught:
            self._raise(402, '{"error": {"code": "payment_required"}}')
        self.assertTrue(caught.exception.exhausted)

    def test_elevenlabs_quota_exceeded_401_is_a_quota_not_a_bad_key(self):
        with self.assertRaises(AiLimitReached) as caught:
            self._raise(401, '{"detail": {"status": "quota_exceeded", "message": "quota"}}')
        self.assertTrue(caught.exception.exhausted)

    def test_bad_key_rests_the_whole_line_and_falls_to_the_next(self):
        with self.assertRaises(AiKeyRejected):
            self._raise(401, '{"error": {"message": "API key not valid"}}')
        tried = []

        def job(line, model):
            tried.append(model)
            if line.provider == 'gemini':
                raise AiKeyRejected('API key not valid')
            return 'ok'
        line, model, _result = self.Line._run(self.company, 'text', job)
        self.assertEqual(line, self.groq)
        self.assertEqual(tried, ['g-best', 'q-best'], 'A refused key is not retried with its other models.')
        self.assertEqual(self.gemini.state, 'resting')
        self.assertIn('API key refused', self.gemini.last_error)

    def test_retired_model_rests_for_a_day(self):
        with self.assertRaises(AiLimitReached) as caught:
            self._raise(404, '{"error": {"code": "model_not_found"}}')
        self.assertEqual(caught.exception.retry_after, 24 * 3600)

    def test_model_access_denied_rests_only_that_model(self):
        with self.assertRaises(AiLimitReached) as caught:
            self._raise(403, '{"detail": {"code": "model_access_denied", "message": "no access to this model"}}')
        self.assertEqual(caught.exception.retry_after, 24 * 3600)

    def test_server_errors_are_temporary(self):
        for code in (500, 502, 504, 498):
            with self.assertRaises(AiLimitReached, msg=code) as caught:
                self._raise(code, '{"error": {"message": "temporary"}}')
            self.assertFalse(caught.exception.exhausted)


@tagged('post_install', '-at_install')
class TestVapiEndedReason(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.dotbd_voip_outbound_call_provider = 'vapi'
        Line = cls.env['dotbd.voip.speech.profile'].with_context(dotbd_voip_no_detect=True)
        Line.search([('company_id', '=', cls.company.id)]).unlink()
        cls.vapi = Line.create({'provider': 'vapi', 'api_key': 'v', 'company_id': cls.company.id,
                                'vapi_assistant_id': 'a', 'vapi_phone_number_id': 'p'})
        cls.partner = cls.env['res.partner'].create({'name': 'Vapi test', 'phone': '+8801700000009'})

    def _job(self, key):
        return self.env['dotbd.voip.outbound.call'].create({
            'name': key, 'company_id': self.company.id, 'partner_id': self.partner.id,
            'phone_number': '+8801700000009', 'event_type': 'invoice_reminder', 'event_key': key,
            'state': 'sent', 'external_call_id': f'call-{key}', 'call_started': fields.Datetime.now()})

    def _sync(self, ended_reason):
        payload = json.dumps({'status': 'ended', 'endedReason': ended_reason}).encode()

        from email.message import Message
        response_headers = Message()
        response_headers['Content-Type'] = 'application/json'

        class Response(io.BytesIO):
            headers = response_headers

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False
        with patch('odoo.addons.dotbd_voip.models.dotbd_voip_outbound.urlopen',
                   side_effect=lambda *a, **k: Response(payload)):
            self.env['dotbd.voip.outbound.call']._sync_vapi_results()

    def test_busy_customer_is_not_a_completed_call(self):
        job = self._job('busy')
        self._sync('customer-busy')
        self.assertEqual(job.state, 'failed')
        self.assertIn('busy', job.last_error)

    def test_reached_customer_is_completed(self):
        job = self._job('done')
        self._sync('customer-ended-call')
        self.assertEqual(job.state, 'completed')

    def test_used_up_vapi_credits_requeue_for_the_fallback(self):
        job = self._job('credits')
        self._sync('call.start.error-subscription-insufficient-credits')
        self.assertIn(job.state, ('queued', 'ready'))
        self.assertFalse(job.external_call_id)
        self.assertEqual(self.vapi.state, 'resting')
