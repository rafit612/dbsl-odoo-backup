"""FastAPI app: live MJPEG feed, health, camera list. Heavy work stays in workers."""
from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse

from . import media_store
from .config import AppConfig, CameraConfig
from .probe import probe_rtsp
from .supervisor import Supervisor

_BOUNDARY = "frameboundary"


def _resize_jpeg(jpeg: bytes, target_w: int) -> bytes | None:
    """Decode→resize→re-encode a JPEG to target width (for per-viewer preview quality)."""
    try:
        import cv2
        import numpy as np
        arr = np.frombuffer(jpeg, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None or img.shape[1] <= target_w:
            return None
        h = int(img.shape[0] * target_w / img.shape[1])
        small = cv2.resize(img, (target_w, h), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 75])
        return buf.tobytes() if ok else None
    except Exception:
        return None


def create_app(config: AppConfig) -> FastAPI:
    supervisor = Supervisor(config)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        supervisor.start()
        yield
        supervisor.stop()

    app = FastAPI(title="DotBD Face Attendance — server", lifespan=lifespan)

    @app.get("/health")
    def health():
        return JSONResponse(supervisor.health())

    @app.get("/cameras")
    def cameras():
        return JSONResponse([w.status() for w in supervisor.workers.values()])

    def _check_key(key: str | None):
        if not config.odoo.api_key or key != config.odoo.api_key:
            raise HTTPException(status_code=401, detail="unauthorized")

    @app.post("/api/camera/test")
    async def camera_test(request: Request, x_face_api_key: str | None = Header(default=None)):
        """Probe an RTSP stream for the Odoo 'Test Connection' button."""
        _check_key(x_face_api_key)
        body = await request.json()
        cam = CameraConfig.from_dict(body)
        if not cam.host:
            return JSONResponse({"ok": False, "error": "no host set"})
        return JSONResponse(probe_rtsp(cam))

    @app.post("/api/sync")
    def sync_now(x_face_api_key: str | None = Header(default=None)):
        """Force an immediate camera re-sync from Odoo (called after config changes)."""
        _check_key(x_face_api_key)
        n = supervisor.sync_cameras()
        return JSONResponse({"ok": True, "cameras": n})

    @app.post("/api/sync_gallery")
    def sync_gallery(x_face_api_key: str | None = Header(default=None)):
        """Force an immediate gallery re-pull from Odoo (enrolled faces added/removed).
        The gallery is fully rebuilt, so deletions in Odoo drop from the server here too."""
        _check_key(x_face_api_key)
        if supervisor._recog is None:
            return JSONResponse({"ok": False, "error": "recognition not enabled"})
        n = supervisor._recog.gallery.sync_from_odoo(supervisor.odoo)
        return JSONResponse({"ok": True, "identities": n})

    @app.post("/api/control")
    async def control(request: Request, x_face_api_key: str | None = Header(default=None)):
        """Start/stop processing from Odoo. actions: pause | resume | restart | shutdown."""
        _check_key(x_face_api_key)
        action = (await request.json()).get("action")
        if action == "pause":
            supervisor.pause()
            return JSONResponse({"ok": True, "paused": True})
        if action == "resume":
            supervisor.resume()
            return JSONResponse({"ok": True, "paused": False})
        if action in ("shutdown", "restart"):
            # exit the process shortly after replying; systemd (Restart=always) brings it back.
            import os
            import signal
            import threading
            threading.Timer(0.5, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
            return JSONResponse({"ok": True, "action": action,
                                 "note": "process exiting; systemd will restart it"})
        return JSONResponse({"ok": False, "error": f"unknown action {action}"}, status_code=400)

    @app.post("/api/camera/reconnect/{cam_id}")
    def camera_reconnect(cam_id: str, x_face_api_key: str | None = Header(default=None)):
        """Manual reconnect (Odoo 'Reconnect' button / camera wall icon): kill the current
        ffmpeg process for this camera and force an immediate retry."""
        _check_key(x_face_api_key)
        ok = supervisor.reconnect_camera(cam_id)
        if not ok:
            return JSONResponse({"ok": False, "error": "unknown camera"}, status_code=404)
        return JSONResponse({"ok": True})

    # ---- manual record (Live View / Camera Wall "Record" button) ---
    # Open-ended: started and stopped explicitly by the user, saved to a server-LOCAL folder
    # only — never uploaded, never sent to Odoo's queue, no face.recording row is ever
    # created for these. Odoo just relays the start/stop click and shows a toast.
    @app.post("/api/camera/record/start/{cam_id}")
    def manual_record_start(cam_id: str, x_face_api_key: str | None = Header(default=None)):
        _check_key(x_face_api_key)
        return JSONResponse(supervisor.start_manual_record(cam_id))

    @app.post("/api/camera/record/stop/{cam_id}")
    def manual_record_stop(cam_id: str, x_face_api_key: str | None = Header(default=None)):
        _check_key(x_face_api_key)
        return JSONResponse(supervisor.stop_manual_record(cam_id))

    # ---- audio listen (camera mic -> browser) -----------------------
    # A dedicated ffmpeg process per listener, extracting just the audio track from the SAME
    # RTSP source (verified via ffprobe: the main stream carries AAC) and transcoding to MP3
    # for universal browser <audio> support. Killed automatically when the listener
    # disconnects (Starlette closes the generator, which the `finally` block catches).
    @app.get("/audio/{cam_id}")
    def audio(cam_id: str):
        worker = supervisor.worker(cam_id)
        if worker is None:
            raise HTTPException(status_code=404, detail="unknown camera")
        import subprocess
        url = worker.cam.rtsp_url_for(0)  # main stream — substreams often carry no audio
        proc = subprocess.Popen(
            [
                "ffmpeg", "-nostdin", "-loglevel", "error",
                "-rtsp_transport", "tcp", "-timeout", "15000000", "-i", url,
                "-vn", "-acodec", "libmp3lame", "-b:a", "64k", "-f", "mp3", "-",
            ],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
        )

        def gen():
            try:
                while True:
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        break
                    yield chunk
            finally:
                try:
                    proc.kill()
                except Exception:
                    pass

        return StreamingResponse(gen(), media_type="audio/mpeg")

    # ---- media: link-mode file serving (clips + snapshots) ---------
    # Odoo never uploads/stores these bytes when media.upload_enabled is False (the default) —
    # it just builds this URL (signing with the same shared API key) and the browser downloads
    # directly from here. See app/media_store.py.
    @app.get("/media/clip/{filename}")
    def media_clip(filename: str, t: str = ""):
        if not media_store.verify(config.odoo.api_key, filename, t):
            raise HTTPException(status_code=403, detail="invalid or expired link")
        path = f"{supervisor.recorder.clips_dir.rstrip('/')}/{filename}"
        import os
        if not os.path.isfile(path):
            raise HTTPException(status_code=404, detail="not found")
        # inline (not attachment): opens/plays in the browser tab instead of force-downloading.
        # The browser's own video player still has a download button in its controls.
        return FileResponse(path, media_type="video/mp4", filename=filename,
                            content_disposition_type="inline")

    @app.get("/media/snapshot/{filename}")
    def media_snapshot(filename: str, t: str = ""):
        if not media_store.verify(config.odoo.api_key, filename, t):
            raise HTTPException(status_code=403, detail="invalid or expired link")
        path = f"{config.media.snapshot_dir.rstrip('/')}/{filename}"
        import os
        if not os.path.isfile(path):
            raise HTTPException(status_code=404, detail="not found")
        return FileResponse(path, media_type="image/jpeg", filename=filename,
                            content_disposition_type="inline")

    @app.get("/api/snapshot/{cam_id}")
    def snapshot(cam_id: str, x_face_api_key: str | None = Header(default=None)):
        """Return the current JPEG frame for a camera (used by the Odoo 'Capture' button)."""
        _check_key(x_face_api_key)
        worker = supervisor.worker(cam_id)
        frame = worker.latest_jpeg() if worker else None
        if not frame:
            raise HTTPException(status_code=404, detail="no frame")
        from fastapi.responses import Response
        return Response(content=frame, media_type="image/jpeg")

    # per-viewer preview downscale widths; 'auto'/'high' serve the frame untouched (cheap)
    _PREVIEW_WIDTHS = {"low": 480, "medium": 720}

    @app.get("/live/{cam_id}")
    def live(cam_id: str, boxes: bool = False, q: str = "auto"):
        """MJPEG stream.
        ?boxes=1 overlays face/person detection boxes (needs recognition enabled).
        ?q=low|medium downscales the served frames for this viewer only (auto/high = as-is).
        Downscale is per-request so one viewer on Low never degrades others or recognition."""
        worker = supervisor.worker(cam_id)
        if worker is None:
            raise HTTPException(status_code=404, detail="unknown camera")
        fps = max(1, config.server.live_fps)
        target_w = _PREVIEW_WIDTHS.get(q)

        def gen():
            interval = 1.0 / fps
            while True:
                frame = worker.annotated_jpeg() if boxes else worker.latest_jpeg()
                if frame:
                    if target_w:
                        frame = _resize_jpeg(frame, target_w) or frame
                    yield (
                        b"--" + _BOUNDARY.encode() + b"\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        b"Content-Length: " + str(len(frame)).encode() + b"\r\n\r\n"
                        + frame + b"\r\n"
                    )
                time.sleep(interval)

        return StreamingResponse(
            gen(), media_type=f"multipart/x-mixed-replace;boundary={_BOUNDARY}"
        )

    @app.get("/", response_class=HTMLResponse)
    def index():
        cards = "".join(
            f'<div class=cam><h2>{w.cam.name} <small>({w.cam.role} · {w.status()["quality"]})</small></h2>'
            f'<img src="/live/{w.cam.id}?boxes=1"></div>'
            for w in supervisor.workers.values()
        )
        return f"""<!doctype html><html><head><meta charset=utf-8>
<title>Face Attendance — live</title><style>
body{{background:#111;color:#eee;font-family:system-ui;margin:0;padding:16px}}
h1{{font-size:18px}} .grid{{display:flex;flex-wrap:wrap;gap:16px}}
.cam{{background:#000;border-radius:8px;overflow:hidden}}
.cam h2{{font-size:14px;margin:0;padding:8px 12px;background:#222}}
img{{display:block;width:640px;max-width:100%;background:#000}}</style></head>
<body><h1>DotBD Face Attendance — live feed</h1>
<p style="color:#9ca3af;font-size:13px">Green = known · Red = unknown · Yellow = person.
Needs recognition.enabled=true in config.yaml.</p>
<div class=grid>{cards}</div></body></html>"""

    return app
