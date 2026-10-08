# -*- coding: utf-8 -*-
"""The few Discuss calls whose shape differs between Odoo 18, 19 and 20.

Each branch was read from that version's own source (addons/mail), not
guessed:

* Direct chat:  18 ``channel_get(partners_to)``;
                19 ``_get_or_create_chat(partners_to, pin=True)``;
                20 ``_get_or_create_chat(partners_to)``.
* Group:        18 ``create_group(partners_to, name=)``;
                19 ``_create_group(partners_to, name=)``;
                20 ``_create_group(users_to, name=)`` — users, not partners.
* Leave call:   18 ``_rtc_leave_call()``; 19/20 ``_rtc_leave_call(session_id=None)``.
* Delivered:    ``fetched_message_id`` exists on 18/19, gone on 20; the module
                keeps its own receipt so it does not depend on it.
* Parameters: 18/19 ``get_param``/``set_param``; 20 typed ``get_bool``/``set_bool``.
* Files:        20 ignores ``ir.attachment.datas`` (stores nothing, no error);
                ``raw`` (plain bytes) works on every version.
* Presence:     18 ``bus.presence``; 19/20 ``mail.presence``. Both carry
                ``last_presence`` and are keyed by user. ``im_status`` is on
                res.partner up to 19 and on res.users from 20.
"""
import inspect
import re

from odoo import release
from odoo.tools import html2plaintext

MAJOR = release.version_info[0]


def get_or_create_chat(env, partner_ids):
    """The one-to-one channel between the current user and [partner_ids]."""
    Channel = env['discuss.channel']
    if hasattr(Channel, '_get_or_create_chat'):
        return Channel._get_or_create_chat(partner_ids)
    return Channel.channel_get(partner_ids)


def create_group(env, partners, name=''):
    """A new group chat with the current user and [partners] (res.partner)."""
    Channel = env['discuss.channel']
    method = getattr(Channel, '_create_group', None) or Channel.create_group
    first = next(iter(inspect.signature(method).parameters))
    if first == 'users_to':
        # 20 wants a res.users recordset and adds only those users — the
        # creator included, so they must be in it.
        users = partners.user_ids | env.user
        return method(users, name=name)
    return method(partners.ids, name=name)


def add_members(channel, partners, ring=False):
    """Add [partners] to [channel]; [ring] also invites them to its call.
    18, 19 and 20 share _add_members(partners=…) (20 dropped the public
    add_members)."""
    return channel._add_members(partners=partners, invite_to_rtc_call=bool(ring))


def invitation_url(channel):
    """The absolute link that lets anyone with it join [channel] (Odoo's own
    /chat/<id>/<uuid> page: internal users open it, guests enter a name)."""
    # The address the app itself reached: behind a proxy that is the https
    # one, while web.base.url may still say http (links then went out as
    # http://…, and a phone may not follow the redirect).
    return '%s%s' % (public_base_url(channel), channel.invitation_url)


def public_base_url(record):
    """The address people reach this Odoo at, for links sent to phones.

    The request's own host (web.base.url may still say http). Behind
    Cloudflare the server itself is reached over http, so the scheme is
    taken from what the visitor used (CF-Visitor, X-Forwarded-Proto): an
    http link fails on Android, which refuses plain-http images and pages.
    """
    from odoo.http import request
    if not request:
        return record.get_base_url()
    base = request.httprequest.host_url.rstrip('/')
    headers = request.httprequest.headers
    visitor = (headers.get('CF-Visitor') or '') + (headers.get('X-Forwarded-Proto') or '')
    if base.startswith('http://') and 'https' in visitor:
        base = 'https://' + base[len('http://'):]
    return base


def attachment_bytes(attachment):
    """An attachment's content as bytes. Odoo 20's `raw` is a
    LocalBinaryFile (bytes in its .content); 18 and 19 return bytes."""
    raw = attachment.raw
    if raw is None or raw is False:
        return b''
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw)
    content = getattr(raw, 'content', None)
    if isinstance(content, (bytes, bytearray)):
        return bytes(content)
    with raw.open() as f:
        return f.read()


def get_bool_param(env, key):
    """A boolean system parameter. Odoo 20 replaced get_param/set_param
    with typed get_bool/set_bool."""
    Param = env['ir.config_parameter'].sudo()
    if hasattr(Param, 'get_bool'):
        return Param.get_bool(key)
    value = Param.get_param(key)
    return bool(value) and str(value).lower() not in ('0', 'false', 'none')


def set_bool_param(env, key, value):
    Param = env['ir.config_parameter'].sudo()
    if hasattr(Param, 'set_bool'):
        return Param.set_bool(key, bool(value))
    return Param.set_param(key, bool(value))


def rtc_leave(member, session_id=None):
    if 'session_id' in inspect.signature(member._rtc_leave_call).parameters:
        return member._rtc_leave_call(session_id)
    return member._rtc_leave_call()


def presence_model(env):
    for name in ('mail.presence', 'bus.presence'):
        if name in env:
            return env[name].sudo()
    return None


def last_seen(env, users):
    """{user_id: last presence datetime} for [users]."""
    Presence = presence_model(env)
    if Presence is None or not users:
        return {}
    rows = Presence.search([('user_id', 'in', users.ids)])
    return {r.user_id.id: r.last_presence for r in rows}


def im_status(partner):
    """'online' / 'away' / 'offline'. Odoo 20 moved im_status from
    res.partner to res.users."""
    if 'im_status' in partner._fields:
        return partner.im_status or 'offline'
    user = partner.user_ids[:1]
    if user and 'im_status' in user._fields:
        return user.im_status or 'offline'
    return 'offline'


_LINK = re.compile(r'<a\b[^>]*>(.*?)</a>', re.S | re.I)


def message_text(body):
    """A message's text for the app and pushes. Links keep only their text:
    html2plaintext writes "@Alice [1]" plus a "[1] /odoo/res.partner/6"
    footnote for every link — every mention and URL sent from Odoo web
    showed up that way on the phone."""
    return html2plaintext(_LINK.sub(r'\1', str(body or ''))).strip()
