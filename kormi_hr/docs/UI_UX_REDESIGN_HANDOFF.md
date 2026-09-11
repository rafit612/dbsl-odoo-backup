# Kormi HR — UI/UX redesign and continuation guide

Last updated: 2026-09-11 (Asia/Dhaka).

## Read this first: authorization and scope

The user owns this combined Flutter app and explicitly authorized implementation
after reviewing the analysis and plan. Their latest instruction is to write this
guide **before writing application code**, so Claude or a subsequent session can
continue if context runs out. Keep this guide current after each milestone.

User brief:
- Combine the capabilities of `mobo_attendance-main` and `mobo_employee-main` into
  one coherent Kormi HR product connected to Odoo and the Kormi module.
- Redesign **all** screens: splash, welcome, server setup, login, account access,
  2FA, reset password, employee/manager dashboards, attendance, leave, approvals,
  employees and create/edit forms, reports, profile, settings, sheets and dialogs.
- Use a beautiful, distinct mix of Hikvision-inspired red and ZKTeco-inspired
  green. The current Odoo-purple branding does NOT satisfy the brief.
- Check what remains incomplete in the merge and close concrete integration gaps.
- Target Odoo 18.0, 19.0 and 19.5; distinguish source inspection from actual live
  compatibility verification. Do not claim live validation without executing it.

Proceed autonomously within this authorization. Do not ask for approval again for
ordinary source edits, reversible fixes, checks or local builds. Do not publish,
deploy to production, send messages or change real employee records. Do not add
unrequested biometric/payroll/face/push-notification systems to this redesign.

## Workspace and checkpoints

Workspace: `/home/odoo-dbsl/Downloads/odoo`

| Purpose | Path relative to workspace |
|---|---|
| Flutter app to change | `kormi_hr/app` |
| Attendance source reference (leave untouched) | `mobo/mobo_attendance-main` |
| Employee source reference (leave untouched) | `mobo/mobo_employee-main` |
| Shared Kormi backend | `kormi_hr/addons/dotbd_kormi_hr` |
| Existing project notes | `kormi_hr/docs` |

The entire `kormi_hr/` directory was untracked in the enclosing Git repository at
the start. **Do not run git clean/reset or assume untracked files are disposable.**
A persistent pre-redesign archive of `app/lib`, `app/test`, and `app/pubspec.yaml`
is at `kormi_hr/.checkpoints/pre-ui-redesign-2026-09-11.tar.gz`. A working extracted
copy is at `/tmp/kormi-redesign-before/`. Do not overwrite the archive. Temporary
files from the previous day were absent after resume, so this archive was created
before application edits. Historical baseline log paths below may no longer exist;
the reported results are from the previous session. Use fresh checks for completion.

No AGENTS.md was found in the app/project/reference directories during the audit.
Re-check applicable instructions if the environment changes. No subagents are
authorized by current session instructions; work locally unless that changes.

## Current progress — authoritative checkpoint

- [x] Inspect both original apps, app navigation, design layers and backend routes.
- [x] Run baseline analyzer and test suite.
- [x] Save pre-redesign source snapshot.
- [x] Write this guide before application edits.
- [x] Implement unified tokens/theme, native Kormi mark and shared components (visual verification pending).
- [x] Redesign splash, welcome, server setup, login/reset/2FA/account access (tests pending).
- [x] Redesign employee and manager shells and dashboards (tests pending).
- [ ] Apply consistent list/form/calendar/report/profile/settings treatment.
- [x] Wire existing attendance record detail/edit and refresh on return (tests pending).
- [x] Connect portal leave/approval and mobile GPS attendance paths correctly
      (portal via grant endpoints; internal GPS via systray, verified 2026-09-11).
- [x] Internal users: screens follow their own Odoo groups (server `access`
      block + gated manager tabs), verified per test user on device.
- [x] Merge audit of both original apps; last missing attendance-app piece
      (mandatory days in the month calendar) ported and verified.
- [ ] Verify responsive layouts, light/dark mode, focus and accessibility.
- [x] Run meaningful tests, analyzer and local builds; record actual results
      (backend 42/42 on 18.0/19.0/19.5; flutter test 95/95; analyzer 0 errors).
- [ ] Update this checkpoint and deliver a concise, truthful completion summary.

**Current checkpoint (2026-09-11): merge audit done; internal and portal
permission models both verified on device against Odoo 19.0.** All features of
both original apps are present (see "Merge audit" in the update log; the last
gap, mandatory days, is ported). Internal users see what their Odoo groups allow;
portal users what their grant allows. Latest checks: backend 42/42 on 18.0, 19.0
and 19.5; `flutter test` 95/95; whole-app `flutter analyze` 836 issues / 0
errors. Next actions: dark-mode pass (`adb shell cmd uimode night yes`),
consistent treatment of the remaining list/form/report/settings screens, and a
live pass against 18.0 and 19.5 servers (only 19.0 was driven on the device).

New files: `lib/core/design/kormi_brand.dart`, `kormi_navigation.dart`,
`lib/features/login/pages/account_access_screen.dart`,
`lib/features/manager/manager_bottom_nav_bar/manager_more_page.dart`,
`lib/features/leave_workspace/{portal_leave_page.dart,portal_workspace.dart}`,
`lib/core/services/mobile_attendance_service.dart`.
Fonts Inter and NotoSansBengali (variable TTF + OFL notices) are bundled in
`assets/fonts/`; inline GoogleFonts calls are replaced with inherited TextStyle.
Provider/Bloc types remain unchanged; `themeData.dart` re-exports the one theme.
Portal feature views deliberately use grant APIs directly because the old forms
query models that have no portal ACLs. They reuse Kormi components and live in the
same role shells; unsupported portal allocation/employee creation controls are
not presented. Internal workflows keep their established services.

## Verified baseline and audit findings

### Checks performed before edits

Flutter executable is not on PATH; use:
`/home/odoo-dbsl/flutter-sdk/flutter/bin/flutter`

- `flutter analyze --no-pub`: **829 issues, 0 errors**. Includes 229 warnings.
  Log: `/tmp/kormi-ui-audit-analyze.log`.
- `flutter test --no-pub --reporter expanded`: **81 passed, 1 failed**.
  Failure: `test/widget_test.dart`, stale `Counter increments smoke test` which
  expects the old generated counter app. Log: `/tmp/kormi-ui-audit-tests.log`.
- No full emulator/device visual audit was performed yet.
- No fresh live Odoo 18/19/19.5 matrix was executed in this redesign session.

### Merge status

All 183 Dart paths from the original employee app exist in Kormi; Kormi has 238
Dart files total, including 55 additional paths. This is **file-path coverage,
not proof of behavioral parity**.

Attendance app features already ported include attendance analytics/report,
employee creation/detail/edit (Personal/Work/Private tabs), and attendance
creation/detail/edit. Employee and manager shells exist. Avoid duplicating them.

Concrete gaps confirmed in current source:
1. `features/manager/manager_attendance/page/manager_attendance_page.dart` shows
   grouped summaries. Its create FAB works, but there is no complete existing
   record → detail/edit drill-down from this list. `AttendanceFormPage` is reached
   after creation; reuse it for existing records with the required Bloc setup.
2. Portal leave routes exist in `controllers/portal.py` (list/types/dashboard/
   request/approve), but `core/api/kormi_api.dart` has no corresponding methods and
   the existing leave UI does not use them. `KormiCallKwBridge` only bridges
   `hr.attendance` and `hr.employee`.
3. `KormiApi.toggleAttendance` exists but has **no call sites**. Dashboard
   check-in/out still use `/hr_attendance/systray_check_in_out` in
   `AdministratorDashboardService`. Portal/GPS flow is therefore incomplete.
4. No dedicated signup screen or route was found. Reset-password service references
   signup endpoints but that is not a working account creation flow. Implement
   an honest invitation/account activation experience compatible with the server;
   do not show a fake successful signup or grant HR access on the client.
5. Device streams/roster/payroll mobile flows are not established. Treat these as
   separate capability work, not decorative cards that imply working features.

Some old `TODO.md` entries are stale (it claims leave endpoints are missing even
though they exist; app identity items are duplicated done/undone). Read code and
recent tests first. Do not treat old checklist text as proof.

### UI defects confirmed by source

- Current primary/secondary: `#714B67` / `#71639E` (Odoo purple).
- Two AppTheme definitions: `core/theme/app_theme.dart` and `themeData.dart`.
  `main.dart` uses `themeData.dart`; onboarding imports the other one.
- `core/const/app_colors.dart`, `all_design.dart`, `core/design/kormi_tokens.dart`
  add parallel color layers; hex-named constants often no longer match their names.
- New Kormi design helpers are only consumed by splash; `kormi_widgets.dart` is
  not used by feature screens. New typography is Inter, main theme is Manrope,
  other files use various GoogleFonts families (42 files use inline GoogleFonts).
- Onboarding is a black photographic autoplay carousel; login recolors an old
  raster background; splash uses a generic groups icon. No consistent identity.
- Employee dashboard says "Manage your administrator operations efficiently".
- Attendance status title is always "Checked In", even when checked out.
- Salary and payslip overview cards have empty values and imply availability.
- Check-in card uses hardcoded white surface and fixed-width side button; likely
  small-screen/text-scale risk. Existing KormiCard uses light-only surface tokens.
- Legacy `app/home_scaffold.dart` and route constants contain inventory/stock
  remnants. Actual routing uses employee/manager shells via `AppEntry`; do not
  mistake the dead legacy shell for the actual home screen.

## Design specification

Direction: clear, calm HR workspace with strong attendance hierarchy. Neutral
surfaces, charcoal text, crimson branding and leaf-green accents. Keep red/green
use restrained; status always has a label/icon, not color alone. Create an original
Kormi K/tick mark using native vector/code assets, shared across welcome/splash/
auth and launcher assets. No need for bitmap generation for this mark.

Proposed Kormi palette (inspired by brands; NOT asserted official logo hex codes):

| Role | Color |
|---|---|
| Primary brand/action | `#D71920` |
| Leaf accent | `#78BE20` |
| Readable positive action/text | `#287A3D` |
| Main ink | `#182321` |
| Page | `#F6F8F7` |
| Raised surface | `#FFFFFF` |

Use dark foreground on bright green. Define separate semantic error/warning/info
roles and dark-mode surfaces/foregrounds. Prefer Inter consistently, with usable
Bangla fallback; avoid runtime font download dependency for critical rendering
if local bundling is practical. No tiny/ellipsized critical labels.

Spacing: 4/8/12/16/24/32. Comfortable field/button targets (48+), responsive form
widths, 16–24 page gutters, restrained card radius/shadow. Use Material interaction
semantics/focus/ripple rather than inaccessible GestureDetector-only buttons.
Respect reduced motion and larger text. Do not force unbounded fixed heights.

Navigation proposal (maintain existing indices where they drive deep links):
- Employee: Home / Attendance / Leave / Me.
- Manager: Overview / Attendance / Team / Approvals / More.
- Reports/Profile/Settings in More; capability-gated actions. Avoid hiding necessary
  actions solely because an unknown internal role is guessed from the client.

## Implementation sequence and completion criteria

### 1. Foundation
- Consolidate AppTheme; retain a compatibility export if old imports require it.
- Map legacy color aliases to semantic palette as a transition, then use new
  components where redesigned. Preserve actual status semantics.
- Theme cards, fields, buttons, tabs, chips, navigation, sheets, dialogs, pickers,
  snackbars and lists; light/dark both.
- Add reusable mark/wordmark, page header, section/card and responsive navigation.
- Update the existing shared widgets instead of creating an unused parallel system.

### 2. Auth and entry
- Replace photographic carousel with purposeful welcome and feature presentation.
- Keep saved `hasSeenGetStarted`, login/session and biometric flows intact.
- Replace login background/form hierarchy; retain existing field validation,
  server/database discovery and keyboard/autofill behavior.
- Redesign password reset, 2FA, account switching and app lock consistently.
- Add supported account access guidance/activation; clearly distinguish requesting
  access from an existing account signing in. Do not fabricate a signup backend.
- Remove artificial splash delay if startup can progress concurrently.

### 3. Shell and dashboard
- Replace snake navigation with a consistent accessible adaptive navigation.
- Keep company/profile refresh and role routing behavior.
- Employee: date/greeting, prominent real attendance state and action, duration,
  leave balance and recent activity. Remove unsupported salary/payslip claims.
- Manager: readable present/leave/team/pending summary with clear next actions.
- Update shared welcome/stat/activity/check-in widgets and empty/loading states.

### 4. Feature pages
- Attendance: date/group filters, readable rows/timeline, record drill-down and
  existing-record edit with success refresh; enforce permissions server-side.
- Leave/Approvals: balance, date range, request details, status, calendar and actions.
- Employees: directory, filters, create and Personal/Work/Private detail/edit forms.
- Reports: date selection, clear charts/totals and only supported exports.
- Profile/Settings: account/company/appearance/language/security grouped clearly.
- Audit nested widgets/sheets/dialogs, not just top-level Scaffold themes.

### 5. Integration fixes
- Inspect backend envelope and model shapes before mapping portal leave APIs.
  Preserve date/time semantics, pagination, grant scope and meaningful errors.
- Use GPS attendance endpoint on supported Kormi path; permission/service-off,
  geofence refusal, mocked position, already-changed state and retry must be clear.
  Do not queue offline check-in without an explicitly implemented server-safe flow.
- Reuse existing Odoo transport/session; do not introduce parallel credentials.
- Gate portal create/edit/approve actions to supported grants and endpoints.
- Add meaningful tests for new mappings, state transitions and navigation behavior.

### 6. Verification and handoff
- Replace stale counter test with meaningful app/design smoke coverage.
- Run analyzer/tests once meaningful changes are ready; fix regressions.
- Render real Flutter widgets at narrow/regular/tablet widths, light/dark, larger
  text and keyboard where possible. Add screenshot/golden artifacts if useful;
  keep demo data out of production flows.
- Build APK locally if Android toolchain is usable. Web can be a preview harness
  if native plugins prevent the real app from running in a browser.
- Live Odoo tests require isolated test DB/users. Do not modify production data.
- Report exactly what was rendered, built and tested, and any remaining limits.

## Commands and useful file map

Run from `/home/odoo-dbsl/Downloads/odoo/kormi_hr/app`:

```bash
/home/odoo-dbsl/flutter-sdk/flutter/bin/flutter analyze --no-pub
/home/odoo-dbsl/flutter-sdk/flutter/bin/flutter test --no-pub --reporter expanded
/home/odoo-dbsl/flutter-sdk/flutter/bin/flutter build apk --debug
```

Use `rg` / `rg --files` for searches. Keep logs in `/tmp` or a deliberate artifact
directory. Snapshot comparison:

```bash
diff -qr /tmp/kormi-redesign-before/lib lib
```

Important app files:
- `lib/main.dart`, `lib/app/app_entry.dart`
- `lib/core/theme/{app_theme.dart,themeData.dart,theme_provider.dart}`
- `lib/core/design/{kormi_tokens.dart,kormi_type.dart,kormi_widgets.dart}`
- `lib/core/const/{app_colors.dart,all_design.dart}`
- `lib/features/login/pages/login_layout.dart` (also defines shared login fields)
- `lib/features/get_started_screen/get_started_carousal.dart`
- `lib/features/splashVideo/splash_video.dart`
- `lib/features/employee/bottom_navigation_bar/bottom_navigation_bar_page.dart`
- `lib/features/manager/manager_bottom_nav_bar/manager_bottom_navbar_page.dart`
- `lib/widgets/{widget_welcomecard.dart,widget_checkin_card.dart,
  widget_costoverviewcard.dart,widget_recentActivity.dart}`
- `lib/features/employee/dashboard/{provider,service,page}/`
- `lib/core/api/{kormi_plane.dart,kormi_api.dart,kormi_callkw_bridge.dart}`
- `lib/core/services/odoo_session_manager.dart`

## Update log

2026-09-11: Guide created before application edits. Baseline and confirmed source
findings recorded. Implementation has not begun; foundation is the next task.

2026-09-11 implementation checkpoint: foundation/auth/shells, common cards/search/tabs, attendance drill-down and portal API/UI wiring written. Verification in progress.

2026-09-11 (resume session, Claude) — verified facts, not intentions:
- Analyzer after resume: 0 errors. Backend `dotbd_kormi_hr` suite on kormi_p0_19
  (Odoo 19.0): **36/36 pass** (32 existing + 4 new `test_profile_update.py`).
  The leave routes appended to `controllers/portal.py` pass the
  every-portal-route-has-@requires_grant invariant.
- Stale counter test REPLACED by `test/widget_test.dart`: WCAG contrast checks
  for the palette, KormiNavigation tap→index, status pill label, empty-state
  action, mark/wordmark render in light+dark. Note: a first draft squared the
  luminance channel instead of ^2.4 and wrongly failed `#287A3D`; the real
  ratio is 5.33:1 on white (AA pass). Palette unchanged.
- Portal profile gap CLOSED: live probe showed a portal user can read own
  res.users/res.partner but `res.partner.write` is refused. Worse, the app's
  offline queue then showed the edit as saved locally. Added
  `/kormi/api/v1/portal/profile/update` (own partner only, whitelisted contact
  fields, sudo, audited), `KormiApi.updateOwnContact`, a `res.partner.write`
  interception in `KormiCallKwBridge`, and refusal guards in
  `ProfileProvider` so a refusal shows an error instead of a fake save.
- Launcher icons (mipmap-*/launcher_icon.png, drawable-*/ic_launcher_foreground.png)
  regenerated from the KormiMark 64-unit geometry; adaptive background #182321.
  Originals: `/tmp/kormi-icons-before/`. This also fixes the native Android
  splash, which showed the old purple people-icon.
- Flutter splash showed the K mark twice; `KormiWordmark(showMark:)` added and
  the launch cover now shows it once.
- Infra (all local, restart after reboot): `pg_ctl ... -o "-p 5433 -k /tmp"`,
  Odoo 19.0 on :8169 with db kormi_p0_19, AVD `kormi_test`. Test users
  `e2e.granted@kormi.test` / `e2e.nogrant@kormi.test`, password `Kormi2026test`
  (manager_write grant on the first). Emulator reaches the host at 10.0.2.2.
- Backend suite now verified on ALL THREE targets, 36/36 each:
  18.0 (kormi_p0_18), 19.0 (kormi_p0_19), 19.5 (kormi_p0_195).
  19.5 first failed at import: `test_roles.py` took `Form` from
  `odoo.tests.common`, which 19.5 no longer re-exports. Fixed by importing
  from `odoo.tests.form`, where Form is defined on all three versions.
  19.5 run: `$B/venv/bin/python -m odoo` from `odoo-19.5.post20260831`, addons
  path `kormi_hr/addons,<src>/addons,<src>/odoo/addons`, `--db_host=/tmp
  --db_port=5433 --db_user=odoo`, a spare `--http-port` (HttpCase tests).
- Rendered on emulator and fixed: welcome showed the K mark twice (orbit has
  one) and put its CTA below the fold — now `showMark:false` on the hero
  wordmark and the CTA is pinned in the bottom bar on phones. Login wide
  layout had the same double mark — fixed. Input focus ring was brand red,
  identical to the error ring — focus now uses `onSurface` ink.
- Rendered as portal manager (manager_write) on the emulator: Overview,
  Attendance, Team, Approvals, More all load; server calls all 200
  (capabilities, portal/team, portal/attendance/list, portal/leave/dashboard,
  portal/leave/list); no Flutter errors.
- Fixed from that pass:
  * Selected nav item and selected FilterChip showed THREE colours (pink
    primaryContainer pill, leaf-green icon/checkmark from the Material default
    onSecondaryContainer, red label). `navigationBarTheme.iconTheme` and
    `chipTheme.checkmarkColor/secondaryLabelStyle` now use `scheme.primary`.
  * "1 team members" → pluralised.
  * Attendance cards showed raw floats ("0.0") and raw server codes
    ("Source: mobile") → "7h 30m" and "Recorded in the app / Corrected in the
    app / Recorded in Odoo". Detail page receives the same format.
  * Manager Approvals empty state said "Your leave requests…" → role-aware.
- Profile edit VERIFIED on device as a portal user: Edit → Phone → Save →
  `POST /kormi/api/v1/portal/profile/update 200`; res.partner 75 phone set in
  the DB; audit row `profile.update/applied` with values_before
  {"phone": false} → values_after {"phone": "+8801711223344"}; app shows
  "Profile updated successfully". (kormi_audit_log columns are
  values_before / values_after, not before/after.)
- res.partner phone fields differ by version: 18.0 mobile+phone, **19.0 phone
  only**, 19.5 mobile+phone. The app's mobile-field probe reads
  ir.model.fields, which a portal user is refused, so portal mobile edits were
  silently dropped. `/portal/profile` now returns `contact_fields`, and
  ProfileProvider resolves the mobile field from it on the portal plane.
- "My profile" (More menu) opened a screen titled "Configuration" → retitled.
  Generic grey glyph avatars in the profile header and detail screens →
  KormiAvatar initials; off-palette #4CAF50 camera button → KormiColors.success.
- Mobile row now hidden when the server has no mobile field
  (`ProfileProvider.hasMobileField`, resolved in `resolveContactFields()`,
  triggered from ProfileDetailScreen.initState). Rendered on 19.0: Phone →
  Website, no Mobile row. Initials avatars rendered in header and detail.
  Backend re-verified after `contact_fields`: 18.0 / 19.0 / 19.5 all 36/36.
- Known, deliberate: Website / Job Title are not in the portal contact
  whitelist; a portal edit of them is refused by the server and shown as an
  error (no longer faked). Hiding them in portal edit mode is polish, not done.
- Test-grant note: during the employee pass, uid 40's grant was set to role
  `employee` by SQL (with `is_manager=false` — it is a STORED compute, SQL
  does not recompute it). Restore to manager_write afterwards.
- Employee pass (role=employee) rendered: Home (workday hero, local time,
  green Check in), Attendance, Leave (balance + filters), Me. Server calls all
  200; API confirmed `/portal/team` → capability_denied for this role.
- SECURITY finding, fixed in source: nothing in the app called
  /web/session/destroy — `OdooSessionManager.logout()` only cleared local
  state, so a copied session cookie stayed valid after logout. logout() now
  calls `destroySession()` first (best-effort, 5 s timeout, offline-safe).
  VERIFIED on device: `POST /web/session/destroy 200`, and a copied cookie is
  rejected afterwards.
- Logout REGRESSION found and fixed (2026-09-11): after an employee logged out
  from the Me tab, the app stayed on Home ("Bad state: No Odoo session
  available", greeting "Good , -"). Root cause was not the destroy call:
  `LogoutViewModel._performLogout` used the Me tab's `context`, and
  `ClearProviders.clearAllProviders` resets the tab to Home, unmounting it —
  so `if (context.mounted)` silently skipped `pushAndRemoveUntil(AppEntry)`.
  Fix: capture the root navigator, its context and the providers before any
  clearing; navigate through the root navigator. Verified on device on BOTH
  paths — employee Me tab and manager More → My profile → Logout — each lands
  on server setup, destroy 200 each time, no Flutter errors in logcat.
- PRIVACY fix: the cached profile (`user_profile`, name/login/email/company)
  and queued offline edits (`user_profile_pending_users/_partner`,
  `user_profile_write_date`) survived logout; `loadCachedUser()` does not
  check the uid, so the next person on the device saw the previous person's
  data and could replay their edits. Added the four keys to
  `OdooSessionManager.logout()`'s removal list. Verified: present while signed
  in, absent after logout. `flutter test` 94/94 after both changes.
- uid 40 grant restored to manager_write (is_manager=true, scope team).
- Sign-in button defect (reported by the user; missed by screenshots taken
  8 s after the tap, caught with a 14-frame burst right after Sign In):
  while loading, the button showed Flutter's "BOTTOM OVERFLOWED BY 2.0
  PIXELS" stripe, and the loading state used the grey disabled fill, hiding
  the white "Signing In" text and dots. Cause: `LoginButton`
  (login_layout.dart) is 54 px tall; the theme's vertical padding left 26 px
  for a 28 px loading row. Fix, in `LoginButton` so it covers both callers
  (credentials + add account): no vertical padding, loading content in
  `FittedBox(scaleDown)`, and a busy button keeps the brand fill with white
  foreground (still ignores taps). Regression test "Sign-in button loading
  state fits and keeps the brand fill" — `flutter test` 95/95. VERIFIED on
  device (12-frame burst): red button, "Signing In" + white dots, no stripe;
  authenticate 200 → splash → Overview. No overflow in logcat.
- Observed, not yet changed: after sign-in the splash stays ~3 s while
  `/web/session/get_session_info` is called three times, one second apart
  (callers: app_entry.dart:83 and :105, user_type_role_check_provider.dart:29).
  Candidate for a later speed-up; it is not an error.

## Merge audit — both original apps vs Kormi (2026-09-11, in progress)

Scope: every file of `mobo/mobo_attendance-main` and `mobo/mobo_employee-main`
(dart, kts, xml, java/kt, json, yaml, md, txt, cmake, cc/h, html, properties).

Method and results so far:
- File-type counts: Kormi ⊇ employee app (Kormi is built on it). All Odoo
  models/methods/routes the employee app calls are also called by Kormi.
- 81 of 160 attendance-app Dart files have no same-name/same-class twin. Most
  are its own login/profile/settings/bloc plumbing, superseded by the employee
  app's versions. Feature-level mapping:
  * Leave history / request absence / pending approve-refuse-validate →
    covered by employee `leave/` + `manager_approvals/` (attachments included).
  * Employee list, attendance list/filters, analytics report, employee and
    attendance create/edit → covered (manager_employees, manager_attendance,
    manager_report, *_form pages).
  * Switch account, 2FA, biometrics, self-signed cert, language (ML Kit
    on-device translation + Settings "Language") → covered.
  * **Attendance month calendar — MISSING.** Attendance app `CalendarPage`
    merges hr.attendance + approved hr.leave + public holidays
    (resource.calendar.leaves without holiday_id) + `hr.leave.mandatory.day`
    + the working schedule (resource.calendar.attendance → weekends). Kormi
    only has leave calendars. `hr.leave.mandatory.day` is called nowhere.
  * GPS check-in: attendance app sent lat/long to systray_check_in_out, looked
    up the country via `geocoding`, and sent the device's public IP to
    api.ipify.org. Do NOT port the ipify call (third-party leak; Odoo records
    the IP itself). Kormi internal check-in sends no coordinates — check.
  * `account.move` use was only a connectivity fallback — not a feature.
- Platform: Android perms equivalent (ACCESS_NETWORK_STATE comes from the
  connectivity plugin manifest; USE_FINGERPRINT is the deprecated form of
  USE_BIOMETRIC). **iOS Info.plist lacks NSLocationWhenInUseUsageDescription
  although Kormi uses geolocator → iOS terminates the app on the permission
  request.** Fix: add the key.

Internal-user permissions (the user's main ask: "internal user, if they have
access, can see related things"):
- Shell choice for internal users = `UserRoleService`: only
  hr.group_hr_user / hr.group_hr_manager → manager shell, everyone else →
  employee shell. An Attendance Officer, Time Off Officer or team leader with
  no HR group gets the employee shell and cannot reach their team at all.
- `KormiAccess._flag` returns true for every internal user, and the manager
  shell always shows all four tabs regardless of rights.
- `UserTypeRoleCheckProvider`: Odoo 18 path reads `sel_groups_1_10_11` and
  compares fixed group ids (1/10/11); ids differ per DB (19.5 DB: portal=11,
  system=5). Odoo 18 session_info already has is_admin / is_internal_user /
  is_public (web/models/ir_http.py) → use it for 18 as for 19+.
- Group xml ids present on 18.0, 19.0 and 19.5 alike: hr.group_hr_user/manager,
  hr_attendance.group_hr_attendance_officer/manager,
  hr_holidays.group_hr_holidays_user/manager/responsible.

Plan (execute in order, record results here):
1. Internal capability model: derive can_view_team / can_view_attendance /
   can_edit_attendance / can_approve_leave / can_manage_employees / is_manager
   from Odoo groups (+ "manages employees" via parent_id / attendance_manager_id
   / leave_manager_id) — server side in `/capabilities` for the internal plane,
   with a Dart has_group fallback for servers without the module. Route and
   gate manager-shell tabs by these flags.
2. Replace the Odoo 18 sel_groups lookup with session_info.
3. iOS location usage keys.
4. Port the attendance month calendar (attendance + leaves + public holidays +
   mandatory days + schedule weekends) for the employee Attendance tab.
5. Internal GPS: send coordinates with systray check-in when available.
6. Verify on device with test users in kormi_p0_19 (password Kormi2026test):
   int.emp (no HR group), int.att (attendance officer), int.leave (time off
   officer), int.lead (team leader, no group), int.hr (HR officer); all manage
   employee "Int Staff". Backend tests on 18.0/19.0/19.5.

Progress (2026-09-11):
- Server: `controllers/auth.py` `_internal_access(user, has_suite_group)`;
  `/capabilities` returns `access` (internal plane only; `grant` stays portal
  only). Tests `tests/test_internal_access.py` (6). 19.0: 42/42 pass.
- App: `KormiAccess` reads `access` (`hasInternalAccess`,
  `canViewTeamAttendance`, `canManageEmployees`, internal `isManager`); plain
  Odoo without the module keeps the old "everything true" behaviour.
  `AppEntry` routes internal users by `KormiAccess.isManager` when the server
  answered, else by `RoleProvider` (whose has_group fallback now also counts
  attendance / time off officer groups). Manager shell tabs are built from
  the flags (`_ManagerTab` list, no fixed indexes). Manager More page gained
  My day / My attendance / My time off (self-service was unreachable from the
  manager shell); Reports need team-attendance rights.
- 10 read-only `hr.employee` lookups in manager dashboard/attendance/
  approvals/report services → `hr.employee.public` (only HR Officers can read
  hr.employee; every needed field exists on .public in 18/19/19.5).
  `get_time_off_dashboard_data` stays on hr.employee (a method, not a read).
  Fixed `fetchEmployeeIdFromUser` (domain [] → user_id = uid; HR Officers got
  a random employee's id).
- Odoo 18 user type now from session_info (sel_groups code removed).
- iOS: NSLocationWhenInUseUsageDescription added.
- Backend: 42/42 on 18.0, 19.0 and 19.5 (was 36 before the 6 new tests).
- Live `/capabilities` on 19.0 per test user (HTTP probe):
  int.emp → self-service only; int.att → manager + team attendance;
  int.leave → manager + approvals + directory (19.0's Time Off Officer
  implies HR Officer); int.lead → self-service only (a team lead with no HR
  group has no Odoo rights over the team — correct, not a bug); int.hr →
  manager + directory, NO approvals / team attendance (19.0's HR Officer
  implies neither); e2e.granted → portal plane, grant manager.
- Device driving: `scratchpad/drive.py` taps by on-screen text via
  `uiautomator dump` (Flutter semantics are exposed), e.g.
  `drive.py 'tap:More' 'tap:My profile' 'tap:Logout' 'tapx:Log Out' 'login:int.att' 'dump'`.
- Device pass on 19.0 (build with all of the above):
  * int.att → manager shell, tabs Overview / Attendance / More. Team
    attendance shows Int Staff's record (after pull-to-refresh; tabs do not
    refetch on switch); Overview "1 Present today". RPC as int.att confirms
    Odoo returns that record (attendance_manager_id rule).
  * int.leave → Overview / Team / Approvals / More (no Attendance). Approvals
    calendar + time off render; Team lists 11 employees.
  * int.hr → Overview / Team / More (no Attendance, no Approvals). Team 11.
  * int.emp → employee shell Home / Attendance / Leave / Me; Home shows
    greeting, Check in, At a glance.
  * More (manager shell) shows My day / My attendance / My time off; Reports
    only with team-attendance rights. "My time off" renders.
  * "My day" (employee DashboardPage pushed from the manager shell) renders
    fully (greeting, Check in, At a glance) after 13 s — slow, not stuck.
    The employee dashboard makes ~10 sequential requests and each arrives
    ~1 s apart on the emulator while the server answers in milliseconds.
    The retry wrapper only delays on failures. Measured: one raw HTTP round
    trip from inside the emulator to 10.0.2.2:8169 takes 650–1000 ms; the
    same request from the host takes ~10 ms. The ~1 s per request is the
    emulator's NAT networking, not app code — do not "optimise" for it, and
    re-measure on a real phone before judging app speed.
  * int.lead → employee shell (Home / Attendance / Leave / Me) — correct.
  * Portal manager e2e.granted → still 5 tabs (no regression).
  * Employee Attendance tab already composes the attendance-app calendar
    sources: hr.attendance, hr.leave, hr.leave.get_unusual_days (schedule
    non-working days) and resource.calendar.leaves (public holidays). Only
    `hr.leave.mandatory.day` is missing.
- Fixed: `ProfileProvider._getPartnerMobileFieldName` probed ir.model.fields
  (admin only) for every internal user → server "not allowed to access
  Fields" warnings and dropped mobile edits. Now one `res.partner.fields_get`.
  Verified: int.hr session 0 ir.model.fields calls, 0 warnings.
- Server tracebacks seen during the pass were `FileNotFoundError` in
  ir.attachment `_file_read`: a missing filestore file in the TEST database
  (image), not app code.
- Mandatory days (last missing piece of the attendance-app calendar) —
  DONE and verified on device: service `fetchMandatoryDays` calls
  `hr.employee.get_mandatory_days(start, end)` with no ids (18.0/19.0/19.5
  all have it; it answers for the user's own employee and applies Odoo's own
  company / working-schedule / job (19+) / department filters). Provider
  `mandatoryDates` / `isMandatory`; calendar marks the day with a dark ring
  (it is still a working day, so present/absent dots stay) and the legend
  (now a Wrap) has "Mandatory". Test day 2026-09-15 in kormi_p0_19 shows the
  ring; server log `hr.employee.get_mandatory_days 200`. On 19.5 the read
  needs `hr_holidays.group_hr_holidays_employee` (not implied by
  base.group_user in that DB) — without it the call fails quietly and no
  rings are drawn.
- Pre-existing calendar bug fixed: every day cell showed "BOTTOM OVERFLOWED
  BY 2.0 PIXELS" (48 px rows, ~42 px content inside 4 px padding). rowHeight
  54, cell content at natural size in `FittedBox(scaleDown)`. Verified: no
  stripe at font scale 1.0 and 1.3.
- Fixed at font scale 1.3: the Attendance tab's "Check In" button label was
  clipped (`SizedBox(height: 40)` in widget_attendance_checkout_card.dart).
  Now `BoxConstraints(minHeight: 40)`, and the card matches Home: green
  (KormiColors.success) "Check in", outlined "Check out", sentence case.
  Verified on device at 1.3: full label. Home's check-in card was already
  fine at 1.3.
- Internal GPS check-in (attendance-app feature): the internal path called
  `/hr_attendance/systray_check_in_out` with `{}`; the attendance app sent
  latitude/longitude. Route signature is `(latitude=False, longitude=False)`
  on 18.0, 19.0 and 19.5. Now: `MobileAttendanceService.tryPosition()`
  (best-effort, 8 s, never throws — internal check-in must keep working
  without GPS) → `AdministratorDashboardService.checkIn/checkOut(employeeId,
  latitude:, longitude:)`. Success detection reads `attendance_state`, which
  `_get_user_attendance_data` returns on all three versions (19.5 wraps it
  in `_get_attendance_action_response`, same key). Device: check-in works
  (record 21, "You're checked in").
  GPS VERIFIED: Odoo stores coordinates only when the company setting
  `res.company.attendance_device_tracking` is on — otherwise
  `_get_geoip_response` returns just {'mode'} and drops them (that is why
  record 21's check-in had none: the test company had it off). With it on,
  the device check-out stored out_latitude 23.8103 / out_longitude
  90.4124983 (the emulator's geo fix) and Odoo geocoded "1229 ঢাকা,
  Bangladesh". The setting was restored to off afterwards (test DB).
  To record GPS for internal users: Attendance settings → device tracking.
- Pending: dark-mode pass; consistent treatment of the remaining list /
  form / report / settings screens.

## Feature expansion plan (user request 2026-09-11) — work in this order

User brief (paraphrased): offline mode with a 7-day cache that refetches when
the internet returns; a top-bar "No internet" banner that turns green and
disappears on reconnect; live working-time timers (own on Home; all
employees for permitted managers/portal users) that change colour past the
working schedule; permitted users see others' time off, internal users
approve/refuse, time-off details (approver, accrual plans, public holidays,
mandatory days); downline visibility by org chart, switchable per user; GPS
off → prompt to turn on, and record the IP; today filter Present / Absent /
Late; download reports from the ZKTeco / Hikvision / combined modules (hidden
if not installed, permission per user); payroll (Odoo Enterprise hr_payroll
AND the suites' own dotbd payroll), portal read-only by level, internal
create/edit per Odoo rights; device configuration and logs from the suites
per permission, hidden if not installed; an About section (company +
developer). Payroll/device work is now explicitly requested (overrides the
"no payroll/biometric" line at the top of this guide).

Facts established before planning:
- Enterprise sources: `odoo_18.0+e.20260626`, `odoo_19.5+e.20260831`
  (`hr_payroll` present), `odoo_17.0+e`, `enterprise-master`. Test DBs run
  community 18.0 / 19.0 and 19.5+e; none has hr_payroll installed.
- kormi_p0_19 has `dotbd_hr_zkteco_hikvision` installed: devices
  (`biometric.device.details`, `biometric.device.log`), `late.check.in`,
  `daily.attendance`, payroll (`dotbd.payslip`, `.payslip.batch`,
  `.salary.template`, `.salary.component`, `.fine.rule`, `.employee.salary`,
  `.payslip.payment`), report wizards (`attendance.report.wizard`,
  `employee.attendance.sheet.wizard` PDF/XLSX, `dotbd.attendance.statement
  .wizard`, `batch.pdf.generation.wizard`), report actions (payslip PDF,
  salary certificate, roster, attendance sheet/statement). Groups:
  group_attendance_employee/officer/manager/admin, group_payroll_access,
  group_dotbd_payroll_visible.
- App: `ConnectivityService` (internet + server streams) exists, but its
  `ConnectionStatusBanner` is mounted only in the dead legacy home_scaffold.
  No general data cache. Internal time-off approve/refuse/validate exist
  (manager_calendar_service).

Phases (each: server + app + tests + device check + guide entry):
1. Connectivity banner + 7-day offline read cache (cache successful reads at
   `callKwWithCompany` / `KormiApi._call`, serve ≤7-day copies offline, mark
   screens "offline copy", refetch on reconnect; writes are refused offline
   with a clear message — no silent queue).
2. GPS: prompt to enable location services/permission before check-in;
   record IP on the portal toggle server-side; internal relies on Odoo's
   device tracking (document the company setting).
3. Live working timers: own (Home) + team board for permitted users;
   overtime colour from the working schedule (resource.calendar hours).
4. Today board filters: Present / Absent / Late (schedule start; suite
   `late.check.in` when installed).
5. Time off for others + details: approver(s), allocations/accrual plans,
   public holidays, mandatory days; portal via grant flag, internal via
   Odoo rules; internal approve/refuse (exists — surface on detail).
6. Downline by org chart: portal grant scope 'team' exists; internal users
   get a per-user policy (new `kormi.user.policy`, HR-managed) with an
   on/off switch; screens scope by `child_of` the user's employee.
7. Suite reports: download PDF/XLSX through the wizards; new grant flag
   `can_download_reports` (portal) / suite groups (internal); hidden when
   no suite is installed.
8. Devices & logs (suite): list/add/configure devices, view logs; internal
   only, per suite groups; hidden when not installed.
9. Payroll: detect Enterprise `hr_payroll` and/or suite dotbd payroll;
   portal read-only with levels (own / team / all); internal CRUD per Odoo
   ACLs (payslips, batches, structures/templates, rules/components,
   contracts/employee salary, deductions/fines, compute).
10. About: company details (from Odoo res.company) + developer information.

Permissions added along the way are recorded here as they land, with the
per-user switches listed in one table at the end of phase 10.

About page content (phase 10) — supplied verbatim by the user:
- Company: Dot BD Solutions Limited. "Copyright © 2025 Dot BD Solutions
  Limited. All rights reserved." Author: Rafiur Rahman Rafit. Licensed under
  LGPL-3. Website www.dotbdsolutions.com · Email info@dotbdsolutions.com ·
  LinkedIn https://www.linkedin.com/company/dot-bd-solutions/ · YouTube
  https://www.youtube.com/@DotBdSolutionsLimited · Facebook
  https://www.facebook.com/dotbdsolutions · Developer http://rafiurrahmanrafit.com/
- Module features that appear when installed, each linked to the Odoo Apps
  store: dotbd_hr_zk_attendance_suite
  (https://apps.odoo.com/apps/modules/19.0/dotbd_hr_zk_attendance_suite),
  dotbd_hr_hikvision_attendance_suite
  (https://apps.odoo.com/apps/modules/19.0/dotbd_hr_hikvision_attendance_suite),
  dotbd_hr_zkteco_hikvision
  (https://apps.odoo.com/apps/modules/19.0/dotbd_hr_zkteco_hikvision); all
  modules: https://apps.odoo.com/apps/modules/browse?author=Dot%20BD%20Solutions%20Limited
  Show installed/not-installed per module (from `/capabilities` suite info).
- Also the Odoo company's own details (res.company name, address, contacts).

Phase 1 design (implemented 2026-09-11, verification below when done):
- `core/services/offline_cache.dart`: read-through cache, one JSON file per
  request in the app support dir (`kormi_cache/<scope hash>/<key hash>.json`,
  full key stored and compared), scope = server|db|uid, 7-day expiry
  (`purgeExpired` at AppEntry start), `clearAll` on logout. Reads only:
  call_kw methods search_read/read/search/search_count/read_group/
  web_read_group/web_search_read/web_read/fields_get/name_search/has_group
  and `get_*`; RPC `/web/session/get_session_info`,
  `/hr_attendance/attendance_user_data`, and Kormi `/kormi/api/v1/*` except
  toggle/edit/request/approve/update/auth/token/enroll/refresh/revoke.
  Writes are never queued (wrong timestamps, skipped server checks).
- `ConnectivityService` rewritten: online = the Odoo server answers an HTTP
  request (`/web/health`; any reply counts, so 19.5 without that route is
  fine) — no longer "example.com resolves", which made LAN-only Odoo
  unusable (`getClientEnsured` refused to build a client). Requests report
  success/network failure via `callWithSession`; offline → re-probe every
  8 s; `onReconnected` stream.
- `KormiConnectionBanner` in `MaterialApp.builder`: red "No internet" (+ age
  of saved data being shown), green "Back online" 2.5 s, then hidden.
- Shells refetch on reconnect, only screens the user may use.
- get_session_info in AppEntry/UserTypeRoleCheckProvider goes through the
  cached path so an offline start keeps portal vs internal correct.
- Dependency added: path_provider.
- Phase 1 VERIFIED on device (int.emp, 19.0, `svc wifi/data disable`):
  red banner "No internet connection" / "No internet · showing data saved
  just now"; Home keeps its content offline; pull-to-refresh offline serves
  saved copies; offline cold start opens Home with content (not login), and
  the plane/role come from the cached capabilities + session_info; on
  reconnect requests resume in ~1 s, banner clears, Home refetches
  ("Good Morning, Int Employee"). Cache lives in
  `/data/user/0/com.dotbdsolutions.kormihr/files/kormi_cache/` (17 files
  after one session). `flutter test` 97/97 incl. two banner tests.
- Bugs found and fixed while verifying: (1) the banner swapped the widget
  above the Navigator between states → every offline/online flip rebuilt the
  app from the splash screen; now always `MediaQuery.removePadding(removeTop:
  showing)` + regression test "the screen underneath keeps its state across
  flips". (2) `DashboardProvider.refreshDashboard` had no error handling: one
  failed request left the loading flags set and Home a skeleton forever; each
  part now fails alone and the flags settle in `finally`. (3) The company
  list (`safeCallKwWithoutCompany`) was not cached → "No companies" offline;
  now cached, and refreshed on reconnect.
- Debug builds log `kormi-cache miss (offline): <key>` (kDebugMode only).
- Employee-pass fixes from the list below are in source and rendered (FAB only
  when records exist + CTA in empty state, "N days" formatting, Me tab has no
  back arrow at root, greeting comma).
- Found in employee pass, to fix: Leave FAB covers the end of the list /
  empty-state text; "0.0 days" raw float; Me tab root shows a back arrow;
  greeting "Good Morning E2E Granted!" lacks a comma.
- Next: those fixes, logout verification, restore uid 40 to manager_write,
  no-grant user, internal admin pass, dark mode, large text.


## Latest continuation — Codex, 2026-09-11 (About request)

The user supplied the same attachment twice with exact About copy, module URLs,
contacts and a transcript of Claude's offline/location work. The current source
now includes those offline/cache, permission, profile and location changes from
Claude. Preserve them; do not reapply old snippets or restore the initial snapshot.
The expansion phases above remain tracked; this continuation is completing the
newly repeated About requirement and validating the merged source.

About implementation (completed; verification below):
- New `lib/features/about/about_data.dart` and `about_page.dart`.
- Accessible from Settings > About and directly from manager More.
- Exact user company/copyright/author/LGPL-3/contact/social/author-site copy.
- All three module cards + exact Odoo Apps URLs + all-modules author link.
- Backend capabilities now includes `installed_modules` for the three known suite
  names, read from actual module installation state. The old `suite` discriminator
  cannot distinguish the combined addon from both standalone addons; do not label
  exact modules Installed from that alone.
- Capabilities includes the connected company's public contact information:
  internal current company, portal granted employee's company, none for no grant.
- Unknown/unreachable/older backend shows Not checked rather than false Not installed.
- Original component license notices remain; app About copy is the user's LGPL-3
  declaration, not a relabeling of the separately licensed backend/third parties.
- Odoo Apps pages could not be fetched by web tools (429/timeout); exact supplied
  URLs are used, with conservative descriptions grounded in the local modules.

Next: add About payload/layout/link tests, run analyzer/full Flutter tests, rebuild
APK, inspect About on the local emulator, and run backend capability tests on the
isolated test database(s). Update results here before final response.


### About verification checkpoint — 2026-09-11, Codex

- Full Flutter suite: **104/104 passed**, including seven new About tests.
- About tests cover exact module metadata filtering, unknown/old-backend states,
  every supplied link target, and 320/800 logical-pixel widths at 1.6 text scale,
  in both light and dark themes. A narrow-layout wordmark overflow was fixed by
  using scaleDown; preserve `showMark` from the previous continuation.
- Full analyzer: **0 errors, 259 warnings, 580 infos (839 total)** on the merged
  source. This is not a lint-clean claim. No diagnostics in the new About files.
- Debug APK successfully built and installed on emulator-5554. Artifact:
  `app/build/app/outputs/flutter-apk/app-debug.apk`.
- About backend HTTP tests: **2/2 passed on each of Odoo 18, 19 and 19.5**.
  Tests assert exact known installation flags, no company disclosure for a
  portal account without a grant, and only public company fields with a grant.
- Odoo 18/19 used `kormi_p0_18` / `kormi_p0_19`. The existing 19.5 test database
  could not boot because unrelated `fraud_check_bd` writes removed field
  `payment.provider.state`. No unrelated addon was changed. Created isolated
  `kormi_about_195_20260911`, using core + Kormi addons only; About tests passed.
  This proves 19.5 core compatibility, not that the broken full addon set works.
- Backend test invocation: version-specific `../venv/bin/python -m odoo`,
  `--db_host=/tmp --db_port=5433 --db_user=odoo`, exact `--db-filter`, isolated
  HTTP port, `--test-enable --test-tags /dotbd_kormi_hr:TestAboutCapabilities
  --stop-after-init`; `-u dotbd_kormi_hr` for existing DBs, `-i dotbd_kormi_hr
  --without-demo` for the clean 19.5 DB. Avoid inherited odoo.conf filters.
- Refreshed the existing local Odoo19 development server on :8169 to load the
  new capabilities response (same test DB; log `/tmp/kormi_server_about.log`).
  Emulator existing internal employee session navigated Me > Settings > About.
  Workplace name and real module states render; copyright/contacts/social links
  scroll into view. Light and dark screens inspected. No attendance write made.
- Screenshots: `docs/screenshots/about/light-top.png`, `light-company.png`,
  `dark-top.png`. Dark About wordmark explicitly uses its onDark variant for
  readable green HR lettering.
- Logs for this run: `/tmp/kormi-about-full-tests.log`,
  `/tmp/kormi-about-full-analyze.log`, `/tmp/kormi-about-build.log`,
  `/tmp/kormi-about-backend18-verified.log`,
  `/tmp/kormi-about-backend19-verified.log`,
  `/tmp/kormi-about-backend195-clean.log`. Last visual adjustment has its own
  `/tmp/kormi-about-final-tests.log` and `/tmp/kormi-about-final-build.log`.

### Resume from here

The repeated **About requirement is implemented**. Do not recreate it or undo
Claude's offline/location/profile/permissions work. The larger expansion list
above (phases 3–9: timers/filters/leave detail/downline/report/device/payroll work)
is not marked complete by this checkpoint. Resume those items from the current
source and verify each against the actual installed suite and user permissions.
The original Mobo apps remain reference sources. Do not reset the workspace or
restore the early backup over this merged implementation. Production deployment
and a complete device/role walkthrough of every expanded feature remain separate
from these successful About checks.

## Active expansion request — 2026-09-11

User explicitly requested completion of offline detection/7-day cached reads and
reconnect refresh; schedule-aware live employee/team timers; scoped leave detail,
internal approvals, allocations/accruals/public/mandatory days; per-user switchable
organisation downline access; GPS enable prompt and attendance IP; present/absent/
late filters; suite report downloads with individual permissions; installed-suite
device configuration/logs for authorised internal users; installed Enterprise
payroll with native access controls, internal editing and explicitly scoped
read-only portal access. About is already complete.

Implementation order: (1) repair offline races and cache reliability, (2) shared
server-enforced workforce permission/scope and live workday endpoint + native UI,
(3) leave/calendar detail and internal approval, (4) reports/devices/payroll
capability adapters and screens. Validate on isolated Odoo databases and Flutter.
Never infer access from a menu alone; portal calls must check grants and employee
scope on the server, internal calls preserve Odoo ACLs/record rules. Module absence
hides workspace navigation; report availability may be shown disabled with reason.
Cache only authorised fetched data, seven-day expiry; offline writes are not queued.

### Expansion implementation checkpoint — 2026-09-11 (in progress)

Implemented after the repeated RESUME messages:
- Connectivity probes every 8 seconds even while online (Wi-Fi association can
  survive a lost uplink); proxy 5xx no longer signals successful recovery;
  probe/request revisions discard stale results. Session calls time out at 25s.
- Offline cache: exact scope validation, atomic temporary-file replacement,
  immediate offline miss, awaited persistence, generation guard against a late
  response repopulating the cache after logout. Five new cache tests pass.
  Existing caches written without scope metadata need one online reload.
- Reconnect refresh now redetects access even when a plane was already known.
- Native `features/workforce/live_workdays.dart`: Home own timer; scoped team
  page + present/absent/late filters. Server snapshot + one-second ticking,
  30-second refresh, offline saved mode. Calendar timezone, local day boundary,
  planned working intervals/leave exclusions; 18/19 lunch deduction, 19.5 native
  elapsed-time semantics. 19.5 uses resources_per_tz rather than old resources.
- New controllers `workforce.py`, `workspaces.py`: scope checks before portal
  sudo; ordinary internal ORM reads preserve ACL/rules. Explicit internal grant
  can delegate scoped team workday reads. No client-supplied model sudo proxy.
- New grant fields: include_descendants, can_view_leave, can_download_reports,
  payroll_scope (self/scope), can_view_payroll_setup. Editable Odoo grant form.
  Backend manifest bumped 1.1.0 -> 1.2.0: MUST upgrade module before new app.
- HR workspace in Me and manager More. Module/ACL-aware native record lists,
  read-only portal details, internal 'Open full Odoo workspace' for original
  create/edit/approve/compute forms. This is an embedded authenticated Odoo web
  workspace, NOT a native recreation of every Enterprise payroll form.
- Portal payslips/contracts are self/scoped only; related batches/structures/
  rule descriptions require additional setup flag, limited to scoped payslips.
  Payroll absent => entries hidden. Device management/logs internal only,
  installed suite + native ACL required. Internal report wizards discovered
  only from actual installed suite action definitions.
- Native scoped suite Excel export (summary/detailed/anomaly/late_checkin),
  employee_ids derived on server, date range <=366 days and scope <=500 people.
  Portal grant must allow export. Report-generation endpoint excluded from cache.
- Authenticated web downloads restricted to same origin, redirects refused;
  web cookies cleared on logout. Existing GPS enable prompt and IP recording
  preserved. About implementation retained.
- Cross-version leave type adapter: holiday_status_id/hr.leave.type on 18/19,
  work_entry_type_id/hr.work.entry.type on 19.5. More 19.5 legacy app ORM paths
  may still need adaptation; do not claim whole Enterprise stack certified.

Verification so far: Flutter 109 passed; new UI has no analyzer errors; debug APK
built. Full backend tests 50/50 passed on 18 and 19 (19 test DB currently has
unavailable Enterprise addon references, so runtime module warnings remain).
19.5 new calendar/live tests now pass; fixing new test fixture's required time
code before rerun. Suite export test inspects actual XLSX shared strings and
confirms out-of-scope employee is absent. Final emulator checks and final test
results still pending; continue from current source, not old checkpoints.

### Resumed by Claude — 2026-09-11 (fresh verification of the merged source)

- Whole-app `flutter analyze`: 0 errors (840 issues). `flutter test`: 109/109.
- Backend `--test-tags /dotbd_kormi_hr`: **50/50 on 18.0 (kormi_p0_18), 19.0
  (kormi_p0_19) and 19.5 (isolated kormi_about_195_20260911)**. The 19.5
  fixture issue noted above is resolved. Logs: /tmp/claude-resume-b18.log,
  -b19.log, -b195.log.
- kormi_p0_19 is now on module 1.2.0 (upgraded by the test run); the :8169 dev
  server was restarted on it. Emulator location restored to on (mode 3) after
  an interrupted location-prompt test.
- Next: emulator walkthrough of the expansion features (live timers + team
  filters, HR workspace, suite report export, location prompt, portal IP).
- Device (int.emp, 19.0): Home "Your working time" card renders; with the
  network off it correctly shows "Saved workday · reconnect for live
  updates" under the red banner (an apparent bug turned out to be the
  emulator's Wi-Fi left disabled — zero requests reached the server). With
  the network back: "Updates every 30 seconds", `/kormi/api/v1/workforce/live`
  200 ×3. Location prompt: location off → Check in → "Turn on location" →
  Turn on → location enabled → the check-in continued by itself (record 32,
  systray), card "Working · 00:00:11" ticking; check-out closed it.
- Timezone shows "UTC" for the int.* test users (created without tz) —
  test-data fact, not an app defect.
- Portal IP VERIFIED (e2e.granted, More → My day → Check in): record 33
  `in_ip_address` 127.0.0.1, in_latitude/longitude 23.8103/90.4125,
  kormi_source mobile; check-out `out_ip_address` 127.0.0.1 (the emulator's
  host NAT appears as loopback to the dev server).
- Fixed: the live card stayed "Not checked in" for up to 30 s after a
  check-in (it only polled). New `core/events/workday_refresh_bus.dart`,
  fired by DashboardProvider after a successful internal or portal
  check-in/out; LiveWorkdays reloads on it. VERIFIED from the server log:
  each `portal/attendance/toggle` is followed by `/workforce/live` within
  0.1–0.6 s (06:45:12.9→13.5, 06:45:24.0→24.1, 06:46:28.9→29.0), plus the
  regular 30 s polls. flutter test 109/109, analyzer 0 errors.
- BUGS found on device and fixed (Claude, resume):
  1. Team board: an Attendance Officer (int.att) got "You do not have access
     to these workdays" (workday() read non-public hr.employee fields), while
     HR/Time Off officers with no attendance rights got ALL employees listed
     (all counted absent). `workforce.employee_scope` now builds an internal
     team from ATTENDANCE rights — attendance user/manager or suite
     officer/manager/admin → whole company; attendance officer → employees
     whose attendance_manager_id is the user + self; anyone else → self.
     Employee metadata via sudo; attendance rows keep the user's rights.
  2. HR workspace: `/workspaces/catalog` searched ir.actions.act_window as the
     user; Odoo 19 allows that to admins only → AccessError for every
     non-admin internal user, and the app printed the raw traceback. Actions
     are now discovered with sudo and offered only when the user is in the
     action's groups (`_action_allowed`, group_ids/groups_id); model ACLs
     still apply.
  3. App: `KormiApi._call` put any exception text on screen. Now network →
     "No connection…", AccessError → access_denied "You do not have access to
     this.", else server_error generic message; details only in debug log.
  4. `_internal_access(user, has_suite_group, grant)`: an internal user with
     a delegated Kormi team grant also gets can_view_team_attendance.
  New tests `test_internal_team_scope.py` (3). Backend **53/53 on 18.0,
  19.0 and 19.5** (isolated DB). flutter test 109/109; kormi_api.dart clean.
- Team board VERIFIED on device after the fix (int.att): lists "Int
  Attendance Officer" and "Int Staff" (the employee they are attendance
  manager of); Present → Int Staff; Absent/Late empty before the 08:00 UTC
  shift start. HR workspace for int.att: Working today, Time off,
  Allocations & accrual plans, Public holidays, Mandatory days — no
  traceback; no report entry (no suite group — correct).
- Worked time clamped to "now" in `workday()` (a check-out stamped in the
  future counted time that had not happened yet).
- Admin pass: in kormi_p0_19 the admin user had NO read access to the
  suite's models (biometric.device.details/.log, zk/hikvision.machine
  .attendance, attendance.report.wizard) — those ACLs belong to the suite's
  own groups. The catalog correctly hid them. After adding admin to
  `dotbd_hr_zkteco_hikvision.group_attendance_admin` (TEST DB only) the
  catalog lists devices, device logs, ZKTeco/Hikvision logs, "Download
  attendance report" and the suite actions (Attendance & Salary Statement,
  Review History Report, Generate Attendance Report, Monthly Employee
  Statement). Device: report page (date range, Summary, Download Excel) →
  `/workspaces/report/download` 200 in 0.8 s → Android save dialog → "Report
  saved." → `/sdcard/Download/Attendance_Summary_2026-09-01_2026-09-11.xlsx`
  6,592 bytes, valid Excel 2007+.
- Backend 53/53 on 18.0, 19.0 and 19.5 after all fixes. WARNING: one 19.0
  run accidentally used Odoo 18.0 (`../venv/bin/python` from the wrong cwd)
  and failed with "translate IS TRUE" — always use the absolute interpreter
  path of the matching version.
- Not verified on device (and why): Enterprise payroll — no test DB has
  `hr_payroll` installed (only the 19.5+e source has it; the isolated 19.5
  DB is core + Kormi); live device passes against 18.0 / 19.5 servers; the
  embedded "Open full Odoo workspace" create/edit/compute forms.
## UI decisions from the owner (2026-09-11)

- **Light theme only.** "Keep it light theme, I don't like dark theme."
  `ThemeProvider` now always returns ThemeMode.light (a stored `darkMode`
  pref from older builds is ignored) and Settings has no Appearance/Dark
  Mode section. The owner noticed dark text on dark cards in dark mode —
  many legacy screens hard-code black text; do not reintroduce dark mode
  without auditing them. New code must use theme colours, not fixed ones.
- **Clean, permission-driven UI.** Show only what the user may use; hide
  uninstalled-module features entirely (About explains them). HR workspace
  redesigned: sections (Today / Time off / Attendance & devices / Reports /
  Payroll), one icon + one-line description per entry, "Read only" chip for
  portal users, "Working today" only with team-attendance rights, empty
  state when nothing is permitted. Verified on device (admin): sections
  render; Settings shows no Appearance section. flutter test 109/109.

## Geofence / map / review / KPI / device request (user, 2026-09-11) — plan

User brief (paraphrased): global geofence switch with MULTIPLE global fences
(configurable radius); each employee can have their own multiple fences plus
checkboxes "use global fences" and "remote check-in/out allowed"; check-in
only inside a fence when on. Map in the app: fence areas + check-in/out
points; portal employee sees own; managers (internal or portal) with
permission see others; list of check-ins/outs, tap → Google Maps; internal
users with rights can correct. Attendance review (suite) — internal edit per
rights, portal read/fix per grant. Monthly calendar grid like the suite
(weekdays, leaves, late…) with filters (device, work location, department,
employee, month, year) and report downloads (suite wizard options). KPI
dashboard (cards, charts, roster) for HR/managers only — hidden from plain
employees. Device manager for internal users with suite rights. Everything
suite-specific appears only when a suite (ZKTeco / Hikvision / combined) is
installed; About shows what each module adds. **Never modify the suites;
only `dotbd_kormi_hr` and the app.** Internal permissions = the user's Odoo
groups (Attendance, Employees, Time Off, Recruitment, suite groups).

Facts established:
- Kormi already has global fences: `kormi.site` (name, lat/lon, radius,
  optional IP CIDRs, company, maps_url), `kormi.config.geofence_enabled`
  (BLOCKS) vs `office_fence_enabled` (display only), grant `site_ids` +
  `require_geofence`, `portal._checkin_sites/_resolve_geofence` (portal only).
  Kormi `hr.employee` only adds `kormi_checkin_blocked`.
- Suite dashboard = suite HTTP routes (no change needed):
  `/attendance/main/dashboard/data` (jsonrpc, month, year, department_id,
  employee_id, device_id, work_location_id) → summary (present, absent,
  on_leave, late, total_fine…), roster (rostered, on_shift, off_schedule,
  night, flexible, review…), monthly calendar (employees × dates with
  cell_class/cell_text), devices/departments/work_locations; `/filters`;
  suite's `_is_attendance_officer()` limits regular employees to themselves.
  Payroll dashboard `/payroll/dashboard/data`.
- Suite review: `hr.attendance.dotbd_needs_review`, `dotbd_review_state`,
  `dotbd_reviewed_on`; wizard `dotbd.review.report` (xlsx/pdf).
- Suite device model `biometric.device.details`: action_download_*,
  action_test_connection, action_refresh_device_info, action_set_timezone,
  action_restart_device, action_sync_users_to_device, action_start/stop_live
  _capture…; counters user_count, record_count, device_status, adms_status,
  pyzk_status, last_download_time. ACL = suite groups only.
- Map: `flutter_map` + `latlong2` (OpenStreetMap tiles, no API key); "Open in
  Google Maps" via url_launcher.

Phases:
- G1 Geofence backend: employee fields `kormi_fence_ids` (M2M kormi.site),
  `kormi_use_global_fences` (default True), `kormi_allow_remote`; one
  resolver used by the portal toggle AND internal check-ins (extend
  `hr.employee._attendance_action_change` in Kormi only when enforcement is
  on; kiosk/manual/device punches untouched). Remote-allowed = anywhere, GPS
  and IP still recorded. Tests on 18/19/19.5.
- G2 Map: `/kormi/api/v1/geo/overview` (fences + check-in/out points, scoped:
  portal via grant, internal via attendance rights) + app map screen (own /
  team), list, Google Maps link, correct (internal form / portal edit).
- G3 Review: needs-review list + fix; internal per suite ACL; portal grant
  flags `can_view_review` / `can_fix_review`.
- G4 KPI dashboard + monthly grid + filters + downloads: internal = suite
  routes directly; portal managers = Kormi wrapper filtered to grant scope
  (summary recomputed from scoped rows); fl_chart bar charts; suite sheet
  wizard options (Excel/PDF, combined/individual, only late/absent/leave).
- G5 Native device manager (list/detail/actions/add/logs) for suite ACL.
- G6 About: per-module "what you get" benefits.

G1 implemented (2026-09-11; tests running — record results below):
- `kormi.site.is_global` (default True, so existing sites stay global).
  hr.employee: `kormi_allow_remote`, `kormi_use_global_fences` (default
  True), `kormi_fence_ids` (M2M kormi.site via kormi_employee_site_rel).
- One rule: `hr.employee._kormi_geofence_check(lat, lon, ip, extra_sites,
  force)` → (allowed, payload) + `_kormi_geofence_message(payload)`
  ("You are 1105 m from Kormi Global HQ (allowed 200 m)…"). Portal
  `_checkin_sites/_resolve_geofence` now delegate to it (grant sites still
  added when the grant requires a geofence).
- Internal enforcement: `controllers/attendance_geofence.py` subclasses
  hr_attendance's controller and overrides `systray_attendance` (route kept
  via `@http.route()`), checking the fence BEFORE Odoo records anything —
  covers the app's internal path and the web check-in button; kiosk,
  manual and device punches untouched. Check-in and check-out both.
- Views: employee form tab "Mobile Attendance" (HR Officers) with the three
  fields + existing kormi_checkin_blocked; site list/form show "Global
  Geofence"; action renamed "Geofences"; the old note claiming suite
  device fences take priority (never implemented) replaced with the real
  rule. Manifest 1.2.0 → 1.3.0 (new stored fields: upgrade required).
- Tests `tests/test_geofence_employee.py` (8): global-only default, own
  fence, own-only without global, remote anywhere, enforcement off,
  location required, internal systray refused outside (message + no record)
  and allowed inside. **61/61 on 18.0, 19.0 and 19.5.**

G2 implemented (2026-09-11):
- `controllers/geo.py` `/kormi/api/v1/geo/overview` (date_from, date_to ≤ 92
  days, team): scope via `workforce.employee_scope` (portal grant / internal
  attendance rights); up to 500 points with in/out coords (`_kormi_coords`),
  IP, Google Maps URL, inside/distance/site against the employee's fences;
  fences of the in-scope employees; `can_edit` (internal write ACL / portal
  grant can_edit_attendance). Fences read with sudo — first run failed with
  "not allowed to access kormi.site" for portal and non-HR officers.
  Tests `test_geo_overview.py` (3). **64/64 on 18.0, 19.0 and 19.5.**
- App `features/workforce/attendance_map_page.dart` (flutter_map 8.3.2 +
  latlong2, OpenStreetMap tiles with visible attribution): fence circles,
  green check-in / red check-out pins, auto-fit; Today / 7 / 30 days; Me /
  Team only with team rights; list → details sheet with "Open in Google
  Maps" (url_launcher) and "Correct this attendance" (AttendanceFormPage)
  when allowed. Entry: HR workspace › Today › "Attendance map" (everyone).
  Device (admin): Me empty state; Team lists E2E Granted's check-ins.
- OSM's public tiles are for light use; a production rollout with many
  users should point `urlTemplate` at a paid/self-hosted tile provider.
- Map screenshot verified: light theme, OSM tiles (Dhaka), red check-out
  pin, attribution, list below.
- Geofence VERIFIED on device (admin, internal path, kormi_p0_19): Enforce
  Geofence on + global site "Kormi Test HQ" (23.8103, 90.4125, 200 m);
  emulator ~2.2 km away → Check in refused, no record; back inside → check
  in OK (record 61) and check out OK. Enforcement switched back off after
  the test; the site stays for map testing. Note: to change Kormi settings
  a user needs Kormi HR Administrator/Officer — admin was added to
  `dotbd_kormi_hr.group_kormi_admin` in the TEST DB for this.
- Refusal text now reaches the user verbatim. New
  `lib/core/exceptions/odoo_user_message.dart` extracts Odoo's
  `data.message` (between `data: {name: …, message:` and `, arguments:`);
  the old `cleanedError` (after the LAST `message:`, cut at the first comma)
  could land in the traceback or truncate. DashboardProvider check-in and
  check-out show it first. Device: snackbar "Error | You are 2223 m from
  Kormi Test HQ (allowed 200 m). Move inside the area…"; server log has the
  same sentence; no record created. Unit tests (3); flutter test 112/112.
- G1 + G2 DONE and verified. Next: G3 review, G4 KPI/grid/filters/
  downloads, G5 device manager, G6 About benefits.

G3 implemented (2026-09-11):
- `controllers/review.py`: `/kormi/api/v1/review/list` (state pending /
  approved / corrected, paged) and `/review/act` (approve | correct). Uses
  the suite's OWN logic: approve → `hr.attendance.action_dotbd_approve()`;
  correct → `write()` of times, which the suite marks "corrected" with an
  employee chatter note. Available only when a suite is installed AND its
  `<suite>.enable_hr_review` switch is on (`review_available`). Internal:
  own Odoo rights (record rules; act needs write). Portal: new grant flags
  `can_view_review` / `can_fix_review` (model + grant form), grant scope,
  sudo (keeps env.uid → the suite stamps the real reviewer), every action
  audited (`kormi.audit.log._record('review.approve|correct')`).
- Catalog entry "Attendance review" (internal with attendance write, or
  portal with a review flag). App `review_page.dart`: state chips, cards
  (reason chip, times, note, reviewer), Approve / Correct (date + time
  pickers → UTC). `/review/act` added to the offline cache's never-cache
  list (its path had none of the write markers). Manifest 1.4.0.
- Tests `test_review.py` (6; skipped without a suite): grant required,
  scoped list, view-only cannot act, approve sets reviewer + audit, correct
  → corrected, out-of-scope refused. **70/70 on 18.0, 19.0 (suite present,
  review tests ran) and 19.5 (review tests skipped).** flutter test 112/112.
- Device VERIFIED (admin, kormi_p0_19): with the suite's review switch OFF
  the "Attendance review" entry is hidden (correct). Test DB: switched
  `dotbd_hr_zkteco_hikvision.enable_hr_review` on and flagged attendance 20
  (Int Staff, auto_closed). Review page listed "Int Staff · Auto-Closed at
  Shift End" with Correct / Approve; Approve → "Nothing to review"; DB:
  state approved, reviewed_by admin, reviewed_on 09:09:21.

G4 implemented (2026-09-11) — internal users first:
- Data = the suite's own endpoints, unchanged: `/attendance/main/dashboard/
  data` (month, year, department/device/work_location/employee) and
  `/filters`. Present with identical routes in all three suites on 18.0 and
  19.0 (checked). Both added to the offline cache's read allow-list.
- Catalog entry `suite_dashboard` ("Attendance dashboard", HR workspace ›
  Insights) only for internal users in a suite's group_attendance_officer /
  manager / admin (the suite itself shows everyone only to those groups).
  Tests `test_suite_dashboard.py` (2, skipped without a suite).
  **72/72 on 18.0, 19.0 and 19.5.**
- App `suite_dashboard_page.dart`: filters (month, year, department,
  device, work location, employee), Today KPI cards (total, present,
  absent, on leave, late, total fine when late penalties are on), roster
  cards when the suite's roster is on, Needs review card → ReviewPage,
  fl_chart bars (today; present per day), month grid with P/A/L/W/H/LT
  colours, tooltips (in/out, late minutes, leave type), legend, Top
  present/absent/late/leave sorting, Download Excel → SuiteReportPage.
- Device VERIFIED (admin with suite admin group, kormi_p0_19): HR
  workspace › INSIGHTS › "Attendance dashboard"; suite filters + data both
  200; Today cards Total 11 / Present 4 / Absent 7 / On leave 0 / Late 0;
  "Today at a glance" and per-day bar charts; month grid with coloured
  A / W (Fri+Sat per suite settings) / P cells, legend, Top present /
  absent / late / leave. No Device filter because the test DB has no
  biometric devices (hidden, correct). Section is titled "Review" when the
  suite's roster is off and only the Needs review card remains.
- Pending: portal managers' dashboard (scoped wrapper), G5 device manager,
  G6 About benefits.

- Device-driving note: the hardware BACK key first dismisses a visible
  snackbar and otherwise may leave the app; tap the page's own "Back"
  button (`tapx:Back`). drive.py has `swipe:up|down` and a hardened login
  (focus, clear 40 chars, then type).

G5 implemented (2026-09-11) — native device manager, internal users:
- `features/workforce/device_manager_page.dart`, opened by the catalog's
  `devices` entry (HR workspace › Attendance & devices › "Attendance
  devices"). The entry already exists only when a suite is installed and
  the user can read `biometric.device.details` (suite groups only) — RPC
  check: admin (suite admin) sees devices/device_logs/zk_logs/
  hikvision_logs; int.att (no suite group) sees none and a direct read is
  refused by the suite ACL. Nothing in the suites was changed.
- Reads with the user's own rights via call_kw: `fields_get` first, then
  `search_read` of only the fields that exist (the three suites differ;
  `vendor` exists only in the combined suite).
- List cards: name, IP, status (green online / red offline / grey unknown),
  users, records, vendor (or transport). Details sheet: address, vendor,
  connection, status, direct/ADMS link, counts, firmware, serial, last
  download/online; buttons call the suite's own actions (test connection,
  refresh info, download attendance in background, sync time =
  `action_set_timezone`, sync users, start/stop live capture, restart) —
  only when the catalog says `can_edit`. Restart and Sync users ask first.
  "Open full Odoo form" falls back to the Odoo action.
- Add device (`can_create`): name, IP, port; ZKTeco/Hikvision choice when
  `vendor` exists. An empty port is not sent, so the suite's own default
  applies (4370 ZKTeco / 80 Hikvision; the combined suite picks it from the
  vendor in `create()`).
- Device-action timeout: `callWithSession` had a fixed 25 s timeout, but the
  suite's ZKTeco test takes ~70 s on an unreachable IP (two 30 s tries;
  server log "Connection failed … timed out", HTTP 200 after 70.1 s). The
  app gave up first, lost the real message and would flag the network as
  down. `callWithSession` / `callKwWithCompany` now take an optional
  `timeout` (default unchanged 25 s); device actions pass 2 minutes. No
  retry happens on timeout (only on auth errors), so a restart is never
  sent twice by the app.
- Device VERIFIED (admin, kormi_p0_19): empty state; added "Kormi Test
  Device" 192.0.2.10 (TEST-NET, unroutable — no real hardware touched) from
  the app; card and sheet render; Test connection ran on the server and set
  the device Offline. Test DB now contains that one test device.
- Suite behaviour found (NOT changed — suites are off-limits): the ZKTeco
  `device_connect()` catches the error, logs "Connection failed for device
  … timed out" and returns False, so `action_test_connection` returns None
  on failure — no exception, no notification (the suite's own web button
  shows nothing either). The app first showed its canned "Connection
  tested". Now, when an action returns no notification, the page re-reads
  the device and reports its real state ("… did not answer — it is
  offline." / "… is online" / "status unknown").
- VERIFIED after both fixes (screen watcher, 2 s dumps): "working…" stays
  up, the app waits the suite's full ~75 s (no 25 s give-up, no red
  offline banner), then shows "Kormi Test Device did not answer — it is
  offline." flutter analyze: 0 errors in lib; flutter test 112/112.
- Logs: the catalog's `device_logs` / `zk_logs` / `hikvision_logs` entries
  still open the generic records list (unchanged).

G6 implemented (2026-09-11) — About benefits:
- `KormiModuleInfo` gained `benefits`; each suite card lists what Kormi
  unlocks when it is installed (attendance dashboard + month grid, review,
  Excel reports, the vendor's device manager), headed "Unlocked in this
  app" when installed or "Install it to unlock in this app" otherwise.
- Device VERIFIED (kormi_p0_19, admin): More › About Kormi HR › each suite
  card shows the status pill, description, the heading and four benefit
  lines with green checks, then the module id and "View on Odoo Apps".
- Bug found on that screen and fixed at the root: `app_theme.dart` rebuilt
  `labelLarge` with `copyWith(labelLarge: const TextStyle(...))`, which
  dropped the `ink` colour applied just before; the benefits heading
  (plain Text in labelLarge) rendered as an empty gap. labelLarge now
  carries `color: ink` (buttons keep their own foreground colours). The
  heading itself now uses titleSmall + onSurface. The same colourless style
  was also used for values on `manager_attendance_page.dart:623`.

Still open after G5/G6:
- G4b portal managers' attendance dashboard (Kormi wrapper scoped to the
  grant; the suite's own route only serves suite officers).
- Suite report wizard options in the app (Excel/PDF, combined/individual,
  only late/absent/leave) — today only the existing Excel download.
- Device logs still use the generic records list, not a native page.
- Suite issue to report to the owner (not fixed — suites are off-limits):
  ZKTeco `action_test_connection` returns nothing on failure, so the
  suite's own web button is silent when a device is unreachable.
