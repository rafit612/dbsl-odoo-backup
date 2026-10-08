# -*- coding: utf-8 -*-
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestAiModelSwitches(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.line = cls.env['dotbd.voip.speech.profile'].with_context(dotbd_voip_no_detect=True).create({
            'provider': 'gemini', 'api_key': 'test-key',
            'text_models': 'model-a,model-b', 'speech_models': 'voice-a',
        })

    def _row(self, task, name):
        return self.line.model_ids.filtered(lambda r: r.task == task and r.name == name)

    def test_rows_follow_the_lists(self):
        self.assertEqual(self.line._models('text'), ['model-a', 'model-b'])
        self.assertTrue(self._row('text', 'model-a').enabled)
        self.line.text_models = 'model-b,model-c'
        self.assertFalse(self._row('text', 'model-a'))
        self.assertEqual(self._row('text', 'model-c').sequence, 1)

    def test_switched_off_model_is_skipped_and_stays_off(self):
        self._row('text', 'model-a').enabled = False
        self.assertEqual(self.line._models('text'), ['model-b'])
        # Detection writes the same list again: the switch is kept.
        self.line.text_models = 'model-a,model-b'
        self.assertFalse(self._row('text', 'model-a').enabled)
        self.assertEqual(self.line._models('text'), ['model-b'])


    def test_added_model_is_kept_and_only_best_detected_are_on(self):
        self.env['dotbd.voip.speech.model'].create({
            'profile_id': self.line.id, 'task': 'text', 'name': 'my-model', 'sequence': 0})
        self.line.text_models = ','.join(f'm{i}' for i in range(6))
        names = self.line.model_ids.filtered(lambda r: r.task == 'text').mapped('name')
        self.assertIn('my-model', names)
        self.assertEqual(self.line._models('text'), ['my-model', 'm0', 'm1', 'm2'])

    def test_used_for_is_limited_to_what_the_provider_can_do(self):
        codes = set(self.line.job_ids.mapped('code'))
        self.assertEqual(codes, {'text', 'transcribe', 'speech', 'live'})
        eleven = self.env['dotbd.voip.speech.profile'].with_context(dotbd_voip_no_detect=True).create({
            'provider': 'elevenlabs', 'api_key': 'k'})
        self.assertEqual(eleven.job_ids.mapped('code'), ['speech'])
        eleven.job_ids = self.env['dotbd.voip.ai.job'].search([])
        self.assertEqual(set(eleven.job_ids.mapped('code')), {'speech', 'phone_agent'})
        # A line only runs the jobs ticked on it.
        self.line.job_ids = self.env.ref('dotbd_voip.ai_job_speech')
        self.assertNotIn(self.line, self.env['dotbd.voip.speech.profile']._ready(self.line.company_id, 'text'))
        self.assertIn(self.line, self.env['dotbd.voip.speech.profile']._ready(self.line.company_id, 'speech'))


@tagged('post_install', '-at_install')
class TestSmsLogAccess(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.agent = new_test_user(cls.env, login='sms_agent', groups='base.group_user')
        cls.other = new_test_user(cls.env, login='sms_other', groups='base.group_user')
        cls.officer = new_test_user(cls.env, login='sms_officer',
                                    groups='base.group_user,dotbd_voip.group_voip_officer')
        cls.manager = new_test_user(cls.env, login='sms_manager',
                                    groups='base.group_user,dotbd_voip.group_voip_manager')
        Log = cls.env['dotbd.voip.sms.log']
        company = cls.env.company
        cls.mine = Log.create({'company_id': company.id, 'sender': '01711000111', 'body': 'Hello',
                               'assigned_user_id': cls.agent.id})
        cls.theirs = Log.create({'company_id': company.id, 'sender': '01711000222', 'body': 'Hi',
                                 'assigned_user_id': cls.other.id})

    def test_user_sees_only_own_sms(self):
        visible = self.env['dotbd.voip.sms.log'].with_user(self.agent).search([])
        self.assertIn(self.mine, visible)
        self.assertNotIn(self.theirs, visible)
        with self.assertRaises(AccessError):
            self.mine.with_user(self.agent).unlink()

    def test_officer_sees_all_manager_can_clean_up(self):
        visible = self.env['dotbd.voip.sms.log'].with_user(self.officer).search([])
        self.assertIn(self.theirs, visible)
        with self.assertRaises(AccessError):
            self.theirs.with_user(self.officer).unlink()
        self.theirs.with_user(self.manager).unlink()
        self.assertFalse(self.theirs.exists())
