# ODOO.md — the Odoo 19 CE module side

Everything about the **Odoo half** of the project: what the addon does, its models,
REST endpoints the server talks to, install, and how it integrates with existing HR.
For the server half see [server/README.md](server/README.md); for the big picture see
[ARCHITECTURE.md](ARCHITECTURE.md).

> Status: **built & verified** (Phase 2 ✅). Installs on Odoo 19; REST round-trip tested
> (heartbeat, attendance→hr.attendance, gallery, idempotency, auth). This file doubles as the
> spec and the as-built reference.

## Role of the Odoo module
Odoo is the **light** side. It never decodes video or runs recognition. It:
1. Stores configuration (servers, cameras, enrolled identities, retention policies).
2. Receives events from the server over REST and turns check-in/out into `hr.attendance`.
3. Logs unknown visitors (snapshots + movement).
4. Serves enrolled people's reference photos to the server (`/gallery`).
5. Embeds the server's **live feed** for on-demand viewing.

## Module metadata (planned)
- Technical name: `dotbd_face_attendance`
- Category: `Human Resources/Attendance`
- Version: `19.0.1.0.0`
- Depends: `base`, `hr`, `hr_attendance`, `contacts`
- Author: Rafiur Rahman Rafit — Dot BD Solutions Limited

## Models
| Model | Purpose |
|-------|---------|
| `face.server` | Server connection + health + `paused`. Buttons: **Test Connection** (`/health`), **Sync Cameras Now** (`/api/sync`), **Pause/Resume/Restart/Shutdown** (`/api/control`), Regenerate API Key. |
| `face.camera` | Connection: `host`, `port`, `username`, `password` (manager-only), `channel`, `subtype`, `path_template`; plus `cam_key`, `role`, `decision_mode`, `line_config`, `location`, `server_id`, `enabled`, `active`, `last_snapshot`. Buttons: **Test Connection**, **Capture Snapshot** (`/api/snapshot/<cam>`), **Live View**. Configured entirely in Odoo — the server pulls these. |
| `face.identity` | Enrollment: `employee_id` **or** `partner_id`, `kind` (employee/contact/resident/guest), reference `image_ids`, `embedding_version`, `active`. |
| `face.recognition.event` | Raw event from server (audit): `identity_id`, `camera_id`, `ts`, `direction`, `score`, `snapshot`, `track_id`. |
| `face.attendance.event` | Decided check-in/out → drives `hr.attendance`: `identity_id`, `action`, `ts`, `hr_attendance_id`, `camera_id`. |
| `face.unknown.visitor` | `first_seen`, `last_seen`, `snapshot_ids`, `track_summary`, `camera_id`, `resolved_identity_id`. |
| `face.presence` | Current INSIDE/OUTSIDE mirror for the dashboard. |
| `face.retention.policy` | `model_target`, `max_age` (1w/2w/30d/custom/never), `storage_quota_mb`, `high/low_water_pct`, `camera_recycle`, `active`. |

- **Attendance is standard `hr.attendance`** so it flows into existing HR/payroll (incl.
  `dotbd_hr_zk_attendance_suite`). `face.attendance.event` keeps the audit + snapshot link.
- Guests/residents/contacts are `res.partner`; `face.identity.kind` distinguishes them.

## REST API (controllers) — `/face_attendance/api/*`
Auth: header `X-Face-Api-Key` must equal `face.server.api_key`. `auth='public'` controllers
that reject missing/invalid keys. All accept/return JSON.

| Method + path | From → To | Body |
|---------------|-----------|------|
| `POST /heartbeat` | server → Odoo | `{server_name, uptime_s, cameras[], queue{}, ts}` → updates `face.server`. |
| `POST /event/recognition` | server → Odoo | batch recognition events (+ base64 snapshot). |
| `POST /event/attendance` | server → Odoo | `{identity_ref, action: check_in\|check_out, ts, camera}` → create `hr.attendance`. |
| `POST /event/unknown` | server → Odoo | snapshots + track summary → `face.unknown.visitor`. |
| `GET  /cameras` | server ← Odoo | the server pulls its camera list (host/creds/role/mode) and reconciles workers dynamically. |
| `GET  /gallery` | server ← Odoo | enrolled identities + reference image URLs/hashes; server rebuilds embeddings. |

**Dynamic cameras:** everything about a camera (incl. credentials) is set in Odoo. The server
pulls `GET /cameras` on an interval + on demand (`/api/sync`) and connects/disconnects
automatically — no static config, no restart. **Test Connection** on a camera calls the server's
`POST /api/camera/test`, which runs `ffprobe` and returns the codec/resolution (or the error).

Idempotency: events carry a client-side `event_uid`; Odoo dedups on it so offline-queue
replays never double-post attendance.

## Camera Wall (multi-camera live grid)
Menu **Face Attendance → Camera Wall** → `/face_attendance/wall` — a grid of every enabled
camera's live feed (MJPEG from the server), auto-reconnecting. Controller `camera_wall` +
template `camera_wall_page`.

## Server control from Odoo
Buttons on `face.server` call the server's `/api/control`: **Pause** (disconnect cameras +
recognition, keep the API alive), **Resume** (re-sync), **Restart**/**Shutdown** (process
exits; runs again if launched under systemd with `Restart=always`). The `paused` state comes
back on the heartbeat. True cold-start of a fully-stopped process requires systemd — Odoo
cannot start a process that isn't listening.

## In-app Setup Guide
A menu **Face Attendance → Setup Guide** opens `/face_attendance/setup` (controller
`controllers/main.py`, QWeb template `setup_guide_page`) — a styled page telling users how to
deploy the GitHub-hosted **server application** after installing the module: prerequisites,
clone/venv/install, create the Server record + copy API key, configure `config.yaml`/`.env`,
run, add cameras, Test Connection, enable recognition, troubleshooting. The repo URL is the
system parameter **`face_attendance.github_url`** (Technical → System Parameters) — set it to
your real repository. Default: `https://github.com/dotbd/dotbd_face_attendance`.

## Live feed in Odoo
- The server exposes `GET /live/<camera>` (MJPEG now, WebRTC later).
- `face.camera` has a **"Live View"** smart button opening the server URL in an iframe
  (client action / embedded page). Heavy video never touches Odoo workers.

## Retention & deletion (Odoo side — Phase 5b)
- Manual delete + bulk actions on events/unknowns/snapshots, gated by
  **Face Attendance / Manager**. Deleting audit rows never silently drops `hr.attendance`.
- `face.retention.policy` + a daily `ir.cron` purge old rows per type (1w/2w/custom/never).
- Storage-cap recycling and camera loop-recording are enforced on the **server/device**;
  Odoo only stores the policy/intent.

## Security groups
- **Face Attendance / User** — read events, view live feed.
- **Face Attendance / Manager** — configure servers/cameras/identities/retention, delete.
- Record rule so unknown-visitor snapshots (personal data) are Manager-only.

## Install (once built)
1. Ensure module is in `custom_addons` (it is) and `odoo.conf addons_path` includes it.
2. Start Odoo: `python -m odoo -c odoo.conf` (Postgres via `pg-start.sh`).
3. Apps → update list → install **DotBD Face Attendance**.
4. Create a `face.server` record, copy its `api_key` into the server's `.env` (`FACE_API_KEY`).
5. Add `face.camera` records; enroll identities; point the server's `config.yaml` at this Odoo.

## Integration notes
- Coexists with `dotbd_hr_zk_attendance_suite`: both write `hr.attendance`. Use the suite's
  duplicate-punch window / auto in-out mode to avoid conflicts when a site has both biometric
  devices and cameras.
- Odoo 19 API gotchas: see the user's `odoo-dev-environment` notes; run via `python -m odoo`.
