"""Supervisor: dynamically syncs cameras from Odoo, owns workers, heartbeat, retention.

Cameras are NOT static config anymore — they are pulled from Odoo (`GET /cameras`) and the
worker set is reconciled on an interval. Add/enable/disable a camera in Odoo and the server
picks it up automatically. A static `cameras:` list in config.yaml is used only as a fallback
when Odoo is unreachable at first start (dev convenience).
"""
from __future__ import annotations

import logging
import threading
import time

from .camera import CameraWorker
from .config import CameraConfig
from .odoo_client import OdooClient
from .queue_store import QueueStore
from .retention import StorageManager

log = logging.getLogger("supervisor")


class Supervisor:
    def __init__(self, config):
        self.config = config
        self.workers: dict[str, CameraWorker] = {}
        self._signatures: dict[str, tuple] = {}
        self.queue = QueueStore(config.storage.get("sqlite_path", "./data/queue.sqlite"))
        self.odoo = OdooClient(config.odoo)
        self._stop = threading.Event()
        self._hb_thread: threading.Thread | None = None
        self._sync_thread: threading.Thread | None = None
        self._sync_lock = threading.Lock()
        self._started_at = time.time()
        self._recog = None          # RecognitionManager, if enabled
        self._storage = StorageManager(config.storage, queue=self.queue)
        self._paused = False
        from .metrics import Metrics
        self.metrics = Metrics(disk_path=config.storage.get("sqlite_path", ".") or ".")

        # Event video recording runs at the supervisor level so it works WITH or WITHOUT face
        # recognition. One shared ClipRecorder is used by both the recording manager (motion)
        # and, when enabled, the recognition pipeline (attendance/unknown) — its per-camera
        # debounce keeps the two from producing duplicate clips.
        import os
        from .recognition.recorder import ClipRecorder
        from .recording_manager import RecordingManager
        clips_dir = os.path.join(
            os.path.dirname(config.storage.get("sqlite_path", "./data/queue.sqlite")) or ".",
            "clips",
        )
        self.recorder = ClipRecorder(config.recording, self.queue, clips_dir=clips_dir)
        self.recording_mgr = RecordingManager(config, self.recorder)

    def start(self) -> None:
        if getattr(self.config, "recognition", None) and self.config.recognition.enabled:
            self._start_recognition()
        self._storage.start()
        self.sync_settings()         # pull feature config (recording etc.) from Odoo
        self.sync_cameras()          # initial pull from Odoo (fallback to static config)
        self._sync_thread = threading.Thread(target=self._sync_loop, name="cam-sync", daemon=True)
        self._sync_thread.start()
        self._hb_thread = threading.Thread(target=self._heartbeat_loop, name="heartbeat", daemon=True)
        self._hb_thread.start()

    def _start_recognition(self) -> None:
        try:
            from .recognition.manager import RecognitionManager
        except Exception as exc:  # ML deps missing
            log.warning("recognition enabled but deps unavailable (%s) — running feed-only", exc)
            return
        self._recog = RecognitionManager(self.config, self.queue, self.odoo,
                                         recorder=self.recorder)
        self._recog.start()

    def stop(self) -> None:
        self._stop.set()
        if self._recog:
            self._recog.stop()
        self.recording_mgr.stop()
        self._storage.stop()
        for worker in list(self.workers.values()):
            worker.stop()
        for t in (self._sync_thread, self._hb_thread):
            if t:
                t.join(timeout=3)

    # ---- pause / resume (control from Odoo) ------------------------
    def pause(self) -> None:
        """Stop processing (disconnect cameras + recognition) but keep the API/heartbeat alive."""
        self._paused = True
        for cam_id in list(self.workers):
            self._remove_worker(cam_id)
        log.info("supervisor PAUSED (cameras stopped)")

    def resume(self) -> None:
        self._paused = False
        n = self.sync_cameras()
        log.info("supervisor RESUMED (%d camera(s))", n)

    @property
    def paused(self) -> bool:
        return self._paused

    # ---- dynamic camera reconciliation -----------------------------
    def sync_cameras(self) -> int:
        """Reconcile running workers with the camera list from Odoo. Returns desired count."""
        if self._paused:
            return 0
        with self._sync_lock:
            payload = self.odoo.get_cameras()
            if payload is None:
                # Odoo unreachable: on first start fall back to static config; else keep as-is.
                if not self.workers and self.config.cameras:
                    desired = {c.id: c for c in self.config.enabled_cameras}
                    log.info("Odoo unreachable — using %d static fallback camera(s)", len(desired))
                else:
                    return len(self.workers)
            else:
                desired = {}
                for d in payload:
                    cam = CameraConfig.from_dict(d)
                    if cam.enabled and cam.host:
                        desired[cam.id] = cam

            # remove workers no longer desired (or now disabled/changed)
            for cam_id in list(self.workers):
                if cam_id not in desired or desired[cam_id].signature() != self._signatures.get(cam_id):
                    self._remove_worker(cam_id)

            # add/(re)start desired workers
            for cam_id, cam in desired.items():
                if cam_id not in self.workers:
                    self._add_worker(cam)
            return len(desired)

    # ---- settings (recording etc. configured in Odoo) --------------
    def sync_settings(self) -> None:
        """Pull feature settings from Odoo and apply the ones we can change live (recording)."""
        rec = getattr(self.config, "recording", None)
        if rec is None:
            return
        data = self.odoo.get_settings()
        if not data:
            return
        r = data.get("recording") or {}
        old_history = rec.history_s
        if "enabled" in r:
            rec.enabled = bool(r["enabled"])
        if "motion_trigger" in r:
            rec.motion_trigger = bool(r["motion_trigger"])
        if "seconds" in r:
            rec.seconds = int(r["seconds"])
        rec.clamp()
        # re-size the per-camera pre-roll buffers if the clip length / on-off changed
        if rec.history_s != old_history:
            for w in self.workers.values():
                w.record_history_s = rec.history_s
        self.recording_mgr.set_enabled(rec.enabled)
        log.info("settings applied: recording enabled=%s motion=%s seconds=%s",
                 rec.enabled, rec.motion_trigger, rec.seconds)

    def _add_worker(self, cam: CameraConfig) -> None:
        worker = CameraWorker(cam, fps=self.config.server.live_fps)
        worker.record_history_s = self.config.recording.history_s
        worker.start()
        self.workers[cam.id] = worker
        self._signatures[cam.id] = cam.signature()
        self.recording_mgr.attach(worker)
        if self._recog:
            self._recog.attach_camera(worker)
        log.info("camera added: %s (%s @ %s)", cam.id, cam.name, cam.host)

    def _remove_worker(self, cam_id: str) -> None:
        self.recording_mgr.detach(cam_id)
        if self._recog:
            self._recog.detach_camera(cam_id)
        worker = self.workers.pop(cam_id, None)
        self._signatures.pop(cam_id, None)
        if worker:
            worker.stop()
        log.info("camera removed: %s", cam_id)

    def _sync_loop(self) -> None:
        interval = max(10, self.config.server.camera_sync_interval_s)
        while not self._stop.is_set():
            self._stop.wait(interval)
            if self._stop.is_set():
                break
            try:
                self.sync_settings()
                self.sync_cameras()
            except Exception as exc:  # pragma: no cover - defensive
                log.warning("camera sync error: %s", exc)

    # ---- heartbeat -------------------------------------------------
    def _heartbeat_loop(self) -> None:
        interval = max(5, self.config.odoo.heartbeat_interval)
        last_purge = 0.0
        while not self._stop.is_set():
            payload = {
                "server_name": self.config.server.name,
                "uptime_s": round(time.time() - self._started_at, 1),
                "paused": self._paused,
                "cameras": [w.status() for w in self.workers.values()],
                "queue": self.queue.stats(),
                "metrics": self.metrics.collect(),
                "ts": time.time(),
            }
            ok = self.odoo.heartbeat(payload)
            if ok:
                self.odoo.flush_queue(self.queue)
            else:
                log.debug("heartbeat: Odoo unreachable (will retry)")
            now = time.time()
            if now - last_purge > 3600:
                removed = self.queue.purge_sent(older_than_days=1)
                if removed:
                    log.info("queue purge: removed %d sent rows", removed)
                last_purge = now
            self._stop.wait(interval)

    # ---- used by the API layer -------------------------------------
    def health(self) -> dict:
        return {
            "server": self.config.server.name,
            "uptime_s": round(time.time() - self._started_at, 1),
            "paused": self._paused,
            "cameras": [w.status() for w in self.workers.values()],
            "queue": self.queue.stats(),
            "metrics": self.metrics.collect(),
        }

    def worker(self, cam_id: str):
        return self.workers.get(cam_id)
