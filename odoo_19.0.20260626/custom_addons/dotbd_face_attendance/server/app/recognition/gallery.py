"""Gallery: pull enrolled identities from Odoo, build embeddings, match faces against them."""
from __future__ import annotations

import base64
import logging
import threading
import time

import numpy as np

from .backend import RecognitionBackend, cosine

log = logging.getLogger("recognition.gallery")


class Gallery:
    """Holds one-or-more embeddings per enrolled identity (a "multi-template" gallery — every
    reference photo Odoo has for a person, primary + learned-from-corrections) and matches a
    query embedding against ALL of them, picking whichever is closest. This is what lets
    accuracy improve over time: each time an Unknown Visitor gets resolved to someone, Odoo
    adds that captured photo as a new template, so future sightings under different
    lighting/angle are more likely to match."""

    def __init__(self, backend: RecognitionBackend, known_threshold: float = 0.35):
        self.backend = backend
        self.known_threshold = known_threshold
        self._lock = threading.Lock()
        self._ids: list[int] = []
        self._names: dict[int, str] = {}
        self._matrix: np.ndarray | None = None   # shape (N, 512)
        self._versions: dict[int, int] = {}
        self._last_auto_learn: dict[int, float] = {}  # identity_id -> ts of last auto-learned photo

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
            iid = item["identity_id"]
            # accept both the current plural payload and the old singular one, so an Odoo
            # module upgrade and a server upgrade don't have to land in lockstep.
            images_b64 = item.get("images_b64") or (
                [item["image_b64"]] if item.get("image_b64") else []
            )
            n_embedded = 0
            for image_b64 in images_b64:
                img = self._decode_image(image_b64)
                if img is None:
                    continue
                emb = self.backend.embed_one(img)
                if emb is None:
                    continue
                ids.append(iid)  # same identity_id repeated once per usable reference photo
                rows.append(emb)
                n_embedded += 1
            if n_embedded == 0:
                log.info("no usable face found in any reference photo for identity %s", iid)
                continue
            names[iid] = item.get("name", str(iid))
            versions[iid] = item.get("embedding_version", 0)

        with self._lock:
            self._ids = ids
            self._names = names
            self._versions = versions
            self._matrix = np.vstack(rows).astype(np.float32) if rows else None
        log.info("gallery synced: %d identities, %d reference photos embedded",
                 len(set(ids)), len(ids))
        return len(set(ids))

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

    # ---- background auto-learn cooldown (shared across all camera pipelines) -------
    def should_auto_learn(self, identity_id: int, cooldown_s: float, ts: float | None = None) -> bool:
        ts = ts or time.time()
        with self._lock:
            last = self._last_auto_learn.get(identity_id, 0.0)
            return (ts - last) >= cooldown_s

    def note_auto_learn(self, identity_id: int, ts: float | None = None) -> None:
        with self._lock:
            self._last_auto_learn[identity_id] = ts or time.time()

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
