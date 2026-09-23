# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
import base64
import hashlib
import logging
import re
import time

import requests
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.http import request

_logger = logging.getLogger(__name__)

# Bunny video encoding status codes (from the Stream API's VideoModel.status).
BUNNY_STATUS_LABELS = {
    0: 'Created', 1: 'Uploaded', 2: 'Processing', 3: 'Transcoding',
    4: 'Finished', 5: 'Error', 6: 'Upload Failed',
    7: 'JIT Segmenting', 8: 'JIT Playlists Created',
}
# Statuses where the video is at least partially playable.
BUNNY_PLAYABLE_STATUSES = {3, 4, 7, 8}
# Statuses that will never become playable without re-uploading.
BUNNY_FAILED_STATUSES = {5, 6}


# Matches Bunny URLs in any common form and pulls out (library_id, video_guid).
# Domain-agnostic on purpose: Bunny's current docs embed via player.mediadelivery.net
# (their rebranded Web Components player), but older iframe.mediadelivery.net /
# player.mediadelivery.net/play/ links a user may have saved earlier still work too.
#   https://player.mediadelivery.net/embed/657407/ae2e293e-...
#   https://iframe.mediadelivery.net/embed/657407/ae2e293e-...
#   https://player.mediadelivery.net/play/657407/ae2e293e-...
#   657407/ae2e293e-...
BUNNY_RE = re.compile(
    r'(?:mediadelivery\.net/(?:embed|play)/)?'
    r'(\d+)/'
    r'([0-9a-fA-F-]{8,})'
)

# A bare Video GUID with no library id / domain - Bunny's dashboard now only
# exposes a copyable ID, not a full link. Only used as a fallback, together
# with the "Bunny Default Library ID" configured in Settings > eLearning.
BARE_BUNNY_GUID_RE = re.compile(r'^[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}$')


class SlideSlide(models.Model):
    _inherit = 'slide.slide'

    external_video_url = fields.Char(
        'External Video URL',
        help="HLS / MP4 / Bunny Stream. Paste:\n"
             " - .m3u8 playlist URL for HLS\n"
             " - .mp4 or .webm URL for direct file\n"
             " - Bunny iframe / play URL, or just <library>/<guid>"
    )
    external_video_kind = fields.Selection(
        [
            ('hls', 'HLS Stream (.m3u8)'),
            ('mp4', 'Direct File (.mp4/.webm)'),
            ('bunny', 'Bunny Stream (iframe)'),
            ('local', 'Uploaded to Odoo'),
        ],
        string='External Video Kind',
        default='hls',
    )
    local_video_id = fields.Many2one(
        'website.slides.external.video.local', string='Odoo-Hosted Video',
        ondelete='set null',
        help="A video file uploaded to and streamed by Odoo itself. Gets the "
             "same watermark, download protection and progress tracking as "
             "any other video here."
    )
    external_video_proxy = fields.Boolean(
        'Stream via Odoo (bypass adblockers)',
        default=False,
        help="When enabled, the video is fetched by the Odoo server and streamed to the "
             "browser through /elearning/video/<id>/...  Use this if students with adblockers "
             "or strict networks cannot play the direct URL. Increases Odoo bandwidth usage. "
             "Not used for Bunny Stream (Bunny serves its own iframe)."
    )
    bunny_encode_progress = fields.Integer(
        'Bunny Encode %', readonly=True,
        help="Set by 'Refresh Info from Bunny'. Not live-updating - click Refresh again to check."
    )
    bunny_status = fields.Char('Bunny Status', readonly=True)

    video_source_type = fields.Selection(
        selection_add=[('external', 'External (HLS / MP4)')],
        ondelete={'external': 'set null'},
    )

    @api.depends('video_source_type')
    def _compute_slide_icon_class(self):
        super()._compute_slide_icon_class()
        for slide in self:
            if slide.slide_category == 'video' and slide.video_source_type == 'external':
                slide.slide_icon_class = 'play_circle'

    @api.depends('external_video_url', 'local_video_id')
    def _compute_video_source_type(self):
        super()._compute_video_source_type()
        for slide in self:
            if slide.slide_category == 'video' and (slide.external_video_url or slide.local_video_id) \
                    and not slide.video_source_type:
                slide.video_source_type = 'external'

    def _watermark_identifier(self, user):
        """Which piece of identity gets burned over the video, per the
        'Watermark Shows' setting. Always falls back through the other
        options so a missing phone number never leaves the watermark blank
        (an unidentifiable watermark defeats the point)."""
        partner = user.partner_id
        email = user.email or user.email_normalized or partner.email or user.login or ''
        # Odoo 19 dropped res.partner.mobile (phone only); 18 still has both.
        mobile = partner.mobile if 'mobile' in partner._fields else ''
        phone = mobile or partner.phone or ''
        name = user.name or partner.name or ''

        choice = self.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.watermark_identifier', 'email'
        )
        if choice == 'phone':
            order = (phone, email, name)
        elif choice == 'name':
            order = (name, email, phone)
        elif choice == 'name_phone':
            order = (' '.join(p for p in (name, phone) if p), name, phone, email)
        else:
            order = (email, phone, name)
        for value in order:
            if value:
                return value
        return ''

    def _playback_resume_position(self):
        """Seconds this viewer had already watched, so the player can offer
        to resume. 0 for anonymous viewers (nothing to resume against)."""
        self.ensure_one()
        user = self.env.user
        if not user or user._is_public():
            return 0
        record = self.env['slide.slide.partner'].sudo().search([
            ('slide_id', '=', self.id), ('partner_id', '=', user.partner_id.id),
        ], limit=1)
        if not record or record.resume_position <= 5:
            return 0
        duration = record.watched_duration
        if not duration:
            return round(record.resume_position, 1)
        # Don't resume if they were essentially at the end - that just replays
        # the outro. The margin has to scale with length: a flat 15s would
        # treat almost ALL of a 20s clip as "finished" and always restart it.
        margin = min(15.0, duration * 0.05)
        if record.resume_position < duration - margin:
            return round(record.resume_position, 1)
        return 0

    def _parse_bunny_url(self, url):
        """Return (library_id, video_guid) or (None, None).

        Accepts a full iframe/play URL, a bare "libraryId/guid" pair, or (since
        Bunny's dashboard stopped showing a copyable link and now only exposes
        the Video GUID) a bare GUID on its own - resolved against the "Bunny
        Default Library ID" set in Settings > eLearning.
        """
        if not url:
            return None, None
        url = url.strip()
        m = BUNNY_RE.search(url)
        if m:
            return m.group(1), m.group(2)
        if BARE_BUNNY_GUID_RE.match(url):
            library_id = self.env['ir.config_parameter'].sudo().get_str(
                'website_slides_external_video.bunny_library_id'
            , False)
            if library_id:
                return library_id, url
        return None, None

    def _bunny_api_key(self):
        return self.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.bunny_api_key'
        , False)

    def _bunny_default_library_id(self):
        return self.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.bunny_library_id'
        , False)

    def _bunny_api_request(self, method, library_id, path, **kwargs):
        """Call the Bunny Stream management API (video.bunnycdn.com), which
        requires the library's AccessKey - unlike the public play-data/oembed
        endpoints used elsewhere in this module."""
        api_key = self._bunny_api_key()
        if not api_key:
            raise UserError(_(
                "Set a 'Bunny API Key' in Settings > eLearning first "
                "(Bunny dashboard: Library -> API -> Video Library API Key)."
            ))
        if not library_id:
            raise UserError(_(
                "Set a 'Bunny Default Library ID' in Settings > eLearning, "
                "or include a library id in the External Video URL."
            ))
        headers = kwargs.pop('headers', {})
        headers['AccessKey'] = api_key
        timeout = kwargs.pop('timeout', 30)
        try:
            return requests.request(
                method,
                'https://video.bunnycdn.com/library/%s%s' % (library_id, path),
                headers=headers, timeout=timeout, **kwargs
            )
        except requests.RequestException as e:
            raise UserError(_("Could not reach Bunny Stream: %s", e))

    def action_fetch_bunny_hls_url(self):
        """Resolve the pasted Bunny GUID to a direct HLS playlist URL via
        Bunny's public (unauthenticated) 'Get Video Play Data' endpoint, and
        switch this slide to play it through our own HLS player (with
        watermark) instead of Bunny's iframe."""
        self.ensure_one()
        library_id, guid = self._parse_bunny_url(self.external_video_url)
        if not library_id or not guid:
            raise UserError(_(
                "Could not determine the Bunny Library ID / Video GUID from "
                "this URL. Paste a Bunny iframe/play URL, a 'libraryId/guid' "
                "pair, or set a 'Bunny Default Library ID' in Settings > "
                "eLearning and paste just the Video GUID."
            ))
        # If an API key is configured, check the video is actually playable
        # first - avoids fetching play data for a video that's still
        # processing or failed to encode. While we have this info anyway,
        # also apply duration/thumbnail/status onto the slide.
        if self._bunny_api_key():
            info = self._bunny_get_video_info(library_id, guid)
            self._apply_bunny_info(info)
            # Commit now: if the play-data fetch below fails, we still want
            # to keep the duration/thumbnail/status we just pulled rather
            # than losing it to the rollback of the whole action.
            self.env.cr.commit()
            status = info.get('status')
            if status in BUNNY_FAILED_STATUSES:
                raise UserError(_(
                    "This video's Bunny status is '%s' - it will not become "
                    "playable. Re-upload it.", BUNNY_STATUS_LABELS.get(status, status)
                ))
            if status not in BUNNY_PLAYABLE_STATUSES:
                raise UserError(_(
                    "This video is still processing on Bunny (status: %s, "
                    "%s%% encoded). Try again shortly.",
                    BUNNY_STATUS_LABELS.get(status, status), info.get('encodeProgress', 0)
                ))
        # Bunny's "Block direct URL file access" checks the Referer header
        # against the library's Allowed domains - a browser sends this
        # automatically, but our server-to-server call doesn't, and would
        # be rejected outright regardless of what's in that allowlist.
        # Identify this request as coming from our own site, truthfully.
        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', False) or ''
        try:
            response = requests.get(
                'https://video.bunnycdn.com/play/%s/%s' % (library_id, guid),
                headers={'Referer': base_url} if base_url else {},
                timeout=15,
            )
        except requests.RequestException as e:
            raise UserError(_("Could not reach Bunny Stream: %s", e))

        if response.status_code >= 400:
            raise UserError(_(
                "Bunny returned an error (%s) fetching play data for this video.",
                response.status_code
            ))
        # Check content type BEFORE attempting to parse JSON: requests'
        # JSONDecodeError is (in recent versions) ALSO a RequestException
        # subclass, so catching it via `except requests.RequestException`
        # above would silently swallow this case with the wrong message.
        if 'application/json' not in (response.headers.get('Content-Type') or ''):
            # Bunny returns HTTP 200 with an HTML "403 Forbidden" page (not a
            # real 403 status) when a library's "Block direct URL file
            # access" security setting rejects the request for having no
            # allowed referrer - which a server-to-server call from Odoo
            # never has.
            raise UserError(_(
                "Bunny rejected this request instead of returning video "
                "data. If 'Block direct URL file access' is enabled on this "
                "library (Bunny -> Security), add your Odoo site's domain "
                "to 'Allowed domains' there, or turn that setting off, then "
                "try again."
            ))
        try:
            data = response.json()
        except ValueError:
            raise UserError(_("Bunny Stream returned an unexpected (non-JSON) response."))

        playlist_url = data.get('videoPlaylistUrl')
        if not playlist_url:
            raise UserError(_(
                "Bunny did not return a playlist URL for this video. It may "
                "still be processing, or the library may require a signed "
                "token to fetch play data."
            ))
        self.write({
            'external_video_url': playlist_url,
            'external_video_kind': 'hls',
        })

    def _bunny_get_video_info(self, library_id, guid):
        response = self._bunny_api_request('GET', library_id, '/videos/%s' % guid)
        if response.status_code != 200:
            raise UserError(_(
                "Bunny returned an error (%s) fetching this video's info: %s",
                response.status_code, response.text[:300]
            ))
        try:
            return response.json()
        except ValueError:
            raise UserError(_("Bunny Stream returned an unexpected (non-JSON) response."))

    def _apply_bunny_info(self, info):
        """Apply duration/thumbnail/status from a Bunny get-video response
        onto this slide. Best-effort: thumbnail download failures don't
        block the rest from being saved."""
        self.ensure_one()
        status = info.get('status')
        vals = {
            'bunny_encode_progress': info.get('encodeProgress') or 0,
            'bunny_status': BUNNY_STATUS_LABELS.get(status, status),
        }
        if info.get('length'):
            vals['completion_time'] = info['length'] / 3600.0  # seconds -> hours
        thumbnail_url = info.get('thumbnailUrl')
        if thumbnail_url:
            try:
                img_resp = requests.get(thumbnail_url, timeout=15)
                img_resp.raise_for_status()
                vals['image_1920'] = base64.b64encode(img_resp.content)
            except requests.RequestException:
                _logger.warning("Could not download Bunny thumbnail for slide %s", self.id)
        self.write(vals)

    def action_refresh_bunny_info(self):
        """Pull title/duration/thumbnail/status from Bunny and update this
        slide. Requires a 'Bunny API Key' in Settings > eLearning."""
        self.ensure_one()
        library_id, guid = self._parse_bunny_url(self.external_video_url)
        if not library_id or not guid:
            raise UserError(_("Could not determine the Bunny Library ID / Video GUID from this URL."))
        info = self._bunny_get_video_info(library_id, guid)
        self._apply_bunny_info(info)
        status = info.get('status')

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Bunny video status: %s', BUNNY_STATUS_LABELS.get(status, status)),
                'message': _('Encode progress: %s%%', info.get('encodeProgress', 0)),
                'type': 'success' if status == 4 else 'warning',
                'sticky': False,
            },
        }

    def action_delete_bunny_video(self):
        """Permanently delete this video from Bunny Stream. Requires a
        'Bunny API Key' in Settings > eLearning. The button asks for
        confirmation before calling this (this method itself does not)."""
        self.ensure_one()
        library_id, guid = self._parse_bunny_url(self.external_video_url)
        if not library_id or not guid:
            raise UserError(_("Could not determine the Bunny Library ID / Video GUID from this URL."))
        response = self._bunny_api_request('DELETE', library_id, '/videos/%s' % guid)
        if response.status_code not in (200, 404):
            raise UserError(_(
                "Bunny could not delete this video (%s): %s",
                response.status_code, response.text[:300]
            ))
        self.write({'external_video_url': False})

    def action_open_bunny_upload_wizard(self):
        self.ensure_one()
        channel = self.channel_id
        library_id = channel._bunny_resolve_library_id() if channel else self._bunny_default_library_id()
        collection_id = channel._bunny_resolve_collection_id() if channel else self.env[
            'ir.config_parameter'].sudo().get_str('website_slides_external_video.bunny_collection_id', False)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Upload Video to Bunny Stream'),
            'res_model': 'website.slides.external.video.bunny.upload.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_slide_id': self.id,
                'default_title': self.name,
                'default_library_id': library_id,
                'default_collection_id': collection_id or False,
            },
        }

    def action_open_local_upload_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Upload Video to Odoo'),
            'res_model': 'website.slides.external.video.local.upload.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_slide_id': self.id,
                'default_channel_id': self.channel_id.id if self.channel_id else False,
                'default_name': self.name,
            },
        }

    def action_pick_local_video(self):
        """Attach a video already uploaded to Odoo (by anyone) to this lesson,
        instead of uploading the same file again."""
        self.ensure_one()
        channel = self.channel_id
        domain = ['|', ('channel_id', '=', channel.id), ('channel_id', '=', False)] if channel else []
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pick an Odoo Video for "%s"', self.name),
            'res_model': 'website.slides.external.video.local',
            'view_mode': 'list,form',
            'domain': domain,
            'context': {
                'target_slide_id': self.id,
                'default_channel_id': channel.id if channel else False,
            },
        }

    def action_pick_bunny_video(self):
        """Browse videos already uploaded to this course's Bunny library
        (synced locally if not yet synced) and attach one to this slide,
        instead of uploading a new file."""
        self.ensure_one()
        channel = self.channel_id
        library_id = channel._bunny_resolve_library_id() if channel else self._bunny_default_library_id()
        BunnyVideo = self.env['website.slides.external.video.bunny.video']
        existing = BunnyVideo.search([('channel_id', '=', channel.id)]) if channel else BunnyVideo.browse()
        if not existing:
            collection_id = channel._bunny_resolve_collection_id() if channel else False
            BunnyVideo.action_sync_channel_from_bunny(channel.id if channel else False, library_id, collection_id)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pick a Bunny Video for "%s"', self.name),
            'res_model': 'website.slides.external.video.bunny.video',
            'view_mode': 'list,form',
            'domain': [('channel_id', '=', channel.id)] if channel else [],
            'context': {'target_slide_id': self.id, 'default_channel_id': channel.id if channel else False},
        }

    def write(self, vals):
        result = super().write(vals)
        if 'name' in vals:
            for slide in self:
                if slide.slide_category == 'video' and slide.external_video_kind == 'bunny' \
                        and slide.external_video_url and slide._bunny_api_key():
                    slide._bunny_sync_title()
        return result

    def _bunny_sync_title(self):
        """Best-effort: push this slide's name as the video title on Bunny.
        Never blocks/breaks saving the slide if Bunny is unreachable."""
        self.ensure_one()
        library_id, guid = self._parse_bunny_url(self.external_video_url)
        if not library_id or not guid:
            return
        try:
            response = self._bunny_api_request(
                'POST', library_id, '/videos/%s' % guid,
                json={'title': self.name}, headers={'Content-Type': 'application/json'},
            )
            if response.status_code != 200:
                _logger.warning(
                    "Bunny title sync failed for slide %s (%s): %s",
                    self.id, response.status_code, response.text[:300]
                )
        except UserError as e:
            _logger.warning("Bunny title sync failed for slide %s: %s", self.id, e)

    # depends_context('uid') is essential, not cosmetic: the embed code carries
    # a per-viewer watermark and that viewer's resume position. Without it Odoo
    # caches one user's embed code and serves it to the next user, so viewer B
    # would see viewer A's email burned over the video.
    @api.depends_context('uid')
    @api.depends('external_video_url', 'external_video_kind', 'external_video_proxy', 'local_video_id')
    def _compute_embed_code(self):
        super()._compute_embed_code()
        user = self.env.user
        # Public/anonymous visitors: no watermark.
        # Logged-in users: whichever identifier the admin picked in
        # Settings > eLearning, falling back so the watermark is never blank.
        if user and not user._is_public():
            email = self._watermark_identifier(user)
            now = fields.Datetime.context_timestamp(self, fields.Datetime.now()).strftime('%Y-%m-%d %H:%M')
            ip = ''
            if request and request.httprequest:
                ip = (
                    request.httprequest.headers.get('X-Forwarded-For', '').split(',')[0].strip()
                    or request.httprequest.remote_addr
                    or ''
                )
            parts = [p for p in (email, now, ip) if p]
            watermark_text = ' • '.join(parts)
        else:
            watermark_text = ''

        for slide in self:
            if not (slide.slide_category == 'video'
                    and slide.video_source_type == 'external'
                    and (slide.external_video_url or slide.local_video_id)):
                continue

            kind = slide.external_video_kind or 'hls'

            if kind == 'bunny':
                # Bunny serves its own player in a cross-origin iframe. We can't
                # draw *inside* it, but we can wrap it and lay the watermark over
                # the top - visually identical to the HLS path, and exactly as
                # robust (both are DOM overlays). Playback position/progress is
                # read back through Bunny's player.js postMessage API.
                lib, guid = slide._parse_bunny_url(slide.external_video_url)
                if lib and guid:
                    # player.mediadelivery.net is Bunny's current documented embed
                    # domain (their Web Components player); iframe.mediadelivery.net
                    # still works but is the older/legacy one.
                    src = 'https://player.mediadelivery.net/embed/%s/%s' % (lib, guid)
                    qs_extra = ''
                    # Strict mode: sign the URL with the library token auth key.
                    ICP = self.env['ir.config_parameter'].sudo()
                    mode = ICP.get_str('website_slides_external_video.bunny_security_mode', 'flexible')
                    if mode == 'strict':
                        token_enabled = ICP.get_str(
                            'website_slides_external_video.bunny_token_auth_enabled', 'False'
                        ) in ('True', '1', 'true')
                        token_key = ICP.get_str('website_slides_external_video.bunny_token_key', '') or ''
                        if token_enabled and token_key:
                            try:
                                expiry_min = int(ICP.get_str(
                                    'website_slides_external_video.bunny_token_expiry_minutes', '60'
                                ) or 60)
                            except ValueError:
                                expiry_min = 60
                            expires = int(time.time()) + expiry_min * 60
                            # Bunny algorithm: SHA256_HEX(token_key + video_guid + expires)
                            digest = hashlib.sha256(
                                ('%s%s%d' % (token_key, guid, expires)).encode('utf-8')
                            ).hexdigest()
                            qs_extra = '&token=%s&expires=%d' % (digest, expires)
                    # allowfullscreen is deliberately omitted: Bunny's own
                    # fullscreen would promote the iframe itself, which would
                    # leave our watermark behind. We provide a fullscreen
                    # button on the wrapper instead, so the overlay follows.
                    embed = Markup(
                        '<div class="o_wslides_bunny_wrapper"'
                        ' data-slide-id="%s" data-watermark="%s" data-resume="%s">'
                        '<iframe class="o_wslides_bunny_iframe" src="%s'
                        '?autoplay=false&loop=false&muted=false&preload=true&responsive=true%s"'
                        ' loading="lazy"'
                        ' allow="accelerometer; gyroscope; autoplay; encrypted-media; picture-in-picture;"'
                        '></iframe>'
                        '<div class="o_wslides_external_video_watermark"></div>'
                        '<button type="button" class="o_wslides_bunny_fs"'
                        ' title="Fullscreen" aria-label="Fullscreen">&#9974;</button>'
                        '</div>'
                    ) % (slide.id, watermark_text, slide._playback_resume_position(), src, qs_extra)
                else:
                    embed = Markup(
                        '<div style="color:#fff; padding:20px; background:#400;">'
                        'Invalid Bunny Stream URL. Paste an iframe / play URL '
                        'or a <em>libraryId/videoGuid</em> pair.</div>'
                    )
                slide.embed_code = embed
                slide.embed_code_external = embed
                continue

            # Odoo-hosted upload: stream it from our own controller. Uses the
            # same <video> wrapper as MP4, so watermark / no-download /
            # progress tracking all come along unchanged.
            if kind == 'local':
                if not slide.local_video_id:
                    continue
                # sudo() so students/anonymous previewers don't need read
                # access to the video library just to render the player. The
                # URL itself is access-checked by the streaming controller.
                url = slide.local_video_id.sudo().video_url()
                slide.embed_code = Markup(
                    '<div class="o_wslides_external_video_wrapper"'
                    ' data-video-url="%s" data-video-kind="mp4" data-watermark="%s"'
                    ' data-slide-id="%s" data-resume="%s">'
                    '<video class="o_wslides_external_video" controls'
                    ' controlsList="nodownload noplaybackrate"'
                    ' disablePictureInPicture oncontextmenu="return false;" playsinline></video>'
                    '<div class="o_wslides_external_video_watermark"></div>'
                    '</div>'
                ) % (url, watermark_text, slide.id, slide._playback_resume_position())
                slide.embed_code_external = slide.embed_code
                continue

            # HLS or MP4 path (original behaviour, with optional Odoo proxy)
            if slide.external_video_proxy:
                basename = slide.external_video_url.rsplit('/', 1)[-1] or 'video'
                url = '/elearning/video/%s/%s' % (slide.id, basename)
            else:
                url = slide.external_video_url

            slide.embed_code = Markup(
                '<div class="o_wslides_external_video_wrapper"'
                ' data-video-url="%s" data-video-kind="%s" data-watermark="%s"'
                ' data-slide-id="%s" data-resume="%s">'
                '<video class="o_wslides_external_video" controls'
                ' controlsList="nodownload noplaybackrate"'
                ' disablePictureInPicture oncontextmenu="return false;" playsinline></video>'
                '<div class="o_wslides_external_video_watermark"></div>'
                '</div>'
            ) % (url, kind, watermark_text, slide.id, slide._playback_resume_position())
            slide.embed_code_external = slide.embed_code
