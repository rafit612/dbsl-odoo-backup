"""Runs a RecognitionPipeline in its own thread off a camera's shared latest frame.

Decoupling inference from the ffmpeg read loop keeps the live feed smooth even when a CPU
inference takes a few hundred ms.
"""
from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger("recognition.runner")


class RecognitionRunner:
    def __init__(self, worker, pipeline, target_fps: float = 4.0):
        self.worker = worker
        self.pipeline = pipeline
        self._fallback_interval = 1.0 / max(0.5, target_fps)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def interval(self) -> float:
        """Live: if the pipeline has a `rc` (shared RecognitionConfig), read target_fps from
        it fresh every loop — a Settings change (Eco/Balanced/Accurate) applies without
        needing to restart the process."""
        rc = getattr(self.pipeline, "rc", None)
        if rc is not None:
            return 1.0 / max(0.5, rc.target_fps)
        return self._fallback_interval

    def start(self):
        self._thread = threading.Thread(target=self._run, name=f"recog-{self.worker.cam.id}",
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
            jpeg = self.worker.latest_jpeg()
            if jpeg:
                try:
                    arr = np.frombuffer(jpeg, np.uint8)
                    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                    if bgr is not None:
                        self.pipeline.process_frame(bgr, ts=time.time(), worker=self.worker)
                except Exception as exc:  # pragma: no cover - defensive
                    log.warning("recog cam %s error: %s", self.worker.cam.id, exc)
            self._stop.wait(max(0.0, self.interval - (time.time() - start)))
