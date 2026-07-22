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

## Phase 6c — Queue resilience + hardware auto-optimization (DONE 2026-07-21)
- [x] **Poison-event queue fix**: `queue_store.py`/`odoo_client.py` — `flush_queue` used to
      `break` on the FIRST non-200 response, so one stale/duplicate event (e.g. a queued
      check-in Odoo now rejects with 422) wedged the ENTIRE queue behind it forever, including
      new clips/snapshots. Fixed: `post()` now returns the HTTP status; status 0 (transport
      failure = Odoo down) still stops the pass and retries later, but a real HTTP error means
      Odoo IS reachable and only THAT event is bad — it's skipped so the rest keeps draining,
      and after 5 rejections it's quarantined (`mark_dead`, `sent=2`) so it stops being retried
      forever. **Verified live**: a 169-attempt poison attendance event was quarantined and the
      225-deep backlog drained in a few passes (7 `face.recording` rows landed in Odoo).
- [x] **Auto-optimization** (`server/app/autotune.py`): detects CPU cores, RAM, and an NVIDIA
      GPU (`nvidia-smi`), and whether Odoo+Postgres are co-located on the same machine (either
      inferred from `odoo.base_url` being localhost, or explicit `optimize.colocated`) — then
      tunes `recognition` (det_size, target_fps, detect_every, recog_max_width, providers) to
      a laptop/pc/server/gpu tier. Co-located halves the CPU budget it plans around. `perf_preset`
      (eco/balanced/accurate) nudges the tier softer/harder. Runs once at startup via
      `run.py` before recognition starts; `optimize.auto: false` (or a pinned `profile:`) keeps
      full manual control. Summary + tier reported on heartbeat → `face.server.optimize_summary`
      /`optimize_tier` fields, shown on the Server form.
- [x] **First-run interactive prompt** (`ensure_first_run_prompt` in autotune.py): if
      `config.yaml` has no `optimize:` section yet AND stdin is a TTY, `python run.py` asks
      "does this machine also run Odoo?" and a tier pick (1-4), then writes the answer into
      `config.yaml` so it's asked once. Silently skipped under systemd/non-interactive (pure
      auto-detect is used instead).
- [x] **Setup guide hardware tables**: Laptop/PC/Server/GPU minimum+recommended CPU/RAM/storage
      sizing, a co-located-with-Odoo callout, and an explanation of the auto-optimize prompt —
      added to `views/setup_guide_templates.xml`. Verified rendering via `ir.qweb._render`.
- [x] **Split-server note**: separate app-server vs Odoo+PostgreSQL server is called out as
      generally the better setup (no CPU contention); clarifies auto-optimization here only
      tunes the recognition app, not Odoo/PostgreSQL (that's a separate Odoo-ops task).

## Phase 6d — Link-mode media, ANPR, camera hang fix, ping, self-improving gallery (DONE 2026-07-21)
- [x] **Media link-mode** (`server/app/media_store.py`, `MediaConfig`): OFF-by-default upload —
      event photos/clips stay as files on the camera server; Odoo gets a signed HMAC download
      URL (`/media/clip/<file>?t=`, `/media/snapshot/<file>?t=`, secret = the shared API key)
      instead of storing the bytes. Toggle: Settings → Media Storage → "Upload event photos &
      video into Odoo" (default OFF). Pipeline/recorder/Odoo mixins (`face.media.mixin`) all
      branch on this; **verified live**: a clip landed with zero `ir.attachment` rows and a
      working signed link in chatter (200, correct MP4, bad-token 403).
- [x] **Number-plate storage** (`server/app/recognition/plate.py`): OpenCV Haar cascade +
      Tesseract OCR, run only inside already-detected vehicle boxes (debounced per camera). New
      `face.plate.event` model (Operations → Plate Events) stores the plate text + face/full
      snapshot via the same link/upload media path.
- [x] **Camera hang bug FIXED** (`camera.py`): the ffmpeg read loop used a plain blocking
      `stdout.read()` with no timeout — a dead/half-open RTSP connection hung the thread
      forever with zero recovery. Now bounded via `select()` (1s poll) + a stall timeout
      (15s of no bytes → forced reconnect), plus ffmpeg's own `-timeout` option (NOT
      `-rw_timeout` — verified against the installed ffmpeg 8.0.1, which doesn't register that
      option and fails the connect immediately). **Caught live**: cam66 had been hung 9+
      minutes with the old code; restarting with the fix recovered it immediately.
- [x] **Manual Reconnect**: `face.camera.action_reconnect()` (form button) +
      `/face_attendance/camera/<id>/reconnect` (JSON route, used by Camera Wall + Live View JS
      buttons) → server `POST /api/camera/reconnect/<cam_key>` → `CameraWorker.force_reconnect()`
      (kills ffmpeg, skips backoff for an immediate retry). Verified end-to-end via curl.
- [x] **Box-flicker fix**: the annotated overlay used to redraw boxes on every idle keep-alive
      pass (every `idle_detect_every_s`), so a stationary object's box kept reappearing.
      Detection still runs on idle (needed for attendance timeout correctness) but the overlay
      is only refreshed on frames with real motion — boxes now fade out ~3s after motion stops
      (reusing `CameraWorker.annotated_jpeg()`'s existing staleness fallback).
- [x] **Realtime/low-latency streaming**: `-fflags nobuffer -flags low_delay` +
      `-max_delay 0 -flush_packets 1` on the ffmpeg relay — verified against the installed
      ffmpeg with a real camera before wiring in.
- [x] **Ping stats**: `server/app/pingcheck.py` (TCP-connect timing, no root needed) — per-camera
      ping to its RTSP port (`CameraWorker` background ping thread, 10s interval) +
      server→Odoo ping (timed on every heartbeat POST, reported one cycle stale). Shown on
      `face.server.odoo_ping_ms`, `face.camera.ping_ms`/`avg_ping_ms` (average of the two), and
      live in the Camera Wall corner + per-tile badges + the single-camera Live View, via the
      `/face_attendance/metrics` endpoint (now also returns per-camera ping).
- [x] **Self-improving gallery** (the fix for "sometimes it doesn't detect"): identities used to
      have exactly ONE reference embedding. New `face.identity.photo` model = additional
      training photos per identity; `/api/gallery` now returns `images_b64` (list) per
      identity; server `Gallery` embeds ALL of them and matches against whichever is closest
      (a proper multi-template gallery — `match()` needed no change, just duplicate
      identity_id rows). **Resolving an Unknown Visitor now automatically adds that sighting's
      photo as a new training photo** (`action_resolve` → `_learn_from_sighting`, fetching the
      bytes via the signed media URL when in link-mode since Odoo never stored them). New
      "Create New Identity" button on Unknown Visitor pre-fills the identity form with the
      field-captured photo (better than a posed shot) for brand-new people. **Verified live**:
      resolved a link-mode unknown with zero local snapshot bytes → fetched from the server →
      created a photo row → showed up in `/api/gallery`'s `images_b64`.
- [x] Module upgrades clean on `test_face` throughout; both cameras + recognition + recording +
      the whole new stack verified live end-to-end after each restart.

## Phase 6e — Background auto-learn, live perf settings, UX polish (DONE 2026-07-21)
- [x] **Background auto-learn**: separate from (and in addition to) learning via manually
      resolving an Unknown Visitor. A face matching an ALREADY-ENROLLED identity with HIGH
      confidence (`auto_learn_min_score=0.62`, deliberately stricter than `known_threshold` to
      avoid reinforcing a borderline/wrong match) is fed back as a new training photo,
      rate-limited per identity (`auto_learn_cooldown_s=3600`) and capped
      (`auto_learn_max_photos=20`, oldest auto-learned photo pruned beyond that —
      `face.identity._prune_auto_learned_photos`). New `/api/event/auto_learn` endpoint,
      `face.identity.photo.source='auto_learned'` + `match_score`. Toggle: Settings →
      Auto-Learning (default ON). **Verified live** via a synthetic controller POST: fetched
      the image from the server, created the photo, idempotent on retry (`created: 0`).
- [x] **Performance preset / Use GPU actually wired up** (previously dead Settings fields —
      confirmed via grep that nothing server-side ever read them). `RecognitionPipeline` now
      holds a LIVE reference to the shared `RecognitionConfig` (`self.rc`) instead of scalars
      frozen at camera-attach time; `detect_every`/`motion_gated`/`idle_detect_every_s`/
      `unknown_cooldown_s` become properties reading it fresh every frame, and
      `RecognitionRunner.interval` reads `target_fps` live too. `supervisor.sync_settings`
      applies preset → target_fps/detect_every (genuinely live) and use_gpu → providers list
      (needs a Restart click — it's baked into the loaded ONNX session, documented in Settings
      help text and `autotune.py`). **Verified live**: after toggling in Odoo, server log
      showed `target_fps=5.0 detect_every=2 gpu=True` matching the "accurate" preset exactly.
- [x] **Inline preview instead of force-download**: `/media/clip` and `/media/snapshot` now
      serve `Content-Disposition: inline` (was the Starlette/FastAPI default `attachment`,
      which force-downloaded every chatter-link click). Verified header on a real file.
- [x] **Photo/video preview fields** (link-mode images used to show an empty placeholder in
      Odoo since the bytes were never uploaded): `face.snapshot.mixin` gained a computed
      `media_preview` (Html, `<img>` at the signed URL) and `media_thumb_url` (Char, for
      compact kanban thumbnails); `face.recording` gained `video_preview` (`<video controls>`
      at the signed URL). Wired into all 5 forms + all 5 kanban views (fallback: real bytes →
      `/web/image` as before; else signed URL; else a placeholder icon).
- [x] **Recordings kanban view** (was list-only) with an inline video thumbnail (native
      `<video preload="metadata">` in upload mode, the computed preview in link mode).
- [x] **"Delete Images" wizard** (`face.media.purge`, Operations menu) — the photo-log
      counterpart to the existing "Delete Recordings": pick Recognition/Attendance/
      Unknown/Plate Events, then age/range/all + optional camera, same as the recording purge.
      Deleting Attendance Events still goes through that model's own `unlink()` override, so
      linked `hr.attendance` payroll rows are never touched.
- [x] **"Person Detected" recording reason**: plain "Motion" is a pixel-diff trigger (fires on
      lighting changes, wind, etc.); a new `person` reason fires from the recognition pipeline
      specifically when the object detector confirms a person box during real motion — a
      stronger, more specific signal, alongside (not replacing) the lightweight motion-only
      trigger that still works with recognition off.

## Phase 6f — Presence-duration tracking + bulk auto-learn scan (DONE 2026-07-21)
- [x] **Presence duration** ("how long was X here" — DELIBERATELY presence duration only, NOT
      activity classification like sitting/walking/phone-watching, which would need a
      dedicated pose/activity model that isn't installed; scoped down after asking the user).
      New `face.presence.session` model, built purely from the recognition-event stream
      already flowing into Odoo — works for every identity kind (employee/contact/resident/
      guest), not just employees with hr.attendance. `face.identity._touch_presence_session`
      (hooked into `face.recognition.event.create()`) extends the open session if the next
      sighting is the same camera within a 5-min gap, else closes it and opens a new one on
      the new camera; a 10-min cron (`_cron_close_stale_presence_sessions`) closes sessions
      nobody ever explicitly ended (person just left). New "Time Spent" menu (pivot: identity ×
      day, sum of duration). **Verified live** via odoo shell: same-camera sighting 3 min later
      correctly extended one session to 3m00s; a sighting on a different camera correctly
      closed it and opened a new one.
- [x] **Bulk "Scan & Learn Now"** (Settings → Auto-Learning): the manual/on-demand counterpart
      to the passive per-sighting auto-learn — re-scans EXISTING `face.recognition.event`
      history (which already has every sighting's score logged, so no re-matching needed) and
      pulls high-confidence ones into the gallery. `face.identity.run_auto_learn_scan()`,
      idempotent via a derived `event_uid` (`learn-<source event_uid>`). A matching `ir.cron`
      (`cron_face_auto_learn_scan`, OFF by default) lets it run on a schedule instead — edit
      under Settings → Technical → Scheduled Actions to pick a specific time, per the user's
      request. **Real bug caught + fixed while verifying**: the naive per-event
      `Photo.create()` loop fired one full server-side gallery-embedding rebuild (a real,
      multi-second HTTP round trip) PER photo — 15 events meant 15 sequential rebuilds and the
      whole scan hung past a 90s test timeout. Fixed by batching into ONE `Photo.create(
      vals_list)` call (a model's `create()` override on a batch fires its post-create hook
      once per CALL, not once per row) → one gallery rebuild total. **Verified live end-to-end**
      on the real dev DB: scanned 15 qualifying sightings, created 15 photos, confirmed
      idempotent on re-run (0 created), gallery grew from 7→29 embedded reference photos across
      12 identities on the server's next sync.

## Phase 6g — Multi-vendor GPU (NVIDIA/Intel/AMD) + CPU threading + auto-restart (DONE 2026-07-22)
- [x] **Multi-vendor GPU selection**: Settings → Performance & Hardware → GPU vendor
      (auto/none/nvidia/intel/amd). Each vendor maps to its own onnxruntime execution
      provider (`_VENDOR_PROVIDER` in `autotune.py`) — NVIDIA→CUDA, Intel→OpenVINO
      (CPU+iGPU+Arc), AMD→ROCm. **Verified this doesn't just add a checkbox that lies**:
      `resolve_gpu_vendor()` only honors a vendor if that provider is ACTUALLY importable
      from the installed onnxruntime build (they're separate, mutually-exclusive PyPI
      packages — onnxruntime-gpu / -openvino / -rocm all ship the same `onnxruntime` name);
      otherwise it falls back to CPU and logs exactly what to `pip install`. Intel/AMD GPU
      presence itself detected via `/sys/bus/pci/devices/*/vendor` + `/class` (no root, no
      extra tool needed) — **verified live on the actual dev laptop**: correctly detected its
      Intel UHD Graphics 620 iGPU, correctly reported it unusable (onnxruntime-openvino not
      installed) with the exact pip command to fix it. Documented honestly in the Setup Guide
      that ROCm's supported-GPU list generally does NOT include Ryzen integrated graphics —
      didn't oversell AMD iGPU support.
- [x] **CPU threading control** (auto/multi/single): a REAL bug had to be fixed to make this
      possible — insightface's `FaceAnalysis` → `model_zoo.get_model()` chain only forwards
      `providers`/`provider_options` to the `InferenceSession` it builds (verified by reading
      `insightface/model_zoo/model_zoo.py`); a `sess_options` kwarg passed into `FaceAnalysis`
      is silently dropped and never reaches onnxruntime, so there was no public-API way to
      control `intra_op_num_threads`. Fixed with `server/app/onnx_threads.py`: patches
      `onnxruntime.InferenceSession.__init__` process-wide (safe here — this process's only
      job is running these ONNX models) so any session created WITHOUT an explicit
      `sess_options` gets the configured thread count; an explicit caller-provided
      `sess_options` is still respected untouched. **Verified**: loaded a real model through
      the patched path, and confirmed explicit overrides aren't clobbered.
- [x] **Auto-restart on hardware setting change**: gpu_vendor/cpu_threads are baked into the
      ONNX session at load time, so `supervisor.sync_settings()` detects a change and calls
      `request_self_restart()` (same delayed-SIGTERM mechanism as the existing Restart
      button). **Real restart-loop bug caught + fixed during verification**: the fresh process
      reloads `config.yaml` from disk on restart, which still had the OLD default — so
      `sync_settings` would detect a "change" all over again next cycle and restart forever.
      Fixed by persisting the resolved values to `config.yaml` (`_persist_hardware_settings`)
      BEFORE restarting. **Verified live end-to-end**: changed `cpu_threads` via Odoo →
      server logged `hardware settings changed (cpu_threads→multi(7))` → process exited →
      `config.yaml` confirmed updated on disk → relaunched → came up with `threads=7`, on
      the correct value, with NO further restart-loop warnings over multiple sync cycles.
      No systemd on this dev box, so the process needed a manual relaunch after — documented
      as expected (matches the pre-existing Restart button's caveat).

## Phase 6h — Live-view hang fix + Camera Wall event strip (DONE 2026-07-22)
- [x] **Diagnosed and fixed a real perceived-hang bug**: `cpu_threads=multi` (set during the
      prior session's live testing) meant recognition inference used 7 of 8 cores — when a
      detection fired, it starved the CPU time the MJPEG streaming thread needed, showing up
      as the live view visibly stuttering/hanging right at the moment something was
      recognized. Reset to `auto` (2 threads on this colocated 8-core box) through the real
      Settings → auto-restart pipeline; **verified live**: server logged the change, exited,
      came back at `threads=2`, cameras back online, zero restart-loop warnings.
- [x] **Camera Wall top event strip**: a horizontally-scrolling row of the latest detections
      across EVERY camera and event type (known face / unknown face / attendance / plate),
      newest first, with thumbnail + label + camera + "Xm ago", polled every 5s. New
      `/face_attendance/recent_events` endpoint merges and sorts all four event models
      (`face.recognition.event`, `face.unknown.visitor`, `face.attendance.event`,
      `face.plate.event`) by timestamp, reusing each record's `media_thumb_url` (falls back
      to `/web/image` when the bytes are locally uploaded). **Verified live**: real merged,
      correctly-sorted events with working signed thumbnail URLs; confirmed the page template
      renders cleanly via `ir.qweb._render`.
- [x] Confirmed to the user: the Camera Wall/Live View pages are fully custom HTML/CSS/JS (not
      generic Odoo widgets), so a polished, responsive, dark-themed UI comparable to the Imou
      app is achievable within this stack — native-camera-only features (local SD storage,
      the camera's own push notifications, PTZ) are out of scope since those live in camera
      firmware, not this software.

## Phase 6i — Event strip visibility fix, manual Record, audio Listen (DONE 2026-07-22)
- [x] **Event strip thumbnails**: images were legitimate (200 OK, real JPEG bytes) but
      unreadable — low-contrast IR night photos on a solid dark card. Fixed with CSS
      `filter:brightness(1.35) contrast(1.15)`, visible card borders, an `onerror` fallback to
      a placeholder icon, horizontal scroll with left/right arrow buttons
      (`scrollBy({left:±340})`), and a "justIn" highlight on the newest card that only fires
      on genuinely new arrivals (tracked via `ts|camera` key), not every 5s poll. **Verified
      live**: real signed thumbnail URL fetched → 92×129 JPEG, 200 OK.
- [x] **Manual Record button** (Live View + Camera Wall): open-ended start/stop, buffers
      frames in `CameraWorker._manual_buffer` while active, encodes via the same
      `frame_encode.encode_frames_to_mp4()` helper the automatic clip recorder uses (extracted
      to `server/app/frame_encode.py` to share it), saves to `server/data/manual_clips/`
      **only** — `ManualRecorder` never references `self.queue`, so no `face.recording` row,
      no upload, no signed link is ever created. Odoo's `/face_attendance/camera/<id>/
      record_start|record_stop` controller routes just proxy the click to the server's
      `/api/camera/record/start|stop/{cam_id}` and relay the JSON for a toast + a pulsing
      "⏺ Stop" indicator while active. **Verified live end-to-end** through the real Odoo
      controller (not just the server API directly): started → stopped → real playable MP4 on
      disk (65KB, 3.7s) → Odoo's `queue.total` in `/health` unchanged by the operation,
      confirming the "don't store manual record in Odoo" constraint holds.
- [x] **Audio Listen** (Live View + Camera Wall, one-way): confirmed via `ffprobe` that the
      camera's main RTSP stream (`subtype=0`) carries AAC audio. New `/audio/{cam_id}` FastAPI
      endpoint runs a dedicated per-listener `ffmpeg` transcoding that stream to MP3
      (`-vn -acodec libmp3lame -b:a 64k`), streamed via `StreamingResponse`; the subprocess is
      killed when the browser's `Audio()` disconnects. No auth header (matches `/live/{cam_id}`
      — the URL itself is the capability, same as the existing MJPEG pattern). **Verified
      live**: real MP3 file captured (32KB/5s, `MPEG ADTS layer III, 64kbps, 16kHz mono`).
      On the Camera Wall only one tile can listen at a time (clicking a new tile's 🔊 stops the
      previous one) — five simultaneous audio streams would just be noise.
- [ ] **Two-way talk**: NOT implemented. Needs feasibility research against the actual
      Dahua-OEM firmware (`/cgi-bin/audio.cgi?action=postAudio` or ONVIF backchannel) before
      building — didn't want to ship a button that silently doesn't work. Flagged to the user.

## Phase 6j — Auto-quality HD bug + Camera Wall quality selector (DONE 2026-07-22)
- [x] **Real bug**: cameras on `Video Quality = Auto` were structurally capped BELOW the
      camera's real HD resolution forever — `_AUTO_LADDER` only ever contained
      `["medium", "low"]`, both of which use the RTSP **substream** (subtype 1), never the
      main stream (subtype 0 = `high`). Only cameras explicitly set to `high` got true HD.
      Fixed: ladder is now `["high", "medium", "low"]` — auto tries the real HD stream first
      and only degrades on genuine repeated connect failures (existing downgrade/upgrade
      logic unchanged, so a flaky link still self-protects). **Verified live**: Home Cam
      (`.142`, auto) now connects at `high` and a fresh snapshot pull confirmed real
      1920×1080 JPEG bytes (was capped on the substream before); Office NVR channels
      (`.201`-`.205`, currently unreachable from this network regardless) correctly still
      try HD first then fall back — same offline state as before, no regression.
- [x] **Camera Wall Quality selector**: was missing entirely (Live View has always had one) —
      every wall tile silently requested the *full* served frame with no per-viewer
      downscale. Added a global Auto/High/Medium/Low `<select>` in the wall header (same
      `?q=` param + `_PREVIEW_WIDTHS` mechanism `/live/{cam_id}` already supports), applied
      to every tile on change. **Verified live**: `id="qualitySel"` renders with all 4
      options in the actual page HTML after module upgrade.

## Phase 6k — Heartbeat latency, GPU visibility, Hybrid CPU/GPU benchmark (DONE 2026-07-22)
- [x] **Heartbeat latency**: `odoo_ping_ms` was never a network ping — it's full wall-clock
      time for the heartbeat HTTP request, including a `write()` per camera on `mail.thread`-
      inherited models (`face.server`/`face.camera`), which adds tracking/activity overhead on
      every write even for silent monitoring fields. Fixed with `tracking_disable=True`
      (verified against the actual installed `mail_thread.py` source, not assumed). Measured
      before/after: was 45–130ms, settled to 45–60ms after the fix; remaining latency is this
      dev box's CPU being shared with the recognition workload, not real network distance.
- [x] **GPU visibility on Camera Wall**: the corner overlay's `GPU:` row only ever queries
      `nvidia-smi`, so it read "none" on this Intel-iGPU laptop even though the iGPU WAS
      detected by the separate auto-optimize logic. Added a `hardware` line to
      `/face_attendance/metrics` (sourced from `face.server.optimize_summary`) and rendered it
      under the overlay — now shows the real vendor/model/thread-count/usability status.
      **Verified live**: real summary string rendered in the actual page HTML.
- [x] **Hybrid GPU/CPU mode** (new `gpu_vendor` option, now the default): benchmarks a REAL
      inference pass — the actual w600k_r50 face-embedding model this app runs per detected
      face, not a synthetic benchmark — on CPU vs the detected GPU at startup/on-settings-
      change, and keeps whichever measured faster. Existing modes (auto/none/nvidia/intel/amd)
      unchanged; these remain mutually exclusive (one execution mode runs at a time — the CPU
      provider itself can never be fully "disabled" since onnxruntime always keeps it as the
      automatic fallback, explained in the field's help text so the request for a "disable
      CPU" toggle wasn't silently ignored).
  - **Real correctness bug caught and fixed before shipping**: `OpenVINOExecutionProvider`
    silently runs on its OWN CPU plugin (a different, legitimately faster CPU backend) unless
    explicitly told `device_type: GPU` — without that, the benchmark would have compared two
    CPU backends and mislabeled the win as "GPU faster". Fixed by requesting `device_type:
    GPU` explicitly. **Second bug**: even with that, onnxruntime can silently fall back to CPU
    with NO Python exception and `get_providers()` still lying about which device is active —
    verified live (before the system GPU driver was installed, requesting the GPU device
    printed `[OpenVINO] Device GPU is not available` straight to the process's stderr file
    descriptor and returned an apparently-healthy CPU session anyway). Fixed by capturing fd 2
    directly around session creation and checking for that message, rather than trusting the
    public API. Verified this catches the failure case correctly, then re-verified genuine
    GPU wins after the driver was installed (see below) — both paths tested, not assumed.
  - **Installed `onnxruntime-openvino` + the system `intel-opencl-icd` driver** (the latter run
    by the user via sudo, since I can't supply a password) and reran the now-corrected
    benchmark: Intel UHD 620 iGPU measured **~2.2x faster than CPU** for this model (~110ms vs
    ~250ms per face, reproduced across multiple runs). Confirms this benchmark step is
    necessary, not cosmetic — an iGPU being physically present doesn't mean it's usable.
  - **Verified end-to-end through the real Odoo→server settings-sync path** (not just calling
    the benchmark function directly): set gpu_vendor=hybrid in Odoo, server picked it up next
    sync cycle, ran the benchmark, logged the real ms numbers, and since the resolved provider
    happened to match what was already loaded, correctly skipped an unnecessary restart.
  - **Real bug #3 caught in that same verification**: the mode label (`hybrid`) wasn't being
    persisted to `config.yaml` when no restart was triggered (only restart-triggering changes
    were persisted before) — a plain process restart later would've silently reloaded the
    stale `auto` label and skipped hybrid's benchmark forever. Fixed in
    `supervisor.sync_settings`; verified live — `config.yaml` now correctly shows
    `gpu_vendor: hybrid` after the sync cycle.
- [x] **First-run driver-install prompt**: on first interactive start, if a GPU is detected but
      its onnxruntime package isn't installed, asks whether to `pip install` it now (default:
      skip, exactly as asked — safe/reversible, no sudo). The system-level driver command
      (e.g. `sudo apt-get install -y intel-opencl-icd`) is only ever printed, never
      auto-executed, since that needs a password this script doesn't have.
- [x] **`requirements.txt` rewritten** — was still Phase-1-only placeholder text with
      insightface/onnxruntime commented out as "install later"; now reflects the actual
      working venv (verified via `pip list --format=freeze` against the real installed
      packages) plus a documented, mutually-exclusive GPU-vendor install section.

## Backlog / future
- [ ] DVR/NVR multi-channel ingest.
- [ ] WebRTC feed; liveness/anti-spoof; cross-camera re-ID; after-hours alerts.
- [ ] Two-way talk (see Phase 6i) — pending Dahua/ONVIF backchannel feasibility check.
