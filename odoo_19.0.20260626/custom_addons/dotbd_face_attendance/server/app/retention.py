"""Server-side storage-cap recycling (ring buffer) + local cache purge.

Keeps a snapshot/clip directory under a disk quota by deleting the OLDEST files first when
usage crosses a high-water mark, down to a low-water mark — so new captures always have room,
exactly like an NVR overwriting its oldest footage. Also age-purges local files and the
already-sent rows of the SQLite queue.
"""
from __future__ import annotations

import logging
import os
import threading
import time

log = logging.getLogger("retention")


class StorageManager:
    def __init__(self, cfg: dict, queue=None):
        r = (cfg or {}).get("retention", {}) if cfg else {}
        self.snapshot_dir = r.get("snapshot_dir", "./data/snapshots")
        self.quota_bytes = int(r.get("quota_mb", 2048)) * 1024 * 1024
        self.high_water = max(1, min(100, int(r.get("high_water_pct", 80)))) / 100.0
        self.low_water = max(1, min(99, int(r.get("low_water_pct", 60)))) / 100.0
        self.max_age_days = float(r.get("snapshot_max_age_days", 0) or 0)
        self.queue = queue
        self.interval = float(r.get("check_interval_s", 60))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self):
        os.makedirs(self.snapshot_dir, exist_ok=True)
        self._thread = threading.Thread(target=self._run, name="retention", daemon=True)
        self._thread.start()
        log.info("storage manager: dir=%s quota=%dMB high=%.0f%% low=%.0f%%",
                 self.snapshot_dir, self.quota_bytes // (1024 * 1024),
                 self.high_water * 100, self.low_water * 100)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self):
        while not self._stop.is_set():
            try:
                self.sweep_once()
            except Exception as exc:  # pragma: no cover - defensive
                log.warning("retention sweep error: %s", exc)
            self._stop.wait(self.interval)

    # ---- one pass (unit-testable) ----------------------------------
    def sweep_once(self) -> dict:
        removed_age = self._purge_by_age()
        removed_cap, reclaimed = self._recycle_to_quota()
        if self.queue is not None:
            self.queue.purge_sent(older_than_days=1)
        return {"removed_age": removed_age, "removed_cap": removed_cap,
                "reclaimed_bytes": reclaimed}

    def _list_files(self) -> list[tuple[str, float, int]]:
        out = []
        for name in os.listdir(self.snapshot_dir):
            path = os.path.join(self.snapshot_dir, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            if os.path.isfile(path):
                out.append((path, st.st_mtime, st.st_size))
        return out

    def _purge_by_age(self) -> int:
        if self.max_age_days <= 0:
            return 0
        cutoff = time.time() - self.max_age_days * 86400
        removed = 0
        for path, mtime, _ in self._list_files():
            if mtime < cutoff:
                try:
                    os.remove(path)
                    removed += 1
                except OSError:
                    pass
        return removed

    def _recycle_to_quota(self) -> tuple[int, int]:
        files = self._list_files()
        total = sum(sz for _, _, sz in files)
        if total <= self.quota_bytes * self.high_water:
            return 0, 0
        target = self.quota_bytes * self.low_water
        files.sort(key=lambda f: f[1])   # oldest first
        removed, reclaimed = 0, 0
        for path, _, size in files:
            if total <= target:
                break
            try:
                os.remove(path)
                total -= size
                reclaimed += size
                removed += 1
            except OSError:
                pass
        if removed:
            log.info("recycled %d oldest snapshot(s), reclaimed %.1f MB",
                     removed, reclaimed / (1024 * 1024))
        return removed, reclaimed
