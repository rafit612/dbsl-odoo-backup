# -*- coding: utf-8 -*-
import logging

from odoo import models

_logger = logging.getLogger(__name__)


class FaceSnapshotMixin(models.AbstractModel):
    """Posts a record's `snapshot` Image field into its chatter as an attachment, so the
    captured photo is visible/reviewable directly in the record's message history."""
    _name = "face.snapshot.mixin"
    _description = "Face Snapshot Chatter Mixin"

    def _post_snapshot_chatter(self, title: str) -> None:
        """Post the event's photos into chatter. Both the FACE crop (`snapshot`) and the
        FULL-VIEW frame (`snapshot_full`, when present) are attached in a single message.

        Odoo 19: message_post's attachment_ids wants existing ir.attachment IDs, not
        create-command tuples — so attachments are created first, then linked."""
        self.ensure_one()
        images = [("face", self.snapshot)]
        full = getattr(self, "snapshot_full", False)
        if full:
            images.append(("full", full))
        if not any(data for _label, data in images):
            _logger.warning("_post_snapshot_chatter(%s): no snapshot, skipping", title)
            return
        try:
            att_ids = []
            for label, data in images:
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
            _logger.info("_post_snapshot_chatter(%s): attachment ids=%s", title, att_ids)
            self.message_post(body=title, attachment_ids=att_ids)
        except Exception:
            _logger.exception("_post_snapshot_chatter(%s) failed", title)
            raise
