# -*- coding: utf-8 -*-
import re

from odoo import api, fields, models

# Matches the id out of any common YouTube URL shape (watch?v=, youtu.be/,
# an existing /embed/, with or without extra query params after the id).
YOUTUBE_RE = re.compile(
    r'(?:youtube(?:-nocookie)?\.com/(?:watch\?v=|embed/)|youtu\.be/)'
    r'([A-Za-z0-9_-]{11})'
)
VIMEO_RE = re.compile(r'vimeo\.com/(?:video/)?(\d+)')


class HotelVideoMixin(models.AbstractModel):
    """A YouTube or Vimeo link that plays inline instead of just linking out.

    One field, shared, because a guest reading about a room, a treatment or a
    ride wants to see it move, not follow a link away from the page they were
    on. Any URL shape a guest would actually paste (a share link, a bare
    youtu.be link, one already pointing at /embed/) resolves to the right
    embeddable player URL; anything unrecognised is left alone so the field
    still holds whatever was typed even if it cannot be embedded.
    """

    _name = 'hotel.video.mixin'
    _description = 'Embeddable Video Link'

    video_url = fields.Char(
        string='Video URL',
        help="A YouTube or Vimeo link. Played inline on the website, not "
             "just linked to.",
    )
    video_embed_url = fields.Char(
        compute='_compute_video_embed_url',
        help="The embeddable player URL resolved from video_url, or empty "
             "if the link is not a recognised YouTube/Vimeo URL.",
    )

    @api.depends('video_url')
    def _compute_video_embed_url(self):
        for record in self:
            record.video_embed_url = record._video_embed_url_for(
                record.video_url
            )

    @api.model
    def _video_embed_url_for(self, url):
        if not url:
            return False
        match = YOUTUBE_RE.search(url)
        if match:
            return f'https://www.youtube.com/embed/{match.group(1)}'
        match = VIMEO_RE.search(url)
        if match:
            return f'https://player.vimeo.com/video/{match.group(1)}'
        return False
