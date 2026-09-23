# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
import requests

from odoo import _, api, fields, models


class SlideChannel(models.Model):
    _inherit = 'slide.channel'

    bunny_collection_id = fields.Selection(
        selection='_selection_bunny_collection_id',
        string='Bunny Collection',
        help="Videos uploaded to this course default into this collection. "
             "Fetched live from Bunny for the 'Bunny Default Library ID' set "
             "in Settings > eLearning (the library itself is global - only "
             "the collection can be set per course)."
    )
    bunny_video_count = fields.Integer(compute='_compute_bunny_video_count')
    local_video_count = fields.Integer(compute='_compute_local_video_count')

    def _compute_local_video_count(self):
        by_id = {}
        if self.ids:
            for channel, count in self.env['website.slides.external.video.local']._read_group(
                [('channel_id', 'in', self.ids)], ['channel_id'], ['__count'],
            ):
                by_id[channel.id] = count
        for channel in self:
            channel.local_video_count = by_id.get(channel.id, 0)

    def action_view_local_videos(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Odoo Videos - %s', self.name),
            'res_model': 'website.slides.external.video.local',
            'view_mode': 'list,form',
            'domain': [('channel_id', '=', self.id)],
            'context': {'default_channel_id': self.id},
        }

    @api.model
    def _selection_bunny_collection_id(self):
        options = [('', _('No collection (default)'))]
        library_id = self.env.context.get('default_bunny_library_id') or self.env[
            'ir.config_parameter'].sudo().get_str('website_slides_external_video.bunny_library_id', False)
        api_key = self.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.bunny_api_key'
        , False)
        if not (library_id and api_key):
            return options
        try:
            response = requests.get(
                'https://video.bunnycdn.com/library/%s/collections' % library_id,
                headers={'AccessKey': api_key}, params={'itemsPerPage': 100}, timeout=15,
            )
            if response.status_code == 200:
                for item in response.json().get('items', []):
                    guid = item.get('guid')
                    if guid:
                        options.append((guid, item.get('name') or guid))
        except requests.RequestException:
            pass
        return options

    def _bunny_resolve_library_id(self):
        self.ensure_one()
        return self.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.bunny_library_id'
        , False)

    def _bunny_resolve_collection_id(self):
        self.ensure_one()
        return self.bunny_collection_id or self.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.bunny_collection_id'
        , False)

    def _compute_bunny_video_count(self):
        by_id = {}
        if self.ids:
            for channel, count in self.env['website.slides.external.video.bunny.video']._read_group(
                [('channel_id', 'in', self.ids)], ['channel_id'], ['__count'],
            ):
                by_id[channel.id] = count
        for channel in self:
            channel.bunny_video_count = by_id.get(channel.id, 0)

    def action_view_bunny_videos(self):
        self.ensure_one()
        library_id = self._bunny_resolve_library_id()
        if library_id and self.env['ir.config_parameter'].sudo().get_str('website_slides_external_video.bunny_api_key', False):
            self.env['website.slides.external.video.bunny.video'].action_sync_channel_from_bunny(
                self.id, library_id, self._bunny_resolve_collection_id()
            )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bunny Videos - %s', self.name),
            'res_model': 'website.slides.external.video.bunny.video',
            'view_mode': 'list,form',
            'domain': [('channel_id', '=', self.id)],
            'context': {
                'default_channel_id': self.id,
                'default_library_id': library_id,
            },
        }
