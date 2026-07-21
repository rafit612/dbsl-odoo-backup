# -*- coding: utf-8 -*-
import base64
import hashlib
import hmac
import logging

import requests

from odoo import models

_logger = logging.getLogger(__name__)


class FaceMediaMixin(models.AbstractModel):
    """Builds a signed download URL for a file kept on the camera SERVER (link mode) instead
    of uploaded into Odoo — the browser downloads directly from there. Requires the including
    model to have a `camera_id` (-> server) field. See server/app/media_store.py for the
    matching signature check; the shared secret is the server's own API key, already known to
    both sides, so nothing new needs to be provisioned."""
    _name = "face.media.mixin"
    _description = "Face Attendance Signed Media Link Helper"

    def _media_url(self, kind: str, filename):
        """`kind` is the server route prefix: 'clip' or 'snapshot'."""
        self.ensure_one()
        if not filename:
            return False
        server = self.camera_id.server_id if self.camera_id else False
        if not server or not server.base_url or not server.api_key:
            return False
        token = hmac.new(server.api_key.encode(), filename.encode(), hashlib.sha256).hexdigest()[:24]
        return f"{server.base_url.rstrip('/')}/media/{kind}/{filename}?t={token}"

    def _fetch_bytes(self, kind: str, filename):
        """Download the actual bytes from the signed link-mode URL — for the cases where Odoo
        genuinely needs the image data (not just a clickable link), e.g. learning from a
        sighting's photo. Returns a base64 str ready for an Image/Binary field, or False."""
        url = self._media_url(kind, filename)
        if not url:
            return False
        try:
            resp = requests.get(url, timeout=15)
        except requests.RequestException as exc:
            _logger.warning("_fetch_bytes(%s) failed: %s", url, exc)
            return False
        if resp.status_code != 200 or not resp.content:
            return False
        return base64.b64encode(resp.content).decode()
