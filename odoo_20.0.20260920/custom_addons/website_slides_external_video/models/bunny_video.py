# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
import base64
import logging

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .slide_slide import BUNNY_STATUS_LABELS

_logger = logging.getLogger(__name__)


class BunnyVideo(models.Model):
    """Local mirror of a Bunny Stream video, so it can be browsed, searched
    and thumbnail-previewed inside Odoo (via 'Sync from Bunny'/List Videos)
    without re-fetching the whole library from Bunny on every page view."""
    _name = 'website.slides.external.video.bunny.video'
    _description = 'Bunny Stream Video'
    _order = 'date_uploaded desc'

    channel_id = fields.Many2one('slide.channel', string='Course', ondelete='cascade')
    library_id = fields.Char(required=True)
    guid = fields.Char('Video GUID', required=True)
    title = fields.Char()
    status = fields.Selection(
        [(str(k), v) for k, v in BUNNY_STATUS_LABELS.items()],
        string='Status', readonly=True,
    )
    encode_progress = fields.Integer('Encode %', readonly=True)
    length_seconds = fields.Integer('Duration (s)', readonly=True)
    length_hours = fields.Float('Duration', compute='_compute_length_hours', help="HH:MM")
    views = fields.Integer(readonly=True)
    collection_id = fields.Char('Collection GUID')
    collection_name = fields.Char(readonly=True)
    date_uploaded = fields.Datetime(readonly=True)
    thumbnail = fields.Image('Thumbnail', max_width=320, max_height=320)
    engagement_score = fields.Float('Engagement Score', readonly=True, help="0-100. Fetched on demand via 'Fetch Statistics'.")

    _guid_uniq = models.Constraint(
        'unique(library_id, guid)',
        "This Bunny video is already synced.",
    )

    def name_get(self):
        return [(rec.id, rec.title or rec.guid) for rec in self]

    @api.depends('length_seconds')
    def _compute_length_hours(self):
        for rec in self:
            rec.length_hours = (rec.length_seconds or 0) / 3600.0

    @api.model
    def action_sync_channel_from_bunny(self, channel_id, library_id, collection_id=False):
        """Fetch (or refresh) all videos in `library_id` (optionally filtered
        to `collection_id`) from Bunny and mirror them locally, linked to
        `channel_id`. Existing local records for the same guid are updated,
        not duplicated."""
        api_key = self.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.bunny_api_key'
        , False)
        if not api_key:
            raise UserError(_("Set a 'Bunny API Key' in Settings > eLearning first."))
        if not library_id:
            raise UserError(_(
                "No Bunny library set for this course, and no global 'Bunny "
                "Default Library ID' in Settings > eLearning either."
            ))

        collection_names = self._bunny_fetch_collection_names(library_id, api_key)

        params = {'itemsPerPage': 100, 'page': 1}
        if collection_id:
            params['collection'] = collection_id

        page = 1
        synced = self.browse()
        while True:
            params['page'] = page
            try:
                response = requests.get(
                    'https://video.bunnycdn.com/library/%s/videos' % library_id,
                    headers={'AccessKey': api_key}, params=params, timeout=30,
                )
            except requests.RequestException as e:
                raise UserError(_("Could not reach Bunny Stream: %s", e))
            if response.status_code != 200:
                raise UserError(_(
                    "Bunny returned an error (%s) listing videos: %s",
                    response.status_code, response.text[:300]
                ))
            data = response.json()
            items = data.get('items', [])
            for item in items:
                synced |= self._upsert_from_bunny_data(channel_id, library_id, item, collection_names)
            total_items = data.get('totalItems', len(items))
            if page * params['itemsPerPage'] >= total_items or not items:
                break
            page += 1
        return synced

    @api.model
    def _bunny_fetch_collection_names(self, library_id, api_key):
        names = {}
        try:
            response = requests.get(
                'https://video.bunnycdn.com/library/%s/collections' % library_id,
                headers={'AccessKey': api_key}, params={'itemsPerPage': 100}, timeout=15,
            )
            if response.status_code == 200:
                for item in response.json().get('items', []):
                    if item.get('guid'):
                        names[item['guid']] = item.get('name')
        except requests.RequestException:
            pass
        return names

    def _upsert_from_bunny_data(self, channel_id, library_id, data, collection_names=None):
        collection_names = collection_names or {}
        guid = data.get('guid')
        record = self.search([('library_id', '=', library_id), ('guid', '=', guid)], limit=1)
        vals = {
            'channel_id': channel_id,
            'library_id': library_id,
            'guid': guid,
            'title': data.get('title'),
            'status': str(data.get('status')) if data.get('status') is not None else False,
            'encode_progress': data.get('encodeProgress') or 0,
            'length_seconds': data.get('length') or 0,
            'views': data.get('views') or 0,
            'collection_id': data.get('collectionId') or False,
            'collection_name': collection_names.get(data.get('collectionId')) or False,
            'date_uploaded': (data.get('dateUploaded') or '').replace('T', ' ').split('.')[0] or False,
        }
        thumbnail_url = data.get('thumbnailUrl')
        if thumbnail_url:
            try:
                img_resp = requests.get(thumbnail_url, timeout=15)
                if img_resp.status_code == 200:
                    vals['thumbnail'] = base64.b64encode(img_resp.content)
            except requests.RequestException:
                pass
        if record:
            record.write(vals)
        else:
            record = self.create(vals)
        return record

    def action_refresh(self):
        for rec in self:
            api_key = self.env['ir.config_parameter'].sudo().get_str(
                'website_slides_external_video.bunny_api_key'
            , False)
            if not api_key:
                raise UserError(_("Set a 'Bunny API Key' in Settings > eLearning first."))
            try:
                response = requests.get(
                    'https://video.bunnycdn.com/library/%s/videos/%s' % (rec.library_id, rec.guid),
                    headers={'AccessKey': api_key}, timeout=15,
                )
            except requests.RequestException as e:
                raise UserError(_("Could not reach Bunny Stream: %s", e))
            if response.status_code != 200:
                raise UserError(_(
                    "Bunny returned an error (%s) fetching this video: %s",
                    response.status_code, response.text[:300]
                ))
            data = response.json()
            collection_names = {}
            if data.get('collectionId'):
                collection_names = rec._bunny_fetch_collection_names(rec.library_id, api_key)
            rec._upsert_from_bunny_data(rec.channel_id.id, rec.library_id, data, collection_names)

    def action_fetch_statistics(self):
        api_key = self.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.bunny_api_key'
        , False)
        if not api_key:
            raise UserError(_("Set a 'Bunny API Key' in Settings > eLearning first."))
        for rec in self:
            try:
                response = requests.get(
                    'https://video.bunnycdn.com/library/%s/statistics' % rec.library_id,
                    headers={'AccessKey': api_key}, params={'videoGuid': rec.guid}, timeout=15,
                )
            except requests.RequestException as e:
                raise UserError(_("Could not reach Bunny Stream: %s", e))
            if response.status_code == 200:
                rec.engagement_score = response.json().get('engagementScore') or 0.0
            else:
                _logger.warning(
                    "Bunny statistics fetch failed for video %s (%s): %s",
                    rec.guid, response.status_code, response.text[:300]
                )

    def action_delete_from_bunny(self):
        api_key = self.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.bunny_api_key'
        , False)
        if not api_key:
            raise UserError(_("Set a 'Bunny API Key' in Settings > eLearning first."))
        for rec in self:
            try:
                response = requests.delete(
                    'https://video.bunnycdn.com/library/%s/videos/%s' % (rec.library_id, rec.guid),
                    headers={'AccessKey': api_key}, timeout=15,
                )
            except requests.RequestException as e:
                raise UserError(_("Could not reach Bunny Stream: %s", e))
            if response.status_code not in (200, 404):
                raise UserError(_(
                    "Bunny could not delete this video (%s): %s",
                    response.status_code, response.text[:300]
                ))
        self.unlink()

    def action_use_in_slide(self):
        """Attach this video to the slide that opened the picker. Only
        available when opened from a slide's 'Pick from Bunny Library'
        button, which sets 'target_slide_id' in context."""
        self.ensure_one()
        slide_id = self.env.context.get('target_slide_id')
        if not slide_id:
            raise UserError(_(
                "Open this from a video's 'Pick from Bunny Library' button "
                "so this action knows which slide to attach the video to."
            ))
        self.env['slide.slide'].browse(slide_id).write({
            'external_video_url': self.guid,
            'external_video_kind': 'bunny',
        })
        return {'type': 'ir.actions.act_window_close'}
