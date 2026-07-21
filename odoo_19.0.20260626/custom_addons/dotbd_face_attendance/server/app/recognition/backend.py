"""Face detection + embedding backend. CPU (onnxruntime) now, GPU-swappable later.

Interface `RecognitionBackend` keeps insightface behind one boundary so a TensorRT/GPU
backend can drop in without touching the pipeline. Embeddings are L2-normalized ArcFace
vectors, so cosine similarity is just a dot product.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

log = logging.getLogger("recognition.backend")


@dataclass
class DetectedFace:
    bbox: tuple[int, int, int, int]     # x1, y1, x2, y2
    det_score: float
    embedding: np.ndarray               # L2-normalized, shape (512,)


class RecognitionBackend:
    """Detect faces in a BGR frame and return their embeddings."""

    def detect(self, bgr: "np.ndarray") -> list[DetectedFace]:  # pragma: no cover - interface
        raise NotImplementedError

    def embed_one(self, bgr: "np.ndarray") -> "np.ndarray | None":
        """Best-face embedding for a single crop (used to enroll gallery images)."""
        faces = self.detect(bgr)
        if not faces:
            return None
        return max(faces, key=lambda f: f.det_score).embedding


class InsightFaceBackend(RecognitionBackend):
    """buffalo_l: SCRFD detector + ArcFace (w600k) embeddings on onnxruntime CPU."""

    def __init__(self, model_root: str = "./models", det_size: int = 640,
                 model_name: str = "buffalo_l", providers: list | None = None):
        from insightface.app import FaceAnalysis  # imported lazily so the module loads w/o deps

        providers = providers or ["CPUExecutionProvider"]
        self.app = FaceAnalysis(
            name=model_name, root=model_root,
            providers=providers,
            allowed_modules=["detection", "recognition"],
        )
        # ctx_id: -1 = CPU, 0 = first GPU. Use GPU when a CUDA provider is requested.
        gpu = any("CUDA" in p or "Tensorrt" in p for p in providers)
        ctx_id = 0 if gpu else -1
        self.app.prepare(ctx_id=ctx_id, det_size=(det_size, det_size))
        log.info("InsightFace ready (%s, %s, det_size=%d)", model_name,
                 "GPU" if gpu else "CPU", det_size)

    def detect(self, bgr: "np.ndarray") -> list[DetectedFace]:
        out = []
        for f in self.app.get(bgr):
            emb = f.normed_embedding.astype(np.float32)
            x1, y1, x2, y2 = (int(v) for v in f.bbox)
            out.append(DetectedFace((x1, y1, x2, y2), float(f.det_score), emb))
        return out


def cosine(a: "np.ndarray", b: "np.ndarray") -> float:
    """Cosine similarity of two L2-normalized vectors (== dot product)."""
    return float(np.dot(a, b))
