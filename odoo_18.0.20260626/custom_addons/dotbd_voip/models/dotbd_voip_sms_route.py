# -*- coding: utf-8 -*-
"""Send Odoo's SMS through the phone line (SIP MESSAGE) or an HTTP gateway.

Odoo 20 picks the sender class with ``res.company._get_sms_api_class`` (the
same hook ``sms_twilio`` uses), so every SMS in Odoo (composer, marketing,
automations) follows the route chosen in Phone settings.
"""

import base64
import logging
import re
from urllib.parse import quote

import requests

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.addons.sms.tools.sms_api import SmsApiBase

_logger = logging.getLogger(__name__)

MUTHOSMS_URL = ('https://muthosms.com/muthoapi/smsapi/sendsms'
                '?token={token}&tono={number}&smsbody={message}&ismask=no')


def _digits(number):
    return re.sub(r'[^\d+]', '', number or '')


def carrier_number(provider, number):
    """The number the way the carrier expects it (same rule as the dialplan)."""
    number = _digits(number)
    if not number.startswith('+'):
        return number
    if provider.trunk_plus_handling == 'national':
        code = str(provider.trunk_country_id.phone_code or '')
        if code and number[1:].startswith(code):
            return '0' + number[1 + len(code):]
        return '00' + number[1:]
    if provider.trunk_plus_handling == '00':
        return '00' + number[1:]
    return number


class SmsApiSip(SmsApiBase):
    """SMS as SIP MESSAGE through the managed Asterisk and the carrier line."""

    def _send_sms_batch(self, messages, delivery_reports_url=False):
        company = (self.company or self.env.company).sudo()
        provider = company._dotbd_voip_sms_provider()
        results = []
        for message in messages:
            body = message.get('content') or ''
            for number_info in message.get('numbers') or []:
                uuid = number_info['uuid']
                if not provider:
                    results.append({'uuid': uuid, 'state': 'server_error', 'failure_reason': _(
                        'No phone line with a carrier is set up for SMS (Phone settings).')})
                    continue
                to = carrier_number(provider, number_info['number'])
                if not to:
                    results.append({'uuid': uuid, 'state': 'wrong_number_format'})
                    continue
                domain = (provider.trunk_domain or provider.trunk_host).strip()
                user = (provider.trunk_caller_id or provider.trunk_username).strip()
                try:
                    response, _events = provider._ami().run(
                        'MessageSend', To=f'pjsip:carrier/sip:{to}@{domain}',
                        From=f'<sip:{user}@{domain}>',
                        Base64Body=base64.b64encode(body.encode()).decode())
                except (OSError, UserError) as error:
                    _logger.warning('SIP SMS to %s failed: %s', to, error)
                    results.append({'uuid': uuid, 'state': 'server_error', 'failure_reason': str(error)})
                    continue
                if response.get('Response') == 'Success':
                    results.append({'uuid': uuid, 'state': 'success'})
                else:
                    results.append({'uuid': uuid, 'state': 'server_error', 'failure_reason': _(
                        'The phone line refused the SMS: %s', response.get('Message', ''))})
        return results


class SmsApiHttpGateway(SmsApiBase):
    """SMS through any HTTP gateway (MuthoSMS, SSL Wireless, ...) from a URL template."""

    def _send_sms_batch(self, messages, delivery_reports_url=False):
        company = (self.company or self.env.company).sudo()
        template = (company.dotbd_voip_sms_gateway_url or '').strip()
        success_text = (company.dotbd_voip_sms_gateway_success or '').strip()
        session = requests.Session()
        results = []
        for message in messages:
            body = message.get('content') or ''
            for number_info in message.get('numbers') or []:
                uuid = number_info['uuid']
                number = _digits(number_info['number']).lstrip('+')
                if not template:
                    results.append({'uuid': uuid, 'state': 'server_error',
                                    'failure_reason': _('Fill in the SMS gateway URL in Phone settings.')})
                    continue
                url = template.format(
                    token=quote(company.dotbd_voip_sms_gateway_token or '', safe=''),
                    number=quote(number, safe=''), message=quote(body, safe=''))
                try:
                    response = session.get(url, timeout=20)
                except requests.RequestException as error:
                    _logger.warning('SMS gateway error for %s: %s', number, error)
                    results.append({'uuid': uuid, 'state': 'server_error', 'failure_reason': str(error)})
                    continue
                if response.ok and (not success_text or success_text in response.text):
                    results.append({'uuid': uuid, 'state': 'success'})
                else:
                    results.append({'uuid': uuid, 'state': 'server_error', 'failure_reason': _(
                        'The SMS gateway answered %(code)s: %(text)s',
                        code=response.status_code, text=response.text[:200])})
        return results


class ResCompany(models.Model):
    _inherit = 'res.company'

    dotbd_voip_sms_route = fields.Selection([
        ('odoo', 'Odoo SMS (IAP credits)'),
        ('sip', 'Phone line (SIP carrier)'),
        ('http', 'SMS gateway (HTTP)'),
    ], string='Send SMS Through', default='odoo', required=True)
    dotbd_voip_sms_provider_id = fields.Many2one(
        'dotbd.voip.provider', string='SMS Phone Line',
        domain="[('trunk_host', '!=', False)]",
        help='The PBX provider whose carrier line sends the SMS. Empty: the first one with a carrier.')
    dotbd_voip_sms_gateway_url = fields.Char(
        string='Gateway URL', default=MUTHOSMS_URL,
        help='Address Odoo opens for each SMS. {number} is the number with country code '
             '(8801…), {message} the text and {token} the key below.')
    dotbd_voip_sms_gateway_token = fields.Char(
        string='Gateway Key', groups='dotbd_voip.group_voip_manager', copy=False)
    dotbd_voip_sms_gateway_success = fields.Char(
        string='Success Reply Contains', default='Success',
        help='Text the gateway reply contains when the SMS is accepted. Empty: any HTTP 200.')

    def _get_sms_api_class(self):
        route = self.sudo().dotbd_voip_sms_route
        if route == 'sip':
            return SmsApiSip
        if route == 'http':
            return SmsApiHttpGateway
        return super()._get_sms_api_class()

    def _dotbd_voip_sms_provider(self):
        self.ensure_one()
        company = self.sudo()
        return company.dotbd_voip_sms_provider_id or self.env['dotbd.voip.provider'].sudo().search([
            ('trunk_host', '!=', False), ('ami_password', '!=', False),
            '|', ('company_id', '=', company.id), ('company_id', '=', False),
        ], limit=1)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dotbd_voip_sms_route = fields.Selection(related='company_id.dotbd_voip_sms_route', readonly=False)
    dotbd_voip_sms_provider_id = fields.Many2one(related='company_id.dotbd_voip_sms_provider_id', readonly=False)
    dotbd_voip_sms_gateway_url = fields.Char(related='company_id.dotbd_voip_sms_gateway_url', readonly=False)
    dotbd_voip_sms_gateway_token = fields.Char(related='company_id.dotbd_voip_sms_gateway_token', readonly=False)
    dotbd_voip_sms_gateway_success = fields.Char(related='company_id.dotbd_voip_sms_gateway_success', readonly=False)

    def action_dotbd_voip_test_sms(self):
        """Send one SMS to the current user's mobile through the chosen route."""
        self.ensure_one()
        self.execute()
        number = self.env.user.partner_id.phone
        if not number:
            raise UserError(_('Put your own mobile number on your user\'s contact first.'))
        sms = self.env['sms.sms'].sudo().create({
            'number': number, 'body': _('Test SMS from Odoo (%s).', self.company_id.name),
        })
        sms._send(unlink_sent=False)
        ok = sms.state in ('pending', 'sent')
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'title': _('Test SMS'),
                'message': _('Sent to %s. Check the phone.', number) if ok else _(
                    'Not sent: %s', sms.failure_type or sms.state),
                'type': 'success' if ok else 'danger', 'sticky': not ok,
            },
        }
