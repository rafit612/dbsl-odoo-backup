# DotBD Face Attendance

Face-recognition attendance for Odoo 19 Community. Cameras (Imou/IP/DVR/NVR) →
a standalone **server application** does the heavy lifting (RTSP decode + face
recognition + presence logic) → results are pushed into an **Odoo module** that
creates attendance records, logs unknown visitors, and shows a live feed.

> **Author:** Rafiur Rahman Rafit — Dot BD Solutions Limited
> **Status:** Phases 0–5 ✅. Phase 3 recognition **runtime-verified** (buffalo_l inference all
> pass). **Dynamic cameras** ✅ — add/configure/test cameras & servers from Odoo, the app
> auto-syncs them (no static config). Phase 5b core built (storage recycling, purge button);
> remaining 5b (device loop-record, retention sync) planned.

## Two components

| Component | Folder | Runs where | Job |
|-----------|--------|-----------|-----|
| **Server app** | `server/` | Your Linux server (CPU) | RTSP ingest, face detect+recognize, track people, decide check-in/out, snapshot unknowns, push to Odoo, serve live feed |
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

## Heavy vs light — the golden rule

All CPU/GPU-heavy work (video decode, detection, recognition, tracking) lives in the
**server app**. Odoo only stores structured results and thin images. Never decode RTSP
or run recognition inside an Odoo worker.

## Docs

- [ARCHITECTURE.md](ARCHITECTURE.md) — components, data flow, models, APIs, decision strategies
- [ODOO.md](ODOO.md) — the Odoo module: models, REST endpoints, security, install
- [server/README.md](server/README.md) — the server app: layout, how to run
- [PLAN.md](PLAN.md) — phased implementation plan
- [TODO.md](TODO.md) — task checklist (source of truth for progress)
- [FEATURES_BACKLOG.md](FEATURES_BACKLOG.md) — deferred "do last" features (audio, PTZ, multi-cam, alerts…)
- [AGENTS.md](AGENTS.md) — conventions for AI/dev contributors
- [CLAUDE.md](CLAUDE.md) — project instructions for Claude Code
- [CLAUDE.local.md](CLAUDE.local.md) — local-only notes: IPs, test creds (git-ignored)

## Quick start (server, Phase 1)

```bash
cd server && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml && cp .env.example .env   # set CAM*_PASS
python run.py        # → http://localhost:8899/  (live grid)
```
