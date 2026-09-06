# -*- coding: utf-8 -*-
import secrets
from datetime import timedelta

import requests

from odoo import api, fields, models


class FaceServer(models.Model):
    _name = "face.server"
    _description = "Face Attendance Server"
    _inherit = ["mail.thread"]
    _order = "name"

    name = fields.Char(required=True, tracking=True)
    base_url = fields.Char(
        string="Server Base URL", required=True,
        help="Where the server app is reachable, e.g. http://192.168.10.50:8899",
    )
    api_key = fields.Char(
        string="API Key", required=True, copy=False,
        default=lambda self: secrets.token_urlsafe(32),
        help="Shared secret the server sends in the X-Face-Api-Key header.",
    )
    active = fields.Boolean(default=True)

    state = fields.Selection(
        [("online", "Online"), ("offline", "Offline"), ("unknown", "Unknown")],
        default="unknown", tracking=True,
    )
    last_heartbeat = fields.Datetime(readonly=True)
    uptime_s = fields.Float(string="Uptime (s)", readonly=True)
    queue_pending = fields.Integer(string="Queued Events", readonly=True)
    paused = fields.Boolean(readonly=True, help="True when the server is paused (not processing cameras).")
    gallery_ready = fields.Boolean(
        readonly=True,
        help="False while the AI server is still loading its models / pulling employee "
             "reference photos after a (re)start — every face shows as an unrecognised "
             "Visitor until this flips true. Surfaced on the Camera Wall as a "
             "'still starting up' banner instead of leaving that unexplained.")
    gallery_identities = fields.Integer(
        readonly=True, help="How many enrolled identities the AI server currently has loaded.")
    odoo_ping_ms = fields.Float(
        string="Ping to Odoo (ms)", readonly=True,
        help="How long this server's own last heartbeat POST to Odoo took (one heartbeat cycle stale).",
    )

    # ---- live server load (updated on each heartbeat) ----
    cpu_percent = fields.Float(string="CPU %", readonly=True)
    cpu_count = fields.Integer(string="CPU cores", readonly=True)
    ram_used_mb = fields.Integer(string="RAM used (MB)", readonly=True)
    ram_total_mb = fields.Integer(string="RAM total (MB)", readonly=True)
    ram_percent = fields.Float(string="RAM %", readonly=True)
    disk_used_gb = fields.Float(string="Disk used (GB)", readonly=True)
    disk_total_gb = fields.Float(string="Disk total (GB)", readonly=True)
    disk_percent = fields.Float(string="Disk %", readonly=True)
    proc_rss_mb = fields.Integer(string="App RAM (MB)", readonly=True)
    gpu_info = fields.Char(string="GPU", readonly=True)
    gpu_percent = fields.Float(string="GPU %", readonly=True)
    metrics_updated = fields.Datetime(string="Metrics updated", readonly=True)

    # ---- auto-optimization (reported by the server, see server/app/autotune.py) ----
    optimize_summary = fields.Char(
        string="Optimization", readonly=True,
        help="What the server auto-detected and tuned for (or 'auto-optimize OFF').",
    )
    optimize_tier = fields.Char(string="Hardware Tier", readonly=True)

    camera_ids = fields.One2many("face.camera", "server_id", string="Cameras")
    camera_count = fields.Integer(compute="_compute_camera_count")

    @api.depends("camera_ids")
    def _compute_camera_count(self):
        for rec in self:
            rec.camera_count = len(rec.camera_ids)

    def action_regenerate_api_key(self):
        for rec in self:
            rec.api_key = secrets.token_urlsafe(32)

    def action_test_connection(self):
        """Ping the server app's /health endpoint to confirm it's reachable."""
        self.ensure_one()
        if not self.base_url:
            return self._notify("Set the Base URL first.", "danger")
        try:
            resp = requests.get(f"{self.base_url.rstrip('/')}/health", timeout=10)
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            return self._notify(f"❌ Could not reach server: {exc}", "danger")
        cams = len(data.get("cameras", []))
        return self._notify(
            f"✅ Reachable — '{data.get('server')}', {cams} camera(s) running.", "success"
        )

    def _control(self, action):
        self.ensure_one()
        try:
            resp = requests.post(
                f"{self.base_url.rstrip('/')}/api/control",
                json={"action": action},
                headers={"X-Face-Api-Key": self.api_key}, timeout=15,
            )
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            return self._notify(f"❌ {action} failed: {exc}", "danger")
        if not data.get("ok"):
            return self._notify(f"❌ {data.get('error', action + ' failed')}", "danger")
        if action == "pause":
            self.paused = True
        elif action == "resume":
            self.paused = False
        labels = {"pause": "⏸ Paused", "resume": "▶ Resumed",
                  "restart": "🔄 Restarting…", "shutdown": "⏹ Shutting down…"}
        return self._notify(f"✅ {labels.get(action, action)}", "success")

    def action_pause(self):
        return self._control("pause")

    def action_resume(self):
        return self._control("resume")

    def action_restart(self):
        return self._control("restart")

    def action_shutdown(self):
        return self._control("shutdown")

    def action_sync_now(self):
        """Tell the server to re-pull its camera list from Odoo immediately."""
        self.ensure_one()
        try:
            resp = requests.post(
                f"{self.base_url.rstrip('/')}/api/sync",
                headers={"X-Face-Api-Key": self.api_key}, timeout=15,
            )
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            return self._notify(f"❌ Sync failed: {exc}", "danger")
        return self._notify(f"✅ Synced — {data.get('cameras', 0)} camera(s).", "success")

    def action_sync_gallery(self):
        """Tell the server to re-pull enrolled faces (added/removed) immediately."""
        self.ensure_one()
        try:
            resp = requests.post(
                f"{self.base_url.rstrip('/')}/api/sync_gallery",
                headers={"X-Face-Api-Key": self.api_key}, timeout=30,
            )
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            return self._notify(f"❌ Gallery sync failed: {exc}", "danger")
        if not data.get("ok"):
            return self._notify(f"❌ {data.get('error', 'gallery sync failed')}", "danger")
        return self._notify(f"✅ Gallery synced — {data.get('identities', 0)} enrolled face(s).", "success")

    @api.model
    def notify_gallery_changed(self):
        """Called after face.identity create/write/unlink — best-effort push to all servers."""
        for server in self.search([("state", "=", "online")]):
            try:
                requests.post(
                    f"{server.base_url.rstrip('/')}/api/sync_gallery",
                    headers={"X-Face-Api-Key": server.api_key}, timeout=10,
                )
            except requests.RequestException:
                pass  # server will pick it up on its periodic sync anyway

    def _notify(self, message, kind):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": kind, "message": message, "sticky": kind == "danger"},
        }

    def _mark_online_from_heartbeat(self, payload):
        """Called by the REST controller when a heartbeat arrives."""
        self.ensure_one()
        vals = {
            "state": "online",
            "last_heartbeat": fields.Datetime.now(),
            "uptime_s": payload.get("uptime_s", 0.0),
            "queue_pending": (payload.get("queue") or {}).get("pending", 0),
            "paused": bool(payload.get("paused")),
            "odoo_ping_ms": payload.get("odoo_ping_ms") or 0.0,
        }
        recog = payload.get("recognition") or {}
        if recog:
            vals["gallery_ready"] = bool(recog.get("gallery_ready"))
            vals["gallery_identities"] = recog.get("gallery_identities", 0)
        vals.update(self._metrics_vals(payload.get("metrics")))
        opt = payload.get("optimize") or {}
        if opt:
            vals["optimize_summary"] = opt.get("summary") or ""
            vals["optimize_tier"] = opt.get("tier") or ""
        self.sudo().write(vals)

    @staticmethod
    def _metrics_vals(m):
        if not m:
            return {}
        mem = m.get("mem") or {}
        disk = m.get("disk") or {}
        proc = m.get("process") or {}
        gpu = m.get("gpu") or {}
        return {
            "cpu_percent": m.get("cpu_percent", 0.0),
            "cpu_count": m.get("cpu_count", 0),
            "ram_used_mb": mem.get("used_mb", 0),
            "ram_total_mb": mem.get("total_mb", 0),
            "ram_percent": mem.get("percent", 0.0),
            "disk_used_gb": disk.get("used_gb", 0.0),
            "disk_total_gb": disk.get("total_gb", 0.0),
            "disk_percent": disk.get("percent", 0.0),
            "proc_rss_mb": proc.get("rss_mb", 0),
            "gpu_info": (f"{gpu.get('name')} · {gpu.get('mem_used_mb'):.0f}/"
                         f"{gpu.get('mem_total_mb'):.0f}MB · {gpu.get('temp_c'):.0f}°C"
                         if gpu else "No GPU (CPU only)"),
            "gpu_percent": gpu.get("util_percent", 0.0) if gpu else 0.0,
            "metrics_updated": fields.Datetime.now(),
        }

    @api.model
    def _cron_mark_stale_offline(self, stale_minutes=3):
        """Flip servers to offline when heartbeats stop."""
        cutoff = fields.Datetime.now() - timedelta(minutes=stale_minutes)
        stale = self.search([("state", "=", "online"), ("last_heartbeat", "<", cutoff)])
        stale.write({"state": "offline"})
