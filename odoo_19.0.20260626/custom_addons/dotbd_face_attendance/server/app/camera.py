"""CameraWorker: pulls an RTSP stream via ffmpeg and keeps the latest JPEG frame.

Decodes each camera ONCE and shares the latest frame with all live-feed viewers and the
recognition pipeline.

Video quality is controlled per camera (cam.quality: high/medium/low/custom/auto):
  - high   -> main stream (subtype 0), best JPEG quality, up to 15fps
  - medium -> substream (subtype 1), balanced JPEG quality (this was the old fixed default)
  - low    -> substream, lower JPEG quality + fps — for constrained links
  - custom -> uses the camera's own subtype/jpeg_quality fields exactly
  - auto   -> starts at 'medium'; on repeated CONNECT FAILURES it steps down toward 'low'
              (a real signal that the link/camera can't sustain the current quality), and
              steps back up after a sustained clean run. This is a coarse, honest adaptation
              — not per-frame bitrate shaping (that needs WebRTC, see PLAN Phase 6).
"""
from __future__ import annotations

import collections
import logging
import subprocess
import threading
import time

log = logging.getLogger("camera")

_SOI = b"\xff\xd8"  # JPEG start-of-image
_EOI = b"\xff\xd9"  # JPEG end-of-image

# level -> (subtype, ffmpeg -q:v [2=best..31=worst], fps)
_QUALITY_LEVELS = {
    "high": (0, 4, 15),
    "medium": (1, 6, 12),
    "low": (1, 20, 6),
}
_AUTO_LADDER = ["medium", "low"]  # auto only ever settles between these two by default
_DOWNGRADE_AFTER_FAILURES = 2
_UPGRADE_AFTER_CLEAN_S = 300  # 5 minutes of stability before trying a higher level again


class CameraWorker:
    def __init__(self, cam, fps: int = 12):
        self.cam = cam
        self.fps = max(1, fps)  # fallback fps, used only if a level's fps isn't set
        self._proc: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._latest: bytes | None = None
        self._last_frame_ts: float = 0.0
        self._connected = False
        self._annotated: bytes | None = None
        self._annotated_ts: float = 0.0

        # rolling frame history for event video recording (pre-roll). Only populated when
        # record_history_s > 0 (set by the supervisor from the recording config), so a
        # feed-only deployment pays no memory cost.
        self.record_history_s: float = 0.0
        self._history: collections.deque = collections.deque()

        self._consecutive_failures = 0
        self._clean_since: float = 0.0
        self._auto_idx = 0  # index into _AUTO_LADDER when cam.quality == 'auto'
        self._active_level = "medium"

    # ---- lifecycle -------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=f"cam-{self.cam.id}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._kill_proc()
        if self._thread:
            self._thread.join(timeout=3)

    def _kill_proc(self) -> None:
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.kill()
            except Exception:
                pass
        self._proc = None

    # ---- quality resolution -----------------------------------------
    def _resolve_stream_params(self) -> tuple[int, int, int]:
        """Returns (subtype, jpeg_q, fps) for the current connection attempt."""
        quality = getattr(self.cam, "quality", "auto") or "auto"
        if quality == "custom":
            q = getattr(self.cam, "jpeg_quality", None) or 6
            return self.cam.subtype, q, self.fps
        if quality in _QUALITY_LEVELS:
            self._active_level = quality
            return _QUALITY_LEVELS[quality]
        # auto
        level = _AUTO_LADDER[self._auto_idx]
        self._active_level = level
        return _QUALITY_LEVELS[level]

    def _note_connect_result(self, ok: bool) -> None:
        quality = getattr(self.cam, "quality", "auto") or "auto"
        if quality != "auto":
            return
        if ok:
            self._consecutive_failures = 0
            if self._clean_since == 0.0:
                self._clean_since = time.time()
            elif (self._auto_idx > 0
                  and time.time() - self._clean_since > _UPGRADE_AFTER_CLEAN_S):
                self._auto_idx -= 1  # try a better level again
                self._clean_since = time.time()
                log.info("cam %s auto-quality: upgrading to %s after stable run",
                         self.cam.id, _AUTO_LADDER[self._auto_idx])
        else:
            self._clean_since = 0.0
            self._consecutive_failures += 1
            if (self._consecutive_failures >= _DOWNGRADE_AFTER_FAILURES
                    and self._auto_idx < len(_AUTO_LADDER) - 1):
                self._auto_idx += 1
                self._consecutive_failures = 0
                log.warning("cam %s auto-quality: downgrading to %s after repeated failures",
                            self.cam.id, _AUTO_LADDER[self._auto_idx])

    # ---- reconnect loop --------------------------------------------
    def _run(self) -> None:
        backoff = 1
        while not self._stop.is_set():
            ok = False
            try:
                self._connect_and_read()
                ok = True
                backoff = 1  # reset after a clean run
            except Exception as exc:  # pragma: no cover - defensive
                log.warning("cam %s error: %s", self.cam.id, exc)
            finally:
                self._connected = False
                self._kill_proc()
                self._note_connect_result(ok)
            if self._stop.is_set():
                break
            log.info("cam %s reconnecting in %ss (quality=%s)", self.cam.id, backoff,
                     self._active_level)
            self._stop.wait(backoff)
            backoff = min(backoff * 2, 30)

    def _connect_and_read(self) -> None:
        subtype, jpeg_q, fps = self._resolve_stream_params()
        url = self.cam.rtsp_url_for(subtype) if hasattr(self.cam, "rtsp_url_for") else self.cam.rtsp_url
        safe = self.cam.safe_url_for(subtype) if hasattr(self.cam, "safe_url_for") else self.cam.safe_url()
        log.info("cam %s connecting (%s, subtype=%s, q=%s, fps=%s): %s",
                 self.cam.id, self._active_level, subtype, jpeg_q, fps, safe)
        self._proc = subprocess.Popen(
            [
                "ffmpeg", "-nostdin", "-loglevel", "error",
                "-rtsp_transport", "tcp",
                "-i", url,
                "-f", "image2pipe", "-vcodec", "mjpeg",
                "-q:v", str(jpeg_q), "-r", str(fps), "-an", "-",
            ],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
        )
        buf = bytearray()
        assert self._proc.stdout is not None
        while not self._stop.is_set():
            chunk = self._proc.stdout.read(65536)
            if not chunk:
                raise ConnectionError("ffmpeg stream ended")
            buf.extend(chunk)
            # extract complete JPEG frames (SOI..EOI)
            while True:
                start = buf.find(_SOI)
                if start < 0:
                    break
                end = buf.find(_EOI, start + 2)
                if end < 0:
                    if start > 0:
                        del buf[:start]  # drop junk before a start marker
                    break
                frame = bytes(buf[start:end + 2])
                del buf[:end + 2]
                self._set_frame(frame)

    def _set_frame(self, frame: bytes) -> None:
        now = time.time()
        with self._lock:
            self._latest = frame
            self._last_frame_ts = now
            self._connected = True
            if self.record_history_s > 0:
                self._history.append((now, frame))
                cutoff = now - self.record_history_s
                while self._history and self._history[0][0] < cutoff:
                    self._history.popleft()

    def history_slice(self, t0: float, t1: float) -> list[tuple[float, bytes]]:
        """Copy of buffered (ts, jpeg) frames with t0 <= ts <= t1 — used to build event clips."""
        with self._lock:
            return [(ts, f) for ts, f in self._history if t0 <= ts <= t1]

    # ---- accessors -------------------------------------------------
    def latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._latest

    def set_annotated_jpeg(self, frame: bytes) -> None:
        """Called by the recognition runner with a frame that has boxes/labels drawn on it."""
        with self._lock:
            self._annotated = frame
            self._annotated_ts = time.time()

    def annotated_jpeg(self) -> bytes | None:
        """Returns the last annotated frame if it's fresh (<3s old), else the plain frame."""
        with self._lock:
            if self._annotated and (time.time() - self._annotated_ts) < 3:
                return self._annotated
            return self._latest

    @property
    def online(self) -> bool:
        return self._connected and (time.time() - self._last_frame_ts) < 10

    def status(self) -> dict:
        return {
            "id": self.cam.id,
            "name": self.cam.name,
            "role": self.cam.role,
            "online": self.online,
            "quality": self._active_level,
            "last_frame_age_s": round(time.time() - self._last_frame_ts, 1) if self._last_frame_ts else None,
        }
