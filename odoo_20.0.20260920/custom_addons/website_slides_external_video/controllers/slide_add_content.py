# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
from urllib.parse import urlparse

from odoo import http
from odoo.http import request

from odoo.addons.website_slides.controllers.main import WebsiteSlides
from odoo.addons.website_slides_external_video.models.slide_slide import BARE_BUNNY_GUID_RE, BUNNY_RE


class WebsiteSlidesExternalVideoUpload(WebsiteSlides):
    """Let the website 'Add Content > Video' dialog accept a self-hosted
    HLS/MP4 URL, not only YouTube / Vimeo / Google Drive links.

    Without this override, pasting a self-hosted URL into that dialog fails
    with "Could not find your video..." because website_slides only knows
    how to recognize those three video sources. A recognized URL is left
    untouched and still goes through the normal (YouTube/Vimeo/Drive) flow;
    an unrecognized one is routed to external_video_url instead.
    """

    @http.route()
    def prepare_preview(self, channel_id, slide_category, url=None):
        if slide_category == 'video' and url and not self._is_known_video_source(channel_id, url):
            return {'name': self._external_video_default_name(url)}
        return super().prepare_preview(channel_id, slide_category, url=url)

    @http.route()
    def create_slide(self, *args, **post):
        url = post.get('video_url')
        if post.get('slide_category') == 'video' and url \
                and not self._is_known_video_source(post.get('channel_id'), url):
            post = dict(post)
            post.pop('video_url', None)
            post['external_video_url'] = url
            post['external_video_kind'] = self._guess_external_video_kind(url)
        return super().create_slide(*args, **post)

    def _get_valid_slide_post_values(self):
        result = super()._get_valid_slide_post_values()
        result += ['external_video_url', 'external_video_kind']
        return result

    @staticmethod
    def _is_known_video_source(channel_id, url):
        """True if `url` matches a source website_slides natively supports
        (YouTube/Vimeo/Google Drive) or isn't a usable http(s) URL at all
        (in which case core's own validation should produce the error)."""
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            # Bare Bunny Video GUID (Bunny's dashboard no longer shows a full
            # link) - treat as external only if a default library is set,
            # otherwise fall through to core's normal error.
            if BARE_BUNNY_GUID_RE.match(url.strip()):
                library_id = request.env['ir.config_parameter'].sudo().get_str(
                    'website_slides_external_video.bunny_library_id'
                , False)
                return not bool(library_id)
            return True
        slide = request.env['slide.slide'].new({
            'channel_id': int(channel_id) if channel_id else False,
            'slide_category': 'video',
            'url': url,
        })
        return bool(slide.video_source_type)

    @staticmethod
    def _guess_external_video_kind(url):
        # BUNNY_RE alone is too loose (any "<digits>/<hex>" segment) to safely
        # auto-guess from; only classify as Bunny when the host confirms it,
        # matching how a user would actually paste a Bunny iframe/play URL.
        if 'mediadelivery.net' in url.lower() and BUNNY_RE.search(url):
            return 'bunny'
        if BARE_BUNNY_GUID_RE.match(url.strip()):
            return 'bunny'
        if url.lower().split('?')[0].endswith(('.mp4', '.webm')):
            return 'mp4'
        return 'hls'

    @staticmethod
    def _external_video_default_name(url):
        basename = urlparse(url).path.rsplit('/', 1)[-1] or 'External Video'
        name = basename.rsplit('.', 1)[0] if '.' in basename else basename
        name = name.replace('_', ' ').replace('-', ' ').strip() or 'External Video'
        return name.title()
