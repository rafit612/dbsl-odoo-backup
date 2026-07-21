"""Draws detection boxes + labels on a frame for the live "annotated" preview.

Kept separate from the recognition pipeline (which only cares about identity/decisions) so
the drawing cost is paid once per rendered frame, not per detection.
"""
from __future__ import annotations

GREEN = (0, 200, 0)      # known person (BGR)
RED = (0, 0, 220)        # unknown person
YELLOW = (0, 200, 220)   # generic person/object box


def _box(img, bbox, color, text):
    import cv2
    x1, y1, x2, y2 = bbox
    cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    ty1 = max(0, y1 - th - 8)
    cv2.rectangle(img, (x1, ty1), (x1 + tw + 6, y1), color, -1)
    cv2.putText(img, text, (x1 + 3, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                (255, 255, 255), 1, cv2.LINE_AA)


def annotate_frame(bgr, faces_with_labels=(), persons=(), motion: bool | None = None):
    """Draw everything on a copy of bgr and return the annotated numpy array.

    faces_with_labels: (bbox, label, known:bool, score)
    persons: DetectedObject-like with .bbox/.label/.score
    """
    import cv2

    img = bgr.copy()
    for bbox, label, known, score in faces_with_labels:
        color = GREEN if known else RED
        text = f"{label} {score:.0%}" if score else label
        _box(img, bbox, color, text)
    for p in persons:
        _box(img, p.bbox, YELLOW, f"{p.label} {p.score:.0%}")
    if motion is not None:
        tag = "MOTION" if motion else "idle"
        cv2.putText(img, tag, (8, img.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (0, 255, 255) if motion else (140, 140, 140), 1, cv2.LINE_AA)
    return img


def encode_jpeg(img, quality: int = 82) -> bytes:
    import cv2
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes() if ok else b""
