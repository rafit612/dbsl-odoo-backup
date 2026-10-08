# -*- coding: utf-8 -*-
import logging
import secrets
from urllib.parse import urlencode

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .utils import clean_number

_logger = logging.getLogger(__name__)

# Action URL events of Grandstream GXP16xx/17xx/21xx phones that Odoo handles
# (web UI: Maintenance > Action URL, or Settings > Outbound Notification >
# Action URL on newer firmware). Key = URL path segment, value = label
# exactly as the phone's web UI shows it.
GS_EVENTS = {
    'incoming': 'Incoming Call',
    'outgoing': 'Outgoing Call',
    'answered': 'Answered Call',
    'established': 'Established Call',
    'terminated': 'Terminated Call',
    'missed': 'Missed Call',
    'rejected': 'Rejected Call',
    'forwarded': 'Forwarded Call',
    'registered': 'Registered',
    'unregistered': 'Unregistered',
    'register_failed': 'Register Failed',
}

# Phone-side variables (GXP16xx admin guide, "Supported Dynamic Variables").
# The display name goes last: it is the only free-text value, so if the phone
# sends it unescaped it cannot swallow the other parameters.
GS_VARIABLES = '&'.join([
    'mac=$mac', 'ip=$phone_ip', 'local=$local', 'remote=$remote',
    'line=$active_user', 'name=$display_remote',
])

GS_TIMEOUT = 6


class DotbdVoipDeskPhone(models.Model):
    _name = 'dotbd.voip.desk.phone'
    _description = 'VoIP Desk Phone'
    _inherit = ['mail.thread']
    _order = 'name, id'

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    user_ids = fields.One2many(
        'res.users', 'dotbd_voip_desk_phone_id', string='Users',
        help='Users who dial with this phone. Incoming calls on the phone pop up '
             'for all of them.')
    brand = fields.Selection([('grandstream', 'Grandstream (GXP16xx/17xx/21xx)')],
                             default='grandstream', required=True)
    model_name = fields.Char(string='Model', help='E.g. GXP1620. Filled in by the phone '
                                                  'when it reports an event.')
    host = fields.Char(
        string='Phone Address', required=True, tracking=True,
        help='IP address or host name of the phone as the dialing side sees it, '
             'with an optional port: 192.168.0.132 or 192.168.0.132:8080.')
    extension = fields.Char(
        string='Extension',
        help="The phone's own extension on the PBX. The softphone offers to move a "
             "call to it.")
    use_https = fields.Boolean(string='HTTPS', help='Talk to the phone over https.')
    verify_tls = fields.Boolean(
        string='Verify Certificate', default=False,
        help='Phones ship with self-signed certificates, so this is off by default.')
    cti_password = fields.Char(
        string='Web Password', groups='dotbd_voip.group_voip_manager', copy=False,
        help="The phone's web login password. The phone accepts the admin or "
             "the end-user password; prefer the end-user one.")
    account_index = fields.Selection(
        [('0', 'Account 1'), ('1', 'Account 2'), ('2', 'Account 3'),
         ('3', 'Account 4'), ('4', 'Account 5'), ('5', 'Account 6')],
        string='Dial With', default='0', required=True,
        help='SIP account (line) the phone uses for calls started from Odoo.')
    dial_from = fields.Selection(
        [('server', 'Odoo server'), ('browser', "User's browser")],
        default='server', required=True,
        help='Who sends the dial request to the phone. "Odoo server" keeps the '
             'password on the server and needs the server to reach the phone '
             '(same LAN or VPN). Pick "User\'s browser" when Odoo runs in the '
             'cloud: the desk PC sends the request instead. The browser needs '
             'Odoo served over http, or the phone over https, and the password '
             'is then visible to that user.')
    plus_replacement = fields.Selection(
        [('keep', 'Keep +'), ('00', 'Replace + with 00'), ('strip', 'Remove +')],
        string='Leading +', default='keep', required=True,
        help='How a leading + is sent to the phone. The default GXP dial plan '
             '{ x+ | *x+ | *xx*x+ } has no +, so pick "Replace + with 00" or '
             '"Remove +" unless Settings > Account > Call Settings > Bypass Dial '
             'Plan > API is ticked on the phone.')
    mac = fields.Char(
        string='MAC Address', copy=False,
        help='Learned from the first event the phone sends. Events that come '
             'with another MAC are refused.')
    allowed_ips = fields.Char(
        string='Allowed Source IPs',
        help='Optional comma-separated IPs the phone sends events from. Leave '
             'empty behind NAT or when the phone uses DHCP.')
    token = fields.Char(
        copy=False, readonly=True, groups='dotbd_voip.group_voip_manager',
        default=lambda self: secrets.token_urlsafe(24))
    action_url_setup = fields.Text(
        string='Action URLs', compute='_compute_action_url_setup',
        groups='dotbd_voip.group_voip_manager')
    state = fields.Selection(
        [('unknown', 'Not checked'), ('online', 'Online'),
         ('unregistered', 'Online, SIP not registered'), ('offline', 'Unreachable')],
        default='unknown', readonly=True, copy=False, tracking=True)
    last_event = fields.Char(readonly=True, copy=False)
    last_event_date = fields.Datetime(readonly=True, copy=False)
    call_ids = fields.One2many('dotbd.voip.call', 'desk_phone_id', string='Calls')
    call_count = fields.Integer(compute='_compute_call_count')

    _sql_constraints = [
        ('token_unique', 'UNIQUE(token)', 'The event token must be unique.'),
    ]

    @api.depends('call_ids')
    def _compute_call_count(self):
        counts = dict(self.env['dotbd.voip.call']._read_group(
            [('desk_phone_id', 'in', self.ids)], ['desk_phone_id'], ['__count']))
        for phone in self:
            phone.call_count = counts.get(phone, 0)

    @api.depends('token')
    def _compute_action_url_setup(self):
        base = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        for phone in self:
            if not phone.token:
                phone.action_url_setup = False
                continue
            lines = [
                f'{label}:\n{base}/dotbd_voip/gs/{phone.token}/{event}?{GS_VARIABLES}\n'
                for event, label in GS_EVENTS.items()
            ]
            phone.action_url_setup = '\n'.join(lines)

    @api.constrains('host')
    def _check_host(self):
        for phone in self:
            if phone.host and ('/' in phone.host or ' ' in phone.host.strip()):
                raise ValidationError(_('Enter only the address of the phone, e.g. '
                                        '192.168.0.132, without http:// or a path.'))

    # ------------------------------------------------------------------
    # Grandstream CTI API
    # ------------------------------------------------------------------

    def _gs_base_url(self):
        self.ensure_one()
        return f"{'https' if self.use_https else 'http'}://{self.host.strip()}/cgi-bin/"

    def _gs_params(self, **params):
        self.ensure_one()
        password = self.sudo().cti_password or ''
        # The CTI guide names the credential "passcode"; the GXP16xx admin
        # guide's click-to-dial example names it "password". Firmware accepts
        # one or the other depending on its age, so send both.
        return {'passcode': password, 'password': password, **params}

    def _gs_http_get(self, url, params):
        """The one place that talks HTTP to the phone (tests mock it)."""
        response = requests.get(url, params=params, timeout=GS_TIMEOUT, verify=self.verify_tls)
        response.raise_for_status()
        return response.json()

    def _gs_request(self, function, **params):
        """Call a CTI function on the phone; return the decoded JSON body."""
        self.ensure_one()
        url = self._gs_base_url() + function
        try:
            data = self._gs_http_get(url, self._gs_params(**params))
        except requests.exceptions.RequestException as error:
            _logger.info('Desk phone %s: %s failed: %s', self.name, function, error)
            raise UserError(_('Odoo could not reach the phone "%(name)s" at %(host)s: %(error)s',
                              name=self.name, host=self.host, error=error)) from error
        except ValueError as error:
            raise UserError(_('The phone "%(name)s" gave an answer Odoo does not understand. '
                              'Is %(host)s really a Grandstream phone?',
                              name=self.name, host=self.host)) from error
        body = data.get('body')
        # Wrong passwords come back as HTTP 200 with response "success" and
        # body "unauthorized", so the body has to be checked too.
        if data.get('response') != 'success' or body in (False, 'failed', 'unauthorized', 'unknown'):
            if body == 'unauthorized':
                raise UserError(_('The phone "%(name)s" refused the password. Check the '
                                  'web password on the desk phone record.', name=self.name))
            raise UserError(_('The phone "%(name)s" refused "%(function)s" (answer: %(body)s). '
                              'For dialing, turn on Settings > Call Features > '
                              'Click-To-Dial Feature on the phone.',
                              name=self.name, function=function, body=body))
        return body

    def _dial_string(self, number):
        self.ensure_one()
        number = clean_number(number)
        if number.startswith('+'):
            if self.plus_replacement == '00':
                number = '00' + number[1:]
            elif self.plus_replacement == 'strip':
                number = number[1:]
        return number

    def _gs_make_call_params(self, number):
        self.ensure_one()
        return self._gs_params(phonenumber=self._dial_string(number), account=self.account_index)

    def _gs_dial(self, number):
        self.ensure_one()
        return self._gs_request('api-make_call', phonenumber=self._dial_string(number),
                                account=self.account_index)

    def _gs_operation(self, command):
        self.ensure_one()
        return self._gs_request('api-phone_operation', cmd=command)

    def _browser_dial_url(self, number):
        self.ensure_one()
        return self._gs_base_url() + 'api-make_call?' + urlencode(self._gs_make_call_params(number))

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_test_connection(self):
        self.ensure_one()
        try:
            status = self._gs_request('api-get_phone_status')
            lines = self._gs_request('api-get_line_status')
        except UserError as error:
            self.state = 'offline'
            self.message_post(body=_('Connection test failed: %s', error))
            return self._notify(_('Phone unreachable'), str(error), 'danger')
        registered = any(
            isinstance(line, dict) and line.get('acct') for line in (lines if isinstance(lines, list) else [])
        )
        self.state = 'online' if registered else 'unregistered'
        message = _('The phone answers and is %(status)s.', status=status)
        if not registered:
            message += ' ' + _('No SIP account is registered yet, so it cannot place calls. '
                               'Register Account 1 to your PBX in the phone web UI.')
        self.message_post(body=_('Connection test: %s', message))
        return self._notify(_('Phone reachable'), message, 'success' if registered else 'warning')

    def action_regenerate_token(self):
        # VoIP users can read desk phones; only an administrator may replace the token.
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise AccessError(_('Only a VoIP administrator can replace the desk phone token.'))
        for phone in self:
            phone.sudo().token = secrets.token_urlsafe(24)
            phone.message_post(body=_('The event token was replaced. Paste the new Action '
                                      'URLs into the phone, the old ones no longer work.'))
        return self._notify(_('New token'), _('Paste the new Action URLs into the phone.'), 'warning')

    def action_view_calls(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_voip.action_dotbd_voip_call')
        action['domain'] = [('desk_phone_id', '=', self.id)]
        action['context'] = {'create': False}
        return action

    def _notify(self, title, message, kind):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': title, 'message': message, 'type': kind, 'sticky': kind == 'danger',
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    # ------------------------------------------------------------------
    # Events sent by the phone (see controllers/main.py)
    # ------------------------------------------------------------------

    def _check_event_source(self, mac, remote_addr):
        """Return an error string when the event must be refused."""
        self.ensure_one()
        if self.allowed_ips:
            allowed = {ip.strip() for ip in self.allowed_ips.split(',') if ip.strip()}
            if remote_addr not in allowed:
                return 'ip'
        mac = (mac or '').replace(':', '').lower()
        known = (self.mac or '').replace(':', '').lower()
        if known and mac and mac != known:
            return 'mac'
        return None

    def _handle_event(self, event, params):
        self.ensure_one()
        values = {'last_event': GS_EVENTS.get(event, event), 'last_event_date': fields.Datetime.now()}
        mac = (params.get('mac') or '').replace(':', '').lower()
        if mac and not self.mac:
            values['mac'] = mac
        if event in ('registered', 'setup_completed'):
            values['state'] = 'online'
        elif event in ('unregistered', 'register_failed'):
            values['state'] = 'unregistered'
        elif self.state != 'online':
            values['state'] = 'online'
        self.write(values)
        if event in ('incoming', 'outgoing', 'answered', 'established', 'terminated',
                     'missed', 'rejected', 'forwarded'):
            self.env['dotbd.voip.call']._handle_desk_event(self, event, params)
