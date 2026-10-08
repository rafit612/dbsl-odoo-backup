# -*- coding: utf-8 -*-
import io
import wave

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.binary import BinaryBytes


@tagged('post_install', '-at_install')
class TestVoiceCampaign(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager = new_test_user(
            cls.env, login='voice_campaign_manager', name='Voice Campaign Manager',
            groups='base.group_user,dotbd_voip.group_voip_manager',
        )

    def _wav(self, seconds=2):
        stream = io.BytesIO()
        with wave.open(stream, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(8000)
            wav.writeframes(b'\0\0' * 8000 * seconds)
        return BinaryBytes(stream.getvalue(), filename='campaign.wav')

    def _campaign(self, partners):
        campaign = self.env['dotbd.voip.voice.campaign'].create({
            'name': 'Consent and reporting campaign',
            'company_id': self.env.company.id,
            'audio_mode': 'upload',
            'audio_binary': self._wav(),
            'audio_filename': 'campaign.wav',
            'partner_ids': [(6, 0, partners.ids)],
        })
        campaign.with_user(self.manager).action_prepare_audio()
        campaign.invalidate_recordset(['audio_binary', 'audio_duration_seconds'])
        return campaign.with_user(self.manager)

    def test_queue_records_consent_exclusion_and_duplicate_number(self):
        partner = self.env['res.partner'].create({
            'name': 'Campaign consented', 'phone': '+8801711223344',
            'dotbd_voip_marketing_call_consent': True,
        })
        duplicate = self.env['res.partner'].create({
            'name': 'Campaign duplicate', 'phone': '+8801711223344',
            'dotbd_voip_marketing_call_consent': True,
        })
        no_consent = self.env['res.partner'].create({
            'name': 'Campaign no consent', 'phone': '+8801811223344',
        })
        campaign = self._campaign(partner | duplicate | no_consent)

        campaign.action_queue()

        self.assertEqual(campaign.state, 'queued')
        self.assertEqual(campaign.audio_duration_seconds, 2)
        self.assertEqual(campaign.total_count, 3)
        self.assertEqual(campaign.queued_count, 1)
        self.assertEqual(campaign.excluded_count, 2)
        self.assertEqual(campaign.recipient_ids.filtered(lambda row: row.partner_id == partner).state, 'queued')
        self.assertIn('already included', campaign.recipient_ids.filtered(
            lambda row: row.partner_id == duplicate).result_note)
        self.assertIn('consent', campaign.recipient_ids.filtered(
            lambda row: row.partner_id == no_consent).result_note)
        job = campaign.recipient_ids.filtered(lambda row: row.partner_id == partner).outbound_call_id
        self.assertEqual(job.event_type, 'marketing_campaign')
        self.assertEqual(job.state, 'ready')
        self.assertFalse(job.audio_binary, 'The campaign shares its WAV instead of copying it to each call.')

    def test_queued_campaign_content_is_immutable(self):
        partner = self.env['res.partner'].create({
            'name': 'Campaign immutable contact', 'phone': '+8801911223344',
            'dotbd_voip_marketing_call_consent': True,
        })
        campaign = self._campaign(partner)
        campaign.action_queue()

        with self.assertRaises(UserError):
            campaign.write({'script_text': 'Changed after queueing'})

    def test_campaign_result_counters_use_pbX_events_and_keypad(self):
        partners = self.env['res.partner'].create([
            {'name': 'Campaign result one', 'phone': '+8801611223344'},
            {'name': 'Campaign result two', 'phone': '+8801511223344'},
        ])
        campaign = self._campaign(partners)
        recipients = self.env['dotbd.voip.voice.campaign.recipient'].create([
            {'campaign_id': campaign.id, 'partner_id': partners[0].id,
             'phone_number': partners[0].phone, 'state': 'played_full', 'answered': True,
             'connected_seconds': 18, 'playback_completed': True, 'response_digit': '1'},
            {'campaign_id': campaign.id, 'partner_id': partners[1].id,
             'phone_number': partners[1].phone, 'state': 'answered', 'answered': True,
             'connected_seconds': 7},
        ])

        self.assertEqual(campaign.total_count, 2)
        self.assertEqual(campaign.answered_count, 2)
        self.assertEqual(campaign.heard_5_count, 2)
        self.assertEqual(campaign.heard_10_count, 1)
        self.assertEqual(campaign.completed_audio_count, 1)
        self.assertEqual(campaign.response_count, 1)
        self.assertEqual(len(recipients), 2)
