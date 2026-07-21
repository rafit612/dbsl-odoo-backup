"""Standalone recording manager — motion-triggered event clips WITHOUT face recognition.

This runs at the supervisor level so recording works on a feed-only deployment (recognition
off). It owns one lightweight motion-detection loop per camera and triggers the shared
ClipRecorder on the rising edge of motion. When recognition IS enabled, the recognition
pipeline additionally triggers the same (shared) recorder for attendance / unknown events —
the recorder's per-camera debounce prevents duplicate clips across both paths.

Turned on/off from Odoo (Settings → Event Video Recording); the supervisor calls
`set_enabled()` when the pulled settings change.
"""
from __future__ import annotations

import logging
import threading
import time

from .recognition.motion import MotionGate

log = logging.getLogger("recording")


class RecordingRunner:
    """Polls a camera's latest frame at a low fps and fires the recorder on new motion."""

    def __init__(self, manager, worker, fps: float = 2.0):
        self.manager = manager
        self.worker = worker
        self.interval = 1.0 / max(0.5, fps)
        self.motion = MotionGate()
        self._prev_motion = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name=f"rec-{self.worker.cam.id}",
                                        daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self):
        import cv2
        import numpy as np
        while not self._stop.is_set():
            start = time.time()
            if self.manager.enabled and self.manager.rc.motion_trigger and self.worker.online:
                jpeg = self.worker.latest_jpeg()
                if jpeg:
                    try:
                        arr = np.frombuffer(jpeg, np.uint8)
                        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                        if bgr is not None:
                            moving = self.motion.has_motion(bgr)
                            if moving and not self._prev_motion:
                                self.manager.recorder.trigger(self.worker, "motion")
                            self._prev_motion = moving
                    except Exception as exc:  # pragma: no cover - defensive
                        log.debug("rec cam %s motion error: %s", self.worker.cam.id, exc)
            self._stop.wait(max(0.0, self.interval - (time.time() - start)))


class RecordingManager:
    def __init__(self, config, recorder):
        self.config = config
        self.rc = config.recording
        self.recorder = recorder
        self.enabled = bool(self.rc.enabled)
        self.runners: dict[str, RecordingRunner] = {}
        self._lock = threading.Lock()

    def set_enabled(self, on: bool) -> None:
        self.enabled = bool(on)  # runners read this flag each tick; no restart needed
        log.info("recording manager %s", "enabled" if self.enabled else "disabled")

    def attach(self, worker) -> None:
        with self._lock:
            cam_id = worker.cam.id
            if cam_id in self.runners:
                return
            runner = RecordingRunner(self, worker)
            runner.start()
            self.runners[cam_id] = runner
            log.info("recording attached to camera %s", cam_id)

    def detach(self, cam_id: str) -> None:
        with self._lock:
            runner = self.runners.pop(cam_id, None)
        if runner:
            runner.stop()
            log.info("recording detached from camera %s", cam_id)

    def stop(self) -> None:
        with self._lock:
            runners = list(self.runners.values())
            self.runners.clear()
        for r in runners:
            r.stop()
