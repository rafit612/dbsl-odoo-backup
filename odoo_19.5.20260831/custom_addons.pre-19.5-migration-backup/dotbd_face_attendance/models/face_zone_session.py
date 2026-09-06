# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models

_ZONE_GAP_S = 30  # generous margin over the server's own zone_gap_s (default 15s)


class FaceZoneSession(models.Model):
    """How long an identity was continuously "at their desk" (inside an assigned/open
    face.zone) — the working-hours building block. Mirrors face.interaction.session._touch
    almost exactly, keyed by a single identity instead of a participant set.

    At most one open session per identity across ALL zones/cameras at a time — if the
    server's heartbeat reports a different zone than the currently-open session, the old one
    is closed and a new one opens (covers walking from one desk/camera to another). current_
    activity is updated on every touch so the live "Not Working" logic (see face.not_working.
    event, created by _touch below once activity != working persists past the configured
    idle threshold) always reflects the most recent classification from the server.
    """
    _name = "face.zone.session"
    _description = "Face Zone Session (continuous time at a desk/chair/area)"
    _order = "start_ts desc"

    identity_id = fields.Many2one("face.identity", required=True, ondelete="cascade", index=True)
    zone_id = fields.Many2one("face.zone", ondelete="set null")
    camera_id = fields.Many2one("face.camera", ondelete="set null")
    start_ts = fields.Datetime(required=True, index=True)
    last_ts = fields.Datetime(required=True, help="Timestamp of the most recent sighting in this session.")
    end_ts = fields.Datetime(help="Set when the session is closed; equals last_ts.")
    closed = fields.Boolean(default=False, index=True)
    duration_s = fields.Integer(compute="_compute_duration", store=True, string="Duration (s)")
    duration_hms = fields.Char(compute="_compute_duration", string="Duration")
    current_activity = fields.Selection(
        [("working", "Working"), ("idle", "Idle"), ("phone", "On Phone"), ("gossip", "Gossiping")],
        default="working", required=True,
    )
    not_working_since = fields.Datetime(
        help="First touch where current_activity != working since it last returned to "
             "working; cleared back to False on any 'working' touch. Used to open/extend the "
             "matching face.not_working.event once this exceeds the configured idle threshold.")
    last_distance_ratio = fields.Float(
        help="Face bbox height / frame height at the most recent touch — a rough monocular "
             "distance proxy, used only to place the movement-history dot along that "
             "camera's drawn coverage cone instead of always at the camera icon.",
    )

    @api.depends("start_ts", "last_ts")
    def _compute_duration(self):
        for rec in self:
            secs = max(0, int((rec.last_ts - rec.start_ts).total_seconds())) if rec.start_ts and rec.last_ts else 0
            rec.duration_s = secs
            h, rem = divmod(secs, 3600)
            m, s = divmod(rem, 60)
            rec.duration_hms = f"{h}h {m:02d}m" if h else (f"{m}m {s:02d}s" if m else f"{s}s")

    @api.model
    def _touch(self, identity_id, zone_id, camera_id, ts, activity, media=None,
               distance_ratio=None) -> None:
        """Called on every zone heartbeat from the camera server. Extends the identity's open
        session if it's the same zone and within the gap window; otherwise closes it (zone
        changed, or gap exceeded) and opens a fresh one. Also drives face.not_working.event
        creation/extension via _apply_not_working below. `media` (optional snapshot/snapshot_
        filename fields) is only ever sent by the server for a non-'working' touch."""
        ts = fields.Datetime.to_datetime(ts)
        identity_id = int(identity_id) if identity_id else None
        if not identity_id or not ts:
            return
        activity = activity if activity in dict(self._fields["current_activity"].selection) else "working"
        open_sess = self.search([("closed", "=", False), ("identity_id", "=", identity_id)], limit=1)
        dist_vals = {"last_distance_ratio": distance_ratio} if distance_ratio is not None else {}
        if open_sess:
            same_zone = open_sess.zone_id.id == (zone_id or False)
            within_gap = (ts - open_sess.last_ts) <= timedelta(seconds=_ZONE_GAP_S)
            if same_zone and within_gap:
                open_sess.write({"last_ts": ts, "current_activity": activity, **dist_vals})
                self._apply_not_working(open_sess, ts, activity, media)
                self._touch_activity_segment(identity_id, zone_id, camera_id, activity, ts)
                return
            open_sess.write({"closed": True, "end_ts": open_sess.last_ts})
            self.env["face.not_working.event"].sudo()._close_open(open_sess.id, open_sess.last_ts)
            self._close_open_segment(identity_id, open_sess.last_ts)

        sess = self.create({
            "identity_id": identity_id, "zone_id": zone_id or False, "camera_id": camera_id or False,
            "start_ts": ts, "last_ts": ts, "current_activity": activity, **dist_vals,
        })
        self._apply_not_working(sess, ts, activity, media)
        self._touch_activity_segment(identity_id, zone_id, camera_id, activity, ts)

    def _touch_activity_segment(self, identity_id, zone_id, camera_id, activity, ts) -> None:
        """Maintains face.zone.activity.segment (per-activity time breakdown for daily
        reporting — see that model's docstring): a segment stays open as long as the
        activity doesn't change; the moment it does, close the old one and open a new one at
        this exact timestamp, so summing durations later gives real work/idle/phone/gossip
        totals, not just a single "last known activity" snapshot."""
        Segment = self.env["face.zone.activity.segment"].sudo()
        open_seg = Segment.search(
            [("identity_id", "=", identity_id), ("end_ts", "=", False)], limit=1)
        if open_seg and open_seg.activity == activity:
            return  # same activity continues — nothing to do
        if open_seg:
            open_seg.write({"end_ts": ts})
        Segment.create({
            "identity_id": identity_id, "zone_id": zone_id or False,
            "camera_id": camera_id or False, "activity": activity, "start_ts": ts,
        })

    def _close_open_segment(self, identity_id, ts) -> None:
        Segment = self.env["face.zone.activity.segment"].sudo()
        open_seg = Segment.search(
            [("identity_id", "=", identity_id), ("end_ts", "=", False)], limit=1)
        if open_seg:
            open_seg.write({"end_ts": ts})

    def _apply_not_working(self, sess, ts, activity, media=None) -> None:
        """Opens/extends/closes the matching face.not_working.event for this session based on
        current_activity. Gated on the configured idle threshold ("goes idle for more than 1
        minute" — Settings, face_attendance.zone_idle_threshold_s, default 60s): not_working_
        since is stamped on the FIRST non-working touch so duration is measured from when it
        actually started, but the face.not_working.event record itself is only created once
        that elapsed time crosses the threshold — a person glancing at their phone for 2s
        should not generate a record."""
        NotWorking = self.env["face.not_working.event"].sudo()
        if activity == "working":
            if sess.not_working_since:
                sess.not_working_since = False
                NotWorking._close_open(sess.id, ts)
            return
        if not sess.not_working_since:
            sess.not_working_since = ts
            return
        threshold = float(self.env["ir.config_parameter"].sudo().get_param(
            "face_attendance.zone_idle_threshold_s", "60") or 60)
        if (ts - sess.not_working_since).total_seconds() < threshold:
            return
        NotWorking._touch(sess, sess.not_working_since, ts, activity, media)

    @api.model
    def _cron_close_stale_zone_sessions(self) -> None:
        """A session only closes when a NEW touch tells us to (see _touch above) — if the
        person is simply never seen again (walked off-camera entirely), nothing would ever
        close their open session without this sweep."""
        cutoff = fields.Datetime.now() - timedelta(seconds=_ZONE_GAP_S)
        stale = self.search([("closed", "=", False), ("last_ts", "<", cutoff)])
        NotWorking = self.env["face.not_working.event"].sudo()
        for sess in stale:
            sess.write({"closed": True, "end_ts": sess.last_ts})
            if sess.not_working_since:
                NotWorking._close_open(sess.id, sess.last_ts)
            self._close_open_segment(sess.identity_id.id, sess.last_ts)
