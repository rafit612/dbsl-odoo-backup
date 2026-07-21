# CLAUDE.md — project instructions

Instructions for Claude Code when working in `dotbd_face_attendance`. These override
default behavior for this project.

## What this project is
Face-recognition attendance: a **standalone server app** (heavy: RTSP + recognition) +
an **Odoo 19 CE module** (light: storage, `hr.attendance`, live-feed embed). Read
[ARCHITECTURE.md](ARCHITECTURE.md), [ODOO.md](ODOO.md) (Odoo half),
[server/README.md](server/README.md) (server half), and [PLAN.md](PLAN.md) before writing code.

**Progress:** Phase 0 ✅, Phase 1 ✅ (server streams), Phase 2 ✅ (Odoo module installs on a
real Odoo 19 DB; REST round-trip verified). Next is Phase 3 — recognition + enrollment sync.
Always check [TODO.md](TODO.md) for the live state. Deferred client features are in
[FEATURES_BACKLOG.md](FEATURES_BACKLOG.md).

## Testing the Odoo module (verified recipe)
`pg-start.sh` then from `odoo_19.0.20260626/odoo-19.0.post20260626/`:
`../venv/bin/python -m odoo -c ../odoo.conf -d test_face --without-demo=all -i dotbd_face_attendance --stop-after-init`.
Run it live with `--db-filter='^test_face$' --http-port=8072`. Never test-install into the
real `odoo19ce` DB — use a throwaway.

## Running the server
`cd server && . .venv/bin/activate && python run.py` → http://localhost:8899/ .
Config in `server/config.yaml`; secret `FACE_API_KEY` in `server/.env`. Needs `ffmpeg`.
Deps in `server/.venv` (Python **3.12** — onnxruntime has no 3.14 wheels). Set
`recognition.enabled: true` to run face recognition (buffalo_l model in `server/models/`).

## Cameras are DYNAMIC (from Odoo) — do not add them to config.yaml
Cameras & servers are configured in the Odoo module. The server pulls `GET /cameras` from
Odoo and reconciles workers on an interval / on `POST /api/sync`. Credentials live on
`face.camera` (manager-only). "Test Connection" → server `POST /api/camera/test` → ffprobe.
`config.yaml` cameras are a dev-only fallback when Odoo is unreachable at first start.

## Verify against live, trusted sources
When leaning on any external library, model, or architecture pattern, **check the current,
popular, trusted upstream** (official repo/docs, well-known projects like Frigate/InsightFace)
rather than relying on memory — versions and best practices move. State what you checked.
Example already applied: ffmpeg-over-OpenCV decode + motion-gate verified against Frigate;
OpenCV-via-InsightFace verified against `deepinsight/insightface` setup.py (Jul 2026).

## Golden rules
1. **Never** decode RTSP or run face recognition inside an Odoo worker. All heavy work is
   in `server/`. Odoo stores structured results + thin images only.
2. **Attendance = `hr.attendance`.** Do not invent a parallel attendance model; keep the
   audit trail in `face.attendance.event` and link to the real `hr.attendance`.
3. **Secrets never in the repo or Odoo data.** Camera/RTSP passwords + API keys live in
   the server's `.env` / config and in [CLAUDE.local.md](CLAUDE.local.md) (git-ignored).
4. **Decision logic is pluggable** — implement modes behind the `AttendanceDecider`
   interface; don't hardcode entry/exit assumptions. Client picks the mode.
5. **Keep docs in sync.** After any change, update [TODO.md](TODO.md) and, if the shape
   changes, [PLAN.md](PLAN.md)/[ARCHITECTURE.md](ARCHITECTURE.md). (Same discipline as the
   installment module docs.)

## Odoo 19 gotchas (learned the hard way here)
- Views use `<list>` (not `<tree>`); chatter is `<chatter/>`; `res.groups` has no `category_id`.
- **Field renames:** `res.users.groups_id` → **`group_ids`**; `res.groups.users` → **`user_ids`**
  (computed extras: `all_group_ids`, `all_user_ids`).
- **Granting a group to admin:** don't write to `base.user_admin` (it's `noupdate="1"`, so the
  write is skipped on load). Instead assign from your OWN group record:
  `<field name="user_ids" eval="[(4, ref('base.user_admin'))]"/>`.
- Translatable char fields are jsonb keyed by lang (`en_US`), so `name->>'en'` in raw SQL is
  often NULL — verify via `odoo shell` (app level), not `->>'en'`.
- A root app menu is hidden until the user is actually in its `groups` — implied_ids grants
  downward, never upward.
- **`_sql_constraints` is gone** — use class-level `_name = models.Constraint('unique(x)', "msg")`.
  The old list is silently ignored (no DB constraint created), so idempotency/uniqueness
  quietly breaks if you don't migrate.
- **Search `<group>`** (group-by) takes NO `expand`/`string` attrs in Odoo 19; use a bare
  `<group>` with `<filter ... domain="[]" context="{'group_by':'x'}"/>` children.
- An **`act_url` menuitem must never be the first child** in the app's menu tree — clicking
  the app icon auto-opens the first sub-menu, so a first-position `act_url` (e.g. Setup
  Guide, Camera Wall) hijacks the whole UI into that external page instead of showing the
  app. Keep a real `ir.actions.act_window` first (e.g. Presence Board); put `act_url` items
  last (high `sequence`).

## Odoo 19 conventions (this repo)
- Run Odoo with `python -m odoo` (no `odoo-bin`); Postgres via `pg-start.sh`. See the
  user's `odoo-dev-environment` memory for API gotchas.
- Author/copyright header style: match `dotbd_hr_zk_attendance_suite`
  (Dot BD Solutions Limited, Author: Rafiur Rahman Rafit).
- Version string style: `19.0.x.y.z`.
- Module category: `Human Resources/Attendance`.

## Server app conventions
- Python 3.11, type hints, `ruff`/`black` clean. Recognition behind a `RecognitionBackend`
  interface (CPU onnxruntime now; GPU later). Tracker behind a `Tracker` interface.
- Everything configurable via `config.yaml`; secrets via env. No hardcoded IPs.
- Must tolerate Odoo being down (SQLite queue + retry). Idempotent pushes.

## Testing / verifying
- Prove camera changes with a real frame (`ffprobe`/`ffmpeg`) before wiring logic.
- Beware Dahua/Imou **account lockout** — never sweep passwords; one clean attempt.
- Keep **AP/client isolation OFF** on the WiFi or nothing on the LAN is reachable.

## Handy references
- Working test cam `.142`: `rtsp://admin:<pass>@192.168.10.142:554/cam/realmonitor?channel=1&subtype=0`
  (main), `subtype=1` (sub). Password in `CLAUDE.local.md`.
- Existing biometric suite to integrate/coexist with: `../dotbd_hr_zk_attendance_suite`.
