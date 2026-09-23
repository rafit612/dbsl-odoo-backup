# -*- coding: utf-8 -*-
import base64
import io
import json
import logging
import re

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

from .face_identity import _gemini_call_with_fallback, _gemini_model_priority

_logger = logging.getLogger(__name__)


def _gemini_detect_furniture(api_key: str, model: str, room_b64: str, hint_text: str = "") -> dict:
    """Asks Gemini to find furniture (tables/chairs) in ONE camera image and return each as
    a bounding box in Gemini's own documented 0-1000 normalized [ymin, xmin, ymax, xmax]
    convention for spatial/object-detection tasks — NOT asked to guess real-world or
    top-down coordinates, which a single 2D photo can't give reliably (see face.camera.
    action_ai_detect_furniture's docstring for why this stays scoped to this camera's own
    perspective view). The caller converts box_1000 to real pixel points using the actual
    image dimensions.

    `hint_text`, if given, is an extra sentence appended to the prompt — e.g. "the floor plan
    already shows about 2 table(s) and 4 chair(s) near this camera" — a SOFT cross-check hint
    from the abstract top-down floor map (see action_ai_detect_furniture), not a hard
    constraint; Gemini's own count from the actual image still wins if it disagrees."""
    from .face_identity import _GEMINI_BASE
    prompt = (
        "This is a single frame from a security camera. Identify visible furniture and "
        "structural elements — tables, chairs, and walls only. For each one you're "
        "reasonably confident about, return its bounding box. Skip anything ambiguous or "
        "partially out of frame — do not guess. Return an empty list if none are clearly "
        "visible."
    )
    if hint_text:
        prompt += " For reference only (sanity-check against what you actually see in the " \
                   f"image, don't just copy it): {hint_text}."
    parts = [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": room_b64}}]
    url = f"{_GEMINI_BASE}/models/{model.removeprefix('models/')}:generateContent"
    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "response_mime_type": "application/json",
            "response_schema": {
                "type": "OBJECT",
                "properties": {
                    "items": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "kind": {"type": "STRING", "enum": ["table", "chair", "wall"]},
                                "confidence": {"type": "NUMBER"},
                                "box_1000": {
                                    "type": "ARRAY", "items": {"type": "INTEGER"},
                                    "description": "[ymin, xmin, ymax, xmax], each 0-1000",
                                },
                            },
                            "required": ["kind", "confidence", "box_1000"],
                        },
                    },
                },
                "required": ["items"],
            },
        },
    }
    resp = requests.post(url, params={"key": api_key}, json=body, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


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
            # 'furniture' zones are Live View visual-only annotations (see face.zone.kind) —
            # excluded here so the server's ZoneTracker / work-time tracking never sees them.
            "zones": [z.to_sync_dict() for z in self.env["face.zone"].search(
                [("camera_id", "=", self.id), ("active", "=", True), ("kind", "!=", "furniture")])],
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

    def action_ai_detect_furniture(self) -> dict:
        """Take a fresh snapshot from this camera and ask Gemini to auto-detect furniture
        (tables/chairs), auto-creating face.zone(kind='furniture') shapes from what it finds
        — no manual drawing. Deliberately scoped to THIS camera's own 2D perspective image:
        it does NOT attempt to place furniture on the abstract top-down floor map, which
        would need per-camera calibration/homography this doesn't have (see the floor-map
        feature plan's scope notes) — the shapes land in this camera's own Live View, same
        coordinate space a hand-drawn zone already uses. Returns a plain dict (not the
        _notify() client-action format) since this is called from the Live View's JSON-RPC
        controller route, not an Odoo backend form button."""
        self.ensure_one()
        params = self.env["ir.config_parameter"].sudo()
        api_key = params.get_str("face_attendance.gemini_api_key", False)
        if not api_key:
            return {"ok": False, "error": "Set a Gemini API Key in Settings first."}
        server = self.server_id
        if not server.base_url:
            return {"ok": False, "error": "Server Base URL not set"}
        try:
            resp = requests.get(
                f"{server.base_url.rstrip('/')}/api/snapshot/{self.cam_key}",
                headers={"X-Face-Api-Key": server.api_key}, timeout=15,
            )
        except requests.RequestException as exc:
            return {"ok": False, "error": f"Snapshot failed: {exc}"}
        if resp.status_code != 200 or not resp.content:
            return {"ok": False, "error": "No frame available (camera offline?)"}

        from PIL import Image
        try:
            width, height = Image.open(io.BytesIO(resp.content)).size
        except Exception:
            return {"ok": False, "error": "Could not read the snapshot image"}
        room_b64 = base64.b64encode(resp.content).decode()

        models_priority = _gemini_model_priority(
            api_key, params.get_str("face_attendance.gemini_model", False))
        if not models_priority:
            return {"ok": False, "error": "No usable Gemini models found for this API key."}

        hint_text = self._floor_map_furniture_hint()

        dead_models = set()
        try:
            result, used = _gemini_call_with_fallback(
                models_priority, dead_models,
                lambda m: _gemini_detect_furniture(api_key, m, room_b64, hint_text))
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        if result is None:
            return {"ok": False, "error": "All Gemini models exhausted (quota) — try again later."}

        Zone = self.env["face.zone"]
        # Number each detected kind (AI: chair 1, AI: chair 2, ...) — otherwise every chair/
        # table the AI finds gets the exact same name, and the "All Elements" list (or the
        # Live View canvas) has no way to tell them apart at a glance. Continues from
        # whatever's already there instead of restarting at 1, so re-running this button
        # doesn't produce duplicate numbers alongside earlier AI-detected shapes.
        existing = Zone.search([("camera_id", "=", self.id), ("kind", "=", "furniture")])
        next_num = {}
        for z in existing:
            m = re.match(r"^AI: (\w+) (\d+)$", z.name or "")
            if m:
                kind_word, num = m.group(1), int(m.group(2))
                next_num[kind_word] = max(next_num.get(kind_word, 0), num)

        created = 0
        for item in (result.get("items") or []):
            if (item.get("confidence") or 0) < 0.5:
                continue
            box = item.get("box_1000") or []
            if len(box) != 4:
                continue
            try:
                ymin, xmin, ymax, xmax = (float(v) for v in box)
            except (TypeError, ValueError):
                continue
            x1, y1 = xmin / 1000 * width, ymin / 1000 * height
            x2, y2 = xmax / 1000 * width, ymax / 1000 * height
            if x2 <= x1 or y2 <= y1:
                continue
            points = [[round(x1), round(y1)], [round(x2), round(y1)],
                      [round(x2), round(y2)], [round(x1), round(y2)]]
            kind_word = item.get("kind") or "furniture"
            next_num[kind_word] = next_num.get(kind_word, 0) + 1
            Zone.create({
                "name": f"AI: {kind_word} {next_num[kind_word]}", "camera_id": self.id,
                "kind": "furniture", "points": json.dumps(points),
            })
            created += 1
        return {"ok": True, "created": created, "model": used}

    def _floor_map_furniture_hint(self) -> str:
        """If this camera is placed on a face.floor (see face.floor.object), count nearby
        table/chair/wall icons already drawn there and phrase it as a soft cross-check
        sentence for the Gemini prompt above. Empty string (no hint) if the camera isn't
        placed on any floor map yet — this is purely a nice-to-have aid, never a hard
        requirement."""
        self.ensure_one()
        placement = self.env["face.floor.object"].sudo().search(
            [("camera_id", "=", self.id), ("kind", "=", "camera")], limit=1)
        if not placement:
            return ""
        siblings = self.env["face.floor.object"].sudo().search([
            ("floor_id", "=", placement.floor_id.id),
            ("kind", "in", ["table", "chair", "wall", "glass_wall"]),
        ])
        tables = len(siblings.filtered(lambda o: o.kind == "table"))
        chairs = len(siblings.filtered(lambda o: o.kind == "chair"))
        walls = len(siblings.filtered(lambda o: o.kind in ("wall", "glass_wall")))
        if not tables and not chairs and not walls:
            return ""
        return (f"the floor plan already shows about {tables} table(s), {chairs} chair(s), "
                f"and {walls} wall segment(s) on this floor")

    def _notify(self, message, kind):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": kind, "message": message, "sticky": kind == "danger"},
        }
