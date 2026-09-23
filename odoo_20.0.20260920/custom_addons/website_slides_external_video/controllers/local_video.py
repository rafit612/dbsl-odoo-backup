# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
import io
import logging
import os
import re

from werkzeug.wrappers import Response as WerkzeugResponse

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

_logger = logging.getLogger(__name__)

_CHUNK = 256 * 1024
_RANGE_RE = re.compile(r'bytes=(\d*)-(\d*)')


class LocalVideoController(http.Controller):
    """Streams Odoo-hosted lesson videos.

    Byte-range support is essential here: without it browsers cannot seek in
    an MP4 (and Safari refuses to play at all), which would also break the
    'resume where you left off' feature.
    """

    # ------------------------------------------------------------------
    # Playback
    # ------------------------------------------------------------------
    def _check_access(self, video):
        """A local video is watchable if any lesson using it is watchable."""
        user = request.env.user
        slides = request.env['slide.slide'].sudo().search([('local_video_id', '=', video.id)])
        if not slides:
            # Not attached to a lesson yet - staff only (upload preview).
            return request.env.user.has_group('website_slides.group_website_slides_officer')
        for slide in slides:
            if slide.is_preview:
                return True
            if not user._is_public() and slide.channel_id.sudo(False).with_user(user).is_member:
                return True
        return False

    @http.route('/elearning/local_video/<int:video_id>/<path:filename>',
                type='http', auth='public', methods=['GET'], csrf=False)
    def stream_local_video(self, video_id, filename, **kwargs):
        video = request.env['website.slides.external.video.local'].sudo().browse(video_id).exists()
        if not video or not video.attachment_id:
            return request.not_found()
        if not self._check_access(video):
            return WerkzeugResponse('Not enrolled in this course', status=403)

        attachment = video.attachment_id.sudo()
        mimetype = video.mimetype or attachment.mimetype or 'video/mp4'

        # Prefer streaming straight off the filestore so a 2 GB lesson does
        # not get loaded into memory for every viewer.
        path = None
        if attachment.store_fname:
            try:
                path = attachment._full_path(attachment.store_fname)
            except Exception:
                path = None

        if path and os.path.exists(path):
            size = os.path.getsize(path)
            opener = lambda: open(path, 'rb')
        else:
            data = attachment.raw or b''
            size = len(data)
            opener = lambda: io.BytesIO(data)

        range_header = request.httprequest.headers.get('Range')
        start, end = 0, size - 1
        status = 200
        if range_header:
            match = _RANGE_RE.match(range_header)
            if match:
                raw_start, raw_end = match.group(1), match.group(2)
                if raw_start:
                    start = int(raw_start)
                    if raw_end:
                        end = min(int(raw_end), size - 1)
                elif raw_end:
                    # "bytes=-500" means the LAST 500 bytes.
                    start = max(0, size - int(raw_end))
                if start > end or start >= size:
                    return WerkzeugResponse(
                        status=416, headers=[('Content-Range', 'bytes */%d' % size)])
                status = 206

        length = end - start + 1

        def generate():
            with opener() as fh:
                fh.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = fh.read(min(_CHUNK, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        headers = [
            ('Content-Type', mimetype),
            ('Content-Length', str(length)),
            ('Accept-Ranges', 'bytes'),
            # 'private' keeps paid course content out of shared proxies, but
            # still lets the viewer's OWN browser cache it. no-store forced a
            # fresh download on every seek, which makes scrubbing stall badly
            # on big files.
            ('Cache-Control', 'private, max-age=3600'),
            ('Content-Disposition', 'inline; filename="%s"' % (video.filename or 'video.mp4')),
        ]
        if status == 206:
            headers.append(('Content-Range', 'bytes %d-%d/%d' % (start, end, size)))
        return WerkzeugResponse(generate(), status=status, headers=headers)

    # ------------------------------------------------------------------
    # Upload (used by the backend upload widget, which reports progress)
    # ------------------------------------------------------------------
    @http.route('/elearning/local_video/upload', type='http', auth='user',
                methods=['POST'], csrf=False)
    def upload_local_video(self, upload=None, name=None, channel_id=None, video_id=None,
                           duration=None, **kwargs):
        env = request.env
        if not env.user.has_group('website_slides.group_website_slides_officer'):
            return request.make_json_response({'error': _("You are not allowed to upload course videos.")}, status=403)
        if not upload:
            return request.make_json_response({'error': _("No file received.")}, status=400)

        filename = upload.filename or 'video.mp4'
        mimetype = upload.mimetype or ''
        LocalVideo = env['website.slides.external.video.local']
        try:
            LocalVideo.check_playable(filename, mimetype)
        except UserError as e:
            return request.make_json_response({'error': e.args[0]}, status=400)

        data = upload.read()
        if not data:
            return request.make_json_response({'error': _("The uploaded file was empty.")}, status=400)

        attachment = env['ir.attachment'].sudo().create({
            'name': filename,
            'raw': data,
            'mimetype': mimetype or 'video/mp4',
            'res_model': 'website.slides.external.video.local',
        })
        vals = {
            'name': name or os.path.splitext(filename)[0],
            'filename': filename,
            'mimetype': mimetype or 'video/mp4',
            'file_size': len(data),
            'attachment_id': attachment.id,
        }
        # Duration is measured by the browser before upload (no ffprobe needed).
        try:
            if duration and float(duration) > 0:
                vals['duration_seconds'] = float(duration)
        except (TypeError, ValueError):
            pass
        if channel_id:
            try:
                vals['channel_id'] = int(channel_id)
            except (TypeError, ValueError):
                pass

        if video_id:
            # Replacing the file on an existing record ("update video").
            video = LocalVideo.browse(int(video_id)).exists()
            if not video:
                return request.make_json_response({'error': _("That video no longer exists.")}, status=404)
            old_attachment = video.attachment_id
            video.write(vals)
            old_attachment.sudo().unlink()
        else:
            video = LocalVideo.create(vals)
        attachment.sudo().write({'res_id': video.id})

        return request.make_json_response({
            'id': video.id,
            'name': video.name,
            'filename': video.filename,
            'size': video.file_size,
            'duration': video.duration_seconds,
            'url': video.video_url(),
        })
