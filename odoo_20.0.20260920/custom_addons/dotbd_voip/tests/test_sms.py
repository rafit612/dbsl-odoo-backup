# -*- coding: utf-8 -*-
import unittest

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVoipSms(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'sms.composer' not in cls.env:
            raise unittest.SkipTest('SMS is not installed.')

    def test_send_sms_to_contact_and_to_number(self):
        partner = self.env['res.partner'].create({'name': 'Sms Customer', 'phone': '+8801711000777'})
        Call = self.env['dotbd.voip.call']
        card = Call.get_card_actions('01711000777')
        self.assertIn('sms', [tool['key'] for tool in card['tools']])
        action = Call.run_card_tool('sms', '01711000777', partner_id=partner.id)
        self.assertEqual(action['res_model'], 'sms.composer')
        self.assertEqual(action['context']['default_res_id'], partner.id)
        composer = self.env['sms.composer'].with_context(action['context']).create({'body': 'Hello'})
        self.assertEqual(composer.recipient_single_number_itf or composer.recipient_single_number, '+8801711000777')
        unknown = Call.run_card_tool('sms', '+8801999000111')
        self.assertEqual(unknown['context'], {'default_composition_mode': 'numbers', 'default_numbers': '+8801999000111'})
