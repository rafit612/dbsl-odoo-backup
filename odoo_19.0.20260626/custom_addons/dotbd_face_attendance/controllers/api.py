# -*- coding: utf-8 -*-
"""REST API the server app talks to. Token auth via the X-Face-Api-Key header.

All routes are auth='public' and validate the API key against a face.server record, then
operate with sudo(). Bodies and responses are JSON. Events carry an event_uid so offline
replays are idempotent (duplicates are skipped, not double-posted).
"""
import base64
import binascii
import json
import logging

from odoo import fields, http
from odoo.http import request

_logger = logging.getLogger(__name__)


def _json(data, status=200):
    return request.make_response(
        json.dumps(data),
        headers=[("Content-Type", "application/json")],
        status=status,
    )


def _b64_image(value):
    """Accept a base64 data string from the server; return bytes for a Binary/Image field."""
    if not value:
        return False
    if isinstance(value, str) and value.startswith("data:"):
        value = value.split(",", 1)[-1]
    try:
        base64.b64decode(value, validate=True)
        return value  # Odoo Binary/Image fields accept base64 str
    except (binascii.Error, ValueError):
        return False


class FaceApi(http.Controller):

    # ---- helpers ---------------------------------------------------
    def _authed_server(self):
        key = request.httprequest.headers.get("X-Face-Api-Key")
        if not key:
            return None
        return request.env["face.server"].sudo().search([("api_key", "=", key)], limit=1)

    def _body(self):
        try:
            return json.loads(request.httprequest.get_data() or b"{}")
        except (ValueError, TypeError):
            return {}

    def _camera(self, server, cam_key):
        if not cam_key:
            return request.env["face.camera"]
        return request.env["face.camera"].sudo().search(
            [("server_id", "=", server.id), ("cam_key", "=", cam_key)], limit=1
        )

    # ---- heartbeat -------------------------------------------------
    @http.route("/face_attendance/api/heartbeat", type="http", auth="public",
                methods=["POST"], csrf=False)
    def heartbeat(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        payload = self._body()
        server._mark_online_from_heartbeat(payload)
        # reflect per-camera online status
        now = fields.Datetime.now()
        for cam in payload.get("cameras", []):
            rec = self._camera(server, cam.get("id"))
            if rec:
                online = bool(cam.get("online"))
                rec.sudo().write({
                    "online": online,
                    "last_seen": now if online else rec.last_seen,
                    "active_quality": cam.get("quality") or rec.active_quality,
                })
        return _json({"ok": True, "server": server.name})

    # ---- recognition events ---------------------------------------
    @http.route("/face_attendance/api/event/recognition", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_recognition(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Event = request.env["face.recognition.event"].sudo()
        created = 0
        for item in self._body().get("events", []):
            uid = item.get("event_uid")
            if uid and Event.search_count([("event_uid", "=", uid)]):
                continue  # idempotent
            Event.create({
                "identity_id": item.get("identity_id"),
                "camera_id": self._camera(server, item.get("camera")).id or False,
                "ts": item.get("ts"),
                "direction": item.get("direction", "unknown"),
                "score": item.get("score", 0.0),
                "track_id": item.get("track_id"),
                "snapshot": _b64_image(item.get("snapshot")),
                "snapshot_full": _b64_image(item.get("snapshot_full")),
                "event_uid": uid,
            })
            created += 1
        return _json({"ok": True, "created": created})

    # ---- attendance (check in/out) --------------------------------
    @http.route("/face_attendance/api/event/attendance", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_attendance(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        AttEvent = request.env["face.attendance.event"].sudo()
        Identity = request.env["face.identity"].sudo()
        results = []
        for item in self._body().get("events", []):
            uid = item.get("event_uid")
            if uid and AttEvent.search_count([("event_uid", "=", uid)]):
                results.append({"event_uid": uid, "status": "duplicate"})
                continue
            identity = Identity.browse(item.get("identity_id"))
            if not identity.exists():
                results.append({"event_uid": uid, "status": "unknown_identity"})
                continue
            camera = self._camera(server, item.get("camera"))
            AttEvent.register(
                identity=identity,
                action=item.get("action"),
                ts=item.get("ts"),
                camera=camera or None,
                event_uid=uid,
                snapshot=_b64_image(item.get("snapshot")),
                snapshot_full=_b64_image(item.get("snapshot_full")),
            )
            results.append({"event_uid": uid, "status": "ok"})
        return _json({"ok": True, "results": results})

    # ---- unknown visitors -----------------------------------------
    @http.route("/face_attendance/api/event/unknown", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_unknown(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Unknown = request.env["face.unknown.visitor"].sudo()
        created = 0
        for item in self._body().get("events", []):
            uid = item.get("event_uid")
            if uid and Unknown.search_count([("event_uid", "=", uid)]):
                continue
            Unknown.create({
                "first_seen": item.get("first_seen"),
                "last_seen": item.get("last_seen") or item.get("first_seen"),
                "camera_id": self._camera(server, item.get("camera")).id or False,
                "snapshot": _b64_image(item.get("snapshot")),
                "snapshot_full": _b64_image(item.get("snapshot_full")),
                "track_summary": item.get("track_summary"),
                "track_id": item.get("track_id"),
                "event_uid": uid,
            })
            created += 1
        return _json({"ok": True, "created": created})

    # ---- event video clips ----------------------------------------
    @http.route("/face_attendance/api/event/clip", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_clip(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Rec = request.env["face.recording"].sudo()
        created = 0
        for item in self._body().get("events", []):
            uid = item.get("event_uid")
            if uid and Rec.search_count([("event_uid", "=", uid)]):
                continue  # idempotent
            Rec.create({
                "camera_id": self._camera(server, item.get("camera")).id or False,
                "ts": item.get("ts"),
                "reason": item.get("reason", "motion"),
                "duration_s": item.get("duration_s", 0.0),
                "video": _b64_image(item.get("video_b64")),
                "video_filename": item.get("filename") or "clip.mp4",
                "event_uid": uid,
            })
            created += 1
        return _json({"ok": True, "created": created})

    # ---- server settings (server pulls feature config) ------------
    @http.route("/face_attendance/api/settings", type="http", auth="public",
                methods=["GET"], csrf=False)
    def settings(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        p = request.env["ir.config_parameter"].sudo()

        def _b(key, default="1"):
            return (p.get_param(key, default) or "").lower() in ("1", "true", "yes")

        return _json({"ok": True, "settings": {
            "recognition_enabled": _b("face_attendance.recognition_enabled"),
            "object_detection": _b("face_attendance.object_detection", "0"),
            "recording": {
                "enabled": _b("face_attendance.recording_enabled"),
                "motion_trigger": _b("face_attendance.motion_recording"),
                "seconds": int(p.get_param("face_attendance.recording_seconds", "10") or 10),
            },
        }})

    # ---- cameras (server pulls its camera list dynamically) -------
    @http.route("/face_attendance/api/cameras", type="http", auth="public",
                methods=["GET"], csrf=False)
    def cameras(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        cams = request.env["face.camera"].sudo().search([
            ("server_id", "=", server.id), ("active", "=", True),
        ])
        return _json({"ok": True, "cameras": [c.to_sync_dict() for c in cams]})

    # ---- gallery (server pulls enrolled identities) ---------------
    @http.route("/face_attendance/api/gallery", type="http", auth="public",
                methods=["GET"], csrf=False)
    def gallery(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Identity = request.env["face.identity"].sudo()
        out = []
        for ident in Identity.search([("active", "=", True)]):
            image = ident._resolve_image_source()
            if not image:
                continue
            out.append({
                "identity_id": ident.id,
                "name": ident.name,
                "kind": ident.kind,
                "embedding_version": ident.embedding_version,
                "image_b64": image.decode() if isinstance(image, bytes) else image,
            })
        return _json({"ok": True, "identities": out})
