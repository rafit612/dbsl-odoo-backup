# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models

# Fields each user may read and edit on their own record (Preferences).
VOIP_SELF_FIELDS = [
    'dotbd_voip_provider_id', 'dotbd_voip_username', 'dotbd_voip_secret',
    'dotbd_voip_call_method', 'dotbd_voip_dnd', 'dotbd_voip_dnd_until', 'dotbd_voip_record_calls',
    'dotbd_voip_external_number', 'dotbd_voip_mobile_method', 'dotbd_voip_in_queue',
]


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _default_dotbd_voip_provider(self):
        return self.env['dotbd.voip.provider'].search(
            ['|', ('company_id', '=', False), ('company_id', '=', self.env.company.id)], limit=1)

    dotbd_voip_provider_id = fields.Many2one(
        'dotbd.voip.provider', string='VoIP Provider', default=_default_dotbd_voip_provider,
        ondelete='set null')
    dotbd_voip_username = fields.Char(
        string='SIP Extension', copy=False,
        help='Extension or SIP user name the softphone registers with, e.g. 1001.')
    dotbd_voip_secret = fields.Char(
        string='SIP Password', copy=False, groups='dotbd_voip.group_voip_manager',
        help='Password of that extension on the PBX. Each user can still read and '
             'set their own one in Preferences.')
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
    dotbd_voip_mobile_method = fields.Selection(
        [('ask', 'Always ask'), ('voip', 'Odoo Phone'), ('phone', "Phone's own dialer")],
        string='On Mobile, Call With', default='ask', required=True,
        help='What a phone number does in Odoo on a phone or tablet.')
    dotbd_voip_record_calls = fields.Boolean(
        string='Record My Calls', copy=False,
        help='Used when the provider lets each user decide about recording.')
    dotbd_voip_last_seen_call_id = fields.Many2one('dotbd.voip.call', copy=False)
    manual_im_status = fields.Selection(selection_add=[('on_call', 'On a call')])
    dotbd_voip_prev_im_status = fields.Char(copy=False)
    dotbd_voip_in_queue = fields.Boolean(string='In the Call Queue', copy=False,
                                         help='Logged in to the support queue of the PBX.')

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + VOIP_SELF_FIELDS + ['dotbd_voip_desk_phone_id']

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + VOIP_SELF_FIELDS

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
