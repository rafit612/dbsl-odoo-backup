"""Wires the recognition stack: one shared backend + gallery + presence machine. Cameras are
attached/detached at runtime by the Supervisor as they appear/disappear in Odoo.
"""
from __future__ import annotations

import logging
import threading
import time

from .backend import InsightFaceBackend
from .decision import PresenceStateMachine
from .gallery import Gallery
from .pipeline import RecognitionPipeline
from .recorder import ClipRecorder
from .runner import RecognitionRunner

log = logging.getLogger("recognition.manager")


class RecognitionManager:
    def __init__(self, config, queue, odoo, recorder=None):
        self.config = config
        self.rc = config.recognition
        self.queue = queue
        self.odoo = odoo
        self.backend = InsightFaceBackend(
            model_root=self.rc.model_root, det_size=self.rc.det_size,
            model_name=self.rc.model_name, providers=self.rc.providers,
        )
        self.gallery = Gallery(self.backend, known_threshold=self.rc.known_threshold)
        self.psm = PresenceStateMachine(cooldown_s=120.0)
        self.person_detector = self._build_object_detector()
        self.plate_reader = self._build_plate_reader()
        # shared recorder owned by the Supervisor (motion clips come from RecordingManager;
        # here the pipeline only triggers attendance/unknown clips). Fallback for safety.
        self.recorder = recorder or ClipRecorder(
            config.recording, queue,
            clips_dir=__import__("os").path.join(
                __import__("os").path.dirname(
                    config.storage.get("sqlite_path", "./data/queue.sqlite")) or ".", "clips"),
        )
        self.pipelines: dict[str, RecognitionPipeline] = {}
        self.runners: dict[str, RecognitionRunner] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._maint_thread: threading.Thread | None = None

    def _build_object_detector(self):
        """Prefer YOLO (COCO objects) if the model is present; else HOG person-only; else off."""
        import os
        if self.rc.object_detection:
            path = os.path.join(self.rc.model_root, "yolo", "yolov8n.onnx")
            if os.path.exists(path):
                try:
                    from .objects import YoloOnnxDetector
                    det = YoloOnnxDetector(
                        path, providers=self.rc.providers,
                        conf=self.rc.object_conf, classes=self.rc.object_classes or None,
                    )
                    log.info("object detection: YOLOv8n (%s) classes=%s",
                             "GPU" if any("CUDA" in p for p in self.rc.providers) else "CPU",
                             self.rc.object_classes or "all COCO")
                    return det
                except Exception as exc:
                    log.warning("YOLO object detection failed to load: %s", exc)
            else:
                log.warning("object_detection on but %s missing — download yolov8n.onnx there", path)
        if self.rc.person_detection:
            try:
                from .objects import HOGPersonDetector
                return HOGPersonDetector()
            except RuntimeError as exc:
                log.warning("person detection disabled: %s", exc)
        return None

    def _build_plate_reader(self):
        """Number-plate reads only make sense once vehicle boxes exist (needs the object
        detector on), so ANPR is gated on both toggles."""
        if not self.rc.plate_recognition:
            return None
        if self.person_detector is None:
            log.warning("plate_recognition on but no vehicle detector (enable object_detection "
                        "with a 'car'/'truck'/etc. class) — plate reading disabled")
            return None
        try:
            from .plate import PlateReader
            reader = PlateReader(conf=self.rc.plate_conf)
            log.info("plate recognition: OpenCV Haar cascade + Tesseract OCR")
            return reader
        except RuntimeError as exc:
            log.warning("plate recognition disabled: %s", exc)
            return None

    def start(self) -> None:
        self.gallery.sync_from_odoo(self.odoo)
        self._maint_thread = threading.Thread(target=self._maintenance_loop, name="recog-maint",
                                               daemon=True)
        self._maint_thread.start()
        log.info("recognition manager started")

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            for runner in self.runners.values():
                runner.stop()
            self.runners.clear()
            self.pipelines.clear()
        if self._maint_thread:
            self._maint_thread.join(timeout=3)

    # ---- called by the Supervisor on camera add/remove -------------
    def attach_camera(self, worker) -> None:
        with self._lock:
            cam_id = worker.cam.id
            if cam_id in self.runners:
                return
            pipe = RecognitionPipeline(
                worker.cam, self.backend, self.gallery, self.psm, self.queue,
                person_detector=self.person_detector,
                plate_reader=self.plate_reader,
                recorder=self.recorder,
                media_cfg=self.config.media,
                recognition_cfg=self.rc,
                detect_every=self.rc.detect_every,
                unknown_cooldown_s=self.rc.unknown_cooldown_s,
                exit_timeout_s=self.rc.exit_timeout_s,
                motion_gated=self.rc.motion_gated,
                idle_detect_every_s=self.rc.idle_detect_every_s,
                recog_max_width=self.rc.recog_max_width,
                plate_cooldown_s=self.rc.plate_cooldown_s,
            )
            runner = RecognitionRunner(worker, pipe, target_fps=self.rc.target_fps)
            runner.start()
            self.pipelines[cam_id] = pipe
            self.runners[cam_id] = runner
            log.info("recognition attached to camera %s", cam_id)

    def detach_camera(self, cam_id: str) -> None:
        with self._lock:
            runner = self.runners.pop(cam_id, None)
            self.pipelines.pop(cam_id, None)
        if runner:
            runner.stop()
            log.info("recognition detached from camera %s", cam_id)

    def _maintenance_loop(self) -> None:
        last_sync = time.time()
        while not self._stop.is_set():
            now = time.time()
            if (now - last_sync) >= self.rc.gallery_sync_interval_s:
                self.gallery.sync_from_odoo(self.odoo)
                last_sync = now
            with self._lock:
                pipes = list(self.pipelines.values())
            for pipe in pipes:
                sweep = getattr(pipe.decider, "sweep", None)
                if sweep:
                    for identity_id, action in sweep(now):
                        self.queue.enqueue("attendance", {"events": [{
                            "identity_id": identity_id, "action": action.value,
                            "camera": pipe.cam.id, "ts": _fmt(now), "event_uid": _uid(),
                        }]})
                        log.info("auto %s identity %s (timeout)", action.value, identity_id)
            self._stop.wait(15)


def _uid() -> str:
    import uuid
    return uuid.uuid4().hex


def _fmt(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts))
