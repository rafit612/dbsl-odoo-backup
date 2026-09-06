# FaceNet Attendance

AI face-recognition attendance for Odoo 19 Community. Cameras (Imou/IP/DVR/NVR) →
a standalone **server application** does the heavy lifting (RTSP decode + face
recognition + presence logic) → results are pushed into an **Odoo module** that
creates attendance records, logs unknown visitors, and shows a live feed.

> **Author:** Rafiur Rahman Rafit — Dot BD Solutions Limited
> **Status:** feature-complete through Phase 8c (see [TODO.md](TODO.md) for the full, dated
> changelog). Beyond the original plan: a drag-drop multi-floor map editor with live/history
> tracking dots, freeform zones shared between Live View and the floor map (restricted/
> visitor allow-lists + time windows, alarms), lunch/break tracking, AI furniture detection +
> zone-shape/layout cleanup, multi-vendor GPU support, a lightweight (clothing+height)
> appearance bridge AND full whole-body Re-ID (both label-only, see below), automatic
> unknown-visitor de-duplication, and a corner-bracket HUD visual style on the live overlay.
> The server app lives in its own separate folder/repo, `dotbd_face_attendance_server`, a
> sibling of this Odoo install — not nested inside this module.

## Two components

| Component | Folder | Runs where | Job |
|-----------|--------|-----------|-----|
| **Server app** | `../dotbd_face_attendance_server` (separate folder, sibling of the Odoo install) | Your Linux server (CPU) | RTSP ingest, face detect+recognize, track people, decide check-in/out, snapshot unknowns, push to Odoo, serve live feed |
| **Odoo module** | this addon | Odoo 19 CE | Store config + events, create `hr.attendance`, unknown-visitor log, embed live feed, expose enrolled people's photos to the server |

## What it does (v1)

- Recognizes enrolled **employees** (`hr.employee`) and **contacts/residents/guests** (`res.partner`).
- **Check-in** when a known person arrives, **check-out** when they leave.
- Does **not** re-check people who are simply moving around inside the covered area (presence state machine).
- **Unknown person** → save snapshot(s) + a movement/track record.
- Odoo users can browse all records and, when needed, watch the **live feed**.
- **Data retention & deletion**: manual delete, time-based auto-purge (1 week / 2 weeks /
  custom / never), storage-cap recycling (delete oldest to make room, like an NVR), and the
  camera/DVR/NVR's own "overwrite when full" loop recording.
- **Floor Map + zones**: a drag-drop multi-floor editor with rotatable walls/furniture/camera
  icons and coverage cones; freeform desk/chair/restricted/visitor zones drawable from either
  a camera's Live View or the floor map itself; live + movement-history tracking dots on the
  floor map (exact-desk accuracy when a zone is linked to a floor icon, an approximate
  distance estimate otherwise); restricted-zone/time-window violations raise an alarm.

## Advanced tracking accuracy — what's built vs not

- **Built — lightweight**: an "appearance bridge" using clothing color + rough height as a
  short-lived, soft hint — ONLY smooths a live label ("Name (unconfirmed)") when a face
  briefly fails to match.
- **Built — whole-body re-identification (real neural network)**: `person_reid_enabled`
  (Settings, off by default, Fast/Accurate quality) uses an actual pre-trained embedding
  model (OpenVINO Open Model Zoo, Apache-2.0) to recognize someone by their whole-body
  appearance — works ACROSS different cameras and even when no face is visible at all
  (turned away, mask, sunglasses). See TODO.md Phase 7b for the model research/verification.
- **Both, same guarantee**: neither is EVER used for attendance, zone tracking, or
  restricted-zone decisions — those always require a real face match. Both only ever soften
  a live overlay label to "(unconfirmed)".
- **Automatic unknown-visitor de-duplication** (on by default): a periodic server-side sweep
  folds repeat sightings of the same stranger into one, and re-checks unresolved sightings
  against newly-enrolled people — so the reported unknown-visitor count reflects distinct
  people, not distinct sightings. Unlike the two signals above, this only ever makes an
  existing count MORE accurate — it never adds a new kind of tracking.
- **Not built**: individual hand-crafted attribute detectors (clothing logo/pattern/text
  detection, per-accessory classifiers for earrings/cap-style/hairstyle, skeleton/pose-based
  re-id). Deliberately not attempted — no verified, freely-available, trustworthy model
  exists for most of these narrow categories, and collectively they'd mostly re-implement,
  piece by piece and less reliably, what the whole-body Re-ID embedding above already
  captures holistically (clothing color/pattern/texture + body proportions in one learned
  vector). See FEATURES_BACKLOG.md and TODO.md Phase 8b for the full reasoning.

## Heavy vs light — the golden rule

All CPU/GPU-heavy work (video decode, detection, recognition, tracking) lives in the
**server app**. Odoo only stores structured results and thin images. Never decode RTSP
or run recognition inside an Odoo worker.

## Docs

- [ARCHITECTURE.md](ARCHITECTURE.md) — components, data flow, models, APIs, decision strategies
- [ODOO.md](ODOO.md) — the Odoo module: models, REST endpoints, security, install
- `../dotbd_face_attendance_server/README.md` — the server app: layout, how to run
- [PLAN.md](PLAN.md) — phased implementation plan
- [TODO.md](TODO.md) — task checklist (source of truth for progress)
- [FEATURES_BACKLOG.md](FEATURES_BACKLOG.md) — deferred "do last" features (audio, PTZ, multi-cam, alerts…)
- [AGENTS.md](AGENTS.md) — conventions for AI/dev contributors
- [CLAUDE.md](CLAUDE.md) — project instructions for Claude Code
- [CLAUDE.local.md](CLAUDE.local.md) — local-only notes: IPs, test creds (git-ignored)

## Quick start (server)

The server app is a separate folder, `dotbd_face_attendance_server`, a sibling of this Odoo
installation (not nested inside this module):

```bash
cd ../dotbd_face_attendance_server && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml && cp .env.example .env   # set CAM*_PASS
python run.py        # → http://localhost:8899/  (live grid)
```
