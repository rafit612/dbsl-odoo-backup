# -*- coding: utf-8 -*-
from odoo import api, fields, models


class FacePresenceSession(models.Model):
    """How long an identity was continuously seen by one camera — the building block for "how
    long was X here" reporting, for every identity kind (employee/contact/resident/guest
    alike), built purely from the recognition-event stream that already flows into Odoo (see
    face.identity._touch_presence_session, called from face.recognition.event.create()).

    A session extends while sightings of the same person on the same camera keep arriving
    within the gap window; it closes either when a sighting arrives on a DIFFERENT camera, or
    (if nothing else happens) via the stale-session cron. This is presence duration, not
    activity classification — it does not know or guess whether the person was sitting,
    walking, or on their phone; that would need a dedicated pose/activity model, which isn't
    installed."""
    _name = "face.presence.session"
    _description = "Face Presence Session (continuous time in camera view)"
    _order = "start_ts desc"

    identity_id = fields.Many2one("face.identity", required=True, ondelete="cascade", index=True)
    camera_id = fields.Many2one("face.camera", ondelete="set null")
    start_ts = fields.Datetime(required=True, index=True)
    last_ts = fields.Datetime(required=True, help="Timestamp of the most recent sighting in this session.")
    end_ts = fields.Datetime(help="Set when the session is closed; equals last_ts.")
    closed = fields.Boolean(default=False, index=True)
    duration_s = fields.Integer(compute="_compute_duration", store=True, string="Duration (s)")
    duration_hms = fields.Char(compute="_compute_duration", string="Duration")

    @api.depends("start_ts", "last_ts")
    def _compute_duration(self):
        for rec in self:
            secs = max(0, int((rec.last_ts - rec.start_ts).total_seconds())) if rec.start_ts and rec.last_ts else 0
            rec.duration_s = secs
            h, rem = divmod(secs, 3600)
            m, s = divmod(rem, 60)
            rec.duration_hms = f"{h}h {m:02d}m" if h else (f"{m}m {s:02d}s" if m else f"{s}s")
