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
        self.recorder = ClipRecorder(config.recording, self.queue, clips_dir=clips_dir,
                                     media_cfg=config.media)
        self.recording_mgr = RecordingManager(config, self.recorder)

        from .manual_recorder import ManualRecorder
        manual_clips_dir = os.path.join(
            os.path.dirname(config.storage.get("sqlite_path", "./data/queue.sqlite")) or ".",
            "manual_clips",
        )
        self.manual_recorder = ManualRecorder(clips_dir=manual_clips_dir)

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

        media = getattr(self.config, "media", None)
        if media is not None:
            m = data.get("media") or {}
            if "upload_enabled" in m:
                media.upload_enabled = bool(m["upload_enabled"])

        rc = getattr(self.config, "recognition", None)
        restart_reasons = []
        if rc is not None:
            from .autotune import apply_cpu_threads, apply_gpu_vendor, apply_live_preset
            perf = data.get("performance") or {}
            if "preset" in perf:
                apply_live_preset(rc, perf["preset"])
            if "gpu_vendor" in perf and perf["gpu_vendor"] != rc.gpu_vendor:
                changed = apply_gpu_vendor(rc, perf["gpu_vendor"])
                if changed:
                    restart_reasons.append(f"gpu_vendor→{perf['gpu_vendor']}")
                else:
                    # the MODE label changed (e.g. auto -> hybrid) even though the resolved
                    # provider happened to end up the same, so no restart is needed — but the
                    # new mode must still land on disk, or a plain process restart later would
                    # reload the stale label and skip re-running hybrid's benchmark.
                    self._persist_hardware_settings(rc)
            if "cpu_threads" in perf and perf["cpu_threads"] != rc.cpu_threads:
                old_threads = rc.intra_threads
                colocated = getattr(self.config.optimize, "colocated", "no") == "yes" if \
                    getattr(self.config, "optimize", None) else False
                new_threads = apply_cpu_threads(rc, perf["cpu_threads"], colocated=colocated)
                if new_threads != old_threads:
                    restart_reasons.append(f"cpu_threads→{perf['cpu_threads']}({new_threads})")
            al = data.get("auto_learn") or {}
            if "enabled" in al:
                rc.auto_learn = bool(al["enabled"])

        msg = (f"settings applied: recording enabled={rec.enabled} motion={rec.motion_trigger} "
               f"seconds={rec.seconds} media_upload={media.upload_enabled if media else 'n/a'}")
        if rc is not None:
            msg += (f" target_fps={rc.target_fps} detect_every={rc.detect_every} "
                    f"gpu_vendor={rc.gpu_vendor} threads={rc.intra_threads} "
                    f"auto_learn={rc.auto_learn}")
        log.info(msg)

        if restart_reasons:
            self._persist_hardware_settings(rc)
            self.request_self_restart(", ".join(restart_reasons))

    def _persist_hardware_settings(self, rc) -> None:
        """Write the newly-resolved gpu_vendor/cpu_threads to config.yaml BEFORE restarting —
        otherwise the fresh process reloads the file's old defaults, sync_settings() detects
        the "change" all over again next cycle, and restarts in a loop forever."""
        config_path = getattr(self.config, "_config_path", None)
        if not config_path:
            log.warning("no config file path known — hardware settings won't survive restart "
                       "(Odoo will just re-apply and restart again next sync)")
            return
        try:
            import yaml
            with open(config_path) as fh:
                data = yaml.safe_load(fh) or {}
            data.setdefault("recognition", {})
            data["recognition"]["gpu_vendor"] = rc.gpu_vendor
            data["recognition"]["cpu_threads"] = rc.cpu_threads
            with open(config_path, "w") as fh:
                yaml.safe_dump(data, fh, sort_keys=False)
        except OSError as exc:
            log.warning("could not persist hardware settings to %s: %s", config_path, exc)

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
        odoo_ping_ms = None  # reported one cycle behind — see note below
        while not self._stop.is_set():
            payload = {
                "server_name": self.config.server.name,
                "uptime_s": round(time.time() - self._started_at, 1),
                "paused": self._paused,
                "cameras": [w.status() for w in self.workers.values()],
                "queue": self.queue.stats(),
                "metrics": self.metrics.collect(),
                "optimize": self._optimize_info(),
                # this server's own latency talking to Odoo. Necessarily one cycle stale — the
                # ping of THIS request can't be known before it's sent — but that's fine for a
                # dashboard number that only needs to be roughly current.
                "odoo_ping_ms": odoo_ping_ms,
                "ts": time.time(),
            }
            t0 = time.time()
            ok = self.odoo.heartbeat(payload)
            odoo_ping_ms = round((time.time() - t0) * 1000, 1) if ok else None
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
            "optimize": self._optimize_info(),
        }

    def _optimize_info(self) -> dict:
        opt = getattr(self.config, "optimize", None)
        if opt is None:
            return {}
        return {"summary": opt.summary, "tier": opt.tier, "auto": opt.auto,
                "profile": opt.profile, "preset": opt.preset}

    def worker(self, cam_id: str):
        return self.workers.get(cam_id)

    def request_self_restart(self, reason: str) -> None:
        """GPU vendor / CPU thread changes are baked into the ONNX session at load time, so
        they can only take effect on a fresh process — this exits the SAME way the Odoo
        Restart button does (a delayed SIGTERM). Under systemd (Restart=always) it comes back
        automatically; without it (e.g. a plain `python run.py` dev session), the process just
        exits and needs to be started again manually — same as any other restart here."""
        import os
        import signal
        import threading
        log.warning("hardware settings changed (%s) — restarting process to apply "
                   "(needs systemd Restart=always to come back on its own)", reason)
        threading.Timer(1.0, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()

    def reconnect_camera(self, cam_id: str) -> bool:
        """Manual reconnect (Odoo 'Reconnect' button): kill the current ffmpeg process for
        this camera and force an immediate retry, skipping the exponential backoff wait."""
        worker = self.workers.get(cam_id)
        if not worker:
            return False
        worker.force_reconnect()
        log.info("camera %s: manual reconnect requested", cam_id)
        return True

    # ---- manual record (Live View / Camera Wall "Record" button) ---
    def start_manual_record(self, cam_id: str) -> dict:
        worker = self.workers.get(cam_id)
        if not worker:
            return {"ok": False, "error": "unknown camera"}
        return self.manual_recorder.start(worker)

    def stop_manual_record(self, cam_id: str) -> dict:
        worker = self.workers.get(cam_id)
        if not worker:
            return {"ok": False, "error": "unknown camera"}
        return self.manual_recorder.stop(worker)
