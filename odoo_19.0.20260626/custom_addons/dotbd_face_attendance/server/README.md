# Face Attendance — server app

Standalone service. Pulls RTSP, serves a live MJPEG feed, buffers events to SQLite, and
posts heartbeats/events to Odoo. **Phase 1 = skeleton** (no face recognition yet).

## Layout
```
server/
├── run.py                 # entrypoint
├── config.example.yaml    # copy to config.yaml
├── .env.example           # copy to .env (secrets: cam passwords, API key)
├── requirements.txt
├── app/
│   ├── config.py          # YAML + env loader (secrets from env only)
│   ├── logging_setup.py
│   ├── camera.py          # CameraWorker: ffmpeg RTSP -> latest JPEG, reconnect/backoff
│   ├── queue_store.py     # SQLite offline queue
│   ├── odoo_client.py     # REST push to Odoo (/face_attendance/api/*)
│   ├── supervisor.py      # owns workers + heartbeat + queue flush
│   └── api.py             # FastAPI: / , /health, /cameras, /live/<cam>
├── systemd/face-attendance.service
└── data/                  # sqlite + snapshots (git-ignored)
```

## Run (dev)
```bash
cd server
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml      # edit cameras
cp .env.example .env                     # set CAM*_PASS, FACE_API_KEY
python run.py
```
Open **http://localhost:8899/** for the live grid, or:
- `GET /health` — server + per-camera status + queue depth
- `GET /cameras` — camera list/status
- `GET /live/<cam_id>` — MJPEG stream for one camera

## Cameras come from Odoo (dynamic)
Do **not** list cameras in `config.yaml`. Configure them in the Odoo module
(Face Attendance → Cameras): host, port, user, password, channel, subtype, role, mode. The
server pulls `GET /cameras` from Odoo every `server.camera_sync_interval_s` (and on demand via
`POST /api/sync`) and connects/disconnects workers automatically. The `cameras:` list in
`config.yaml` is only a fallback when Odoo is unreachable at first start.

Control endpoints the Odoo module calls on this server:
- `POST /api/camera/test` — ffprobe a stream for the "Test Connection" button.
- `POST /api/sync` — re-pull the camera list now.
- `GET /health` — reachability + running cameras.

## Recognition (Phase 3)
Set `recognition.enabled: true` in `config.yaml` (needs the Python 3.12 venv + `insightface`,
`onnxruntime`, `opencv-python-headless`). First run downloads buffalo_l (~330 MB) to
`recognition.model_root`. Modules live in `app/recognition/` (backend, gallery, motion,
decision, pipeline, runner, manager).

## Notes
- Needs `ffmpeg` on PATH (decode + Test Connection probe).
- Tolerates Odoo being down: heartbeats/events queue in SQLite and retry.
- Secrets (API key) come from env; camera passwords come from Odoo, never `config.yaml`.
- Tests: `python -m tests.test_decision`, `test_retention`, `test_inference` (from `server/`).
