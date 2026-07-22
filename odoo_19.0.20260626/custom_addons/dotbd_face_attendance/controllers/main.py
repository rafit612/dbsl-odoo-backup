# -*- coding: utf-8 -*-
"""Backend web page: the in-app Setup Guide for deploying the server application."""
import json

from odoo import http
from odoo.http import request

DEFAULT_GITHUB_URL = "https://github.com/dotbd/dotbd_face_attendance"


class FaceSetupGuide(http.Controller):

    @http.route("/face_attendance/setup", type="http", auth="user", website=False)
    def setup_guide(self, **kw):
        params = request.env["ir.config_parameter"].sudo()
        github_url = params.get_param("face_attendance.github_url", DEFAULT_GITHUB_URL)
        odoo_base = params.get_param("web.base.url", "")
        server = request.env["face.server"].sudo().search([], limit=1)
        return request.render("dotbd_face_attendance.setup_guide_page", {
            "github_url": github_url,
            "odoo_base": odoo_base,
            "server": server,
        })

    @http.route("/face_attendance/wall", type="http", auth="user", website=False)
    def camera_wall(self, **kw):
        cams = request.env["face.camera"].search([("enabled", "=", True)])
        return request.render("dotbd_face_attendance.camera_wall_page", {"cameras": cams})

    @http.route("/face_attendance/metrics", type="http", auth="user", website=False)
    def wall_metrics(self, **kw):
        """Live server resource usage for the camera-wall corner overlay (polled by JS)."""
        server = request.env["face.server"].sudo().search(
            [("state", "=", "online")], limit=1,
        ) or request.env["face.server"].sudo().search([], limit=1)
        data = {"online": False}
        if server:
            data = {
                "online": server.state == "online",
                "name": server.name,
                "cpu": round(server.cpu_percent or 0.0),
                "ram": round(server.ram_percent or 0.0),
                "ram_used_mb": round(server.ram_used_mb or 0.0),
                "ram_total_mb": round(server.ram_total_mb or 0.0),
                "disk": round(server.disk_percent or 0.0),
                "disk_used_gb": round(server.disk_used_gb or 0.0, 1),
                "disk_total_gb": round(server.disk_total_gb or 0.0, 1),
                "gpu": round(server.gpu_percent or 0.0),
                "gpu_info": server.gpu_info or "No GPU",
                "odoo_ping_ms": round(server.odoo_ping_ms or 0.0, 1),
                # what's ACTUALLY detected/used (vendor GPU + CPU thread count) — the "gpu"
                # field above only ever reflects nvidia-smi, so it reads "No GPU" on any
                # Intel/AMD box even when that iGPU/threading was genuinely detected.
                "hardware": server.optimize_summary or "",
            }
        cameras = {}
        for cam in request.env["face.camera"].sudo().search([("enabled", "=", True)]):
            cameras[cam.id] = {
                "online": cam.online,
                "ping_ms": round(cam.ping_ms or 0.0, 1) if cam.ping_ms else None,
                "avg_ping_ms": round(cam.avg_ping_ms or 0.0, 1) if cam.avg_ping_ms else None,
            }
        data["cameras"] = cameras
        return request.make_response(
            json.dumps(data), headers=[("Content-Type", "application/json")],
        )

    @http.route("/face_attendance/recent_events", type="http", auth="user", website=False)
    def recent_events(self, limit="20", **kw):
        """Latest detections across ALL cameras/event types, newest first — feeds the Camera
        Wall's top event strip (thumbnail + who/what + camera + when), polled by JS."""
        try:
            limit = max(1, min(50, int(limit)))
        except (TypeError, ValueError):
            limit = 20

        def thumb(rec):
            if rec.snapshot:
                return f"/web/image/{rec._name}/{rec.id}/snapshot"
            return rec.media_thumb_url or False

        events = []
        Recognition = request.env["face.recognition.event"].sudo()
        for rec in Recognition.search([], order="ts desc", limit=limit):
            events.append({
                "ts": rec.ts.isoformat() if rec.ts else "",
                "kind": "known" if rec.identity_id else "unknown",
                "label": rec.identity_id.name if rec.identity_id else "Unknown face",
                "camera": rec.camera_id.name or "",
                "thumb": thumb(rec),
            })
        Unknown = request.env["face.unknown.visitor"].sudo()
        for rec in Unknown.search([], order="last_seen desc", limit=limit):
            events.append({
                "ts": rec.last_seen.isoformat() if rec.last_seen else "",
                "kind": "unknown",
                "label": "Unknown visitor",
                "camera": rec.camera_id.name or "",
                "thumb": thumb(rec),
            })
        Attendance = request.env["face.attendance.event"].sudo()
        for rec in Attendance.search([], order="ts desc", limit=limit):
            events.append({
                "ts": rec.ts.isoformat() if rec.ts else "",
                "kind": "attendance",
                "label": f"{rec.identity_id.name or '?'} — {rec.action.replace('_', ' ')}",
                "camera": rec.camera_id.name or "",
                "thumb": thumb(rec),
            })
        Plate = request.env["face.plate.event"].sudo()
        for rec in Plate.search([], order="ts desc", limit=limit):
            events.append({
                "ts": rec.ts.isoformat() if rec.ts else "",
                "kind": "plate",
                "label": f"Plate {rec.plate_number}",
                "camera": rec.camera_id.name or "",
                "thumb": thumb(rec),
            })

        events.sort(key=lambda e: e["ts"], reverse=True)
        return request.make_response(
            json.dumps({"ok": True, "events": events[:limit]}),
            headers=[("Content-Type", "application/json")],
        )

    @http.route("/face_attendance/camera/<int:cam_id>/reconnect", type="json", auth="user")
    def camera_reconnect(self, cam_id, **kw):
        """Called by the Reconnect button on the camera wall / live view (JS fetch)."""
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return {"ok": False, "error": "camera not found"}
        try:
            cam.action_reconnect()
        except Exception as exc:  # pragma: no cover - surfaced to the JS toast
            return {"ok": False, "error": str(exc)}
        return {"ok": True}

    @http.route("/face_attendance/camera/<int:cam_id>/set_quality", type="json", auth="user")
    def camera_set_quality(self, cam_id, quality=None, **kw):
        """Per-camera Video Quality button (Camera Wall / Live View) — distinct from the
        per-viewer ?q= downscale selector, this changes the camera's actual recording/
        detection stream (auto/high/medium/low)."""
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return {"ok": False, "error": "camera not found"}
        try:
            cam.action_set_video_quality(quality)
        except Exception as exc:  # pragma: no cover - surfaced to the JS toast
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "quality": quality}

    @http.route("/face_attendance/camera/<int:cam_id>/record_start", type="json", auth="user")
    def camera_record_start(self, cam_id, **kw):
        """Manual Record button: starts an open-ended recording that stays entirely on the
        server device — no face.recording row is ever created for this (see CLAUDE.md)."""
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return {"ok": False, "error": "camera not found"}
        return cam._record_call("start")

    @http.route("/face_attendance/camera/<int:cam_id>/record_stop", type="json", auth="user")
    def camera_record_stop(self, cam_id, **kw):
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return {"ok": False, "error": "camera not found"}
        return cam._record_call("stop")

    @http.route("/face_attendance/live/<int:cam_id>", type="http", auth="user", website=False)
    def camera_live(self, cam_id, **kw):
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return request.not_found()
        return request.render("dotbd_face_attendance.camera_live_page", {"cam": cam})
