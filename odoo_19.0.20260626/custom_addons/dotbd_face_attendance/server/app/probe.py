"""Quick RTSP probe used by the 'Test Connection' button (Odoo -> server -> ffprobe)."""
from __future__ import annotations

import json
import subprocess


def probe_rtsp(cam, timeout: int = 20) -> dict:
    """Run ffprobe on a CameraConfig's stream. Returns {ok, codec, width, height, fps} or
    {ok: False, error}."""
    try:
        proc = subprocess.run(
            [
                "ffprobe", "-v", "error", "-rtsp_transport", "tcp",
                "-select_streams", "v:0",
                "-show_entries", "stream=codec_name,width,height,avg_frame_rate",
                "-of", "json", cam.rtsp_url,
            ],
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timed out connecting to the camera"}
    except Exception as exc:  # pragma: no cover - defensive
        return {"ok": False, "error": str(exc)}

    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()
        msg = err[-1] if err else "connection/auth failed"
        return {"ok": False, "error": msg}
    try:
        stream = (json.loads(proc.stdout).get("streams") or [{}])[0]
    except (ValueError, IndexError):
        return {"ok": False, "error": "no video stream found"}
    num, _, den = (stream.get("avg_frame_rate") or "0/1").partition("/")
    fps = round(int(num) / int(den)) if den and int(den) else 0
    return {
        "ok": True,
        "codec": stream.get("codec_name"),
        "width": stream.get("width"),
        "height": stream.get("height"),
        "fps": fps,
    }
