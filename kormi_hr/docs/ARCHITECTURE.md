# Kormi HR — Architecture

**Owner:** Dot BD Solutions Limited
**Status:** Design, not yet implemented
**Date:** 2026-09-09

One Flutter application (**Kormi HR**) built by merging `mobo_attendance` and `mobo_employee`,
plus one Odoo backend module (**`dotbd_kormi_hr`**) that serves the app across Odoo 18.0, 19.0
and 19.5, Community and Enterprise, and lights up extra capability when our biometric suites
are installed.

Everything below that describes Odoo behaviour was read out of the three source trees in this
workspace on 2026-09-09, not from memory. File and line references are given so each claim can
be re-checked.

---

## 1. The two audiences, and why they need different plumbing

| | **Plane A — Internal user** | **Plane B — Portal user** |
|---|---|---|
| Who | HR officers, managers, admins, employees with a paid seat | Employees with **no** Odoo seat |
| Odoo group | `base.group_user` + our `group_attendance_*` | `base.group_portal` only |
| Reads/writes HR data via | `/web/dataset/call_kw` (what both apps do today) | **Cannot.** Custom endpoints only |
| Auth | login + password, or API key | API key (token) |
| Cost to customer | 1 licence each | Free |

### The constraint that drives the whole design

Portal users have **no ACL** on `hr.attendance`, `hr.employee` or `hr.leave`. `call_kw` itself is
reachable — it is `auth="user"`, which means *logged in*, not *internal*
(`addons/web/controllers/dataset.py:28` in 19.0/19.5, `:32` in 18.0) — but every ORM call a portal
user makes against HR models dies on access rights.

And the obvious workaround does not exist. Our `group_attendance_employee` carries
`implied_ids = base.group_user`:

```xml
<!-- dotbd_hr_zkteco_hikvision/security/attendance_security.xml:26 -->
<record id="group_attendance_employee" model="res.groups">
    <field name="implied_ids" eval="[(4, ref('base.group_user'))]"/>
```

Put a portal user in that group and Odoo promotes them to an internal user — you have just bought
them a licence. **A portal user can never be granted attendance access through the existing
groups.** This is not a preference, it is arithmetic.

Therefore:

> **Plane B talks only to purpose-built controllers in `dotbd_kormi_hr` that run `sudo()` after
> checking our own grant model. There is no ORM path for portal users.**

Plane A keeps working exactly as both apps work today. We are not rewriting what already ships.

---

## 2. Where the "hidden key" lives

You said the key that decides which portal user gets which access is assigned inside the
zkteco / hikvision modules. The mechanism is a new model, because groups can't do it:

```
kormi.access.grant          (defined in dotbd_kormi_hr, surfaced in the biometric suites' UI)
├── user_id          m2o res.users     — must be a portal user
├── employee_id      m2o hr.employee   — whose data this grant unlocks
├── scope_type       selection         — self | team | department | company | custom
├── department_ids   m2m hr.department — when scope_type = department
├── employee_ids     m2m hr.employee   — when scope_type = custom
├── can_view_attendance      bool
├── can_edit_attendance      bool      — the "non-user can edit" requirement
├── can_checkin_mobile       bool
├── can_view_team            bool
├── can_request_leave        bool
├── can_approve_leave        bool
├── require_geofence         bool
├── site_ids         m2m kormi.site    — geofences this grant is bound to
├── active           bool
└── expires_on       date              — optional auto-expiry
```

Deliberately **additive, per-feature booleans**, not a role enum — the same pattern already proven
in `installment_management`. A grant with everything off is inert; you turn on exactly what that
person should have. There is no grant that implies another grant, so revoking one thing revokes it.

**Placement.** The model lives in `dotbd_kormi_hr` so the module is installable alone. When a
biometric suite is present, that suite's menu gets an extra item pointing at the same model — the
suites do **not** define it, they only surface it. This keeps a single source of truth and avoids
the module having a dependency it cannot always satisfy.

**Server-side enforcement.** Every Plane B endpoint resolves the caller's grant first and derives
the record domain from it. The grant is never sent to the client as a permission the client
enforces; the client only receives it to decide what to *draw*.

---

## 3. Module detection — one app, four possible backends

### 3.0 Why a new module, not code added to an existing suite

The natural question: `dotbd_hr_zk_attendance_suite`, `dotbd_hr_hikvision_attendance_suite` and
`dotbd_hr_zkteco_hikvision` already exist, in production, in all three workspaces — why not put the
grant/token/device logic directly into one of them?

Because those three are **optional, and not one codebase**:

- A customer with **no biometric hardware at all** — core `hr_attendance` only — must still be able
  to get mobile GPS check-in. If the mobile backend lived inside a device suite, that customer
  would have to install an entire biometric device manager (with its payroll engine, roster
  templates, xlsx reports) just to unlock the mobile app.
- The three suites are **three separate codebases** with independently-prefixed group XML IDs (see
  the table below) — that is not this project's choice, it is how they already ship. Putting the
  grant/token logic inside them means maintaining it three times, or watching it drift, which is
  exactly the class of problem the combined suite's own docs describe fixing at the device layer.
- Conversely, a customer running a suite for its actual job — payroll, device management — should
  not be forced into mobile-portal menus and grant records they never asked for.

So `dotbd_kormi_hr` stays thin: it depends on `base, web, mail, hr, hr_attendance, hr_holidays`
only, and **detects** the suites at runtime rather than depending on them.

**It also does not reimplement attendance, leave, or employee data.** Both planes read and write
Odoo's own core models directly — internal users via ordinary `call_kw` (unchanged), portal users
via `controllers/portal.py` doing `request.env['hr.attendance'].sudo().search_read(...)` on the
exact same model, just proxied through the grant check because portal users have no ACL of their
own. The four things this module adds are the four things that exist nowhere else in the stack: the
grant/permission model, the token↔session bridge, device tracking, and the audit log. When a suite
is installed, `/capabilities` exposes its extra models for the app to read — again through the API,
never a reimplementation of what the suite already does.

The biometric suites are detected at runtime, never declared, using the registry-probe pattern
already in production in `odoo_messenger_api/controllers/main.py:7369`:

```python
if 'biometric.device.details' in request.env:
    ...
```

| Installed | Detection | What the app gains |
|---|---|---|
| nothing extra | — | Core attendance, leave, profile, GPS check-in against `kormi.site` |
| `dotbd_hr_zk_attendance_suite` | `'zk.machine.attendance' in env` | Device punches, late-check-in approvals, roster, payroll cards |
| `dotbd_hr_hikvision_attendance_suite` | `'hikvision.machine.attendance' in env` | Same, Hikvision punch stream |
| `dotbd_hr_zkteco_hikvision` | **both** models present | Unified punch stream, both vendors |

All three suites declare **identical group XML IDs** (`group_attendance_employee`,
`group_attendance_officer`, `group_attendance_manager`, `group_attendance_admin`,
`group_payroll_access`, `group_dotbd_payroll_visible`) under different module prefixes — verified
across all six module/version combinations present in this workspace. So capability resolution
tries each prefix in turn and takes the first that resolves:

```python
_SUITE_PREFIXES = (
    'dotbd_hr_zkteco_hikvision',          # combined first — it supersedes
    'dotbd_hr_zk_attendance_suite',
    'dotbd_hr_hikvision_attendance_suite',
)
```

One endpoint, `GET /kormi/api/v1/capabilities`, returns the resolved matrix. The app calls it once
after login, caches it for 24 h, and every screen is built from it. **A feature the backend cannot
serve is never drawn** — no dead buttons, no failing calls. This replaces the current
`ModuleValidationService`, which is hardcoded to `stock`/`product` and is wrong for an HR app
(`mobo_employee/lib/core/services/module_validation_service.dart:36-45`).

Since 2026-09-25 the same answer also carries (all detected from the database, never guessed from
a version number):

| Key | Meaning |
|---|---|
| `platform.version`, `platform.edition` | Odoo 18 / 19 / 20; `community` or `enterprise` (`web_enterprise` installed) |
| `installed_modules` | the three attendance suites plus `dotbd_kormi_chat` and `dotbd_kormi_ai` |
| `odoo_features.checkin_photo` | `hr.attendance.in_image` exists **and** the company's "Take Pictures on Check-In" is on |
| `odoo_features.polls` | `mail.poll` exists |
| `odoo_features.favorite_channels` | `discuss.channel.member.is_favorite` exists |
| `odoo_features.leave_count_days_as` | `hr.work.entry.type.count_days_as` exists |
| `models.recruitment` | `hr.applicant` exists |
| `models.expenses`, `models.expense_reports` | `hr.expense` exists; `hr.expense.sheet` too (Odoo 18 approves reports) |
| `models.approvals` | `approval.request` exists (Enterprise Approvals app) |
| `access.can_use_expenses` / `can_approve_expenses` / `can_see_all_expenses` | linked employee / expense approver groups (or named expense approver) / All Approver or Administrator |
| `access.can_use_approvals` / `can_review_approvals` / `is_approval_officer` | internal user with the app / approver on any request or officer / Approval Officer or Administrator |

Expenses (`controllers/expenses.py`, `/kormi/api/v1/expenses/*`) and Approvals
(`controllers/approvals.py`, `/kormi/api/v1/approvals/*`) run with the caller's own rights and
refuse portal users (`internal_only`). Expense actions go through Odoo's own methods and wizards
(`action_submit` / `action_approve` / `hr.expense.refuse.wizard` / `hr.expense.approve.duplicate`
on 19–20; `hr.expense.sheet` on 18). The `kormi_*` fields on `hr.employee` carry
`groups='hr.group_hr_user'`: without it a non-HR expense approver computing Odoo's own
`can_approve` prefetched them and hr's public-profile check refused the read.

The app keeps one feature catalogue (`app/lib/features/about/about_data.dart`, `kormiFeatures`):
each entry names what it needs, and `AboutSnapshot.status()` returns available, or the one reason
it is not — our missing modules first (they come with WhatsApp / e-mail to get them), then Odoo 20,
then an Odoo setting, then Enterprise / other Odoo apps. The Chat tab and the AI assistant show
`ModuleLockedView` when their module answers `endpoint_missing`.

---

## 4. Authentication

### 4.1 Token flow (portal users, and optional for internal)

Odoo's own `res.users.apikeys` is the token. Verified present and behaviourally identical in
18.0, 19.0 and 19.5 (`odoo/addons/base/models/res_users.py`, `_name = 'res.users.apikeys'` at
line 2350 / 1520 / 1544 respectively).

**Leg 1 — enrolment, once per device.** Either the admin presses *Generate Mobile Token* on the
grant record, or the app posts credentials once to `/kormi/api/v1/auth/enroll`. Server side:

```python
key = env['res.users.apikeys'].with_user(portal_user).sudo()._generate(
    'rpc',                                    # scope MUST be exactly 'rpc'
    f'Kormi HR — {device_label}',
    fields.Datetime.now() + relativedelta(days=180),
)
env['kormi.device'].sudo().create({...})      # audit trail, revocable
```

The key is returned **once** and never again — only its first 8 chars (`index`) are recoverable.

**Leg 2 — every launch after.** The app posts the key to **our own** `/kormi/api/v1/auth/session`.

> ⚠️ **Corrected by Phase 0 (2026-09-09).** This section originally said the app posts to
> `/web/session/authenticate` with `password = <the key>`. **That does not work.**
> `res.users._check_credentials` consults `res.users.apikeys` only inside `if not interactive:`
> (19.0 `res_users.py:386`), and `Session.authenticate` hardcodes `'interactive': True`
> (`odoo/http.py:1242`). An API key presented there returns a bare `AccessDenied` on all three
> versions — measured, not inferred. See `PROTOCOL_NOTES.md` Finding 1.
>
> Keys *do* authenticate on the non-interactive entry points (`/jsonrpc`, `/xmlrpc`), but those
> return no session cookie and can only reach model methods via `execute_kw` — they cannot reach
> `http.route` controllers, so they cannot serve our REST façade.

So we verify the key ourselves and finalize the session directly. Proven on 18.0, 19.0 and 19.5:

```python
uid = request.env['res.users.apikeys'].sudo()._check_credentials(scope='rpc', key=api_key)
if not uid:
    return {'error': 'invalid_api_key'}
user = request.env['res.users'].sudo().browse(uid)
env = request.env(user=uid, su=False)
request.session['pre_login'] = user.login
request.session['pre_uid'] = uid
_finalize_session(request.session, env)   # sets db, login, uid, context, session_token
request.env = env
request.update_context(**request.session.context)
```

`finalize` changed shape in 19.5 — module-level function instead of a `Session` method, with a
byte-identical body. One shim covers all three:

```python
try:                                                  # 19.5
    from odoo.http.session import finalize as _finalize_fn
except ImportError:                                   # 18.0 / 19.0
    _finalize_fn = None

def _finalize_session(session, env):
    if _finalize_fn is not None:
        _finalize_fn(session, env)
    else:
        session.finalize(env)
```

The result is a normal session cookie, so every subsequent call is an ordinary session call — the
transport for the rest of the API is unchanged, as originally intended.

**This is a deliberate bypass of the interactive password check, and it carries obligations:**

- It must be the **only** `auth='public'` route in the module.
- Rate-limit it hard — it is a credential check exposed to anonymous callers.
- Log every attempt, success and failure, with IP and device.
- Check `user.active`, and refuse internal users who have 2FA enabled (`finalize` skips MFA, which
  is correct for a key and wrong for a password).
- Accept the key in the POST body only. **Never** from a query string.

**Constraints, each verified in source:**

- `_generate` inserts `user_id = self.env.user.id`, not a parameter. Minting for someone else
  **requires** `.with_user(target).sudo()`. Getting this wrong is worse than it sounds: `sudo()`
  sets `env.user` to **uid 1 (OdooBot)**, so the key silently authenticates as OdooBot, with no
  error raised. Measured in Phase 0. **Assert the owner after minting.**
- `scope` must be the literal string `'rpc'`. `_check_credentials` filters on it; any other scope
  authenticates nothing. In **19.5 `scope` became `required=True`** (`res_users.py:1551`).
- A key with no expiry needs `env.is_system()` or sudo (`_check_expiration_date`) — `.with_user(
  target).sudo()` sets `env.su = True`, and `is_system()` returns `self.su or ...`, so this holds
  regardless of the target user's own groups. **Policy (revised after Phase 2, per explicit
  direction): tokens are lifetime by default** (`kormi.config.token_lifetime_days = 0`). Access is
  withdrawn by revoking — the device, all of a user's devices, the grant, or the user record — not
  by waiting for a token to lapse; that is a deliberate choice, not an oversight, and it matches
  how `res.users.apikeys` is meant to be used with `sudo()`-minted, revocable keys. An expiry is
  fully supported as opt-in extra hardening (`POST /auth/refresh` rotates the key in place before
  it lapses) for customers who want it, but it is not the default and not required.
- **19.5 only:** `_ensure_can_manage_keys_programmatically()` raises `UserError("Programmatic API
  keys are not enabled")` unless `base.enable_programmatic_api_keys` is set. It gates the *public*
  `generate()` and `revoke()` model methods **only** (`res_users.py:1679, 1717`) — `_generate` is
  not gated. **Use `_generate`. Never call the public `generate`.** Doing so would make the module
  fail on 19.5 and work on 18/19, which is the worst kind of bug.
- The key is a password equivalent. On device it goes in `flutter_secure_storage` (Keystore /
  Keychain), never `SharedPreferences`. On 401 the app wipes it and returns to enrolment.

### 4.2 Password flow (internal users)

Unchanged from today: `OdooClient.authenticate(db, login, password)`. TOTP handling already exists
in both apps and is kept (`mobo_attendance/lib/LoginPages/credetials/pages/totp_page.dart`).

### 4.3 One correctness fix carried over

`UserTypeRoleCheckProvider` currently branches by server version and, on 17/18, reads the
`sel_groups_1_10_11` selection field — a fragile internal field whose name depends on group IDs
(`mobo_employee/lib/features/user_type_role_check/user_type_role_check_provider.dart:60-115`).

`session_info` already returns `is_admin`, `is_internal_user` and `is_public` on **all three**
versions — confirmed in `addons/web/models/ir_http.py` for 18.0, 19.0 and 19.5. The version
branching is unnecessary. One code path, all versions, no magic field names.

---

## 5. Version compatibility: 18.0 vs 19.0 vs 19.5

Everything here was checked in the three trees, not assumed.

### 5.1 Route type — the one that actually bites

| Version | Correct `type=` | Notes |
|---|---|---|
| 18.0 | `'json'` | `'jsonrpc'` **does not exist**; `assert routing['type'] in _dispatchers` fails at load (`odoo/http.py:739`) |
| 19.0 | `'jsonrpc'` | `'json'` still works but logs a deprecation (`odoo/http.py:815-819`) |
| 19.5 | `'jsonrpc'` | same alias + deprecation (`odoo/http/routing_map.py:191`) |

`odoo_messenger_api` already mixes both in one file — `type='jsonrpc'` at line 43 and `type='json'`
at line 4740. Harmless on 19, **fatal on an 18 backport** for every `jsonrpc` route.

Resolution: a single constant per branch.

```python
# dotbd_kormi_hr/controllers/_compat.py
from odoo import release
JSON = 'json' if release.version_info[0] < 19 else 'jsonrpc'

@http.route('/kormi/api/v1/attendance/toggle', type=JSON, auth='user')
```

**The wire format is identical for both** — `{"jsonrpc":"2.0","method":"call","params":{...}}` in,
`{"result":...}` or `{"error":...}` out. So the Dart transport is one implementation for all three
versions. The compatibility problem is entirely server-side.

### 5.2 `json2` — 19.5 only, deliberately not used

19.5 adds a third dispatcher, `routing_type = 'json2'`
(`odoo/http/dispatcher.py:366`): plain JSON body in, plain JSON out, no envelope, real HTTP status
codes on error. It is a better protocol.

**We do not use it in v1.** Adopting it would fork the Dart transport three ways for one version's
benefit. Revisit when 18.0 is dropped.

### 5.3 Other 19.5 changes that affect us

- `odoo/http.py` became the package `odoo/http/` (`dispatcher.py`, `router.py`, `session.py`, …),
  and `Session` methods became module-level functions. `from odoo.http import request, route` is
  unaffected, but anything reaching deeper needs a shim — see §4.1's `_finalize_session`.
- `odoo/addons/web/` moved to top-level `addons/web/`. Affects tooling and greps, not imports.
- **Device-fingerprint session guard.** `session_info` may carry a device check gated on
  `base.session_check_device`, backed by `update_device_fingerprint()`
  (`odoo/http/session.py:375-382`). A mobile session can be invalidated when the fingerprint
  shifts. The app must treat *"was authenticated, now 401"* as **re-auth with the stored token**,
  not as *"log the user out"*. Token auth makes this recoverable and silent; password-only auth
  would strand the user.
- `res.users.role` gained a third value, `group_user_regular` ("Light User") in 19.5 vs two in 19.0
  (`res_users.py:266` vs `:272`). Do not read `role`; use `has_group` / `session_info`.
- **`ir.model.access` and `ir.rule` are merged into a single new model, `ir.access`**
  (`odoo/addons/base/models/ir_access.py`). Discovered during Phase 1 by installing this module on
  19.5 and reading the traceback — not documented anywhere found during this project's research.
  See §5.5, it is significant enough to need its own section.

### 5.4 Odoo 19+ ORM changes the backend module must respect

Already known and confirmed in our own code:

- `res.users.groups_id` → `group_ids`; `groups_id` is not writable on `res.users` — write from the
  group side (`group.write({'users': [(4, uid)]})`). See the extended comment block in
  `dotbd_hr_zkteco_hikvision/models/res_users.py:1-24`, which documents this the hard way.
- `res.groups.category_id` no longer exists.
- `@api.depends('groups_id')` raises `ValueError: Dependency field 'groups_id' not found`.
- `_sql_constraints` is silently ignored on 19+ — use `models.Constraint`. But `models.Constraint`
  itself **does not exist on 18.0**. This is a genuine version fork, not a shim: a class body `if
  release.version_info[0] < 19: _sql_constraints = [...] else: _x = models.Constraint(...)` is the
  only way to declare one SQL constraint that installs on all three. See
  `models/kormi_access_grant.py`.
- The manifest's `version` key must match the running major version's prefix (`18.0.x.y`,
  `19.0.x.y.z`, …) **or be a bare `x.y.z`** — `adapt_version()` raises `ValueError` on anything
  else. The exception is caught and silently swallowed three calls up, in
  `ir.module.module.get_module_info()` (`except Exception: return {}`), so the only visible symptom
  is a module that never appears in `ir.module.module` at all, with `-i <module>` logging an
  oblique `WARNING: invalid module names, ignored: <module>` and nothing else. **Use a bare `x.y.z`
  version** (e.g. `'1.0.0'`) for any module shared across major versions from one manifest.

### 5.5 Odoo 19.5 unifies `ir.model.access` + `ir.rule` into `ir.access`

This is the single biggest compatibility surprise found in this project, and it will affect every
third-party Odoo module in existence once 19.5 ships. Confirmed by reading
`odoo/addons/base/models/ir_access.py` and by installing this module.

**What changed.** `ir.model.access` (the CSV-based per-group CRUD grant) and `ir.rule` (the
domain-based record filter) no longer exist as separate models. Both are replaced by one model,
`ir.access`, with `model_id`, `group_id` (Many2one, may be empty), `operation` (a string subset of
`crud`), and `domain`. The semantics, read directly from `_compute_kind`
(`ir_access.py:129-131`):

```python
access.kind = 'permission' if access.group_id else 'restriction'
```

- **`group_id` set → permission.** Grants `operation` to that group. If `domain` is also set, the
  grant only applies within that domain — this is what used to require *two* rows (an ACL row plus
  a group-scoped `ir.rule`); now it is one row.
- **`group_id` empty → restriction.** Narrows visibility for *everyone*, including admins — this
  is what an `ir.rule` with no `groups` field used to do.

First-party modules already ship the new format under a renamed file — compare
`addons/hr/security/ir.model.access.csv` (18.0/19.0) with `addons/hr/security/ir.access.csv`
(19.5), header `id,name,model_id,group_id/id,operation,domain`. No compatibility shim exists:
`env['ir.model.access']` and `env['ir.rule']` are simply `KeyError` on 19.5, and loading either the
old CSV filename or an `<record model="ir.rule">` XML tag crashes the whole registry at install.

**What this module does about it.** The manifest's `data` list is parsed with `ast.literal_eval`
(`odoo/modules/module.py:359`), so it cannot itself branch on server version — there is no way to
declare "this file on 19.5, that one on 18/19" statically in one manifest. So ACLs and rules are
not declared as data files at all. They are described once, as plain data, in
`models/_access_setup.py::ACCESS_RULES`, and a function creates whichever schema's rows are
appropriate at runtime, called from `kormi.config._register_hook()` — which Odoo invokes on every
registry build (install, update, and every normal server start), so the rows self-heal without
depending on hook timing. Verified: the resulting effective permissions (who can read what, who
can write what, portal users seeing only their own device) are identical on 18.0, 19.0 and 19.5,
checked with the same functional test suite (`tests/test_access_control.py`) against whichever
schema is actually present — the test never touches `ir.rule` or `ir.access` directly.

This is very likely to be the piece of this project's research with the widest blast radius outside
Dot BD Solutions Limited: any third-party module maintainer who ships `ir.model.access.csv` and
`<record model="ir.rule">` (which is to say, nearly all of them) hits this the first time they try
19.5, with a `KeyError` and no indication of what changed.

---

## 6. GPS, geofence and IP

Field names on `hr.attendance` differ by what is installed, so nothing may be hardcoded. Core Odoo
19 ships `in_latitude`, `in_longitude`, `out_latitude`, `out_longitude`, `in_mode`, `in_browser`.
`odoo_messenger_api` handles the variance by probing `fields_get()` and trying a list of aliases
(`controllers/main.py:7425-7428`). **Reuse that probe verbatim** — it is battle-tested.

### Zone resolution, in priority order

1. **Biometric device geofences** when a suite is installed —
   `biometric.device.details` carries `latitude`, `longitude`, `geofence_radius`, `location_name`,
   `has_location` (`models/biometric_device_details.py:298-312`). Devices *are* the office.
2. **`kormi.site`** — our own model, for customers with no devices.
3. **Nothing** — GPS is recorded, never enforced.

### Two independent switches, and the distinction matters

`odoo_messenger_api` already got this right and we copy it:

- **Geofence** (`geofence_enabled`) — *blocks* check-in outside the radius. Returns
  `{'error': 'outside_geofence', 'distance': …, 'radius': …}` so the app can say *"You are 340 m
  from Head Office (limit 200 m)"* rather than a generic failure.
- **Office fence** (`office_fence_enabled`) — *display only*, marks records inside/outside on the
  map, blocks nothing.

Conflating them produces a system that either can't show a map or can't let a field engineer check
in. Keep them separate.

### Anti-spoofing

GPS from a phone is an assertion, not a fact. Layers:

- `geolocator`'s `Position.isMocked` on Android; report it, and let the server decide.
- Server-side IP allowlist per site (CIDR), evaluated on `request.httprequest.remote_addr` with
  correct proxy handling.
- Reuse `messenger.security.event`'s model shape (root / mock-location / untrusted-installer
  signals, severity computed server-side) — `odoo_messenger_api/controllers/security.py`.
- **Server clock is authoritative.** Never trust a client timestamp for `check_in`. `messenger`
  uses `fields.Datetime.now()` — do the same.
- A blocked check-in is still *recorded* as a rejected attempt. Silence hides abuse.

---

## 7. The Flutter merge

### 7.1 What we are merging

| | `mobo_attendance` | `mobo_employee` |
|---|---|---|
| Dart LOC | ~65,400 | ~40,200 |
| State mgmt | `flutter_bloc` 9.1.1 | `provider` 6.1.5 |
| Layout | `LoginPages/`, `MainScreens/`, `CommonWidgets/` (feature-in-folder, PascalCase) | `core/`, `features/`, `shared/`, `app/` (layered) |
| Licence | Apache-2.0 | Apache-2.0 |
| Brand colour | `#C03355` | `#C03355` |
| Strengths | Admin employee & attendance CRUD, calendar, reports, i18n + ML-Kit translation, TOTP, biometric login | Cleaner layering, routing, typed error mappers, role checks, manager approvals, dual nav shells |

Both are Apache-2.0, so the merge and rebrand are unambiguously permitted. `THIRD_PARTY_LICENSES.md`
from both must be merged and shipped — that is a licence obligation, not a nicety.

### 7.2 Base and direction

**Base: `mobo_employee`.** Its `core/ features/ shared/` layering is the one that survives another
40k lines. `mobo_attendance` features are ported *into* it.

**State management: keep both, on purpose.** `provider` for app-wide state (session, company,
theme, capabilities, grant), `flutter_bloc` for ported feature screens. Rewriting 65k lines of
working Bloc code into Provider to satisfy a consistency preference is a large, uncompensated risk
on code that already ships. New features use Bloc. Provider gets frozen at the app-shell layer and
shrinks over time.

This is a deliberate trade, not an oversight. It should be written into the contributing guide so
it doesn't get "fixed" later by someone who doesn't know why.

### 7.3 Dependency conflicts that must be resolved before anything compiles

Real, breaking, and not negotiable — one `pubspec.yaml` cannot hold both columns:

| Package | attendance | employee | Resolution |
|---|---|---|---|
| `hugeicons` | `^0.0.11` | `^1.1.1` | **1.x.** 0.0.11 → 1.x renames the icon set; every `HugeIcon` usage in the attendance app needs a sweep. Largest single mechanical task in the merge. |
| `google_fonts` | `^6.3.2` | `^8.0.1` | **8.x** |
| `dots_indicator` | `^4.0.1` | `^3.0.0` | **4.x** |
| `carousel_slider` | `^5.1.1` | `^5.0.0` | 5.1.1 |
| `flutter_svg` | `^2.1.0` | `^2.2.3` | 2.2.3 |
| `bloc_test` | in `dependencies` | absent | move to `dev_dependencies` — it is a test-only package and currently ships in the release binary |

### 7.4 Three shells, one app

Chosen at login from `session_info` + `/capabilities` + grant:

- **Portal shell** — Dashboard · Check-in · My Attendance · Leave · Profile
- **Employee shell** — existing `BottonnavbarPage` (Dashboard · Attendance · Leaves)
- **Manager/Admin shell** — existing `ManagerBottomNavbarPage` (Dashboard · Attendance · Employees
  · Approvals) plus the attendance app's admin screens

The portal shell is new. The other two exist and are kept.

### 7.5 The repository seam

One interface, two implementations, chosen once at login:

```dart
abstract class AttendanceRepository {
  Future<List<AttendanceRecord>> list({DateTimeRange range, int? employeeId});
  Future<ToggleResult> toggle({required Position? position});
  Future<void> edit(int id, AttendanceEdit changes);
}

class CallKwAttendanceRepository implements AttendanceRepository { /* Plane A — today's code */ }
class KormiApiAttendanceRepository implements AttendanceRepository { /* Plane B — REST façade   */ }
```

Every screen depends on the interface. **No widget ever knows which plane it is on.** This is what
makes one app serve both audiences without a fork, and it is the single most important structural
decision in the Flutter half.

---

## 8. Backend module layout

Built as **one shared source tree**, not per-version branches as originally sketched here — Phase 1
found enough small, well-isolated compatibility points (route type, `group_ids` vs `groups_id`,
constraint API, manifest version format, and the `ir.access` unification) that a single codebase
with explicit, tested shims is more maintainable than three folders to keep in sync by hand. If a
future difference can't be expressed this way, that is the signal to split.

```
dotbd_kormi_hr/
├── __manifest__.py                 # version: bare 'x.y.z' — see §5.4 on why
├── controllers/
│   ├── _compat.py                  # JSON constant, finalize_session, groups_field, @requires_grant
│   ├── auth.py                     # info, token exchange, enroll, revoke, capabilities
│   └── portal.py                   # Plane B — grant-scoped, sudo after check (Phase 4/5 grows this)
├── models/
│   ├── kormi_config.py             # singleton settings; _register_hook calls ensure_access_rules
│   ├── _access_setup.py            # ACL/rule source of truth — NOT data files, see §5.5
│   ├── kormi_access_grant.py       # THE permission model
│   ├── kormi_site.py               # geofence when no biometric device exists
│   ├── kormi_device.py             # enrolled devices + token audit
│   ├── kormi_audit_log.py          # every portal write, immutable
│   ├── hr_attendance.py            # GPS field guards, source tagging
│   └── hr_employee.py              # mobile_checkin_blocked, grant count
├── security/
│   └── kormi_security.xml          # res.groups only — none imply base.group_user. No CSV, no ir.rule.
├── views/                          # config, grants, sites, devices, audit
└── tests/                          # structural (test_security), scope (test_grant_scope),
                                     # token (test_token), functional ACL (test_access_control)
```

Verified installable and passing its full test suite, unmodified, on 18.0, 19.0 and 19.5
(`docs/PROTOCOL_NOTES.md` Phase 1 section has the transcripts). The compatibility surface that
actually needed a branch turned out to be small: one route-type constant, one field-name probe, one
constraint-API `if`, one manifest-version format rule, and one access-control abstraction. Nothing
else in the module differs by version.

---

## 9. Security model, stated plainly

1. **Portal users get `sudo()` only after an explicit grant check.** The check happens in one
   decorator, `@requires_grant('can_edit_attendance')`, applied to every Plane B endpoint. A new
   endpoint without the decorator is a hole; make it fail closed by asserting the decorator's
   presence in a test that enumerates the routing map.
2. **Never trust the client for scope.** The grant travels to the client to decide what to *draw*.
   The server re-derives it on every call.
3. **Every portal write is audited** — `kormi.audit.log`: who, which employee, before, after, IP,
   device, GPS. A non-user editing attendance is exactly the thing an auditor will ask about.
4. **Tokens are password-equivalents.** Secure storage only; per-device; revocable; expiring;
   wiped on 401.
5. **The server clock decides time.** Always.

---

## 10. Known risks

| Risk | Impact | Mitigation |
|---|---|---|
| `hugeicons` 0.0.11 → 1.x icon rename across ~65k LOC | Merge stalls | Do it first, mechanically, as its own commit before any feature work |
| GPS spoofing by employees | Fraudulent attendance | `isMocked` + IP allowlist + security events + recorded rejections; accept that it is mitigation, not prevention |
| `type='jsonrpc'` backported to 18.0 | Module won't load at all | `_compat.JSON`; CI installs the module on all three versions |
| 19.5 device-fingerprint invalidating sessions | Users appear randomly logged out | Token re-auth on 401, silent |
| Portal user accidentally promoted to internal | Unbilled licence, then an audit | No Kormi group may carry `implied_ids = base.group_user`; assert it in a test |
| Two state-management libraries | Confusion for new devs | Documented rule in CONTRIBUTING; Provider frozen to app-shell scope |
| `device_id_num` collisions across vendors | Punches attributed to the wrong person — **this has already happened in production** | Disjoint ID ranges per brand; see the existing combined-module guard |

---

## 11. Open decisions

1. **Offline check-in.** Queue punches locally and sync, or refuse without a network? Queueing
   makes GPS timestamps contestable and complicates the server-clock rule.
2. **Push notifications.** `odoo_messenger_api` already has full FCM device-token lifecycle. Reuse
   it as an optional integration, or duplicate a minimal version?
3. **App identity.** One binary with three shells (recommended), or separate Play Store listings
   for employee and manager?
4. **Face check-in.** `dotbd_face_attendance` exists in the 19.0 and 19.5 workspaces. In scope?
5. **`json2` on 19.5.** Confirmed deferred for v1 — record when it gets revisited.
