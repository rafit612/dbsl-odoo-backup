# Architecture

## 1. High-level data flow

```
 ┌─────────┐   RTSP    ┌──────────────────────── SERVER APP (CPU) ───────────────────────┐
 │ Cameras │──────────▶│  ingest → detect → track → recognize → DECIDE → push            │
 │ Imou /  │  substream│    (OpenCV)  (InsightFace SCRFD)  (ByteTrack/Norfair)            │
 │ IP/DVR/ │           │                    │ArcFace embedding → cosine match             │
 │ NVR     │           │                    ▼                                             │
 └─────────┘           │            presence state machine + AttendanceDecider strategy   │
      ▲                │                    │                                             │
      │ live feed      │  local SQLite offline queue (survives Odoo downtime)             │
      │ (MJPEG/WebRTC) │                    │ REST push (API key)                         │
      └────────────────┼────────────────────┼─────────────────────────────────────────────┘
                       │                     ▼
                       │           ┌───────────────── ODOO 19 CE MODULE ─────────────────┐
                       │  iframe   │  /face_attendance/api/*  (token-auth controllers)    │
 Odoo user  ◀──────────┼───────────│  models: camera, identity, event, attendance, etc.   │
 watches feed          │           │  creates hr.attendance · unknown-visitor log · views │
                       └───────────│  serves enrolled people's reference images to server │
                                   └──────────────────────────────────────────────────────┘
```

**Server pulls** enrolled people + their photos from Odoo (periodic + on-demand).
**Server pushes** recognition events, attendance transitions, and unknown snapshots to Odoo.
**Odoo embeds** the server's live-feed URL in an iframe for on-demand viewing.

## 2. Server application

### Stack (CPU baseline, GPU-swappable)
- **Python 3.11**
- **OpenCV** — RTSP decode (TCP transport), frame grab from substream (640×480).
- **InsightFace** (`buffalo_l`: SCRFD detector + ArcFace embeddings) on **onnxruntime CPU**.
  Engine is behind a `RecognitionBackend` interface so onnxruntime-gpu / TensorRT can drop in later.
- **Tracker** — ByteTrack or Norfair, to keep a stable `track_id` per person across frames so we
  recognize a face **once per track** (cheap) instead of every frame.
- **FastAPI + uvicorn** — live-feed endpoints (MJPEG now, WebRTC later) + local control/health API.
- **SQLite** — local buffer / offline queue so nothing is lost when Odoo is unreachable.
- **systemd** unit — auto-start, restart on crash, per-camera worker processes.

### Pipeline per camera (worker process)
1. Open RTSP substream (TCP) via **ffmpeg** (not `cv2.VideoCapture`). Reconnect with backoff.
   *Rationale (cross-checked vs Frigate NVR): ffmpeg exposes far more decode/hw-accel options
   than OpenCV's VideoCapture and is more robust on flaky RTSP.*
2. **Motion gate (cheap, OpenCV):** compare frames for pixel change; only regions with motion
   proceed. This is the biggest CPU saver on a CPU-only box — most frames never reach the AI.
   (Directly adopted from Frigate's pipeline.)
3. On motion: run **face detection every N frames** (SCRFD), **track** in between.
4. For each *new* track: crop face → embedding → **cosine match** vs enrolled gallery.
   - `score ≥ known_threshold` → identity assigned to the track.
   - else → **unknown**: start an unknown-visitor record, save best snapshot(s).
5. Feed the track (identity, camera role, line-crossing direction, timestamps) into the
   **AttendanceDecider**; it emits `CHECK_IN` / `CHECK_OUT` / `IGNORE`.
6. Enqueue the resulting event → push to Odoo (retry from SQLite on failure).

**Decode once, two consumers:** one ffmpeg decode per camera feeds both (a) a raw-frame tap
for motion/recognition (numpy) and (b) the browser live feed — avoid re-decoding JPEG→numpy.

### OpenCV — where it is / isn't used (verified)
- **Not needed for Phase 1** (streaming). ffmpeg handles decode; matches Frigate's design.
- **Needed from Phase 3** for motion detection + frame/array handling — and it installs
  automatically: `opencv-python` is in **InsightFace's `install_requires`** (verified against
  `deepinsight/insightface` setup.py, along with `onnxruntime`, `numpy`, `scikit-image`).
  Note: insightface pulls `opencv-python` (with GUI libs); on a headless server prefer
  `opencv-python-headless` and let insightface use it, to avoid extra system deps.

### CPU budget notes
- Substream 640×480, detect ~5 fps, recognize once/track → a modern quad-core handles
  ~2–4 cameras. Scale out by running more worker processes / more servers.
- Model downloads (~300 MB) cached under `server/models/`.

## 3. The attendance decision — pluggable strategies

The core requirement: **check in on arrival, check out on leaving, do nothing while the
person merely moves around inside.** Support three modes, combinable, chosen per client:

| Mode | How it decides | Needs |
|------|----------------|-------|
| `PRESENCE_TIMEOUT` | First sighting today (or after absence > `exit_timeout`) = check-in. Continued sightings = ignore (cooldown). Not seen for `exit_timeout` mins = auto check-out. | 1 camera per area |
| `ENTRY_EXIT_CAMERA` | Sighting on a camera whose `role=entry` = check-in; `role=exit` = check-out. Cooldown prevents doubles. | 2 cameras/door |
| `LINE_CROSSING` | Single camera; direction of crossing a configured virtual line decides in vs out. | 1 camera + line config |

- Implemented as an `AttendanceDecider` interface with one class per mode + a
  `CompositeDecider` that layers them (e.g. line-crossing primary, presence-timeout as
  safety net for missed check-outs). Selected via `face.camera.decision_mode` and global settings.
- A shared **PresenceStateMachine** underlies all modes and enforces the "don't double
  check-in / ignore internal movement" rule: each identity has a state
  (`OUTSIDE`/`INSIDE`), `last_seen`, `last_camera`; transitions are debounced by `cooldown`.

## 4. Odoo module — models

| Model | Purpose | Key fields |
|-------|---------|-----------|
| `face.server` | Server connection + health | `base_url`, `api_key`, `state`, `last_heartbeat` |
| `face.camera` | Camera config | `name`, `rtsp_url`, `substream_url`, `role` (entry/exit/area), `decision_mode`, `line_config`, `location_id`, `active` |
| `face.identity` | Enrollment link | `employee_id`/`partner_id`, `kind` (employee/contact/resident/guest), `image_ids`, `embedding_version`, `active` |
| `face.recognition.event` | Raw event from server (audit) | `identity_id`, `camera_id`, `ts`, `direction`, `score`, `snapshot`, `track_id` |
| `face.attendance.event` | Decided check-in/out (audit) → drives `hr.attendance` | `identity_id`, `action`, `ts`, `hr_attendance_id`, `camera_id` |
| `face.unknown.visitor` | Unknown person | `first_seen`, `last_seen`, `snapshot_ids`, `track_summary`, `camera_id`, `resolved_identity_id` |
| `face.presence` | Current state mirror (optional, for dashboard) | `identity_id`, `state`, `last_seen`, `last_camera_id` |
| `face.retention.policy` | Retention/deletion config | `model_target`, `max_age` (1w/2w/30d/custom/never), `storage_quota_mb`, `high_water_pct`, `low_water_pct`, `camera_recycle` (bool), `active` |

- **Attendance** = standard `hr.attendance` (so it flows into existing HR/payroll, incl. the
  ZK suite). `face.attendance.event` keeps the audit trail + snapshot.
- Contacts/guests/residents are `res.partner`; `face.identity.kind` distinguishes them.

## 5. APIs

### Server → Odoo (REST controllers, API-key auth, `/face_attendance/api`)
- `POST /event/recognition` — batch recognition events (+ base64 snapshot).
- `POST /event/attendance` — decided check-in/out → Odoo creates `hr.attendance`.
- `POST /event/unknown` — unknown snapshots + track summary.
- `POST /heartbeat` — server/camera health.
- `GET /cameras` — the server pulls its camera list (host, creds, role, mode) from here.
- `GET /gallery` — enrolled identities + reference images for the embedding gallery.

### Odoo → Server (control plane, on the server app's own base_url)
- `POST /api/camera/test` — "Test Connection" button: server runs `ffprobe` and returns
  codec/resolution/fps (or the auth/timeout error).
- `POST /api/sync` — "Sync Cameras Now": server immediately re-pulls `/cameras` from Odoo.
- `GET /health` — "Test Connection" for the server record itself.

### Dynamic camera management (no static config)
Cameras are **configured in Odoo** (`face.camera`: host, port, user, password, channel,
subtype, path, role, decision mode, enabled). The server pulls `GET /cameras` on an interval
(and on demand via `/api/sync`) and **reconciles its worker set** — starting, stopping, or
restarting `CameraWorker`s (and their recognition pipelines) as records are added, enabled,
disabled, or changed. `config.yaml` cameras are only a dev fallback when Odoo is unreachable
at first start. Credentials live in Odoo (manager-only field) and travel over the API-key
channel; they are not stored in the repo or the server config.

### Live feed
- Server: `GET /live/<camera>` (MJPEG now; WebRTC later). Odoo embeds it in an iframe
  behind a smart button / action, so heavy video never touches Odoo workers.

## 6a. Data retention & deletion (three layers)

Snapshots, events, and any recorded clips are personal data and eat storage — so deletion
is a first-class feature, configurable, at three levels:

### Layer 1 — Manual delete (Odoo)
- Delete buttons / bulk actions on `face.recognition.event`, `face.unknown.visitor`,
  `face.attendance.event`, and snapshots. Gated by a `Face Attendance / Manager` group.
- Deleting an audit event never deletes the linked `hr.attendance` silently — warn/unlink
  explicitly so payroll data isn't lost by accident.

### Layer 2 — Time-based auto-purge (Odoo cron)
- `face.retention.policy`: per record-type age caps — e.g. **1 week / 2 weeks / 30 days /
  custom / never**. Separate caps for: recognition events, unknown-visitor snapshots,
  attendance audit (usually keep longer / never), server-side clips.
- Daily `ir.cron` deletes rows older than the cap (batched, low-priority). Keeps `hr.attendance`
  untouched unless explicitly included.
- Server mirrors the same caps for its **SQLite queue + local snapshot/clip cache**
  (`retention.yaml`), so storage doesn't grow on the server either.

### Layer 3 — Storage-cap recycling (ring buffer, like an NVR)
- **Server app**: when its snapshot/clip disk usage crosses a **high-water mark**
  (e.g. 80% of a configured quota, or free space < X GB), delete **oldest-first** until back
  under a low-water mark — so new captures always have room. Runs continuously, independent
  of the time-based purge. Configurable quota per camera/global.
- **IP camera / DVR / NVR side**: enable the device's own **"overwrite when full"** (loop /
  cyclic recording) on its SD card / storage via ONVIF/device config, so the camera recycles
  its own oldest footage. Document per-device; expose an on/off toggle intent in `face.camera`.
- All three toggles are independent and combinable ("enable these things").

## 6. Security & secrets
- REST auth via per-server **API key** (`face.server.api_key`), sent as a header; endpoints
  are `auth='public'` but reject without a valid key.
- Camera/RTSP passwords live in the **server app config / env vars**, never in Odoo data
  or the repo. Odoo stores only what it needs to embed the feed (via the server proxy).
- Snapshots of unknown people are personal data — document retention/purge (cron) and
  access rights. Add a record rule so only HR/security groups see unknown-visitor images.
