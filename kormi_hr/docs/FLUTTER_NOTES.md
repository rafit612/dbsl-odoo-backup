# Kormi HR — Flutter Merge Notes

**Date:** 2026-09-10
**Status:** A real Flutter SDK is now installed and working on this machine. Phase 3's mechanical
scaffolding is fully verified against a real compiler — `flutter pub get`, `flutter analyze`, and
`flutter test` all run clean, with results directly diffed against the untouched original app.
One real regression was found (not by inspection — by the analyzer) and fixed. The remaining,
larger piece — porting `mobo_attendance`'s screens in — is next, now that there's a safety net to
do it against.

## Environment: no SDK initially, then built one from real sources

This machine started with **no Flutter/Dart SDK and no pub cache** (confirmed: `which flutter
dart` → nothing; no cache found anywhere on disk). Outbound network access to `pub.dev` and
`storage.googleapis.com` turned out to be available, which changed what was possible mid-phase:

1. Used it first to resolve the `hugeicons` question with real package sources instead of
   inspection (below) — before deciding whether a full SDK was worth fetching.
2. Then fetched the official Flutter 3.47.3 stable Linux SDK directly from Google's release
   bucket (`storage.googleapis.com/flutter_infra_release/releases/stable/linux/...`, verified by
   byte-exact size match against the manifest's declared `content-length`, 1,575,640,068 bytes)
   and installed it at `/home/odoo-dbsl/flutter-sdk/flutter`.

**Two downloads corrupted from overlapping/interrupted background processes before a clean one
succeeded** — a version of the same background-process-interruption issue seen in Phase 0–2 with
Postgres and the Odoo server. Lesson applied here too: never launch a second background download
without first confirming the first one actually finished or was killed; verify file size against
the server's declared `content-length` before trusting an archive is complete, rather than trusting
a tool's own "completed" status line.

```bash
telemetry off:  flutter --disable-analytics && flutter config --no-analytics
verify install: flutter --version
  → Flutter 3.47.3 • channel stable • Dart 3.13.3
```

## What was done (mechanical, verified by inspection)

1. **Seeded `kormi_hr/app` from `mobo_employee-main`** — the base per ARCHITECTURE.md §7.2 (its
   `core/ features/ shared/` layering is the one meant to survive the merge). Stripped `.git`,
   `.dart_tool`, `build`, `.metadata`, `.codex`, and the stale `pubspec.lock` (regenerates on
   first `pub get`).
2. **Renamed the package**, `mobo_employees` → `kormi_hr`: `pubspec.yaml` `name:` and `description:`,
   plus all 94 `package:mobo_employees/...` imports across `lib/` rewritten to
   `package:kormi_hr/...` by a single `sed` pass. Verified zero occurrences of the old name remain
   in any `.dart` file.
3. **Dependency versions bumped to the higher of the two source apps' pins**, per
   ARCHITECTURE.md §7.3: `carousel_slider` `^5.0.0` → `^5.1.1`, `dots_indicator` `^3.0.0` → `^4.0.1`.
   `google_fonts` (`^8.0.1`), `flutter_svg` (`^2.2.3`) and `hugeicons` (`^1.1.1`) were already at
   the higher pin on the `mobo_employee` side, so no change needed there.
4. **`bloc_test` — nothing to move.** It doesn't appear in `mobo_employee`'s pubspec at all; the
   "ships in the release binary" defect was specific to `mobo_attendance`'s pubspec and will need
   fixing when that codebase's dependencies get merged in (not yet done — see below).
5. **`THIRD_PARTY_LICENSES.md`** — both source files turned out to be the *identical, unfilled
   placeholder template* (literally the string `package_name`, never replaced with real
   dependencies on either side). There was nothing to actually merge. Left a dated note in the
   file itself so this doesn't get mistaken for "already handled" — a real license list needs
   `flutter pub deps` or an equivalent scanner, once a Flutter SDK exists to run it.

## The `hugeicons` migration — fully verified, not just inspected

The original plan (ARCHITECTURE §7.3, TODO Phase 3) treated `hugeicons` 0.0.11 → 1.x as the
single largest, riskiest mechanical task in the merge — a full icon-API rename across
`mobo_attendance`'s ~65k lines, to be done "first, mechanically, as its own commit."

An initial pass (source-inspection only, before network access was confirmed) compared call sites
between the two apps and found the syntax looked identical, but couldn't rule out that some of
`mobo_attendance`'s 96 icon constants had been renamed or removed in 1.1.1 — 66 of them never
appear in `mobo_employee`'s (already-1.1.1) code, so there was no positive evidence either way.

**That gap is now closed with the real package sources, not a heuristic.** Fetched both archives
directly from pub.dev's API (`GET /api/packages/hugeicons/versions/<ver>` → `archive_url`,
`hugeicons-0.0.11.tar.gz` and `hugeicons-1.1.1.tar.gz`) and diffed against the actual code:

```
$ curl -s "https://pub.dev/api/packages/hugeicons/versions/0.0.11" | jq -r .archive_url
https://pub.dev/api/archives/hugeicons-0.0.11.tar.gz
$ curl -s "https://pub.dev/api/packages/hugeicons/versions/1.1.1" | jq -r .archive_url
https://pub.dev/api/archives/hugeicons-1.1.1.tar.gz
```

**What actually changed between versions** (this is a real, substantial internal rewrite):

```dart
// 0.0.11 — icon-font based
class HugeIcon extends StatelessWidget {
  final IconData icon;
  final Color color;      // required
  final double size;
  const HugeIcon({super.key, required this.icon, required this.color, this.size = 24.0});
  // renders via Icon(icon, color: color, size: size)
}
static const IconData strokeRoundedAlertCircle = ...;

// 1.1.1 — SVG vector-path based
class HugeIcon extends StatefulWidget {          // now stateful, caches the built SVG
  final List<List<dynamic>> icon;                // completely different representation
  final Color? color;     // now optional
  final double? size;
  final double? strokeWidth;                     // new
  const HugeIcon({super.key, required this.icon, this.color, this.size = 24.0, this.strokeWidth});
}
static const List<List<dynamic>> strokeRoundedAlertCircle = HugeIconsStrokeRounded.strokeRoundedAlertCircle;
```

The package moved from font-glyph icons (`IconData`) to actual SVG vector paths — a real,
non-trivial internal redesign, not a cosmetic version bump.

**Why none of that breaks existing call sites anyway:** every call in both apps is written as
`HugeIcon(icon: HugeIcons.someConstant, color: ..., size: ...)` — the icon's type is never spelled
out at the call site, only inferred from whatever `HugeIcons.someConstant` happens to resolve to
in the version actually linked. `color` went from required to optional (nullable) and `size`
likewise — both are strictly more permissive for a caller that always passes both, which every
call site in both apps does. The constructor is still `const` in 1.1.1, so every `const
HugeIcon(...)` call in `mobo_attendance`'s code remains a valid const expression. So a version
bump alone is source-compatible **as long as every constant name the calling code references still
exists** — which is precisely the one open question source inspection couldn't answer.

**That question is now answered, completely:**

```bash
$ grep -oE "static const [A-Za-z0-9<>, ?]+ [a-zA-Z0-9_]+ =" v111/lib/hugeicons.dart \
    | grep -oE "[a-zA-Z0-9_]+ =$" | sed 's/ =$//' | sort -u > v111_all_constants.txt
$ wc -l v111_all_constants.txt
4547 v111_all_constants.txt
$ comm -23 <(sort -u mobo_attendance_icons_used.txt) v111_all_constants.txt
(zero lines)
```

**All 96 of the 96 `HugeIcons.*` constants used anywhere in `mobo_attendance` exist, verbatim,
under the same names, in the real hugeicons 1.1.1 source.** Zero missing, zero renamed as far as
this codebase is concerned.

**Conclusion: the `hugeicons` migration for this specific codebase is a pure `pubspec.yaml`
version bump (`^0.0.11` → `^1.1.1`) — no call-site source changes are needed anywhere in
`mobo_attendance`.** This reverses the original risk assessment; it is no longer the largest
mechanical task in the merge, it is a one-line change. `flutter pub get` is still the thing that
would catch anything this diff-based check couldn't (a build-time codegen step, an
`analysis_options.yaml` lint that now fires, etc.), so it's not "skip verification entirely" —
just "the specific, previously-flagged icon-rename risk is retired."

`docs/hugeicons_verification_list.txt` is now historical — kept for the record of what was
checked, not because anything on it is still open.

## Full verification against a real Flutter SDK

With the SDK installed, every mechanical change from this phase was verified directly, and
compared against the untouched original `mobo_employee-main` as a control:

| Check | `kormi_hr/app` (modified) | `mobo_employee-main` (untouched control) |
|---|---|---|
| `flutter pub get` | 188 dependencies resolved, **0 conflicts** | (baseline — same lockfile shape) |
| `flutter analyze` | **508 issues, 0 errors** | **508 issues, 0 errors** — identical |
| `flutter test` | **81 passed, 1 failed** | **81 passed, 1 failed** — identical |

The one failing test in both is Flutter's own stock `widget_test.dart` "Counter increments smoke
test" template, left over from `flutter create` and never updated to match the real app — present,
unmodified, and already failing in the original `mobo_employee-main` before this project touched
it. Not a regression; not fixed here, since it's pre-existing and out of scope for a merge.

**One real regression was found by the analyzer, not by inspection**, and is exactly the kind of
thing this whole exercise was worried about missing: bumping `dots_indicator` `^3.0.0` → `^4.0.1`
(per ARCHITECTURE §7.3) changed `DotsIndicator.position` from `int` to `double` between those
major versions. `get_started_carousal.dart:294` passed the screen's `int currentIndex` directly,
which compiled fine against 3.x and became a type error against 4.x. Fixed with `.toDouble()` at
the call site — a one-line, narrowly-scoped fix, not a behaviour change.

Also fixed in this pass: the earlier import rename covered `lib/` but missed `test/` — 14 test
files still imported `package:mobo_employees/...`. Caught immediately by `flutter analyze`
(`uri_does_not_exist` and a cascade of "undefined" errors from types that couldn't resolve without
the import), fixed with the same rename sed pattern applied to `test/`.

**This is now a fully verified merge base, not "looks right by inspection":** the app compiles,
analyzes identically to its unmodified source, and its pre-existing test suite passes at the same
rate. The `mobo_attendance` feature port is the next real piece of work, and it now has a working
`flutter analyze`/`flutter test` loop to run against as it proceeds — the caution about not doing
that port "blind" no longer applies; the blocker it was raised against is resolved.

## State of `kormi_hr/app` right now

- Builds on top of `mobo_employee-main` only — no `mobo_attendance` code has been copied in yet.
- Package identity (`kormi_hr`), pubspec dependency versions, bundle/application IDs
  (`com.dotbdsolutions.kormihr` on Android/iOS/Linux), app display label ("Kormi HR" on
  Android/iOS), and the licenses-file placeholder note are all in place.
- `flutter pub get`, `flutter analyze`, and `flutter test` all run clean and match the untouched
  original exactly — see the verification table above. This is a solid, compiler-checked base to
  port `mobo_attendance` onto next.
- Flutter SDK 3.47.3 (stable) lives at `/home/odoo-dbsl/flutter-sdk/flutter` on this machine —
  not part of the repo, needs setting up again in any other environment this work continues in
  (`export PATH="$HOME/flutter-sdk/flutter/bin:$PATH"`, or a proper `flutter` install).
- Not yet done: macOS/Windows bundle identifiers beyond the binary/product name (no
  `PRODUCT_BUNDLE_IDENTIFIER`-equivalent found needing a change on those two platforms in this
  template), and `app/README.md` still reads "Mobo Employee" (held for Phase 8, see TODO.md).

## The feature port — scope correction, then real progress

### The gap analysis that changed the plan

Before copying anything, checked what `kormi_hr` (built from `mobo_employee`) already has against
what `mobo_attendance` offers, feature by feature, by direct file inspection — not by re-reading
the original comparison table. Most of `mobo_attendance`'s ~150 files turned out to already exist
in `kormi_hr` in a different, often more capable form: login/TOTP, dashboard, attendance (self +
manager view/filter), leave + manager approvals (richer — has calendar/allocation views
`mobo_attendance` lacks entirely), profile, rating, splash/onboarding. Porting those verbatim would
have produced duplicate, competing screens fighting over the same navigation slots.

**The real gap was five specific things**, confirmed by checking each claim directly (e.g. "does
`manager_employees_page` navigate anywhere on tap?" → grepped for `onTap`/`Navigator`, found
nothing):

| Gap | Lines (source) | Status |
|---|---|---|
| i18n / ML Kit translation | 598 | ✅ done |
| Report / attendance analytics | 2,378 | ✅ done |
| Admin: Create/edit Attendance | 5,072 | ✅ done |
| Admin: Create Employee | 6,318 | not started |
| Employee detail/edit form (SmartTabs) | 14,891 | not started |

Each ported feature was verified with the full `flutter analyze` + `flutter test` suite after
landing, diffed against the running issue count from the step before — not just "does this one
file analyze clean in isolation."

### A second, distinct `hugeicons` pitfall — found by the analyzer, not by the earlier research

The earlier `hugeicons` verification (downloading both package archives and diffing the `HugeIcons`
class) proved every icon **constant name** `mobo_attendance` uses still exists in 1.1.1. It did
**not** rule out a different failure mode: call sites that feed a `HugeIcons.*` constant into
**Flutter's own `Icon` widget** instead of the package's dedicated `HugeIcon` widget —

```dart
// Compiled fine on hugeicons 0.0.11, where HugeIcons.* constants are IconData:
Icon(HugeIcons.strokeRoundedArrowLeft01, color: ..., size: 28)

// Breaks on 1.1.1, where the same constant is List<List<dynamic>> (an SVG path):
// "The argument type 'List<List<dynamic>>' can't be assigned to the parameter type 'IconData?'"
```

Found and fixed **~20 occurrences** across the ported Report and Attendance Create/Form screens,
in three distinct shapes:
1. Direct `Icon(HugeIcons.x, ...)` calls — fixed by switching to `HugeIcon(icon: HugeIcons.x, ...)`.
2. A local helper (`_viewIcon` in the Report page) typed its parameter `IconData` and mixed a real
   `Icons.bar_chart` with a `HugeIcons.*` constant through it — fixed by changing the helper to
   take a `Widget Function(Color)` builder instead of committing to one icon-data type, since the
   two are genuinely not interchangeable at the type level.
3. Custom widgets' own fields (`AttendanceCreateInfo.prefixIcon`, `AttendancePersonalInfo.prefixIcon`)
   declared `final IconData? prefixIcon` and rendered it via `Icon(prefixIcon, ...)` internally —
   fixed by re-typing the field to `List<List<dynamic>>?` and switching the internal render to
   `HugeIcon`.

This is not a contradiction of the earlier "pure version bump, zero call-site rewrites" finding —
that finding was specifically about constant *names* surviving the version bump, which they do.
It's a second, narrower category (constant *consumers*, not constant *existence*) that only a real
compiler catches, and it's exactly why "verified against real package sources" and "verified
against a real compiler" are two different, both-necessary checks — one doesn't substitute the
other.

### Collisions resolved during this pass

`data_loss_warning_dialog.dart` and `snackbar.dart`/`CustomSnackbar` — both diffed directly.
kormi_hr's own versions turned out to be call-compatible drop-in replacements (same public method
signatures, same return types) and cleaner implementations (non-deprecated APIs, no global-key
coupling). Every ported screen imports kormi_hr's version; `mobo_attendance`'s duplicates were
never copied in.

### Where the ported screens are wired in, and what's deliberately left open

- **Report** — an icon button in the manager shell's shared AppBar (not a 5th bottom-nav tab).
- **Create Attendance** — a FAB on the manager attendance page.
- **Attendance detail/edit (`AttendanceFormPage`/`AttendanceFormUpdate`)** — ported and
  analyzer-clean, but **not wired to a tap target yet**. The manager attendance page shows grouped
  summaries (by employee, by date range), not a flat list of individual records, so there is no
  natural "row" to tap into a detail view without first deciding how that list should be
  restructured — a UX/IA decision, not a mechanical one, left open rather than decided unilaterally
  mid-port.

## All five gaps complete (2026-09-10)

| Gap | Source lines | Status |
|---|---|---|
| i18n / ML Kit translation | 598 | ✅ |
| Report / attendance analytics | 2,378 | ✅ |
| Admin: Create/edit Attendance | 5,072 | ✅ |
| Admin: Create Employee | 6,318 | ✅ |
| Employee detail/edit form (SmartTabs) | 14,891 | ✅ |
| **Total** | **~29,257** | |

Final state, whole project: `flutter analyze` — 834 issues, **0 errors**. `flutter test` — 81
passed, 1 failed (Flutter's own stock template smoke test, present and already failing before this
project touched the codebase — not a regression, tracked, not fixed, out of scope for a merge).

### The pattern that made this tractable at this size

Every port went through the same four-step loop, and by the third feature it had become entirely
mechanical:
1. Copy the source file(s), applying a fixed set of import substitutions (translate widget →
   `TranslateText`, `AppStyle.primaryColor` → `primaryColor`, `CompanySessionManager` →
   `OdooSessionManager`, the two resolved widget collisions → kormi_hr's versions).
2. `flutter analyze` on just the new files.
3. Fix whatever it finds — almost always one of a small, closed set of things: a missed import
   path (`services/` vs `service/` naming), a `HugeIcon`/`Icon` type mismatch in one of its three
   shapes (direct call, generic helper, custom widget field), or a dependency on something that
   doesn't exist in kormi_hr (`MotionProvider`, `CommonAppBar`, a not-yet-ported sibling screen) —
   each of which got a documented, deliberate simplification, never a silent workaround.
4. `flutter analyze` + `flutter test` on the **whole project**, diffed against the issue count from
   before this feature, to catch anything the isolated check couldn't (cross-feature wiring,
   accidentally-broken imports elsewhere).

### Every mobo_attendance-specific navigation dependency, and what replaced it

Two screens (`AttendanceFormPage`, `EmployeeFormPage`) shared an identical pattern: a custom
`_handleBackNavigation` that read `MotionProvider.reduceMotion` and force-navigated to
`CommonAppBar` (mobo_attendance's own bottom-nav shell) with a motion-aware fade transition. Since
kormi_hr has neither `MotionProvider` nor `CommonAppBar`, and the pattern always co-occurred with
`WillPopScope.onWillPop` also returning `true` (which would double-pop once the method did an
explicit `Navigator.pop` instead), both were rewritten to a plain `Navigator.pop(context, true)`
with `onWillPop` returning `false`. Same fix, same reasoning, applied twice — worth noting as a
category in case a third screen with the same shape turns up in a future port.

### Wiring summary

- **Report** — icon button in the manager shell's shared AppBar.
- **Create Attendance** — FAB on the manager attendance page.
- **Attendance detail/edit** — ported, analyzer-clean, **intentionally not wired to a tap
  target** — the attendance list shows grouped summaries, not flat rows, so "which row opens
  what" stayed an open UX call rather than being decided unilaterally.
- **Create Employee** — FAB on the manager employees page, refreshes the list on return.
- **Employee detail/edit** — employee list cards now navigate here; refreshes on return too. This
  closed the loop that Create Employee's port had left open (it originally noted "pop back with a
  success signal instead of navigating to EmployeeFormPage, since that didn't exist yet") — it
  exists now, and the existing pop-back-and-refresh flow already delivers the same practical
  outcome (see the new employee in the list, tap to open it) without needing to change that page.

### Remaining, explicitly out of scope for this pass

- `app/README.md` still reads "Mobo Employee" — content rewrite, held for Phase 8 (branding).
- `THIRD_PARTY_LICENSES.md` placeholder never had real content on either source side — needs
  `flutter pub deps` once this becomes a release concern, tracked in Phase 8.
- The two remaining un-diffed widget collisions (`mobo_checkbox.dart`, `company_selector_widget.dart`)
  were never needed by anything ported in this pass, so they stay open, not resolved by omission.
- No physical device or emulator run yet — everything here is `flutter analyze` +
  `flutter test` verified (static analysis and the existing unit/widget test suite), not a
  human-eyes-on-screen check. Android SDK, `adb`, and an existing AVD are present on this machine;
  a real run is the natural next verification step before considering this release-ready.

## First real device run (2026-09-10)

Set up an actual Android emulator to verify the app beyond static analysis — Android Studio, its
SDK, and `adb` were already installed on this machine, just not configured for Flutter.

### Getting the emulator running

- `flutter doctor` found the Android toolchain immediately once pointed at the existing SDK
  (`flutter config --android-sdk`).
- The one existing AVD (`HelloShastho_Note10`) referenced a system image
  (`android-31/google_apis/x86_64`) that isn't actually installed — only `android-36/google_apis`
  is present. Rather than download another system image, created a fresh AVD (`kormi_test`)
  against the one already there. `avdmanager`/`emulator` need `JAVA_HOME` set; Android Studio
  ships its own JBR at `/opt/android-studio/jbr`, which works without installing a separate JDK.
- Booted headless first (`-no-window`) to confirm it worked at all, then — once asked to make it
  visible — killed it and relaunched without that flag. This machine has a live Wayland/X session
  (`echo $DISPLAY` → `:0`, an active `loginctl` session), so a real emulator window opens on the
  user's own screen; `-gpu host` for hardware-accelerated rendering.
- `adb shell getprop sys.boot_completed` is the reliable "is it actually ready" check — `adb
  devices` reporting the device as `device` (not `offline`) only means the ADB bridge is up, not
  that Android itself has finished booting.

### A real build failure, unrelated to anything ported

First `flutter build apk --debug` failed after ~6 minutes:

```
Error: Your project's Gradle version (8.12.0) is lower than Flutter's minimum
supported version of 8.14.0. Please upgrade your Gradle version.
```

`android/gradle/wrapper/gradle-wrapper.properties` pinned Gradle 8.12 — a pre-existing value from
`mobo_employee`'s original project template, generated before Flutter 3.47.3 raised its minimum.
Not something the merge introduced; it would have hit anyone building this template fresh against
a current Flutter SDK. Fixed by bumping the wrapper to `gradle-8.14-all.zip`. (The build's own
final hint, about AGP 9+ DSL changes, was a secondary suggestion attached to the failure — the
actual blocking error was the Gradle-version floor, not an AGP/DSL incompatibility.)
