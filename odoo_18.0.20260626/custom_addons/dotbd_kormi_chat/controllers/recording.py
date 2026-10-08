# -*- coding: utf-8 -*-
"""Meeting recordings: made from Odoo web, watched and shared from web or app.

Start/stop and chunk uploads come from the recorder's browser; the list,
sharing and playback serve both Odoo web and the app. A recording is only
ever visible to its recorder and the people they shared it with.
"""
import logging

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from odoo.addons.dotbd_kormi_hr.controllers._compat import JSON, ok, err

from .chat import API, KormiChat, guarded

_logger = logging.getLogger(__name__)

MAX_CHUNK = 64 * 1024 * 1024


class KormiRecording(http.Controller):

    def _recordings(self):
        return request.env['kormi.call.recording']

    def _mine(self, recording_id):
        rec = self._recordings().sudo().browse(int(recording_id or 0)).exists()
        if not rec or rec.recorder_id != request.env.user:
            raise AccessError('not yours')
        return rec.with_user(request.env.user)

    def _managed(self, recording_id):
        rec = self._recordings().sudo().browse(int(recording_id or 0)).exists()
        if not rec or not rec._can_manage(request.env.user):
            raise AccessError('not allowed')
        return rec

    def _visible_one(self, recording_id):
        rec = self._recordings()._visible().filtered(lambda r: r.id == int(recording_id or 0))
        if not rec:
            raise AccessError('not visible')
        return rec

    @http.route(API + '/recording/start', type=JSON, auth='user', methods=['POST'])
    @guarded
    def start(self, channel_id=None, **kw):
        member = KormiChat()._member(channel_id)
        rec = self._recordings()._start(member.channel_id.with_user(request.env.user))
        return ok({'recording_id': rec.id, 'name': rec.name})

    @http.route(API + '/recording/chunk', type='http', auth='user', methods=['POST'], csrf=False)
    def chunk(self, recording_id=None, seq=0, file=None, **kw):
        try:
            rec = self._mine(recording_id)
            if file is None:
                return request.make_json_response(
                    {'success': False, 'error': 'no_file'}, status=400)
            data = file.read(MAX_CHUNK + 1)
            if len(data) > MAX_CHUNK:
                return request.make_json_response(
                    {'success': False, 'error': 'too_large'}, status=413)
            rec._add_chunk(seq, data)
            return request.make_json_response({'success': True, 'data': {'seq': int(seq)}})
        except AccessError:
            return request.make_json_response(
                {'success': False, 'error': 'access_denied'}, status=403)
        except UserError as exc:
            return request.make_json_response(
                {'success': False, 'error': 'refused', 'message': str(exc)}, status=409)

    @http.route(API + '/recording/stop', type=JSON, auth='user', methods=['POST'])
    @guarded
    def stop(self, recording_id=None, mimetype=None, **kw):
        rec = self._mine(recording_id)._finish(mimetype)
        return ok(rec.with_user(request.env.user)._api() if rec.state == 'done'
                  else {'id': rec.id, 'state': rec.state})

    @http.route(API + '/recording/status', type=JSON, auth='user')
    @guarded
    def status(self, channel_id=None, **kw):
        member = KormiChat()._member(channel_id)
        rec = self._recordings()._active_for(member.channel_id)
        return ok({
            'recording': {'id': rec.id, 'by': rec.recorder_id.name or '',
                          'mine': rec.recorder_id == request.env.user} if rec else None,
            'can_record': self._recordings()._can_record(),
        })

    @http.route(API + '/recordings', type=JSON, auth='user')
    @guarded
    def recordings(self, **kw):
        recs = self._recordings()._visible()
        return ok({'recordings': [r._api(request.env.user) for r in recs],
                   'can_record': self._recordings()._can_record()})

    @http.route(API + '/recording/share', type=JSON, auth='user', methods=['POST'])
    @guarded
    def share(self, recording_id=None, user_ids=None, partner_ids=None, **kw):
        rec = self._managed(recording_id).with_user(request.env.user)
        users = request.env['res.users'].sudo().browse([int(u) for u in user_ids or []]).exists()
        if partner_ids:
            users |= request.env['res.partner'].sudo().browse(
                [int(p) for p in partner_ids]).exists().user_ids
        rec._share(users)
        return ok(rec._api())

    @http.route(API + '/recording/unshare', type=JSON, auth='user', methods=['POST'])
    @guarded
    def unshare(self, recording_id=None, user_ids=None, **kw):
        rec = self._managed(recording_id).with_user(request.env.user)
        rec._unshare(request.env['res.users'].sudo().browse([int(u) for u in user_ids or []]))
        return ok(rec._api())

    @http.route(API + '/recording/delete', type=JSON, auth='user', methods=['POST'])
    @guarded
    def delete(self, recording_id=None, **kw):
        # unlink() also removes the file and chunks (disk space).
        self._managed(recording_id).unlink()
        return ok({'deleted': True})

    @http.route(API + '/recording/link', type=JSON, auth='user', methods=['POST'])
    @guarded
    def link(self, recording_id=None, access=None, renew=False, **kw):
        """The share link: 'people' (sign-in, only those it is shared with)
        or 'public' (anyone with the link). [renew] replaces the public link,
        so the old one stops working."""
        rec = self._managed(recording_id)
        if access in ('people', 'public'):
            rec.link_access = access
        if renew:
            rec.action_new_link()
        rec.invalidate_recordset(['share_url'])
        return ok(rec.with_user(request.env.user)._api())

    @http.route(API + '/recording/file/<int:recording_id>', type='http', auth='user')
    def file(self, recording_id, download=None, **kw):
        try:
            rec = self._visible_one(recording_id)
        except AccessError:
            return request.not_found()
        att = rec.attachment_id.sudo()
        if not att:
            return request.not_found()
        # Range requests work (werkzeug send_file, conditional): players seek.
        stream = request.env['ir.binary']._get_stream_from(att, 'raw')
        return stream.get_response(as_attachment=bool(download))


class KormiRecordingLink(http.Controller):
    """The share link, outside the API: a page that plays the recording, for
    anyone with a public link or a signed-in person allowed to see it
    (internal or portal)."""

    def _allowed(self, recording_id, token):
        rec = request.env['kormi.call.recording'].sudo().browse(int(recording_id)).exists()
        user = request.env.user
        if not rec or not rec._can_view(user=user, token=token):
            return rec, False
        return rec, True

    @http.route('/kormi/recording/<int:recording_id>', type='http', auth='public')
    def page(self, recording_id, token=None, **kw):
        rec, ok_ = self._allowed(recording_id, token)
        if not ok_:
            if rec and request.env.user._is_public():
                return request.redirect('/web/login?redirect=/kormi/recording/%d' % recording_id)
            return request.not_found()
        src = '/kormi/recording/%d/file%s' % (recording_id, '?token=%s' % token if token else '')
        manage = not request.env.user._is_public() and rec._can_manage(request.env.user)
        dl = ('<a class="btn" href="%s%sdownload=1">Download</a>'
              % (src, '&' if '?' in src else '?')) if manage else ''
        from markupsafe import escape
        html = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(name)s</title>
<style>body{margin:0;background:#0f1216;color:#e5e7eb;font-family:system-ui,sans-serif}
main{max-width:1100px;margin:0 auto;padding:16px}h1{font-size:18px;margin:8px 0 4px}
p{color:#9ca3af;margin:0 0 12px;font-size:14px}video{width:100%%;max-height:78vh;background:#000;border-radius:10px}
.btn{display:inline-block;margin-top:12px;padding:8px 14px;border-radius:8px;background:#2563eb;color:#fff;text-decoration:none}</style>
</head><body><main><h1>%(name)s</h1><p>Recorded by %(by)s · %(when)s</p>
<video controls autoplay preload="metadata" %(nodl)s src="%(src)s"></video>%(dl)s</main></body></html>""" % {
            'name': escape(rec.name), 'by': escape(rec.recorder_id.name or ''),
            'when': escape(str(rec.start_dt or '')[:16]), 'src': escape(src),
            'dl': dl, 'nodl': '' if manage else 'controlsList="nodownload"',
        }
        return request.make_response(html, headers=[
            ('Content-Type', 'text/html; charset=utf-8'),
            ('Referrer-Policy', 'no-referrer'),
            ('X-Robots-Tag', 'noindex, nofollow'),
        ])

    @http.route('/kormi/recording/<int:recording_id>/file', type='http', auth='public')
    def file(self, recording_id, token=None, download=None, **kw):
        rec, ok_ = self._allowed(recording_id, token)
        if not ok_ or not rec.attachment_id:
            return request.not_found()
        if download and (request.env.user._is_public() or not rec._can_manage(request.env.user)):
            return request.not_found()
        stream = request.env['ir.binary']._get_stream_from(rec.attachment_id.sudo(), 'raw')
        return stream.get_response(as_attachment=bool(download))
