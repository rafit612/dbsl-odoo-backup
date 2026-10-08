# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import DotbdVoipCommon


@tagged('post_install', '-at_install')
class TestCallCenter(DotbdVoipCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_voip()
        cls.officer = new_test_user(cls.env, login='voip_officer', name='Voip Officer',
                                    groups='base.group_user,dotbd_voip.group_voip_officer')
        cls.Call = cls.env['dotbd.voip.call']

    def _finished_call(self, **kwargs):
        Call = self.Call.with_user(self.user)
        call = Call.browse(Call.create_and_format('+880 1711-000111', **kwargs)['id'])
        call.action_start()
        call.action_end()
        return call

    def _call_messages(self, record):
        return record.message_ids.filtered(lambda m: 'call' in (m.body or '').lower())

    def test_finished_call_logged_on_contact(self):
        call = self._finished_call()
        self.assertTrue(call.logged)
        message = self._call_messages(self.partner)[:1]
        self.assertIn('Outgoing call', message.body)
        self.assertIn('Duration', message.body)
        self.assertEqual(message.author_id, self.user.partner_id)

    def test_logged_on_the_record_it_came_from(self):
        company = self.env['res.partner'].create({'name': 'Karim Group', 'phone': '+8801711000999'})
        self._finished_call(res_model='res.partner', res_id=company.id)
        self.assertTrue(self._call_messages(company))

    def test_note_and_outcome_follow_the_log(self):
        call = self._finished_call()
        resolved = self.env.ref('dotbd_voip.call_tag_resolved')
        call.with_user(self.user).write({'note': 'Router restarted', 'tag_ids': [(6, 0, resolved.ids)]})
        note = self.partner.message_ids.filtered(lambda m: 'Router restarted' in (m.body or ''))
        self.assertTrue(note)
        self.assertIn('Resolved', note.body)

    def test_company_can_turn_logging_off(self):
        self.env.company.dotbd_voip_log_calls = False
        call = self._finished_call()
        self.assertFalse(call.logged)
        self.assertFalse(self._call_messages(self.partner))

    def test_unanswered_call_is_logged_as_cancelled(self):
        Call = self.Call.with_user(self.user)
        call = Call.browse(Call.create_and_format('+880 1711-000111')['id'])
        call.action_end()
        self.assertIn('Cancelled', self._call_messages(self.partner)[:1].body)

    def test_linked_records_and_card(self):
        call = self._finished_call()
        self.assertIn('Karim Traders', call.related_html)
        card = self.Call.with_user(self.user).get_card_actions('01711000111')
        self.assertEqual(card['partner_id'], self.partner.id, 'the number finds the contact')
        self.assertEqual(card['history_count'], 1)
        action = self.Call.with_user(self.user).action_open_history('01711000111')
        self.assertEqual(self.Call.search(action['domain']), call)

    def test_log_on_another_record(self):
        call = self._finished_call()
        # Only records the agent may edit are offered.
        self.assertFalse(self.Call.with_user(self.user).get_log_targets(call.id))
        self.user.group_ids += self.env.ref('base.group_partner_manager')
        targets = self.Call.with_user(self.user).get_log_targets(call.id)
        self.assertIn(('res.partner', self.partner.id), [(t['model'], t['id']) for t in targets])
        count = len(self.partner.message_ids)
        call.with_user(self.user).action_log_on('res.partner', self.partner.id)
        self.assertEqual(len(self.partner.message_ids), count + 1)

    def test_officer_sees_all_calls_but_user_does_not(self):
        call = self._finished_call()
        self.assertIn(call, self.Call.with_user(self.officer).search([]))
        self.assertNotIn(call, self.Call.with_user(self.other_user).search([]))

    def test_activity_phone_for_chatter(self):
        call_type = self.env.ref('mail.mail_activity_data_call')
        activity = self.partner.activity_schedule(activity_type_id=call_type.id, user_id=self.user.id)
        self.assertEqual(activity.with_user(self.user).dotbd_voip_phone, self.partner.phone)
        todo = self.partner.activity_schedule('mail.mail_activity_data_todo', user_id=self.user.id)
        self.assertFalse(todo.dotbd_voip_phone, 'only call activities show a number')

    def test_default_outcomes(self):
        names = [tag['name'] for tag in self.Call.with_user(self.user).get_tags()]
        self.assertIn('Resolved', names)
        self.assertIn('Call back', names)

    def test_on_a_call_presence(self):
        self.env['mail.presence'].sudo().create({'user_id': self.user.id, 'status': 'online'})
        self.user.sudo().manual_im_status = 'away'
        Call = self.Call.with_user(self.user)
        call = Call.browse(Call.create_and_format('01711000111')['id'])
        call.action_start()
        self.assertEqual(self.user.manual_im_status, 'on_call')
        self.assertEqual(self.user.partner_id.im_status, 'on_call')
        call.action_end()
        self.assertEqual(self.user.manual_im_status, 'away', 'the previous status comes back')

    def test_queue_codes_on_desk_phone(self):
        from unittest.mock import patch

        from odoo.addons.dotbd_voip.models.dotbd_voip_desk_phone import DotbdVoipDeskPhone as DeskPhone

        sent = []

        def fake_get(phone, url, params):
            sent.append(params['phonenumber'])
            return {'response': 'success', 'body': True}

        count = self.Call.search_count([])
        with patch.object(DeskPhone, '_gs_http_get', fake_get):
            self.Call.with_user(self.user).desk_dial_code('*45')
        self.assertEqual(sent, ['*45'])
        self.assertEqual(self.Call.search_count([]), count, 'a feature code is not a call')
        self.assertTrue(self.env['res.users'].with_user(self.user).dotbd_voip_set_in_queue(True))

    def test_config_queue_and_desk_extension(self):
        provider = self.env.ref('dotbd_voip.provider_demo')
        provider.write({'queue_login_code': '*45', 'queue_logout_code': '*46'})
        self.phone.extension = '1002'
        self.user.dotbd_voip_provider_id = provider
        config = self.env['res.users'].with_user(self.user).dotbd_voip_get_config()
        self.assertEqual((config['queueLoginCode'], config['queueLogoutCode']), ('*45', '*46'))
        self.assertEqual(config['deskPhone']['extension'], '1002')
