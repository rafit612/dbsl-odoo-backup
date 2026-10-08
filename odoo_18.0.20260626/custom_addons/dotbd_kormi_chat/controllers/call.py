# -*- coding: utf-8 -*-
"""Voice and video calls on Odoo's own RTC sessions.

The app joins through these routes rather than Odoo's /mail/rtc/* ones
because Odoo's answers are shaped differently on 18, 19 and 20 (the "Store"
format changed); these return the same small dict everywhere. Signalling
(offer / answer / ICE candidates) still goes through Odoo's peer
notifications, so a phone and Odoo's web Discuss can call each other.

``ping`` is the heartbeat: Odoo drops a session after 75 s of silence, and
the app learns from the answer whether the other side is still there, even
when its websocket was asleep.
"""
import json

from odoo import fields, http
from odoo.http import request
from odoo.tools import consteq, hmac as odoo_hmac

from odoo.addons.dotbd_kormi_hr.controllers._compat import JSON, err, ok

from ..compat import rtc_leave
from ..models.chat_policy import ChatDenied
from .chat import API, KormiChat, guarded, utc


class KormiCall(KormiChat):

    def _sessions(self, channel):
        return [{
            'id': s.id,
            'partner_id': s.channel_member_id.partner_id.id,
            'name': s.channel_member_id.partner_id.name or '',
            'camera': bool(s.is_camera_on),
            'muted': bool(s.is_muted),
        } for s in channel.sudo().rtc_session_ids]

    def _call_state(self, member):
        channel = member.channel_id
        mine = member.rtc_session_ids[:1]
        log = request.env['kormi.call.log'].sudo()._open_for(channel)
        return {
            'channel_id': channel.id,
            'session_id': mine.id or None,
            'sessions': self._sessions(channel),
            'ice_servers': request.env['mail.ice.server'].sudo()._get_ice_servers() or [],
            'log_id': log.id or None,
            'state': log.state or 'ended',
            'video': bool(log.video),
        }

    def _join(self, channel_id, video):
        member = self._member(channel_id)
        channel = member.channel_id
        policy = self._policy()
        policy.check_call(video=bool(video))
        if channel.channel_type == 'chat':
            policy.check_reachable(channel.channel_member_ids.partner_id - self._me())
        member._rtc_join_call(camera=bool(video))
        return ok(self._call_state(member))

    @http.route(API + '/call/start', type=JSON, auth='user', methods=['POST'])
    @guarded
    def start(self, channel_id=None, video=False, **kw):
        """Call someone. Calling a person who is calling you right now
        connects the two (Odoo joins the existing call). Calling a person
        who is on another call refuses at once with who is busy, instead of
        ringing a phone that will not ring."""
        member = self._member(channel_id)
        channel = member.channel_id.sudo()
        busy = member._kormi_busy_elsewhere()
        if busy:
            # They will not hear it ring, so they see it afterwards in Calls.
            request.env['kormi.call.log'].sudo().create({
                'channel_id': channel.id,
                'caller_partner_id': member.partner_id.id,
                'participant_ids': [(4, member.partner_id.id)],
                'video': bool(video),
                'state': 'missed',
                'end_dt': fields.Datetime.now(),
            })
            return err('callee_busy', '%s is on another call.' % (busy.name or 'They'))
        return self._join(channel_id, video)

    @http.route(API + '/call/join', type=JSON, auth='user', methods=['POST'])
    @guarded
    def join(self, channel_id=None, video=False, **kw):
        """Answer or rejoin a call that is going on. Never starts one: a late
        "accept" from a stale ring (the call already over) used to start a
        new call from the answering phone, ringing the caller back."""
        member = self._member(channel_id)
        channel = member.channel_id.sudo()
        channel.rtc_session_ids._delete_inactive_rtc_sessions()
        if not (channel.rtc_session_ids - member.rtc_session_ids):
            return err('call_ended', 'This call has already ended.')
        # Already in it (a second "accept" for the same ring, sent within a
        # moment of the first): hand back the session we have. Joining again
        # made Odoo delete that session and start another, and the phone —
        # still holding the first — hung up two seconds into the call.
        if member.rtc_session_ids:
            return ok(self._call_state(member))
        return self._join(channel_id, video)

    @http.route(API + '/call/decline', type=JSON, auth='user', methods=['POST'])
    @guarded
    def decline(self, channel_id=None, **kw):
        member = self._member(channel_id)
        member.channel_id.sudo()._rtc_cancel_invitations(member_ids=member.ids)
        return ok({'channel_id': member.channel_id.id})

    @http.route(API + '/call/upgrade', type=JSON, auth='user', methods=['POST'])
    @guarded
    def upgrade(self, channel_id=None, partner_ids=None, **kw):
        """Add people to a one-to-one call. Odoo allows no third person in a
        direct chat, so the call moves into a new group of everyone: this
        phone joins the group's call, the other person is told to move
        (their app joins without ringing), the new people are rung, and the
        one-to-one call ends without a "call ended" on either side.
        """
        member = self._member(channel_id)
        chat = member.channel_id.sudo()
        if chat.channel_type != 'chat':
            return err('refused', 'Use "Add people" in a group call.')
        if not member.rtc_session_ids:
            return err('call_ended', 'This call has already ended.')
        in_call = chat.rtc_session_ids.channel_member_id.partner_id - self._me()
        added = request.env['res.partner'].sudo().browse(
            [int(p) for p in partner_ids or []]).exists() - self._me() - in_call
        if not added:
            return err('no_members', 'Pick at least one person to add.')
        everyone = chat.channel_member_ids.partner_id | added
        name = ', '.join((everyone.sorted('name')).mapped('name'))[:80]
        made = self.create_group(name=name, partner_ids=(everyone - self._me()).ids)
        if not made.get('success'):
            return made
        group_id = made['data']['id']
        log = request.env['kormi.call.log'].sudo()._open_for(chat)
        video = bool(log.video) if log else bool(member.rtc_session_ids[:1].is_camera_on)
        # Join the group's call; ring only the people being added.
        request.update_context(kormi_no_ring=in_call.ids)
        joined = self._join(group_id, video)
        if not joined.get('success'):
            return joined
        chat._kormi_notify('kormi.call/moved', {
            'to': group_id, 'video': video, 'name': name, 'by': self._me().name or '',
        }, partners=in_call)
        if log:
            log._close()
        chat.rtc_session_ids.with_context(kormi_end_notified=True).unlink()
        chat._kormi_call_state()
        joined['data'].update(channel_id=group_id, name=name)
        return joined

    @http.route(API + '/call/ringing', type=JSON, auth='user', methods=['POST'])
    @guarded
    def ringing(self, channel_id=None, **kw):
        """This phone is showing the ring: the caller's "Calling…" becomes
        "Ringing…". Until then the call has not reached the person (phone
        off, no internet), and the caller can tell that apart."""
        member = self._member(channel_id)
        channel = member.channel_id
        others = channel.sudo().rtc_session_ids.partner_id - member.partner_id
        if others:
            log = request.env['kormi.call.log'].sudo()._open_for(channel)
            channel._kormi_notify('kormi.call/ringing', {
                'partner_id': member.partner_id.id,
                'call_id': log.id or 0,
            }, partners=others)
        return ok({'channel_id': channel.id})

    @http.route(API + '/call/leave', type=JSON, auth='user', methods=['POST'])
    @guarded
    def leave(self, channel_id=None, **kw):
        member = self._member(channel_id)
        session = member.rtc_session_ids[:1]
        if session:
            rtc_leave(member, session.id)
        return ok({'channel_id': member.channel_id.id})

    def _own_session(self, session_id):
        session = request.env['discuss.channel.rtc.session'].sudo().browse(
            int(session_id or 0)).exists()
        if not session or session.channel_member_id.partner_id != self._me():
            raise ChatDenied('call_ended', 'This call has ended.')
        return session

    @http.route(API + '/call/signal', type=JSON, auth='user', methods=['POST'])
    @guarded
    def signal(self, session_id=None, targets=None, content=None, notifications=None, **kw):
        """Relay WebRTC messages ({event, payload}) to other sessions of the
        same call, through Odoo's peer notifications.

        Either one message (targets + content) or a batch in
        [notifications] — [{targets, content}, …] — as Odoo's own client
        batches them: a connection sends a dozen ICE candidates at once, and
        a request each can exhaust the server's database connections.
        """
        session = self._own_session(session_id)
        allowed = set(session.channel_id.rtc_session_ids.ids)
        batch = []
        items = notifications if notifications is not None else [
            {'targets': targets, 'content': content}]
        for item in items or []:
            ids = [int(t) for t in item.get('targets') or [] if int(t) in allowed]
            body = item.get('content')
            if not ids or body is None:
                continue
            batch.append((ids, body if isinstance(body, str) else json.dumps(body)))
        if batch:
            session._notify_peers(batch)
        return ok({'sent': sum(len(ids) for ids, _ in batch)})

    @http.route(API + '/call/ping', type=JSON, auth='user', methods=['POST'])
    @guarded
    def ping(self, session_id=None, camera=None, muted=None, screen=None, **kw):
        """Heartbeat. Answers `ended: true` once the call is over for the
        caller, so a phone with a sleeping socket still hangs up."""
        session = request.env['discuss.channel.rtc.session'].sudo().browse(
            int(session_id or 0)).exists()
        if not session or session.channel_member_id.partner_id != self._me():
            return ok({'ended': True})
        values = {}
        if camera is not None:
            values['is_camera_on'] = bool(camera)
        if muted is not None:
            values['is_muted'] = bool(muted)
        if screen is not None:
            values['is_screen_sharing_on'] = bool(screen)
        if values:
            session._update_and_broadcast(values)
        else:
            session.write({})  # bump write_date: Odoo's liveness clock
            session.flush_recordset()
        member = session.channel_member_id
        # Odoo only drops sessions whose heartbeat stopped (browser closed,
        # phone off the network) when a participant's client syncs — its web
        # client does on every ping. Without this, a phone left alone with a
        # vanished web user stayed "in the call" for good.
        member._rtc_sync_sessions()
        if not session.exists():
            return ok({'ended': True})
        state = self._call_state(member)
        state['ended'] = False
        return ok(state)

    @http.route(API + '/calls', type=JSON, auth='user')
    @guarded
    def calls(self, limit=30, offset=0, **kw):
        """This person's call log, newest first."""
        me = self._me()
        Log = request.env['kormi.call.log'].sudo()
        domain = ['|', ('caller_partner_id', '=', me.id),
                  ('channel_id.channel_member_ids.partner_id', '=', me.id)]
        logs = Log.search(domain, limit=min(int(limit or 30), 100), offset=int(offset or 0))
        rows = []
        for log in logs:
            channel = log.channel_id
            others = channel.channel_member_ids.partner_id - me
            peer = others[:1] if channel.channel_type == 'chat' else None
            outgoing = log.caller_partner_id == me
            rows.append({
                'id': log.id,
                'channel_id': channel.id,
                'channel_type': channel.channel_type,
                'name': peer.name if peer else (channel.name or ''),
                'avatar': self._avatar(peer) if peer else
                '/web/image/discuss.channel/%d/avatar_128' % channel.id,
                'peer_partner_id': peer.id if peer else None,
                'direction': 'outgoing' if outgoing else 'incoming',
                'video': log.video,
                'state': log.state,
                'missed': log.state in ('missed', 'declined') and not outgoing,
                'start': utc(log.start_dt),
                'duration': log.duration,
            })
        return ok({'calls': rows, 'total': Log.search_count(domain)})


class KormiCallAvatar(http.Controller):
    """The caller's photo on the incoming-call screen (no session there)."""

    @http.route('/kormi/call/avatar/<int:partner_id>/<string:token>',
                type='http', auth='public', methods=['GET'])
    def call_avatar(self, partner_id, token, **kw):
        from ..models.chat_push import AVATAR_SCOPE
        expected = odoo_hmac(request.env(su=True), AVATAR_SCOPE, partner_id)
        partner = request.env['res.partner'].sudo().browse(partner_id).exists()
        if not partner or not consteq(expected, token):
            raise request.not_found()
        stream = request.env['ir.binary']._get_image_stream_from(
            partner, 'avatar_128', placeholder=partner._avatar_get_placeholder_path())
        return stream.get_response(max_age=3600)
