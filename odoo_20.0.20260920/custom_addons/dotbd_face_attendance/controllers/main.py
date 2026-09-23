# -*- coding: utf-8 -*-
"""Backend web page: the in-app Setup Guide for deploying the server application."""
import hmac
import json
import math
from datetime import timedelta

import requests

from odoo import fields, http
from odoo.http import request

DEFAULT_GITHUB_URL = "https://github.com/dotbd/dotbd_face_attendance"

# Rough monocular distance mapping for floor-map dot placement (see face.recognition.event.
# distance_ratio) — a bigger ratio (bigger face relative to frame) means closer to the
# camera. No per-camera calibration exists, so these bounds are heuristic defaults covering
# a typical ceiling/wall-mounted security camera's near-to-far range.
_DISTANCE_RATIO_NEAR = 0.35  # big face -> right at the camera
_DISTANCE_RATIO_FAR = 0.02   # tiny face -> the cone's far edge


def _json_response(data, status=200):
    return request.make_response(
        json.dumps(data), status=status,
        headers=[("Content-Type", "application/json")],
    )


def _distance_point(cam_obj, distance_ratio):
    """Estimate a floor-map point along a camera's own drawn coverage cone (see
    face.floor.object.coverage_points), using distance_ratio as a rough "how close" signal —
    deliberately approximate (no per-camera calibration), but a real improvement over always
    placing a dot at the camera's icon: it uses the cone the admin already drew as the only
    reference "how far this camera sees" available. Falls back to the camera icon's own
    center when there's no cone drawn or no distance signal to place along it."""
    ccx = cam_obj.position_x + cam_obj.width / 2
    ccy = cam_obj.position_y + cam_obj.height / 2
    pts = cam_obj._get_coverage_points()
    if not pts or distance_ratio is None:
        return ccx, ccy
    rad = math.radians(cam_obj.rotation or 0)
    abs_pts = [(
        ccx + (rdx * math.cos(rad) - rdy * math.sin(rad)),
        ccy + (rdx * math.sin(rad) + rdy * math.cos(rad)),
    ) for rdx, rdy in pts]
    far_x = sum(p[0] for p in abs_pts) / len(abs_pts)
    far_y = sum(p[1] for p in abs_pts) / len(abs_pts)
    ratio = max(_DISTANCE_RATIO_FAR, min(_DISTANCE_RATIO_NEAR, distance_ratio))
    frac = 1.0 - ((ratio - _DISTANCE_RATIO_FAR) / (_DISTANCE_RATIO_NEAR - _DISTANCE_RATIO_FAR))
    return ccx + (far_x - ccx) * frac, ccy + (far_y - ccy) * frac


class FaceSetupGuide(http.Controller):

    # ---- public kiosk link helpers ----------------------------------
    def _kiosk_token_valid(self, token):
        """True if `token` matches the stored kiosk token AND the kiosk link is enabled —
        constant-time compare so a wrong guess can't be timed to narrow down the real token."""
        if not token:
            return False
        icp = request.env["ir.config_parameter"].sudo()
        if icp.get_str("face_attendance.kiosk_enabled", "0") not in ("1", "true", "True"):
            return False
        real_token = icp.get_str("face_attendance.kiosk_token", "")
        return bool(real_token) and hmac.compare_digest(token, real_token)

    def _viewer_ok(self, kw):
        """A logged-in (non-public) Odoo user is always allowed; otherwise the request must
        carry a valid ?kiosk=<token> matching the enabled kiosk link. Used to let the Camera
        Wall's own polled JSON endpoints (metrics, recent events) work for a kiosk viewer
        without opening them to literally anyone."""
        if not request.env.user._is_public():
            return True
        return self._kiosk_token_valid(kw.get("kiosk"))

    @http.route("/face_attendance/setup", type="http", auth="user", website=False)
    def setup_guide(self, **kw):
        params = request.env["ir.config_parameter"].sudo()
        github_url = params.get_str("face_attendance.github_url", DEFAULT_GITHUB_URL)
        odoo_base = params.get_str("web.base.url", "")
        server = request.env["face.server"].sudo().search([], limit=1)
        return request.render("dotbd_face_attendance.setup_guide_page", {
            "github_url": github_url,
            "odoo_base": odoo_base,
            "server": server,
        })

    @http.route("/face_attendance/dashboard", type="http", auth="user", website=False)
    def dashboard(self, **kw):
        def _action_id(xmlid):
            action = request.env.ref(xmlid, raise_if_not_found=False)
            return action.id if action else None
        return request.render("dotbd_face_attendance.face_dashboard_page", {
            "unknown_action_id": _action_id("dotbd_face_attendance.face_unknown_visitor_action"),
            "zone_session_action_id": _action_id("dotbd_face_attendance.face_zone_session_action"),
            "floor_action_id": _action_id("dotbd_face_attendance.face_floor_action"),
        })

    @http.route("/face_attendance/dashboard/counts", type="http", auth="user", website=False)
    def dashboard_counts(self, **kw):
        """Live counts for the Dashboard landing page — total employees, total known guests/
        contacts/residents, and how many of each are CURRENTLY present (face.presence
        state=inside). Deliberately counts off face.presence/face.identity directly rather
        than face.unknown.visitor rows, so a resolved Unknown Visitor is instantly reflected
        as a real employee/guest instead of double-counting — "auto-correcting" for free
        because the underlying data it reads is itself already kept correct."""
        Identity = request.env["face.identity"].sudo()
        Presence = request.env["face.presence"].sudo()
        total_employees = Identity.search_count([("active", "=", True), ("kind", "=", "employee")])
        total_visitors = Identity.search_count([("active", "=", True), ("kind", "!=", "employee")])
        inside_ids = Presence.search([("state", "=", "inside")]).identity_id.ids
        present_employees = Identity.search_count(
            [("id", "in", inside_ids), ("kind", "=", "employee")]) if inside_ids else 0
        present_visitors = Identity.search_count(
            [("id", "in", inside_ids), ("kind", "!=", "employee")]) if inside_ids else 0
        unresolved_unknown = request.env["face.unknown.visitor"].sudo().search_count(
            [("state", "=", "new")])
        active_zone_sessions = request.env["face.zone.session"].sudo().search_count(
            [("closed", "=", False)])
        today_checkins = request.env["face.attendance.event"].sudo().search_count([
            ("action", "=", "check_in"),
            ("ts", ">=", fields.Datetime.to_string(
                fields.Datetime.now().replace(hour=0, minute=0, second=0, microsecond=0))),
        ])
        return _json_response({
            "ok": True,
            "total_employees": total_employees, "total_visitors": total_visitors,
            "present_employees": present_employees, "present_visitors": present_visitors,
            "unresolved_unknown": unresolved_unknown,
            "active_zone_sessions": active_zone_sessions,
            "today_checkins": today_checkins,
        })

    @http.route("/face_attendance/wall", type="http", auth="user", website=False)
    def camera_wall(self, **kw):
        cams = request.env["face.camera"].search([("enabled", "=", True)])
        return request.render("dotbd_face_attendance.camera_wall_page",
                               {"cameras": cams, "kiosk_token": None})

    @http.route("/face_attendance/kiosk/<string:token>", type="http", auth="public",
                website=False)
    def camera_kiosk(self, token, **kw):
        """Public, read-only Camera Wall — no Odoo login, gated by a secret token instead
        (Settings → Public Kiosk Link, off by default). Same page as /wall, just with the
        write/control buttons (Reconnect, Record, Quality) hidden — a kiosk viewer only
        watches, matching what a shared/public link should be able to do."""
        if not self._kiosk_token_valid(token):
            return request.not_found()
        cams = request.env["face.camera"].sudo().search([("enabled", "=", True)])
        return request.render("dotbd_face_attendance.camera_wall_page",
                               {"cameras": cams, "kiosk_token": token})

    def _proxy_stream(self, upstream_url, kw, extra_params=("boxes", "q")):
        params = {k: v for k, v in kw.items() if k in extra_params}
        try:
            upstream = requests.get(upstream_url, params=params, stream=True, timeout=15)
        except requests.RequestException:
            return request.not_found()
        if upstream.status_code != 200:
            upstream.close()
            return request.not_found()
        return request.make_response(
            upstream.iter_content(chunk_size=8192),
            headers=[("Content-Type",
                      upstream.headers.get("Content-Type", "multipart/x-mixed-replace"))],
        )

    @http.route("/face_attendance/camera/<int:cam_id>/stream", type="http", auth="public",
                website=False)
    def camera_stream(self, cam_id, **kw):
        """Video relay: re-streams the camera server's MJPEG feed through Odoo, for BOTH the
        logged-in Camera Wall and the public kiosk link — so remote/tunneled (e.g. ngrok)
        access works either way without the camera server itself needing to be reachable from
        outside the LAN. Gated the same as /metrics and /recent_events: a logged-in session, OR
        a valid enabled ?kiosk=<token>.

        Known trade-off: this holds one Odoo HTTP worker for as long as the stream stays open,
        and the Camera Wall opens one stream PER camera tile — so viewing a 6-camera wall ties
        up 6 of your `workers` (odoo.conf) for as long as that tab is open, on top of whatever
        the camera server itself is already pushing to Odoo (recognition/attendance events).
        Raise `workers` if you expect more than one or two people watching the wall at once.
        """
        if not self._viewer_ok(kw):
            return request.not_found()
        cam = request.env["face.camera"].sudo().browse(cam_id)
        if not cam.exists() or not cam.live_url:
            return request.not_found()
        return self._proxy_stream(cam.live_url, kw)

    @http.route("/face_attendance/camera/<int:cam_id>/audio", type="http", auth="public",
                website=False)
    def camera_audio(self, cam_id, **kw):
        """Audio relay for the Listen button — same reasoning/gating as camera_stream above."""
        if not self._viewer_ok(kw):
            return request.not_found()
        cam = request.env["face.camera"].sudo().browse(cam_id)
        if not cam.exists() or not cam.live_url:
            return request.not_found()
        audio_url = cam.live_url.replace("/live/", "/audio/")
        return self._proxy_stream(audio_url, kw, extra_params=())

    @http.route("/face_attendance/metrics", type="http", auth="public", website=False)
    def wall_metrics(self, **kw):
        """Live server resource usage for the camera-wall corner overlay (polled by JS)."""
        if not self._viewer_ok(kw):
            return request.not_found()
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
                # For the Camera Wall's "AI server disconnected" banner: `online` above is
                # only flipped by a 3-minute-stale / 5-minute-cron check (face.server.
                # _cron_mark_stale_offline) — far too slow to show a restart/outage promptly.
                # The JS computes staleness itself from this raw timestamp against the
                # heartbeat interval, for a near-real-time signal instead.
                "last_heartbeat": server.last_heartbeat.isoformat() if server.last_heartbeat else None,
                # Drives the Camera Wall's "still starting up" banner — distinct from a
                # disconnected server (heartbeat present, but recognition can't match anyone
                # yet because the gallery hasn't finished loading). See Phase 7h in TODO.md.
                "gallery_ready": server.gallery_ready,
                "gallery_identities": server.gallery_identities,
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

    @http.route("/face_attendance/recent_events", type="http", auth="public", website=False)
    def recent_events(self, limit="20", **kw):
        """Latest detections across ALL cameras/event types, newest first — feeds the Camera
        Wall's top event strip (thumbnail + who/what + camera + when), polled by JS."""
        if not self._viewer_ok(kw):
            return request.not_found()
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

    @http.route("/face_attendance/camera/<int:cam_id>/reconnect", type="jsonrpc", auth="user")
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

    @http.route("/face_attendance/camera/<int:cam_id>/set_quality", type="jsonrpc", auth="user")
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

    @http.route("/face_attendance/camera/<int:cam_id>/record_start", type="jsonrpc", auth="user")
    def camera_record_start(self, cam_id, **kw):
        """Manual Record button: starts an open-ended recording that stays entirely on the
        server device — no face.recording row is ever created for this (see CLAUDE.md)."""
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return {"ok": False, "error": "camera not found"}
        return cam._record_call("start")

    @http.route("/face_attendance/camera/<int:cam_id>/record_stop", type="jsonrpc", auth="user")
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
        gemini_configured = bool(
            request.env["ir.config_parameter"].sudo().get_str("face_attendance.gemini_api_key", False))
        return request.render("dotbd_face_attendance.camera_live_page", {
            "cam": cam, "gemini_configured": gemini_configured,
        })

    # ---- zone (desk/chair) drawing — Live View canvas tool ---------
    @http.route("/face_attendance/camera/<int:cam_id>/zones", type="http", auth="user", csrf=False)
    def camera_zones_list(self, cam_id, **kw):
        """Existing zones for this camera + the enrolled-identity list for the assignment
        dropdown — fetched by the Live View's zone-drawing JS on load (same fetch-then-render
        pattern as the page's own /face_attendance/metrics polling, just once)."""
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return _json_response({"ok": False, "error": "camera not found"}, 404)
        zones = request.env["face.zone"].search([("camera_id", "=", cam_id)])
        identities = request.env["face.identity"].search([("active", "=", True)], order="name")
        # Reverse lookup: which floor.object (if any) is linked to each zone — see
        # face.floor.object.zone_id — so the Live View form can preselect the right
        # floor/object when reopening an already-linked zone.
        linked_objs = request.env["face.floor.object"].search([("zone_id", "in", zones.ids)])
        link_by_zone = {o.zone_id.id: o for o in linked_objs}
        return _json_response({
            "ok": True,
            "zones": [{
                "id": z.id, "name": z.name, "kind": z.kind,
                "identity_id": z.identity_id.id or None,
                "points": z._get_points(),
                "allowed_ids": z.identity_ids.ids,
                "time_restricted": z.time_restricted,
                "restricted_from": z.restricted_from,
                "restricted_to": z.restricted_to,
                "floor_id": link_by_zone[z.id].floor_id.id if z.id in link_by_zone else None,
                "floor_object_id": link_by_zone[z.id].id if z.id in link_by_zone else None,
            } for z in zones],
            "identities": [{"id": i.id, "name": i.name} for i in identities],
        })

    @http.route("/face_attendance/camera/<int:cam_id>/zone/save", type="jsonrpc", auth="user")
    def camera_zone_save(self, cam_id, zone_id=None, name=None, kind="desk",
                          identity_id=None, points=None, identity_ids=None,
                          time_restricted=False, restricted_from=None, restricted_to=None, **kw):
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return {"ok": False, "error": "camera not found"}
        try:
            pts = [[int(p[0]), int(p[1])] for p in (points or [])]
        except (TypeError, ValueError, IndexError):
            return {"ok": False, "error": "invalid points"}
        if len(pts) < 3:
            return {"ok": False, "error": "a zone needs at least 3 points"}
        try:
            allowed = [int(a) for a in (identity_ids or [])]
        except (TypeError, ValueError):
            return {"ok": False, "error": "invalid identity_ids"}
        vals = {
            "name": (name or "Zone").strip()[:100], "kind": kind or "desk",
            "camera_id": cam.id, "identity_id": identity_id or False,
            "points": json.dumps(pts),
            "identity_ids": [(6, 0, allowed)],
            "time_restricted": bool(time_restricted),
        }
        if restricted_from is not None:
            vals["restricted_from"] = float(restricted_from)
        if restricted_to is not None:
            vals["restricted_to"] = float(restricted_to)
        Zone = request.env["face.zone"]
        if zone_id:
            zone = Zone.browse(int(zone_id))
            if not zone.exists() or zone.camera_id.id != cam.id:
                return {"ok": False, "error": "zone not found"}
            try:
                zone.write(vals)
            except Exception as exc:  # pragma: no cover - surfaced to the JS toast
                return {"ok": False, "error": str(exc)}
        else:
            try:
                zone = Zone.create(vals)
            except Exception as exc:  # pragma: no cover - surfaced to the JS toast
                return {"ok": False, "error": str(exc)}
        self._poke_sync(cam)
        return {"ok": True, "zone_id": zone.id}

    @http.route("/face_attendance/camera/<int:cam_id>/zone/delete", type="jsonrpc", auth="user")
    def camera_zone_delete(self, cam_id, zone_id=None, **kw):
        cam = request.env["face.camera"].browse(cam_id)
        zone = request.env["face.zone"].browse(int(zone_id)) if zone_id else None
        if not cam.exists() or not zone or not zone.exists() or zone.camera_id.id != cam.id:
            return {"ok": False, "error": "zone not found"}
        zone.unlink()
        self._poke_sync(cam)
        return {"ok": True}

    @http.route("/face_attendance/zone/<int:zone_id>/link_floor_object", type="jsonrpc", auth="user")
    def zone_link_floor_object(self, zone_id, floor_object_id=None, **kw):
        """Links (or unlinks, if floor_object_id is falsy) this zone to a floor-map table/
        chair/door icon — the reverse direction of face.floor.object.zone_id, settable from
        either the Floor Map editor (see floor_object_save's zone_id param) or here in Live
        View. A zone links to at most one floor.object at a time."""
        zone = request.env["face.zone"].browse(zone_id)
        if not zone.exists():
            return {"ok": False, "error": "zone not found"}
        request.env["face.floor.object"].search([("zone_id", "=", zone.id)]).write({"zone_id": False})
        if floor_object_id:
            obj = request.env["face.floor.object"].browse(int(floor_object_id))
            if not obj.exists():
                return {"ok": False, "error": "floor object not found"}
            obj.write({"zone_id": zone.id})
        return {"ok": True}

    @http.route("/face_attendance/camera/<int:cam_id>/ai_detect_furniture", type="jsonrpc", auth="user")
    def camera_ai_detect_furniture(self, cam_id, **kw):
        cam = request.env["face.camera"].browse(cam_id)
        if not cam.exists():
            return {"ok": False, "error": "camera not found"}
        result = cam.action_ai_detect_furniture()
        if result.get("ok"):
            self._poke_sync(cam)
        return result

    def _poke_sync(self, cam):
        """Zones aren't part of CameraConfig.signature() (drawing/editing one shouldn't force
        an ffmpeg reconnect — see server/app/config.py), so a plain /api/sync poke is enough
        to make the server re-pull GET /cameras and pick up the new zone list in place,
        instead of waiting for the periodic sync loop (same pattern as action_set_video_quality,
        which DOES need a reconnect since quality IS part of the signature)."""
        server = cam.server_id
        if server.base_url:
            try:
                requests.post(f"{server.base_url.rstrip('/')}/api/sync",
                              headers={"X-Face-Api-Key": server.api_key}, timeout=10)
            except requests.RequestException:
                pass

    # ---- floor map (drag/drop/rotate editor) -----------------------
    @http.route("/face_attendance/floor/<int:floor_id>/edit", type="http", auth="user", website=False)
    def floor_edit(self, floor_id, **kw):
        floor = request.env["face.floor"].browse(floor_id)
        if not floor.exists():
            return request.not_found()
        floors = request.env["face.floor"].search([])
        # NOTE: the QWeb render context key must NOT be "floor" (or "ceil") — Odoo's
        # ir.qweb._prepare_qcontext unconditionally injects floor=math.floor/ceil=math.ceil
        # into EVERY template's globals, silently clobbering a same-named context value
        # (confirmed live: AttributeError 'builtin_function_or_method' has no attribute
        # 'name' when this was called "floor").
        return request.render("dotbd_face_attendance.face_floor_edit_page", {
            "floor_rec": floor, "floors": floors,
        })

    @http.route("/face_attendance/floor/<int:floor_id>/data", type="http", auth="public", csrf=False)
    def floor_data(self, floor_id, **kw):
        """Read of a floor's layout — used by BOTH the (auth=user-only) editor page and the
        read-only floor-map embed on Camera Wall, so this itself stays kiosk-compatible
        (auth=public + _viewer_ok) like floor_presence above; the editor's own page/save/
        delete routes remain auth=user, so a kiosk viewer can see but never edit."""
        if not self._viewer_ok(kw):
            return request.not_found()
        floor = request.env["face.floor"].sudo().browse(floor_id)
        if not floor.exists():
            return _json_response({"ok": False, "error": "floor not found"}, 404)
        cams = request.env["face.camera"].sudo().search([("active", "=", True)], order="name")
        identities = request.env["face.identity"].sudo().search([("active", "=", True)], order="name")
        # Every zone that belongs to a camera actually placed on THIS floor — not just the
        # ones drawn from the floor map itself (floor.to_sync_dict()'s own "zones" list) —
        # so a table/chair icon can be linked to a zone that was only ever drawn from that
        # camera's Live View page (see face.floor.object.zone_id).
        floor_cam_ids = floor.object_ids.filtered(
            lambda o: o.kind == "camera" and o.camera_id).mapped("camera_id").ids
        linkable_zones = request.env["face.zone"].sudo().search(
            [("camera_id", "in", floor_cam_ids)], order="camera_id, name") if floor_cam_ids else []
        return _json_response({
            "ok": True,
            "floor": floor.to_sync_dict(),
            "cameras": [{"id": c.id, "name": c.name} for c in cams],
            "identities": [{"id": i.id, "name": i.name} for i in identities],
            "zone_options": [{
                "id": z.id, "name": z.name, "kind": z.kind,
                "camera_id": z.camera_id.id, "camera_name": z.camera_id.name,
            } for z in linkable_zones],
        })

    @http.route("/face_attendance/floors", type="http", auth="public", csrf=False)
    def floors_list(self, **kw):
        if not self._viewer_ok(kw):
            return request.not_found()
        floors = request.env["face.floor"].sudo().search([], order="sequence, name")
        return _json_response({"ok": True, "floors": [{"id": f.id, "name": f.name} for f in floors]})

    @http.route("/face_attendance/floor/object/save", type="jsonrpc", auth="user")
    def floor_object_save(self, floor_id, object_id=None, kind="table", name=None,
                           camera_id=None, x=None, y=None, width=None, height=None,
                           rotation=0, shape="rect", color=None, coverage_points=None,
                           zone_id=None, **kw):
        floor = request.env["face.floor"].browse(int(floor_id))
        if not floor.exists():
            return {"ok": False, "error": "floor not found"}
        try:
            vals = {
                "floor_id": floor.id, "kind": kind or "table",
                "name": (name or "").strip()[:100],
                "camera_id": (int(camera_id) if kind == "camera" and camera_id else False),
                "position_x": float(x), "position_y": float(y),
                "width": float(width), "height": float(height),
                "rotation": float(rotation or 0), "shape": shape or "rect",
                "color": color or "#6b7280",
                "zone_id": (int(zone_id) if kind != "camera" and zone_id else False),
            }
            if coverage_points is not None:
                # Camera field-of-view cone, in the floor map's own top-down pixel space —
                # same freeform click-to-add-point convention as face.zone.points, just a
                # different coordinate system (see face.floor.object.coverage_points).
                vals["coverage_points"] = json.dumps(
                    [[float(p[0]), float(p[1])] for p in coverage_points])
        except (TypeError, ValueError, IndexError):
            return {"ok": False, "error": "invalid object data"}
        Obj = request.env["face.floor.object"]
        try:
            if object_id:
                obj = Obj.browse(int(object_id))
                if not obj.exists() or obj.floor_id.id != floor.id:
                    return {"ok": False, "error": "object not found"}
                obj.write(vals)
            else:
                obj = Obj.create(vals)
        except Exception as exc:  # pragma: no cover - surfaced to the JS toast
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "object_id": obj.id}

    @http.route("/face_attendance/floor/<int:floor_id>/ai_fix_layout", type="jsonrpc", auth="user")
    def floor_ai_fix_layout(self, floor_id, **kw):
        floor = request.env["face.floor"].browse(int(floor_id))
        if not floor.exists():
            return {"ok": False, "error": "floor not found"}
        return floor.action_ai_fix_layout()

    @http.route("/face_attendance/floor/object/delete", type="jsonrpc", auth="user")
    def floor_object_delete(self, floor_id, object_id=None, **kw):
        floor = request.env["face.floor"].browse(int(floor_id))
        obj = request.env["face.floor.object"].browse(int(object_id)) if object_id else None
        if not floor.exists() or not obj or not obj.exists() or obj.floor_id.id != floor.id:
            return {"ok": False, "error": "object not found"}
        obj.unlink()
        return {"ok": True}

    # ---- zones drawn directly on the floor map (SAME face.zone records the Live View
    # per-camera zone tool manages — see face.zone's floor_id/floor_points fields) ----
    @http.route("/face_attendance/floor/zone/save", type="jsonrpc", auth="user")
    def floor_zone_save(self, floor_id, zone_id=None, name=None, kind="area", camera_id=None,
                         identity_id=None, identity_ids=None, time_restricted=False,
                         restricted_from=None, restricted_to=None, floor_points=None, **kw):
        floor = request.env["face.floor"].browse(int(floor_id))
        if not floor.exists():
            return {"ok": False, "error": "floor not found"}
        try:
            fpts = [[float(p[0]), float(p[1])] for p in (floor_points or [])]
        except (TypeError, ValueError, IndexError):
            return {"ok": False, "error": "invalid floor_points"}
        if len(fpts) < 3:
            return {"ok": False, "error": "a zone needs at least 3 points"}
        if not camera_id:
            return {"ok": False, "error": "pick a camera for this zone"}
        cam = request.env["face.camera"].browse(int(camera_id))
        if not cam.exists():
            return {"ok": False, "error": "camera not found"}
        try:
            allowed = [int(a) for a in (identity_ids or [])]
        except (TypeError, ValueError):
            return {"ok": False, "error": "invalid identity_ids"}
        vals = {
            "name": (name or "Zone").strip()[:100], "kind": kind or "area",
            "camera_id": cam.id, "identity_id": identity_id or False,
            "identity_ids": [(6, 0, allowed)],
            "time_restricted": bool(time_restricted),
            "floor_id": floor.id,
            "floor_points": json.dumps(fpts),
        }
        if restricted_from is not None:
            vals["restricted_from"] = float(restricted_from)
        if restricted_to is not None:
            vals["restricted_to"] = float(restricted_to)
        Zone = request.env["face.zone"]
        try:
            if zone_id:
                zone = Zone.browse(int(zone_id))
                if not zone.exists() or zone.floor_id.id != floor.id:
                    return {"ok": False, "error": "zone not found"}
                zone.write(vals)
            else:
                # A zone also needs a camera-frame `points` polygon (what actually drives
                # detection) — seed a small placeholder rectangle here; the user fine-tunes
                # the real boundary from that camera's own Live View page afterward (see
                # face.zone's floor_id/floor_points docstring for why these are separate).
                vals["points"] = json.dumps([[40, 40], [200, 40], [200, 200], [40, 200]])
                zone = Zone.create(vals)
        except Exception as exc:  # pragma: no cover - surfaced to the JS toast
            return {"ok": False, "error": str(exc)}
        self._poke_sync(cam)
        return {"ok": True, "zone_id": zone.id}

    @http.route("/face_attendance/floor/zone/delete", type="jsonrpc", auth="user")
    def floor_zone_delete(self, floor_id, zone_id=None, **kw):
        floor = request.env["face.floor"].browse(int(floor_id))
        zone = request.env["face.zone"].browse(int(zone_id)) if zone_id else None
        if not floor.exists() or not zone or not zone.exists() or zone.floor_id.id != floor.id:
            return {"ok": False, "error": "zone not found"}
        cam = zone.camera_id
        zone.unlink()
        self._poke_sync(cam)
        return {"ok": True}

    @http.route("/face_attendance/floor/zone/ai_enhance", type="jsonrpc", auth="user")
    def floor_zone_ai_enhance(self, floor_id, points=None, **kw):
        floor = request.env["face.floor"].browse(int(floor_id))
        if not floor.exists():
            return {"ok": False, "error": "floor not found"}
        try:
            pts = [[float(p[0]), float(p[1])] for p in (points or [])]
        except (TypeError, ValueError, IndexError):
            return {"ok": False, "error": "invalid points"}
        if len(pts) < 3:
            return {"ok": False, "error": "a zone needs at least 3 points"}
        return request.env["face.zone"].action_ai_enhance_floor_shape(floor.id, pts)

    @http.route("/face_attendance/floor/<int:floor_id>/presence", type="http", auth="public", csrf=False)
    def floor_presence(self, floor_id, **kw):
        """Live "dots" for the read-only floor map embed on Camera Wall. When an identity has
        an OPEN face.zone.session and that zone is linked to a floor.object (see face.floor.
        object.zone_id), the dot is placed at THAT object's exact position — desk/chair-level
        accuracy instead of just "somewhere on this camera". Otherwise falls back to an
        estimated point along the camera's own drawn coverage cone using distance_ratio (see
        _distance_point above — still not true spatial triangulation, a single 2D camera
        can't give real position without per-camera calibration, but a real improvement over
        always landing exactly on the camera icon), using face.presence (already populated by
        the recognition pipeline; see face_identity._touch_presence_session). Also surfaces
        recently-seen unrecognized visitors
        (face.unknown.visitor, last_seen within the last 30s — same recency convention as
        alarms_recent below) as unlabeled "guest" dots at their camera's icon. auth=public +
        _viewer_ok() (not auth=user) so this also works for a kiosk viewer, same as the
        Wall's other polled endpoints (metrics, recent_events) — kiosk support was built to
        apply everywhere on this page, not just the video streams."""
        if not self._viewer_ok(kw):
            return request.not_found()
        floor = request.env["face.floor"].sudo().browse(floor_id)
        if not floor.exists():
            return _json_response({"ok": False, "error": "floor not found"}, 404)
        cam_objects = {
            o.camera_id.id: o for o in floor.object_ids
            if o.kind == "camera" and o.camera_id and o.active
        }
        if not cam_objects:
            return _json_response({"ok": True, "dots": []})
        zone_objects = {o.zone_id.id: o for o in floor.object_ids if o.zone_id and o.active}

        presence = request.env["face.presence"].sudo().search([
            ("state", "=", "inside"), ("last_camera_id", "in", list(cam_objects.keys())),
        ])
        open_sessions = request.env["face.zone.session"].sudo().search([
            ("identity_id", "in", presence.mapped("identity_id").ids), ("closed", "=", False),
        ])
        zone_by_identity = {s.identity_id.id: s.zone_id.id for s in open_sessions if s.zone_id}

        dots = []
        for p in presence:
            cam_obj = cam_objects.get(p.last_camera_id.id)
            if not cam_obj:
                continue
            precise_obj = zone_objects.get(zone_by_identity.get(p.identity_id.id))
            if precise_obj:
                x = precise_obj.position_x + precise_obj.width / 2
                y = precise_obj.position_y + precise_obj.height / 2
            else:
                x, y = _distance_point(cam_obj, p.last_distance_ratio or None)
            dots.append({
                "identity_id": p.identity_id.id, "name": p.identity_id.name,
                "kind": p.identity_id.kind, "x": x, "y": y,
                "camera_id": cam_obj.camera_id.id, "camera_name": cam_obj.camera_id.name,
                "last_seen": p.last_seen and p.last_seen.isoformat(),
                "precise": bool(precise_obj),
            })

        since = fields.Datetime.now() - timedelta(seconds=30)
        unknowns = request.env["face.unknown.visitor"].sudo().search([
            ("last_seen", ">=", since), ("camera_id", "in", list(cam_objects.keys())),
        ])
        for u in unknowns:
            cam_obj = cam_objects.get(u.camera_id.id)
            if not cam_obj:
                continue
            # Same distance-along-the-coverage-cone estimate known identities get (see
            # above) — a guest isn't linked to any specific floor.object/zone (there's no
            # identity to link), so this is always the distance-estimated fallback, never
            # the exact-desk "precise" placement.
            gx, gy = _distance_point(cam_obj, u.distance_ratio or None)
            dots.append({
                "identity_id": None, "name": "Guest #%s" % u.id, "kind": "guest",
                "x": gx, "y": gy,
                "camera_id": cam_obj.camera_id.id, "camera_name": cam_obj.camera_id.name,
                "last_seen": u.last_seen.isoformat() if u.last_seen else None,
                "precise": False,
            })
        return _json_response({"ok": True, "dots": dots})

    # ---- Alarms (unauthorized access) — banner+sound on Camera Wall/Dashboard ------
    # auth=public + _viewer_ok, same reasoning as floor_presence: an alarm is meant to be
    # visible to whoever is watching (including a kiosk display, e.g. at a security desk),
    # unlike the targeted identity_search lookup below which stays logged-in-only.
    @http.route("/face_attendance/alarms/recent", type="http", auth="public", csrf=False)
    def alarms_recent(self, since_seconds="30", **kw):
        if not self._viewer_ok(kw):
            return request.not_found()
        try:
            since = fields.Datetime.now() - timedelta(seconds=int(since_seconds))
        except (TypeError, ValueError):
            return _json_response({"ok": False, "error": "invalid since_seconds"}, 400)
        events = request.env["face.unauthorized.access"].sudo().search(
            [("ts", ">=", since)], order="ts desc", limit=20)
        sound_enabled = request.env["ir.config_parameter"].sudo().get_str(
            "face_attendance.alarm_sound_enabled", "0") in ("1", "true", "True")
        return _json_response({"ok": True, "sound_enabled": sound_enabled, "alarms": [{
            "id": e.id, "identity_id": e.identity_id.id or None,
            "name": e.identity_id.name or "Unrecognized person",
            "zone_id": e.zone_id.id or None, "zone_name": e.zone_id.name or "",
            "camera_id": e.camera_id.id or None, "camera_name": e.camera_id.name or "",
            "reason": e.reason, "ts": e.ts.isoformat() if e.ts else None,
        } for e in events]})

    # ---- Floor map movement history (custom date/identity playback) ------
    # Logged-in only — same privacy tier as identity_search (a targeted "where was THIS
    # specific person, on THIS specific day" lookup), not exposed to kiosk viewers.
    @http.route("/face_attendance/identities", type="http", auth="user", csrf=False)
    def identities_list(self, **kw):
        """Roster for the movement-history identity picker — logged-in only, same reasoning
        as identity_search (a full name roster is more than a kiosk video wall should show)."""
        idents = request.env["face.identity"].search([("active", "=", True)], order="name")
        return _json_response({"ok": True, "identities": [{"id": i.id, "name": i.name} for i in idents]})

    @http.route("/face_attendance/floor/<int:floor_id>/history", type="http", auth="user", csrf=False)
    def floor_history(self, floor_id, identity_id=None, date=None, **kw):
        floor = request.env["face.floor"].browse(floor_id)
        if not floor.exists() or not identity_id or not date:
            return _json_response({"ok": False, "error": "floor/identity/date required"}, 400)
        try:
            day_start = fields.Datetime.to_datetime(date + " 00:00:00")
        except (TypeError, ValueError):
            return _json_response({"ok": False, "error": "invalid date"}, 400)
        day_end = day_start + timedelta(days=1)
        cam_objects = {
            o.camera_id.id: o for o in floor.object_ids
            if o.kind == "camera" and o.camera_id and o.active
        }
        zone_objects = {o.zone_id.id: o for o in floor.object_ids if o.zone_id and o.active}
        sessions = request.env["face.zone.session"].search([
            ("identity_id", "=", int(identity_id)),
            ("start_ts", ">=", day_start), ("start_ts", "<", day_end),
        ], order="start_ts asc")
        points = []
        for s in sessions:
            cam_obj = cam_objects.get(s.camera_id.id)
            if not cam_obj:
                continue
            precise_obj = zone_objects.get(s.zone_id.id)
            if precise_obj:
                x = precise_obj.position_x + precise_obj.width / 2
                y = precise_obj.position_y + precise_obj.height / 2
            else:
                x, y = _distance_point(cam_obj, s.last_distance_ratio or None)
            points.append({
                "x": x, "y": y,
                "camera_id": cam_obj.camera_id.id, "camera_name": cam_obj.camera_id.name,
                "zone_id": s.zone_id.id or None, "zone_name": s.zone_id.name or "",
                "start_ts": s.start_ts.isoformat() if s.start_ts else None,
                "end_ts": s.end_ts.isoformat() if s.end_ts else None,
                "activity": s.current_activity,
                "precise": bool(precise_obj),
            })
        return _json_response({"ok": True, "points": points})

    # ---- Daily Summary (Camera Wall) — per-employee work/idle/phone/gossip/talking/
    # outside time breakdown for one day, plus guest/employee-detected counts. Kiosk-
    # compatible like floor_presence/wall_metrics above (auth=public + _viewer_ok) since
    # it's meant to live on the same Camera Wall page. Defaults to today when no date is
    # given; "today" keeps growing live as new segments/sessions land (each poll recomputes
    # fresh from the underlying records — there's no separate rollup to go stale).
    @http.route("/face_attendance/daily_summary", type="http", auth="public", csrf=False)
    def daily_summary(self, date=None, **kw):
        if not self._viewer_ok(kw):
            return request.not_found()
        try:
            day_start = fields.Datetime.to_datetime((date or "") + " 00:00:00")
        except (TypeError, ValueError):
            day_start = fields.Datetime.to_datetime(
                fields.Date.context_today(request.env.user).isoformat() + " 00:00:00")
        day_end = day_start + timedelta(days=1)
        data = request.env["face.zone.activity.segment"].sudo()._daily_summary(day_start, day_end)
        data["ok"] = True
        data["date"] = day_start.date().isoformat()
        return _json_response(data)

    # ---- Camera Wall search (employee/guest by name or mobile) ------
    # Deliberately auth="user" (logged-in only), NOT extended to kiosk like floor_presence
    # above — a targeted "find this named person, show their current camera" lookup is a
    # materially different privacy posture than passively watching a video wall or an
    # anonymous-ish floor dot; closer to this module's manager-only-tier features.
    @http.route("/face_attendance/search", type="http", auth="user", csrf=False)
    def identity_search(self, q="", **kw):
        q = (q or "").strip()
        if not q or len(q) < 2:
            return _json_response({"ok": True, "results": []})
        identities = request.env["face.identity"].search([
            "|", ("name", "ilike", q), ("mobile", "ilike", q),
        ], limit=20)
        out = []
        for ident in identities:
            presence = request.env["face.presence"].search(
                [("identity_id", "=", ident.id)], limit=1)
            out.append({
                "identity_id": ident.id, "name": ident.name, "kind": ident.kind,
                "mobile": ident.mobile or "",
                "state": presence.state if presence else "outside",
                "last_camera": presence.last_camera_id.name if presence and presence.last_camera_id else None,
                "last_seen": presence.last_seen.isoformat() if presence and presence.last_seen else None,
            })
        return _json_response({"ok": True, "results": out})
