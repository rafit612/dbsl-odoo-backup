# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
import base64

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BunnyVideoUploadWizard(models.TransientModel):
    _name = 'website.slides.external.video.bunny.upload.wizard'
    _description = 'Upload Video to Bunny Stream'

    slide_id = fields.Many2one('slide.slide', required=True, ondelete='cascade')
    title = fields.Char(required=True)
    video_file = fields.Binary('Video File', required=True, attachment=False)
    video_filename = fields.Char('Filename')

    collection_id = fields.Selection(
        selection='_selection_collection_id',
        string='Collection',
        help="Fetched live from Bunny for the Library ID above (as shown when "
             "this wizard opened). Leave on 'No collection' to upload without "
             "one, or fill in 'Create New Collection' below instead."
    )
    new_collection_name = fields.Char(
        'Or Create New Collection',
        help="Optional. If set, a new collection with this name is created in "
             "the library first, and the video is uploaded into it (takes "
             "priority over the Collection dropdown above)."
    )

    @api.model
    def _selection_collection_id(self):
        options = [('', _('No collection (library default)'))]
        library_id = self.env.context.get('default_library_id') or self.env[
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
                seen = set()
                for item in response.json().get('items', []):
                    guid = item.get('guid')
                    if guid:
                        options.append((guid, item.get('name') or guid))
                        seen.add(guid)
                default_collection_id = self.env.context.get('default_collection_id')
                if default_collection_id and default_collection_id not in seen:
                    options.append((default_collection_id, _('%s (default, not found)', default_collection_id)))
        except requests.RequestException:
            pass  # dropdown just falls back to "No collection" - not worth blocking wizard load over
        return options

    def action_upload(self):
        self.ensure_one()
        slide = self.slide_id
        library_id = (slide._bunny_default_library_id() or '').strip()
        if not library_id:
            raise UserError(_(
                "Set a 'Bunny Default Library ID' in Settings > eLearning first."
            ))
        if not slide._bunny_api_key():
            raise UserError(_("Set a 'Bunny API Key' in Settings > eLearning first."))

        collection_id = (self.collection_id or '').strip() or None
        if self.new_collection_name:
            response = slide._bunny_api_request(
                'POST', library_id, '/collections',
                json={'name': self.new_collection_name},
                headers={'Content-Type': 'application/json'},
            )
            if response.status_code not in (200, 201):
                raise UserError(_(
                    "Could not create the collection '%s' (%s): %s",
                    self.new_collection_name, response.status_code, response.text[:300]
                ))
            collection_id = response.json().get('guid')

        create_body = {'title': self.title}
        if collection_id:
            create_body['collectionId'] = collection_id
        create_resp = slide._bunny_api_request(
            'POST', library_id, '/videos',
            json=create_body, headers={'Content-Type': 'application/json'},
        )
        if create_resp.status_code not in (200, 201):
            raise UserError(_(
                "Bunny rejected the video creation request (%s): %s",
                create_resp.status_code, create_resp.text[:300]
            ))
        guid = create_resp.json().get('guid')
        if not guid:
            raise UserError(_("Bunny did not return a video GUID."))

        video_bytes = base64.b64decode(self.video_file)
        try:
            upload_resp = slide._bunny_api_request(
                'PUT', library_id, '/videos/%s' % guid,
                data=video_bytes,
                headers={'Content-Type': 'application/octet-stream'},
                timeout=600,
            )
        except UserError:
            # Video object exists on Bunny even though the upload call itself
            # failed (e.g. network drop mid-upload) - tell the user its GUID
            # so they don't end up with an orphaned, silently-empty video.
            raise UserError(_(
                "The video object was created on Bunny (GUID %s) but the file "
                "upload failed or timed out. Check your connection and library "
                "storage quota, then either retry manually or delete GUID %s "
                "from your Bunny dashboard.", guid, guid
            ))
        if upload_resp.status_code not in (200, 201):
            raise UserError(_(
                "The video object was created on Bunny (GUID %s) but the file "
                "upload failed (%s): %s", guid, upload_resp.status_code, upload_resp.text[:300]
            ))

        slide.write({
            'external_video_url': guid,
            'external_video_kind': 'bunny',
        })
        # Best-effort: Bunny sometimes has duration/thumbnail available
        # within moments of upload (from container metadata), even before
        # encoding finishes. Not fatal if it doesn't - "Refresh Info from
        # Bunny" will pick it up later once encoding completes.
        try:
            info = slide._bunny_get_video_info(library_id, guid)
            slide._apply_bunny_info(info)
        except UserError:
            pass
        return {'type': 'ir.actions.act_window_close'}
