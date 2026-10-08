# -*- coding: utf-8 -*-
"""Hooks on Odoo's own Discuss: rules, call log, pushes, and hang-up.

Calls use Odoo's native RTC sessions, so these hooks run whether the call was
started from the phone or from the browser.

The hang-up fix: Odoo keeps a call alive while any session remains, and a
session only times out after 75 s without a heartbeat. So when one side of a
one-to-one call left — or its app died — the other stayed in an empty call.
Now, whenever a session goes (leave, disconnect, timeout), a one-to-one call
left with a single person is ended for them too.
"""
import time
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..compat import rtc_leave  # noqa: F401  (used by controllers)


# Conversations the app works with: one-to-one chats, groups, and Odoo
# channels (#general…), whose calls are Odoo's meetings.
APP_TYPES = ('chat', 'group', 'channel')


def _is_direct(channel):
    return channel.channel_type == 'chat'


class DiscussChannelMember(models.Model):
    _inherit = 'discuss.channel.member'

    @api.model_create_multi
    def create(self, vals_list):
        members = super().create(vals_list)
        # Added to a group (by the app, Odoo web or a link): the new
        # member's chat list shows it now, not after the app restarts.
        for member in members:
            channel = member.channel_id
            if channel.channel_type in APP_TYPES and channel.channel_type != 'chat' and member.partner_id:
                channel._kormi_notify('kormi.chat/joined', {'name': channel.name or ''},
                                      partners=member.partner_id)
        return members

    def _kormi_busy_elsewhere(self):
        """Starting a one-to-one call: the other person, if they are on
        another call right now (else an empty recordset). Calling someone who
        is calling you is not "busy" — that joins their call."""
        self.ensure_one()
        channel = self.channel_id.sudo()
        Partner = self.env['res.partner']
        if channel.channel_type != 'chat' or channel.rtc_session_ids:
            return Partner
        others = channel.channel_member_ids.partner_id - self.partner_id
        elsewhere = self.env['discuss.channel.rtc.session'].sudo().search([
            ('channel_member_id.partner_id', 'in', others.ids),
            ('channel_id', '!=', channel.id),
        ])
        elsewhere._delete_inactive_rtc_sessions()
        return elsewhere.exists()[:1].channel_member_id.partner_id

    def _rtc_join_call(self, *args, **kwargs):
        # (store=None, check_rtc_session_ids=None, camera=False) on every
        # version; take camera from wherever it was passed.
        camera = kwargs.get('camera', args[2] if len(args) > 2 else False)
        for member in self:
            user = member.partner_id.user_ids[:1]
            if user and member.channel_id.channel_type in APP_TYPES:
                self.env['kormi.chat.policy'].check_call(video=bool(camera), user=user)
            # Odoo's web Discuss joins here directly: the same rule as the
            # app's /call/start, or the web caller heard a ring that the
            # busy person's phone never showed.
            busy = member._kormi_busy_elsewhere()
            if busy:
                raise UserError('%s is on another call.' % busy.name)
        # Joining starts by cancelling the joiner's own ring; the flag tells
        # _rtc_cancel_invitations that this is an answer, not a decline.
        result = super(DiscussChannelMember, self.with_context(kormi_joining=True)
                       )._rtc_join_call(*args, **kwargs)
        Log = self.env['kormi.call.log'].sudo()
        for member in self:
            channel = member.channel_id
            if channel.channel_type not in APP_TYPES:
                continue
            log = Log._open_for(channel)
            if not log:
                Log.create({
                    'channel_id': channel.id,
                    'caller_partner_id': member.partner_id.id,
                    'participant_ids': [(4, member.partner_id.id)],
                    'video': bool(camera),
                })
                continue
            vals = {'participant_ids': [(4, member.partner_id.id)]}
            if log.state == 'ringing' and member.partner_id != log.caller_partner_id:
                vals.update(state='ongoing', answer_dt=fields.Datetime.now())
            log.write(vals)
        self.channel_id._kormi_call_state()
        return result

    def _get_rtc_invite_members_domain(self, *args, **kwargs):
        # A call moved from a one-to-one chat into a group: the person
        # already talking is joining on their own — do not ring them.
        domain = super()._get_rtc_invite_members_domain(*args, **kwargs)
        skip = self.env.context.get('kormi_no_ring')
        if skip:
            domain = list(domain) + [('partner_id', 'not in', list(skip))]
        return domain

    def _rtc_invite_members(self, *args, **kwargs):
        result = super()._rtc_invite_members(*args, **kwargs)
        for member in self:
            channel = member.channel_id
            if channel.channel_type not in APP_TYPES:
                continue
            session = member.rtc_session_ids[:1]
            invited = channel.sudo().channel_member_ids.filtered(
                lambda m: m.rtc_inviting_session_id and m != member)
            if not invited:
                continue
            Log = self.env['kormi.call.log'].sudo()
            log = Log._open_for(channel)
            if not log:
                # Odoo invites from inside its own join, before
                # _rtc_join_call above has written the log: the ring went
                # out with call id 0, which turned off the phone's "ended
                # for another call" check. Start the log here instead.
                log = Log.create({
                    'channel_id': channel.id,
                    'caller_partner_id': member.partner_id.id,
                    'participant_ids': [(4, member.partner_id.id)],
                    'video': bool(session.is_camera_on),
                })
            video = bool(log.video)
            channel._kormi_notify('kormi.call/incoming', {
                # When the ring was sent: a phone that reconnects later drops
                # rings older than the ring time instead of ringing for a
                # call that is already over.
                'sent_at': int(time.time()),
                # Which call: an "ended" for another call (a late push from
                # an earlier one) must not end this one on the phone.
                'call_id': log.id or 0,
                'caller_id': member.partner_id.id,
                'caller_name': member.partner_id.name or '',
                'caller_avatar': self.env['kormi.chat.push']._avatar_url(member.partner_id),
                'channel_type': channel.channel_type,
                'channel_name': channel.name or '',
                'video': video,
            }, partners=invited.partner_id)
            self.env['kormi.chat.push']._on_call(
                channel, member.partner_id, invited, video, call_id=log.id or 0)
        return result


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    # Meetings: a group made from the app's "New meeting" (now or later).
    kormi_meeting = fields.Boolean('kormiDotHRM Meeting', copy=False)
    kormi_meeting_at = fields.Datetime('Meeting Time', copy=False)
    kormi_meeting_minutes = fields.Integer('Meeting Length (min)', copy=False)
    kormi_event_id = fields.Integer('Meeting Calendar Event', copy=False,
                                    help='calendar.event id, when Calendar is installed.')
    # Reminders sent for a scheduled meeting: 0 none, 1 "in 10 minutes",
    # 2 "starting now" (a meeting started at once begins at 2).
    kormi_meeting_reminded = fields.Integer('Meeting Reminders Sent', copy=False, default=0)
    kormi_meeting_utc_offset = fields.Integer(
        'Organiser UTC Offset (min)', copy=False,
        help="The organiser's phone offset when they scheduled it; used when "
             "their account has no timezone.")

    def _kormi_local_time(self, when):
        """[when] as the organiser reads it: their Odoo timezone, else their
        phone's offset at scheduling time, else UTC (said so)."""
        organiser = self.create_uid.sudo()
        if organiser.tz:
            local = fields.Datetime.context_timestamp(self.with_user(organiser), when)
            return local.strftime('%a %d %b, %H:%M')
        if self.kormi_meeting_utc_offset:
            return (when + timedelta(minutes=self.kormi_meeting_utc_offset)).strftime('%a %d %b, %H:%M')
        return when.strftime('%a %d %b, %H:%M UTC')

    @api.model
    def _cron_kormi_meeting_reminders(self):
        """Phones hear of a scheduled meeting 10 minutes before and when it
        starts — to everyone invited, muted or not. Calendar's own reminders
        (when installed) are email and web only."""
        now = fields.Datetime.now()
        soon = now + timedelta(minutes=10)
        meetings = self.sudo().search([
            ('kormi_meeting', '=', True),
            ('kormi_meeting_reminded', '<', 2),
            ('kormi_meeting_at', '<=', soon),
            ('kormi_meeting_at', '>=', now - timedelta(minutes=15)),
        ])
        Push = self.env['kormi.chat.push']
        for meeting in meetings:
            starting = meeting.kormi_meeting_at <= now + timedelta(minutes=1)
            if not starting and meeting.kormi_meeting_reminded >= 1:
                continue
            minutes = max(1, round((meeting.kormi_meeting_at - now).total_seconds() / 60))
            body = ('The meeting is starting — open it to join the call.' if starting
                    else 'Starts in %d minutes (%s).' % (minutes, meeting._kormi_local_time(meeting.kormi_meeting_at)))
            Push._queue(meeting.channel_member_ids.partner_id.user_ids, {
                'kind': 'chat_message',
                'title': '📅 %s' % (meeting.name or 'Meeting'),
                'body': body,
                'channel_id': meeting.id,
                'channel_type': meeting.channel_type,
                'channel_name': meeting.name or '',
                'message_id': 0,
                'author_id': 0,
                'author_name': '',
                'reminder': '1',
            })
            meeting.kormi_meeting_reminded = 2 if starting else 1

    def _kormi_notify(self, event, payload, partners=None):
        """One app event, the same on every Odoo version.

        Odoo's own chat events changed name and shape between 18, 19 and 20
        (20 no longer sends discuss.channel/new_message at all), so the app
        listens to these instead. Sent to each member's contact, which every
        signed-in websocket — portal users' too — is subscribed to.
        """
        for channel in self:
            targets = partners if partners is not None else \
                channel.sudo().channel_member_ids.partner_id
            if targets:
                targets.sudo()._bus_send(event, dict(payload, channel_id=channel.id))

    def _kormi_call_state(self):
        """Tell every member how many people are in the call now, so a
        group or channel can show "Call in progress · Join" to those who
        are not in it — someone who dropped off can come back."""
        for channel in self:
            if channel.channel_type in APP_TYPES:
                channel._kormi_notify('kormi.call/state', {
                    'count': len(channel.sudo().rtc_session_ids),
                })

    def _notify_thread(self, message, *args, **kwargs):
        # 18/19 take msg_vals; 20 dropped it and refuses it by name.
        result = super()._notify_thread(message, *args, **kwargs)
        for channel in self:
            if (channel.channel_type in APP_TYPES
                    and message.message_type == 'comment'):
                channel._kormi_notify('kormi.chat/message', {
                    'message_id': message.id,
                    'author_id': message.author_id.id,
                })
            self.env['kormi.chat.push']._on_message(channel, message)
        return result

    def _rtc_cancel_invitations(self, member_ids=None):
        cancelled = self.env['discuss.channel.member']
        for channel in self:
            invited = channel.sudo().channel_member_ids.filtered('rtc_inviting_session_id')
            if member_ids:
                invited = invited.filtered(lambda m: m.id in member_ids)
            cancelled |= invited
        # Someone turning down their own ring (Odoo's "decline"): in a
        # one-to-one call there is nobody left to talk to, so end it.
        me = self.env.user.partner_id
        declined = self.browse()
        if (member_ids and len(cancelled) == 1 and cancelled.partner_id == me
                and not self.env.context.get('kormi_joining')):
            declined = self.filtered(_is_direct)
        logs = {c.id: self.env['kormi.call.log'].sudo()._open_for(c).id for c in self}
        result = super()._rtc_cancel_invitations(member_ids=member_ids)
        for channel in self:
            mine = cancelled.filtered(lambda m: m.channel_id == channel)
            if (mine and channel.channel_type in APP_TYPES
                    and not self.env.context.get('kormi_joining')):
                call_id = logs.get(channel.id) or 0
                channel._kormi_notify('kormi.call/ended',
                                      {'reason': 'cancelled', 'call_id': call_id},
                                      partners=mine.partner_id)
                self.env['kormi.chat.push']._on_call_end(
                    channel, mine.partner_id, 'cancelled', call_id=call_id)
        for channel in declined:
            log = self.env['kormi.call.log'].sudo()._open_for(channel)
            call_id = log.id or 0
            log._close(declined=True)
            # Before the sessions go: removing them makes Odoo tell the
            # caller "your session ended" first, and the caller's screen
            # said "Call ended" instead of "… is busy". (After _close the
            # log is no longer open, which also sent call id 0.)
            channel._kormi_notify('kormi.call/ended', {'reason': 'declined', 'call_id': call_id})
            self.env['kormi.chat.push']._on_call_end(
                channel, channel.channel_member_ids.partner_id, 'declined', call_id=call_id)
            channel.sudo().rtc_session_ids.with_context(
                kormi_call_end_reason='declined', kormi_end_notified=True).unlink()
            channel._kormi_call_state()
        return result


class DiscussChannelRtcSession(models.Model):
    _inherit = 'discuss.channel.rtc.session'

    def unlink(self):
        channels = self.channel_id.sudo()
        result = super().unlink()
        if self.env.context.get('kormi_call_ending') or self.env.context.get('kormi_end_notified'):
            return result
        # Joining a call first deletes the joiner's own older sessions (an
        # earlier call the app never left, a browser tab), and only then
        # creates the new one. Seen from here that looked like "one side
        # left a one-to-one call" and ended it for the caller — the call
        # dropped a second after being answered, every time a stale
        # session existed. Not an ending: the joiner is on the way in.
        if self.env.context.get('kormi_joining'):
            return result
        for channel in channels.exists():
            if channel.channel_type not in APP_TYPES:
                continue
            left = channel.rtc_session_ids
            log = self.env['kormi.call.log'].sudo()._open_for(channel)
            # Still ringing: the one session is the caller waiting for an
            # answer, and what went was an old session of the other person
            # (cleared as expired). Not a hang-up — ending here dropped calls
            # that were about to be answered.
            answered = not log or log.state != 'ringing'
            if _is_direct(channel) and len(left) == 1 and answered:
                # The other side is gone: end the call for the one left too.
                left.with_context(kormi_call_ending=True).unlink()
                left = channel.rtc_session_ids
            if left:
                channel._kormi_call_state()
                continue
            log = self.env['kormi.call.log'].sudo()._open_for(channel)
            reason = self.env.context.get('kormi_call_end_reason') or (
                'missed' if log.state == 'ringing' else 'ended')
            call_id = log.id or 0
            log._close(declined=reason == 'declined')
            channel._kormi_notify('kormi.call/ended', {'reason': reason, 'call_id': call_id})
            channel._kormi_call_state()
            self.env['kormi.chat.push']._on_call_end(
                channel, channel.channel_member_ids.partner_id, reason, call_id=call_id)
        return result
