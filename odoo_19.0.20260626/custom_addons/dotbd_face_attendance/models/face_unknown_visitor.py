# -*- coding: utf-8 -*-
from odoo import api, fields, models


class FaceUnknownVisitor(models.Model):
    _name = "face.unknown.visitor"
    _description = "Unknown Visitor"
    _inherit = ["mail.thread", "face.snapshot.mixin"]
    _order = "last_seen desc, id desc"

    name = fields.Char(default="New", copy=False, readonly=True)
    first_seen = fields.Datetime(required=True, index=True)
    last_seen = fields.Datetime(required=True, index=True)
    camera_id = fields.Many2one("face.camera", string="Camera", ondelete="set null")
    snapshot = fields.Image(string="Snapshot (face)", max_width=640, max_height=640)
    snapshot_full = fields.Image(string="Snapshot (full view)", max_width=1280, max_height=1280)
    track_summary = fields.Text(help="Movement / track summary from the server.")
    track_id = fields.Char()
    event_uid = fields.Char(index=True, copy=False)

    state = fields.Selection(
        [("new", "New"), ("reviewed", "Reviewed"), ("resolved", "Resolved / Enrolled")],
        default="new", tracking=True,
    )
    resolved_identity_id = fields.Many2one(
        "face.identity", string="Resolved As", ondelete="set null",
        help="If this unknown turned out to be a known/enrolled person.",
    )

    _event_uid_uniq = models.Constraint(
        "unique(event_uid)", "Unknown-visitor UID must be unique."
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("face.unknown.visitor") or "Unknown"
        records = super().create(vals_list)
        for rec in records:
            rec._post_snapshot_chatter(f"Unknown visitor first seen ({rec.camera_id.name or 'camera'})")
        return records

    def action_mark_reviewed(self):
        self.write({"state": "reviewed"})

    def action_resolve(self):
        """Open a quick wizard-free resolve: pick an identity via the form field, then call
        this to mark resolved. (Set resolved_identity_id first.)"""
        for rec in self:
            if not rec.resolved_identity_id:
                continue
            rec.state = "resolved"
