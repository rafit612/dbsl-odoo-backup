# -*- coding: utf-8 -*-
from odoo import api, fields, models


class FaceUnauthorizedAccess(models.Model):
    """A recognized (or unrecognized) face detected inside a Restricted zone, either because
    they're not on that zone's allow-list (face.zone.identity_ids) or because the zone/a
    time-restriction window is currently active (face.zone.time_restricted). Created by the
    server's ZoneTracker the moment it detects the violation (see server/app/recognition/
    zones.py) — same snapshot/queue mechanics as face.not_working.event.

    This is the most access-control/security-flavored data this module produces — manager-
    only tier (no user access row + explicit ir.rule), same as face.not_working.event /
    face.unknown.visitor, and gated behind its own Settings opt-in
    (unauthorized_access_enabled) on top of zone_tracking_enabled itself.
    """
    _name = "face.unauthorized.access"
    _description = "Unauthorized Access Event (restricted zone violation)"
    _inherit = ["mail.thread", "face.snapshot.mixin"]
    _order = "ts desc"

    identity_id = fields.Many2one(
        "face.identity", ondelete="cascade", index=True,
        help="Empty when the face couldn't be recognized at all (reason=unknown_face).",
    )
    zone_id = fields.Many2one("face.zone", ondelete="set null")
    camera_id = fields.Many2one("face.camera", ondelete="set null")
    reason = fields.Selection(
        [("not_on_allowlist", "Not on Allow-List"), ("after_hours", "After Hours"),
         ("unknown_face", "Unrecognized Face")],
        required=True, tracking=True,
    )
    ts = fields.Datetime(required=True, index=True)
    snapshot = fields.Image(string="Snapshot (face)", max_width=640, max_height=640)
    snapshot_full = fields.Image(string="Snapshot (full view)", max_width=1280, max_height=1280)
    snapshot_filename = fields.Char(
        readonly=True, help="Link-mode: filename on the camera server (no upload).")
    snapshot_full_filename = fields.Char(readonly=True)
    event_uid = fields.Char(index=True, copy=False)

    _event_uid_uniq = models.Constraint(
        "unique(event_uid)", "Unauthorized-access UID must be unique."
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            who = rec.identity_id.name or "Unrecognized person"
            rec._post_snapshot_chatter(
                f"{who} — unauthorized access ({rec.reason}) at {rec.zone_id.name or 'zone'}")
        return records
