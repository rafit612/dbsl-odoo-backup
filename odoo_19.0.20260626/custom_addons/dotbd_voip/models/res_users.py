# -*- coding: utf-8 -*-
from datetime import timedelta
import logging
import re
import secrets

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .utils import external_transfer_numbers, normalize_external_transfer_number

_logger = logging.getLogger(__name__)
_SIP_EXTENSION_RE = re.compile(r'^[A-Za-z0-9_.+\-*#@]+$')


class ResUsersSettings(models.Model):
    _inherit = 'res.users.settings'

    # Odoo 20 dropped the "own record" read exception on res.users: the SIP
    # password lives here, where the access rule limits each row to its owner.
    dotbd_voip_secret = fields.Char(copy=False)

    def _get_fields_blacklist(self):
        # Not pushed to the browser with the other settings; the softphone
        # gets it from dotbd_voip_get_config.
        return super()._get_fields_blacklist() + ['dotbd_voip_secret']


class ResUsers(models.Model):
    _inherit = 'res.users'

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + [
            'dotbd_voip_username', 'dotbd_voip_secret', 'dotbd_voip_call_method',
            'dotbd_voip_provider_id', 'dotbd_voip_external_number', 'dotbd_voip_mobile_method',
            'dotbd_voip_dnd', 'dotbd_voip_dnd_until', 'dotbd_voip_record_calls', 'dotbd_voip_in_queue',
        ]

    def _default_dotbd_voip_provider(self):
        return self.env['dotbd.voip.provider'].search(
            ['|', ('company_id', '=', False), ('company_id', '=', self.env.company.id)], limit=1)

    dotbd_voip_provider_id = fields.Many2one(
        'dotbd.voip.provider', string='VoIP Provider', default=_default_dotbd_voip_provider,
        ondelete='set null')
    dotbd_voip_username = fields.Char(
        string='SIP Extension', copy=False,
        help='Enter the extension assigned to this user. On save, Odoo creates a secure SIP password if needed and refreshes the connected PBX middleware.')
    dotbd_voip_secret = fields.Char(
        string='SIP Password', compute='_compute_dotbd_voip_secret',
        inverse='_inverse_dotbd_voip_secret',
        help='Password of that extension on the PBX. Only its owner and VoIP '
             'administrators can see or change it.')
    dotbd_voip_call_method = fields.Selection(
        [('softphone', 'Softphone in the browser'),
         ('desk_phone', 'My desk phone'),
         ('external', 'Ring another phone first'),
         ('tel', 'Device default (tel: link)')],
        string='Make Calls With', default='softphone', required=True)
    dotbd_voip_desk_phone_id = fields.Many2one(
        'dotbd.voip.desk.phone', string='Desk Phone', copy=False, ondelete='set null',
        help='Grandstream phone on this user\'s desk. Only a VoIP administrator can '
             'change it, since dialing uses the phone\'s password.')
    dotbd_voip_dnd = fields.Boolean(
        string='Do Not Disturb', copy=False,
        help='The softphone rejects incoming calls while this is on.')
    dotbd_voip_dnd_until = fields.Datetime(
        string='Do Not Disturb Until', copy=False,
        help='Empty: until turned off.')
    dotbd_voip_external_number = fields.Char(
        string='Phone To Ring First', copy=False,
        help='"Ring another phone first": the PBX calls this number (your mobile, '
             'or any extension), and once you answer it connects you to the '
             'person you called.')
    dotbd_voip_support_external_number = fields.Char(
        string='External Support Transfer Number', copy=False,
        groups='dotbd_voip.group_voip_manager',
        help='Administrator-managed destination for AI or agent-directed external support transfers. '
             'This is separate from the personal callback number above.')
    dotbd_voip_mobile_method = fields.Selection(
        [('ask', 'Always ask'), ('voip', 'Odoo Phone'), ('phone', "Phone's own dialer")],
        string='On Mobile, Call With', default='ask', required=True,
        help='What a phone number does in Odoo on a phone or tablet.')
    dotbd_voip_record_calls = fields.Boolean(
        string='Record My Calls', copy=False,
        help='Used when the provider lets each user decide about recording.')
    dotbd_voip_last_seen_call_id = fields.Many2one('dotbd.voip.call', copy=False)
    # Odoo 20 keeps presence on the user: "On a call" is one more status.
    manual_im_status = fields.Selection(selection_add=[('on_call', 'On a call')])
    dotbd_voip_prev_im_status = fields.Char(copy=False)
    dotbd_voip_in_queue = fields.Boolean(string='In the Call Queue', copy=False,
                                         help='Logged in to the support queue of the PBX.')

    @api.constrains('dotbd_voip_username', 'dotbd_voip_provider_id', 'active')
    def _check_dotbd_voip_extension(self):
        for user in self:
            extension = (user.dotbd_voip_username or '').strip()
            provider = user.dotbd_voip_provider_id
            if not extension or not provider:
                continue
            if not _SIP_EXTENSION_RE.fullmatch(extension):
                raise ValidationError(_('Use only letters, numbers, and SIP-safe characters in the extension.'))
            if user.active and self.sudo().search_count([
                    ('id', '!=', user.id), ('active', '=', True),
                    ('dotbd_voip_provider_id', '=', provider.id),
                    ('dotbd_voip_username', '=', extension)], limit=1):
                raise ValidationError(_('SIP extension %s is already assigned on this PBX.', extension))

    @api.constrains('dotbd_voip_support_external_number')
    def _check_dotbd_voip_support_external_number(self):
        for user in self:
            number = user.dotbd_voip_support_external_number
            if number and not normalize_external_transfer_number(number):
                raise ValidationError(_('Use a support destination with 6 to 20 digits and an optional leading +.'))

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        if not self.env.context.get('dotbd_voip_skip_auto_sync'):
            users._dotbd_voip_auto_configure()
        return users

    def write(self, vals):
        config_fields = {'dotbd_voip_username', 'dotbd_voip_provider_id', 'active',
                         'dotbd_voip_support_external_number'}
        refresh = bool(config_fields.intersection(vals)) and not self.env.context.get(
            'dotbd_voip_skip_auto_sync')
        old_provider_ids = set(self.sudo().filtered(
            lambda user: user.dotbd_voip_username).mapped('dotbd_voip_provider_id').ids) if refresh else set()
        result = super().write(vals)
        if refresh:
            self._dotbd_voip_auto_configure(old_provider_ids=old_provider_ids)
        return result

    def _dotbd_voip_auto_configure(self, old_provider_ids=None):
        """Provision changed user extensions and refresh each affected PBX after commit."""
        old_provider_ids = set(old_provider_ids or ())
        users = self.sudo()
        for user in users.filtered(lambda u: u.active and u.dotbd_voip_username
                                   and u.dotbd_voip_provider_id):
            if not user.dotbd_voip_secret:
                user.dotbd_voip_secret = secrets.token_urlsafe(32)
        configured_users = users.filtered(lambda user: user.dotbd_voip_username)
        provider_ids = old_provider_ids | set(configured_users.mapped('dotbd_voip_provider_id').ids)
        provider_ids = {pid for pid in provider_ids if pid}
        if not provider_ids:
            return
        registry = self.env.registry

        def refresh_after_commit():
            try:
                with registry.cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    for provider in env['dotbd.voip.provider'].browse(sorted(provider_ids)).exists():
                        if provider.middleware_tenant_slug:
                            provider.action_sync_middleware()
                        elif provider.pbx_managed:
                            provider.action_apply_asterisk()
                    cr.commit()
            except Exception:
                _logger.exception('Automatic PBX refresh failed for provider IDs %s', sorted(provider_ids))

        self.env.cr.postcommit.add(refresh_after_commit)

    def _dotbd_voip_can_see_secret(self):
        self.ensure_one()
        return self.env.su or self == self.env.user or self.env.user.has_group('dotbd_voip.group_voip_manager')

    @api.depends_context('uid')
    def _compute_dotbd_voip_secret(self):
        for user in self:
            user.dotbd_voip_secret = user.sudo().res_users_settings_id.dotbd_voip_secret \
                if user._dotbd_voip_can_see_secret() else False

    def _inverse_dotbd_voip_secret(self):
        for user in self:
            if not user._dotbd_voip_can_see_secret():
                raise AccessError(_('Only %s and VoIP administrators can change this SIP password.', user.name))
            settings = self.env['res.users.settings'].sudo()._find_or_create_for_user(user)
            settings.dotbd_voip_secret = user.dotbd_voip_secret

    @api.model
    def dotbd_voip_get_config(self):
        """Everything the browser needs to start the softphone or dial the
        desk phone. The SIP password goes only to its owner."""
        user = self.env.user
        provider = user.sudo().dotbd_voip_provider_id or user._default_dotbd_voip_provider().sudo()
        phone = user.sudo().dotbd_voip_desk_phone_id
        record_policy = provider.recording_policy if provider and user.company_id.dotbd_voip_enable_recording else 'disabled'
        return {
            'userId': user.id,
            'isManager': user.has_group('dotbd_voip.group_voip_manager'),
            'callMethod': user.dotbd_voip_call_method,
            'dnd': user._dotbd_voip_dnd_active(),
            'dndUntil': fields.Datetime.to_string(user.dotbd_voip_dnd_until)
            if user._dotbd_voip_dnd_active() and user.dotbd_voip_dnd_until else False,
            'externalNumber': user.dotbd_voip_external_number or '',
            'mobileMethod': user.dotbd_voip_mobile_method,
            'inQueue': user.dotbd_voip_in_queue,
            'queueLoginCode': provider.queue_login_code or '' if provider else '',
            'queueLogoutCode': provider.queue_logout_code or '' if provider else '',
            'provider': provider and {
                'id': provider.id,
                'name': provider.name,
                'mode': provider.mode,
                'wsServer': provider.ws_server or '',
                'pbxDomain': provider.pbx_domain or '',
                'iceServers': provider._get_ice_servers(),
            } or False,
            'username': user.dotbd_voip_username or '',
            'secret': user.sudo().dotbd_voip_secret or '',
            'record': record_policy == 'always' or (record_policy == 'user' and user.dotbd_voip_record_calls),
            'recordPolicy': record_policy,
            'transcription': user.company_id.dotbd_voip_enable_transcription,
            'liveAiAssistant': bool(
                user.company_id.dotbd_voip_enable_ai_assistant
                and bool(self.env['dotbd.voip.speech.profile']._ready(user.company_id, 'live'))),
            'recordingNotice': user.company_id.dotbd_voip_recording_notice,
            'recordingNoticeText': user.company_id.dotbd_voip_recording_notice_text or '',
            'countries': self._dotbd_voip_countries(),
            'defaultCountry': (user.company_id.country_id.code or '').lower(),
            'deskPhone': phone and {
                'id': phone.id,
                'name': phone.name,
                'dialFrom': phone.dial_from,
                'extension': phone.extension or '',
            } or False,
            'callActivityTypeId': self.env.ref('mail.mail_activity_data_call', raise_if_not_found=False).id or False,
            'missedCalls': self.env['dotbd.voip.call'].get_missed_count(),
        }

    def _dotbd_voip_set_on_call(self, on_call):
        """Show colleagues that the user is on the phone (Discuss presence),
        and put back the previous status afterwards."""
        for user in self.sudo():
            if on_call and user.manual_im_status != 'on_call':
                user.dotbd_voip_prev_im_status = user.manual_im_status or 'online'
                user.manual_im_status = 'on_call'
            elif not on_call and user.manual_im_status == 'on_call':
                previous = user.dotbd_voip_prev_im_status
                user.manual_im_status = False if previous in (False, 'online') else previous
                user.dotbd_voip_prev_im_status = False
            else:
                continue
            # Same broadcast as Odoo's own status menu (/mail/set_manual_im_status).
            user._bus_send('bus.bus/im_status_updated', {
                'debounce': False,
                'im_status': user.partner_id.im_status,
                'partner_id': user.partner_id.id,
            }, subchannel='presence')

    @api.model
    def dotbd_voip_set_in_queue(self, value):
        self.env.user.dotbd_voip_in_queue = bool(value)
        return self.env.user.dotbd_voip_in_queue

    @api.model
    def dotbd_voip_prepare_transfer(self, destination):
        """Validate a staff transfer and map approved PSTN numbers to the PBX feature code."""
        user = self.env.user
        user_sudo = user.sudo()
        provider_sudo = user_sudo.dotbd_voip_provider_id or user_sudo._default_dotbd_voip_provider()
        if not provider_sudo:
            raise UserError(_('No phone provider is configured for your user.'))
        target = normalize_external_transfer_number(destination)
        if target:
            company_sudo = (provider_sudo.company_id or user_sudo.company_id).sudo()
            approved = external_transfer_numbers(company_sudo.dotbd_voip_external_transfer_numbers)
            if user_sudo.company_id == company_sudo or company_sudo in user_sudo.company_ids:
                own_number = normalize_external_transfer_number(
                    user_sudo.dotbd_voip_support_external_number)
                if own_number:
                    approved.append(own_number)
                departments = self.env['dotbd.voip.department'].sudo().search([
                    ('company_id', '=', company_sudo.id), ('active', '=', True),
                    ('member_ids', 'in', user_sudo.id),
                ])
                for department in departments:
                    approved += [normalized for number in (
                        [department.external_transfer_number]
                        + external_transfer_numbers(department.external_transfer_numbers))
                        if (normalized := normalize_external_transfer_number(number))]
                approved = list(dict.fromkeys(approved))
            if not company_sudo.dotbd_voip_enable_staff_external_transfer or target not in approved:
                raise UserError(_('This external transfer number is not enabled or approved by your administrator.'))
            if provider_sudo.pbx_managed:
                return '*8' + target.lstrip('+')
            return target
        extension = re.sub(r'[^A-Za-z0-9_.+*#@-]', '', str(destination or ''))
        if extension and provider_sudo.mode == 'demo':
            # Demo mode never dials out, so any extension can be tried safely.
            return extension
        configured = {item[1] for item in provider_sudo._asterisk_users()}
        if extension and extension in configured:
            return extension
        raise UserError(_('Enter an agent extension or an administrator-approved external phone number.'))

    @api.model
    def _dotbd_voip_countries(self):
        """Country dialing codes and flags for the keypad, from Odoo's own
        country data (no phone-number library needed)."""
        return [{
            'code': country.code.lower(),
            'name': country.name,
            'dial': str(country.phone_code),
            'flag': country.image_url,
        } for country in self.env['res.country'].sudo().search([('phone_code', '!=', 0)], order='name')]

    def _dotbd_voip_dnd_active(self):
        self.ensure_one()
        return bool(self.dotbd_voip_dnd and (
            not self.dotbd_voip_dnd_until or self.dotbd_voip_dnd_until > fields.Datetime.now()))

    @api.model
    def dotbd_voip_set_dnd(self, value, minutes=0):
        """Turn Do Not Disturb on (for `minutes`, or until turned off) or off."""
        user = self.env.user
        user.write({
            'dotbd_voip_dnd': bool(value),
            'dotbd_voip_dnd_until': fields.Datetime.now() + timedelta(minutes=minutes)
            if value and minutes else False,
        })
        return {
            'dnd': user._dotbd_voip_dnd_active(),
            'dndUntil': fields.Datetime.to_string(user.dotbd_voip_dnd_until)
            if user.dotbd_voip_dnd_until else False,
        }
