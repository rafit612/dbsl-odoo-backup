# Kormi HR

Mobile HR suite by **Dot BD Solutions Limited** — one Flutter app plus one Odoo backend module,
serving both licensed internal users and unlicensed portal users, across Odoo 18.0, 19.0 and 19.5,
Community and Enterprise.

## Documents

| File | What it answers |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | How it works and why. The two-plane design, the permission model, token auth, version differences, the Flutter merge |
| [PLAN.md](PLAN.md) | Nine phases, what each delivers, what "done" means, sequencing and estimate |
| [TODO.md](TODO.md) | Working checklist, per phase, with the version-verification markers |
| [PROTOCOL_NOTES.md](PROTOCOL_NOTES.md) | Backend phases (0–2): exact requests/responses proving every auth claim against live Odoo servers |
| [FLUTTER_NOTES.md](FLUTTER_NOTES.md) | Phase 3: what got merged mechanically, what's blocked on a Flutter SDK, and why |

## The short version

**Two audiences, two data paths.** Internal users keep using `call_kw` exactly as both source apps
do today. Portal users cannot — they have no ACL on HR models, and the existing
`group_attendance_employee` implies `base.group_user`, so granting it would silently convert them
into billable internal users. Portal users therefore talk only to purpose-built controllers that
run `sudo()` after checking a `kormi.access.grant` record. One Dart repository interface hides the
difference from every screen.

**The grant is the hidden key.** `kormi.access.grant` links a portal user to an employee and a set
of per-feature booleans, surfaced inside the biometric suites' UI where you already work.

**Tokens are Odoo's own.** `res.users.apikeys` with `scope='rpc'`, minted by us for portal users,
presented as the password at `/web/session/authenticate`. Works identically on all three versions,
revocable per device, hashed at rest, no custom crypto.

**One app, three shells.** Portal, employee, and manager/admin — chosen at login from
`session_info`, a `/capabilities` probe, and the grant. Features the backend cannot serve are never
drawn.

**Every workplace gets what its Odoo can do.** Odoo 18, 19 or 20, Community or Enterprise: the
app shows what that server really has (Odoo 20 adds check-in photos, polls, favorite chats and
calendar-day time off). What needs one of our modules — Kormi Chat, Kormi AI, an attendance suite —
is shown locked with how to get it (WhatsApp +880 1810-025181, rafit@dotbdsolutions.com); About ‣
What you get lists every feature with the reason for anything missing. See `../FEATURELIST.md`.

## Source material

Built by reading, on 2026-09-09:

- `mobo/mobo_attendance-main` — ~65,400 Dart LOC, `flutter_bloc`, Apache-2.0
- `mobo/mobo_employee-main` — ~40,200 Dart LOC, `provider`, Apache-2.0
- `odoo_18.0.20260626`, `odoo_19.0.20260626`, `odoo_19.5.20260831` — framework sources
- `dotbd_hr_zk_attendance_suite`, `dotbd_hr_hikvision_attendance_suite`,
  `dotbd_hr_zkteco_hikvision` — across all three workspaces
- `dbsl_store/odoo_messenger_api` — ~17,300 Python LOC; the reference for mobile API shape,
  GPS/geofence, graceful module degradation, and device security events

Both Flutter apps are Apache-2.0, so the merge and rebrand are permitted. Both
`THIRD_PARTY_LICENSES.md` files must be merged and shipped.

## Start here

`PLAN.md` Phase 0. It is half a week of curl against three databases, and it exists to prove the
two assumptions the rest of the design rests on before anyone builds on them.
