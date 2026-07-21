# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class FaceAttendanceEvent(models.Model):
    _name = "face.attendance.event"
    _description = "Face Attendance Event (drives hr.attendance)"
    _inherit = ["mail.thread", "face.snapshot.mixin"]
    _order = "ts desc, id desc"

    identity_id = fields.Many2one("face.identity", string="Identity", ondelete="set null")
    camera_id = fields.Many2one("face.camera", string="Camera", ondelete="set null")
    ts = fields.Datetime(string="Timestamp", required=True, index=True)
    action = fields.Selection(
        [("check_in", "Check In"), ("check_out", "Check Out")], required=True,
    )
    hr_attendance_id = fields.Many2one("hr.attendance", string="HR Attendance", ondelete="set null")
    event_uid = fields.Char(string="Event UID", index=True, copy=False)
    note = fields.Char()
    snapshot = fields.Image(string="Snapshot (face)", max_width=640, max_height=640)
    snapshot_full = fields.Image(string="Snapshot (full view)", max_width=1280, max_height=1280)
    snapshot_filename = fields.Char(
        readonly=True, help="Link-mode: filename on the camera server (no upload).")
    snapshot_full_filename = fields.Char(readonly=True)

    _event_uid_uniq = models.Constraint(
        "unique(event_uid)", "Attendance event UID must be unique."
    )

    def unlink(self):
        """Deleting the audit event must NEVER delete the linked hr.attendance (payroll).
        The FK is ondelete='set null', so hr.attendance survives; we just record the fact."""
        linked = self.filtered("hr_attendance_id")
        if linked:
            _logger.info(
                "Deleting %d face.attendance.event row(s); %d linked hr.attendance preserved.",
                len(self), len(linked),
            )
        return super().unlink()

    @api.model
    def register(self, identity, action, ts, camera=None, event_uid=None, snapshot=None,
                snapshot_full=None, snapshot_filename=None, snapshot_full_filename=None):
        """Create the audit event and reflect it into hr.attendance (employees only)."""
        vals = {
            "identity_id": identity.id,
            "action": action,
            "ts": ts,
            "camera_id": camera.id if camera else False,
            "event_uid": event_uid,
            "snapshot": snapshot,
            "snapshot_full": snapshot_full,
            "snapshot_filename": snapshot_filename,
            "snapshot_full_filename": snapshot_full_filename,
        }
        event = self.create(vals)
        if identity.employee_id:
            event._apply_to_hr_attendance()
        else:
            event.note = "Non-employee identity — logged only, no hr.attendance."
        label = "Checked in" if action == "check_in" else "Checked out"
        event._post_snapshot_chatter(f"{label}: {identity.name}")
        return event

    def _apply_to_hr_attendance(self):
        self.ensure_one()
        Attendance = self.env["hr.attendance"].sudo()
        employee = self.identity_id.employee_id
        if self.action == "check_in":
            att = Attendance.create({"employee_id": employee.id, "check_in": self.ts})
            self.hr_attendance_id = att.id
        else:  # check_out — close the latest open attendance
            att = Attendance.search(
                [("employee_id", "=", employee.id), ("check_out", "=", False)],
                order="check_in desc", limit=1,
            )
            if att:
                att.check_out = self.ts
                self.hr_attendance_id = att.id
            else:
                self.note = "Check-out with no open attendance — ignored."
