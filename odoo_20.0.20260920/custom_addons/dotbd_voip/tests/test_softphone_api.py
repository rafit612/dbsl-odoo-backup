# -*- coding: utf-8 -*-
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .common import DotbdVoipCommon


@tagged('post_install', '-at_install')
class TestSoftphoneApi(DotbdVoipCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_voip()
        cls.Call = cls.env['dotbd.voip.call']

    def test_outgoing_call_lifecycle(self):
        Call = self.Call.with_user(self.user)
        data = Call.create_and_format('01711 000111')
        self.assertEqual(data['partner']['id'], self.partner.id)
        self.assertEqual(data['state'], 'calling')
        call = Call.browse(data['id'])
        call.action_start()
        self.assertEqual(call.state, 'ongoing')
        call.action_end(note='Wants a quote')
        self.assertEqual(call.state, 'terminated')
        self.assertEqual(call.note, 'Wants a quote')

    def test_cancelled_and_missed(self):
        Call = self.Call.with_user(self.user)
        outgoing = Call.browse(Call.create_and_format('123')['id'])
        outgoing.action_end()
        self.assertEqual(outgoing.state, 'aborted')
        incoming = Call.browse(Call.create_and_format('456', direction='incoming')['id'])
        self.assertEqual(incoming.state, 'ringing')
        incoming.action_end()
        self.assertEqual(incoming.state, 'missed')

    def test_withheld_caller_id(self):
        data = self.Call.with_user(self.user).create_and_format('', direction='incoming')
        self.assertEqual(data['phone_number'], 'Unknown')
        with self.assertRaises(UserError):
            self.Call.with_user(self.user).create_and_format('', direction='outgoing')

    def test_users_see_only_their_calls(self):
        mine = self.Call.with_user(self.user).create_and_format('111')
        self.Call.with_user(self.other_user).create_and_format('222')
        recent = self.Call.with_user(self.user).get_recent_calls()
        self.assertEqual([c['id'] for c in recent], [mine['id']])
        other_calls = self.Call.with_user(self.other_user).search([])
        self.assertNotIn(mine['id'], other_calls.ids)
        self.assertEqual(self.Call.with_user(self.manager).search_count([('id', '=', mine['id'])]), 1)

    def test_cannot_end_someone_elses_call(self):
        mine = self.Call.with_user(self.user).create_and_format('111')
        # The record rule hides the call (AccessError is a UserError).
        with self.assertRaises(UserError):
            self.Call.with_user(self.other_user).browse(mine['id']).action_end()

    def test_missed_counter(self):
        Call = self.Call.with_user(self.user)
        Call.browse(Call.create_and_format('456', direction='incoming')['id']).action_miss()
        self.assertEqual(Call.get_missed_count(), 1)
        Call.mark_all_seen()
        self.assertEqual(Call.get_missed_count(), 0)

    def test_sip_password_private(self):
        self.user.sudo().write({'dotbd_voip_secret': 's3cret',
                                'dotbd_voip_provider_id': self.env.ref('dotbd_voip.provider_demo').id})
        # The owner reads it through their own config and preferences.
        config = self.env['res.users'].with_user(self.user).dotbd_voip_get_config()
        self.assertEqual(config['secret'], 's3cret')
        self.assertEqual(config['provider']['mode'], 'demo', 'the demo provider is the fallback')
        own = self.user.with_user(self.user).read(['dotbd_voip_secret'])
        self.assertEqual(own[0]['dotbd_voip_secret'], 's3cret')
        # A colleague cannot see it (Odoo 20: the field reads empty for others)
        # nor change it.
        self.assertFalse(self.user.with_user(self.other_user).read(['dotbd_voip_secret'])[0]['dotbd_voip_secret'])
        with self.assertRaises(AccessError):
            self.user.with_user(self.other_user).write({'dotbd_voip_secret': 'stolen'})

    def test_desk_phone_password_private(self):
        with self.assertRaises(AccessError):
            self.phone.with_user(self.user).read(['cti_password'])

    def test_user_can_edit_own_voip_preferences(self):
        self.user.with_user(self.user).write({
            'dotbd_voip_username': '1001', 'dotbd_voip_secret': 'x', 'dotbd_voip_call_method': 'softphone',
        })
        self.assertEqual(self.user.dotbd_voip_username, '1001')

    def test_call_activities(self):
        call_type = self.env.ref('mail.mail_activity_data_call')
        activity = self.partner.activity_schedule(activity_type_id=call_type.id, user_id=self.user.id,
                                                  summary='Follow up quote')
        activities = self.env['mail.activity'].with_user(self.user).dotbd_voip_get_call_activities()
        self.assertEqual(len(activities), 1)
        self.assertEqual(activities[0]['phone'], self.partner.phone)
        self.assertEqual(activities[0]['partner_id'], self.partner.id)
        data = self.Call.with_user(self.user).create_and_format(
            activities[0]['phone'], activity_id=activity.id)
        self.assertEqual(data['activity_name'], 'Follow up quote')
        self.assertEqual((data['res_model'], data['res_id']), ('res.partner', self.partner.id))
        activity.with_user(self.user).dotbd_voip_mark_done('Done by phone')
        # Odoo 19 archives done activities instead of deleting them.
        self.assertFalse(activity.exists() and activity.active)
        self.assertFalse(self.env['mail.activity'].with_user(self.user).dotbd_voip_get_call_activities())

    def test_add_to_call_queue(self):
        # Like Enterprise, queueing schedules an activity, which needs edit
        # rights on the contact.
        self.user.group_ids += self.env.ref('base.group_partner_manager')
        no_phone = self.env['res.partner'].create({'name': 'No Phone'})
        partners = (self.partner | no_phone).with_user(self.user)
        result = partners.action_dotbd_voip_add_to_call_queue()
        self.assertIn('1 record(s) added', result['params']['message'])
        self.assertIn('1 skipped', result['params']['message'])
        activities = self.env['mail.activity'].with_user(self.user).dotbd_voip_get_call_activities()
        self.assertEqual([a['res_id'] for a in activities], [self.partner.id])
        # Queueing again does not duplicate.
        partners.action_dotbd_voip_add_to_call_queue()
        self.assertEqual(len(self.env['mail.activity'].with_user(self.user).dotbd_voip_get_call_activities()), 1)
        result = self.partner.with_user(self.user).action_dotbd_voip_remove_from_call_queue()
        self.assertIn('1 record(s) removed', result['params']['message'])
        self.assertFalse(self.partner.with_user(self.user).dotbd_voip_in_call_queue)

    def test_t9_search(self):
        john = self.env['res.partner'].create({'name': 'Jöhn Smith', 'phone': '+15550109999'})
        self.assertEqual(john.dotbd_voip_t9, ' 5646 76484')
        Partner = self.env['res.partner'].with_user(self.user)
        self.assertIn(john.id, [c['id'] for c in Partner.dotbd_voip_search_contacts('5646', t9=True)])
        self.assertIn(john.id, [c['id'] for c in Partner.dotbd_voip_search_contacts('76484', t9=True)],
                      'any word of the name')
        self.assertNotIn(john.id, [c['id'] for c in Partner.dotbd_voip_search_contacts('646', t9=True)],
                         'only from the start of a word')
        self.assertIn(john.id, [c['id'] for c in Partner.dotbd_voip_search_contacts('0109999', t9=True)],
                      'digits of the number')

    def test_contact_search(self):
        found = self.env['res.partner'].with_user(self.user).dotbd_voip_search_contacts('Karim')
        self.assertEqual([c['id'] for c in found], [self.partner.id])

    def test_partner_call_count(self):
        self.Call.with_user(self.user).create_and_format('01711000111')
        self.assertEqual(self.partner.dotbd_voip_call_count, 1)

    def test_dnd_timer(self):
        from datetime import timedelta
        from freezegun import freeze_time

        from odoo import fields

        Users = self.env['res.users'].with_user(self.user)
        now = fields.Datetime.now()
        with freeze_time(now):
            result = Users.dotbd_voip_set_dnd(True, 30)
        self.assertTrue(result['dnd'])
        with freeze_time(now + timedelta(minutes=29)):
            self.assertTrue(Users.dotbd_voip_get_config()['dnd'])
        with freeze_time(now + timedelta(minutes=31)):
            self.assertFalse(Users.dotbd_voip_get_config()['dnd'], 'the timer ran out')
        Users.dotbd_voip_set_dnd(True)
        with freeze_time(now + timedelta(days=30)):
            self.assertTrue(Users.dotbd_voip_get_config()['dnd'], 'until turned off')
        Users.dotbd_voip_set_dnd(False)
        self.assertFalse(Users.dotbd_voip_get_config()['dnd'])

    def test_external_phone_method(self):
        self.user.with_user(self.user).write({
            'dotbd_voip_call_method': 'external', 'dotbd_voip_external_number': '+8801711000111'})
        config = self.env['res.users'].with_user(self.user).dotbd_voip_get_config()
        self.assertEqual((config['callMethod'], config['externalNumber']), ('external', '+8801711000111'))

    def test_config_countries_and_mobile(self):
        config = self.env['res.users'].with_user(self.user).dotbd_voip_get_config()
        bd = next(c for c in config['countries'] if c['code'] == 'bd')
        self.assertEqual(bd['dial'], '880')
        self.assertTrue(bd['flag'])
        self.assertEqual(config['mobileMethod'], 'ask')
        self.assertIn(config['recordPolicy'], ('disabled', 'user', 'always'))
