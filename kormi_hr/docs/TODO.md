# Kormi HR — TODO

**Companion to:** `ARCHITECTURE.md`, `PLAN.md`
**Updated:** 2026-09-10
**Legend:** `[ ]` open · `[~]` in progress · `[x]` done · `[!]` blocked · **(V)** = must be verified
on 18.0 **and** 19.0 **and** 19.5

---

## Phase 0 — Ground truth — **COMPLETE 2026-09-09**

Evidence in [PROTOCOL_NOTES.md](PROTOCOL_NOTES.md). Probe module `kormi_p0_probe` deployed to all
three workspaces; databases `kormi_p0_18` / `kormi_p0_19` / `kormi_p0_195` on `/tmp:5433`.

- [x] Bring up 18.0 / 19.0 / 19.5 test DBs
- [x] Portal user linked to an `hr.employee` on each; `_is_internal() == False` verified
- [x] **(V)** mint key via `with_user(portal).sudo()._generate('rpc', name, expiry)` — owner asserted
- [x] **(V)** ~~`POST /web/session/authenticate` with `password = <key>`~~ → **FAILS, Access Denied
      on all three.** Replaced by our own token→session bridge (Finding 1). Bridge verified working
      on all three versions.
- [x] **(V)** portal → `call_kw` / `hr.attendance` → `AccessError` on all three. **The two-plane
      design is necessary, not merely preferred.**
- [x] **(V)** `auth='user'` + `sudo()` controller succeeds for a token session on all three
- [x] **(V)** portal user edits **own** attendance (19.0, 19.5)
- [x] **(V)** portal user edits **another** employee's → `not_yours`; target row untouched (19.0)
- [x] **(V)** invalid key refused on all three
- [x] Write `docs/PROTOCOL_NOTES.md`
- [x] Correct ARCHITECTURE.md §4.1 — the original token flow was wrong
- [ ] Re-run W1 (edit own attendance) on a **clean** 18.0 DB — `hiktest18` has pre-existing
      `hr_attendance_overtime_uniq` duplicates that blocked it
- [ ] Close open decisions ARCHITECTURE §11 #1 (offline) and #4 (face) — they change Phase 6

### Carried into Phase 1/2 from Phase 0 findings

- [ ] `_finalize_session` shim (19.5 module function vs 18/19 method) — §4.1
- [ ] `GF = 'group_ids' if 'group_ids' in env['res.users']._fields else 'groups_id'` — detect, don't
      branch on version number
- [ ] Assert key owner after minting — `sudo()` alone silently mints on **uid 1 (OdooBot)**
- [ ] Token→session endpoint hardening: only `auth='public'` route in the module, rate limited,
      every attempt logged with IP + device, `user.active` checked, internal-with-2FA refused,
      POST body only
- [ ] Report the three environment defects to whoever maintains those workspaces
      (`hik_conflict` null `color_scheme`, 19.5 `fraud_check_bd` `KeyError: 'state'`,
      `odoo.conf` pointing at a dead `:5432`)

---

## Phase 1 — Backend skeleton — **COMPLETE 2026-09-09**

Evidence in [PROTOCOL_NOTES.md](PROTOCOL_NOTES.md) Phase 1 section. Full test suite (22 tests)
passes unmodified on 18.0, 19.0 and 19.5. Built as one shared source tree, not per-version
branches — see ARCHITECTURE.md §8 for why that held up.

### Scaffolding
- [x] `dotbd_kormi_hr` manifest — depends **only** on `base, web, mail, hr, hr_attendance, hr_holidays`
- [x] `controllers/_compat.py` — `JSON`, `finalize_session`, `groups_field`, `requires_grant`
- [x] Response helpers `ok()` / `err()`

### Models
- [x] `kormi.config` — singleton; `get_singleton()`; geofence + office-fence + mobile-checkin switches
- [x] `kormi.access.grant` — per-feature booleans, scope type, expiry, `_resolve_for_user` fails
      closed on ambiguity (two active grants → none, not a guess)
- [x] `kormi.site` — lat, lon, radius, IP CIDR list, `_ip_allowed`
- [x] `kormi.device` — user, label, key index, last seen, revoked, device-limit eviction
- [x] `kormi.audit.log` — append-only; `write()`/`unlink()` raise `UserError` unconditionally
- [x] `hr.employee` — `kormi_checkin_blocked`, `kormi_grant_count`
- [x] `hr.attendance` — adaptive GPS field probe, `kormi_source` tagging

### Security
- [x] `kormi_security.xml` — groups only; **no group carries `implied_ids = base.group_user`**
- [x] ~~`ir.model.access.csv`~~ — **removed.** Odoo 19.5 merges `ir.model.access` + `ir.rule` into
      `ir.access` (Finding 7); a static CSV/XML file can't target both schemas from one manifest.
      Replaced by `models/_access_setup.py::ACCESS_RULES` + `ensure_access_rules()`, called from
      `kormi.config._register_hook()`. See ARCHITECTURE §5.5.
- [x] Record rules: grant scope → attendance domain (`_employee_domain`, `_scoped_employee_ids`)
- [x] `@requires_grant(...)` decorator, attaches resolved grant to `request.kormi_grant`
- [x] **Test:** `test_every_portal_route_enforces_a_grant` — walks the live routing map
- [x] **Test:** `test_no_kormi_group_implies_internal_user`
- [x] **Test:** `test_only_one_public_route` — exactly `/auth/session` and `/info`
- [x] **Test:** `test_audit_log_is_append_only`
- [x] **Test:** `test_access_control.py` — functional ACL/rule behavior on whichever schema is live
      (own-device visibility, officer read/no-write, admin full access, cross-user isolation)

### Endpoints
- [x] `GET /kormi/api/v1/info`
- [x] `GET /kormi/api/v1/capabilities` — plane, suite, groups, grant snapshot, config
- [x] `POST /kormi/api/v1/auth/session` — the token→session bridge (Phase 0 Finding 1)
- [x] `POST /kormi/api/v1/auth/enroll`, `/auth/revoke`
- [x] `portal.py` — profile, attendance list/detail/summary/edit, team (grant-scoped throughout)

### Odoo 19+ compliance
- [x] `group_ids` not `groups_id`; detected via `groups_field()`, not version-branched
- [x] No `res.groups.category_id`
- [x] No `@api.depends('groups_id')`
- [x] `_sql_constraints` (18.0) vs `models.Constraint` (19+) — **class-body `if`, not a shim**;
      `models.Constraint` does not exist on 18.0 at all (Finding 9)
- [x] **(V)** module installs clean and passes its full test suite on 18.0, 19.0, 19.5

### Findings carried forward (see PROTOCOL_NOTES.md Phase 1 for detail)
- [ ] **Finding 7 — `ir.access` unification.** Biggest compatibility discovery of the project so
      far; worth a standalone write-up/blog note given how widely it will affect the ecosystem
- [ ] **Finding 8 — manifest version format.** Use bare `x.y.z`, never a major-prefixed version, in
      any manifest shared across major versions from one file — `get_module_info()` swallows the
      `ValueError` silently and the module just vanishes from `-i`
- [ ] **Finding 10 — `res.users.apikeys.index` is raw SQL, not an ORM field.** Any future code
      touching it must use `env.cr.execute`, never `search()`
- [ ] Search-view `<group>` takes no `string=` in Odoo 19 (form-view `<group>` unaffected)
- [ ] `t-esc` / owl directives forbidden in view arch — use a real field + widget instead
- [ ] A computed field needs an explicit `search=` method (handling `in`/`not in`) to be filterable
- [ ] Add `id` as an explicit tiebreaker on any `order='<datetime> desc'` where ties are possible

---

## Phase 2 — Token auth — **COMPLETE 2026-09-10**

Full suite (26 tests, up from 22 in Phase 1) passes unmodified on 18.0, 19.0, 19.5.

**Policy changed from the original plan, per explicit direction:** tokens are **lifetime by
default** (`token_lifetime_days = 0`), not a 180-day expiry. Access is withdrawn by revoking —
one device, all of a user's devices, the `kormi.access.grant`, or the `res.users` record — not by
waiting for a token to lapse. Confirmed technically sound: `_generate()` called via
`.with_user(user).sudo()` sets `env.su = True`, and `_check_expiration_date` allows a
non-expiring key whenever `env.is_system()` — which `su` satisfies regardless of the target user's
own groups. An expiry remains fully supported as opt-in hardening for customers who want it.

- [x] `POST /kormi/api/v1/auth/enroll`
- [x] `POST /kormi/api/v1/auth/refresh` — rotates the same device's key in place; not gated on
      nearing expiry (call it any time, e.g. after a suspected leak); only meaningful when an
      admin has opted into a non-zero `token_lifetime_days`
- [x] `POST /kormi/api/v1/auth/revoke`
- [x] `/auth/session` and `/auth/enroll` both report `token_expires_on` (null on a lifetime token)
      and `token_needs_refresh` so the app has something to act on when expiry is configured, and
      nothing to think about when it isn't
- [x] *Generate Mobile Token* button on grant form — shows key **once**, copyable
      (`action_generate_token`, `plaintext_key_display` computed field + `CopyClipboardChar`)
- [x] `kormi.device` list + per-device revoke + revoke-all
- [x] **Test:** `_generate` is called as `.with_user(target).sudo()` — not on the admin's own account
- [x] **Test:** scope is exactly `'rpc'`
- [x] **Test:** public `generate()` / `revoke()` are never called anywhere in the module
      (grep-based, walks the installed module's own source — the 19.5
      `_ensure_can_manage_keys_programmatically` trap)
- [x] **Test:** default token has no expiry; `needs_refresh()` is false for it
- [x] **Test:** `_rotate()` reuses the same device row (same id, new key, old key dead)
- [x] **Test:** `_rotate()` on a revoked device raises, doesn't silently re-enable it
- [x] **Test:** `needs_refresh()` respects a configured expiry and threshold correctly
- [x] **Test:** device-limit eviction revokes the oldest device, not an arbitrary one
- [x] **(V)** full enrol → relaunch → token-auth cycle on all three versions
- [x] **(V)** revoke in Odoo → next app call denied (`kormi.audit.log` records both paths)

---

## Phase 3 — Flutter merge (mechanical) — **scaffolding COMPLETE + verified 2026-09-10, port next**

Started with no Flutter/Dart SDK on this machine — resolved mid-phase by fetching Flutter 3.47.3
stable directly from Google's release bucket (network access to pub.dev/storage.googleapis.com
turned out to be available). Every claim below is now checked against a real compiler, not
inspection. Full writeup: [FLUTTER_NOTES.md](FLUTTER_NOTES.md).

**Verified, diffed against the untouched original `mobo_employee-main` as a control:**

| | `kormi_hr/app` | original (control) |
|---|---|---|
| `flutter pub get` | 188 deps, 0 conflicts | — |
| `flutter analyze` | 508 issues, **0 errors** | 508 issues, 0 errors — identical |
| `flutter test` | 81 passed, 1 failed | 81 passed, 1 failed — identical (stale template test) |

One real regression was caught **by the analyzer**, not inspection: `dots_indicator` 3.x→4.x
changed `DotsIndicator.position` from `int` to `double`; `get_started_carousal.dart:294` broke,
fixed with `.toDouble()`. Also fixed: the import rename covered `lib/` but missed 14 files under
`test/` — caught immediately by `flutter analyze`, same rename pattern applied there too.

**`hugeicons` migration fully resolved, not just inspected** — downloaded both `0.0.11` and
`1.1.1` package archives directly from pub.dev and diffed the real `HugeIcons` class contents. All
96 icon constants `mobo_attendance` uses exist verbatim in `1.1.1`. **This is a pure version bump,
zero call-site rewrites needed** — reverses the original "largest mechanical task" assessment.

### Repo
- [x] Seed `kormi_hr/app` from `mobo_employee` — `.git`/`.dart_tool`/`build`/`.metadata`/`.codex`/
      stale `pubspec.lock` stripped
- [x] Rename package `mobo_employees` → `kormi_hr` everywhere — `pubspec.yaml` `name:` +
      `description:`, and all 94 `package:mobo_employees/` imports across `lib/`, verified zero
      remaining occurrences
- [ ] Android `applicationId`, iOS bundle ID, app label — not yet touched

### Dependencies
- [x] `google_fonts` → `^8.0.1` — already at this pin on the `mobo_employee` side, no change needed
- [x] `flutter_svg` → `^2.2.3` — already at this pin, no change needed
- [x] `dots_indicator` → `^4.0.1` — bumped from `^3.0.0`
- [x] `carousel_slider` → `^5.1.1` — bumped from `^5.0.0`
- [x] `bloc_test` — **nothing to move.** Doesn't appear in `mobo_employee`'s pubspec; the
      ships-in-release defect was specific to `mobo_attendance` and applies once that codebase's
      deps get merged in (not yet done)
- [x] **`hugeicons` 0.0.11 → 1.x — RETIRED as a risk, fully verified against real package
      sources** (downloaded both archives from pub.dev directly, diffed the actual `HugeIcons`
      class contents). All 96 icon constants `mobo_attendance` uses exist verbatim in 1.1.1 —
      **this is a pure `pubspec.yaml` version bump, zero call-site rewrites needed.** No longer
      "the largest mechanical task in the merge" as originally assessed. Full evidence in
      FLUTTER_NOTES.md.
- [x] `flutter pub get` clean, no version solving conflicts — 188 deps resolved

### Also done this phase (beyond the original checklist)
- [x] Android `applicationId` / iOS `PRODUCT_BUNDLE_IDENTIFIER` → `com.dotbdsolutions.kormihr`
      (was `com.cybrosys.mobo_employee`); Linux `APPLICATION_ID` likewise
- [x] App display label → "Kormi HR" (Android manifest, iOS `CFBundleName`/`CFBundleDisplayName`)
- [x] macOS/Linux/Windows product/binary name → `kormi_hr` (was `mobo_employees`)
- [x] Fixed the import-rename gap: 14 files under `test/` still said `package:mobo_employees/`,
      caught by `flutter analyze`, same rename applied

### Port — in progress. **Scope correction: only 5 genuine gaps, not a full duplicate-everything port**

Direct comparison found most of `mobo_attendance`'s screens already exist in `kormi_hr` (from
`mobo_employee`) in a different, often more capable form — login/TOTP, dashboard, attendance
(self + manager), leave + manager approvals (richer: has calendar/allocation views
`mobo_attendance` lacks), profile, rating, splash/onboarding. Porting those would create
duplicate, competing screens. The real gap, confirmed file-by-file:

| Gap | Status | Lines | Notes |
|---|---|---|---|
| i18n / ML Kit translation | [x] **done** | 598 → 271 ported | `LanguageProvider` + `TranslateText`; adapted to plain `SharedPreferences` (kormi_hr's idiom, not the source app's wrapper singleton). Static preload string list skipped — tied to the other app's exact screen text, would preload nonexistent strings here |
| Report / attendance analytics | [x] **done** | 2,378 → ~2,400 ported | Bloc unchanged; service adapted to `OdooSessionManager`; wired as an AppBar action on the manager shell (not a 5th bottom-nav tab — that's a UX/IA call left for Phase 8, not decided unilaterally here) |
| Admin: Create Employee | [x] **done** | 6,318 → ~6,300 ported | Wired as a FAB on the manager employees list, refreshes the list on return. Its one dependency on the *other* still-open gap (navigating to the employee detail view on success) was resolved by popping back with a success signal instead — documented inline, trivial to upgrade once that screen exists |
| Admin: Create/edit Attendance | [x] **done** | 5,072 → ~5,100 ported | `CreateAttendancePage` wired as a FAB on the manager attendance page; `AttendanceFormPage`/`AttendanceFormUpdate` ported and analyzer-clean but **not yet wired to a tap target** — that page shows grouped summaries, not a flat per-record list, so "which row opens the detail view" is a UX call left open, not decided unilaterally here |
| Employee detail/edit form (SmartTabs) | [x] **done** | 14,891 → ~14,900 ported | Wired: employee list cards now navigate to `EmployeeFormPage` (Personal Info + Work Info + Private Info tabs, org chart); `EmployeeCreatePage`'s pop-back now completes a full create→list-refresh→tap→detail loop |

**All five gaps complete as of 2026-09-10.** Final state: `flutter analyze` — 834 issues, **0 errors**
project-wide; `flutter test` — 81 passed, 1 failed (the same pre-existing stock template test, still
not a regression). Every port went through the same loop: transform → `flutter analyze` → fix →
re-verify → wire into navigation → re-verify the whole project. Two mobo_attendance-specific
navigation patterns (`MotionProvider`+`CommonAppBar` back-navigation, appearing in both
`AttendanceFormPage` and `EmployeeFormPage`) were simplified to a plain `Navigator.pop`, since
neither dependency exists in kormi_hr's Provider-rooted shell and no other screen here checks for
reduced motion either — documented inline at each site.

**Two real, analyzer-caught bugs found and fixed during the Report port** — concrete proof the
`flutter analyze` safety net is pulling its weight, not just formality:
- `Icon(HugeIcons.x, ...)` (Flutter's own `Icon` widget fed a `HugeIcons` constant) breaks under
  1.1.1, where those constants are `List<List<dynamic>>`, not `IconData` — fixed by switching to
  the dedicated `HugeIcon` widget at each of the 6 sites. Distinct from, and not caught by, the
  call-site verification done during the pubspec-bump phase (that check confirmed constant *names*
  survive the version bump; it didn't check every place a constant gets *consumed*).
- One helper mixed a genuine `Icons.bar_chart` (`IconData`) with a `HugeIcons.*` constant through
  a single typed parameter — fixed by making the helper take a `Widget Function(Color)` builder
  instead of committing to one icon-data type.

- [ ] `flutter_bloc`, `equatable`, `fl_chart`, `google_mlkit_translation`, `collection` added to
      `pubspec.yaml` (Bloc trio needed for every remaining gap too — all Bloc-based in the source)
- [ ] `mobo_attendance/lib/CommonWidgets/*` → `shared/*`
- [x] `data_loss_warning_dialog.dart` — **resolved, kept kormi_hr's.** Diffed both; kormi_hr's
      `show({context, title, message, confirmText, cancelText})` is a drop-in call-compatible
      replacement (same signature, same `Future<bool?>` return), just a cleaner implementation
      (non-deprecated `.withValues()`, no global-key dependency). Every ported screen that used
      the mobo_attendance version now imports kormi_hr's instead
- [x] `snackbar.dart` / `CustomSnackbar` — **resolved, kept kormi_hr's**, same reasoning: identical
      public API (`show`, `showSuccess`, `showError`, `showInfo`, `showWarning`), kormi_hr's is
      newer/cleaner and doesn't depend on global keys
- [ ] `mobo_checkbox.dart` (attendance: `CommonWidgets/core/company/widgets/`, 93 lines vs.
      kormi_hr: `shared/widgets/toggles/`, 66 lines — content differs, needs a real diff before
      picking one) — not yet needed by anything ported so far
- [x] `global_keys.dart` (functionally identical, comments/formatting only) — kept kormi_hr's
- [ ] `company_selector_widget.dart` (both exist, not yet diffed) — not yet needed by anything
      ported so far
- [x] "Shimmer" widgets turned out to be feature-specific on both sides, not true filename
      collisions — no pick-one-delete-other needed; `shimmer_employee_details.dart` ported
      standalone since two attendance screens needed it ahead of the full Employee-form port
- [x] `THIRD_PARTY_LICENSES.md` — **turned out to be nothing to merge**: both source files are the
      identical unfilled placeholder template (`package_name`, never replaced with real deps on
      either side). Left a dated note; a real license list still needs `flutter pub deps` once an
      SDK exists — that part is still owed, tracked in Phase 8
- [x] Single `AppTheme` — both apps already use `#C03355`, carried over unchanged in the seed

### Repository seam
- [ ] `AttendanceRepository`, `EmployeeRepository`, `LeaveRepository` interfaces
- [ ] `CallKw*Repository` — today's code moved behind the interface, unchanged
- [ ] Every screen depends on the interface, never on a client directly
- [ ] Fake implementations for widget tests

### Correctness fixes carried over
- [ ] Replace `UserTypeRoleCheckProvider`'s version branching + `sel_groups_1_10_11` with
      `session_info`'s `is_admin` / `is_internal_user` / `is_public` — present on **all three**
      versions, one code path
- [ ] Replace `ModuleValidationService` (hardcoded `stock`/`product`) with `/capabilities`
- [ ] Silent `catch (e) {}` blocks in `OdooSessionManager` — at minimum log them
- [ ] Remove the hardcoded `if (fetchedAllowed.contains(3))` company special-case in
      `odoo_session_manager.dart` — it is customer-specific data in shared code

- [ ] **Exit:** `flutter build apk --release` succeeds; all screens from both apps work as an
      internal user on 19.0; zero regressions

---

## Phase 4 — Portal read — **backend COMPLETE + verified live 2026-09-10**

Verified over real HTTP against a live 19.0 server as a real portal user (20/20 checks,
`scratchpad/e2e_http.py`). Attendance list returned 4 rows for the granted employee and zero for
the outsider employee whose records exist in the same table.

- [x] `/portal/attendance/list`, `/detail`, `/summary`
- [x] `/portal/employee/profile`
- [x] Grant scope → domain (`self` / `team` / `department` / `company` / `custom`)
- [x] Dart API client — `lib/core/api/kormi_api.dart` + `features/kormi_portal/kormi_session.dart`
      (token in Keystore via flutter_secure_storage, server URL in prefs, session cookie held in
      the client because `package:http` does not keep cookies)
- [~] Portal shell — Check-in · My Attendance · Profile header done
      (`kormi_home_screen.dart`); Leave and Documents still need endpoints first
- [x] Plane selection at login — offered as an explicit choice on the sign-in screen
      ("Employee? Sign in with an access token"), because a password plane and a token plane
      cannot be auto-detected before the user has identified themselves
- [x] Capability-driven rendering — the check-in bar is not built at all unless
      `grant.can_checkin_mobile`; no grant renders an explanatory empty state instead of a
      screen full of failing calls
- [x] **Test:** every scope, allowed **and denied** — `out_of_scope`, `capability_denied`, `no_grant`
- [x] **Test:** portal user cannot read another employee outside their grant

---

## Phase 5 — Portal write — **backend COMPLETE + verified live 2026-09-10**

- [x] `/portal/attendance/edit` behind `can_edit_attendance`
- [x] Audit every write: who, target, before, after, IP, device, GPS
- [x] `kormi.config.portal_edit_requires_approval` + proposal/confirm flow
- [ ] Flutter edit UI with visible audit trail
- [x] **Test:** edit without grant is refused (`no_grant`), out of scope refused (`out_of_scope`)
- [x] **Test:** audit row written on every success **and** every refusal — confirmed in
      `kormi_audit_log`: `applied`, `refused`, and `error` rows all carry lat/long + IP
- [x] **Test:** audit log cannot be modified or deleted by anyone

---

## Phase 6 — GPS / geofence / check-in — **backend endpoint DONE 2026-09-10, 11/11 live**

`POST /portal/attendance/toggle` + `GET /portal/attendance/status`. Evidence:
`scratchpad/e2e_checkin.py`. Confirmed in the DB afterwards: `in_latitude`/`in_longitude` written
on check-in, `out_latitude`/`out_longitude` on check-out, `kormi_source = 'mobile'`.

- [x] `kormi.site` CRUD + map view
- [ ] Zone resolution: `biometric.device.details` (`has_location`, `geofence_radius`) → `kormi.site` → none
      — currently `kormi.site` only; device geofences not yet consulted
- [x] `geofence_enabled` (**blocks**) kept strictly separate from `office_fence_enabled` (**display only**)
- [x] `/attendance/toggle` — GPS, haversine, structured `outside_geofence` error with distance + radius
- [x] Adaptive `hr.attendance` GPS field probe — resolved `in_latitude`/`out_latitude` on 19.0
- [ ] `hr.attendance` form patch: show app GPS despite `in_mode == 'manual'`
      (port `attendance_location_views.xml`)
- [x] Server clock authoritative — never a client timestamp; there is no timestamp parameter at all
- [x] Rejected attempts recorded, not silently dropped — `mock_location`, `bad_coordinates`,
      `state_mismatch` and `outside_geofence` all leave a `refused` audit row with the coordinates
- [x] IP allowlist per site (`kormi.site._ip_allowed`), `ip_not_allowed` error
- [~] Security events: `isMocked` done (refusal + audit, honours `block_mock_location`);
      root / untrusted-installer not yet reported by the app
- [~] Flutter: permission flow done (geolocator, fine+coarse declared, refusal is non-fatal and
      the server decides whether coordinates were mandatory); live distance-to-site still to do
- [x] **Verified on a real emulator against a live server 2026-09-10** — signed in with
      email + token, checked out and back in from the app. DB afterwards: record closed at
      11:48:31, new record 17 opened 11:49:37 with `in_latitude=23.7805983,
      in_longitude=90.4073983`. The drift from the fix that was set proves the coordinates came
      from the device's location provider rather than being echoed back.
- [x] Access restriction visible in the app — the no-grant user signs in and gets
      "No mobile access yet" with no check-in button rendered at all
- [ ] **(V)** check-in/out on 18.0 and 19.5 — only 19.0 exercised so far

### Still missing entirely (confirmed 404 on a live server)

- [ ] `/portal/leave/request` · `/portal/leave/list` · `/portal/leave/approve`
- [ ] `/portal/employee/edit` (profile read exists; no write path)
- [ ] `/portal/documents` — upload/list/download

---

## Phase 7 — Biometric integration

- [ ] Unified punch stream — ZKTeco / Hikvision / combined
- [ ] Late check-in list + approvals
- [ ] Device status + anomalies
- [ ] Roster / shift view
- [ ] Payroll cards **read-only**, gated on `group_dotbd_payroll_visible`
- [ ] **Test:** all four backend configurations
- [ ] **Test:** no suite installed → nothing drawn, nothing errors
- [ ] **Watch:** `device_id_num` collisions across vendors — this already mis-attributed real
      punches in production; keep ID ranges disjoint per brand

---

## Phase 8 — Branding & release

- [ ] Rewrite `app/README.md` — still says "Mobo Employee" throughout (title, description); left
      untouched during Phase 3 since it's a content rewrite, not mechanical
- [ ] Kormi HR logo, splash, launcher icons; Dot BD Solutions Limited attribution
- [ ] Keep `#C03355` primary; build semantic colour tokens
- [ ] **Replace the ~60 hex-named constants in `all_design.dart`** (`colorF9EAED`, `color6A7282`, …)
      with semantic names — biggest UI-maintainability win available
- [ ] Dark-mode audit across ported screens (never checked in the attendance app)
- [ ] Accessibility: contrast, tap targets, screen-reader labels
- [ ] **Privacy policy — mandatory, the app collects location**
- [ ] Store listings, screenshots, release signing
- [ ] `flutter build appbundle --release` + iOS archive

---

## Continuous

- [ ] Module version bumped on **every** stored-field addition (Odoo.sh `UndefinedColumn` trap)
- [ ] Stop the systemd service before any one-off `-u` update; start it after
- [ ] `AGENTS.md` / `PLAN.md` / `TODO.md` / `TASKS.md` kept current inside the module
- [ ] Cross-version diff check in CI — the three module branches should differ only in the `JSON`
      constant, `group_ids`, and constraint style
- [ ] Verify every library/pattern against current upstream before adopting, not from memory

---

## Blocked / needs a decision

- [!] **Offline check-in** — queue and sync, or refuse without network? Changes Phase 6 materially
- [!] **Push notifications** — reuse `odoo_messenger_api`'s FCM lifecycle as an optional
      integration, or ship a minimal duplicate?
- [!] **App identity** — one binary with three shells (recommended), or separate store listings?
- [!] **Face check-in** — `dotbd_face_attendance` exists in 19.0 and 19.5. In scope for v1?
- [!] **`json2` on 19.5** — deferred for v1; set a revisit trigger (likely when 18.0 is dropped)


## Odoo 20 extras and "what you get" — DONE 2026-09-25 (hr 1.11.3 / 20.0.1.1.3, chat 1.1.10 / 20.0.1.1.10)

- [x] `/capabilities`: Odoo version and edition, Kormi Chat / Kormi AI installed, `odoo_features`
      (check-in photo, polls, favorite channels, calendar-day time off), Recruitment present.
- [x] About ‣ What you get: every feature ✓ / 🔒 with the reason; WhatsApp / e-mail for our modules.
- [x] Chat tab and AI assistant: "Not installed" card with what the module adds and how to get it.
- [x] Odoo 20: photo at check-in (staff via Odoo's systray route, portal via `/portal/attendance/toggle`,
      same 20 KB limit as Odoo); polls (create for staff, vote / change / end, live); favorite chats
      (long-press, shared with Odoo web); calendar-day leave types labelled in the request form.
- [x] Employee Details: Manager / Coach row no longer overflows with long names.
- [x] Deployed to dbsl_odoo2 (backups in `~/kormi_backups`, `*_before_kormi_b_20260925_164232`).
- [ ] Release APK with these changes for the team's phones (the call fixes of 2026-09-25 too).
- [ ] Kormi AI is not installed on dbsl_odoo2 — decide whether to install it.
- [ ] Portal users on Odoo 20 cannot start polls (Odoo's rule, kept); they vote.
- [ ] Enterprise-only Odoo 20 features (payroll dashboard, timesheet assistant, Recruitment matching,
      Remote Work) are not used by the app yet — only Odoo Payroll is, when installed.

## Expenses and Approvals — DONE 2026-09-25 (hr 1.12.1 / 20.0.1.2.1)

- [x] Expenses for internal users on Odoo 18 / 19 / 20, the Odoo 20 flow everywhere (18 gets a
      one-expense report made for it): write, receipt from camera / gallery / PDF, submit,
      approve (duplicate check), refuse with reason, reset, cap to the Odoo 20 job-position limit.
- [x] Odoo Approvals (Enterprise) for internal users: categories with their own required fields,
      documents, submit / approve / refuse / withdraw / cancel / back to draft, officers see all.
- [x] Portal users refused on both (`internal_only`); app flags false for them.
- [x] Dashboard "Expenses & approvals" tiles on the manager Overview and employee home, each
      opening its list; More ‣ Expenses / Approvals.
- [x] About ‣ What you get: Expenses (needs the Odoo app), Approvals (needs Enterprise).
- [x] Fix: `kormi_*` employee fields now `groups='hr.group_hr_user'` — without it a non-HR
      expense approver crashed Odoo's own `can_approve` (also in Odoo web).
- [x] Tests: expenses 13 on 18/19/20 (+18e/19e/20e), approvals 7 on 18e/19e/20e; full suite
      174/174 (18, 19, 18e, 19e), 167/167 (20). 20e demo DB: 1 unrelated holiday-reminder
      failure (its demo working calendar has no Friday).
- [x] Deployed 20.0.1.2.0 to dbsl_odoo2 (backups `*_before_hr120_20260925_185503`); verified live.
- [x] 20.0.1.2.1 (deployed, backups `*_before_hr121_20260925_190205`): expense categories limited to
      the current company (Odoo web's domain); list filters Submitted / Approved-to-pay so each
      dashboard tile opens exactly what it counts.
- [x] App: `setState(() => _future = …)` returned a Future — debug builds threw and lists did not
      refresh; fixed in Expenses, Approvals, Recruitment, Timesheets, leave balance strip.
- [x] UI walk-through on a local Odoo 20: new expense with camera receipt → submit → manager's
      "To approve" tile → approve; staff sees Reset, not Approve.
- [ ] dbsl_odoo2 data: 3 expense categories exist twice (Communication, Meals, Mileage — product
      ids 6/51, 2/47, 4/49); 740 old expenses still "submitted". Owner to decide the clean-up.
- [ ] Release APK with the Expenses / Approvals screens.

## Search, avatars, Odoo form fields, notifications — DONE 2026-09-25 (hr 1.12.4 / 20.0.1.2.4, deployed)

- [x] Expenses and Approvals lists: Odoo's own search view — search in (expense / employee /
      department / company), filters in Odoo's sections (OR inside, AND across), group by with
      counts and totals, Load more everywhere. The app sends filter keys only, never domains.
- [x] Attendance list: default grouping is Employee only (the Day level under it was dropped).
- [x] Expense form as in Odoo: Employee (only for those Odoo lets file for others:
      `filter_for_expense`), Manager (19/20, Odoo's approver domain), Vendor, Included taxes.
      Each choice is re-checked on the server.
- [x] Round photos next to names: signed avatar links (`/kormi/api/v1/avatars`, HMAC route on the
      public allowlist); team board, working hours, working today, attendance dashboard, leave
      statistics, payslips, expenses, approvals, notifications.
- [x] Notifications: General = everything (default); Leave, Overtime, Late, Payslips, Approvals,
      Recruitment tabs shown only where the app exists; Odoo's own inbox (read in app = read in
      Odoo) and activities (to-dos with due date) merged in; message text cleaned.
- [ ] Taxes list can show look-alike names ("15%" twice = two different taxes) — consider showing
      the tax's full name or scope.

## Kormi AI 1.1 — DONE 2026-09-25 (dotbd_kormi_ai 1.1.0 / 20.0.1.1.0, installed on dbsl_odoo2)

- [x] AI model lines with fallback (limit / quota / overload / timeout → rest → next line; all out
      → warning, stop); per-line Chat / Listen / Speak / Image; Test and Wake buttons.
- [x] "Add models from an API key": detects Gemini / Groq / OpenAI / Anthropic, reads the key's
      model list, adds the recommended ones ordered by measured quality, tool-call tested.
- [x] Knowledge: rules, skills, policies, references (PDF/text), audiences; document search tool;
      references returned with every answer; strict app-only prompt; anti-echo rule.
- [x] New tools: expenses, approval requests, company documents.
- [x] Voice: /ai/transcribe, /ai/speak, /ai/voice; app mic button, Talk live page with animated
      orb, Bangla/English switch; phone TTS fallback (flutter_tts).
- [x] Measured on free tiers (2026-09-25): Groq gpt-oss-120b 1–3 s (8k tokens/min limit); Gemini
      3.6 Flash accurate but 10–30 s with a small daily quota; Flash-Lite quick backups; Groq
      Whisper large-v3 with a `bn` hint for Bangla; Gemini 3.8 Flash TTS speaks Bangla.
- [x] dbsl_odoo2: Groq + Gemini keys set up (9 lines), rule "Answer language".
- [ ] Rotate the Groq / Gemini / OpenAI keys that were pasted in chat; OpenAI key has no credits.
- [ ] Real-phone test of Talk live (emulator has no real microphone).
