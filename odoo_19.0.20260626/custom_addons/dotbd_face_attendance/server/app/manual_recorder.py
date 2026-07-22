"""Manual "Record" button (Live View / Camera Wall) — open-ended recording, explicitly
started and stopped by the user, saved to a server-local folder ONLY. Unlike the automatic
event clips (recognition/recorder.py), this deliberately never touches the Odoo queue — no
face.recording row, no upload, no link posted anywhere. Odoo only ever learns the filename
back as an API response to show a toast; it doesn't store anything about it.
"""
from __future__ import annotations

import logging
import os
import time

from .frame_encode import encode_frames_to_mp4, fps_for

log = logging.getLogger("manual_recorder")


class ManualRecorder:
    def __init__(self, clips_dir: str = "./data/manual_clips"):
        self.clips_dir = clips_dir
        os.makedirs(self.clips_dir, exist_ok=True)

    def start(self, worker) -> dict:
        started = worker.start_manual_recording()
        if not started:
            return {"ok": False, "error": "already recording"}
        log.info("cam %s: manual recording started", worker.cam.id)
        return {"ok": True}

    def stop(self, worker) -> dict:
        frames = worker.stop_manual_recording()
        if len(frames) < 2:
            log.warning("cam %s: manual recording stopped with too few frames (%d)",
                       worker.cam.id, len(frames))
            return {"ok": False, "error": "recording too short (nothing captured)"}
        fps = fps_for(frames)
        duration_s = round(frames[-1][0] - frames[0][0], 1)
        fname = f"{worker.cam.id}_{time.strftime('%Y%m%d-%H%M%S')}_manual.mp4"
        path = os.path.join(self.clips_dir, fname)
        if not encode_frames_to_mp4(frames, fps, path):
            return {"ok": False, "error": "encode failed"}
        size_mb = round(os.path.getsize(path) / (1024 * 1024), 1)
        log.info("cam %s: manual recording saved %s (%.1fMB, %ss) — server-local only, "
                 "not sent to Odoo", worker.cam.id, fname, size_mb, duration_s)
        return {"ok": True, "filename": fname, "duration_s": duration_s, "size_mb": size_mb}
