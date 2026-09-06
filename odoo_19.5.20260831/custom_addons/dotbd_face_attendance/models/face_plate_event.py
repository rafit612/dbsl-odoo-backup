# -*- coding: utf-8 -*-
from odoo import api, fields, models


class FacePlateEvent(models.Model):
    """A vehicle number plate read by the camera server (OpenCV cascade + Tesseract OCR, see
    server/app/recognition/plate.py). Simple audit log — no vehicle registry yet, just what
    was read, when, and on which camera, with a photo of the plate + the full scene."""
    _name = "face.plate.event"
    _description = "Number Plate Event"
    _inherit = ["mail.thread", "face.snapshot.mixin"]
    _order = "ts desc, id desc"

    plate_number = fields.Char(required=True, index=True, tracking=True)
    camera_id = fields.Many2one("face.camera", string="Camera", ondelete="set null")
    ts = fields.Datetime(string="Timestamp", required=True, index=True)
    snapshot = fields.Image(string="Snapshot (plate)", max_width=640, max_height=640)
    snapshot_full = fields.Image(string="Snapshot (full view)", max_width=1280, max_height=1280)
    snapshot_filename = fields.Char(
        readonly=True, help="Link-mode: filename on the camera server (no upload).")
    snapshot_full_filename = fields.Char(readonly=True)
    event_uid = fields.Char(string="Event UID", index=True, copy=False)

    _event_uid_uniq = models.Constraint(
        "unique(event_uid)", "Plate event UID must be unique."
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            rec._post_snapshot_chatter(f"Plate read: {rec.plate_number}")
        return records
