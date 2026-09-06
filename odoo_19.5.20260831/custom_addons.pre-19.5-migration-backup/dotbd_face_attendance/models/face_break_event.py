# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class FaceBreakEvent(models.Model):
    """Lunch/break tracking, built entirely on face.presence (see face_identity._upsert_
    presence) — Odoo's own hr_attendance has no dedicated "break" concept, just repeated
    check-in/check-out pairs per day, so this is a new rule layered on top rather than a
    hook into an existing feature.

    Opened when an identity's presence flips to "outside" (last seen on any camera, per the
    existing cross-camera presence machinery) DURING the configured break window (Settings:
    break_start/break_end). `expected_back_by` = break_end + break_grace_minutes. Closed
    (status=returned) the moment they're seen again; flagged status=missing by a periodic
    cron sweep if still open past expected_back_by.
    """
    _name = "face.break.event"
    _description = "Break/Lunch Event"
    _order = "left_ts desc"

    identity_id = fields.Many2one("face.identity", required=True, ondelete="cascade", index=True)
    left_ts = fields.Datetime(required=True, index=True)
    expected_back_by = fields.Datetime(required=True)
    returned_ts = fields.Datetime(help="Empty while still out.")
    status = fields.Selection(
        [("on_break", "On Break"), ("returned", "Returned"), ("missing", "Missing")],
        default="on_break", required=True, tracking=True,
    )

    @api.model
    def _touch_left(self, identity_id, ts) -> None:
        """Called from face_identity._upsert_presence whenever an identity transitions to
        'outside' — opens a break event only if `ts` falls inside the configured break
        window and one isn't already open for today (avoids duplicate rows if presence
        flickers outside/inside/outside within the same break)."""
        params = self.env["ir.config_parameter"].sudo()
        if params.get_param("face_attendance.break_tracking_enabled", "0") not in ("1", "true", "True"):
            return
        ts = fields.Datetime.to_datetime(ts)
        if not ts or not self._in_break_window(ts, params):
            return
        open_ev = self.search([
            ("identity_id", "=", identity_id), ("status", "=", "on_break"),
        ], limit=1)
        if open_ev:
            return
        break_end_hour = float(params.get_param("face_attendance.break_end", "13.5") or 13.5)
        grace = int(params.get_param("face_attendance.break_grace_minutes", "15") or 15)
        expected = ts.replace(
            hour=int(break_end_hour), minute=int((break_end_hour % 1) * 60), second=0, microsecond=0,
        ) + timedelta(minutes=grace)
        if expected <= ts:
            expected += timedelta(days=1)
        self.create({
            "identity_id": identity_id, "left_ts": ts, "expected_back_by": expected,
        })

    @api.model
    def _touch_returned(self, identity_id, ts) -> None:
        """Called from face_identity._upsert_presence whenever an identity transitions back
        to 'inside' — closes any open break event for them, regardless of whether they made
        it back before or after expected_back_by (the cron may have already flagged it
        'missing'; a late return still gets recorded as returned, just late)."""
        open_ev = self.search([
            ("identity_id", "=", identity_id), ("status", "in", ["on_break", "missing"]),
        ], limit=1)
        if open_ev:
            open_ev.write({"returned_ts": ts, "status": "returned"})

    def _in_break_window(self, ts, params) -> bool:
        start_hour = float(params.get_param("face_attendance.break_start", "13.0") or 13.0)
        end_hour = float(params.get_param("face_attendance.break_end", "13.5") or 13.5)
        hour = ts.hour + ts.minute / 60.0
        if start_hour <= end_hour:
            return start_hour <= hour <= end_hour
        return hour >= start_hour or hour <= end_hour  # wraps past midnight

    @api.model
    def _cron_flag_missing(self) -> None:
        now = fields.Datetime.now()
        overdue = self.search([("status", "=", "on_break"), ("expected_back_by", "<", now)])
        overdue.write({"status": "missing"})
