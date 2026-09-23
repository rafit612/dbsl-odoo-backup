# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


class FaceMediaPurge(models.TransientModel):
    """Manual clean-up for the photo logs (Recognition/Attendance/Unknown/Plate) — the
    image-side counterpart to face.recording.purge (which only covers video clips). Deleting
    an Attendance Event here still goes through that model's own unlink() override, so the
    linked hr.attendance record is preserved exactly as it is everywhere else."""
    _name = "face.media.purge"
    _description = "Delete Images"

    model = fields.Selection(
        [
            ("face.recognition.event", "Recognition Events"),
            ("face.attendance.event", "Attendance Events"),
            ("face.unknown.visitor", "Unknown Visitors"),
            ("face.plate.event", "Plate Events"),
        ],
        default="face.unknown.visitor", required=True,
    )
    mode = fields.Selection(
        [
            ("days", "Older than N days"),
            ("range", "Within a date range"),
            ("all", "All"),
        ],
        default="days", required=True,
    )
    days = fields.Integer(string="Days to keep", default=30,
                          help="Delete records older than this many days.")
    date_from = fields.Datetime(string="From")
    date_to = fields.Datetime(string="To")
    camera_id = fields.Many2one("face.camera", string="Camera",
                                help="Optional: limit to one camera.")
    match_count = fields.Integer(string="Matches", compute="_compute_match_count")

    def _date_field(self) -> str:
        self.ensure_one()
        # face.unknown.visitor has no `ts` field — it tracks first/last_seen instead.
        return "last_seen" if self.model == "face.unknown.visitor" else "ts"

    def _domain(self):
        self.ensure_one()
        domain = []
        if self.camera_id:
            domain.append(("camera_id", "=", self.camera_id.id))
        date_field = self._date_field()
        if self.mode == "days":
            cutoff = fields.Datetime.now() - timedelta(days=max(0, self.days))
            domain.append((date_field, "<", cutoff))
        elif self.mode == "range":
            if not self.date_from or not self.date_to:
                raise UserError("Set both From and To for a date range.")
            domain += [(date_field, ">=", self.date_from), (date_field, "<=", self.date_to)]
        return domain

    @api.depends("model", "mode", "days", "date_from", "date_to", "camera_id")
    def _compute_match_count(self):
        for wiz in self:
            try:
                wiz.match_count = self.env[wiz.model].search_count(wiz._domain())
            except UserError:
                wiz.match_count = 0

    def action_purge(self):
        self.ensure_one()
        records = self.env[self.model].search(self._domain())
        n = len(records)
        records.unlink()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": f"Deleted {n} record(s).",
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
