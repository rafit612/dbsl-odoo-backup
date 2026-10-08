# -*- coding: utf-8 -*-
"""Chat and call pushes, sent after the transaction commits.

Everything goes data-only: the app draws the notification itself, so a
message can be grouped per chat and silenced by mute, and a call can ring
full screen. The title and body travel in the data for that.
"""
import logging
import re
import time

from odoo import api, fields, models
from odoo.http import request
from odoo.tools import hmac as odoo_hmac

from ..compat import message_text, public_base_url

_logger = logging.getLogger(__name__)

# Scope of the token on a caller's photo link (see ``_avatar_url``).
AVATAR_SCOPE = 'kormi.call.avatar'

# A call push older than this is dropped by Firebase instead of ringing a
# phone that comes back online after the caller gave up.
CALL_TTL = 45


class KormiChatPush(models.AbstractModel):
    _name = 'kormi.chat.push'
    _description = 'kormiDotHRM Chat Push'

    @api.model
    def _queue(self, users, data, ttl=None):
        """Send [data] to every phone of [users] once this transaction commits.

        After commit, because a push for a message that is then rolled back
        would announce something that does not exist; on a fresh cursor,
        because the request's own is closed by then.
        """
        user_ids = [u for u in set(users.ids) if u]
        if not user_ids:
            return
        dbname = self.env.cr.dbname
        data = {k: ('' if v is None else v) for k, v in data.items()}

        def send():
            from odoo.modules.registry import Registry
            try:
                with Registry(dbname).cursor() as cr:
                    env = api.Environment(cr, 1, {})
                    env['kormi.chat.push']._send_now(user_ids, data, ttl)
            except Exception:
                _logger.exception('kormi chat: push after commit failed')

        self.env.cr.postcommit.add(send)

    @api.model
    def _send_now(self, user_ids, data, ttl=None):
        config = self.env['kormi.config'].sudo().get_singleton()
        if not config._push_ready():
            return 0
        devices = self.env['kormi.device'].sudo().search([
            ('user_id', 'in', user_ids),
            ('revoked', '=', False),
            ('fcm_token', '!=', False),
        ])
        if not devices:
            return 0
        sent, dead = self.env['kormi.push'].send(
            devices.mapped('fcm_token'), data.get('title', ''),
            data.get('body', ''), data=data, data_only=True, ttl=ttl)
        if dead:
            devices.filtered(lambda d: d.fcm_token in dead).write({'fcm_token': False})
        return sent

    # ── What gets sent ──────────────────────────────────────────────────────

    @api.model
    def _message_preview(self, message):
        text = message_text(message.body)
        if text:
            return text[:180]
        polls = message.sudo()
        if 'started_poll_ids' in polls._fields and (polls.started_poll_ids or polls.ended_poll_ids):
            poll = polls.started_poll_ids[:1] or polls.ended_poll_ids[:1]
            return ('📊 Poll: %s' if polls.started_poll_ids else '📊 Poll ended: %s') % (
                poll.poll_question or '')[:160]
        atts = message.attachment_ids
        if not atts:
            return ''
        mime = atts[0].mimetype or ''
        if mime.startswith('image/'):
            return '📷 Photo'
        if mime.startswith('audio/'):
            return '🎤 Voice message'
        if mime.startswith('video/'):
            return '🎬 Video'
        return '📎 %s' % (atts[0].name or 'File')

    @api.model
    def _on_message(self, channel, message):
        """A new chat message: every member but the author, unless muted.

        Mentions: a person named in the message ("@Name") is told even in a
        muted chat, with "… mentioned you" — what they would not want to
        miss. "@everyone" reaches everyone who has not muted the chat,
        including those who only want mentions. In a channel (#general…),
        busy by nature, only people it mentions get a push, as in Odoo.
        """
        if channel.channel_type not in ('chat', 'group', 'channel'):
            return
        if message.message_type not in ('comment',):
            return
        body = str(message.body or '')
        named = {int(i) for i in re.findall(
            r'data-oe-id="(\d+)" data-oe-model="res.partner"', body)}
        everyone = 'o-discuss-mention' in body and '@everyone' in body
        # Mentions from code (partner_ids without a link in the text) count
        # too — but not with @everyone, which puts every member there.
        if not everyone:
            named |= set(message.partner_ids.ids)
        now = fields.Datetime.now()
        plain, mentioned = self.env['res.users'], self.env['res.users']
        for member in channel.sudo().channel_member_ids:
            partner = member.partner_id
            if not partner or partner == message.author_id:
                continue
            if partner.id in named:
                mentioned |= partner.user_ids
                continue
            if member.mute_until_dt and member.mute_until_dt > now:
                continue
            setting = getattr(member, 'custom_notifications', False)
            if setting == 'no_notif':
                continue
            if everyone:
                mentioned |= partner.user_ids
                continue
            if setting == 'mentions' or channel.channel_type == 'channel':
                continue
            plain |= partner.user_ids
        author = message.author_id.name or ''
        where = channel.name or 'Group'
        data = {
            'kind': 'chat_message',
            'body': self._message_preview(message),
            'channel_id': channel.id,
            'channel_type': channel.channel_type,
            'channel_name': channel.name or '',
            'message_id': message.id,
            'author_id': message.author_id.id,
            'author_name': author,
        }
        if plain:
            self._queue(plain, dict(data, title=author if channel.channel_type == 'chat'
                                    else '%s · %s' % (author, where)))
        if mentioned:
            self._queue(mentioned, dict(data, mention='1', title=(
                '%s mentioned you' % author if channel.channel_type == 'chat'
                else '%s mentioned you · %s' % (author, where))))

    @api.model
    def _avatar_url(self, partner):
        """A link to [partner]'s photo that works without a session.

        The ring is drawn by the phone's call screen, often from a push
        handled while the app is closed, so it cannot send the Odoo cookie.
        The token, signed with the database secret, opens this one photo
        and nothing else. The host comes from the request when there is
        one: behind a proxy that is the https address, while
        web.base.url may still say http, and the phone does not follow an
        http-to-https redirect for the picture.
        """
        if not partner:
            return ''
        base = public_base_url(partner) + '/'
        token = odoo_hmac(self.env(su=True), AVATAR_SCOPE, partner.id)
        return '%skormi/call/avatar/%s/%s' % (base, partner.id, token)

    @api.model
    def _on_call(self, channel, caller, members, video, call_id=0):
        users = members.partner_id.user_ids
        self._queue(users, {
            'kind': 'call_incoming',
            'title': caller.name or 'Call',
            'body': 'Incoming %s call' % ('video' if video else 'voice'),
            'channel_id': channel.id,
            'channel_type': channel.channel_type,
            'channel_name': channel.name or '',
            'caller_id': caller.id,
            'caller_name': caller.name or '',
            'caller_avatar': self._avatar_url(caller),
            'video': '1' if video else '0',
            'sent_at': str(int(time.time())),
            'call_id': str(call_id or 0),
        }, ttl=CALL_TTL)

    @api.model
    def _on_call_end(self, channel, partners, reason='ended', call_id=0):
        """Stop the ringing / end the call on phones whose socket is asleep."""
        self._queue(partners.user_ids, {
            'kind': 'call_ended',
            'title': '', 'body': '',
            'channel_id': channel.id,
            'reason': reason,
            'call_id': str(call_id or 0),
        }, ttl=CALL_TTL)
