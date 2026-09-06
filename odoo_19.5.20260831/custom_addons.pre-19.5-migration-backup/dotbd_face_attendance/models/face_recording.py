# -*- coding: utf-8 -*-
import logging
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class FaceRecording(models.Model):
    _name = "face.recording"
    _description = "Face Attendance Event Recording (video clip)"
    _inherit = ["mail.thread", "face.media.mixin"]
    _order = "ts desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    camera_id = fields.Many2one("face.camera", string="Camera", ondelete="set null")
    ts = fields.Datetime(string="Timestamp", required=True, index=True)
    reason = fields.Selection(
        [
            ("motion", "Motion"),
            ("person", "Person Detected"),
            ("check_in", "Check In"),
            ("check_out", "Check Out"),
            ("unknown", "Unknown Visitor"),
            ("recognition", "Recognition"),
        ],
        default="motion", required=True, tracking=True,
        help="'Motion' = the lightweight pixel-diff trigger (works even with recognition off, "
             "may fire on lighting changes, wind, etc). 'Person Detected' = a person was "
             "confirmed in-frame by the object detector during that motion (needs Object "
             "Detection enabled) — a stronger, more specific signal than plain motion.",
    )
    duration_s = fields.Float(string="Duration (s)")
    # attachment=True keeps the (potentially large) MP4 in the filestore, not the DB row.
    video = fields.Binary(string="Video", attachment=True)
    video_filename = fields.Char(string="File Name")
    event_uid = fields.Char(string="Event UID", index=True, copy=False)
    video_preview = fields.Html(compute="_compute_video_preview", sanitize=False)

    _event_uid_uniq = models.Constraint(
        "unique(event_uid)", "Recording UID must be unique."
    )

    @api.depends("video", "video_filename")
    def _compute_video_preview(self):
        for rec in self:
            if rec.video or not rec.video_filename:
                rec.video_preview = False  # uploaded mode already shows the real Video field
                continue
            url = rec._media_url("clip", rec.video_filename)
            rec.video_preview = Markup(
                f'<video src="{escape(url)}" controls="controls" preload="metadata" '
                f'style="max-width:100%;max-height:100%;border-radius:8px"></video>'
            ) if url else False

    @api.depends("camera_id.name", "reason", "ts")
    def _compute_name(self):
        labels = dict(self._fields["reason"].selection)
        for rec in self:
            cam = rec.camera_id.name or "camera"
            rec.name = f"{labels.get(rec.reason, rec.reason)} — {cam} @ {rec.ts or ''}"

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            rec._post_video_chatter()
        return records

    def _post_video_chatter(self):
        """Attach the clip to chatter (upload mode) or post a download link (link mode, the
        default — the file stays on the camera server, see face.media.mixin)."""
        self.ensure_one()
        title = f"Event clip recorded ({self.duration_s:.0f}s, {self.reason})."
        try:
            if self.video:
                attachment = self.env["ir.attachment"].sudo().create({
                    "name": self.video_filename or "clip.mp4",
                    "datas": self.video,
                    "mimetype": "video/mp4",
                    "res_model": self._name,
                    "res_id": self.id,
                })
                self.message_post(body=title, attachment_ids=[attachment.id])
                return
            url = self._media_url("clip", self.video_filename) if self.video_filename else False
            if url:
                body = Markup(title) + Markup(
                    ' <a href="{}" target="_blank">Play clip</a>'
                ).format(escape(url))
                self.message_post(body=body)
            else:
                _logger.warning("face.recording._post_video_chatter(%s): no video and no "
                               "reachable link (camera/server not set up?)", self.id)
        except Exception:
            _logger.exception("face.recording._post_video_chatter failed")


class FaceRecordingPurge(models.TransientModel):
    """Manual clean-up: delete recordings older than N days, within a date range, or all."""
    _name = "face.recording.purge"
    _description = "Delete Recordings"

    mode = fields.Selection(
        [
            ("days", "Older than N days"),
            ("range", "Within a date range"),
            ("all", "All recordings"),
        ],
        default="days", required=True,
    )
    days = fields.Integer(string="Days to keep", default=7,
                          help="Delete recordings older than this many days.")
    date_from = fields.Datetime(string="From")
    date_to = fields.Datetime(string="To")
    camera_id = fields.Many2one("face.camera", string="Camera",
                                help="Optional: limit to one camera.")
    match_count = fields.Integer(string="Matches", compute="_compute_match_count")

    def _domain(self):
        self.ensure_one()
        domain = []
        if self.camera_id:
            domain.append(("camera_id", "=", self.camera_id.id))
        if self.mode == "days":
            cutoff = fields.Datetime.now() - timedelta(days=max(0, self.days))
            domain.append(("ts", "<", cutoff))
        elif self.mode == "range":
            if not self.date_from or not self.date_to:
                raise UserError("Set both From and To for a date range.")
            domain += [("ts", ">=", self.date_from), ("ts", "<=", self.date_to)]
        return domain

    @api.depends("mode", "days", "date_from", "date_to", "camera_id")
    def _compute_match_count(self):
        for wiz in self:
            try:
                wiz.match_count = self.env["face.recording"].search_count(wiz._domain())
            except UserError:
                wiz.match_count = 0

    def action_purge(self):
        self.ensure_one()
        recs = self.env["face.recording"].search(self._domain())
        n = len(recs)
        recs.unlink()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": f"Deleted {n} recording(s).",
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
