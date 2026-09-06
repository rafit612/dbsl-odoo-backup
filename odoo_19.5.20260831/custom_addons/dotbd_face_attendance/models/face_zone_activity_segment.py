# -*- coding: utf-8 -*-
from odoo import api, fields, models


class FaceZoneActivitySegment(models.Model):
    """One continuous stretch of a single activity (working/idle/phone/gossip) at a zone —
    the building block for per-day activity-time reporting (Camera Wall's Daily Summary).

    `face.zone.session` (the pre-existing model) only stores the CURRENT activity per
    session — it can't answer "how many minutes of phone use vs. working happened during
    this 3-hour desk session" since a single touch overwrites the last one. This model
    exists purely to answer that: a new segment opens whenever `face.zone.session._touch`
    sees the activity actually CHANGE, and closes when it changes again or the session ends
    — so summing `end_ts - start_ts` (or `now - start_ts` for an ongoing one) per identity/
    activity/day gives real per-activity time totals.
    """
    _name = "face.zone.activity.segment"
    _description = "Face Zone Activity Segment (work/idle/phone/gossip time breakdown)"
    _order = "start_ts desc"

    identity_id = fields.Many2one("face.identity", required=True, ondelete="cascade", index=True)
    zone_id = fields.Many2one("face.zone", ondelete="set null")
    camera_id = fields.Many2one("face.camera", ondelete="set null")
    activity = fields.Selection(
        [("working", "Working"), ("idle", "Idle"), ("phone", "On Phone"), ("gossip", "Gossiping")],
        required=True,
    )
    start_ts = fields.Datetime(required=True, index=True)
    end_ts = fields.Datetime(index=True, help="Empty while this segment is still ongoing.")

    @api.model
    def _daily_summary(self, day_start, day_end):
        """Camera Wall "Daily Summary" payload for one day (day_start <= ts < day_end, both
        real Datetime objects — the controller resolves/validates the date string). Per-
        employee time breakdown:
        - working/idle/phone/gossip: summed from THIS model's segments, clipped to the day.
        - talking: summed from face.interaction.session (a DIFFERENT signal — sustained
          co-presence with anyone, camera-wide, independent of being at an assigned zone —
          vs. "gossip" above, which is specifically the zone-activity classification while
          AT a desk/chair zone).
        - outside: NOT "not seen for 24h" (meaningless — nobody's watched all night) but the
          gaps WITHIN this person's own observed window that day (their first sighting to
          their last), i.e. how much of the time they were "expected" to be around, no
          camera actually saw them.
        "Sleep time" is deliberately not included — no drowsiness/sleep detection exists in
        this system; surfaced to the UI as `sleep_tracking_available: False` rather than a
        fabricated number.
        """
        now = fields.Datetime.now()
        window_end = min(day_end, now)

        def _overlap_s(start, end):
            s = max(start, day_start)
            e = min(end or now, window_end)
            return max(0.0, (e - s).total_seconds())

        per_identity = {}

        def _row(identity):
            if identity.id not in per_identity:
                per_identity[identity.id] = {
                    "identity_id": identity.id, "name": identity.name,
                    "working_s": 0.0, "idle_s": 0.0, "phone_s": 0.0, "gossip_s": 0.0,
                    "talking_s": 0.0, "outside_s": 0.0,
                }
            return per_identity[identity.id]

        segments = self.sudo().search([
            ("start_ts", "<", day_end),
            "|", ("end_ts", "=", False), ("end_ts", ">", day_start),
        ])
        for seg in segments:
            row = _row(seg.identity_id)
            row[f"{seg.activity}_s"] += _overlap_s(seg.start_ts, seg.end_ts)

        interactions = self.env["face.interaction.session"].sudo().search([
            ("start_ts", "<", day_end),
            "|", ("end_ts", "=", False), ("end_ts", ">", day_start),
        ])
        for isess in interactions:
            dur = _overlap_s(isess.start_ts, isess.end_ts)
            if dur <= 0:
                continue
            for identity in isess.participant_ids:
                _row(identity)["talking_s"] += dur

        pres_sessions = self.env["face.presence.session"].sudo().search([
            ("start_ts", "<", day_end),
            "|", ("end_ts", "=", False), ("end_ts", ">", day_start),
        ], order="identity_id, start_ts")
        by_identity = {}
        for ps in pres_sessions:
            by_identity.setdefault(ps.identity_id.id, []).append(ps)
        for identity_id, sessions in by_identity.items():
            clipped = []
            for ps in sessions:
                s, e = max(ps.start_ts, day_start), min(ps.end_ts or now, window_end)
                if e > s:
                    clipped.append((s, e))
            if not clipped:
                continue
            clipped.sort()
            span = (clipped[-1][1] - clipped[0][0]).total_seconds()
            covered = sum((e - s).total_seconds() for s, e in clipped)
            _row(sessions[0].identity_id)["outside_s"] = max(0.0, span - covered)

        rows = sorted(per_identity.values(), key=lambda r: r["name"] or "")
        for row in rows:
            for key in list(row.keys()):
                if key.endswith("_s"):
                    row[key] = round(row[key])

        # Excludes state="merged": those are duplicate sightings of a guest already counted
        # under their earlier (surviving) record — see face.unknown.visitor._mark_merged_into
        # / server/app/recognition/unknown_dedup.py. Without this exclusion the periodic dedup
        # sweep would have no effect on the number actually shown here.
        guest_count = self.env["face.unknown.visitor"].sudo().search_count([
            ("first_seen", ">=", day_start), ("first_seen", "<", day_end),
            ("state", "!=", "merged"),
        ])
        employee_detected_count = len(self.env["face.recognition.event"].sudo().search([
            ("ts", ">=", day_start), ("ts", "<", day_end),
        ]).mapped("identity_id"))

        return {
            "rows": rows,
            "guest_count": guest_count,
            "employee_detected_count": employee_detected_count,
            "sleep_tracking_available": False,
        }
