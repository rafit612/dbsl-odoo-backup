# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models

_INTERACTION_GAP_S = 60  # generous margin over the server's own ~8-10s local gap/heartbeat
_FRESH_ARRIVAL_S = 120  # a participant's OWN presence at this camera must be this new for a
                        # NEW session to open — see _has_recent_arrival


class FaceInteractionSession(models.Model):
    """How long 2+ people were continuously seen close together by one camera — "gossip"/
    conversation tracking. Off by default (Settings → Interaction / conversation tracking).

    Two kinds of session, both from server/app/recognition/interaction.py:
    - IDENTIFIED (is_anonymous=False): 2+ KNOWN identities clustered by face. `participant_ids`
      set, `cluster_key` unused. Matched/extended by exact participant SET on the same camera
      (see _touch) — mirrors face.identity._touch_presence_session / _cron_close_stale_
      presence_sessions almost line for line, just keyed by a set instead of one identity.
    - ANONYMOUS (is_anonymous=True): fallback for when the camera can't see faces well enough
      to identify anyone (shot from behind, steep overhead angle) — the server clusters PERSON
      boxes from the object detector instead. No names, just a headcount. Matched/extended by
      (camera, cluster_key) — cluster_key is the server's own LOCAL per-camera id for that
      blob's frame-to-frame continuity (see _touch_anonymous), since there's no participant
      set to match on and a camera can have more than one simultaneous unidentified group.

    This is proximity-based co-presence, not verified conversation — there's no audio, so it
    cannot confirm they were actually talking, only that they stayed near each other in view.
    Manager-only access (see security/face_attendance_security.xml): same privacy tier as
    face.unknown.visitor, since "who spends time near whom" is workplace-monitoring-adjacent
    — true even for the anonymous case (still reveals when/where people gathered).

    IDENTIFIED sessions are gated on a fresh arrival (see _has_recent_arrival): a NEW session
    only opens if at least one participant's OWN face.presence.session at that camera itself
    started recently. Pure ongoing proximity isn't enough — two colleagues at permanently
    adjacent desks would otherwise register as "interacting" for their entire shift, every
    single day, which isn't a meaningful signal. Requiring a fresh arrival means it only fires
    when someone joins a huddle, not when people who already sit together keep sitting there.
    This gate only applies to OPENING a new session — an already-open one keeps extending
    normally for as long as the group stays together, however long that ends up being.
    Anonymous sessions have no identity to check a presence session against, so they keep the
    older pure-proximity behavior — the best available without knowing who anyone is.
    """
    _name = "face.interaction.session"
    _description = "Face Interaction Session (sustained co-presence of 2+ people)"
    _order = "start_ts desc"

    participant_ids = fields.Many2many("face.identity", string="Participants")
    participant_count = fields.Integer(
        string="People", help="Set directly by the server touch (identified: len(participant_"
                               "ids); anonymous: headcount from the person detector).")
    is_anonymous = fields.Boolean(
        default=False, index=True,
        help="True when participants couldn't be identified (camera angle didn't show faces) "
             "— headcount only, from the fallback person-detector clustering.")
    cluster_key = fields.Integer(
        help="Anonymous sessions only: the server's local per-camera cluster id, so multiple "
             "simultaneous unidentified groups on one camera stay distinct.")
    display_participants = fields.Char(compute="_compute_display_participants", store=True)
    camera_id = fields.Many2one("face.camera", ondelete="set null")
    start_ts = fields.Datetime(required=True, index=True)
    last_ts = fields.Datetime(required=True, help="Timestamp of the most recent joint sighting.")
    end_ts = fields.Datetime(help="Set when the session is closed; equals last_ts.")
    closed = fields.Boolean(default=False, index=True)
    duration_s = fields.Integer(compute="_compute_duration", store=True, string="Duration (s)")
    duration_hms = fields.Char(compute="_compute_duration", string="Duration")

    @api.depends("participant_ids", "participant_ids.name", "is_anonymous", "participant_count")
    def _compute_display_participants(self):
        for rec in self:
            if rec.is_anonymous:
                rec.display_participants = f"{rec.participant_count} people (unidentified)"
            else:
                rec.display_participants = ", ".join(rec.participant_ids.mapped("name"))

    @api.depends("start_ts", "last_ts")
    def _compute_duration(self):
        for rec in self:
            secs = max(0, int((rec.last_ts - rec.start_ts).total_seconds())) if rec.start_ts and rec.last_ts else 0
            rec.duration_s = secs
            h, rem = divmod(secs, 3600)
            m, s = divmod(rem, 60)
            rec.duration_hms = f"{h}h {m:02d}m" if h else (f"{m}m {s:02d}s" if m else f"{s}s")

    @api.model
    def _touch(self, identity_ids, camera_id, ts) -> None:
        """Called on every IDENTIFIED interaction heartbeat sighting from the camera server.
        Extends the matching open session (same camera, same exact participant set) if it's
        within the gap window, otherwise closes it — mirrors face.identity._touch_presence_
        session. A NEW session then only opens if this is a genuinely fresh gathering (see
        _has_recent_arrival / the class docstring on why pure ongoing proximity isn't enough)."""
        ts = fields.Datetime.to_datetime(ts)
        ids = sorted(set(int(i) for i in (identity_ids or [])))
        if len(ids) < 2 or not ts:
            return
        cam_id = camera_id or False
        open_sess = self.search([
            ("closed", "=", False), ("camera_id", "=", cam_id), ("is_anonymous", "=", False),
        ])
        match = open_sess.filtered(lambda s: sorted(s.participant_ids.ids) == ids)
        if match:
            sess = match[0]
            within_gap = (ts - sess.last_ts) <= timedelta(seconds=_INTERACTION_GAP_S)
            if within_gap:
                sess.last_ts = ts
                return
            sess.write({"closed": True, "end_ts": sess.last_ts})

        if not self._has_recent_arrival(ids, cam_id, ts):
            return
        self.create({
            "participant_ids": [(6, 0, ids)], "participant_count": len(ids),
            "camera_id": cam_id, "start_ts": ts, "last_ts": ts,
        })

    def _has_recent_arrival(self, identity_ids, camera_id, ts) -> bool:
        """True if at least one of `identity_ids` has a face.presence.session at this camera
        whose OWN start_ts is within _FRESH_ARRIVAL_S of `ts` — i.e. they themselves only
        just showed up, not that they've been sitting there for a while already. Checks each
        identity's single most recent presence session at this camera (open or not — a
        session that just closed a moment ago still counts as "just arrived and now gone",
        which is fine; it means the presence signal is also fresh either way)."""
        Session = self.env["face.presence.session"].sudo()
        for identity_id in identity_ids:
            sess = Session.search(
                [("identity_id", "=", identity_id), ("camera_id", "=", camera_id)],
                order="start_ts desc", limit=1,
            )
            if sess and (ts - sess.start_ts) <= timedelta(seconds=_FRESH_ARRIVAL_S):
                return True
        return False

    @api.model
    def _touch_anonymous(self, camera_id, cluster_key, count, ts) -> None:
        """Called on every ANONYMOUS interaction heartbeat (fallback mode — see class
        docstring). Matched/extended by (camera, cluster_key) instead of a participant set,
        since there's no identity here — cluster_key is the server's own local continuity id
        for that blob, letting more than one simultaneous unidentified group on the same
        camera stay as separate sessions instead of merging into one."""
        ts = fields.Datetime.to_datetime(ts)
        count = int(count or 0)
        if count < 2 or not ts:
            return
        cam_id = camera_id or False
        sess = self.search([
            ("closed", "=", False), ("camera_id", "=", cam_id), ("is_anonymous", "=", True),
            ("cluster_key", "=", cluster_key),
        ], limit=1)
        if sess:
            within_gap = (ts - sess.last_ts) <= timedelta(seconds=_INTERACTION_GAP_S)
            if within_gap:
                sess.write({"last_ts": ts, "participant_count": count})
                return
            sess.write({"closed": True, "end_ts": sess.last_ts})
        self.create({
            "is_anonymous": True, "cluster_key": cluster_key, "participant_count": count,
            "camera_id": cam_id, "start_ts": ts, "last_ts": ts,
        })

    @api.model
    def _cron_close_stale_interaction_sessions(self) -> None:
        """A session only closes when a NEW joint sighting tells us to (see _touch/_touch_
        anonymous above) — if the group is simply never seen together again, nothing would
        ever close their open session without this sweep."""
        cutoff = fields.Datetime.now() - timedelta(seconds=_INTERACTION_GAP_S)
        stale = self.search([("closed", "=", False), ("last_ts", "<", cutoff)])
        for sess in stale:
            sess.write({"closed": True, "end_ts": sess.last_ts})
