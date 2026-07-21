"""Event video recording.

When an event fires (attendance check-in/out, an unknown face, or motion), a short clip is
built from the camera worker's in-memory JPEG history (pre-roll) plus the frames that arrive
during the post-roll window, encoded to MP4 with ffmpeg, saved on the server and pushed to
Odoo (as a `clip` event → face.recording) so it shows up in the record's chatter.

No second RTSP connection is opened — clips are assembled from the frames the worker already
decodes, so recording is cheap and includes footage from *before* the trigger.
"""
from __future__ import annotations

import base64
import logging
import os
import subprocess
import threading
import time

log = logging.getLogger("recognition.recorder")


class ClipRecorder:
    def __init__(self, recording_cfg, queue, clips_dir: str = "./data/clips", media_cfg=None):
        self.cfg = recording_cfg
        self.queue = queue
        self.clips_dir = clips_dir
        self.media_cfg = media_cfg
        os.makedirs(self.clips_dir, exist_ok=True)
        self._active: dict[str, float] = {}   # cam_key -> time a clip finishes (cooldown)
        self._lock = threading.Lock()

    def trigger(self, worker, reason: str, ts: float | None = None) -> None:
        """Request a clip for this camera. Debounced: ignored if one is already recording
        (or within the cooldown) for the same camera."""
        if not self.cfg.enabled:
            return
        ts = ts or time.time()
        cam_key = worker.cam.id
        with self._lock:
            busy_until = self._active.get(cam_key, 0.0)
            if ts < busy_until:
                return  # a clip is already covering this moment
            self._active[cam_key] = ts + self.cfg.seconds + self.cfg.cooldown_s
        threading.Thread(
            target=self._record, args=(worker, reason, ts),
            name=f"clip-{cam_key}", daemon=True,
        ).start()
        log.info("cam %s: recording %ss clip (reason=%s)", cam_key, self.cfg.seconds, reason)

    def _record(self, worker, reason: str, trigger_ts: float) -> None:
        cam_key = worker.cam.id
        try:
            # wait for the post-roll frames to arrive, then slice pre-roll + post-roll.
            time.sleep(self.cfg.seconds + 0.3)
            t0 = trigger_ts - self.cfg.pre_seconds
            t1 = trigger_ts + self.cfg.seconds
            frames = worker.history_slice(t0, t1)
            if len(frames) < 2:
                log.warning("cam %s: not enough buffered frames for a clip (%d)", cam_key, len(frames))
                return
            span = max(0.5, frames[-1][0] - frames[0][0])
            fps = max(1, min(30, round(len(frames) / span)))
            fname = f"{cam_key}_{time.strftime('%Y%m%d-%H%M%S', time.localtime(trigger_ts))}_{reason}.mp4"
            path = os.path.join(self.clips_dir, fname)
            if not self._encode(frames, fps, path):
                return
            self._enqueue(cam_key, reason, trigger_ts, round(span, 1), path, fname)
        except Exception:
            log.exception("cam %s: clip recording failed", cam_key)

    def _encode(self, frames, fps: int, path: str) -> bool:
        proc = subprocess.Popen(
            [
                "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
                "-f", "image2pipe", "-r", str(fps), "-vcodec", "mjpeg", "-i", "-",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
                "-movflags", "+faststart", path,
            ],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            assert proc.stdin is not None
            for _ts, jpeg in frames:
                proc.stdin.write(jpeg)
            proc.stdin.close()
            proc.wait(timeout=60)
        except Exception:
            log.exception("ffmpeg encode failed for %s", path)
            try:
                proc.kill()
            except Exception:
                pass
            return False
        return proc.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 0

    def _enqueue(self, cam_key, reason, ts, duration_s, path, fname) -> None:
        size_mb = os.path.getsize(path) / (1024 * 1024)
        payload = {
            "camera": cam_key, "ts": _fmt(ts), "reason": reason,
            "duration_s": duration_s, "filename": fname,
            "event_uid": f"clip-{cam_key}-{int(ts * 1000)}",
        }
        upload = self.media_cfg is None or self.media_cfg.upload_enabled
        mode = "upload"
        if upload:
            if size_mb > self.cfg.max_upload_mb:
                log.warning("cam %s: clip %.1fMB exceeds max_upload_mb (%.1f); kept on server "
                            "only at %s", cam_key, size_mb, self.cfg.max_upload_mb, path)
                return
            with open(path, "rb") as fh:
                payload["video_b64"] = base64.b64encode(fh.read()).decode()
        else:
            mode = "link"  # file already on disk at `path` — Odoo builds a signed URL from
                            # `filename` (no bytes sent over HTTP at all)
        self.queue.enqueue("clip", {"events": [payload]})
        log.info("cam %s: clip queued (%.1fMB, %ss, %s, mode=%s)",
                 cam_key, size_mb, duration_s, reason, mode)


def _fmt(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts))
