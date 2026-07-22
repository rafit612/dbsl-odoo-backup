# -*- coding: utf-8 -*-
import base64
import logging

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class FaceCamera(models.Model):
    _name = "face.camera"
    _description = "Face Attendance Camera"
    _inherit = ["mail.thread"]
    _order = "name"

    name = fields.Char(required=True, tracking=True)
    cam_key = fields.Char(
        string="Camera Key", required=True, copy=False,
        help="Stable id the server uses for this camera (e.g. cam142). Auto-suggested.",
    )
    server_id = fields.Many2one("face.server", string="Server", required=True, ondelete="cascade")
    active = fields.Boolean(default=True)
    enabled = fields.Boolean(
        default=True, tracking=True,
        help="When on, the server app will connect to this camera. Turn off to pause it.",
    )

    # ---- connection (the server pulls these to build the RTSP URL) ----
    host = fields.Char(string="IP / Host", required=True, tracking=True)
    port = fields.Integer(default=554, required=True)
    username = fields.Char(default="admin", required=True)
    password = fields.Char(
        help="RTSP/device password. Stored for the server to build the stream URL.",
    )
    channel = fields.Integer(default=1, required=True)
    subtype = fields.Integer(
        default=1, required=True,
        help="0 = main stream, 1 = substream (recommended for recognition).",
    )
    path_template = fields.Char(
        default="/cam/realmonitor?channel={channel}&subtype={subtype}",
        required=True,
        help="Dahua/Imou-style path. {channel}/{subtype} are substituted.",
    )

    role = fields.Selection(
        [("entry", "Entry"), ("exit", "Exit"), ("area", "Area / Both")],
        default="area", required=True, tracking=True,
    )
    decision_mode = fields.Selection(
        [
            ("presence_timeout", "Presence + timeout"),
            ("entry_exit", "Entry / Exit cameras"),
            ("line_crossing", "Line crossing"),
            ("composite", "Composite"),
        ],
        default="presence_timeout", required=True,
    )
    location = fields.Char(help="Free-text location / workplace label.")
    line_config = fields.Text(help="JSON config for the virtual line (line-crossing mode).")

    video_quality = fields.Selection(
        [
            ("auto", "Auto (adapts to network)"),
            ("high", "High — main stream"),
            ("medium", "Medium — substream"),
            ("low", "Low — substream, reduced fps"),
            ("custom", "Custom (advanced fields below)"),
        ],
        default="auto", required=True, tracking=True,
        help="Auto starts at Medium and steps down to Low after repeated connection "
             "failures, stepping back up after a stable run. High uses the main "
             "(full-resolution) stream instead of the substream.",
    )
    jpeg_quality = fields.Integer(
        string="Custom JPEG Quality", default=6,
        help="ffmpeg -q:v scale: 2 = best/largest, 31 = worst/smallest. Only used when "
             "Video Quality = Custom.",
    )
    active_quality = fields.Char(
        readonly=True, copy=False,
        help="The quality level the server is actually using right now (reported on heartbeat).",
    )

    online = fields.Boolean(readonly=True)
    last_seen = fields.Datetime(readonly=True)
    ping_ms = fields.Float(
        string="Ping (ms)", readonly=True,
        help="TCP-connect latency from the SERVER to this camera's RTSP port (a portable "
             "stand-in for ICMP ping, which needs root).",
    )
    avg_ping_ms = fields.Float(
        string="Avg Ping (ms)", compute="_compute_avg_ping_ms",
        help="Average of (server → camera) and (server → Odoo) latency — a rough end-to-end "
             "figure for how 'live' this camera's feed currently is.",
    )
    test_result = fields.Char(readonly=True, copy=False, help="Last Test Connection result.")
    last_snapshot = fields.Image(string="Last Snapshot", readonly=True, copy=False,
                                 max_width=1280, max_height=1280)
    last_snapshot_at = fields.Datetime(readonly=True, copy=False)

    live_url = fields.Char(compute="_compute_live_url")

    _cam_key_uniq = models.Constraint("unique(cam_key)", "Camera Key must be unique.")

    @api.depends("ping_ms", "server_id.odoo_ping_ms")
    def _compute_avg_ping_ms(self):
        for rec in self:
            parts = [p for p in (rec.ping_ms, rec.server_id.odoo_ping_ms) if p]
            rec.avg_ping_ms = round(sum(parts) / len(parts), 1) if parts else 0.0

    @api.depends("server_id.base_url", "cam_key")
    def _compute_live_url(self):
        for rec in self:
            if rec.server_id.base_url and rec.cam_key:
                rec.live_url = f"{rec.server_id.base_url.rstrip('/')}/live/{rec.cam_key}"
            else:
                rec.live_url = False

    def _stream_path(self):
        self.ensure_one()
        return self.path_template.format(channel=self.channel, subtype=self.subtype)

    def action_live_view(self):
        """Open the rich single-camera live page (box on/off toggle + refresh control)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/face_attendance/live/{self.id}",
            "target": "new",
        }

    def to_sync_dict(self):
        """Connection payload the server app pulls to (dis)connect this camera."""
        self.ensure_one()
        return {
            "id": self.cam_key,
            "name": self.name,
            "role": self.role,
            "decision_mode": self.decision_mode,
            "host": self.host,
            "port": self.port,
            "username": self.username,
            "password": self.password or "",
            "channel": self.channel,
            "subtype": self.subtype,
            "path_template": self.path_template,
            "line_config": self.line_config or "",
            "enabled": self.enabled and self.active,
            "quality": self.video_quality,
            "jpeg_quality": self.jpeg_quality if self.video_quality == "custom" else None,
        }

    def action_test_connection(self):
        """Ask the server app to probe this camera's RTSP stream and report back."""
        self.ensure_one()
        server = self.server_id
        if not server.base_url:
            raise UserError("Set the server's Base URL first.")
        url = f"{server.base_url.rstrip('/')}/api/camera/test"
        try:
            resp = requests.post(
                url, json=self.to_sync_dict(),
                headers={"X-Face-Api-Key": server.api_key},
                timeout=30,
            )
            data = resp.json()
        except requests.RequestException as exc:
            self.test_result = f"❌ Could not reach server: {exc}"
            return self._notify(self.test_result, "danger")
        except ValueError:
            self.test_result = "❌ Bad response from server"
            return self._notify(self.test_result, "danger")

        if data.get("ok"):
            self.test_result = (
                f"✅ OK — {data.get('codec')} {data.get('width')}x{data.get('height')} "
                f"@ {data.get('fps')}fps"
            )
            return self._notify(self.test_result, "success")
        self.test_result = f"❌ {data.get('error', 'connection failed')}"
        return self._notify(self.test_result, "danger")

    def action_reconnect(self):
        """Force the server to drop and immediately re-establish this camera's connection —
        for when it's stuck online=false / stale after a network blip (see camera.py's
        stall watchdog for the automatic version of this; this is the manual trigger)."""
        self.ensure_one()
        server = self.server_id
        if not server.base_url:
            raise UserError("Set the server's Base URL first.")
        try:
            resp = requests.post(
                f"{server.base_url.rstrip('/')}/api/camera/reconnect/{self.cam_key}",
                headers={"X-Face-Api-Key": server.api_key}, timeout=15,
            )
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            return self._notify(f"❌ Reconnect failed: {exc}", "danger")
        if not data.get("ok"):
            return self._notify(f"❌ {data.get('error', 'reconnect failed')}", "danger")
        return self._notify("✅ Reconnecting…", "success")

    def action_set_video_quality(self, quality):
        """Change this camera's Video Quality from the Camera Wall / Live View quality button
        (not to be confused with the per-viewer downscale ?q= param, which never touches this
        field — this is the actual recording/detection quality). Writing the field alone isn't
        enough: the server only re-reads it on its next `/api/sync` pull (its CameraConfig
        signature includes `quality`, so a change here makes the next sync tear down and
        rebuild that one worker with the new stream params) — so this also pokes /api/sync to
        make the switch happen immediately instead of waiting for the periodic sync loop."""
        self.ensure_one()
        labels = dict(self._fields["video_quality"].selection)
        if quality not in labels:
            raise UserError(f"Invalid video quality: {quality}")
        self.video_quality = quality
        server = self.server_id
        if server.base_url:
            try:
                requests.post(f"{server.base_url.rstrip('/')}/api/sync",
                              headers={"X-Face-Api-Key": server.api_key}, timeout=10)
            except requests.RequestException:
                pass  # field is saved either way; next periodic sync will still pick it up
        return self._notify(f"✅ Video quality set to {labels[quality]}", "success")

    def _record_call(self, action):
        """Proxy start/stop to the server's manual-record endpoints (Live View / Camera Wall
        "Record" button). Returns the server's JSON dict as-is for the JS toast — this never
        creates any Odoo record; the clip is saved server-side only (see CLAUDE.md constraint)."""
        self.ensure_one()
        server = self.server_id
        if not server.base_url:
            return {"ok": False, "error": "Server Base URL not set"}
        try:
            resp = requests.post(
                f"{server.base_url.rstrip('/')}/api/camera/record/{action}/{self.cam_key}",
                headers={"X-Face-Api-Key": server.api_key}, timeout=15,
            )
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def action_capture_snapshot(self):
        """Grab the current frame from the server and store it on the record."""
        self.ensure_one()
        server = self.server_id
        url = f"{server.base_url.rstrip('/')}/api/snapshot/{self.cam_key}"
        try:
            resp = requests.get(url, headers={"X-Face-Api-Key": server.api_key}, timeout=15)
        except requests.RequestException as exc:
            return self._notify(f"❌ Snapshot failed: {exc}", "danger")
        if resp.status_code != 200 or not resp.content:
            return self._notify("❌ No frame available (camera offline?)", "danger")
        self.write({
            "last_snapshot": base64.b64encode(resp.content),
            "last_snapshot_at": fields.Datetime.now(),
        })
        return self._notify("✅ Snapshot captured", "success")

    def _notify(self, message, kind):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": kind, "message": message, "sticky": kind == "danger"},
        }
