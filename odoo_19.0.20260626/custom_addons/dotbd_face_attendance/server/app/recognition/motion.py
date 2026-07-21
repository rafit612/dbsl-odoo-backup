"""Cheap motion gate (Frigate-style): only run face detection on frames with real change.

On a CPU-only box this is the biggest saver — most frames are static and skip the AI entirely.
"""
from __future__ import annotations

import numpy as np


class MotionGate:
    def __init__(self, min_area_frac: float = 0.003, threshold: int = 25, downscale: int = 4):
        self.min_area_frac = min_area_frac
        self.threshold = threshold
        self.downscale = max(1, downscale)
        self._prev = None

    def has_motion(self, bgr: "np.ndarray") -> bool:
        import cv2  # lazy import
        small = cv2.resize(bgr, (bgr.shape[1] // self.downscale, bgr.shape[0] // self.downscale))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)
        if self._prev is None:
            self._prev = gray
            return True   # first frame: allow through
        delta = cv2.absdiff(self._prev, gray)
        self._prev = gray
        thresh = cv2.threshold(delta, self.threshold, 255, cv2.THRESH_BINARY)[1]
        changed = float(np.count_nonzero(thresh)) / thresh.size
        return changed >= self.min_area_frac
