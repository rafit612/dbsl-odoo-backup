"""Gallery: pull enrolled identities from Odoo, build embeddings, match faces against them."""
from __future__ import annotations

import base64
import logging
import threading

import numpy as np

from .backend import RecognitionBackend, cosine

log = logging.getLogger("recognition.gallery")


class Gallery:
    """Holds one embedding per enrolled identity and matches query embeddings to them."""

    def __init__(self, backend: RecognitionBackend, known_threshold: float = 0.35):
        self.backend = backend
        self.known_threshold = known_threshold
        self._lock = threading.Lock()
        self._ids: list[int] = []
        self._names: dict[int, str] = {}
        self._matrix: np.ndarray | None = None   # shape (N, 512)
        self._versions: dict[int, int] = {}

    def size(self) -> int:
        with self._lock:
            return len(self._ids)

    def sync_from_odoo(self, odoo_client) -> int:
        """Fetch /gallery, (re)build embeddings for changed identities. Returns count loaded."""
        data = odoo_client.get_gallery()
        if data is None:
            log.warning("gallery sync: Odoo unreachable")
            return self.size()

        ids, names, rows, versions = [], {}, [], {}
        for item in data.get("identities", []):
            img = self._decode_image(item.get("image_b64"))
            if img is None:
                continue
            emb = self.backend.embed_one(img)
            if emb is None:
                log.info("no face found in reference image for identity %s", item.get("identity_id"))
                continue
            iid = item["identity_id"]
            ids.append(iid)
            names[iid] = item.get("name", str(iid))
            versions[iid] = item.get("embedding_version", 0)
            rows.append(emb)

        with self._lock:
            self._ids = ids
            self._names = names
            self._versions = versions
            self._matrix = np.vstack(rows).astype(np.float32) if rows else None
        log.info("gallery synced: %d identities", len(ids))
        return len(ids)

    def match(self, embedding: np.ndarray) -> tuple[int | None, float]:
        """Return (identity_id, score) of the best match, or (None, score) if below threshold."""
        with self._lock:
            if self._matrix is None:
                return None, 0.0
            scores = self._matrix @ embedding      # cosine (all normalized)
            best = int(np.argmax(scores))
            score = float(scores[best])
            if score >= self.known_threshold:
                return self._ids[best], score
            return None, score

    def name_of(self, identity_id: int) -> str:
        return self._names.get(identity_id, str(identity_id))

    @staticmethod
    def _decode_image(image_b64):
        import cv2  # lazy import
        if not image_b64:
            return None
        try:
            raw = base64.b64decode(image_b64)
            arr = np.frombuffer(raw, np.uint8)
            return cv2.imdecode(arr, cv2.IMREAD_COLOR)   # BGR
        except Exception as exc:  # pragma: no cover - defensive
            log.debug("gallery image decode failed: %s", exc)
            return None
