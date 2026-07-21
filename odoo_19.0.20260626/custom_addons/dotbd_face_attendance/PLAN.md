# Implementation Plan

Phased, CPU-first, ship something demonstrable each phase. Keep [TODO.md](TODO.md)
in sync as the live checklist. Each phase ends with a concrete "done when" test.

## Phase 0 — Foundations & proof ✅ DONE
- [x] Prove RTSP works end-to-end (ffprobe/ffmpeg frame from cam `.142`).
- [x] Prove browser live view (local RTSP→MJPEG bridge).
- [x] Pin decisions: recognition backend (InsightFace CPU), decision strategies (all 3),
      Odoo edition (19 CE), transport (REST + API key).
- **Done:** decisions recorded + folders/docs scaffolded.

## Phase 1 — Server skeleton (no recognition yet) ✅ DONE
- [x] `server/` project: config loader (`config.yaml` + env for secrets), logging, systemd unit.
- [x] Camera worker: RTSP open (TCP) + reconnect/backoff; single ffmpeg decode/camera;
      FastAPI `/live/<cam>` MJPEG (shared latest frame); `/health`, `/cameras`, `/` grid.
- [x] SQLite offline queue + Odoo REST client (retry + queue flush) + heartbeat loop.
- **Done:** `python run.py` streams cam142 to the browser; health JSON reports the camera
      online; app tolerates Odoo being absent (heartbeats retry, queue survives). Full Odoo
      heartbeat round-trip completes once the Phase 2 controllers exist.

## Phase 2 — Odoo module MVP ✅ DONE
- [x] Manifest, security groups (User/Manager) + record rule, `ir.model.access`, menus.
- [x] Models: `face.server`, `face.camera`, `face.identity`, `face.recognition.event`,
      `face.attendance.event`, `face.unknown.visitor`, `face.presence`, `face.retention.policy`.
- [x] REST controllers `/face_attendance/api/*` with API-key auth (heartbeat, recognition,
      attendance, unknown) — idempotent via `event_uid`.
- [x] `GET /gallery` exposing enrolled identities + reference images (photo fallback).
- [x] Live-feed smart button on `face.camera` (opens server `/live/<cam_key>`).
- **Done:** verified on a real Odoo 19 install (`test_face`): install clean; heartbeat marks
      server/camera online; check-in creates `hr.attendance`, check-out closes it; duplicate
      uid rejected; bad key → 401; `/gallery` returns identities. (Full-page iframe embed of the
      feed deferred to the backlog; new-tab open works now.)

## Phase 3 — Recognition + enrollment ✅ DONE
- [x] Enrollment UI (`face.identity`, employee/partner + reference photo) — Phase 2.
- [x] Server gallery sync: pull `/gallery`, build ArcFace embeddings, versioned.
- [x] Motion gate first (cheap OpenCV) → only changed frames hit the AI (Frigate pattern).
- [x] Pipeline: motion → detect (SCRFD) → embed → cosine match → decide → enqueue.
      (Tracker is an optional later optimization; presence machine debounces without it.)
- [x] OpenCV via InsightFace deps; server venv on Python 3.12.
- **Done:** `tests/test_inference.py` on real buffalo_l — 6 faces detected, 512-d normalized
      embeddings, self 1.00 / stranger 0.06, gallery matches enrolled & rejects stranger. All pass.

## Phase 3b — Dynamic cameras (from Odoo) ✅ DONE
- [x] `face.camera` holds full connection + credentials; **Test Connection** ffprobes via the server.
- [x] `face.server` **Test Connection** + **Sync Cameras Now**.
- [x] Odoo `GET /cameras`; server reconciles workers dynamically (add/enable/disable/change).
- **Done:** server started with no static cameras, pulled cam142 from Odoo, streamed;
      disable→dropped, re-enable→reconnected; Test Connection returned real ffprobe specs.

## Phase 4 — Attendance decision logic ✅ DONE
- [x] `PresenceStateMachine` (INSIDE/OUTSIDE, last_seen, cooldown) — "ignore internal
      movement / no double check-in" guarantee (`server/app/recognition/decision.py`).
- [x] `AttendanceDecider` + `PresenceTimeoutDecider`, `EntryExitCameraDecider`,
      `LineCrossingDecider`, `CompositeDecider`; mode chosen per `face.camera` (`build_decider`).
- [x] Emit `CHECK_IN`/`CHECK_OUT` → `POST /event/attendance` → Odoo creates `hr.attendance`
      (verified in Phase 2: check-in opens, check-out closes the record).
- [x] Auto check-out sweep on timeout (`RecognitionManager` maintenance loop).
- **Done:** 13/13 unit tests pass (`tests/test_decision.py`) — arrival=check-in,
      wandering=ignore (burst all ignored), departure=check-out, timeout=auto check-out,
      all three modes.

## Phase 5 — Unknown handling & hardening ✅ DONE
- [x] Unknown-visitor snapshots + track summary — pipeline `_handle_unknown`; verified the
      `/event/unknown` endpoint stores snapshot (as attachment) + sequence `UNK/YYYY/#####`.
- [x] Access rules: unknown snapshots manager-only (Phase 2 record rule).
- [x] Reliability: SQLite offline queue + retry/flush; **idempotency now enforced at BOTH
      levels** — app-side `event_uid` dedup AND DB `unique(event_uid)` constraints
      (migrated to Odoo 19 `models.Constraint`). Hourly purge of sent queue rows.
- [x] Dashboard: presence board + attendance search view (Today / Last 7 days / group-by
      person·action·camera, defaulting to Today); camera health on `face.camera`/`face.server`.
- **Done:** verified unknown + recognition + duplicate handling against a live Odoo 19; dup
      `event_uid` rejected app-side and blocked by DB constraint.

## Phase 5b — Data retention & deletion (PLAN)

Status legend: ✅ already built (Phase 2) · ⬜ to build.

### 1. Time-based purge (Odoo) — ✅ built
- `face.retention.policy` (per model_target, `max_age_days`; 0 = never) + daily `ir.cron`
  `_cron_purge`. Defaults: recognition 14d, unknown 14d, attendance audit = never.
- **Remaining ⬜:** UI presets dropdown (1w/2w/30d/custom/never) instead of a raw integer;
  a "Run purge now" button on the policy for on-demand cleanup.

### 2. Manual delete (Odoo) — mostly ✅
- Managers already get delete rights → bulk delete works in every list view.
- **Remaining ⬜:** (a) a guarded action that unlinks recognition/unknown rows for a date
  range; (b) a confirm-guard so deleting a `face.attendance.event` warns before touching the
  linked `hr.attendance` (never silently drop payroll data). Users group stays read-only.

### 3. Server-side storage-cap recycling (ring buffer) — ⬜ to build
- New `server/app/retention.py` `StorageManager` thread:
  - Watches `recognition.snapshot_dir` (and future clip dir) disk usage vs `quota_mb`.
  - When usage ≥ `high_water_pct`, delete **oldest files first** (by mtime) until ≤ `low_water_pct`.
  - Runs every ~60 s; O(dir listing); logs how much it reclaimed.
- Also mirror the Odoo age caps locally: purge SQLite `event_queue` sent rows (already hourly)
  and any cached snapshots older than `recognition_events_days`.
- Config already exists under `storage.retention` in `config.example.yaml`.
- **Test:** point at a tiny quota, flood snapshots → dir stays under quota, newest survive.

### 4. Camera / DVR / NVR loop recording ("overwrite when full") — ⬜ to build
- `face.camera` carries the intent (`face.retention.policy.camera_recycle`); the server pushes
  it to the device over **ONVIF** (`GetRecordingConfiguration` / storage config) or the
  vendor API where ONVIF is incomplete (Dahua/Imou HTTP CGI).
- Best-effort per device; surface success/failure back on `face.camera`. For cameras without
  writable storage config, document manual setup in `server/DEPLOYMENT.md`.

### 5. Retention config sync Odoo → server — ⬜ to build
- Extend `/gallery`-style pull (or a new `/retention` endpoint) so the server fetches the
  active `face.retention.policy` values and applies them to layers 3 & 4 — single source of
  truth in Odoo.

- **Done when:** set a 1-week policy + small server quota → old Odoo rows auto-purge on
  schedule, the server's snapshot dir stays under quota by recycling oldest-first, the device
  loops its own storage, and manual delete works for managers with `hr.attendance` preserved.

## Phase 6 — Future-proofing (ongoing, as client needs)

Delivered so far:
- [x] **Multi-site** — one server drives cameras across LANs / public port-forwards / (VPN);
      verified home (public) + office (LAN) live at once.
- [x] **Server control from Odoo** — Pause / Resume / Restart / Shutdown (`/api/control`).
      Cold-start of a dead process needs systemd `Restart=always` (documented).
- [x] **Camera Wall** (multi-camera grid) + **snapshot capture** in Odoo.
- [x] Many cameras / DVR channels already work via the dynamic `channel`/`subtype` fields.

Roadmap (not built; rationale noted):
- **GPU backend swap** — drop-in `onnxruntime-gpu`/TensorRT behind `RecognitionBackend`.
- **WebRTC low-latency feed (go2rtc)** — unlocks camera **audio**, smoother multi-cam, and is
  the base for **timeline playback**. Biggest single upgrade; do before the audio/timeline GUI.
- **Recording + timeline slider**, **draw-zones canvas**, **PTZ** (ONVIF), **camera/DVR
  loop-record** (Phase 5b), **after-hours siren/intrusion alerts**, **device local storage**.
- **Liveness / anti-spoof**, **mask handling**, **cross-camera re-ID**, **tracker** (Norfair).
- **Visitor pre-registration**, plate/vehicle recognition.

## Key risks
- **CPU throughput** — mitigate with substream + detect-every-N + recognize-once-per-track;
  scale by processes/servers.
- **Recognition accuracy** (lighting, angle, night IR) — good reference photos, threshold
  tuning, multiple embeddings per identity, manual "confirm/merge unknown" workflow.
- **Direction errors** on check-in/out — Composite decider + presence-timeout safety net.
- **Privacy/compliance** — retention, access control, purge; documented in ARCHITECTURE §6.
