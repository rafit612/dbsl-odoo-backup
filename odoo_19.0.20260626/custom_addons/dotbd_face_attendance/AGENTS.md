# AGENTS.md — conventions for AI/dev contributors

Shared rules for anyone (human or AI) building this project. Complements
[CLAUDE.md](CLAUDE.md); read [ARCHITECTURE.md](ARCHITECTURE.md) + [PLAN.md](PLAN.md) first.

## Repo layout
```
dotbd_face_attendance/
├── README.md ARCHITECTURE.md PLAN.md TODO.md AGENTS.md CLAUDE.md CLAUDE.local.md
├── docs/                     # diagrams, ADRs, API samples
├── __manifest__.py __init__.py   # Odoo module (added Phase 2)
├── models/ controllers/ views/ security/ data/   # Odoo (added Phase 2+)
└── server/                   # standalone app — NOT imported by Odoo
    ├── config.yaml .env.example requirements.txt
    ├── app/ (ingest/ recognition/ tracking/ decision/ odoo_client/ api/)
    ├── models/               # cached recognition models (git-ignored)
    └── systemd/
```
> `server/` is deliberately inside the addon folder for one-repo cohesion, but Odoo never
> imports it (not referenced in `__init__.py`). It runs as its own service.

## Boundaries (do not cross)
- Heavy work (decode/detect/recognize/track) → **server only**.
- Odoo → storage, `hr.attendance`, views, live-feed embed, gallery endpoint.
- Talk between them → REST + API key (server→Odoo push; server pulls gallery).

## Interfaces to keep stable
- `RecognitionBackend` (detect+embed) — CPU now, GPU later.
- `Tracker` (assign/track `track_id`).
- `AttendanceDecider` (+ `PresenceStateMachine`) — the in/out brain; modes are swappable.
- REST contract under `/face_attendance/api/*` — version it; changes are breaking.

## Definition of done (every change)
1. Works on CPU within the camera budget.
2. Tolerant of Odoo downtime (queue + retry, idempotent).
3. No secrets committed; no hardcoded IPs/passwords.
4. [TODO.md](TODO.md) updated; docs updated if shape changed.
5. Camera-touching changes verified with a real frame; no password sweeping.

## Style
- Python 3.11, type hints, `black` + `ruff`. Odoo code matches `dotbd_hr_zk_attendance_suite`
  conventions (headers, versioning `19.0.x.y.z`, category `Human Resources/Attendance`).
