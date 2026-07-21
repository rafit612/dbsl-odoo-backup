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

    @http.route("/face_attendance/live/<int:cam_id>", type="http", auth="user", website=False)
    def camera_live(self, cam_id, **kw):
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return request.not_found()
        return request.render("dotbd_face_attendance.camera_live_page", {"cam": cam})
