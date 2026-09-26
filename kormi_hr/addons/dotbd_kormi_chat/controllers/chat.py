# -*- coding: utf-8 -*-
"""Chat API for the app: conversations, contacts, messages, files, receipts.

Portal users are not Discuss users in Odoo, so channel reads and writes run
with sudo — but only after the caller is checked to be a member of that
channel (``_member``) and allowed to chat (``kormi.chat.policy``). Nothing
here trusts an id from the phone without that check.
"""
import functools
import logging
import re

from markupsafe import Markup, escape

from odoo import fields, http, release
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from odoo.addons.dotbd_kormi_hr.controllers._compat import JSON, ok, err

from ..compat import (add_members, message_text, create_group, get_or_create_chat, im_status,
                      invitation_url, last_seen)
from ..models.chat_policy import ChatDenied

_logger = logging.getLogger(__name__)

API = '/kormi/api/v1/chat'
CHAT_TYPES = ('chat', 'group', 'channel')
KINDS = {'image': 'chat_allow_images', 'camera': 'chat_allow_camera',
         'document': 'chat_allow_documents', 'voice': 'chat_allow_voice',
         'gif': 'chat_allow_gif'}


VOICE_TYPES = {'m4a': 'audio/mp4', 'aac': 'audio/aac', 'mp3': 'audio/mpeg',
               'ogg': 'audio/ogg', 'oga': 'audio/ogg', 'opus': 'audio/ogg',
               'webm': 'audio/webm', 'wav': 'audio/wav'}


def _upload_mimetype(kind, file):
    """The type to store. The phone sends no content type (or
    application/octet-stream); left to guess from the bytes, Odoo files an
    .m4a voice note as video/mp4, and players then treat it as a video.
    Voice notes are audio by definition; anything else Odoo may guess."""
    given = (file.mimetype or '').lower()
    if kind == 'voice':
        ext = (file.filename or '').rsplit('.', 1)[-1].lower()
        if given.startswith('audio/'):
            return given
        return VOICE_TYPES.get(ext, 'audio/mp4')
    if not given or given == 'application/octet-stream':
        return None
    return given


def guarded(func):
    """Turn a refusal into the app's {success: false, error: code} shape."""
    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        try:
            return func(self, *args, **kwargs)
        except ChatDenied as exc:
            extra = {k: (fields.Datetime.to_string(v) if hasattr(v, 'isoformat') else v)
                     for k, v in exc.details.items() if v}
            return err(exc.code, str(exc.args[0]), **extra)
        except AccessError:
            return err('access_denied', 'You cannot do that.')
        except UserError as exc:
            return err('refused', str(exc.args[0]) if exc.args else 'Refused.')
    return wrapper


def utc(dt):
    """ISO time marked as UTC, so the phone never reads it as local."""
    return (dt.isoformat() + 'Z') if dt else None


class KormiChat(http.Controller):

    # ── Shared helpers ──────────────────────────────────────────────────────

    def _policy(self):
        return request.env['kormi.chat.policy']

    def _me(self):
        return request.env.user.partner_id

    def _member(self, channel_id):
        """The caller's membership of a chat or group, or ChatDenied."""
        member = request.env['discuss.channel.member'].sudo().search([
            ('channel_id', '=', int(channel_id or 0)),
            ('partner_id', '=', self._me().id),
        ], limit=1)
        if not member or member.channel_id.channel_type not in CHAT_TYPES:
            raise ChatDenied('not_found', 'This conversation does not exist.')
        return member

    def _avatar(self, partner):
        return '/web/image/res.partner/%d/avatar_128' % partner.id if partner else None

    def _person(self, partner, seen_by_user=None):
        user = partner.user_ids[:1]
        emp = user.employee_ids[:1] if user else request.env['hr.employee']
        return {
            'partner_id': partner.id,
            'user_id': user.id or None,
            'name': partner.name or '',
            'job': emp.job_title or emp.job_id.name or '',
            'department': emp.department_id.name or '',
            'department_id': emp.department_id.id or None,
            'im_status': im_status(partner),
            'last_seen': utc((seen_by_user or {}).get(user.id)) if user else None,
            'is_portal': bool(user) and not user._is_internal(),
            'avatar': self._avatar(partner),
        }

    def _last_message(self, channel):
        return request.env['mail.message'].sudo().search([
            ('model', '=', 'discuss.channel'), ('res_id', '=', channel.id),
            ('message_type', '=', 'comment'),
        ], limit=1, order='id desc')

    def _attachment(self, att):
        return {
            'id': att.id,
            'name': att.name or '',
            'mimetype': att.mimetype or '',
            'size': att.file_size or 0,
            'url': '%s/file/%d' % (API, att.id),
            'is_voice': bool(getattr(att, 'voice_ids', False)),
        }

    def _message(self, msg, me, states=None):
        mine = msg.author_id == me
        reactions = {}
        for r in msg.sudo().reaction_ids:
            row = reactions.setdefault(r.content, {'emoji': r.content, 'count': 0, 'mine': False})
            row['count'] += 1
            row['mine'] = row['mine'] or r.partner_id == me
        text = message_text(msg.body)
        parent = msg.parent_id
        return {
            'id': msg.id,
            'author_id': msg.author_id.id,
            'author_name': msg.author_id.name or '',
            'mine': mine,
            'text': text,
            'date': utc(msg.date),
            'attachments': [self._attachment(a) for a in msg.attachment_ids],
            'reactions': list(reactions.values()),
            # Who the text "@…" names (for highlighting; "me" by partner id).
            'mentions': [int(i) for i in re.findall(
                r'data-oe-id="(\d+)" data-oe-model="res.partner"', str(msg.body or ''))],
            'mention_names': re.findall(
                r'data-oe-model="res.partner"[^>]*>@([^<]+)</a>', str(msg.body or '')),
            'mention_all': 'o-discuss-mention' in str(msg.body or '') and '@everyone' in str(msg.body or ''),
            # Odoo 20 polls: the message that starts one, or the one that
            # announces its result when it ends.
            'poll': (self._poll(msg.sudo().started_poll_ids[:1] or msg.sudo().ended_poll_ids[:1])
                     if 'mail.poll' in request.env else None),
            'poll_result': bool('mail.poll' in request.env and msg.sudo().ended_poll_ids),
            'pinned': bool(msg.pinned_at),
            # Empty text and no files means deleted — except an Odoo 20 poll,
            # which Odoo posts with an empty body.
            'deleted': not text and not msg.attachment_ids and not (
                'started_poll_ids' in msg._fields
                and (msg.sudo().started_poll_ids or msg.sudo().ended_poll_ids)),
            'reply_to': {
                'id': parent.id,
                'author_name': parent.author_id.name or '',
                'text': message_text(parent.body)[:140],
            } if parent and parent.model == 'discuss.channel' else None,
            'state': (states or {}).get(msg.id) if mine else None,
        }

    def _states(self, channel, messages, me):
        """sent / delivered / seen for the caller's own messages: the lowest
        mark across the other members (in a group, seen means seen by all)."""
        others = channel.sudo().channel_member_ids.filtered(lambda m: m.partner_id != me)
        if not others:
            return {}
        delivered = request.env['kormi.chat.receipt']._by_partner(channel)
        seen_min = min((m.seen_message_id.id or 0) for m in others)
        deliv_min = min(max(delivered.get(m.partner_id.id, 0), m.seen_message_id.id or 0)
                        for m in others)
        out = {}
        for msg in messages:
            if msg.id <= seen_min:
                out[msg.id] = 'seen'
            elif msg.id <= deliv_min:
                out[msg.id] = 'delivered'
            else:
                out[msg.id] = 'sent'
        return out

    def _conversation(self, member, seen_by_user):
        channel = member.channel_id
        me = self._me()
        last = self._last_message(channel)
        other = channel.channel_member_ids.partner_id - me
        row = {
            'id': channel.id,
            'type': channel.channel_type,
            'name': channel.name or '',
            'unread': member.message_unread_counter,
            'muted_until': utc(member.mute_until_dt),
            # Odoo 20's favorite channels (the same star as on the web).
            'favorite': bool(getattr(member, 'is_favorite', False)),
            'last_message': self._message(last, me, self._states(channel, last, me))
            if last else None,
            'last_activity': utc(last.date if last else channel.create_date),
            'call_active': bool(channel.rtc_session_ids),
            'call_count': len(channel.rtc_session_ids),
        }
        recording = request.env['kormi.call.recording']._active_for(channel)
        row['recording'] = {'id': recording.id, 'by': recording.recorder_id.name or ''} \
            if recording else None
        if channel.channel_type == 'chat':
            partner = other[:1]
            row['name'] = partner.name or row['name']
            row['peer'] = self._person(partner, seen_by_user) if partner else None
            row['avatar'] = self._avatar(partner)
        else:
            row['member_count'] = len(channel.channel_member_ids)
            row['avatar'] = '/web/image/discuss.channel/%d/avatar_128' % channel.id
            row['invite_url'] = invitation_url(channel)
            row['is_meeting'] = bool(channel.kormi_meeting)
            row['meeting_at'] = utc(channel.kormi_meeting_at)
            row['meeting_minutes'] = channel.kormi_meeting_minutes or 0
            row['can_leave'] = True
        return row

    def _broadcast_receipt(self, channel, partner, delivered=None, seen=None):
        payload = {'partner_id': partner.id}
        if delivered:
            payload['delivered_message_id'] = delivered
        if seen:
            payload['seen_message_id'] = seen
        channel.sudo()._kormi_notify('kormi.chat/receipt', payload)

    def _broadcast_update(self, channel, msg):
        """An existing message changed (edited, deleted, pinned, reacted)."""
        channel.sudo()._kormi_notify('kormi.chat/message', {
            'message_id': msg.id, 'author_id': msg.author_id.id, 'updated': True})

    # ── Settings and people ─────────────────────────────────────────────────

    @http.route(API + '/settings', type=JSON, auth='user')
    def settings(self, **kw):
        return ok(self._policy().capabilities())

    @http.route(API + '/contacts', type=JSON, auth='user')
    @guarded
    def contacts(self, search='', limit=200, offset=0, **kw):
        self._policy().check_chat()
        users = self._policy().reachable_users()
        blocked = request.env['kormi.chat.block']._blocked_partner_ids('chat')
        users = users.filtered(lambda u: u.partner_id.id not in blocked)
        if search:
            needle = search.strip().lower()
            users = users.filtered(lambda u: needle in (u.name or '').lower()
                                   or needle in (u.login or '').lower())
        users = users.sorted(lambda u: (u.name or '').lower())
        total = len(users)
        page = users[int(offset or 0):int(offset or 0) + min(int(limit or 200), 500)]
        seen = last_seen(request.env, page)
        return ok({'contacts': [self._person(u.partner_id, seen) for u in page],
                   'total': total})

    # ── Conversations ───────────────────────────────────────────────────────

    @http.route(API + '/conversations', type=JSON, auth='user')
    @guarded
    def conversations(self, limit=50, offset=0, **kw):
        self._policy().check_chat()
        members = request.env['discuss.channel.member'].sudo().search([
            ('partner_id', '=', self._me().id),
            ('channel_id.channel_type', 'in', CHAT_TYPES),
        ])
        users = members.channel_id.channel_member_ids.partner_id.user_ids
        seen = last_seen(request.env, users)
        rows = [self._conversation(m, seen) for m in members]
        # A chat nobody has written in yet only appears once it has a message
        # or is a group someone made.
        rows = [r for r in rows if r['last_message'] or r['type'] in ('group', 'channel')]
        rows.sort(key=lambda r: r['last_activity'] or '', reverse=True)
        start = int(offset or 0)
        page = rows[start:start + min(int(limit or 50), 200)]
        return ok({'conversations': page, 'total': len(rows),
                   'unread_total': sum(r['unread'] for r in rows)})

    @http.route(API + '/open', type=JSON, auth='user')
    @guarded
    def open_chat(self, partner_id=None, **kw):
        policy = self._policy()
        policy.check_chat()
        partner = request.env['res.partner'].sudo().browse(int(partner_id or 0)).exists()
        if not partner:
            return err('not_found', 'This person does not exist.')
        policy.check_reachable(partner)
        channel = get_or_create_chat(request.env['discuss.channel'].sudo().env, [partner.id])
        member = self._member(channel.id)
        return ok(self._conversation(member, last_seen(request.env, partner.user_ids)))

    @http.route(API + '/group/create', type=JSON, auth='user')
    @guarded
    def create_group(self, name='', partner_ids=None, **kw):
        policy = self._policy()
        policy.check_group_create()
        partners = request.env['res.partner'].sudo().browse(
            [int(p) for p in partner_ids or []]).exists() - self._me()
        if not partners:
            return err('no_members', 'Pick at least one person for the group.')
        policy.check_reachable(partners)
        channel = create_group(request.env['discuss.channel'].sudo().env, partners,
                               name=(name or '').strip()[:80])
        return ok(self._conversation(self._member(channel.id), {}))

    @http.route(API + '/group/members', type=JSON, auth='user')
    @guarded
    def group_members(self, channel_id=None, **kw):
        member = self._member(channel_id)
        partners = member.channel_id.channel_member_ids.partner_id
        seen = last_seen(request.env, partners.user_ids)
        return ok({'members': [self._person(p, seen) for p in partners]})

    @http.route(API + '/group/add', type=JSON, auth='user')
    @guarded
    def group_add(self, channel_id=None, partner_ids=None, ring=False, **kw):
        """Add people to a group, channel or meeting; [ring] also calls them
        into its call when one is going on (Odoo's "Invite to call")."""
        member = self._member(channel_id)
        channel = member.channel_id
        if channel.channel_type == 'chat':
            return err('refused', 'Make a group to add more people.')
        wanted = request.env['res.partner'].sudo().browse(
            [int(p) for p in partner_ids or []]).exists() - self._me()
        new = wanted - channel.sudo().channel_member_ids.partner_id
        if new:
            self._policy().check_reachable(new)
            add_members(channel.with_user(request.env.user).sudo(), new)
        if ring and member.rtc_session_ids and wanted:
            invite = channel.sudo().channel_member_ids.filtered(
                lambda m: m.partner_id in wanted and not m.rtc_session_ids)
            if invite:
                member.with_user(request.env.user).sudo()._rtc_invite_members(
                    member_ids=invite.ids)
        return ok(self._conversation(self._member(channel.id), {}))

    @http.route(API + '/leave', type=JSON, auth='user')
    @guarded
    def leave_conversation(self, channel_id=None, **kw):
        """Leave a group or channel for good (Odoo's "Leave Conversation").
        Not named `leave`: KormiCall subclasses this controller and its own
        `leave` (a call) would hide this route."""
        member = self._member(channel_id)
        channel = member.channel_id
        if channel.channel_type == 'chat':
            return err('refused', 'A one-to-one chat cannot be left.')
        channel.with_user(request.env.user).sudo().action_unfollow()
        return ok({'left': True})

    # ── Meetings ────────────────────────────────────────────────────────────

    def _meeting_name(self, name, when=None):
        name = (name or '').strip()[:80]
        if name:
            return name
        local = fields.Datetime.context_timestamp(request.env.user, when or fields.Datetime.now())
        return 'Meeting, %s' % local.strftime('%b %d').replace(' 0', ' ')

    def _new_meeting(self, name, partner_ids, when=None, minutes=0):
        policy = self._policy()
        policy.check_group_create()
        partners = request.env['res.partner'].sudo().browse(
            [int(p) for p in partner_ids or []]).exists() - self._me()
        if partners:
            policy.check_reachable(partners)
        channel = create_group(request.env['discuss.channel'].sudo().env, partners,
                               name=self._meeting_name(name, when))
        channel.sudo().write({
            'kormi_meeting': True,
            'kormi_meeting_at': when or fields.Datetime.now(),
            'kormi_meeting_minutes': int(minutes or 0),
            # Started now: nothing to remind anyone of.
            'kormi_meeting_reminded': 0 if when else 2,
        })
        return channel

    @http.route(API + '/meeting/start', type=JSON, auth='user')
    @guarded
    def meeting_start(self, name='', partner_ids=None, **kw):
        """Start now: a meeting group the app then opens a video call in.
        Anyone can be added later, or join with its invite link."""
        channel = self._new_meeting(name, partner_ids)
        return ok(self._conversation(self._member(channel.id), {}))

    @http.route(API + '/meeting/schedule', type=JSON, auth='user')
    @guarded
    def meeting_schedule(self, name='', start=None, minutes=30, partner_ids=None,
                         description='', utc_offset=None, **kw):
        """Schedule for later: the meeting group, plus a Calendar event with
        the invite link when Calendar is installed (it sends Odoo's usual
        invitations and reminders)."""
        when = fields.Datetime.to_datetime((start or '').replace('T', ' ').rstrip('Z')[:19])
        if not when:
            return err('invalid', 'Pick a date and time.')
        minutes = max(5, min(int(minutes or 30), 24 * 60))
        channel = self._new_meeting(name, partner_ids, when, minutes)
        if utc_offset not in (None, ''):
            channel.sudo().kormi_meeting_utc_offset = max(-14 * 60, min(14 * 60, int(utc_offset)))
        link = invitation_url(channel)
        event_id = 0
        if 'calendar.event' in request.env:
            from datetime import timedelta
            partners = channel.sudo().channel_member_ids.partner_id
            event = request.env['calendar.event'].sudo().with_context(
                mail_notrack=True).create({
                    'name': channel.name,
                    'start': when,
                    'stop': when + timedelta(minutes=minutes),
                    'user_id': request.env.user.id,
                    'partner_ids': [(6, 0, partners.ids)],
                    'location': link,
                    'description': Markup('<p>%s</p><p><a href="%s">%s</a></p>') % (
                        description or '', link, 'Join the meeting'),
                })
            event_id = event.id
            channel.sudo().kormi_event_id = event_id
        # Said in the meeting's own chat: everyone invited gets it as a
        # notification now, and finds the time and link there later.
        channel.sudo().message_post(
            body=Markup('<p>%s</p><p>%s</p>') % (
                '📅 Meeting on %s (%d min). You will be reminded 10 minutes before.'
                % (channel.sudo()._kormi_local_time(when), minutes),
                description or ''),
            message_type='comment', subtype_xmlid='mail.mt_comment',
            author_id=self._me().id, partner_ids=[])
        row = self._conversation(self._member(channel.id), {})
        row['event_id'] = event_id or None
        return ok(row)

    @http.route(API + '/meetings', type=JSON, auth='user')
    @guarded
    def meetings(self, **kw):
        """The caller's meetings: going on now, coming up, and the last week."""
        from datetime import timedelta
        self._policy().check_chat()
        now = fields.Datetime.now()
        members = request.env['discuss.channel.member'].sudo().search([
            ('partner_id', '=', self._me().id),
            ('channel_id.kormi_meeting', '=', True),
            ('channel_id.kormi_meeting_at', '>=', now - timedelta(days=7)),
        ])
        rows = [self._conversation(m, {}) for m in members]
        live = [r for r in rows if r['call_active']]
        upcoming = sorted((r for r in rows if not r['call_active']
                           and (r['meeting_at'] or '') >= utc(now)),
                          key=lambda r: r['meeting_at'] or '')
        past = sorted((r for r in rows if not r['call_active']
                       and (r['meeting_at'] or '') < utc(now)),
                      key=lambda r: r['meeting_at'] or '', reverse=True)
        return ok({'live': live, 'upcoming': upcoming, 'recent': past})

    # ── Messages ────────────────────────────────────────────────────────────

    @http.route(API + '/messages', type=JSON, auth='user')
    @guarded
    def messages(self, channel_id=None, before_id=None, after_id=None, limit=30, **kw):
        self._policy().check_chat()
        member = self._member(channel_id)
        channel = member.channel_id
        domain = [('model', '=', 'discuss.channel'), ('res_id', '=', channel.id),
                  ('message_type', '=', 'comment')]
        if before_id:
            domain.append(('id', '<', int(before_id)))
        if after_id:
            domain.append(('id', '>', int(after_id)))
        msgs = request.env['mail.message'].sudo().search(
            domain, limit=min(int(limit or 30), 100), order='id desc')
        me = self._me()
        states = self._states(channel, msgs, me)
        return ok({
            'messages': [self._message(m, me, states) for m in msgs],
            'has_more': len(msgs) >= min(int(limit or 30), 100),
            'pinned_count': request.env['mail.message'].sudo().search_count(
                domain[:3] + [('pinned_at', '!=', False)]),
        })

    @http.route(API + '/pinned', type=JSON, auth='user')
    @guarded
    def pinned(self, channel_id=None, **kw):
        member = self._member(channel_id)
        msgs = request.env['mail.message'].sudo().search([
            ('model', '=', 'discuss.channel'), ('res_id', '=', member.channel_id.id),
            ('pinned_at', '!=', False)], order='pinned_at desc')
        me = self._me()
        return ok({'messages': [self._message(m, me) for m in msgs]})

    @http.route(API + '/send', type=JSON, auth='user', methods=['POST'])
    @guarded
    def send(self, channel_id=None, text='', attachment_ids=None, reply_to=None,
             mention_ids=None, mention_all=False, **kw):
        self._policy().check_chat()
        member = self._member(channel_id)
        channel = member.channel_id.sudo()
        # One-to-one: the other person may have been blocked since the chat
        # was opened.
        if channel.channel_type == 'chat':
            self._policy().check_reachable(channel.channel_member_ids.partner_id - self._me())
        text = (text or '').strip()
        atts = request.env['ir.attachment'].sudo().browse(
            [int(a) for a in attachment_ids or []]).exists()
        # Only files this person just uploaded to this very chat.
        atts = atts.filtered(lambda a: a.res_model == 'discuss.channel'
                             and a.res_id == channel.id and a.create_uid == request.env.user)
        if not text and not atts:
            return err('empty', 'Nothing to send.')
        # @mentions: only people in this conversation; @everyone only where
        # there is an "everyone" (groups and channels).
        members = channel.channel_member_ids.partner_id
        mentioned = members.browse([int(p) for p in mention_ids or []]) & members
        mentioned -= self._me()
        mention_all = bool(mention_all) and channel.channel_type != 'chat'
        body = self._body_with_mentions(text, mentioned, mention_all) if text else ''
        parent = None
        if reply_to:
            parent = request.env['mail.message'].sudo().browse(int(reply_to)).exists()
            if not parent or parent.model != 'discuss.channel' or parent.res_id != channel.id:
                parent = None
        extra = {'special_mentions': ['everyone']} if mention_all else {}
        msg = channel.message_post(
            body=body, message_type='comment', subtype_xmlid='mail.mt_comment',
            author_id=self._me().id, attachment_ids=atts.ids,
            # Always passed: Odoo 18 adds @everyone to this list and fails
            # without it.
            partner_ids=mentioned.ids,
            parent_id=parent.id if parent else False, **extra)
        # The sender has obviously seen what they just sent.
        member._mark_as_read(msg.id)
        return ok(self._message(msg, self._me(), {msg.id: 'sent'}))

    @staticmethod
    def _body_with_mentions(text, mentioned, mention_all):
        """The message as Odoo's own composer writes it: each "@Name" of a
        mentioned person becomes Odoo's mention link, so Odoo web shows it
        as a mention and the app can highlight it."""
        partner_url = '/web#model=res.partner&id=%s' if release.version_info[0] < 19 \
            else '/odoo/res.partner/%s'
        links = {}
        for partner in mentioned.sorted(lambda p: -len(p.name or '')):
            if partner.name:
                links['@' + partner.name] = Markup(
                    '<a href="%s" class="o_mail_redirect" data-oe-id="%s" data-oe-model="res.partner" '
                    'target="_blank" contenteditable="false">@%s</a>'
                ) % (partner_url % partner.id, partner.id, partner.name)
        if mention_all:
            links['@everyone'] = Markup('<a class="o-discuss-mention" contenteditable="false">@everyone</a>')

        def line_html(line):
            out, i = Markup(''), 0
            while i < len(line):
                hit = next((t for t in links if line.startswith(t, i)), None)
                if hit:
                    out += links[hit]
                    i += len(hit)
                else:
                    out += escape(line[i])
                    i += 1
            return out

        return Markup('<p>%s</p>') % Markup('<br/>').join(line_html(l) for l in text.split('\n'))

    def _poll(self, poll):
        """An Odoo 20 poll as the app draws it (None without one)."""
        if not poll:
            return None
        uid = request.env.uid
        options, total = [], 0
        for option in poll.option_ids.sorted('id'):
            votes = len(option.vote_ids)
            total += votes
            options.append({
                'id': option.id,
                'label': option.option_label or '',
                'emoji': option.option_emoji or '',
                'votes': votes,
                'mine': any(v.user_id.id == uid for v in option.vote_ids),
            })
        for option in options:
            option['percent'] = round(100 * option['votes'] / total) if total else 0
        ended = bool(poll.end_message_id) or bool(
            poll.poll_end_dt and poll.poll_end_dt <= fields.Datetime.now())
        return {
            'id': poll.id,
            'question': poll.poll_question or '',
            'multiple': bool(poll.allow_multiple_options),
            'ends_at': utc(poll.poll_end_dt),
            'ended': ended,
            'total_votes': total,
            'voters': len(poll.option_ids.vote_ids.user_id),
            'options': options,
            'can_end': not ended and (poll.create_uid.id == uid or request.env.user._is_admin()),
        }

    def _poll_for(self, poll_id):
        """The poll, if it is in a conversation this person belongs to."""
        if 'mail.poll' not in request.env:
            raise ChatDenied('not_supported', 'Polls need Odoo 20.')
        poll = request.env['mail.poll'].sudo().browse(int(poll_id or 0)).exists()
        start = poll.start_message_id
        if not poll or start.model != 'discuss.channel':
            raise ChatDenied('not_found', 'This poll does not exist.')
        member = self._member(start.res_id)
        return poll, member

    def _poll_changed(self, poll, member):
        # Everyone in the chat sees the new counts live.
        member.channel_id.sudo()._kormi_notify('kormi.chat/poll', {
            'message_id': poll.start_message_id.id,
        })

    @http.route(API + '/message', type=JSON, auth='user')
    @guarded
    def message_one(self, channel_id=None, message_id=None, **kw):
        """One message as it is now (a poll's counts after a vote)."""
        member, msg = self._own_message(channel_id, message_id)
        channel = member.channel_id
        return ok(self._message(msg, self._me(), self._states(channel, msg, self._me())))

    @http.route(API + '/poll/create', type=JSON, auth='user', methods=['POST'])
    @guarded
    def poll_create(self, channel_id=None, question='', options=None, minutes=1440,
                    multiple=False, **kw):
        """A poll in a conversation, as Odoo 20's own "Create a poll"."""
        self._policy().check_chat()
        if 'mail.poll' not in request.env:
            return err('not_supported', 'Polls need Odoo 20.')
        if not request.env.user._is_internal():
            return err('portal_not_allowed', 'Only staff can start polls.')
        member = self._member(channel_id)
        question = (question or '').strip()[:300]
        labels = [str(o).strip()[:100] for o in (options or []) if str(o).strip()]
        if not question or len(labels) < 2:
            return err('invalid', 'A poll needs a question and at least two options.')
        from datetime import timedelta
        from odoo.fields import Command
        minutes = max(5, min(int(minutes or 1440), 30 * 24 * 60))
        end = fields.Datetime.now() + timedelta(minutes=minutes)
        channel = member.channel_id
        message = channel.with_context(mail_create_poll_values={
            'allow_multiple_options': bool(multiple),
            'option_ids': [Command.create({'option_label': label}) for label in labels[:10]],
            'poll_end_dt': end,
            'poll_question': question,
        }).message_post(body='', message_type='comment', subtype_xmlid='mail.mt_comment',
                        author_id=self._me().id)
        cron = request.env.ref('mail.ir_cron_mail_end_polls', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger(end)
        member._mark_as_read(message.id)
        return ok(self._message(message, self._me(), {message.id: 'sent'}))

    @http.route(API + '/poll/vote', type=JSON, auth='user', methods=['POST'])
    @guarded
    def poll_vote(self, poll_id=None, option_ids=None, **kw):
        """Vote, or change the vote (an empty choice takes it back)."""
        poll, member = self._poll_for(poll_id)
        if self._poll(poll)['ended']:
            return err('poll_ended', 'This poll has ended.')
        wanted = poll.option_ids.filtered(lambda o: o.id in [int(i) for i in option_ids or []])
        if len(wanted) > 1 and not poll.allow_multiple_options:
            wanted = wanted[:1]
        uid = request.env.uid
        poll.option_ids.vote_ids.filtered(lambda v: v.user_id.id == uid).unlink()
        if wanted:
            request.env['mail.poll.vote'].sudo().create(
                [{'option_id': option.id, 'user_id': uid} for option in wanted])
        self._poll_changed(poll, member)
        return ok(self._poll(poll))

    @http.route(API + '/poll/end', type=JSON, auth='user', methods=['POST'])
    @guarded
    def poll_end(self, poll_id=None, **kw):
        poll, member = self._poll_for(poll_id)
        if not self._poll(poll)['can_end']:
            return err('not_yours', 'Only the person who started the poll can end it.')
        poll._end_and_notify()
        self._poll_changed(poll, member)
        return ok(self._poll(poll))

    @http.route(API + '/favorite', type=JSON, auth='user', methods=['POST'])
    @guarded
    def favorite(self, channel_id=None, on=True, **kw):
        """Star a conversation (Odoo 20's favorite channels; the web shares it)."""
        member = self._member(channel_id)
        if 'is_favorite' not in member._fields:
            return err('not_supported', 'Favorites need Odoo 20.')
        member.sudo().is_favorite = bool(on)
        return ok({'channel_id': member.channel_id.id, 'favorite': bool(on)})

    def _own_message(self, channel_id, message_id):
        member = self._member(channel_id)
        msg = request.env['mail.message'].sudo().browse(int(message_id or 0)).exists()
        if not msg or msg.model != 'discuss.channel' or msg.res_id != member.channel_id.id:
            raise ChatDenied('not_found', 'This message does not exist.')
        return member, msg

    @http.route(API + '/edit', type=JSON, auth='user', methods=['POST'])
    @guarded
    def edit(self, channel_id=None, message_id=None, text='', **kw):
        self._policy().check_chat()
        member, msg = self._own_message(channel_id, message_id)
        if msg.author_id != self._me():
            return err('not_yours', 'You can only edit your own messages.')
        text = (text or '').strip()
        if not text:
            return err('empty', 'A message cannot be empty; delete it instead.')
        body = Markup('<p>%s</p>') % Markup('<br/>').join(
            escape(line) for line in text.split('\n'))
        member.channel_id.sudo()._message_update_content(msg, body=body)
        self._broadcast_update(member.channel_id, msg)
        return ok(self._message(msg, self._me()))

    @http.route(API + '/delete', type=JSON, auth='user', methods=['POST'])
    @guarded
    def delete(self, channel_id=None, message_id=None, **kw):
        member, msg = self._own_message(channel_id, message_id)
        if msg.author_id != self._me():
            return err('not_yours', 'You can only delete your own messages.')
        # Odoo's own delete: the message stays as "deleted", its text and
        # files go.
        member.channel_id.sudo()._message_update_content(msg, body='', attachment_ids=[])
        self._broadcast_update(member.channel_id, msg)
        return ok({'id': msg.id, 'deleted': True})

    @http.route(API + '/pin', type=JSON, auth='user', methods=['POST'])
    @guarded
    def pin(self, channel_id=None, message_id=None, pinned=True, **kw):
        self._policy().check_chat()
        member, msg = self._own_message(channel_id, message_id)
        member.channel_id.sudo().set_message_pin(msg.id, bool(pinned))
        self._broadcast_update(member.channel_id, msg)
        return ok({'id': msg.id, 'pinned': bool(pinned)})

    @http.route(API + '/react', type=JSON, auth='user', methods=['POST'])
    @guarded
    def react(self, channel_id=None, message_id=None, emoji='', add=True, **kw):
        self._policy().check_chat()
        member, msg = self._own_message(channel_id, message_id)
        if not emoji or len(emoji) > 16:
            return err('bad_emoji', 'Pick an emoji.')
        msg.sudo()._message_reaction(
            emoji, 'add' if add else 'remove', self._me(), request.env['mail.guest'])
        self._broadcast_update(member.channel_id, msg)
        return ok(self._message(msg, self._me()))

    # ── Receipts, typing, mute ──────────────────────────────────────────────

    @http.route(API + '/delivered', type=JSON, auth='user', methods=['POST'])
    @guarded
    def delivered(self, channel_id=None, message_id=None, **kw):
        member = self._member(channel_id)
        if request.env['kormi.chat.receipt'].sudo()._mark(
                member.channel_id, self._me(), message_id):
            self._broadcast_receipt(member.channel_id, self._me(), delivered=int(message_id))
        return ok({})

    @http.route(API + '/seen', type=JSON, auth='user', methods=['POST'])
    @guarded
    def seen(self, channel_id=None, message_id=None, **kw):
        member = self._member(channel_id)
        channel = member.channel_id
        last = int(message_id or 0) or self._last_message(channel).id
        if last:
            member._mark_as_read(last)
            request.env['kormi.chat.receipt'].sudo()._mark(channel, self._me(), last)
            self._broadcast_receipt(channel, self._me(), delivered=last, seen=last)
        return ok({'unread': 0})

    @http.route(API + '/typing', type=JSON, auth='user', methods=['POST'])
    @guarded
    def typing(self, channel_id=None, is_typing=True, **kw):
        member = self._member(channel_id)
        member._notify_typing(bool(is_typing))
        channel = member.channel_id
        channel.sudo()._kormi_notify('kormi.chat/typing', {
            'partner_id': self._me().id, 'name': self._me().name or '',
            'is_typing': bool(is_typing),
        }, partners=channel.channel_member_ids.partner_id - self._me())
        return ok({})

    @http.route(API + '/mute', type=JSON, auth='user', methods=['POST'])
    @guarded
    def mute(self, channel_id=None, minutes=None, **kw):
        """minutes: any positive length (the app offers Odoo's own 15 min,
        1 h, 3 h, 8 h, 24 h), -1 (until turned back on), 0 or None (unmute)."""
        member = self._member(channel_id)
        minutes = int(minutes or 0)
        if minutes == 0:
            until = False
        elif minutes < 0:
            until = fields.Datetime.to_datetime('9999-12-31 00:00:00')
        else:
            from datetime import timedelta
            until = fields.Datetime.now() + timedelta(minutes=minutes)
        member.write({'mute_until_dt': until})
        return ok({'muted_until': utc(member.mute_until_dt)})

    # ── Files ───────────────────────────────────────────────────────────────

    @http.route(API + '/upload', type='http', auth='user', methods=['POST'], csrf=False)
    def upload(self, channel_id=None, kind='document', file=None, **kw):
        def reply(payload, status=200):
            return request.make_json_response(payload, status=status)
        try:
            policy = self._policy()
            policy.check_chat()
            member = self._member(channel_id)
            cfg = policy._config()
            if kind not in KINDS or not cfg[KINDS[kind]]:
                raise ChatDenied('file_type_not_allowed',
                                 'Your company does not allow sending this kind of file.')
            if file is None:
                return reply(err('no_file', 'No file was sent.'), 400)
            data = file.read()
            limit = cfg.chat_max_file_mb * 1024 * 1024
            if limit and len(data) > limit:
                raise ChatDenied('file_too_large',
                                 'Files can be at most %d MB.' % cfg.chat_max_file_mb,
                                 limit_mb=cfg.chat_max_file_mb)
            att = request.env['ir.attachment'].sudo().create({
                'name': file.filename or 'file',
                # 'raw', not 'datas': Odoo 20 silently stores nothing for datas.
                'raw': data,
                'mimetype': _upload_mimetype(kind, file),
                'res_model': 'discuss.channel',
                'res_id': member.channel_id.id,
            })
            if kind == 'voice' and hasattr(att, '_set_voice_metadata'):
                att._set_voice_metadata()
            return reply(ok(self._attachment(att)))
        except ChatDenied as exc:
            return reply(err(exc.code, str(exc.args[0]), **exc.details), 403)

    @http.route(API + '/file/<int:attachment_id>', type='http', auth='user')
    def file(self, attachment_id, download=None, **kw):
        att = request.env['ir.attachment'].sudo().browse(attachment_id).exists()
        if not att or att.res_model != 'discuss.channel':
            return request.not_found()
        try:
            self._member(att.res_id)
        except ChatDenied:
            return request.not_found()
        cfg = self._policy()._config()
        as_attachment = bool(download) and cfg.chat_allow_download
        stream = request.env['ir.binary']._get_stream_from(att)
        return stream.get_response(as_attachment=as_attachment)
