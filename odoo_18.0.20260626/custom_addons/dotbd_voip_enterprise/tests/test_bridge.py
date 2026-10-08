# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from odoo.addons.dotbd_voip.models.dotbd_voip_desk_phone import DotbdVoipDeskPhone as DeskPhone


@tagged('post_install', '-at_install')
class TestEnterpriseBridge(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref('base.user_admin')
        cls.contact = cls.env['res.partner'].create({'name': 'Bridge Contact', 'phone': '+15550100500'})
        cls.phone = cls.env['dotbd.voip.desk.phone'].create({
            'name': 'Bridge GXP', 'host': '192.0.2.20', 'cti_password': 'pw',
            'token': 'bridge-token-0123456789abcdef', 'user_ids': [(6, 0, cls.admin.ids)],
        })

    def _event(self, event, remote):
        return self.url_open(f'/dotbd_voip/gs/bridge-token-0123456789abcdef/{event}'
                             f'?mac=000b82aabbcc&remote={remote}')

    def test_desk_calls_mirrored_into_enterprise_history(self):
        self._event('incoming', '5550100500')
        call = self.env['dotbd.voip.call'].search([('desk_phone_id', '=', self.phone.id)])
        self.assertEqual(call.voip_call_id.state, 'calling', '"ringing" maps to "calling"')
        self.assertEqual(call.voip_call_id.direction, 'incoming')
        self.assertEqual(call.voip_call_id.partner_id, self.contact)
        self.assertEqual(call.voip_call_id.user_id, self.admin)
        self._event('answered', '5550100500')
        self._event('terminated', '5550100500')
        self.assertEqual(call.voip_call_id.state, 'terminated')
        self.assertTrue(call.voip_call_id.end_date)
        self.assertEqual(self.env['voip.call'].search_count([('phone_number', '=', call.phone_number)]), 1)

    def test_our_phone_app_menu_kept_without_providers(self):
        # Enterprise 18 has no Phone app menu, so ours stays for desk phones.
        self.assertTrue(self.env.ref('dotbd_voip.menu_dotbd_voip_root').active)
        self.assertFalse(self.env.ref('dotbd_voip.menu_dotbd_voip_providers').active)

    def test_enterprise_phone_field_dials_desk_phone(self):
        self.admin.dotbd_voip_call_method = 'desk_phone'
        sent = []

        def fake_get(self, url, params):
            sent.append((url.rsplit('/', 1)[-1], params.get('phonenumber')))
            return {'response': 'success', 'body': True}

        with patch.object(DeskPhone, '_gs_http_get', fake_get):
            self.start_tour(f'/odoo/res.partner/{self.contact.id}', 'dotbd_voip_enterprise_desk', login='admin')
        self.assertEqual(sent, [('api-make_call', '+15550100500')])
        call = self.env['dotbd.voip.call'].search([('desk_phone_id', '=', self.phone.id)])
        self.assertEqual((call.state, call.partner_id), ('calling', self.contact))
        self.assertTrue(call.voip_call_id, 'mirrored into the Enterprise history')
