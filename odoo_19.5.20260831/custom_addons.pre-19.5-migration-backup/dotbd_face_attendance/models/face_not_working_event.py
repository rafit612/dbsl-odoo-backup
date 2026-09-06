# -*- coding: utf-8 -*-
from odoo import api, fields, models


class FaceNotWorkingEvent(models.Model):
    """A period where an identity was in an assigned/open face.zone but NOT working — left the
    zone, idle (no motion), on their phone, or gossiping — for longer than the configured
    threshold (Settings, default 60s: "idle for more than 1 minute"). Opened by face.zone.
    session._apply_not_working once current_activity != working persists past that threshold,
    extended while it continues, closed the moment activity returns to working (or the zone
    session itself closes/goes stale).

    This is the single most individually-identifying, performance-monitoring-adjacent record
    this module produces — manager-only access (see security/face_attendance_security.xml, no
    user-level CSV row + an explicit ir.rule), same tier as face.unknown.visitor, and gated
    behind its own Settings opt-in (zone_tracking_enabled) on top of that.
    """
    _name = "face.not_working.event"
    _description = "Not Working Event (zone activity != working, past the idle threshold)"
    _inherit = ["mail.thread", "face.snapshot.mixin"]
    _order = "start_ts desc"

    identity_id = fields.Many2one("face.identity", required=True, ondelete="cascade", index=True)
    zone_id = fields.Many2one("face.zone", ondelete="set null")
    camera_id = fields.Many2one("face.camera", ondelete="set null")
    zone_session_id = fields.Many2one("face.zone.session", ondelete="cascade", index=True)
    reason = fields.Selection(
        [("left_zone", "Left Zone"), ("idle", "Idle"), ("phone", "On Phone"),
         ("gossip", "Gossiping")],
        required=True, tracking=True,
    )
    start_ts = fields.Datetime(required=True, index=True)
    end_ts = fields.Datetime(help="Empty while ongoing.")
    closed = fields.Boolean(default=False, index=True)
    duration_s = fields.Integer(compute="_compute_duration", store=True, string="Duration (s)")
    duration_hms = fields.Char(compute="_compute_duration", string="Duration")
    snapshot = fields.Image(string="Snapshot (face)", max_width=640, max_height=640)
    snapshot_full = fields.Image(string="Snapshot (full view)", max_width=1280, max_height=1280)
    snapshot_filename = fields.Char(
        readonly=True, help="Link-mode: filename on the camera server (no upload).")
    snapshot_full_filename = fields.Char(readonly=True)

    @api.depends("start_ts", "end_ts")
    def _compute_duration(self):
        for rec in self:
            end = rec.end_ts or fields.Datetime.now()
            secs = max(0, int((end - rec.start_ts).total_seconds())) if rec.start_ts else 0
            rec.duration_s = secs
            h, rem = divmod(secs, 3600)
            m, s = divmod(rem, 60)
            rec.duration_hms = f"{h}h {m:02d}m" if h else (f"{m}m {s:02d}s" if m else f"{s}s")

    @api.model
    def _touch(self, zone_session, start_ts, ts, activity, media=None) -> None:
        """Called from face.zone.session._apply_not_working once a non-'working' streak has
        crossed the idle threshold. `start_ts` is when the streak actually began (zone_session.
        not_working_since), so duration reflects the whole not-working period, not just the
        time since the threshold was crossed. If the reason changed since the currently-open
        event for this session (e.g. idle -> phone), close the old one and open a new one —
        each reason gets its own record/snapshot rather than silently relabeling an ongoing one."""
        reason = activity if activity in dict(self._fields["reason"].selection) else "idle"
        open_ev = self.search([
            ("zone_session_id", "=", zone_session.id), ("closed", "=", False),
        ], limit=1)
        if open_ev:
            if open_ev.reason == reason:
                open_ev.end_ts = ts
                return
            open_ev.write({"closed": True, "end_ts": ts})
        vals = {
            "identity_id": zone_session.identity_id.id, "zone_id": zone_session.zone_id.id,
            "camera_id": zone_session.camera_id.id, "zone_session_id": zone_session.id,
            "reason": reason, "start_ts": start_ts, "end_ts": ts,
        }
        if media:
            vals.update(media)
        rec = self.create(vals)
        rec._post_snapshot_chatter(
            f"{zone_session.identity_id.name} — not working ({rec.reason})")

    @api.model
    def _close_open(self, zone_session_id, ts) -> None:
        open_ev = self.search([
            ("zone_session_id", "=", zone_session_id), ("closed", "=", False),
        ], limit=1)
        if open_ev:
            open_ev.write({"closed": True, "end_ts": ts})
