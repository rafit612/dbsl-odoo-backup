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

from .annotate import annotate_frame, encode_jpeg
from .backend import RecognitionBackend
from .decision import Action, PresenceStateMachine, Sighting, build_decider
from .gallery import Gallery
from .motion import MotionGate
from .objects import PersonDetector

log = logging.getLogger("recognition.pipeline")


class RecognitionPipeline:
    def __init__(self, cam, backend: RecognitionBackend, gallery: Gallery,
                 psm: PresenceStateMachine, queue, *,
                 person_detector: PersonDetector | None = None,
                 recorder=None,
                 detect_every: int = 3, unknown_cooldown_s: float = 30.0,
                 exit_timeout_s: float = 600.0, motion_gated: bool = True,
                 idle_detect_every_s: float = 5.0, recog_max_width: int = 960):
        self.cam = cam
        self.backend = backend
        self.gallery = gallery
        self.queue = queue
        self.person_detector = person_detector
        self.recorder = recorder
        self.motion = MotionGate()
        self.decider = build_decider(cam.decision_mode, psm, exit_timeout_s=exit_timeout_s)
        self.detect_every = max(1, detect_every)
        self.unknown_cooldown_s = unknown_cooldown_s
        self.motion_gated = motion_gated
        self.idle_detect_every_s = idle_detect_every_s
        self.recog_max_width = recog_max_width
        self._frame_no = 0
        self._last_unknown_ts = 0.0
        self._last_detect_ts = 0.0
        self._prev_motion = False
        self.last_motion = False
        self.last_face_count = 0
        self.last_person_count = 0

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
        persons = self.person_detector.detect(bgr) if self.person_detector else []
        self.last_face_count = len(faces)
        self.last_person_count = len(persons)

        # one full-view JPEG per frame, shared by every event raised from it (face crop is
        # captured per-face). Both are posted to the record's chatter in Odoo.
        full_snap = _full_jpeg_b64(bgr) if faces else None

        face_labels = []
        for face in faces:
            # PERF: skip the embedding→match cost entirely when nobody is enrolled yet
            if self.gallery.size():
                identity_id, score = self.gallery.match(face.embedding)
            else:
                identity_id, score = None, 0.0
            if identity_id is not None:
                self._handle_known(identity_id, score, face, bgr, ts, full_snap, worker)
                face_labels.append((face.bbox, self.gallery.name_of(identity_id), True, score))
            else:
                self._handle_unknown(face, bgr, ts, full_snap, worker)
                face_labels.append((face.bbox, "Unknown", False, score))

        if worker is not None:
            img = annotate_frame(bgr, face_labels, persons, motion=self.last_motion)
            worker.set_annotated_jpeg(encode_jpeg(img))

    # ---- known -----------------------------------------------------
    def _handle_known(self, identity_id, score, face, bgr, ts, full_snap=None, worker=None):
        sighting = Sighting(
            identity_id=identity_id, ts=ts,
            camera_id=self.cam.id, camera_role=self.cam.role,
        )
        action = self.decider.decide(sighting)
        snap = _crop_jpeg_b64(bgr, face.bbox)
        # always log the recognition (audit); attendance only on a real transition
        self.queue.enqueue("recognition", {"events": [{
            "identity_id": identity_id, "camera": self.cam.id, "ts": _fmt(ts),
            "score": round(score, 3), "snapshot": snap, "snapshot_full": full_snap,
            "event_uid": _uid(),
        }]})
        if action in (Action.CHECK_IN, Action.CHECK_OUT):
            self.queue.enqueue("attendance", {"events": [{
                "identity_id": identity_id, "action": action.value,
                "camera": self.cam.id, "ts": _fmt(ts), "snapshot": snap,
                "snapshot_full": full_snap, "event_uid": _uid(),
            }]})
            log.info("cam %s: %s %s (score %.2f)", self.cam.id, action.value,
                     self.gallery.name_of(identity_id), score)
            if self.recorder is not None and worker is not None:
                self.recorder.trigger(worker, action.value, ts)

    # ---- unknown ---------------------------------------------------
    def _handle_unknown(self, face, bgr, ts, full_snap=None, worker=None):
        if (ts - self._last_unknown_ts) < self.unknown_cooldown_s:
            return
        self._last_unknown_ts = ts
        self.queue.enqueue("unknown", {"events": [{
            "first_seen": _fmt(ts), "last_seen": _fmt(ts), "camera": self.cam.id,
            "snapshot": _crop_jpeg_b64(bgr, face.bbox), "snapshot_full": full_snap,
            "track_summary": f"unknown face, det_score={face.det_score:.2f}",
            "event_uid": _uid(),
        }]})
        log.info("cam %s: unknown face (det %.2f)", self.cam.id, face.det_score)
        if self.recorder is not None and worker is not None:
            self.recorder.trigger(worker, "unknown", ts)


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


def _full_jpeg_b64(bgr, max_width: int = 960) -> str | None:
    """Encode the whole frame (the 'full view' snapshot that accompanies the face crop)."""
    import base64
    import cv2
    img = _downscale(bgr, max_width)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return base64.b64encode(buf).decode() if ok else None


def _crop_jpeg_b64(bgr, bbox, pad: float = 0.2) -> str | None:
    import base64
    import cv2
    h, w = bgr.shape[:2]
    x1, y1, x2, y2 = bbox
    dx, dy = int((x2 - x1) * pad), int((y2 - y1) * pad)
    x1, y1 = max(0, x1 - dx), max(0, y1 - dy)
    x2, y2 = min(w, x2 + dx), min(h, y2 + dy)
    crop = bgr[y1:y2, x1:x2]
    if crop.size == 0:
        return None
    ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return base64.b64encode(buf).decode() if ok else None
