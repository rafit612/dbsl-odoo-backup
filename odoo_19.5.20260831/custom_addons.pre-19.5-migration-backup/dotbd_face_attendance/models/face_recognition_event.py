# -*- coding: utf-8 -*-
from odoo import api, fields, models


class FaceRecognitionEvent(models.Model):
    _name = "face.recognition.event"
    _description = "Face Recognition Event (raw audit)"
    _inherit = ["mail.thread", "face.snapshot.mixin"]
    _order = "ts desc, id desc"

    identity_id = fields.Many2one("face.identity", string="Identity", ondelete="set null")
    camera_id = fields.Many2one("face.camera", string="Camera", ondelete="set null")
    ts = fields.Datetime(string="Timestamp", required=True, index=True)
    direction = fields.Selection(
        [("in", "In"), ("out", "Out"), ("unknown", "Unknown")], default="unknown",
    )
    score = fields.Float(string="Match Score", digits=(4, 3))
    track_id = fields.Char(help="Server-side track id (one person across frames).")
    distance_ratio = fields.Float(
        help="Face bbox height / frame height at the moment of this sighting — a rough "
             "monocular distance proxy (bigger = closer to the camera), used only to place "
             "the floor-map dot somewhere along that camera's drawn coverage cone instead of "
             "always at the camera icon. No real per-camera calibration.",
    )
    snapshot = fields.Image(string="Snapshot (face)", max_width=640, max_height=640)
    snapshot_full = fields.Image(string="Snapshot (full view)", max_width=1280, max_height=1280)
    snapshot_filename = fields.Char(
        readonly=True, help="Link-mode: filename on the camera server (no upload).")
    snapshot_full_filename = fields.Char(readonly=True)
    event_uid = fields.Char(string="Event UID", index=True, copy=False,
                            help="Client-side unique id for idempotent replays.")

    _event_uid_uniq = models.Constraint(
        "unique(event_uid)", "Recognition event UID must be unique."
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            name = rec.identity_id.name if rec.identity_id else "Unknown"
            rec._post_snapshot_chatter(f"Recognition: {name} ({rec.score:.0%})")
            if rec.identity_id:
                rec.identity_id._touch_presence_session(rec.camera_id, rec.ts, rec.distance_ratio)
        return records
