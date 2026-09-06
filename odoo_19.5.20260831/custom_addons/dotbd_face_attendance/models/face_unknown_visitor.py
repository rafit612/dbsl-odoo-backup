# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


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
    snapshot_filename = fields.Char(
        readonly=True, help="Link-mode: filename on the camera server (no upload).")
    snapshot_full_filename = fields.Char(readonly=True)
    track_summary = fields.Text(help="Movement / track summary from the server.")
    track_id = fields.Char()
    event_uid = fields.Char(index=True, copy=False)
    distance_ratio = fields.Float(
        help="Face bbox height / frame height at this sighting — a rough monocular "
             "distance proxy, used only to place this guest's floor-map dot along their "
             "camera's drawn coverage cone instead of always at the camera icon.",
    )

    state = fields.Selection(
        [("new", "New"), ("reviewed", "Reviewed"), ("resolved", "Resolved / Enrolled"),
         ("merged", "Merged (duplicate)")],
        default="new", tracking=True,
    )
    resolved_identity_id = fields.Many2one(
        "face.identity", string="Resolved As", ondelete="set null",
        help="If this unknown turned out to be a known/enrolled person.",
    )
    auto_resolved = fields.Boolean(
        readonly=True,
        help="Resolved automatically by the periodic face-similarity re-scan, not manually.")

    # ---- de-duplication (periodic ~5 min server-side face-similarity sweep) ---------
    # See server/app/recognition/unknown_dedup.py's module docstring for why this can only
    # run server-side: Odoo never receives a face embedding, only the JPEG crop. The EARLIEST
    # sighting of a repeat visitor always survives as the primary record (see _mark_merged_
    # into below) — duplicates point at it via merged_into_id and flip to state="merged" so
    # they stop counting as distinct "new" unknown visitors anywhere they're counted.
    merged_into_id = fields.Many2one(
        "face.unknown.visitor", string="Same Visitor As", ondelete="set null",
        index=True, copy=False,
        help="Set by the automatic dedup sweep when this sighting was recognised as the same "
             "physical person as an earlier one still open.")
    duplicate_ids = fields.One2many(
        "face.unknown.visitor", "merged_into_id", string="Other Sightings of This Visitor")
    duplicate_count = fields.Integer(compute="_compute_duplicate_count")

    _event_uid_uniq = models.Constraint(
        "unique(event_uid)", "Unknown-visitor UID must be unique."
    )

    @api.depends("duplicate_ids")
    def _compute_duplicate_count(self):
        for rec in self:
            rec.duplicate_count = len(rec.duplicate_ids)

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

    def _mark_merged_into(self, primary):
        """Called by the periodic (~5 min) server-side face-similarity dedup sweep — `self`
        (one or more records) are the SAME physical unknown person as `primary`, re-detected
        after the per-camera cooldown or on a different camera. Folding them in keeps the
        reported unknown-visitor count matching distinct people, not distinct sightings."""
        if not self:
            return
        primary.ensure_one()
        latest_seen = max(self.mapped("last_seen") + [primary.last_seen])
        self.write({"merged_into_id": primary.id, "state": "merged"})
        if latest_seen > primary.last_seen:
            primary.last_seen = latest_seen
        primary.message_post(
            body=f"Matched as the same visitor as {len(self)} other sighting(s) by the "
                 f"automatic face-similarity scan.")

    def _auto_resolve(self, identity, score=None):
        """Called by the periodic dedup sweep's gallery re-check: this sighting's face now
        matches an ENROLLED identity that either didn't exist yet, or wasn't a confident
        enough match, at the moment of the original sighting (e.g. someone was enrolled, or
        auto-learned a new reference photo, minutes after this guest was logged as unknown).
        Same effect as clicking Resolve manually, just attributed as automatic."""
        self.ensure_one()
        self.resolved_identity_id = identity.id
        self.state = "resolved"
        self.auto_resolved = True
        self._learn_from_sighting(identity)
        detail = f" (score {score:.2f})" if score is not None else ""
        self.message_post(
            body=f"Automatically matched to {identity.name} by the periodic "
                 f"face-similarity re-scan{detail}.")

    def action_resolve(self):
        """Resolve this sighting to the chosen identity AND feed the captured face back into
        that identity's gallery as a new reference photo. This is how matching improves over
        time: every correction ("this unknown was actually X") teaches the gallery what X
        looks like under one more lighting/angle, instead of staying pinned to a single posed
        enrollment photo — the exact case where recognition was missing real matches."""
        for rec in self:
            if not rec.resolved_identity_id:
                continue
            rec.state = "resolved"
            rec._learn_from_sighting(rec.resolved_identity_id)

    def _fetch_face_bytes(self):
        """The best available face-crop bytes for this sighting: already-uploaded `snapshot`
        if present (upload mode), otherwise fetched from the camera server via its signed
        link-mode URL (face.media.mixin._fetch_bytes). Returns base64 str or False."""
        self.ensure_one()
        return self.snapshot or self._fetch_bytes("snapshot", self.snapshot_filename)

    def _learn_from_sighting(self, identity):
        """Add this sighting's face photo as a new reference photo on `identity`."""
        self.ensure_one()
        face_bytes = self._fetch_face_bytes()
        if not face_bytes:
            _logger.warning("resolve(%s): no face photo available to learn from", self.id)
            return
        self.env["face.identity.photo"].sudo().create({
            "identity_id": identity.id,
            "image": face_bytes,
            "source": "resolved_unknown",
            "unknown_visitor_id": self.id,
        })
        identity.sudo().embedding_version += 1

    def action_create_identity(self):
        """Open a blank Identity form pre-filled with this sighting's photo, so a brand-new
        person's very first reference photo is the one actually captured by the camera
        (matches the field conditions it'll be recognized under) rather than a posed studio
        shot. After saving, set 'Resolved As' back on this record and click Resolve so this
        sighting also gets folded in as a training photo."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "face.identity",
            "view_mode": "form",
            "target": "new",
            "context": {"default_image": self._fetch_face_bytes(), "default_kind": "guest"},
        }
