"""Per-camera recognition pipeline: motion -> detect (face+person) -> match -> decide ->
enqueue -> annotate.

v1 deliberately has no multi-frame tracker: the PresenceStateMachine + cooldown already
prevent duplicate check-ins, so correctness holds. A Norfair/ByteTrack tracker can be added
later purely as a CPU optimization (recognize once per track instead of per frame).

Motion is used to throttle expensive work when the scene is static, but detection still runs
on every `detect_every`'th frame regardless of motion so a person standing still keeps
showing a box on the annotated preview.
"""
from __future__ import annotations

import logging
import time
import uuid

from .. import media_store
from .annotate import annotate_frame, encode_jpeg
from .backend import RecognitionBackend
from .decision import Action, PresenceStateMachine, Sighting, build_decider
from .gallery import Gallery
from .motion import MotionGate
from .objects import PersonDetector

log = logging.getLogger("recognition.pipeline")

_VEHICLE_CLASSES = {"car", "truck", "bus", "motorcycle"}


class RecognitionPipeline:
    def __init__(self, cam, backend: RecognitionBackend, gallery: Gallery,
                 psm: PresenceStateMachine, queue, *,
                 person_detector: PersonDetector | None = None,
                 plate_reader=None,
                 recorder=None, media_cfg=None, recognition_cfg=None,
                 detect_every: int = 3, unknown_cooldown_s: float = 30.0,
                 exit_timeout_s: float = 600.0, motion_gated: bool = True,
                 idle_detect_every_s: float = 5.0, recog_max_width: int = 960,
                 plate_cooldown_s: float = 20.0):
        self.cam = cam
        self.backend = backend
        self.gallery = gallery
        self.queue = queue
        self.person_detector = person_detector
        self.plate_reader = plate_reader
        self.recorder = recorder
        self.media_cfg = media_cfg
        # `rc` is a LIVE reference to the shared RecognitionConfig — Settings changes (Odoo ->
        # supervisor.sync_settings) mutate it in place, so detect_every/motion_gated/etc below
        # read the CURRENT value on every frame instead of a value frozen at attach-time.
        self.rc = recognition_cfg
        self.motion = MotionGate()
        self.decider = build_decider(cam.decision_mode, psm, exit_timeout_s=exit_timeout_s)
        self._detect_every_fallback = max(1, detect_every)
        self._unknown_cooldown_fallback = unknown_cooldown_s
        self._motion_gated_fallback = motion_gated
        self._idle_detect_every_fallback = idle_detect_every_s
        self.recog_max_width = recog_max_width
        self.plate_cooldown_s = plate_cooldown_s
        self._frame_no = 0
        self._last_unknown_ts = 0.0
        self._last_detect_ts = 0.0
        self._last_plate_ts = 0.0
        self._last_plate_text = ""
        self._prev_motion = False
        self.last_motion = False
        self.last_face_count = 0
        self.last_person_count = 0

    # ---- live-tunable knobs (read from `self.rc` if given, else the ctor default) ----
    @property
    def detect_every(self) -> int:
        return max(1, self.rc.detect_every) if self.rc else self._detect_every_fallback

    @property
    def motion_gated(self) -> bool:
        return self.rc.motion_gated if self.rc else self._motion_gated_fallback

    @property
    def idle_detect_every_s(self) -> float:
        return self.rc.idle_detect_every_s if self.rc else self._idle_detect_every_fallback

    @property
    def unknown_cooldown_s(self) -> float:
        return self.rc.unknown_cooldown_s if self.rc else self._unknown_cooldown_fallback

    def process_frame(self, bgr, ts: float | None = None, worker=None) -> None:
        ts = ts or time.time()
        self._frame_no += 1
        self.last_motion = self.motion.has_motion(bgr)
        # NOTE: motion-triggered clips are owned by the supervisor's RecordingManager (so they
        # work even with recognition off). Here the pipeline only records attendance/unknown.

        # frame-skip throttle (cheap)
        if self._frame_no % self.detect_every:
            return

        # PERF: the expensive detection only runs when there is motion, OR periodically as a
        # keep-alive so a person who stopped moving is still recognized. When idle we simply
        # do nothing — near-zero CPU while the scene is static (the common case).
        idle = not self.last_motion
        keep_alive_due = (ts - self._last_detect_ts) >= self.idle_detect_every_s
        if self.motion_gated and idle and not keep_alive_due:
            return
        self._last_detect_ts = ts

        # PERF: cap the resolution the detector + annotator work on. A High-quality (1080p)
        # camera is great for *viewing* but wasteful for detection — downscale so recognition
        # cost doesn't depend on the viewing quality. The plain feed (boxes=0) stays full-res.
        bgr = _downscale(bgr, self.recog_max_width)

        faces = self.backend.detect(bgr)
        # person/object detection is comparatively cheap, but still gate it the same way
        objects = self.person_detector.detect(bgr) if self.person_detector else []
        self.last_face_count = len(faces)
        self.last_person_count = len(objects)

        # one full-view JPEG per frame, shared by every event raised from it (face crop is
        # captured per-face). Both are posted to the record's chatter in Odoo.
        full_bytes = _encode_jpeg(_downscale(bgr, 960)) if faces else None

        face_labels = []
        for face in faces:
            # PERF: skip the embedding→match cost entirely when nobody is enrolled yet
            if self.gallery.size():
                identity_id, score = self.gallery.match(face.embedding)
            else:
                identity_id, score = None, 0.0
            if identity_id is not None:
                self._handle_known(identity_id, score, face, bgr, ts, full_bytes, worker)
                face_labels.append((face.bbox, self.gallery.name_of(identity_id), True, score))
            else:
                self._handle_unknown(face, bgr, ts, full_bytes, worker)
                face_labels.append((face.bbox, "Unknown", False, score))

        if self.plate_reader is not None:
            self._handle_plates(objects, bgr, ts)

        # A person confirmed by the object detector during real motion is a stronger, more
        # specific signal than plain pixel-diff motion (which also fires on lighting changes,
        # wind, etc). The recorder's own per-camera cooldown means this is a no-op if a clip
        # is already covering this moment (e.g. RecordingManager's own motion trigger, or a
        # check-in/unknown clip just started) — it only wins the debounce when it's first.
        if (self.recorder is not None and worker is not None and self.last_motion
                and any(o.label == "person" for o in objects)):
            self.recorder.trigger(worker, "person", ts)

        # Only refresh the box overlay while something is actually moving. An idle keep-alive
        # pass still runs detection above (so recognition/attendance stay correct for someone
        # standing still), but skipping the overlay update here means CameraWorker.annotated_
        # jpeg() falls back to the plain feed ~3s after motion stops — boxes fade out instead
        # of lingering/reappearing every idle_detect_every_s on a static scene.
        if worker is not None and self.last_motion:
            img = annotate_frame(bgr, face_labels, objects, motion=self.last_motion)
            worker.set_annotated_jpeg(encode_jpeg(img))

    # ---- media: link (filename) vs upload (base64) -----------------
    def _media_fields(self, prefix: str, uid: str, face_bytes, full_bytes) -> dict:
        """Snapshot fields for an event payload. Link mode (default): persist to disk here and
        send filenames — Odoo builds a signed download URL, never stores the bytes. Upload mode:
        base64 the bytes into the payload as before, Odoo stores them as an attachment."""
        upload = self.media_cfg is None or self.media_cfg.upload_enabled
        out = {}
        if upload:
            import base64
            if face_bytes:
                out["snapshot"] = base64.b64encode(face_bytes).decode()
            if full_bytes:
                out["snapshot_full"] = base64.b64encode(full_bytes).decode()
            return out
        snap_dir = self.media_cfg.snapshot_dir
        if face_bytes:
            fname = f"{prefix}-{uid}_face.jpg"
            media_store.save_bytes(snap_dir, fname, face_bytes)
            out["snapshot_filename"] = fname
        if full_bytes:
            fname = f"{prefix}-{uid}_full.jpg"
            media_store.save_bytes(snap_dir, fname, full_bytes)
            out["snapshot_full_filename"] = fname
        return out

    # ---- known -----------------------------------------------------
    def _handle_known(self, identity_id, score, face, bgr, ts, full_bytes=None, worker=None):
        sighting = Sighting(
            identity_id=identity_id, ts=ts,
            camera_id=self.cam.id, camera_role=self.cam.role,
        )
        action = self.decider.decide(sighting)
        face_bytes = _crop_jpeg(bgr, face.bbox)
        # always log the recognition (audit); attendance only on a real transition
        rec_uid = _uid()
        self.queue.enqueue("recognition", {"events": [{
            "identity_id": identity_id, "camera": self.cam.id, "ts": _fmt(ts),
            "score": round(score, 3), "event_uid": rec_uid,
            **self._media_fields("rec", rec_uid, face_bytes, full_bytes),
        }]})
        if action in (Action.CHECK_IN, Action.CHECK_OUT):
            att_uid = _uid()
            self.queue.enqueue("attendance", {"events": [{
                "identity_id": identity_id, "action": action.value,
                "camera": self.cam.id, "ts": _fmt(ts), "event_uid": att_uid,
                **self._media_fields("att", att_uid, face_bytes, full_bytes),
            }]})
            log.info("cam %s: %s %s (score %.2f)", self.cam.id, action.value,
                     self.gallery.name_of(identity_id), score)
            if self.recorder is not None and worker is not None:
                self.recorder.trigger(worker, action.value, ts)

        self._maybe_auto_learn(identity_id, score, face_bytes, ts)

    # ---- background auto-learn --------------------------------------
    def _maybe_auto_learn(self, identity_id, score, face_bytes, ts) -> None:
        """A HIGH-confidence match (stricter than the plain known_threshold, on purpose — this
        feeds straight into future matching, so a wrong/borderline match here would reinforce
        itself) is fed back to Odoo as a new reference photo for that identity. Runs alongside
        the manual learn-on-resolve flow, not instead of it — this just means the gallery also
        keeps improving passively from ordinary confident sightings (the case where someone
        already enrolled starts missing matches after turning their head slightly, etc.)."""
        rc = self.rc
        if rc is None or not rc.auto_learn or not face_bytes:
            return
        if score < rc.auto_learn_min_score:
            return
        if not self.gallery.should_auto_learn(identity_id, rc.auto_learn_cooldown_s, ts):
            return
        self.gallery.note_auto_learn(identity_id, ts)
        uid = _uid()
        self.queue.enqueue("auto_learn", {"events": [{
            "identity_id": identity_id, "camera": self.cam.id, "ts": _fmt(ts),
            "score": round(score, 3), "event_uid": uid,
            **self._media_fields("learn", uid, face_bytes, None),
        }]})
        log.info("cam %s: auto-learning %s (score %.2f)", self.cam.id,
                 self.gallery.name_of(identity_id), score)

    # ---- unknown ---------------------------------------------------
    def _handle_unknown(self, face, bgr, ts, full_bytes=None, worker=None):
        if (ts - self._last_unknown_ts) < self.unknown_cooldown_s:
            return
        self._last_unknown_ts = ts
        uid = _uid()
        face_bytes = _crop_jpeg(bgr, face.bbox)
        self.queue.enqueue("unknown", {"events": [{
            "first_seen": _fmt(ts), "last_seen": _fmt(ts), "camera": self.cam.id,
            "track_summary": f"unknown face, det_score={face.det_score:.2f}",
            "event_uid": uid,
            **self._media_fields("unk", uid, face_bytes, full_bytes),
        }]})
        log.info("cam %s: unknown face (det %.2f)", self.cam.id, face.det_score)
        if self.recorder is not None and worker is not None:
            self.recorder.trigger(worker, "unknown", ts)

    # ---- number plates -----------------------------------------------
    def _handle_plates(self, objects, bgr, ts) -> None:
        """Reads plates only inside detected-vehicle boxes (fast + far fewer false positives
        than scanning the whole frame), debounced per camera so a parked car isn't re-read
        every frame."""
        if (ts - self._last_plate_ts) < self.plate_cooldown_s:
            return
        vehicle_boxes = [o.bbox for o in objects if o.label in _VEHICLE_CLASSES]
        if not vehicle_boxes:
            return
        for result in self.plate_reader.read(bgr, rois=vehicle_boxes):
            text = result["text"]
            if text == self._last_plate_text and (ts - self._last_plate_ts) < self.plate_cooldown_s * 3:
                continue  # same plate read again shortly after — skip, it's still parked/passing
            self._last_plate_ts = ts
            self._last_plate_text = text
            uid = _uid()
            plate_bytes = _crop_jpeg(bgr, result["bbox"], pad=0.4)
            full_bytes = _encode_jpeg(_downscale(bgr, 960))
            self.queue.enqueue("plate", {"events": [{
                "plate_number": text, "camera": self.cam.id, "ts": _fmt(ts),
                "event_uid": uid,
                **self._media_fields("plate", uid, plate_bytes, full_bytes),
            }]})
            log.info("cam %s: plate read '%s'", self.cam.id, text)
            break  # one plate event per debounce window is enough


def _downscale(bgr, max_width: int):
    import cv2
    h, w = bgr.shape[:2]
    if max_width and w > max_width:
        scale = max_width / w
        return cv2.resize(bgr, (max_width, int(h * scale)), interpolation=cv2.INTER_AREA)
    return bgr


def _uid() -> str:
    return uuid.uuid4().hex


def _fmt(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts))


def _encode_jpeg(bgr, quality: int = 80) -> bytes | None:
    import cv2
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes() if ok else None


def _crop_jpeg(bgr, bbox, pad: float = 0.2) -> bytes | None:
    h, w = bgr.shape[:2]
    x1, y1, x2, y2 = bbox
    dx, dy = int((x2 - x1) * pad), int((y2 - y1) * pad)
    x1, y1 = max(0, x1 - dx), max(0, y1 - dy)
    x2, y2 = min(w, x2 + dx), min(h, y2 + dy)
    crop = bgr[y1:y2, x1:x2]
    if crop.size == 0:
        return None
    return _encode_jpeg(crop)
