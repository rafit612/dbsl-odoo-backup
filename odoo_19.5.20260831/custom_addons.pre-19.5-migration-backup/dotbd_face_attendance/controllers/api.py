# -*- coding: utf-8 -*-
"""REST API the server app talks to. Token auth via the X-Face-Api-Key header.

All routes are auth='public' and validate the API key against a face.server record, then
operate with sudo(). Bodies and responses are JSON. Events carry an event_uid so offline
replays are idempotent (duplicates are skipped, not double-posted).
"""
import base64
import binascii
import hashlib
import hmac
import json
import logging
import re

import requests

from odoo import fields, http
from odoo.http import request

_logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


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


def _safe_filename(value):
    """Link mode: the server sends a filename (not bytes). Only accept a bare filename — this
    is later interpolated into an href, so reject anything that isn't a plain name."""
    if not value or not isinstance(value, str) or len(value) > 200:
        return False
    return value if _SAFE_FILENAME_RE.match(value) and ".." not in value else False


def _fetch_media_b64(server, kind, filename):
    """Link mode: the server never sent bytes, just a filename — fetch it (small face crop)
    via the same signed URL scheme Odoo hands out to browsers, using `server`'s own api_key
    since we're already authenticated as it. Used where the image needs to be embedded
    immediately (auto-learn), not just linked from chatter."""
    filename = _safe_filename(filename)
    if not filename or not server.base_url or not server.api_key:
        return False
    token = hmac.new(server.api_key.encode(), filename.encode(), hashlib.sha256).hexdigest()[:24]
    url = f"{server.base_url.rstrip('/')}/media/{kind}/{filename}?t={token}"
    try:
        resp = requests.get(url, timeout=15)
    except requests.RequestException as exc:
        _logger.warning("fetch media (%s) failed: %s", url, exc)
        return False
    if resp.status_code != 200 or not resp.content:
        return False
    return base64.b64encode(resp.content).decode()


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
        # This fires every heartbeat_interval (default 30s) and writes pure monitoring
        # fields (online/ping/metrics) on mail.thread-inherited models — tracking_disable
        # skips MailThread's tracking-value diff + activity/message overhead on write(),
        # which was inflating odoo_ping_ms with work nobody reads (no chatter entry is
        # wanted for "camera went online" every 30s anyway).
        server = server.with_context(tracking_disable=True)
        server._mark_online_from_heartbeat(payload)
        # reflect per-camera online status
        now = fields.Datetime.now()
        for cam in payload.get("cameras", []):
            rec = self._camera(server, cam.get("id"))
            if rec:
                online = bool(cam.get("online"))
                rec.with_context(tracking_disable=True).sudo().write({
                    "online": online,
                    "last_seen": now if online else rec.last_seen,
                    "active_quality": cam.get("quality") or rec.active_quality,
                    "ping_ms": cam.get("ping_ms") or 0.0,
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
                "distance_ratio": item.get("distance_ratio"),
                "snapshot": _b64_image(item.get("snapshot")),
                "snapshot_full": _b64_image(item.get("snapshot_full")),
                "snapshot_filename": _safe_filename(item.get("snapshot_filename")),
                "snapshot_full_filename": _safe_filename(item.get("snapshot_full_filename")),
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
                snapshot_filename=_safe_filename(item.get("snapshot_filename")),
                snapshot_full_filename=_safe_filename(item.get("snapshot_full_filename")),
            )
            results.append({"event_uid": uid, "status": "ok"})
        return _json({"ok": True, "results": results})

    # ---- background auto-learn (high-confidence match -> new training photo) ------
    @http.route("/face_attendance/api/event/auto_learn", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_auto_learn(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Photo = request.env["face.identity.photo"].sudo()
        Identity = request.env["face.identity"].sudo()
        created = 0
        touched_identities = Identity.browse()
        for item in self._body().get("events", []):
            uid = item.get("event_uid")
            if uid and Photo.search_count([("event_uid", "=", uid)]):
                continue  # idempotent
            identity = Identity.browse(item.get("identity_id"))
            if not identity.exists():
                continue
            image_b64 = _b64_image(item.get("snapshot")) or _fetch_media_b64(
                server, "snapshot", item.get("snapshot_filename"))
            if not image_b64:
                continue
            Photo.create({
                "identity_id": identity.id,
                "image": image_b64,
                "source": "auto_learned",
                "match_score": item.get("score", 0.0),
                "event_uid": uid,
            })
            identity.embedding_version += 1
            touched_identities |= identity
            created += 1
        touched_identities._prune_auto_learned_photos()
        return _json({"ok": True, "created": created})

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
                "snapshot_filename": _safe_filename(item.get("snapshot_filename")),
                "snapshot_full_filename": _safe_filename(item.get("snapshot_full_filename")),
                "track_summary": item.get("track_summary"),
                "track_id": item.get("track_id"),
                "event_uid": uid,
                "distance_ratio": item.get("distance_ratio"),
            })
            created += 1
        return _json({"ok": True, "created": created})

    # ---- unknown-visitor de-duplication (periodic ~5 min server-side sweep) ---------
    # Never creates/deletes records — only folds duplicate sightings of the SAME physical
    # stranger into the earliest one (see face.unknown.visitor._mark_merged_into and
    # server/app/recognition/unknown_dedup.py for why this can only run server-side: Odoo
    # never receives a face embedding, only the JPEG crop).
    @http.route("/face_attendance/api/event/unknown_merge", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_unknown_merge(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Unknown = request.env["face.unknown.visitor"].sudo()
        merged = 0
        for item in self._body().get("events", []):
            primary = Unknown.search([("event_uid", "=", item.get("primary_event_uid"))], limit=1)
            dup_uids = item.get("duplicate_event_uids") or []
            if not primary or not dup_uids:
                continue
            dups = Unknown.search([
                ("event_uid", "in", dup_uids), ("id", "!=", primary.id),
                ("state", "!=", "merged"),
            ])
            if dups:
                dups._mark_merged_into(primary)
                merged += len(dups)
        return _json({"ok": True, "merged": merged})

    # ---- unknown-visitor re-check against the current gallery -----------------------
    # Same periodic sweep as above, other half: a sighting logged as unknown minutes ago may
    # now match someone who has since been enrolled or auto-learned — this resolves it the
    # same way clicking "Resolve" manually would, just attributed as automatic.
    @http.route("/face_attendance/api/event/unknown_regallery", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_unknown_regallery(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Unknown = request.env["face.unknown.visitor"].sudo()
        Identity = request.env["face.identity"].sudo()
        resolved = 0
        for item in self._body().get("events", []):
            rec = Unknown.search([("event_uid", "=", item.get("event_uid"))], limit=1)
            identity = Identity.browse(item.get("identity_id"))
            if rec and rec.state not in ("resolved", "merged") and identity.exists():
                rec._auto_resolve(identity, item.get("score"))
                resolved += 1
        return _json({"ok": True, "resolved": resolved})

    # ---- number plates ----------------------------------------------
    @http.route("/face_attendance/api/event/plate", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_plate(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Plate = request.env["face.plate.event"].sudo()
        created = 0
        for item in self._body().get("events", []):
            uid = item.get("event_uid")
            if uid and Plate.search_count([("event_uid", "=", uid)]):
                continue  # idempotent
            Plate.create({
                "plate_number": (item.get("plate_number") or "").strip().upper()[:20],
                "camera_id": self._camera(server, item.get("camera")).id or False,
                "ts": item.get("ts"),
                "snapshot": _b64_image(item.get("snapshot")),
                "snapshot_full": _b64_image(item.get("snapshot_full")),
                "snapshot_filename": _safe_filename(item.get("snapshot_filename")),
                "snapshot_full_filename": _safe_filename(item.get("snapshot_full_filename")),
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
                "video_filename": _safe_filename(item.get("filename")) or "clip.mp4",
                "event_uid": uid,
            })
            created += 1
        return _json({"ok": True, "created": created})

    # ---- interaction ("gossip") sightings --------------------------
    # Unlike the other event/* routes, this is a heartbeat "touch" (open/extend/close a
    # session), not a create-once log — see face.interaction.session._touch. Only ever sent
    # by the server when face_attendance.interaction_tracking_enabled is on (see settings()).
    @http.route("/face_attendance/api/event/interaction", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_interaction(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Session = request.env["face.interaction.session"].sudo()
        touched = 0
        for item in self._body().get("events", []):
            camera_id = self._camera(server, item.get("camera")).id or False
            Session._touch(item.get("identity_ids") or [], camera_id, item.get("ts"))
            touched += 1
        return _json({"ok": True, "touched": touched})

    # ---- interaction ("gossip") sightings — ANONYMOUS fallback -----
    # Same touch pattern as above, but for when the camera angle can't identify faces (shot
    # from behind, steep overhead) — clustered by PERSON boxes instead. See
    # face.interaction.session._touch_anonymous and server/app/recognition/interaction.py.
    @http.route("/face_attendance/api/event/interaction_anon", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_interaction_anon(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Session = request.env["face.interaction.session"].sudo()
        touched = 0
        for item in self._body().get("events", []):
            camera_id = self._camera(server, item.get("camera")).id or False
            Session._touch_anonymous(
                camera_id, item.get("cluster_key"), item.get("count"), item.get("ts"))
            touched += 1
        return _json({"ok": True, "touched": touched})

    # ---- zone (desk/chair) work-time heartbeat sightings -----------
    # Same heartbeat "touch" pattern as event/interaction — see face.zone.session._touch. Only
    # ever sent by the server when face_attendance.zone_tracking_enabled is on (see settings()).
    # A snapshot is only attached for a non-"working" touch (server-side cost-saving — see
    # RecognitionPipeline's zone_due handling).
    @http.route("/face_attendance/api/event/zone", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_zone(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Session = request.env["face.zone.session"].sudo()
        touched = 0
        for item in self._body().get("events", []):
            camera_id = self._camera(server, item.get("camera")).id or False
            media = {
                "snapshot": _b64_image(item.get("snapshot")),
                "snapshot_full": _b64_image(item.get("snapshot_full")),
                "snapshot_filename": _safe_filename(item.get("snapshot_filename")),
                "snapshot_full_filename": _safe_filename(item.get("snapshot_full_filename")),
            }
            media = {k: v for k, v in media.items() if v} or None
            Session._touch(
                item.get("identity_id"), item.get("zone_id"), camera_id,
                item.get("ts"), item.get("activity"), media, item.get("distance_ratio"),
            )
            touched += 1
        return _json({"ok": True, "touched": touched})

    # ---- restricted-zone violations ---------------------------------
    # Unlike event/zone above, this is a create-once log (each violation is its own standalone
    # record, already deduplicated server-side by ZoneTracker's cooldown) — same idempotent-
    # by-event_uid shape as event/unknown.
    @http.route("/face_attendance/api/event/unauthorized", type="http", auth="public",
                methods=["POST"], csrf=False)
    def event_unauthorized(self, **kw):
        server = self._authed_server()
        if not server:
            return _json({"error": "unauthorized"}, 401)
        Access = request.env["face.unauthorized.access"].sudo()
        created = 0
        for item in self._body().get("events", []):
            uid = item.get("event_uid")
            if uid and Access.search_count([("event_uid", "=", uid)]):
                continue  # idempotent
            Access.create({
                "identity_id": item.get("identity_id"),
                "zone_id": item.get("zone_id"),
                "camera_id": self._camera(server, item.get("camera")).id or False,
                "reason": item.get("reason", "unknown_face"),
                "ts": item.get("ts"),
                "snapshot": _b64_image(item.get("snapshot")),
                "snapshot_full": _b64_image(item.get("snapshot_full")),
                "snapshot_filename": _safe_filename(item.get("snapshot_filename")),
                "snapshot_full_filename": _safe_filename(item.get("snapshot_full_filename")),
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
            "media": {
                # upload_enabled=False (default) = link mode: files stay on the camera server,
                # Odoo just gets a signed download URL. Best for Odoo.sh / low-power on-prem.
                "upload_enabled": _b("face_attendance.media_upload_enabled", "0"),
            },
            "performance": {
                # preset applies live (target_fps, detect_every). gpu_vendor/cpu_threads are
                # baked into the loaded ONNX session, so changing either makes the server
                # restart itself to apply it — see server/app/autotune.py + supervisor.py.
                "preset": p.get_param("face_attendance.perf_preset", "balanced"),
                "gpu_vendor": p.get_param("face_attendance.gpu_vendor", "auto"),
                "cpu_threads": p.get_param("face_attendance.cpu_threads", "auto"),
            },
            "auto_learn": {
                # background learning from HIGH-confidence matches (see pipeline._maybe_
                # auto_learn) — separate from, and in addition to, learning via manually
                # resolving an Unknown Visitor, which is always on.
                "enabled": _b("face_attendance.auto_learn_enabled"),
            },
            "interaction_tracking": {
                # off by default: "0" is explicit here (not _b's own "1" default) — see
                # face.interaction.session for what this turns on.
                "enabled": _b("face_attendance.interaction_tracking_enabled", "0"),
            },
            "zone_tracking": {
                # off by default — see face.zone / face.zone.session / face.not_working.event
                # for what this turns on. idle_threshold_s only affects Odoo-side gating of
                # face.not_working.event creation, but is exposed here too so the server's live
                # overlay label / RecognitionConfig stay in sync with the same configured value.
                "enabled": _b("face_attendance.zone_tracking_enabled", "0"),
                "idle_threshold_s": float(p.get_param("face_attendance.zone_idle_threshold_s", "60") or 60),
            },
            "attendance": {
                # How long an identity can go unseen on EVERY camera before presence_timeout
                # auto-checks them out (RecognitionConfig.exit_timeout_s / decision.py's
                # PresenceStateMachine). Was a hardcoded 600s (10 min) — too short for a
                # multi-camera office with real hallway/blind-spot gaps between cameras;
                # exposed here so it's tunable without editing server config.yaml directly.
                "exit_timeout_s": float(p.get_param("face_attendance.exit_timeout_minutes", "30") or 30) * 60,
            },
            "unauthorized_access": {
                # Enforces Restricted-zone allow-lists/time windows — rides the same zone-
                # detection pass as zone_tracking above (needs it enabled too).
                "enabled": _b("face_attendance.unauthorized_access_enabled", "0"),
            },
            "enhanced_reanalysis": {
                # Retry a borderline-score unknown face with a CLAHE-enhanced crop before
                # giving up — see server/app/recognition/enhance.py.
                "enabled": _b("face_attendance.enhanced_reanalysis_enabled", "0"),
                "margin": 0.1,
            },
            "appearance_bridge": {
                # Clothing/height hint to smooth live-label flicker on a face that briefly
                # fails to match — see server/app/recognition/appearance.py. Never used for
                # attendance/zone/access decisions, only the on-screen label text.
                "enabled": _b("face_attendance.appearance_bridge_enabled", "0"),
                "ttl_hours": float(p.get_param("face_attendance.appearance_bridge_ttl_hours", "18.0") or 18.0),
            },
            "person_reid": {
                # Whole-body re-identification (real neural-network embeddings) — heavier,
                # opt-in, cross-camera companion to appearance_bridge above. See
                # server/app/recognition/reid.py. Never used for attendance/zone/access
                # decisions, only a soft "(unconfirmed)" overlay label.
                "enabled": _b("face_attendance.person_reid_enabled", "0"),
                "quality": p.get_param("face_attendance.person_reid_quality", "fast"),
            },
            "unknown_dedup": {
                # ON by default ("1") — unlike every other toggle above, this only ever makes
                # an existing count MORE accurate (fewer duplicate unknown-visitor rows for the
                # same repeat stranger), never adds new tracking — see
                # server/app/recognition/unknown_dedup.py.
                "enabled": _b("face_attendance.unknown_dedup_enabled", "1"),
                "interval_s": float(p.get_param(
                    "face_attendance.unknown_dedup_interval_minutes", "5") or 5) * 60,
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
            images = ident._all_reference_images()
            if not images:
                continue
            out.append({
                "identity_id": ident.id,
                "name": ident.name,
                "kind": ident.kind,
                "embedding_version": ident.embedding_version,
                # multiple reference photos per identity (primary + learned from resolved
                # Unknown Visitors) — the server embeds all of them and matches against the
                # closest one, instead of being pinned to a single posed photo.
                "images_b64": [img.decode() if isinstance(img, bytes) else img for img in images],
            })
        return _json({"ok": True, "identities": out})
