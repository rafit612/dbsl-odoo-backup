"""Shared JPEG-frames -> MP4 encoder. Used by both the automatic event recorder
(recognition/recorder.py) and the manual Record button (manual_recorder.py) — same ffmpeg
image2pipe pipeline, just different callers/triggers.
"""
from __future__ import annotations

import logging
import os
import subprocess

log = logging.getLogger("frame_encode")


def encode_frames_to_mp4(frames: list[tuple[float, bytes]], fps: int, path: str) -> bool:
    """frames: list of (ts, jpeg_bytes), already time-ordered. Returns True on success."""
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
        proc.wait(timeout=120)
    except Exception:
        log.exception("ffmpeg encode failed for %s", path)
        try:
            proc.kill()
        except Exception:
            pass
        return False
    return proc.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 0


def fps_for(frames: list[tuple[float, bytes]]) -> int:
    if len(frames) < 2:
        return 6
    span = max(0.5, frames[-1][0] - frames[0][0])
    return max(1, min(30, round(len(frames) / span)))
