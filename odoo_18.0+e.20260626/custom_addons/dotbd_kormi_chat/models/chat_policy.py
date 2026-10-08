# -*- coding: utf-8 -*-
"""Who may chat, call and create groups — decided once, here.

Both the API and the call hooks ask this model, so a call started from Odoo's
web Discuss meets the same rules as one started from the phone.

Every refusal carries a stable code the app turns into a sentence (see
PLAN.md, "Errors the app shows").
"""
from odoo import api, fields, models, release
from odoo.exceptions import UserError

from ..compat import get_bool_param


class ChatDenied(UserError):
    """A refusal the app can explain: [code] plus optional details."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.details = details


class KormiAccessGrant(models.Model):
    _inherit = 'kormi.access.grant'

    # Per-person switches under the global ones in the configuration: a
    # portal user needs both to be on.
    can_chat = fields.Boolean('Chat', default=True)
    can_call = fields.Boolean('Voice Calls', default=True)
    can_video_call = fields.Boolean('Video Calls', default=True)


class KormiChatPolicy(models.AbstractModel):
    _name = 'kormi.chat.policy'
    _description = 'kormiDotHRM Chat Rules'

    # ── Who is asking ───────────────────────────────────────────────────────

    @api.model
    def _grant(self, user):
        return self.env['kormi.access.grant'].sudo()._resolve_for_user(user.id)

    @api.model
    def _config(self):
        return self.env['kormi.config'].sudo().get_singleton()

    # ── Checks (raise ChatDenied) ───────────────────────────────────────────

    @api.model
    def check_chat(self, user=None):
        user = user or self.env.user
        cfg = self._config()
        if not cfg.chat_enabled:
            raise ChatDenied('chat_disabled', 'Chat is turned off for this company.')
        if not user._is_internal():
            grant = self._grant(user)
            if not cfg.chat_portal_allowed or not grant or not grant.can_chat:
                raise ChatDenied('portal_not_allowed',
                                 'Your account is not allowed to use chat.')
        block = self.env['kormi.chat.block']._current(user.partner_id, 'chat')
        if block:
            raise ChatDenied('blocked', 'You are blocked from chat: %s' % block.reason,
                             reason=block.reason, until=block.until)
        return True

    @api.model
    def check_call(self, video=False, user=None):
        user = user or self.env.user
        cfg = self._config()
        if not cfg.chat_enabled:
            raise ChatDenied('chat_disabled', 'Chat and calls are turned off for this company.')
        if not cfg.call_audio_enabled and not (video and cfg.call_video_enabled):
            raise ChatDenied('calls_disabled', 'Calls are turned off for this company.')
        if video and not cfg.call_video_enabled:
            raise ChatDenied('video_disabled', 'Video calls are turned off for this company.')
        if not user._is_internal():
            grant = self._grant(user)
            if (not cfg.chat_portal_calls or not grant or not grant.can_call
                    or (video and not grant.can_video_call)):
                raise ChatDenied('portal_not_allowed',
                                 'Your account is not allowed to make %s calls.'
                                 % ('video' if video else 'voice'))
        block = self.env['kormi.chat.block']._current(user.partner_id, 'calls')
        if block:
            raise ChatDenied('blocked', 'You are blocked from calls: %s' % block.reason,
                             reason=block.reason, until=block.until)
        if not self._ice_configured():
            raise ChatDenied('ice_not_configured',
                             'Calls are not set up yet. Ask your administrator to '
                             'add a call server in kormiDotHRM settings.')
        return True

    @api.model
    def check_group_create(self, user=None):
        user = user or self.env.user
        self.check_chat(user)
        who = self._config().chat_group_creators
        if who == 'internal' and not user._is_internal():
            raise ChatDenied('group_not_allowed', 'Only internal users can create groups.')
        if who == 'managers' and not self._is_manager(user):
            raise ChatDenied('group_not_allowed', 'Only managers and HR can create groups.')
        return True

    @api.model
    def check_reachable(self, partners, user=None):
        """[partners] may be messaged by [user]: in their circle, not blocked."""
        user = user or self.env.user
        allowed = self.reachable_partner_ids(user)
        blocked = self.env['kormi.chat.block']._blocked_partner_ids('chat')
        for partner in partners:
            if partner.id in blocked:
                raise ChatDenied('recipient_blocked',
                                 '%s cannot receive messages right now.' % partner.name)
            if partner.id not in allowed:
                raise ChatDenied('not_reachable',
                                 'You cannot message %s.' % partner.name)
        return True

    # ── Helpers ─────────────────────────────────────────────────────────────

    @api.model
    def _ice_configured(self):
        if self.env['mail.ice.server'].sudo().search_count([]):
            return True
        return get_bool_param(self.env, 'mail.use_twilio_rtc_servers')

    @api.model
    def _is_manager(self, user):
        if not user._is_internal():
            grant = self._grant(user)
            return bool(grant and grant.is_manager)
        if any(user.has_group(x) for x in (
                'dotbd_kormi_hr.group_kormi_officer', 'hr.group_hr_user')):
            return True
        return bool(self.env['hr.employee'].sudo().search_count(
            [('parent_id.user_id', '=', user.id)]))

    @api.model
    def _portal_app_users(self, companies):
        """Portal users with a live app grant in [companies]."""
        cfg = self._config()
        if not cfg.chat_portal_allowed:
            return self.env['res.users']
        grants = self.env['kormi.access.grant'].sudo().search([
            ('company_id', 'in', companies.ids), ('can_chat', '=', True)])
        grants = grants.filtered(lambda g: not g.is_expired)
        return grants.user_id

    @api.model
    def reachable_users(self, user=None):
        """Everyone [user] may start a chat with (not themselves)."""
        user = user or self.env.user
        Users = self.env['res.users'].sudo()
        if user._is_internal():
            companies = user.company_ids
        else:
            grant = self._grant(user)
            companies = grant.company_id if grant else self.env['res.company']
        if not companies:
            return Users
        internal = Users.search([
            ('share', '=', False), ('company_ids', 'in', companies.ids)])
        internal = internal.filtered(lambda u: u._is_internal())
        people = (internal | self._portal_app_users(companies)) - user
        return people.filtered('active')

    @api.model
    def reachable_partner_ids(self, user=None):
        return set(self.reachable_users(user).partner_id.ids)

    @api.model
    def capabilities(self, user=None):
        """What the app should offer this person, with reasons for what it
        should not. Never raises."""
        user = user or self.env.user
        cfg = self._config()

        def reason(check, *args):
            try:
                check(*args, user=user)
                return None
            except ChatDenied as exc:
                return {'code': exc.code, 'message': str(exc.args[0])}

        chat = reason(self.check_chat)
        voice = reason(self.check_call, False)
        video = reason(self.check_call, True)
        group = reason(self.check_group_create)
        return {
            'chat': chat is None, 'chat_denied': chat,
            'voice': voice is None, 'voice_denied': voice,
            'video': video is None, 'video_denied': video,
            'create_group': group is None,
            'turn_configured': bool(self.env['mail.ice.server'].sudo().search_count(
                [('server_type', '=', 'turn')])),
            'max_file_mb': cfg.chat_max_file_mb,
            'attachments': {
                'images': cfg.chat_allow_images,
                'camera': cfg.chat_allow_camera,
                'documents': cfg.chat_allow_documents,
                'voice': cfg.chat_allow_voice,
                'gif': cfg.chat_allow_gif,
                'download': cfg.chat_allow_download,
            },
            'server_time': fields.Datetime.to_string(fields.Datetime.now()),
            # The websocket closes clients whose version differs from the
            # server's own, and the presence message changed shape after 18.
            'partner_id': user.partner_id.id,
            'bus_version': self._bus_version(),
            # Where the app's websocket starts reading. Odoo 20 answers a
            # subscribe from 0 with the whole day's history, so a phone
            # opening the app rang again for every call of the day.
            'bus_last_id': self.env['bus.bus'].sudo()._bus_last_id(),
            # Odoo 20's polls and favorite channels, where this Odoo has them;
            # starting a poll is for staff, as in Odoo.
            'polls': 'mail.poll' in self.env,
            'poll_create': 'mail.poll' in self.env and user._is_internal(),
            'favorites': 'is_favorite' in self.env['discuss.channel.member']._fields,
            'odoo_major': release.version_info[0],
        }

    @api.model
    def _bus_version(self):
        try:
            from odoo.addons.bus.websocket import WebsocketConnectionHandler
            return WebsocketConnectionHandler._VERSION
        except Exception:  # pragma: no cover - bus always present via mail
            return None
