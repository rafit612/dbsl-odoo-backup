# Kormi HR — Implementation Plan

**Companion to:** `ARCHITECTURE.md`
**Date:** 2026-09-09

Nine phases. Each phase ends in something demonstrable and, where it touches Odoo, something
installable on all three versions. Phases 0–3 are strictly sequential; 4–7 can overlap once the
repository seam (Phase 3) exists.

---

## Phase 0 — Ground truth (½ week)

Before writing anything, remove the unknowns that would force rework later.

1. Stand up three throwaway databases: 18.0, 19.0, 19.5. Use the existing workspaces
   (`pg-start.sh`, `python -m odoo`, per-version venv where present).
2. On each, install the relevant biometric suite(s) and create: one internal HR manager, one
   internal employee, one **portal** user linked to an `hr.employee`.
3. **Prove the two load-bearing assumptions by hand, with curl, before designing around them.**
   - Mint a key: `env['res.users.apikeys'].with_user(portal).sudo()._generate('rpc','test',expiry)`
   - Authenticate: `POST /web/session/authenticate` with `password = <key>` → expect a session
   - Confirm the portal session **fails** on `call_kw` against `hr.attendance` (it must)
   - Confirm a trivial `auth='user'` controller with `sudo()` **succeeds** for that same session
   - Repeat all four on 19.5 specifically — it has the most divergence
4. Record the exact request/response of each in `docs/PROTOCOL_NOTES.md`.

**Exit:** a `curl` transcript per version proving token auth works and the plane split is real.
If any of this fails, the architecture changes — which is precisely why it comes first.

---

## Phase 1 — Backend skeleton (1.5 weeks)

`dotbd_kormi_hr`, installable on all three versions, doing almost nothing.

- `_compat.py` with the `JSON` constant and version probes
- Models: `kormi.config` (singleton), `kormi.access.grant`, `kormi.site`, `kormi.device`,
  `kormi.audit.log`
- Security: groups that **never** imply `base.group_user`; ACLs; record rules
- Views: settings, grants, sites, devices, audit log
- Endpoints: `/kormi/api/v1/info`, `/kormi/api/v1/capabilities`
- `@requires_grant(...)` decorator, plus the test that enumerates the routing map and fails if any
  `/kormi/api/v1/portal/*` route lacks it

**Version strategy:** write on 19.0 first, then backport to 18.0 and forward-port to 19.5 in the
same phase. Do not let the branches drift — the diff between them should stay small enough to read.

**Exit:** installs clean on 18.0, 19.0, 19.5. `/capabilities` returns a correct matrix in all four
biometric-module configurations.

---

## Phase 2 — Token authentication (1 week)

- `POST /kormi/api/v1/auth/enroll` — credentials in, key out, once
- `POST /kormi/api/v1/auth/refresh` — silent renewal at T-14 days
- `POST /kormi/api/v1/auth/revoke` — logout, and revoke-all from Odoo
- *Generate Mobile Token* button on the grant form, showing the key once with a copy affordance
  (this is the path for **"I will provide the token"**)
- `kormi.device` list view: device, last seen, key index, revoke button

**Watch for:** `.with_user(target).sudo()`, scope exactly `'rpc'`, `scope` required on 19.5,
`_generate` **not** the public `generate` (19.5 gate). Each of these has a test.

**Exit:** a portal user enrols on a phone once, then authenticates by token on every subsequent
launch, on all three versions. Revoking from Odoo locks them out on next call.

---

## Phase 3 — Flutter merge, mechanical half (2 weeks)

No new features. Get one repository that compiles and runs.

1. New repo `kormi_hr` seeded from `mobo_employee` (the layering that survives).
2. Rename `mobo_employees` → `kormi_hr` throughout; bundle IDs, app label, launcher icons.
3. Resolve every dependency conflict in §7.3 of the architecture. **`hugeicons` 0.0.11 → 1.x is
   its own commit, done first**, because it touches the most files and blocks everything else.
   Move `bloc_test` to `dev_dependencies`.
4. Port `mobo_attendance/lib/` into `features/` — Blocs intact, imports rewritten, no behaviour
   change. Port `CommonWidgets/` into `shared/`, de-duplicating against the employee app's
   `shared/widgets/` (both have `mobo_checkbox`, `data_loss_warning_dialog`, snackbars — pick one
   of each).
5. Merge `THIRD_PARTY_LICENSES.md` from both. Licence obligation, not optional.
6. Define `AttendanceRepository` / `EmployeeRepository` / `LeaveRepository` interfaces and move
   today's `call_kw` code behind them unchanged as the Plane A implementation.

**Exit:** `flutter build apk --release` succeeds; every screen from both source apps reachable and
working against a 19.0 server as an internal user. Zero regressions.

---

## Phase 4 — Portal plane, read (1.5 weeks)

- Backend: `/portal/attendance/list`, `/detail`, `/summary`, `/employee/profile`, grant-scoped
- Flutter: `KormiApiAttendanceRepository`, portal shell, plane selection at login
- Capability-driven rendering — nothing drawn that the backend can't serve

**Exit:** a portal user logs in with a token and sees their own attendance. Scope widening
(`team`, `department`) verified against the grant, including the negative cases.

---

## Phase 5 — Portal plane, write (1.5 weeks)

The requirement with the most audit exposure: a non-user editing attendance.

- `/portal/attendance/edit` behind `can_edit_attendance`
- Every write to `kormi.audit.log`: who, target employee, before, after, IP, device, GPS
- Optional approval workflow (`kormi.config.portal_edit_requires_approval`) — edits land as
  proposals a manager confirms
- Flutter edit UI, with the audit trail visible to the person editing

**Exit:** a portal user edits an attendance record; the change is applied, fully audited, and
visible in Odoo with attribution. Denial paths tested as carefully as success paths.

---

## Phase 6 — GPS, geofence, check-in (2 weeks)

- `kormi.site` with lat/lon/radius/IP-CIDR
- Zone resolution: biometric device geofences → `kormi.site` → none
- Separate `geofence_enabled` (blocks) and `office_fence_enabled` (display only)
- `/attendance/toggle` with GPS, mock-location reporting, IP check, rejected attempts recorded
- Adaptive `hr.attendance` GPS field probe (port from `messenger_api:7425`)
- Flutter: permission flow, live distance-to-site, honest failure messages ("340 m from Head
  Office, limit 200 m"), `isMocked` reporting
- `hr.attendance` form view patch so app-sourced GPS is visible despite `in_mode == 'manual'`
  (port from `attendance_location_views.xml`)

**Exit:** check-in/out from a phone with GPS on all three versions; geofence blocks correctly and
explains itself; map shows zones; spoofing signals reach Odoo.

---

## Phase 7 — Biometric suite integration (1.5 weeks)

Only reachable when a suite is installed; degrades silently when not.

- Unified punch stream (ZKTeco / Hikvision / combined)
- Late check-in list and approvals
- Device status, roster, anomalies
- Payroll cards **read-only**, gated on `group_dotbd_payroll_visible`

**Exit:** all four backend configurations exercised. With no suite installed, none of this is
drawn and nothing errors.

---

## Phase 8 — Branding, design pass, release (2 weeks)

- Kormi HR identity: keep `#C03355` as primary (already shared by both apps — no reason to churn),
  new logo, splash, launcher icons, Dot BD Solutions Limited attribution
- Consolidate the two colour systems. `mobo_employee/lib/core/const/all_design.dart` currently
  holds ~60 hex constants named after their own hex values (`colorF9EAED`, `color6A7282`) — replace
  with semantic tokens. This is the single biggest UI-maintainability win available.
- Dark mode audit across ported screens (the attendance app's screens have not been checked)
- Accessibility: contrast, tap targets, screen-reader labels
- Store listings, privacy policy (**mandatory** — the app collects location), release signing

**Exit:** signed release builds, store-ready.

---

## Cross-cutting

**Testing.** Per phase, not at the end.
- Odoo: `TransactionCase` per endpoint, both grant-allowed and grant-denied paths; module installs
  on all three versions in CI
- Flutter: `bloc_test` for ported Blocs, widget tests for the portal shell, a fake repository so
  UI tests never need a server

**Documentation.** `AGENTS.md`, `PLAN.md`, `TODO.md`, `TASKS.md` inside the module, updated with
every change — the same discipline used in `installment_management`.

**Versioning.** Bump the manifest version on **every** change that adds a stored field. A new
stored field with an unchanged manifest version is an `UndefinedColumn` crash on Odoo.sh.

---

## Sequencing

```
Phase 0 ─ Phase 1 ─ Phase 2 ─┐
                             ├─ Phase 4 ─ Phase 5 ─┐
Phase 3 ─────────────────────┘                     ├─ Phase 8
                             └─ Phase 6 ─ Phase 7 ─┘
```

Phases 0–3 are sequential. 4–7 overlap once the repository seam exists. Phase 8 needs everything.

**Rough total: 13–15 weeks** for one backend developer and one Flutter developer working in
parallel from Phase 3. The estimate assumes no scope added mid-flight; the open decisions in
ARCHITECTURE.md §11 should be closed before Phase 4 starts, because two of them (offline check-in,
face attendance) would change Phase 6 substantially.
