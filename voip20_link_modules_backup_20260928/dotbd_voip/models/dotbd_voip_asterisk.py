# -*- coding: utf-8 -*-
"""Asterisk bridge managed from Odoo.

Odoo holds the carrier (SIP trunk) settings and every user's extension, and
Asterisk reads its configuration from Odoo: pjsip.conf and extensions.conf
include a small fetch script with ``#exec`` (see pbx/asterisk/managed). The
"Apply to Asterisk" button asks Asterisk to reload over its manager
interface (AMI), which re-runs the fetch.
"""
import logging
import re
import secrets
import socket

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

AMI_TIMEOUT = 5
CODECS = {'alaw', 'ulaw', 'g729', 'g722', 'opus', 'gsm', 'ilbc', 'g726', 'speex', 'slin'}
# Values that end up inside Asterisk configuration: identifiers are kept to
# a safe character set, and nothing may contain a line break (a line break
# would let a value add its own configuration lines).
SIP_TOKEN_RE = re.compile(r'^[A-Za-z0-9_.+\-*#@]+$')
HOST_RE = re.compile(r'^[A-Za-z0-9.\-:\[\]]+$')


def _conf_value(value):
    """Escape a free value for an Asterisk .conf file (';' starts a comment)."""
    return (value or '').replace('\\', '\\\\').replace(';', r'\;')


class AsteriskManager:
    """Minimal AMI client: login, one action, logoff."""

    def __init__(self, host, port, username, secret):
        self.host, self.port, self.username, self.secret = host, port, username, secret

    def _read_message(self, sock_file):
        message = {}
        for raw in sock_file:
            line = raw.decode(errors='replace').rstrip('\r\n')
            if not line:
                if message:
                    return message
                continue
            key, _sep, value = line.partition(':')
            message.setdefault(key.strip(), value.strip())
        return message

    def _read_reply(self, sock_file, action_id):
        """Next message answering ``action_id`` (skips unrelated events)."""
        while True:
            message = self._read_message(sock_file)
            if not message:
                raise UserError(_('Asterisk closed the manager connection.'))
            if 'Response' in message and message.get('ActionID') == action_id:
                return message

    def run(self, action, **headers):
        """Send ``action`` and return (response, events) where events are the
        messages Asterisk sends back before the list completes."""
        with socket.create_connection((self.host, self.port), timeout=AMI_TIMEOUT) as sock:
            sock_file = sock.makefile('rb')
            sock_file.readline()  # "Asterisk Call Manager/x.y"

            def send(name, **values):
                lines = [f'Action: {name}'] + [f'{k}: {v}' for k, v in values.items()]
                sock.sendall(('\r\n'.join(lines) + '\r\n\r\n').encode())

            # Events: off keeps unsolicited events (FullyBooted, ...) out;
            # replies are still matched by ActionID in case one slips in.
            send('Login', Username=self.username, Secret=self.secret, Events='off', ActionID='login')
            login = self._read_reply(sock_file, 'login')
            if login.get('Response') != 'Success':
                raise UserError(_('Asterisk refused the manager login: %s', login.get('Message', '')))
            send(action, ActionID='odoo', **headers)
            response = self._read_reply(sock_file, 'odoo')
            events = []
            if response.get('EventList') == 'start':
                while True:
                    event = self._read_message(sock_file)
                    if not event or (event.get('EventList') == 'Complete' and event.get('ActionID') == 'odoo'):
                        break
                    if event.get('ActionID') == 'odoo':
                        events.append(event)
            send('Logoff')
            return response, events


class DotbdVoipProvider(models.Model):
    _inherit = 'dotbd.voip.provider'

    pbx_managed = fields.Boolean(
        string='Odoo Configures the PBX',
        help='Odoo holds the carrier line and the extensions, and the Asterisk '
             'bridge reads its configuration from Odoo. Leave off for a PBX that '
             'is configured on its own (FreePBX, UCM, a hosted PBX).')
    # Carrier line (SIP trunk)
    trunk_host = fields.Char(string='SIP Server', help='Carrier SIP server, e.g. 202.40.176.2.')
    trunk_port = fields.Integer(string='SIP Port', default=5060)
    trunk_domain = fields.Char(
        string='Carrier SIP Domain',
        help='Domain the carrier uses in SIP addresses, e.g. sip.ranksitt.net. '
             'Leave empty to use the SIP server.')
    trunk_username = fields.Char(string='SIP Username', help='Usually the phone number, e.g. 09617171533.')
    trunk_auth_username = fields.Char(string='Auth ID', help='Leave empty when it is the SIP username.')
    trunk_password = fields.Char(
        string='SIP Password', copy=False, groups='dotbd_voip.group_voip_manager')
    trunk_register = fields.Boolean(
        string='Register', default=True,
        help='Register to the carrier so incoming calls reach Asterisk. Turn off '
             'for carriers that send calls to a fixed IP address.')
    trunk_caller_id = fields.Char(
        string='Outgoing Caller ID', help='Number shown to the people you call. '
                                          'Leave empty to use the SIP username.')
    trunk_codecs = fields.Char(
        string='Codecs', default='alaw,ulaw,g729',
        help='Comma-separated, in order of preference. Ask the carrier which ones it supports.')
    trunk_plus_handling = fields.Selection(
        [('national', 'Local format: +8801… becomes 01…'),
         ('00', 'Replace + with 00'), ('keep', 'Keep +')],
        string='Numbers with +', default='national', required=True,
        help='How Asterisk sends a number that starts with + to the carrier. '
             '"Local format" removes the country code of the country below.')
    trunk_country_id = fields.Many2one(
        'res.country', string='Country',
        default=lambda self: self.env.company.country_id,
        help='Your own country, for the "Local format" option.')
    inbound_user_ids = fields.Many2many(
        'res.users', 'dotbd_voip_provider_inbound_user_rel', 'provider_id', 'user_id',
        string='Incoming Calls Ring',
        help='Users whose softphones ring for calls to the carrier number. '
             'Leave empty to ring every user of this provider.')
    # How Asterisk and Odoo reach each other
    # Created when a provider becomes managed (no default: filling the new
    # column on upgrade would give every existing provider the same token).
    config_token = fields.Char(copy=False, readonly=True, groups='dotbd_voip.group_voip_manager')
    config_allowed_ips = fields.Char(
        string='Asterisk Address', default='127.0.0.1',
        help='Comma-separated IPs Asterisk fetches its configuration from. '
             '127.0.0.1 when Asterisk runs on the Odoo server.')
    config_url = fields.Char(
        compute='_compute_config_url', groups='dotbd_voip.group_voip_manager',
        string='Configuration Link')
    ami_host = fields.Char(string='Manager Host', default='127.0.0.1')
    ami_port = fields.Integer(string='Manager Port', default=5038)
    ami_username = fields.Char(string='Manager User', default='odoo')
    ami_password = fields.Char(string='Manager Password', copy=False,
                               groups='dotbd_voip.group_voip_manager')
    trunk_status = fields.Char(string='Carrier Line', readonly=True, copy=False)
    trunk_status_date = fields.Datetime(string='Checked On', readonly=True, copy=False)

    _config_token_unique = models.Constraint('UNIQUE(config_token)', 'The configuration token must be unique.')

    @api.model_create_multi
    def create(self, vals_list):
        providers = super().create(vals_list)
        providers._ensure_config_token()
        return providers

    def write(self, vals):
        result = super().write(vals)
        if vals.get('pbx_managed'):
            self._ensure_config_token()
        return result

    def _ensure_config_token(self):
        for provider in self.sudo().filtered(lambda p: p.pbx_managed and not p.config_token):
            provider.config_token = secrets.token_urlsafe(24)

    def _compute_config_url(self):
        base = self.env['ir.config_parameter'].sudo().get_str('web.base.url')
        for provider in self:
            token = provider.sudo().config_token
            provider.config_url = token and f'{base}/dotbd_voip/asterisk/{token}/pjsip?db={self.env.cr.dbname}'

    @api.constrains('trunk_host', 'trunk_domain', 'trunk_username', 'trunk_auth_username',
                    'trunk_caller_id', 'trunk_codecs', 'trunk_password', 'ami_host', 'ami_username',
                    'ami_password')
    def _check_trunk_values(self):
        for provider in self:
            for name in ('trunk_host', 'trunk_domain', 'ami_host'):
                value = provider[name]
                if value and not HOST_RE.match(value.strip()):
                    raise ValidationError(_('"%(field)s" must be a host name or IP address.',
                                            field=provider._fields[name].string))
            for name in ('trunk_username', 'trunk_auth_username', 'trunk_caller_id', 'ami_username'):
                value = provider[name]
                if value and not SIP_TOKEN_RE.match(value.strip()):
                    raise ValidationError(_('"%(field)s" may only contain letters, digits and . _ - + * # @',
                                            field=provider._fields[name].string))
            for name in ('trunk_password', 'ami_password'):
                value = provider.sudo()[name]
                if value and ('\n' in value or '\r' in value):
                    raise ValidationError(_('Passwords cannot contain line breaks.'))
            if provider.trunk_codecs:
                unknown = set(provider._codec_list()) - CODECS
                if unknown:
                    raise ValidationError(_('Unknown codec(s): %(codecs)s. Known: %(known)s.',
                                            codecs=', '.join(sorted(unknown)),
                                            known=', '.join(sorted(CODECS))))

    def _codec_list(self):
        return [c.strip().lower() for c in (self.trunk_codecs or '').split(',') if c.strip()]

    # ------------------------------------------------------------------
    # Configuration Asterisk reads (controllers/main.py serves it)
    # ------------------------------------------------------------------

    def _asterisk_users(self):
        """Users with an extension on this provider, as (user, extension, secret)."""
        self.ensure_one()
        result = []
        for user in self.sudo().user_ids.filtered(lambda u: u.active and u.dotbd_voip_username):
            extension = user.dotbd_voip_username.strip()
            secret = user.dotbd_voip_secret
            if SIP_TOKEN_RE.match(extension) and secret:
                result.append((user, extension, secret))
        return result

    def _asterisk_pjsip_conf(self):
        self.ensure_one()
        provider = self.sudo()
        lines = [f'; Generated by Odoo from provider "{_conf_value(provider.name)}". '
                 'Edit it in Odoo, not here.', '']
        if provider.trunk_host and provider.trunk_username:
            host = provider.trunk_host.strip()
            port = provider.trunk_port or 5060
            server = f'{host}:{port}' if port != 5060 else host
            domain = (provider.trunk_domain or host).strip()
            user = provider.trunk_username.strip()
            codecs = ','.join(provider._codec_list()) or 'alaw,ulaw'
            if provider.trunk_register and provider.trunk_password:
                lines += [
                    '[carrier]', 'type = registration', 'transport = transport-udp',
                    'outbound_auth = carrier-auth', f'server_uri = sip:{domain}',
                    f'client_uri = sip:{user}@{domain}', f'contact_user = {user}',
                    f'outbound_proxy = sip:{server}\\;lr', 'retry_interval = 60',
                    'forbidden_retry_interval = 600', 'max_retries = 10', 'expiration = 300', '',
                ]
            if provider.trunk_password:
                lines += [
                    '[carrier-auth]', 'type = auth', 'auth_type = userpass',
                    f'username = {(provider.trunk_auth_username or user).strip()}',
                    f'password = {_conf_value(provider.trunk_password)}', '',
                ]
            lines += [
                '[carrier]', 'type = aor', f'contact = sip:{server}', 'qualify_frequency = 30', '',
                '[carrier]', 'type = endpoint', 'transport = transport-udp',
                'context = from-carrier', 'disallow = all', f'allow = {codecs}',
                'aors = carrier', f'from_user = {user}', f'from_domain = {domain}',
                'direct_media = no', 'rtp_symmetric = yes', 'force_rport = yes',
                'rewrite_contact = yes',
            ]
            if provider.trunk_password:
                lines.append('outbound_auth = carrier-auth')
            lines += ['', '[carrier]', 'type = identify', 'endpoint = carrier', f'match = {host}', '']
        for user, extension, secret in provider._asterisk_users():
            caller = _conf_value(user.name).replace('"', "'")
            lines += [
                f'[{extension}]', 'type = endpoint', 'transport = transport-ws',
                'context = from-odoo', 'disallow = all', 'allow = opus,alaw,ulaw',
                'webrtc = yes', 'dtls_auto_generate_cert = yes', 'dtmf_mode = rfc4733',
                'allow_transfer = yes', f'auth = {extension}', f'aors = {extension}',
                f'callerid = "{caller}" <{extension}>', '',
                f'[{extension}]', 'type = auth', 'auth_type = userpass',
                f'username = {extension}', f'password = {_conf_value(secret)}', '',
                f'[{extension}]', 'type = aor', 'max_contacts = 5', 'remove_existing = yes', '',
            ]
        return '\n'.join(lines) + '\n'

    def _asterisk_extensions_conf(self):
        self.ensure_one()
        provider = self.sudo()
        users = provider._asterisk_users()
        lines = [f'; Generated by Odoo from provider "{_conf_value(provider.name)}". '
                 'Edit it in Odoo, not here.', '', '[from-odoo]',
                 '; 600: echo test, you should hear yourself.',
                 'exten => 600,1,Answer()', ' same => n,Echo()', ' same => n,Hangup()']
        for _user, extension, _secret in users:
            lines += [f'exten => {extension},1,Dial(PJSIP/{extension},30)', ' same => n,Hangup()']
        if provider.trunk_host and provider.trunk_username:
            code = provider.trunk_country_id.phone_code
            if provider.trunk_plus_handling == 'national' and code:
                lines += [f'exten => _+{code}X.,1,Goto(0${{EXTEN:{len(str(code)) + 1}}},1)',
                          f'exten => _00{code}X.,1,Goto(0${{EXTEN:{len(str(code)) + 2}}},1)',
                          'exten => _+X.,1,Goto(00${EXTEN:1},1)']
            elif provider.trunk_plus_handling == '00':
                lines.append('exten => _+X.,1,Goto(00${EXTEN:1},1)')
            caller_id = (provider.trunk_caller_id or provider.trunk_username).strip()
            lines += ['exten => _X.,1,Set(CALLERID(num)=' + caller_id + ')',
                      ' same => n,Dial(PJSIP/${EXTEN}@carrier,60)', ' same => n,Hangup()']
            if provider.trunk_plus_handling == 'keep':
                lines += ['exten => _+X.,1,Set(CALLERID(num)=' + caller_id + ')',
                          ' same => n,Dial(PJSIP/${EXTEN}@carrier,60)', ' same => n,Hangup()']
        ring = provider.inbound_user_ids and [
            ext for user, ext, _secret in users if user in provider.inbound_user_ids
        ] or [ext for _user, ext, _secret in users]
        target = '&'.join(f'PJSIP/{ext}' for ext in ring)
        lines += ['', '[from-carrier]']
        if target:
            lines += [f'exten => _[0-9+*#]!,1,Dial({target},45)', ' same => n,Hangup()',
                      f'exten => s,1,Dial({target},45)', ' same => n,Hangup()']
        else:
            lines += ['exten => _[0-9+*#]!,1,Hangup(21)', 'exten => s,1,Hangup(21)']
        return '\n'.join(lines) + '\n'

    def _check_config_source(self, remote_addr):
        self.ensure_one()
        allowed = {ip.strip() for ip in (self.config_allowed_ips or '').split(',') if ip.strip()}
        return not allowed or remote_addr in allowed

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def _ami(self):
        self.ensure_one()
        provider = self.sudo()
        if not (provider.ami_host and provider.ami_username and provider.ami_password):
            raise UserError(_('Fill in the Asterisk manager host, user and password first.'))
        return AsteriskManager(provider.ami_host.strip(), provider.ami_port or 5038,
                               provider.ami_username.strip(), provider.ami_password)

    def _ami_run(self, action, **headers):
        try:
            return self._ami().run(action, **headers)
        except OSError as error:
            raise UserError(_('Odoo could not reach Asterisk at %(host)s:%(port)s: %(error)s',
                              host=self.ami_host, port=self.ami_port, error=error)) from error

    def _ensure_user_secrets(self):
        """Give an extension password to users who have an extension but no
        password yet, so every extension can register."""
        for user in self.sudo().user_ids.filtered(lambda u: u.dotbd_voip_username and not u.dotbd_voip_secret):
            user.dotbd_voip_secret = secrets.token_urlsafe(18)

    def _notify(self, title, message, kind):
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': title, 'message': message, 'type': kind, 'sticky': kind == 'danger',
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def action_apply_asterisk(self):
        self.ensure_one()
        self._ensure_user_secrets()
        response, _events = self._ami_run('Reload')
        if response.get('Response') != 'Success':
            raise UserError(_('Asterisk did not reload: %s', response.get('Message', '')))
        return self._notify(
            _('Sent to Asterisk'),
            _('Asterisk reloaded with the settings from Odoo. Press "Check Status" in a few '
              'seconds to see whether the carrier line is registered.'), 'success')

    def action_check_asterisk(self):
        self.ensure_one()
        _response, events = self._ami_run('PJSIPShowRegistrationsOutbound')
        carrier = [e for e in events if e.get('Event') == 'OutboundRegistrationDetail']
        if not carrier:
            status = _('Not registering (no password, or Register is off)')
        else:
            status = ', '.join(sorted({e.get('Status', '?') for e in carrier}))
        self.write({'trunk_status': status, 'trunk_status_date': fields.Datetime.now()})
        kind = 'success' if status == 'Registered' else 'warning'
        return self._notify(_('Carrier line'), status, kind)

    def action_regenerate_config_token(self):
        for provider in self:
            provider.sudo().config_token = secrets.token_urlsafe(24)
        return self._notify(_('New configuration link'),
                            _('Put the new link in the Asterisk fetch script, the old one no longer works.'),
                            'warning')
