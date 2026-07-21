"""Lightweight ANPR (number-plate reading): OpenCV's built-in Haar cascade to localize a
plate-shaped region, then Tesseract OCR to read the text.

No model download and no extra heavy dependency beyond what most Linux boxes already have
`apt install tesseract-ocr` for — deliberately chosen over a YOLO-plate/LPRNet model given
this project's "CPU baseline, GPU optional" stance (see server/OPTIMIZATION.md). Verified
against the common open-source Python-ANPR pattern (OpenCV's own bundled
`haarcascade_russian_plate_number.xml` + pytesseract), which is the standard lightweight
approach used in most CPU-only ANPR tutorials/projects — accuracy is modest (best on
head-on, well-lit, non-angled plates) compared to a trained plate-detector model; swap in a
YOLO-plate ONNX model here later (same interface) if higher accuracy is needed.

Only called on the ROIs of already-detected vehicles (see pipeline._handle_plates) — far
faster and far fewer false positives than scanning a whole frame for "plate-shaped" regions.
"""
from __future__ import annotations

import logging
import re

log = logging.getLogger("recognition.plate")

# Most plates are 4-10 alphanumeric characters once spaces/hyphens are stripped.
_PLATE_RE = re.compile(r"[A-Z0-9]{4,10}")


class PlateReader:
    def __init__(self, conf: float = 0.4):
        import cv2

        cascade_path = cv2.data.haarcascades + "haarcascade_russian_plate_number.xml"
        self._cascade = cv2.CascadeClassifier(cascade_path)
        if self._cascade.empty():
            raise RuntimeError(f"plate cascade not found at {cascade_path}")
        try:
            import pytesseract  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "pytesseract not installed — pip install pytesseract && "
                "apt install tesseract-ocr"
            ) from exc
        self.conf = conf

    def read(self, bgr, rois: list[tuple[int, int, int, int]] | None = None) -> list[dict]:
        """rois: vehicle boxes (x1,y1,x2,y2) to search within — pass the object detector's
        car/truck/bus/motorcycle boxes here instead of scanning the whole frame."""
        import cv2

        results = []
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]
        search_boxes = rois or [(0, 0, w, h)]
        for (rx1, ry1, rx2, ry2) in search_boxes:
            rx1, ry1 = max(0, rx1), max(0, ry1)
            rx2, ry2 = min(w, rx2), min(h, ry2)
            roi = gray[ry1:ry2, rx1:rx2]
            if roi.size == 0:
                continue
            plates = self._cascade.detectMultiScale(
                roi, scaleFactor=1.1, minNeighbors=4, minSize=(60, 20)
            )
            for (px, py, pw, ph) in plates:
                crop = roi[py:py + ph, px:px + pw]
                text = self._ocr(crop)
                if text:
                    results.append({
                        "text": text,
                        "bbox": (rx1 + px, ry1 + py, rx1 + px + pw, ry1 + py + ph),
                    })
        return results

    def _ocr(self, gray_crop) -> str | None:
        import cv2
        import pytesseract

        crop = cv2.resize(gray_crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        crop = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        try:
            raw = pytesseract.image_to_string(
                crop,
                config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
            )
        except Exception as exc:  # pragma: no cover - defensive (tesseract binary missing etc.)
            log.debug("plate OCR failed: %s", exc)
            return None
        raw = raw.strip().upper().replace(" ", "").replace("-", "")
        m = _PLATE_RE.search(raw)
        return m.group(0) if m else None
