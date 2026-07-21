# TODO — live progress checklist

Source of truth for what's done vs pending. Tick items as you go; keep in sync with
[PLAN.md](PLAN.md). Newest status at top.

## Now / next
- [ ] Confirm server hardware specs (cores/RAM) → set per-server camera budget.
- [ ] Get camera `.139` password → verify second camera (single clean attempt, avoid lockout).
- [ ] Choose final camera roles per door (entry / exit / area) with client.
- [ ] (Optional) enable person-box detection: pin `opencv-python-headless<5` and reinstall
      (cv2 5.x dropped HOGDescriptor), or swap in a YOLO/ONNX detector in `objects.py`.
- [ ] Deferred feature requests captured in [FEATURES_BACKLOG.md](FEATURES_BACKLOG.md) — do last.

## Object detection (YOLO) + server monitoring ✅ COMPLETE (verified live)
- [x] **YOLOv8n ONNX object detection** (no torch): `models/yolo/yolov8n.onnx` (12.7MB,
      s1777/yolo-v8n-onnx). `YoloOnnxDetector` — letterbox + NMS + COCO class filter.
      Verified accurate boxes on real office frame (person 85%, chair 73%). GOTCHA: this
      export outputs 0-1 NORMALIZED coords, scale by input_size(640) before un-letterbox.
      Covers COCO: person/bicycle/car/motorcycle/bus/truck/animals. NOT cylinder/camera/
      number-plate/fighting (need custom models — still roadmap).
- [x] **Real-time server monitoring** — `app/metrics.py` (/proc + statvfs + nvidia-smi, no
      psutil): CPU%, RAM, disk, GPU, app RSS. Sent on heartbeat → stored on face.server →
      progress bars on server form (updates every 15s heartbeat). Verified: CPU 60%, RAM
      12.5/22.9GB, disk 46%, "No GPU (CPU only)", app 740MB.

## Perf + settings + live controls + gallery sync ✅ COMPLETE (this session)
- [x] **Perf optimization**: motion-gated detection (skip when idle + keep-alive), recog
      downscale (`recog_max_width` 960 — High cams don't cost more to detect), skip-match-when-
      gallery-empty, per-viewer preview quality. ~600–700MB RAM, motion-gate drops idle CPU to ~0.
- [x] **Odoo Settings page** (res.config.settings, Config → Settings): feature toggles
      (face rec / person / object / ANPR / fight), GPU, perf preset, object classes.
- [x] **GPU support**: `recognition.providers` → CUDAExecutionProvider; backend auto-uses ctx_id=0.
- [x] **Accuracy**: default `known_threshold` 0.35 → **0.5** (0.36 borderline matches were risky).
      Guide covers threshold + enrollment for 98–99%.
- [x] **Live controls**: per-camera live page (`/face_attendance/live/<id>`) with box toggle,
      **Fullscreen**, **quality selector** (Auto default) via `/live?q=low|medium` per-viewer downscale.
- [x] **Enrollment→server sync**: `/api/sync_gallery` + Sync Gallery Now button + auto-notify on
      face.identity create/write/unlink (deletes drop server-side via gallery rebuild). Verified 4 ids.
- [x] `server/OPTIMIZATION.md` guide (CPU/RAM tuning, GPU, accuracy).
- [x] **Fixed OwlError** kanban crash — Odoo 19 dropped `kanban_image()`; use `/web/image/model/id/field`.
- Roadmap (needs server models): object detection (YOLO: car/truck/bike/animal/cylinder classes),
  ANPR number plates, fight/violence (action-recognition) — toggles exist in Settings, wire models next.

## Detection overlay + quality + chatter + review UI ✅ COMPLETE (verified live)
- [x] **Annotated live stream** — `/live/<cam>?boxes=1` draws green=known / red=unknown face
      boxes + labels + MOTION tag. Verified: 4 correct "Unknown" boxes on office faces.
- [x] Recognition ENABLED end-to-end: face detect → match → events → Odoo. Verified faces
      detected on cam66 (det 0.65–0.78), unknown-visitor records created.
- [x] **Chatter image storage** — `face.snapshot.mixin` posts the snapshot as a chatter
      attachment on recognition / attendance / unknown events. (Odoo 19 fix: `message_post`
      `attachment_ids` needs existing ir.attachment IDs, not (0,0,{}) create-tuples.)
- [x] **Review UI** — kanban gallery views (image cards) for recognition events, attendance
      events, and unknown visitors; unknown visitor form has Mark Reviewed / Resolve buttons.
- [x] **Video quality control** — per-camera `video_quality` = auto/high/medium/low/custom.
      High=main stream (subtype 0, q4, 15fps), Medium/Low=substream. Auto steps down on repeated
      connect failures, back up after a stable run. Verified High switched cam66 to subtype=0.
- [~] **Person/object boxes** — HOG detector built but cv2 5.x removed HOGDescriptor; disabled
      gracefully (face boxes unaffected). Re-enable per "Now/next" above.

## Phase 0 — Foundations ✅ COMPLETE
- [x] RTSP end-to-end proven (cam `.142`, 1080p H.264 + 480p sub).
- [x] Browser live view proven (local MJPEG bridge).
- [x] Decisions recorded: InsightFace CPU (swappable), 3 decision modes, Odoo 19 CE, REST+API key.
- [x] Project folder + planning docs scaffolded (+ ODOO.md, server docs).
- [x] `.gitignore` for `server/models/`, `server/*.sqlite`, `config.yaml`, secrets, `CLAUDE.local.md`.

## Phase 1 — Server skeleton ✅ COMPLETE
- [x] `server/` layout + `config.yaml` (+ `.env` for secrets) + logging.
- [x] Camera worker: RTSP TCP open + reconnect/backoff (ffmpeg, single decode/camera).
- [x] FastAPI `/live/<cam>` MJPEG + `/health` + `/cameras` + `/` grid.
- [x] SQLite offline queue + Odoo REST client with retry + queue flush.
- [x] systemd unit; multi-camera supervisor + heartbeat loop.
- [x] **Verified:** `python run.py` → cam142 online, live frame decoded through the app,
      health/cameras JSON OK, password masked in logs, tolerates Odoo being absent.
- Note: live path uses ffmpeg (no cv2 yet); Phase 3 adds the numpy recognition tap.

## Phase 2 — Odoo module MVP ✅ COMPLETE
- [x] `__manifest__.py`, groups (User/Manager), `ir.model.access.csv`, menus (11), record rule.
- [x] Models: server, camera, identity, recognition.event, attendance.event, unknown.visitor,
      presence, retention.policy (8 tables).
- [x] REST controllers `/face_attendance/api/*` + API-key auth (heartbeat, recognition,
      attendance, unknown) — idempotent via `event_uid`.
- [x] `GET /gallery` (enrolled identities + base64 images, with employee/partner photo fallback).
- [x] Live-feed smart button on `face.camera` (`action_live_view` → server `/live/<cam_key>`).
- [x] Data: unknown-visitor sequence, default retention policies, purge + stale-server crons.
- [x] **Verified on a real Odoo 19 install (fresh `test_face` DB):** module installs; heartbeat
      marks server/camera online; check-in creates `hr.attendance`, check-out closes it;
      duplicate `event_uid` rejected; bad API key → 401; `/gallery` returns identities.
- Note: live feed opens in a new tab via act_url (iframe-in-form embed deferred to backlog).
- [x] **Menu-visibility fix:** app menu now shows as an independent app with its own icon.
      Admin auto-granted the Manager group (assigned via the group's `user_ids`, since
      `base.user_admin` is noupdate-locked). Verified admin sees "Face Attendance" in shell.

## Phase 3 — Recognition + enrollment ✅ COMPLETE
- [x] Env fix: server venv on Python 3.12 (onnxruntime has no 3.14 wheels).
- [x] Full recognition stack: backend (SCRFD+ArcFace, CPU), gallery cosine-match, motion gate,
      pipeline, runner, manager — all import against real cv2 5.0 / onnxruntime 1.27 / insightface 1.0.1.
- [x] **Runtime verified** (`tests/test_inference.py`, buffalo_l ~330MB downloaded): detects 6 faces,
      512-d L2-normalized embeddings, self-match 1.00, different face 0.06, gallery matches enrolled
      and rejects stranger. **ALL PASS.**
- [ ] Optional later: Norfair/ByteTrack tracker (recognize once per track) — CPU optimization.

## Phase 3b — Dynamic cameras (from Odoo) ✅ COMPLETE
- [x] `face.camera` extended with connection fields (host/port/username/**password**/channel/
      subtype/path_template) + `enabled`; password manager-only.
- [x] **Test Connection** button (Odoo → server `/api/camera/test` → ffprobe) — verified: real
      camera returns "h264 640x480 @ 15fps", bad password → graceful 401, no key → 401.
- [x] `face.server` **Test Connection** (`/health`) + **Sync Cameras Now** (`/api/sync`) buttons.
- [x] Odoo `GET /face_attendance/api/cameras` endpoint; server pulls it and **reconciles workers
      dynamically** (add/enable/disable/change → connect/disconnect, no restart, no static config).
- [x] **Verified end-to-end:** server started with zero static cameras, pulled cam142 from Odoo,
      streamed live; disable+Sync → dropped; re-enable+Sync → reconnected.

## Phase 6 slice — server control + GUI ✅ COMPLETE
- [x] **Server control from Odoo**: Pause / Resume / Restart / Shutdown on `face.server`
      (server `/api/control` + supervisor pause/resume; `paused` on heartbeat). Tested:
      pause drops cameras, resume reconnects both sites. Cold-start needs systemd (documented).
- [x] **Camera Wall**: `/face_attendance/wall` grid of all live feeds, auto-reconnect. Tested (200).
- [x] **Capture Snapshot** button on camera (`/api/snapshot/<cam>`) → stored on record. Tested.
- [x] **Multi-site verified**: home (public port-forward) + office (LAN) cameras live at once.
- Roadmap (PLAN Phase 6): WebRTC/go2rtc (→ audio, timeline), GPU backend, PTZ, zone-draw,
  recording, after-hours siren, liveness, re-ID.

## In-app Setup Guide ✅ COMPLETE
- [x] Menu **Face Attendance → Setup Guide** → `/face_attendance/setup` styled QWeb page:
      how to deploy the GitHub-hosted server app (prereqs, install, connect, cameras, recognition,
      troubleshooting). Repo URL = system param `face_attendance.github_url` (set to your repo).
- [x] Verified: page renders (HTTP 200) with all sections.

## Phase 4 — Attendance decision ✅ COMPLETE
- [x] PresenceStateMachine (no double check-in / ignore internal movement).
- [x] Deciders: PresenceTimeout, EntryExitCamera, LineCrossing, Composite (`build_decider`).
- [x] Emit check-in/out → create `hr.attendance` (verified Phase 2).
- [x] Auto check-out sweep on timeout (RecognitionManager loop).
- [x] **13/13 unit tests pass** (`server/tests/test_decision.py`).

## Phase 5 — Unknown + hardening ✅ COMPLETE
- [x] Unknown snapshots + movement summary — verified `/event/unknown` stores snapshot + seq.
- [x] Access rules (unknown = manager-only, Phase 2).
- [x] Offline replay + dedup + idempotency — app-side `event_uid` AND DB `unique()` constraints
      (migrated to Odoo 19 `models.Constraint`); hourly sent-queue purge.
- [x] Dashboard: presence board + attendance search (Today / 7 days / group-by), camera health.

## Phase 5b — Retention & deletion (IN PROGRESS)
- [x] Time-based purge + `face.retention.policy` + daily cron (built in Phase 2).
- [x] Manual delete via manager rights + bulk actions (works out of the box).
- [x] UI presets (1w/2w/30d/custom/never) + **"Run purge now" button** — tested: removes
      only rows older than the limit, keeps fresh ones.
- [x] Payroll-safe delete: `face.attendance.event.unlink()` preserves linked `hr.attendance`
      (FK set-null) and logs it.
- [x] Server `StorageManager`: quota watch + delete-oldest-first recycling
      (`server/app/retention.py`), wired into supervisor — **tested** (`tests/test_retention.py`).
- [x] Server local purge mirroring age caps (snapshot dir + SQLite sent-queue rows).
- [ ] Camera/DVR/NVR "overwrite when full" via ONVIF/vendor API; status on `face.camera` (device-dependent).
- [ ] `/retention` endpoint so Odoo policies drive the server layers (single source of truth).

## Phase 6b — Event clips + full snapshots + wall UX (DONE 2026-07-21)
- [x] **Full-view snapshot** alongside the face crop on every event: pipeline adds
      `snapshot_full` (whole downscaled frame); `snapshot_full` Image field on
      recognition/attendance/unknown; mixin posts BOTH (face + full) to chatter in one message.
- [x] **Event video recording** (`server/app/recognition/recorder.py`): per-camera JPEG ring
      buffer in `CameraWorker` (`record_history_s`/`history_slice`) → `ClipRecorder` builds an
      MP4 (ffmpeg image2pipe→libx264) with pre-roll, on attendance / unknown / motion events,
      debounced per camera. Clip pushed to Odoo `event/clip` → **`face.recording`** model
      (Binary attachment=True), auto-posted to its chatter. Config in `RecordingConfig`
      (enabled, seconds=10, pre_seconds=3, max_seconds=120, motion_trigger, max_upload_mb).
      On by default; **overridable from Odoo Settings** (recording_enabled / motion_recording /
      recording_seconds) via new `/api/settings` endpoint that the supervisor pulls live.
- [x] **Camera Wall corner overlay**: live CPU/RAM/GPU/storage, polled from new Odoo
      `/face_attendance/metrics` JSON (5s), reading face.server metric fields.
- [x] **Click a camera → fullscreen** it in the wall (Fullscreen API + per-tile button).
- [x] **Decoupled recording from recognition**: `server/app/recording_manager.py`
      (RecordingManager + per-camera RecordingRunner, own light MotionGate loop @2fps) runs at
      the **supervisor** level and owns motion clips — works with recognition OFF. One shared
      ClipRecorder is used by both it and the recognition pipeline (attendance/unknown only);
      per-camera debounce prevents duplicate clips. Toggled live from Odoo Settings via
      `set_enabled()` in `sync_settings`.
- [x] **Manual delete tool**: `face.recording.purge` wizard (Operations → Delete Recordings) —
      delete by *older-than-N-days*, *date range*, or *all*, optionally per camera, with a live
      match count. Attendance/hr records untouched.

## Backlog / future
- [ ] DVR/NVR multi-channel ingest.
- [ ] GPU backend swap.
- [ ] WebRTC feed; liveness/anti-spoof; cross-camera re-ID; after-hours alerts.
