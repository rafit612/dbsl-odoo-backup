# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class FaceRetentionPolicy(models.Model):
    _name = "face.retention.policy"
    _description = "Face Attendance Retention Policy"
    _order = "model_target"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    model_target = fields.Selection(
        [
            ("face.recognition.event", "Recognition events"),
            ("face.unknown.visitor", "Unknown visitors"),
            ("face.attendance.event", "Attendance audit events"),
        ],
        required=True, string="Applies To",
    )
    age_preset = fields.Selection(
        [("7", "1 week"), ("14", "2 weeks"), ("30", "30 days"),
         ("0", "Never"), ("custom", "Custom")],
        string="Retention", default="14",
        help="Preset for how long to keep rows. Choose Custom to set an exact number of days.",
    )
    max_age_days = fields.Integer(
        string="Delete Older Than (days)", default=14,
        help="Rows older than this are purged by the daily cron. 0 = never purge.",
    )

    @api.onchange("age_preset")
    def _onchange_age_preset(self):
        if self.age_preset and self.age_preset != "custom":
            self.max_age_days = int(self.age_preset)
    # Storage-cap recycling and camera loop-recording are enforced on the SERVER/DEVICE;
    # these fields let Odoo carry the intent to the server via /gallery-style sync later.
    storage_quota_mb = fields.Integer(string="Server Snapshot Quota (MB)", default=2048)
    high_water_pct = fields.Integer(default=80)
    low_water_pct = fields.Integer(default=60)
    camera_recycle = fields.Boolean(
        string="Device Overwrite-When-Full", default=True,
        help="Ask the camera/DVR/NVR to loop-record (overwrite oldest) when storage is full.",
    )

    def _apply_purge(self):
        """Delete rows older than each record's max_age_days. Returns total removed."""
        now = fields.Datetime.now()
        removed = 0
        for policy in self.filtered(lambda p: p.max_age_days > 0):
            cutoff = now - timedelta(days=policy.max_age_days)
            model = self.env[policy.model_target].sudo()
            date_field = "ts" if "ts" in model._fields else "last_seen"
            old = model.search([(date_field, "<", cutoff)])
            removed += len(old)
            old.unlink()
        return removed

    @api.model
    def _cron_purge(self):
        """Daily: delete rows older than each active policy's max_age_days."""
        self.search([("active", "=", True), ("max_age_days", ">", 0)])._apply_purge()

    def action_purge_now(self):
        """Manager button: run this policy's purge immediately."""
        removed = self._apply_purge()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": f"Retention purge complete — {removed} record(s) removed.",
                "sticky": False,
            },
        }
