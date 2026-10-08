# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from odoo.addons.mail.tools.discuss import Store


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

    def _default_dotbd_voip_provider(self):
        return self.env['dotbd.voip.provider'].search(
            ['|', ('company_id', '=', False), ('company_id', '=', self.env.company.id)], limit=1)

    dotbd_voip_provider_id = fields.Many2one(
        'dotbd.voip.provider', string='VoIP Provider', default=_default_dotbd_voip_provider,
        ondelete='set null', user_writeable=True)
    dotbd_voip_username = fields.Char(
        string='SIP Extension', copy=False, user_writeable=True,
        help='Extension or SIP user name the softphone registers with, e.g. 1001.')
    dotbd_voip_secret = fields.Char(
        string='SIP Password', compute='_compute_dotbd_voip_secret',
        inverse='_inverse_dotbd_voip_secret', user_writeable=True,
        help='Password of that extension on the PBX. Only its owner and VoIP '
             'administrators can see or change it.')
    dotbd_voip_call_method = fields.Selection(
        [('softphone', 'Softphone in the browser'),
         ('desk_phone', 'My desk phone'),
         ('external', 'Ring another phone first'),
         ('tel', 'Device default (tel: link)')],
        string='Make Calls With', default='softphone', required=True, user_writeable=True)
    dotbd_voip_desk_phone_id = fields.Many2one(
        'dotbd.voip.desk.phone', string='Desk Phone', copy=False, ondelete='set null',
        help='Grandstream phone on this user\'s desk. Only a VoIP administrator can '
             'change it, since dialing uses the phone\'s password.')
    dotbd_voip_dnd = fields.Boolean(
        string='Do Not Disturb', copy=False, user_writeable=True,
        help='The softphone rejects incoming calls while this is on.')
    dotbd_voip_dnd_until = fields.Datetime(
        string='Do Not Disturb Until', copy=False, user_writeable=True,
        help='Empty: until turned off.')
    dotbd_voip_external_number = fields.Char(
        string='Phone To Ring First', copy=False, user_writeable=True,
        help='"Ring another phone first": the PBX calls this number (your mobile, '
             'or any extension), and once you answer it connects you to the '
             'person you called.')
    dotbd_voip_mobile_method = fields.Selection(
        [('ask', 'Always ask'), ('voip', 'Odoo Phone'), ('phone', "Phone's own dialer")],
        string='On Mobile, Call With', default='ask', required=True, user_writeable=True,
        help='What a phone number does in Odoo on a phone or tablet.')
    dotbd_voip_record_calls = fields.Boolean(
        string='Record My Calls', copy=False, user_writeable=True,
        help='Used when the provider lets each user decide about recording.')
    dotbd_voip_last_seen_call_id = fields.Many2one('dotbd.voip.call', copy=False)
    # Odoo 20 keeps presence on the user: "On a call" is one more status.
    im_status = fields.Selection(selection_add=[('on_call', 'On a call')])
    manual_im_status = fields.Selection(selection_add=[('on_call', 'On a call')])
    dotbd_voip_prev_im_status = fields.Char(copy=False)
    dotbd_voip_in_queue = fields.Boolean(string='In the Call Queue', copy=False, user_writeable=True,
                                         help='Logged in to the support queue of the PBX.')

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
        record_policy = provider.recording_policy if provider else 'disabled'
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
            Store(bus_channel=user, bus_subchannel='presence').add(
                user, '_store_manual_im_status_fields')

    @api.model
    def dotbd_voip_set_in_queue(self, value):
        self.env.user.dotbd_voip_in_queue = bool(value)
        return self.env.user.dotbd_voip_in_queue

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
