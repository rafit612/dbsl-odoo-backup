# -*- coding: utf-8 -*-
import logging

from markupsafe import Markup, escape

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class FaceSnapshotMixin(models.AbstractModel):
    """Posts a record's photo(s) into its chatter — either as an uploaded attachment (old
    behaviour, `snapshot`/`snapshot_full` Image fields) or, in link mode (the default), as a
    clickable link to the file kept on the camera server (`snapshot_filename`/
    `snapshot_full_filename` Char fields) via face.media.mixin. Both the FACE crop and the
    FULL-VIEW frame are posted together in one message, whichever mode produced them."""
    _name = "face.snapshot.mixin"
    _inherit = ["face.media.mixin"]
    _description = "Face Snapshot Chatter Mixin"

    media_preview = fields.Html(
        compute="_compute_media_preview", sanitize=False,
        help="Inline preview for link-mode photos (no local bytes to show via the normal "
             "Image widget) — an <img> pointing at the signed camera-server URL.",
    )
    media_thumb_url = fields.Char(
        compute="_compute_media_thumb_url",
        help="Single signed URL (face crop, falling back to full view) for compact kanban "
             "thumbnails in link mode.",
    )

    @api.depends("snapshot_filename", "snapshot_full_filename")
    def _compute_media_thumb_url(self):
        for rec in self:
            fname = rec.snapshot_filename or rec.snapshot_full_filename
            rec.media_thumb_url = rec._media_url("snapshot", fname) if fname else False

    @api.depends("snapshot", "snapshot_full", "snapshot_filename", "snapshot_full_filename")
    def _compute_media_preview(self):
        for rec in self:
            tiles = []
            if not rec.snapshot and rec.snapshot_filename:
                url = rec._media_url("snapshot", rec.snapshot_filename)
                if url:
                    tiles.append(("Face (from server)", url, 220))
            if not rec.snapshot_full and rec.snapshot_full_filename:
                url = rec._media_url("snapshot", rec.snapshot_full_filename)
                if url:
                    tiles.append(("Full view (from server)", url, 320))
            if not tiles:
                rec.media_preview = False
                continue
            parts = [
                f'<div style="text-align:center"><small style="color:#6b7280">{label}</small>'
                f'<br/><img src="{escape(url)}" style="max-width:{w}px;max-height:{w}px;'
                f'border-radius:6px;object-fit:contain"/></div>'
                for label, url, w in tiles
            ]
            rec.media_preview = Markup(
                '<div style="display:flex;gap:16px;flex-wrap:wrap">' + "".join(parts) + "</div>"
            )

    def _post_snapshot_chatter(self, title: str) -> None:
        """Odoo 19: message_post's attachment_ids wants existing ir.attachment IDs, not
        create-command tuples — so attachments are created first, then linked."""
        self.ensure_one()
        uploaded = [("face", self.snapshot), ("full", getattr(self, "snapshot_full", False))]
        linked = [
            ("face", getattr(self, "snapshot_filename", False)),
            ("full", getattr(self, "snapshot_full_filename", False)),
        ]
        if not any(data for _l, data in uploaded) and not any(f for _l, f in linked):
            _logger.warning("_post_snapshot_chatter(%s): no snapshot, skipping", title)
            return
        try:
            att_ids = []
            for label, data in uploaded:
                if not data:
                    continue
                attachment = self.env["ir.attachment"].sudo().create({
                    "name": f"{title} ({label}).jpg",
                    "datas": data,  # already base64 (Image field storage)
                    "mimetype": "image/jpeg",
                    "res_model": self._name,
                    "res_id": self.id,
                })
                att_ids.append(attachment.id)

            links = []
            for label, filename in linked:
                url = self._media_url("snapshot", filename)
                if url:
                    links.append(f'<a href="{escape(url)}" target="_blank">View {label} photo</a>')

            body = Markup(title)
            if links:
                body += Markup("<br/>") + Markup(" &middot; ").join(Markup(l) for l in links)

            _logger.info("_post_snapshot_chatter(%s): attachment ids=%s, links=%d",
                        title, att_ids, len(links))
            self.message_post(body=body, attachment_ids=att_ids)
        except Exception:
            _logger.exception("_post_snapshot_chatter(%s) failed", title)
            raise
