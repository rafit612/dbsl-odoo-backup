# -*- coding: utf-8 -*-
"""Asterisk bridge managed from Odoo.

Odoo holds the carrier (SIP trunk) settings and every user's extension, and
Asterisk reads its configuration from Odoo: pjsip.conf and extensions.conf
include a small fetch script with ``#exec`` (see pbx/asterisk/managed). The
"Apply to Asterisk" button asks Asterisk to reload over its manager
interface (AMI), which re-runs the fetch.
"""
import ipaddress
import logging
import json
import re
import secrets
import socket
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from odoo import SUPERUSER_ID, api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from .utils import digits_only, external_transfer_numbers, normalize_external_transfer_number, number_tail

_logger = logging.getLogger(__name__)

AMI_TIMEOUT = 30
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

    @api.model
    def _schedule_external_transfer_refresh(self, company_ids):
        """Regenerate routing only after the admin's configuration transaction commits."""
        company_ids = {int(company_id) for company_id in company_ids if company_id}
        providers = self.sudo().search([('company_id', 'in', list(company_ids)), ('active', '=', True)])
        provider_ids = providers.ids
        if not provider_ids:
            return
        registry = self.env.registry

        def refresh_after_commit():
            try:
                with registry.cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    for provider in env['dotbd.voip.provider'].browse(provider_ids).exists():
                        if provider.middleware_tenant_slug:
                            provider.action_sync_middleware()
                        elif provider.pbx_managed:
                            provider.action_apply_asterisk()
                    cr.commit()
            except Exception:
                _logger.exception('Could not refresh external call-transfer routes for provider IDs %s', provider_ids)

        self.env.cr.postcommit.add(refresh_after_commit)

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
        string='Codecs', default='alaw,ulaw',
        help='Comma-separated, in order of preference. Ask the carrier which ones it supports. '
             'Add g729 only if a G.729 codec is installed on the PBX: Asterisk does not include '
             'one, and a call that negotiates it has no AI voice (the caller hears only music).')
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
    office_hours_enabled = fields.Boolean(
        string='Use Office Hours for Inbound Calls', default=True,
        help='Inbound callers are routed to agents only during the configured working hours. '
             'Outside those hours, the closed-hours greeting and callback flow are used.')
    office_open_time = fields.Char(string='Office Opens', default='09:00')
    office_close_time = fields.Char(string='Office Closes', default='17:00')
    office_days = fields.Selection([
        ('mon-fri', 'Monday–Friday'), ('mon-sat', 'Monday–Saturday'),
        ('sun-thu', 'Sunday–Thursday'), ('all', 'Every day'),
    ], string='Office Days', default='mon-fri', required=True)
    office_mon = fields.Boolean(string='Monday', default=True)
    office_tue = fields.Boolean(string='Tuesday', default=True)
    office_wed = fields.Boolean(string='Wednesday', default=True)
    office_thu = fields.Boolean(string='Thursday', default=True)
    office_fri = fields.Boolean(string='Friday', default=False)
    office_sat = fields.Boolean(string='Saturday', default=True)
    office_sun = fields.Boolean(string='Sunday', default=True)
    office_mon_open = fields.Char(default='10:30', string='Monday Opens')
    office_mon_close = fields.Char(default='18:00', string='Monday Closes')
    office_tue_open = fields.Char(default='10:30', string='Tuesday Opens')
    office_tue_close = fields.Char(default='18:00', string='Tuesday Closes')
    office_wed_open = fields.Char(default='10:30', string='Wednesday Opens')
    office_wed_close = fields.Char(default='18:00', string='Wednesday Closes')
    office_thu_open = fields.Char(default='10:30', string='Thursday Opens')
    office_thu_close = fields.Char(default='18:00', string='Thursday Closes')
    office_fri_open = fields.Char(default='10:30', string='Friday Opens')
    office_fri_close = fields.Char(default='18:00', string='Friday Closes')
    office_sat_open = fields.Char(default='10:30', string='Saturday Opens')
    office_sat_close = fields.Char(default='18:00', string='Saturday Closes')
    office_sun_open = fields.Char(default='10:30', string='Sunday Opens')
    office_sun_close = fields.Char(default='18:00', string='Sunday Closes')
    office_timezone = fields.Char(string='Office Time Zone', default='Asia/Dhaka')
    inbound_wait_music_class = fields.Char(string='Asterisk Music-on-Hold Class', default='default')
    inbound_wait_timeout = fields.Integer(string='Busy/Closed Call Wait (seconds)', default=120)
    inbound_callback_on_timeout = fields.Boolean(
        string='Create Callback Request after Timeout', default=True,
        help='Create an Odoo callback task when the caller has waited for the configured time.')
    # How Asterisk and Odoo reach each other
    # Created when a provider becomes managed (no default: filling the new
    # column on upgrade would give every existing provider the same token).
    config_token = fields.Char(copy=False, readonly=True, groups='dotbd_voip.group_voip_manager')
    config_allowed_ips = fields.Char(
        string='Asterisk Address', default='127.0.0.1',
        help='Comma-separated IPs Asterisk fetches its configuration from. '
             '127.0.0.1 when Asterisk runs on the Odoo server. Left empty, only this '
             'server itself is accepted.')
    config_url = fields.Char(
        compute='_compute_config_url', groups='dotbd_voip.group_voip_manager',
        string='Configuration Link')
    ami_host = fields.Char(string='Manager Host', default='127.0.0.1')
    ami_port = fields.Integer(string='Manager Port', default=5038)
    ami_username = fields.Char(string='Manager User', default='odoo')
    ami_password = fields.Char(string='Manager Password', copy=False,
                               groups='dotbd_voip.group_voip_manager')
    middleware_url = fields.Char(
        string='Middleware URL', groups='dotbd_voip.group_voip_manager',
        help='The HTTPS address of the Dot BD VoIP Middleware portal. Localhost HTTP is allowed for local testing.')
    middleware_pair_token = fields.Char(
        string='Middleware Pairing Token', copy=False, groups='dotbd_voip.group_voip_manager',
        help='One-time token generated in the Middleware portal. It is cleared after a successful connection.')
    middleware_sync_minutes = fields.Integer(
        string='Middleware Sync Interval (minutes)', default=5,
        groups='dotbd_voip.group_voip_manager',
        help='How often the middleware refreshes this company’s PBX configuration and audio. Use 1–1440 minutes.')
    middleware_tenant_slug = fields.Char(
        string='Middleware Tenant', readonly=True, copy=False,
        groups='dotbd_voip.group_voip_manager')
    middleware_sync_token = fields.Char(
        string='Middleware Sync Credential', readonly=True, copy=False,
        groups='dotbd_voip.group_voip_manager')
    middleware_sync_status = fields.Selection(
        [('pending', 'Pending'), ('ok', 'Synced'), ('error', 'Error')],
        string='Last Middleware Sync', default='pending', readonly=True, copy=False,
        groups='dotbd_voip.group_voip_manager')
    middleware_synced_at = fields.Datetime(
        string='Last Synced At', readonly=True, copy=False,
        groups='dotbd_voip.group_voip_manager')
    middleware_sync_error = fields.Char(
        string='Last Sync Error', readonly=True, copy=False,
        groups='dotbd_voip.group_voip_manager')

    @api.constrains('middleware_sync_minutes')
    def _check_middleware_sync_minutes(self):
        if any(not 1 <= provider.middleware_sync_minutes <= 1440 for provider in self):
            raise ValidationError(_('Middleware sync interval must be between 1 and 1440 minutes.'))
    trunk_status = fields.Char(string='Carrier Line', readonly=True, copy=False)
    trunk_status_date = fields.Datetime(string='Checked On', readonly=True, copy=False)

    _sql_constraints = [
        ('config_token_unique', 'UNIQUE(config_token)', 'The configuration token must be unique.'),
    ]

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
        base = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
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

    @api.constrains('office_open_time', 'office_close_time', 'office_timezone',
                    'inbound_wait_music_class', 'inbound_wait_timeout')
    def _check_inbound_call_flow(self):
        time_pattern = re.compile(r'^(?:[01]\d|2[0-3]):[0-5]\d$')
        for provider in self:
            if not time_pattern.fullmatch(provider.office_open_time or '') or not time_pattern.fullmatch(provider.office_close_time or ''):
                raise ValidationError(_('Office opening and closing times must use HH:MM (00:00–23:59).'))
            for day in ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'):
                opening = getattr(provider, f'office_{day}_open')
                closing = getattr(provider, f'office_{day}_close')
                if not time_pattern.fullmatch(opening or '') or not time_pattern.fullmatch(closing or ''):
                    raise ValidationError(_('Each weekday opening and closing time must use HH:MM (00:00–23:59).'))
                if opening == closing:
                    raise ValidationError(_('A weekday opening and closing time cannot be identical.'))
            try:
                ZoneInfo(provider.office_timezone or '')
            except (ZoneInfoNotFoundError, ValueError):
                raise ValidationError(_('Enter an IANA time zone such as Asia/Dhaka.'))
            if not re.fullmatch(r'[A-Za-z0-9_-]+', provider.inbound_wait_music_class or ''):
                raise ValidationError(_('The music class may contain only letters, digits, underscore and hyphen.'))
            if provider.inbound_wait_timeout < 1 or provider.inbound_wait_timeout > 600:
                raise ValidationError(_('Busy/closed call wait must be between 1 and 600 seconds.'))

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

    def _pick_inbound_agent(self):
        """Return one currently available support agent for dynamic call routing."""
        self.ensure_one()
        return next(iter(self._pick_inbound_agents()), False)

    def _pick_inbound_agents(self, option_id=False, offset=0, department=None):
        """Return one available configured agent for a selected IVR topic or department."""
        self.ensure_one()
        company = (self.company_id or self.env.company).sudo()
        if department and department.company_id == company and department.active:
            # The caller asked the AI for this department by name.
            candidates = department.member_ids
        elif option_id:
            try:
                option_id = int(option_id)
            except (TypeError, ValueError):
                return []
            option = self.env['dotbd.voip.ivr.option'].sudo().search([
                ('id', '=', option_id), ('menu_id.company_id', '=', company.id),
                ('menu_id.menu_type', '=', 'topic'), ('menu_id.active', '=', True),
            ], limit=1)
            if not option:
                return []
            candidates = option.agent_ids | option.department_id.member_ids
        else:
            candidates = self.inbound_user_ids or self.user_ids
            department = company.dotbd_voip_call_request_department_id
            if department:
                candidates &= department.member_ids
        candidates &= self.user_ids
        if self.inbound_user_ids:
            candidates &= self.inbound_user_ids
        candidates = candidates.filtered(lambda user: user.active
                                         and user.dotbd_voip_provider_id == self
                                         and user.dotbd_voip_username
                                         and user.im_status == 'online'
                                         and not user._dotbd_voip_dnd_active())
        if candidates:
            busy_user_ids = self.env['dotbd.voip.call'].sudo().search([
                ('user_id', 'in', candidates.ids),
                ('state', 'in', ('calling', 'ringing', 'ongoing')),
            ]).mapped('user_id').ids
            candidates = candidates.filtered(lambda user: user.id not in busy_user_ids)
        try:
            response, events = self._ami_run('PJSIPShowContacts')
            if response.get('Response') == 'Success':
                contacts = [event for event in events if event.get('Event') == 'ContactList']
                if contacts:
                    registered = {
                        (event.get('ObjectName') or '').split(';', 1)[0]
                        for event in contacts
                        if event.get('ObjectName')
                        and event.get('Status', '').lower() not in ('unavailable', 'removed')
                    }
                    candidates = candidates.filtered(
                        lambda user: (user.dotbd_voip_username or '').strip() in registered)
        except (OSError, UserError) as error:
            _logger.info('Could not confirm live phone registrations for %s: %s', self.name, error)
        extensions = []
        # One phone should ring per call. Prefer staff who explicitly logged in
        # to the support queue, then use a stable user order as a tie-breaker.
        ordered_candidates = candidates.sorted(lambda user: (-int(user.dotbd_voip_in_queue), user.id))
        try:
            offset = max(0, int(offset or 0))
        except (TypeError, ValueError):
            offset = 0
        if ordered_candidates:
            offset %= len(ordered_candidates)
            ordered_candidates = ordered_candidates[offset:] + ordered_candidates[:offset]
        for user in ordered_candidates:
            extension = (user.dotbd_voip_username or '').strip()
            if SIP_TOKEN_RE.fullmatch(extension):
                extensions.append(extension)
                break
        return extensions

    def _asterisk_pjsip_conf(self):
        self.ensure_one()
        provider = self.sudo()
        lines = [f'; Generated by Odoo from provider "{_conf_value(provider.name)}". '
                 'Edit it in Odoo, not here.',
                 f'; DOTBD-SYNC-MINUTES|{provider.middleware_sync_minutes or 5}', '']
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
                'context = from-carrier', 'message_context = dotbd-sms-in',
                'disallow = all', f'allow = {codecs}',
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
                'direct_media = no', 'rtp_symmetric = yes', 'force_rport = yes',
                'rewrite_contact = yes', 'allow_transfer = yes',
                f'auth = {extension}', f'aors = {extension}',
                f'callerid = "{caller}" <{extension}>', '',
                f'[{extension}]', 'type = auth', 'auth_type = userpass',
                f'username = {extension}', f'password = {_conf_value(secret)}', '',
                f'[{extension}]', 'type = aor', 'max_contacts = 5', 'remove_existing = yes', '',
            ]
        return '\n'.join(lines) + '\n'

    def _asterisk_audio_prompts(self):
        self.ensure_one()
        company = self.company_id or self.env.company
        return self.env['dotbd.voip.audio.prompt'].sudo().search([
            ('company_id', '=', company.id), ('active', '=', True),
        ], order='sequence, id').filtered('audio_binary')

    def _asterisk_extensions_conf(self):
        self.ensure_one()
        provider = self.sudo()
        users = provider._asterisk_users()
        company = provider.company_id or self.env.company
        staff_external_numbers = external_transfer_numbers(company.dotbd_voip_external_transfer_numbers)
        departments = self.env['dotbd.voip.department'].sudo().search([
            ('company_id', '=', company.id), ('active', '=', True)])
        for department in departments:
            for raw_number in ([department.external_transfer_number]
                               + external_transfer_numbers(department.external_transfer_numbers)):
                number = normalize_external_transfer_number(raw_number)
                if number and number not in staff_external_numbers:
                    staff_external_numbers.append(number)
        support_users = self.env['res.users'].sudo().search([
            ('company_ids', 'in', company.id), ('active', '=', True),
            ('dotbd_voip_support_external_number', '!=', False),
        ])
        for support_user in support_users:
            number = normalize_external_transfer_number(support_user.dotbd_voip_support_external_number)
            if number and number not in staff_external_numbers:
                staff_external_numbers.append(number)
        external_transfer_configured = bool(staff_external_numbers)
        audio_prompts = provider._asterisk_audio_prompts()
        ai_agent_active = provider._ai_agent_active()
        ai_first_active = ai_agent_active and provider.ai_agent_mode == 'first'
        live_ai_greeting = bool(ai_first_active and company.dotbd_voip_ai_greeting_enabled)
        if live_ai_greeting:
            # In AI-first mode the assistant itself should greet the caller. Do not
            # fetch/cache the saved AI WAV as well; that made a live call sound like
            # a prerecorded greeting before the assistant ever joined.
            audio_prompts = audio_prompts.filtered(
                lambda prompt: prompt.audio_slot not in
                ('ai_greeting', 'general', 'morning', 'afternoon', 'evening'))
        audio_by_slot = {}
        for audio in audio_prompts:
            audio_by_slot.setdefault(audio.audio_slot, audio)
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url').rstrip('/')
        pbx_recording_enabled = bool(
            company.dotbd_voip_enable_recording and provider.recording_policy == 'always')
        recording_url = (f'{base_url}/dotbd_voip/asterisk/{provider.config_token}/recording'
                         if pbx_recording_enabled else '')
        recording_directory = '/var/spool/asterisk/monitor'

        def recording_lines(direction, extension_expr, phone_expr='${CALLERID(num)}', outbound_job_id=False):
            if not pbx_recording_enabled:
                return []
            filename = f'{recording_directory}/dotbd-${{DOTBD_RECORD_UID}}.wav'
            job_parameter = f'&job_id={outbound_job_id}' if outbound_job_id else ''
            upload_command = (
                'curl --silent --show-error --fail --max-time 20 '
                f'-F "recording=@{filename}" '
                f'"{recording_url}?uniqueid=${{DOTBD_RECORD_UID}}'
                f'&phone=${{DOTBD_RECORD_PHONE}}&extension=${{DOTBD_RECORD_EXTENSION}}'
                f'&direction={direction}&started=${{DOTBD_RECORD_STARTED}}{job_parameter}"')
            return [
                ' same => n,Set(DOTBD_RECORD_UID=${FILTER(0-9.,${UNIQUEID})})',
                f' same => n,Set(DOTBD_RECORD_PHONE=${{FILTER(0-9,{phone_expr})}})',
                f' same => n,Set(DOTBD_RECORD_EXTENSION=${{FILTER(0-9,{extension_expr})}})',
                ' same => n,Set(DOTBD_RECORD_STARTED=${EPOCH})',
                # Do not use MixMonitor's `b` option: it stops recording while
                # the caller is handled by the AI AudioSocket without a bridge.
                f' same => n,MixMonitor({filename},,{upload_command})',
            ]

        callback_url = f'{base_url}/dotbd_voip/asterisk/{provider.config_token}/callback'
        audio_markers = [
            f'; DOTBD-AUDIO|{audio.id}|{audio.audio_slot}|{base_url}/dotbd_voip/asterisk/{provider.config_token}/audio/{audio.id}?db={self.env.cr.dbname}'
            for audio in audio_prompts
        ]
        contact_directory_url = (
            f'{base_url}/dotbd_voip/asterisk/{provider.config_token}/contacts?db={self.env.cr.dbname}')
        contact_marker = f'; DOTBD-CONTACTS|{contact_directory_url}'
        ivr_menus = self.env['dotbd.voip.ivr.menu'].sudo().search([
            ('company_id', '=', company.id), ('active', '=', True), ('prompt_binary', '!=', False),
        ], order='sequence, id')
        ivr_language_menu = ivr_menus.filtered(lambda menu: menu.menu_type == 'language')[:1]
        ivr_topic_menus = {
            menu.language: menu for menu in ivr_menus
            if menu.menu_type == 'topic' and menu.language and menu.option_ids
        }
        ivr_language_options = (ivr_language_menu.option_ids.filtered(
            lambda option: option.target_language_id.active).sorted('digit') if ivr_language_menu
            else self.env['dotbd.voip.ivr.option'])
        ivr_human_options = ivr_language_options.filtered(
            lambda option: option.target_language_id.support_level == 'human_only'
            and (option.department_id or option.agent_ids))
        ivr_ai_first = ai_first_active
        ivr_enabled = bool(
            company.dotbd_voip_enable_support_routing and company.dotbd_voip_enable_ivr
            and not ivr_ai_first and ivr_language_menu and ivr_language_options
            and all(
                option.target_language_id.active and (
                    (option.id in ivr_human_options.ids)
                    or ivr_ai_first or (option.target_language in ivr_topic_menus))
                for option in ivr_language_options))
        ivr_prompt_ids = {menu.id: 900000000 + menu.id for menu in ivr_menus}
        ivr_audio_markers = [
            f'; DOTBD-AUDIO|{ivr_prompt_ids[menu.id]}|ivr|{base_url}/dotbd_voip/asterisk/'
            f'{provider.config_token}/ivr-audio/{menu.id}?db={self.env.cr.dbname}'
            for menu in ivr_menus
        ]
        outbound_jobs = self.env['dotbd.voip.outbound.call'].sudo().search([
            ('company_id', '=', company.id), ('state', 'in', ('ready', 'sent')),
        ], order='id', limit=100).filtered(
            lambda job: job.audio_binary or job.campaign_id.audio_binary
            or job._requires_interactive_voice_confirmation())
        outbound_markers = [
            f'; DOTBD-OUTBOUND|{job.id}|{base_url}/dotbd_voip/asterisk/{provider.config_token}/outbound-audio/{job.id}?db={self.env.cr.dbname}'
            for job in outbound_jobs if job.state == 'ready' and job.audio_binary and not job.campaign_id
        ]
        campaign_audio = outbound_jobs.mapped('campaign_id').filtered('audio_binary')
        campaign_markers = [
            f'; DOTBD-CAMPAIGN|{campaign.id}|{base_url}/dotbd_voip/asterisk/'
            f'{provider.config_token}/campaign-audio/{campaign.id}?db={self.env.cr.dbname}'
            for campaign in campaign_audio
        ]
        lines = [f'; Generated by Odoo from provider "{_conf_value(provider.name)}". '
                 'Edit it in Odoo, not here.', '', '[from-odoo]',
                 '; 600: echo test, you should hear yourself. The tone goes first: carriers',
                 '; with a media relay (VoipSwitch) send no audio until they receive some.',
                 'exten => 600,1,Answer()', ' same => n,Playtones(440/300,0/300)',
                 ' same => n,Wait(1.2)', ' same => n,StopPlaytones()', ' same => n,Echo()',
                 ' same => n,Hangup()']
        lines[1:1] = [contact_marker] + audio_markers + ivr_audio_markers + outbound_markers + campaign_markers + (
            [''] if audio_markers or ivr_audio_markers or outbound_markers or campaign_markers else [])
        for _user, extension, _secret in users:
            lines += [f'exten => {extension},1,Dial(PJSIP/{extension},30)', ' same => n,Hangup()']
        if provider.trunk_host and provider.trunk_username:
            code = provider.trunk_country_id.phone_code
            if company.dotbd_voip_enable_staff_external_transfer:
                for destination in staff_external_numbers:
                    digits = digits_only(destination)
                    if not digits:
                        continue
                    lines += [
                        f'exten => *8{digits},1,NoOp(Approved external call transfer)',
                        f' same => n,Set(CALLERID(num)={_conf_value(provider.trunk_caller_id or provider.trunk_username)})',
                        f' same => n,Dial(PJSIP/{destination}@carrier,60)',
                        ' same => n,Hangup()',
                    ]
            if provider.trunk_plus_handling == 'national' and code:
                lines += [f'exten => _+{code}X.,1,Goto(0${{EXTEN:{len(str(code)) + 1}}},1)',
                          f'exten => _00{code}X.,1,Goto(0${{EXTEN:{len(str(code)) + 2}}},1)',
                          'exten => _+X.,1,Goto(00${EXTEN:1},1)']
            elif provider.trunk_plus_handling == '00':
                lines.append('exten => _+X.,1,Goto(00${EXTEN:1},1)')
            caller_id = (provider.trunk_caller_id or provider.trunk_username).strip()
            lines += ['exten => _X.,1,Set(DOTBD_ORIG_EXTENSION=${FILTER(0-9,${CALLERID(num)})})']
            lines += recording_lines('outgoing', '${DOTBD_ORIG_EXTENSION}', '${EXTEN}')
            lines += [f' same => n,Set(CALLERID(num)={caller_id})',
                      ' same => n,Dial(PJSIP/${EXTEN}@carrier,60)', ' same => n,Hangup()']
            if provider.trunk_plus_handling == 'keep':
                lines += ['exten => _+X.,1,Set(DOTBD_ORIG_EXTENSION=${FILTER(0-9,${CALLERID(num)})})']
                lines += recording_lines('outgoing', '${DOTBD_ORIG_EXTENSION}', '${EXTEN}')
                lines += [f' same => n,Set(CALLERID(num)={caller_id})',
                          ' same => n,Dial(PJSIP/${EXTEN}@carrier,60)', ' same => n,Hangup()']
        ring = provider.inbound_user_ids and [
            ext for user, ext, _secret in users if user in provider.inbound_user_ids
        ] or [ext for _user, ext, _secret in users]
        target = '&'.join(f'PJSIP/{ext}' for ext in ring)
        # SMS from the carrier (SIP MESSAGE) goes to the inbound SMS webhook.
        sms_token = company.sudo().dotbd_voip_sms_webhook_token
        lines += ['', '[dotbd-sms-in]']
        if sms_token:
            sms_url = f'{base_url}/dotbd_voip/sms/inbound/{sms_token}?db={self.env.cr.dbname}'
            lines += [
                'exten => _[0-9a-zA-Z+*#]!,1,NoOp(SMS from ${MESSAGE(from)})',
                ' same => n,Set(DOTBD_SMS=${CURL(' + sms_url
                + ',sender=${URIENCODE(${MESSAGE(from)})}&message=${URIENCODE(${MESSAGE(body)})})})',
                ' same => n,Hangup()',
            ]
        else:
            lines += ['exten => _[0-9a-zA-Z+*#]!,1,Hangup()']
        lines += ['', '[from-carrier]']
        if target:
            ai_agent = ai_agent_active
            ai_first = ai_agent and provider.ai_agent_mode == 'first'
            # With the AI agent, representatives ring for "AI Takes Over After"
            # seconds, then the AI answers; without it, the caller waits.
            inbound_wait_timeout = max(0, int(
                (provider.ai_takeover_after if ai_agent else provider.inbound_wait_timeout) or 0))
            inbound_ring_timeout = min(45, inbound_wait_timeout)
            lines += [
                'exten => _[0-9+*#]!,1,Gosub(dotbd-inbound,s,1)',
                'exten => s,1,Gosub(dotbd-inbound,s,1)',
            ]
            lines += ['', '[dotbd-inbound]', 'exten => s,1,NoOp(Inbound support call)']
            lines += [f' same => n,Set(DOTBD_WAIT_TIMEOUT={inbound_wait_timeout})',
                      ' same => n,Set(DOTBD_WAIT_DEADLINE=)']
            lines.append(' same => n,Set(DOTBD_OPTION=)')
            lines.append(' same => n,Set(DOTBD_GREETING_PLAYED=0)')
            greeting_enabled = company.dotbd_voip_enable_greetings
            recording_notice = audio_by_slot.get('recording_notice')
            should_announce_recording = bool(
                company.dotbd_voip_recording_notice and company.dotbd_voip_enable_recording
                and provider.recording_policy != 'disabled' and recording_notice)
            if should_announce_recording or greeting_enabled or pbx_recording_enabled or ai_agent:
                lines.append(' same => n,Answer()')
            if should_announce_recording:
                lines.append(f' same => n,Playback(dotbd_voip/prompt_{recording_notice.id})')
            if pbx_recording_enabled:
                lines += recording_lines('incoming', '')
            # Office hours first: the welcome invites the caller to the options,
            # which only exist while the office is open.
            if provider.office_hours_enabled:
                enabled_days = [day for day in ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
                                if getattr(provider, f'office_{day}')]
                if not enabled_days:
                    lines.append(' same => n,Goto(closed)')
                else:
                    for day in enabled_days:
                        lines.append(
                            f' same => n,GotoIfTime({getattr(provider, f"office_{day}_open")}-'
                            f'{getattr(provider, f"office_{day}_close")},{day},*,*,'
                            f'{provider.office_timezone}?open)')
                    lines.append(' same => n,Goto(closed)')
                lines.append(' same => n(open),NoOp(Office open)')
            if greeting_enabled and not live_ai_greeting:
                ai_greeting = audio_by_slot.get('ai_greeting')
                if company.dotbd_voip_ai_greeting_enabled and ai_greeting:
                    greeting_ids = {}
                    lines.append(f' same => n,Playback(dotbd_voip/prompt_{ai_greeting.id})')
                    lines.append(' same => n,Set(DOTBD_GREETING_PLAYED=1)')
                else:
                    greeting_ids = {slot: audio.id for slot, audio in audio_by_slot.items()
                                    if slot in ('morning', 'afternoon', 'evening', 'general')}
                    if greeting_ids:
                        lines += [' same => n,Gosub(dotbd-greeting,s,1)',
                                  ' same => n,Set(DOTBD_GREETING_PLAYED=1)']
            else:
                greeting_ids = {}
            if ai_first:
                lines += [' same => n,Set(DOTBD_AI_REASON=first)',
                          f' same => n,Goto({"ivr_language" if ivr_enabled else "ai_agent"})',
                          ' same => n(ai_transfer),NoOp(Caller asked the AI for a representative)',
                          ' same => n,Set(DOTBD_AI_TRANSFERRED=1)',
                          ' same => n,Set(DOTBD_WAIT_DEADLINE=)']
                if company.dotbd_voip_enable_support_routing:
                    # The caller already told the AI what they need: skip the menus.
                    lines.append(' same => n,Goto(route_agents)')
            if company.dotbd_voip_enable_support_routing:
                route_url = f'{base_url}/dotbd_voip/asterisk/{provider.config_token}/route'
                if ivr_enabled and not ai_first:
                    lines.append(' same => n,Goto(ivr_language)')
                if ivr_enabled:
                    lines += [f' same => n(ivr_language),Read(DOTBD_LANG,dotbd_voip/prompt_{ivr_prompt_ids[ivr_language_menu.id]},1,,3,5)']
                    for option in ivr_language_options:
                        if option.id in ivr_human_options.ids:
                            destination = f'ivr_human_{option.id}'
                        elif ai_first:
                            destination = f'ivr_ai_{option.id}'
                        else:
                            destination = f'ivr_topic_{option.id}'
                        lines.append(f' same => n,GotoIf($["${{DOTBD_LANG}}"="{option.digit}"]?{destination})')
                    lines.append(' same => n,Goto(wait)')
                    for option in ivr_human_options:
                        lines += [f' same => n(ivr_human_{option.id}),Set(DOTBD_OPTION={option.id})',
                                  ' same => n,Set(DOTBD_AI_DISABLED=1)',
                                  ' same => n,Goto(route_agents)']
                    if ai_first:
                        for option in ivr_language_options.filtered(lambda item: item not in ivr_human_options):
                            lines += [f' same => n(ivr_ai_{option.id}),Set(DOTBD_AI_REASON=first)',
                                      ' same => n,Goto(ai_agent)']
                    for option in ivr_language_options.filtered(lambda item: item not in ivr_human_options):
                        if ai_first:
                            continue
                        menu = ivr_topic_menus[option.target_language]
                        lines.append(
                            f' same => n(ivr_topic_{option.id}),Read(DOTBD_TOPIC,'
                            f'dotbd_voip/prompt_{ivr_prompt_ids[menu.id]},1,,3,5)')
                        for option in menu.option_ids.sorted('digit'):
                            lines.append(
                                f' same => n,GotoIf($["${{DOTBD_TOPIC}}"="{option.digit}"]?ivr_option_{option.id})')
                        lines.append(' same => n,Goto(wait)')
                    for menu in ivr_topic_menus.values():
                        for option in menu.option_ids:
                            lines += [f' same => n(ivr_option_{option.id}),Set(DOTBD_OPTION={option.id})',
                                      ' same => n,Goto(route_agents)']
                else:
                    lines.append(' same => n,Goto(route_agents)')
                lines += [
                    ' same => n(route_agents),GotoIf($["${DOTBD_WAIT_DEADLINE}"!=""]?route_pick)',
                    ' same => n,Set(DOTBD_WAIT_DEADLINE=$[${EPOCH}+${DOTBD_WAIT_TIMEOUT}])',
                    ' same => n,Set(DOTBD_ROUTE_OFFSET=0)',
                    ' same => n(route_pick),Set(DOTBD_WAIT_REMAINING=$[${DOTBD_WAIT_DEADLINE}-${EPOCH}])',
                    ' same => n,GotoIf($[${DOTBD_WAIT_REMAINING}<=0]?' + ('wait' if ai_agent else 'wait_done') + ')',
                    f' same => n,Set(DOTBD_AGENT=${{CURL({route_url}?option=${{DOTBD_OPTION}}&offset=${{DOTBD_ROUTE_OFFSET}}&ai=${{DOTBD_AI}})}})',
                    ' same => n,GotoIf($["${DOTBD_AGENT}"=""]?wait)',
                    ' same => n,Set(DOTBD_ROUTE_OFFSET=$[${DOTBD_ROUTE_OFFSET}+1])',
                    f' same => n,Set(DOTBD_RING_TIMEOUT=$[${{DOTBD_WAIT_REMAINING}}<{inbound_ring_timeout}?${{DOTBD_WAIT_REMAINING}}::{inbound_ring_timeout}])',
                    f' same => n,Dial(${{DOTBD_AGENT}},${{DOTBD_RING_TIMEOUT}},m({provider.inbound_wait_music_class}))',
                    ' same => n,GotoIf($["${DIALSTATUS}"="ANSWER"]?done:route_agents)',
                ]
            else:
                lines += [' same => n,Set(DOTBD_WAIT_DEADLINE=$[${EPOCH}+${DOTBD_WAIT_TIMEOUT}])',
                          f' same => n,Dial({target},{inbound_ring_timeout},m({provider.inbound_wait_music_class}))',
                          ' same => n,GotoIf($["${DIALSTATUS}"="ANSWER"]?done:wait)']
            if ai_agent:
                busy_prompt = company.dotbd_voip_enable_ai_assistant and audio_by_slot.get('busy_ai')
                lines += [' same => n(wait),NoOp(No representative answered yet)',
                          ' same => n,GotoIf($["${DOTBD_WAIT_DEADLINE}"=""]?wait_start:wait_hold)',
                          ' same => n(wait_start),Set(DOTBD_WAIT_DEADLINE=$[${EPOCH}+${DOTBD_WAIT_TIMEOUT}])',
                          ' same => n(wait_hold),Set(DOTBD_WAIT_REMAINING=$[${DOTBD_WAIT_DEADLINE}-${EPOCH}])',
                          ' same => n,GotoIf($[${DOTBD_WAIT_REMAINING}<=0]?ai_busy)',
                          ' same => n,Set(DOTBD_HOLD_SLICE=$[${DOTBD_WAIT_REMAINING}<10?${DOTBD_WAIT_REMAINING}::10])',
                          ' same => n,Set(DOTBD_HOLD_UNTIL=$[${EPOCH}+${DOTBD_HOLD_SLICE}])',
                          f' same => n,MusicOnHold({provider.inbound_wait_music_class},${{DOTBD_HOLD_SLICE}})',
                          ' same => n,ExecIf($[${EPOCH}<${DOTBD_HOLD_UNTIL}]?Wait($[${DOTBD_HOLD_UNTIL}-${EPOCH}]))']
                if company.dotbd_voip_enable_support_routing:
                    lines.append(' same => n,GotoIf($[${DOTBD_WAIT_DEADLINE}>${EPOCH}]?route_agents:ai_busy)')
                else:
                    lines += [
                        ' same => n,GotoIf($[${DOTBD_WAIT_DEADLINE}>${EPOCH}]?wait_retry:ai_busy)',
                        ' same => n(wait_retry),Set(DOTBD_WAIT_REMAINING=$[${DOTBD_WAIT_DEADLINE}-${EPOCH}])',
                        f' same => n,Set(DOTBD_RING_TIMEOUT=$[${{DOTBD_WAIT_REMAINING}}<{inbound_ring_timeout}?${{DOTBD_WAIT_REMAINING}}::{inbound_ring_timeout}])',
                        f' same => n,Dial({target},${{DOTBD_RING_TIMEOUT}},m({provider.inbound_wait_music_class}))',
                        ' same => n,GotoIf($["${DIALSTATUS}"="ANSWER"]?done:wait)',
                    ]
                # A caller the AI already passed on is not sent back to it.
                lines += [' same => n(ai_busy),GotoIf($["${DOTBD_AI_DISABLED}"="1"]?busy_recorded)',
                          ' same => n,GotoIf($["${DOTBD_AI_TRANSFERRED}"="1"]?busy_recorded)',
                          ' same => n,Set(DOTBD_AI_REASON=busy)', ' same => n,Goto(ai_agent)',
                          ' same => n(busy_recorded),NoOp(Recorded busy message)']
                if busy_prompt:
                    lines.append(f' same => n,Playback(dotbd_voip/prompt_{busy_prompt.id})')
                lines.append(' same => n,Goto(wait_done)')
            else:
                lines += [' same => n(wait),NoOp(No support agent answered)']
                busy_prompt = company.dotbd_voip_enable_ai_assistant and audio_by_slot.get('busy_ai')
                if ai_agent or busy_prompt:
                    lines += [' same => n,GotoIf($["${DOTBD_BUSY_PROMPTED}"="1"]?wait_hold)',
                              ' same => n,Set(DOTBD_BUSY_PROMPTED=1)']
                if ai_agent:
                    lines += [' same => n,Set(DOTBD_AI_REASON=busy)', ' same => n,Goto(ai_agent)',
                              ' same => n(busy_recorded),NoOp(Recorded busy message)']
                if busy_prompt:
                    lines.append(f' same => n,Playback(dotbd_voip/prompt_{busy_prompt.id})')
                lines += [' same => n,GotoIf($["${DOTBD_WAIT_DEADLINE}"=""]?wait_start:wait_hold)',
                          ' same => n(wait_start),Set(DOTBD_WAIT_DEADLINE=$[${EPOCH}+${DOTBD_WAIT_TIMEOUT}])',
                          ' same => n(wait_hold),Set(DOTBD_WAIT_REMAINING=$[${DOTBD_WAIT_DEADLINE}-${EPOCH}])',
                          ' same => n,GotoIf($[${DOTBD_WAIT_REMAINING}<=0]?wait_done)',
                          ' same => n,Set(DOTBD_HOLD_SLICE=$[${DOTBD_WAIT_REMAINING}<10?${DOTBD_WAIT_REMAINING}::10])',
                          ' same => n,Set(DOTBD_HOLD_UNTIL=$[${EPOCH}+${DOTBD_HOLD_SLICE}])',
                          f' same => n,MusicOnHold({provider.inbound_wait_music_class},${{DOTBD_HOLD_SLICE}})',
                          # No hold music loaded: wait instead of looping at full speed.
                          ' same => n,ExecIf($[${EPOCH}<${DOTBD_HOLD_UNTIL}]?Wait($[${DOTBD_HOLD_UNTIL}-${EPOCH}]))',
                          ' same => n,GotoIf($["${DOTBD_OFFICE_CLOSED}"="1"]?wait_hold)']
                if company.dotbd_voip_enable_support_routing:
                    lines.append(' same => n,GotoIf($[${DOTBD_WAIT_DEADLINE}>${EPOCH}]?route_agents:wait_done)')
                elif target:
                    lines += [
                        ' same => n,GotoIf($[${DOTBD_WAIT_DEADLINE}>${EPOCH}]?wait_retry:wait_done)',
                        ' same => n(wait_retry),Set(DOTBD_WAIT_REMAINING=$[${DOTBD_WAIT_DEADLINE}-${EPOCH}])',
                        f' same => n,Set(DOTBD_RING_TIMEOUT=$[${{DOTBD_WAIT_REMAINING}}<{inbound_ring_timeout}?${{DOTBD_WAIT_REMAINING}}::{inbound_ring_timeout}])',
                        f' same => n,Dial({target},${{DOTBD_RING_TIMEOUT}},m({provider.inbound_wait_music_class}))',
                        ' same => n,GotoIf($["${DIALSTATUS}"="ANSWER"]?done:wait)',
                    ]
                else:
                    lines.append(' same => n,Goto(wait_done)')
            lines += [' same => n(wait_done),NoOp(Inbound wait limit reached)',
                      *( [f' same => n,Playback(dotbd_voip/prompt_{audio_by_slot["callback_notice"].id})']
                         if audio_by_slot.get('callback_notice') else [] ),
                      *( [f' same => n,Set(DOTBD_CALLBACK=${{CURL({callback_url}?phone=${{CALLERID(num)}}&option=${{DOTBD_OPTION}})}})']
                         if provider.inbound_callback_on_timeout else [] ),
                      ' same => n(done),Hangup()']
            if ai_agent:
                start_url = (f'{base_url}/dotbd_voip/asterisk/{provider.config_token}/ai-agent/start'
                             f'?db={self.env.cr.dbname}')
                directory_lookup_url = 'http://127.0.0.1:9200/lookup'
                lines += [
                    ' same => n(ai_agent),Answer()',
                    f' same => n,StartMusicOnHold({provider.inbound_wait_music_class or "default"})',
                    f' same => n,Set(DOTBD_CACHED_NAME=${{CURL({directory_lookup_url}?number=${{URIENCODE(${{CALLERID(num)}})}})}})',
                    f' same => n,Set(DOTBD_AI=${{CURL({start_url}&phone=${{URIENCODE(${{CALLERID(num)}})}}'
                    '&reason=${DOTBD_AI_REASON}&option=${DOTBD_OPTION}&lang=${DOTBD_LANG}'
                    '&greeted=${DOTBD_GREETING_PLAYED}&cached_name=${URIENCODE(${DOTBD_CACHED_NAME})})})',
                    ' same => n,StopMusicOnHold()',
                    ' same => n,GotoIf($["${DOTBD_AI}"=""]?ai_fallback)',
                    f' same => n,AudioSocket(${{DOTBD_AI}},127.0.0.1:{provider.ai_agent_port or 9092})',
                ]
                if ai_agent:
                    # After live AI hands off, let Odoo choose a human agent or
                    # return an administrator-approved external destination.
                    next_url = (f'{base_url}/dotbd_voip/asterisk/{provider.config_token}/ai-agent/'
                                f'${{DOTBD_AI}}/next?db={self.env.cr.dbname}')
                    lines.append(f' same => n,Set(DOTBD_NEXT=${{CURL({next_url})}})')
                    if ai_first:
                        lines.append(' same => n,GotoIf($["${DOTBD_NEXT}"="agents"]?ai_transfer)')
                    if (company.dotbd_voip_enable_ai_external_transfer
                            and provider.trunk_host and provider.trunk_username
                            and external_transfer_configured):
                        lines.append(' same => n,GotoIf($["${DOTBD_NEXT:0:9}"="external:"]?ai_external)')
                lines += [
                    ' same => n,Hangup()',
                ]
                if (ai_agent and company.dotbd_voip_enable_ai_external_transfer
                        and provider.trunk_host and provider.trunk_username
                        and external_transfer_configured):
                    lines += [
                        ' same => n(ai_external),NoOp(Connect caller to approved external support destination)',
                        ' same => n,Set(DOTBD_EXTERNAL=${FILTER(0-9+,${DOTBD_NEXT:9})})',
                        f' same => n,Set(CALLERID(num)={_conf_value(provider.trunk_caller_id or provider.trunk_username)})',
                        ' same => n,StopMixMonitor()',
                        f' same => n,Dial(PJSIP/${{DOTBD_EXTERNAL}}@carrier,45,m({provider.inbound_wait_music_class}))',
                        ' same => n,GotoIf($["${DIALSTATUS}"="ANSWER"]?done:ai_external_fallback)',
                        ' same => n(ai_external_fallback),NoOp(External transfer did not answer)',
                    ]
                    if company.dotbd_voip_enable_support_routing:
                        lines += [
                            ' same => n,Set(DOTBD_WAIT_DEADLINE=$[${EPOCH}+${DOTBD_WAIT_TIMEOUT}])',
                            ' same => n,Goto(route_agents)',
                        ]
                    else:
                        lines.append(' same => n,Goto(wait_done)')
                lines += [
                    # If live AI is unavailable, keep closed-hours behavior deterministic.
                    # During office hours an administrator may send the caller to the
                    # human queue; otherwise play the configured recording and end.
                    ' same => n(ai_fallback),NoOp(AI unavailable - use configured fallback)',
                    *([' same => n,GotoIf($["${DOTBD_AI_REASON}"="first"]?ai_transfer)']
                      if ai_first and company.dotbd_voip_enable_support_routing else []),
                    *([' same => n,GotoIf($["${DOTBD_AI_REASON}"="closed"]?closed_recorded)']
                      if provider.office_hours_enabled else []),
                    (' same => n,Goto(ai_busy_fallback)'
                     if provider.office_hours_enabled and provider.ai_agent_fallback_on_failure
                     else ' same => n,Goto(busy_recorded)'),
                    *( [' same => n(ai_busy_fallback),NoOp(Route AI quota failure to support)']
                       if provider.office_hours_enabled and provider.ai_agent_fallback_on_failure else [] ),
                    *( [f' same => n,Playback(dotbd_voip/prompt_{audio_by_slot["busy_ai"].id})']
                       if (provider.ai_agent_fallback_on_failure and provider.office_hours_enabled
                           and company.dotbd_voip_enable_ai_assistant and audio_by_slot.get('busy_ai')) else [] ),
                    *( [' same => n,Set(DOTBD_AI_DISABLED=1)',
                         f' same => n,Set(DOTBD_WAIT_DEADLINE=$[${{EPOCH}}+{max(inbound_wait_timeout, 30)}])',
                         (' same => n,Goto(route_agents)' if company.dotbd_voip_enable_support_routing
                          else ' same => n,Goto(wait)')]
                       if provider.ai_agent_fallback_on_failure and provider.office_hours_enabled else
                       [] ),
                ]
            if provider.office_hours_enabled:
                # On an AI quota/startup failure the regular office-closed recording
                # is the reliable fallback, even when an AI-specific closed prompt exists.
                closed_slot = 'closed'
                lines += [' same => n(closed),NoOp(Outside office hours)',
                          ' same => n,Set(DOTBD_OFFICE_CLOSED=1)',
                          ' same => n,Set(DOTBD_BUSY_PROMPTED=1)',
                          ' same => n,Set(DOTBD_WAIT_DEADLINE=$[${EPOCH}+${DOTBD_WAIT_TIMEOUT}])',
                          *( [' same => n,Set(DOTBD_AI_REASON=closed)', ' same => n,Goto(ai_agent)',
                              ' same => n(closed_recorded),NoOp(Recorded closed message)'] if ai_agent else [] ),
                          *( [f' same => n,Playback(dotbd_voip/prompt_{audio_by_slot[closed_slot].id})']
                             if audio_by_slot.get(closed_slot) else [] ),
                          # Nobody will answer while closed: do not keep the caller on hold.
                          ' same => n,Goto(wait_done)']
            if greeting_ids:
                lines += ['', '[dotbd-greeting]', 'exten => s,1,NoOp(Select greeting by local time)']
                if greeting_ids.get('morning'):
                    lines += [f' same => n,GotoIfTime(06:00-11:59,*,*,*,{provider.office_timezone}?morning)']
                if greeting_ids.get('afternoon'):
                    lines += [f' same => n,GotoIfTime(12:00-17:59,*,*,*,{provider.office_timezone}?afternoon)']
                if greeting_ids.get('evening'):
                    lines += [f' same => n,GotoIfTime(18:00-23:59,*,*,*,{provider.office_timezone}?evening)']
                selected = greeting_ids.get('general') or next(iter(greeting_ids.values()))
                lines += [f' same => n,Playback(dotbd_voip/prompt_{selected})', ' same => n,Return()']
                for slot in ('morning', 'afternoon', 'evening'):
                    if greeting_ids.get(slot):
                        lines += [f' same => n({slot}),Playback(dotbd_voip/prompt_{greeting_ids[slot]})',
                                  ' same => n,Return()']
        else:
            lines += ['exten => _[0-9+*#]!,1,Hangup(21)', 'exten => s,1,Hangup(21)']
        if outbound_jobs and provider.trunk_host and provider.trunk_username:
            lines += ['', '[dotbd-outbound]']
            for job in outbound_jobs:
                lines.append(f'exten => {job.id},1,Answer()')
                lines.append(f' same => n,Set(DOTBD_OUTBOUND_JOB_ID={job.id})')
                if pbx_recording_enabled:
                    destination = ''.join(character for character in (job.phone_number or '') if character.isdigit())
                    lines += recording_lines('outgoing', '0', destination, job.id)
                if job.event_type == 'order_verification':
                    verification_url = (
                        f'{base_url}/dotbd_voip/asterisk/{provider.config_token}/'
                        f'outbound-verification/{job.id}')
                    lines += [
                        f' same => n,Read(DOTBD_VERIFY,dotbd_voip/outbound_{job.id},1,,2,10)',
                        f' same => n,Set(DOTBD_RESULT=${{CURL({verification_url}?digit=${{DOTBD_VERIFY}})}})',
                        ' same => n,Hangup()',
                    ]
                else:
                    interactive_confirmation = job._requires_interactive_voice_confirmation()
                    if interactive_confirmation and provider._ai_agent_active():
                        outbound_phone = ''.join(character for character in (job.phone_number or '')
                                                 if character.isdigit())
                        live_start_url = (
                            f'{base_url}/dotbd_voip/asterisk/{provider.config_token}/ai-agent/start'
                            f'?db={self.env.cr.dbname}')
                        lines += [
                            f' same => n,Set(DOTBD_AI=${{CURL({live_start_url}&phone={outbound_phone}&outbound_job={job.id})}})',
                            ' same => n,GotoIf($["${DOTBD_AI}"=""]?outbound_announcement)',
                            f' same => n,AudioSocket(${{DOTBD_AI}},127.0.0.1:{provider.ai_agent_port or 9092})',
                            ' same => n,Hangup()',
                            ' same => n(outbound_announcement),NoOp(Live confirmation unavailable - play announcement only)',
                        ]
                    campaign_audio_id = job.campaign_id.id if job.campaign_id and job.campaign_id.audio_binary else False
                    if not job.audio_binary and not campaign_audio_id:
                        lines.append(' same => n,Hangup()')
                        continue
                    if (job.opening_prompt_id and job.opening_prompt_id.active
                            and job.opening_prompt_id.audio_binary):
                        lines.append(f' same => n,Playback(dotbd_voip/prompt_{job.opening_prompt_id.id})')
                    if campaign_audio_id:
                        lines.append(' same => n,Set(DOTBD_CAMPAIGN_DIGIT=)')
                        lines.append(f' same => n,Playback(dotbd_voip/campaign_{campaign_audio_id})')
                        lines.append(' same => n,Set(DOTBD_PLAYBACK_COMPLETE=1)')
                        if job.campaign_id.response_mode == 'keypad':
                            lines.append(' same => n,Read(DOTBD_CAMPAIGN_DIGIT,,1,,2,7)')
                    else:
                        lines.append(f' same => n,Playback(dotbd_voip/outbound_{job.id})')
                    if (job.closing_prompt_id and job.closing_prompt_id.active
                            and job.closing_prompt_id.audio_binary):
                        lines.append(f' same => n,Playback(dotbd_voip/prompt_{job.closing_prompt_id.id})')
                    lines.append(' same => n,Hangup()')
            completion_url = (
                f'{base_url}/dotbd_voip/asterisk/{provider.config_token}/'
                f'outbound-complete/${{DOTBD_OUTBOUND_JOB_ID}}?db={self.env.cr.dbname}'
                '&billsec=${CDR(billsec)}&disposition=${CDR(disposition)}'
                '&playback_complete=${DOTBD_PLAYBACK_COMPLETE}')
            completion_url += '&campaign_digit=${DOTBD_CAMPAIGN_DIGIT}'
            lines.append(
                f'exten => h,1,ExecIf($["${{DOTBD_OUTBOUND_JOB_ID}}" != ""]?'
                f'Set(DOTBD_OUTBOUND_COMPLETE=${{CURL({completion_url})}}))')
        if provider.trunk_host and provider.trunk_username and provider._ai_agent_active():
            # odoo-fetch.sh starts odoo-ai-agent.py on this port.
            lines.insert(1, f'; DOTBD-AI-AGENT|{provider.ai_agent_port or 9092}')
            lines.insert(1, '; DOTBD-DIRECTORY-AGENT|9200')
        return '\n'.join(lines) + '\n'

    def _asterisk_contact_directory(self):
        """Return only tenant-scoped caller names and phone suffixes for PBX cache."""
        self.ensure_one()
        company = self.company_id or self.env.company
        partner_model = self.env['res.partner']
        domain = [
            ('active', '=', True),
            '|', ('company_id', '=', False), ('company_id', '=', company.id),
        ]
        fields_to_read = ['name', 'phone']
        if 'mobile' in partner_model._fields:
            domain += ['|', ('phone', '!=', False), ('mobile', '!=', False)]
            fields_to_read.append('mobile')
        else:
            domain.append(('phone', '!=', False))
        rows = partner_model.search_read(domain, fields_to_read, order='is_company, id', limit=10000)
        contacts = {}
        for row in rows:
            name = (row.get('name') or '').strip()[:160]
            if not name:
                continue
            for number in (row.get('phone'), row.get('mobile')):
                tail = number_tail(number)
                if len(tail) == 8:
                    contacts.setdefault(tail, name)
        return {'contacts': [{'tail': tail, 'name': name} for tail, name in sorted(contacts.items())]}

    def _check_config_source(self, remote_addr):
        self.ensure_one()
        allowed = {ip.strip() for ip in (self.config_allowed_ips or '').split(',') if ip.strip()}
        if allowed:
            return remote_addr in allowed
        # No list: the token alone would expose the carrier password to anyone
        # who saw the link, so only this machine (Asterisk next to Odoo) is trusted.
        try:
            return ipaddress.ip_address(remote_addr or '').is_loopback
        except ValueError:
            return False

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

    def action_provision_active_users(self):
        """Assign unique SIP identities to this company's active internal users."""
        self.ensure_one()
        # ASVS V8.3: authorize the administrative operation before accessing users with sudo.
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise AccessError(_('Only a VoIP administrator can provision PBX users.'))
        if not self.pbx_managed:
            raise UserError(_('Bulk provisioning is available for an Odoo-managed Asterisk PBX.'))

        company = self.company_id or self.env.company
        root_user = self.env.ref('base.user_root', raise_if_not_found=False)
        domain = [('active', '=', True), ('share', '=', False), ('company_ids', 'in', company.id)]
        if root_user:
            domain.append(('id', '!=', root_user.id))
        users_sudo = self.env['res.users'].sudo().search(domain, order='id')
        assigned_users = self.sudo().user_ids.filtered(
            lambda user: user.active and user.dotbd_voip_username)
        used_by_user = {
            user.dotbd_voip_username.strip(): user.id
            for user in assigned_users
        }
        used = set(used_by_user)
        provisioned = 0
        for user in users_sudo:
            if user.dotbd_voip_provider_id and user.dotbd_voip_provider_id != self:
                continue
            extension = (user.dotbd_voip_username or '').strip()
            if extension and extension in used and used_by_user.get(extension) != user.id:
                raise UserError(_(
                    'SIP extension %(extension)s is assigned more than once on this PBX. '
                    'Resolve the duplicate in Users before provisioning.', extension=extension))
            if not extension:
                extension = f'8{user.id}'
                suffix = 0
                while extension in used:
                    suffix += 1
                    extension = f'8{user.id}{suffix}'
            if not SIP_TOKEN_RE.fullmatch(extension):
                raise UserError(_('The SIP extension %(extension)s is not valid.', extension=extension))
            vals = {'dotbd_voip_provider_id': self.id}
            if extension != user.dotbd_voip_username:
                vals['dotbd_voip_username'] = extension
            # This bulk operation schedules one provider refresh below; avoid
            # one middleware request per user while assigning the extensions.
            user.with_context(dotbd_voip_skip_auto_sync=True).write(vals)
            used.add(extension)
            used_by_user[extension] = user.id
            provisioned += 1

        if not provisioned:
            raise UserError(_('There are no eligible active internal users to provision for this company.'))
        self._ensure_user_secrets()
        provider_id = self.id
        registry = self.env.registry

        def refresh_after_commit():
            # ASVS V8.3: elevated PBX sync is queued only after the manager-authorized provisioning action.
            try:
                with registry.cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    provider = env['dotbd.voip.provider'].browse(provider_id).exists()
                    if provider:
                        if provider.middleware_tenant_slug:
                            provider.action_sync_middleware()
                        else:
                            provider.action_apply_asterisk()
                    cr.commit()
            except Exception:
                _logger.exception('Could not refresh PBX after bulk provisioning provider %s', provider_id)

        self.env.cr.postcommit.add(refresh_after_commit)
        return self._notify(
            _('Active users provisioned'),
            _('Provisioned %(count)s users. PBX configuration refresh will start after these changes are saved.',
              count=provisioned), 'success')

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
        self._ami_run('Command', Command='moh reload')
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
        # VoIP users can read providers; only an administrator may cut the PBX link.
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise AccessError(_('Only a VoIP administrator can replace the configuration link.'))
        for provider in self:
            provider.sudo().config_token = secrets.token_urlsafe(24)
        return self._notify(_('New configuration link'),
                            _('Put the new link in the Asterisk fetch script, the old one no longer works.'),
                            'warning')

    def action_connect_middleware(self):
        self.ensure_one()
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise UserError(_('Only a VoIP manager can connect this provider to middleware.'))
        base = (self.middleware_url or '').strip().rstrip('/')
        token = (self.middleware_pair_token or '').strip()
        parsed = urllib.parse.urlparse(base)
        local_host = (parsed.hostname or '').lower() in ('localhost', '127.0.0.1', '::1')
        if not token or not parsed.hostname or (parsed.scheme != 'https' and not (parsed.scheme == 'http' and local_host)):
            raise ValidationError(_('Enter the Middleware HTTPS URL and its one-time pairing token. HTTP is allowed only for localhost testing.'))
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValidationError(_('Middleware URL must contain only its scheme, host, optional port, and base path.'))

        # Ensure Odoo has created its protected, provider-specific fetch token
        # before sending the link to middleware. Asterisk config is fetched
        # from Odoo after this request commits.
        self.write({'pbx_managed': True})
        self._ensure_config_token()
        odoo_base = self.env['ir.config_parameter'].sudo().get_param('web.base.url').rstrip('/')
        link = f'{odoo_base}/dotbd_voip/asterisk/{self.sudo().config_token}/pjsip?db={self.env.cr.dbname}'
        endpoint = base + '/api/v1/enroll'
        payload = {
            'company_name': (self.company_id or self.env.company).name,
            'config_url': link,
            'sync_interval_minutes': self.middleware_sync_minutes or 5,
        }
        sync_token = self.middleware_sync_token or secrets.token_urlsafe(32)
        payload['sync_token'] = sync_token
        req = urllib.request.Request(
            endpoint, data=json.dumps(payload).encode(), method='POST',
            headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                     'Authorization': f'Bearer {token}', 'User-Agent': 'DotBD-VoIP-Odoo/1.0'})
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read(65536).decode('utf-8'))
        except urllib.error.HTTPError as error:
            try:
                detail = json.loads(error.read(8192).decode('utf-8')).get('error', '')
            except (ValueError, AttributeError):
                detail = ''
            raise UserError(_('Middleware connection failed (%(code)s): %(detail)s',
                              code=error.code, detail=detail or error.reason)) from error
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            raise UserError(_('Could not reach the Middleware service: %s', str(error)[:300])) from error

        required = ('websocket_url', 'sip_domain', 'ami_host', 'ami_port',
                    'ami_username', 'ami_password', 'config_allowed_ips', 'slug')
        if any(not result.get(key) for key in required):
            raise UserError(_('Middleware returned incomplete PBX connection settings.'))
        self.write({
            'mode': 'prod', 'pbx_managed': True,
            'ws_server': result['websocket_url'], 'pbx_domain': result['sip_domain'],
            'ami_host': result['ami_host'], 'ami_port': int(result['ami_port']),
            'ami_username': result['ami_username'], 'ami_password': result['ami_password'],
            'config_allowed_ips': result['config_allowed_ips'],
            'middleware_pair_token': False,
            'middleware_tenant_slug': result['slug'],
            'middleware_sync_token': sync_token,
            'middleware_sync_status': 'pending',
            'middleware_sync_error': False,
        })
        return self._notify(
            _('Middleware connected'),
            _('PBX endpoint, AMI credentials and Odoo config allow-list were configured automatically. Middleware will fetch this provider config and audio shortly.'),
            'success')

    def action_sync_middleware(self):
        self.ensure_one()
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise UserError(_('Only a VoIP manager can synchronize this provider.'))
        if not self.middleware_tenant_slug or not self.middleware_sync_token:
            return self._notify(
                _('Middleware pairing required'),
                _('Create a fresh one-time pairing token in the middleware portal, then connect this provider once to enable secure sync from Odoo.'),
                'warning')
        base = (self.middleware_url or '').strip().rstrip('/')
        parsed = urllib.parse.urlparse(base)
        local_host = (parsed.hostname or '').lower() in ('localhost', '127.0.0.1', '::1')
        if (not parsed.hostname or (parsed.scheme != 'https' and not
                (parsed.scheme == 'http' and local_host)) or parsed.username or parsed.password
                or parsed.query or parsed.fragment
                or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', self.middleware_tenant_slug)):
            raise ValidationError(_('The Middleware URL or tenant identifier is invalid.'))

        endpoint = f'{base}/api/v1/tenant/{self.middleware_tenant_slug}/sync'
        odoo_base = self.env['ir.config_parameter'].sudo().get_param('web.base.url').rstrip('/')
        config_url = (
            f'{odoo_base}/dotbd_voip/asterisk/{self.sudo().config_token}/pjsip'
            f'?db={self.env.cr.dbname}'
        )
        req = urllib.request.Request(
            endpoint, data=json.dumps({'config_url': config_url}).encode(), method='POST',
            headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                     'Authorization': f'Bearer {self.middleware_sync_token}',
                     'User-Agent': 'DotBD-VoIP-Odoo/1.0'})
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                result = json.loads(response.read(8192).decode('utf-8'))
            if not isinstance(result, dict):
                raise ValueError(_('Middleware returned an invalid sync response.'))
            if not result.get('ok'):
                raise ValueError(result.get('error') or _('Middleware did not confirm synchronization.'))
        except urllib.error.HTTPError as error:
            try:
                detail = json.loads(error.read(8192).decode('utf-8')).get('error', '')
            except (ValueError, AttributeError):
                detail = ''
            message = _('Middleware sync failed (%(code)s): %(detail)s',
                        code=error.code, detail=detail or error.reason)
            self.write({'middleware_sync_status': 'error', 'middleware_sync_error': message})
            return self._notify(_('Middleware sync failed'), message, 'warning')
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            message = _('Could not synchronize with Middleware: %s', str(error)[:300])
            self.write({'middleware_sync_status': 'error', 'middleware_sync_error': message})
            return self._notify(_('Middleware sync failed'), message, 'warning')

        self.write({
            'middleware_sync_status': 'ok',
            'middleware_synced_at': fields.Datetime.now(),
            'middleware_sync_error': False,
        })
        return self._notify(
            _('Middleware synchronized'),
            _('PBX configuration and cached call audio were refreshed successfully.'), 'success')
