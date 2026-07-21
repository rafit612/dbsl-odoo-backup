---
name: face-attendance
description: Workflow and context for building the DotBD Face Attendance system (server-side face recognition + Odoo 19 CE module). Use when working on camera ingest, face recognition, attendance decision logic, data retention/purge, or the Odoo bridge module for this project.
---

# Face Attendance — build workflow

Face-recognition attendance: a standalone **server app** (RTSP + recognition, heavy) pushes
results into an **Odoo 19 CE module** (storage + `hr.attendance` + live feed, light).

## Before touching code
1. Read the project docs (in `custom_addons/dotbd_face_attendance/`):
   `ARCHITECTURE.md` → `PLAN.md` → `TODO.md` → `CLAUDE.md`.
2. Check `TODO.md` for the current phase; work the top unchecked item.
3. Secrets (cam passwords, API keys) come from `CLAUDE.local.md` / server `.env` — never commit.

## Golden rules (enforce every time)
- Heavy work (decode/detect/recognize/track) lives in `server/` only — never in an Odoo worker.
- Attendance = real `hr.attendance`; keep audit in `face.attendance.event`.
- Decision logic is pluggable (`AttendanceDecider`: presence-timeout / entry-exit / line-crossing).
- Data retention is first-class: manual delete, time-based purge, and storage-cap recycling
  (delete oldest to make room) — configurable, both Odoo-side and server-side.
- Tolerate Odoo downtime: server buffers to SQLite, retries, idempotent pushes.

## Camera testing discipline
- Verify with a real frame (`ffprobe`/`ffmpeg`) before wiring logic.
- Dahua/Imou lock `admin` after repeated failed logins — one clean attempt, never sweep.
- Keep router WiFi AP/client isolation OFF or the LAN is unreachable.
- Quick live view: `server/` MJPEG bridge (see scratchpad `cam_server.py` prototype).

## After every change
- Update `TODO.md`; update `PLAN.md`/`ARCHITECTURE.md` if the shape changed.
- CPU-budget sane, no secrets committed, no hardcoded IPs.
