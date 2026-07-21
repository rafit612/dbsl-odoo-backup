"""Person/object detection — separate from face recognition.

Default backend is OpenCV's built-in HOG+SVM person detector: zero extra downloads (ships
inside opencv-python-headless, which is already a dependency), fast enough on CPU for a
"is someone in frame" box. Swappable later for a YOLO/ONNX model behind the same interface
if higher accuracy is needed (see PersonDetector).

NOTE (verified 2026-07): opencv-python-headless 5.0.x REMOVED cv2.HOGDescriptor from the
Python bindings (confirmed empirically — `hasattr(cv2, 'HOGDescriptor')` is False on 5.0.0).
It's still present in the 4.x line (last: 4.13.0.92). If you need person boxes, either pin
`opencv-python-headless<5` in requirements.txt and reinstall, or swap in a YOLO/ONNX model
here later. Until then, HOGPersonDetector.__init__ raises RuntimeError and the pipeline runs
with person_detector=None (face boxes still work — this only disables the yellow person box).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DetectedObject:
    bbox: tuple[int, int, int, int]
    label: str
    score: float


class PersonDetector:
    def detect(self, bgr) -> list[DetectedObject]:  # pragma: no cover - interface
        raise NotImplementedError


class HOGPersonDetector(PersonDetector):
    """cv2's built-in pedestrian detector. No model download required."""

    def __init__(self, downscale: int = 1):
        import cv2
        if not hasattr(cv2, "HOGDescriptor"):
            raise RuntimeError(
                f"cv2.HOGDescriptor not available in opencv {getattr(cv2, '__version__', '?')} "
                "(removed in opencv-python-headless 5.x). Pin "
                "'opencv-python-headless<5' in server/requirements.txt and reinstall to "
                "enable person-box detection."
            )
        self.cv2 = cv2
        self.hog = cv2.HOGDescriptor()
        self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
        self.downscale = max(1, downscale)

    def detect(self, bgr) -> list[DetectedObject]:
        cv2 = self.cv2
        img = bgr
        scale = 1.0
        if self.downscale > 1:
            img = cv2.resize(bgr, (bgr.shape[1] // self.downscale, bgr.shape[0] // self.downscale))
            scale = self.downscale
        rects, weights = self.hog.detectMultiScale(
            img, winStride=(8, 8), padding=(8, 8), scale=1.05
        )
        out = []
        for (x, y, w, h), score in zip(rects, weights):
            x1, y1 = int(x * scale), int(y * scale)
            x2, y2 = int((x + w) * scale), int((y + h) * scale)
            out.append(DetectedObject((x1, y1, x2, y2), "person", float(score)))
        return out


# 80 COCO classes (YOLOv8 default). Covers person + vehicles + animals — NOT cylinder,
# camera, number-plate, or "fighting" (those need custom / specialized models).
COCO_CLASSES = [
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
    "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat",
    "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack",
    "umbrella", "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball",
    "kite", "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket",
    "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
    "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair",
    "couch", "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink", "refrigerator",
    "book", "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush",
]


class YoloOnnxDetector(PersonDetector):
    """YOLOv8n on onnxruntime (CPU or GPU). No torch. Detects the 80 COCO classes, filtered to
    a configured subset (e.g. person, car, truck, motorcycle, animals)."""

    def __init__(self, model_path: str, providers: list | None = None,
                 conf: float = 0.35, iou: float = 0.45, classes: list | None = None,
                 input_size: int = 640):
        import onnxruntime as ort

        self.sess = ort.InferenceSession(model_path, providers=providers or ["CPUExecutionProvider"])
        self.input_name = self.sess.get_inputs()[0].name
        self.conf = conf
        self.iou = iou
        self.size = input_size
        # which COCO class indices to keep
        if classes:
            wanted = {c.strip().lower() for c in classes}
            self.keep = {i for i, n in enumerate(COCO_CLASSES) if n in wanted}
        else:
            self.keep = set(range(len(COCO_CLASSES)))

    def _letterbox(self, bgr):
        import cv2
        import numpy as np
        h, w = bgr.shape[:2]
        r = min(self.size / h, self.size / w)
        nh, nw = int(round(h * r)), int(round(w * r))
        resized = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((self.size, self.size, 3), 114, dtype=np.uint8)
        top, left = (self.size - nh) // 2, (self.size - nw) // 2
        canvas[top:top + nh, left:left + nw] = resized
        return canvas, r, left, top

    def detect(self, bgr) -> list[DetectedObject]:
        import numpy as np

        canvas, r, pad_x, pad_y = self._letterbox(bgr)
        blob = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        out = self.sess.run(None, {self.input_name: blob})[0]  # (1, 84, 8400)
        preds = out[0].T  # (8400, 84): cx,cy,w,h + 80 class scores
        scores = preds[:, 4:]
        cls_ids = scores.argmax(1)
        confs = scores.max(1)
        mask = confs >= self.conf
        if not mask.any():
            return []
        preds, cls_ids, confs = preds[mask], cls_ids[mask], confs[mask]

        # This export emits box coords normalized to 0..1 of the letterboxed input; scale to
        # input pixels first, then undo the letterbox (subtract padding, divide by ratio).
        norm = preds[:, :4].max() <= 1.5  # normalized vs already-pixel exports
        s = self.size if norm else 1.0

        boxes = []
        for (cx, cy, bw, bh), cid, cf in zip(preds[:, :4], cls_ids, confs):
            if cid not in self.keep:
                continue
            cx, cy, bw, bh = cx * s, cy * s, bw * s, bh * s
            x1 = (cx - bw / 2 - pad_x) / r
            y1 = (cy - bh / 2 - pad_y) / r
            x2 = (cx + bw / 2 - pad_x) / r
            y2 = (cy + bh / 2 - pad_y) / r
            boxes.append((x1, y1, x2, y2, float(cf), int(cid)))
        return self._nms(boxes, bgr.shape[:2])

    def _nms(self, boxes, hw):
        import numpy as np
        if not boxes:
            return []
        arr = np.array([b[:5] for b in boxes], dtype=np.float32)
        cids = [b[5] for b in boxes]
        x1, y1, x2, y2, sc = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3], arr[:, 4]
        areas = (x2 - x1) * (y2 - y1)
        order = sc.argsort()[::-1]
        keep = []
        while order.size:
            i = order[0]
            keep.append(i)
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])
            w = np.maximum(0, xx2 - xx1)
            h = np.maximum(0, yy2 - yy1)
            inter = w * h
            ovr = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
            order = order[1:][ovr <= self.iou]
        H, W = hw
        out = []
        for i in keep:
            bx1 = int(max(0, min(W, arr[i, 0])))
            by1 = int(max(0, min(H, arr[i, 1])))
            bx2 = int(max(0, min(W, arr[i, 2])))
            by2 = int(max(0, min(H, arr[i, 3])))
            out.append(DetectedObject((bx1, by1, bx2, by2), COCO_CLASSES[cids[i]], float(arr[i, 4])))
        return out
