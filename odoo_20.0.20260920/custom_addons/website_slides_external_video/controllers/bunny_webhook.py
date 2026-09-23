# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
import hashlib
import hmac
import json
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

# Bunny's WEBHOOK status codes - a DIFFERENT enumeration from the "status"
# field returned by GET /videos/{id} (see BUNNY_STATUS_LABELS in slide_slide.py).
# Mixing the two up mislabels everything past code 3.
BUNNY_WEBHOOK_STATUS_LABELS = {
    0: 'Queued', 1: 'Processing', 2: 'Encoding', 3: 'Finished',
    4: 'Resolution Finished (Playable)', 5: 'Failed',
    6: 'Presigned Upload Started', 7: 'Presigned Upload Finished', 8: 'Presigned Upload Failed',
    9: 'Captions Generated', 10: 'Title/Description Generated',
}
# Codes where the video is at least playable.
BUNNY_WEBHOOK_PLAYABLE_STATUSES = {3, 4}
BUNNY_WEBHOOK_FAILED_STATUSES = {5, 8}


class BunnyWebhookController(http.Controller):
    """Receives Bunny Stream's status-change webhook (Settings > eLearning >
    'Webhook URL to paste into Bunny') and updates any matching slide /
    synced Bunny video record's status, so it doesn't rely on someone
    clicking 'Refresh' to notice a video finished encoding.

    Payload: {"VideoLibraryId": <int>, "VideoGuid": "<guid>", "Status": <int>}
    Signed via HMAC-SHA256 over the raw body, using the library's
    Read-Only API Key as the secret (X-BunnyStream-Signature header).

    Every call is recorded in website.slides.external.video.bunny.webhook.log
    (eLearning > Bunny Webhook Logs) regardless of outcome, so it's possible
    to tell "Bunny never called us" apart from "Bunny called us but the
    signature/library/guid didn't match anything".
    """

    def _log(self, library_id=False, guid=False, status_label=False,
              signature_valid=False, matched_count=0, raw_payload='', error=False):
        try:
            request.env['website.slides.external.video.bunny.webhook.log'].sudo().create({
                'library_id': library_id,
                'guid': guid,
                'status_label': status_label,
                'signature_valid': signature_valid,
                'matched_count': matched_count,
                'raw_payload': raw_payload,
                'remote_addr': request.httprequest.headers.get('X-Forwarded-For', '').split(',')[0].strip()
                    or request.httprequest.remote_addr,
                'error': error,
            })
        except Exception:
            _logger.exception("Could not write Bunny webhook log entry.")

    @http.route('/elearning/bunny/webhook', type='http', auth='public', methods=['POST'], csrf=False)
    def bunny_webhook(self, **kwargs):
        raw_body = request.httprequest.get_data()
        raw_text = raw_body.decode('utf-8', errors='replace')[:2000]
        secret = request.env['ir.config_parameter'].sudo().get_str(
            'website_slides_external_video.bunny_webhook_secret'
        , False)
        if not secret:
            _logger.info("Bunny webhook received but no Read-Only API Key is configured - ignoring.")
            self._log(raw_payload=raw_text, error='No Read-Only API Key configured - payload ignored')
            return request.make_json_response({'ignored': True})

        signature = request.httprequest.headers.get('X-BunnyStream-Signature', '')
        expected = hmac.new(secret.encode('utf-8'), raw_body, hashlib.sha256).hexdigest()
        signature_valid = hmac.compare_digest(signature.lower(), expected.lower())
        if not signature_valid:
            _logger.warning("Bunny webhook: signature mismatch, ignoring payload.")
            self._log(raw_payload=raw_text, signature_valid=False, error='Signature mismatch')
            return request.make_json_response({'error': 'invalid signature'}, status=403)

        try:
            data = json.loads(raw_body)
        except ValueError:
            self._log(raw_payload=raw_text, signature_valid=True, error='Invalid JSON body')
            return request.make_json_response({'error': 'invalid json'}, status=400)

        library_id = str(data.get('VideoLibraryId') or '')
        guid = data.get('VideoGuid')
        status = data.get('Status')
        if not (library_id and guid):
            self._log(raw_payload=raw_text, signature_valid=True, error='Missing VideoLibraryId/VideoGuid')
            return request.make_json_response({'error': 'missing fields'}, status=400)

        status_label = BUNNY_WEBHOOK_STATUS_LABELS.get(status, str(status))
        matched_count = 0

        Slide = request.env['slide.slide'].sudo()
        slides = Slide.search([
            ('external_video_kind', '=', 'bunny'),
            ('external_video_url', 'ilike', guid),
        ])
        if slides:
            # bunny_status is a plain Char - safe to store this label directly.
            slides.write({'bunny_status': status_label})
            matched_count += len(slides)

        BunnyVideo = request.env['website.slides.external.video.bunny.video'].sudo()
        videos = BunnyVideo.search([('library_id', '=', library_id), ('guid', '=', guid)])
        if videos:
            # bunny_video.status is a Selection keyed to the DIFFERENT
            # get-video status enum - writing the webhook's own status code
            # there would mislabel it (or crash outright for codes 9/10,
            # which don't exist in that Selection at all). Instead, use the
            # webhook purely as a trigger to pull the authoritative status
            # via the real API, if we have a key for it.
            try:
                if videos._bunny_api_key():
                    for video in videos:
                        video.action_refresh()
            except Exception:
                _logger.exception("Bunny webhook: could not refresh video info after status change.")
            matched_count += len(videos)

        self._log(
            library_id=library_id, guid=guid, status_label=status_label,
            signature_valid=True, matched_count=matched_count, raw_payload=raw_text,
        )
        return request.make_json_response({'success': True})
