# -*- coding: utf-8 -*-
import base64
from unittest.mock import MagicMock, patch

from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.dotbd_voip.models.dotbd_voip_asterisk import AsteriskManager
from odoo.addons.dotbd_voip.models.dotbd_voip_sms_route import (
    SmsApiHttpGateway, SmsApiSip, carrier_number)
from odoo.addons.sms.tools.sms_api import SmsApi

from .test_asterisk_managed import ManagedProviderCommon


@tagged('post_install', '-at_install')
class TestSmsRoute(ManagedProviderCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_provider()
        cls.company = cls.env.company

    def _send(self, number='+8801558255612', body='Hello ভাই'):
        sms = self.env['sms.sms'].create({'number': number, 'body': body})
        sms._send(unlink_sent=False)
        return sms

    def test_route_picks_the_sender(self):
        self.assertIs(self.company._get_sms_api_class(), SmsApi)
        self.company.dotbd_voip_sms_route = 'sip'
        self.assertIs(self.company._get_sms_api_class(), SmsApiSip)
        self.company.dotbd_voip_sms_route = 'http'
        self.assertIs(self.company._get_sms_api_class(), SmsApiHttpGateway)

    def test_carrier_number_follows_the_line(self):
        self.assertEqual(carrier_number(self.provider, '+880 1558-255612'), '01558255612')
        self.assertEqual(carrier_number(self.provider, '+44 20 7946 0000'), '00442079460000')
        self.provider.trunk_plus_handling = 'keep'
        self.assertEqual(carrier_number(self.provider, '+8801558255612'), '+8801558255612')

    def test_sip_route_sends_a_sip_message(self):
        self.company.dotbd_voip_sms_route = 'sip'
        with patch.object(AsteriskManager, 'run', return_value=({'Response': 'Success'}, [])) as run:
            sms = self._send()
        action, headers = run.call_args.args[0], run.call_args.kwargs
        self.assertEqual(action, 'MessageSend')
        self.assertEqual(headers['To'], 'pjsip:carrier/sip:01558255612@sip.carrier.test')
        self.assertEqual(headers['From'], '<sip:09617171533@sip.carrier.test>')
        self.assertEqual(base64.b64decode(headers['Base64Body']).decode(), 'Hello ভাই')
        self.assertEqual(sms.state, 'pending')

    def test_sip_route_reports_a_refusal(self):
        self.company.dotbd_voip_sms_route = 'sip'
        with patch.object(AsteriskManager, 'run',
                          return_value=({'Response': 'Error', 'Message': 'Permission denied'}, [])):
            sms = self._send()
        self.assertEqual(sms.state, 'error')
        with patch.object(AsteriskManager, 'run', side_effect=OSError('refused')):
            sms = self._send()
        self.assertEqual(sms.state, 'error')

    def test_http_route_fills_the_url(self):
        self.company.write({'dotbd_voip_sms_route': 'http', 'dotbd_voip_sms_gateway_token': 'k&1'})
        reply = MagicMock(ok=True, status_code=200, text='{"message":"Success","smsid":7}')
        with patch('requests.Session.get', return_value=reply) as get:
            sms = self._send(body='Due: 500 tk')
        url = get.call_args.args[0]
        self.assertIn('token=k%261', url)
        self.assertIn('tono=8801558255612', url)
        self.assertIn('smsbody=Due%3A%20500%20tk', url)
        self.assertEqual(sms.state, 'pending')
        reply.text = '{"message":"Invalid token"}'
        with patch('requests.Session.get', return_value=reply):
            self.assertEqual(self._send().state, 'error')

    def test_carrier_sms_reach_the_webhook(self):
        self.assertIn('message_context = dotbd-sms-in', self.provider._asterisk_pjsip_conf())
        conf = self.provider._asterisk_extensions_conf()
        token = self.company.dotbd_voip_sms_webhook_token
        self.assertIn('[dotbd-sms-in]', conf)
        self.assertIn(f'/dotbd_voip/sms/inbound/{token}?db=', conf)
        self.assertIn('${MESSAGE(body)}', conf)


@tagged('post_install', '-at_install')
class TestSipSmsWebhook(HttpCase):

    def test_sip_sender_becomes_the_number(self):
        company = self.env.company
        company.dotbd_voip_enable_inbound_sms_forwarding = True
        response = self.url_open(
            f'/dotbd_voip/sms/inbound/{company.dotbd_voip_sms_webhook_token}',
            data={'sender': '"01558255612" <sip:01558255612@202.40.176.2>', 'message': 'Hi from mobile'})
        self.assertEqual(response.status_code, 200, response.text)
        log = self.env['dotbd.voip.sms.log'].search([('body', '=', 'Hi from mobile')])
        self.assertEqual(log.sender, '01558255612')
