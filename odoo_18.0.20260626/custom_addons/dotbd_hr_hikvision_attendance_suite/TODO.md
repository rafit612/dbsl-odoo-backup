# TODO

Tracks [PLAN.md](PLAN.md). Tick items only after they are verified against the
live device at `192.168.10.89` — not after the code merely compiles.

---

## Phase 0 — Rename (DONE 2026-07-27)

- [x] Fork `dotbd_hr_zk_attendance_suite` → `dotbd_hr_hikvision_attendance_suite`
- [x] Rename models, classes, fields, XML IDs, view IDs, ACLs, salary rule code
- [x] Rebrand labels/tags ZKTeco → Hikvision, ZKBio → HikCentral, ZKTime.net → iVMS-4200
- [x] Version reset to `19.0.1.0.0`; delete inherited `migrations/`
- [x] Shorten `report_review_history` → `review_history` (63-char table limit)
- [x] Clean install + upgrade on scratch DB, zero warnings
- [x] Delete old MD files; write README / PLAN / TODO / CLAUDE / ISAPI reference

## Phase 0b — Device recon (DONE 2026-07-27)

- [x] Port scan: 80, 443, 8000, 554 open
- [x] Digest auth confirmed with `admin` / `tiger2026`
- [x] `System/deviceInfo`, `System/capabilities`, `System/time`
- [x] `AccessControl/capabilities`, `UserInfo/capabilities`, `AcsEvent/capabilities`
- [x] `AcsEvent` search (28 events, paging confirmed)
- [x] `UserInfo/Search` (1 user: `rafit`, 1 face + 1 FP)
- [x] `Event/notification/httpHosts` + capabilities — push is available
- [x] Confirm ISUP is **not** reachable via ISAPI → use HTTP Host Notification
- [x] **Live punch test** (2026-07-28) — captured real `major=5` authentications
      and recorded them in `docs/ISAPI_REFERENCE.md`. Three findings:
      one punch emits **three** records (door-open / auth / door-close);
      `currentVerifyMode` is the configured policy, not the method used;
      `attendanceStatus` is **absent** on this firmware.
- [ ] Punch with a **card** and a **PIN** specifically, to see whether either
      produces a distinct `minor` or populates `cardNo`. Face and fingerprint
      are covered; card/PIN are not yet distinguishable in the captures.

---

## Phase 1 — ISAPI client foundation (DONE 2026-07-28)

- [x] `models/hikvision_isapi.py` — Digest client, session reuse, timeout, retry
- [x] Treat HTTP 200 + `statusCode`/`errorMsg` body as failure; map to Odoo errors
- [x] `HikvisionNotSupported` for absent features; retry only on Device Busy;
      never retry a 401 (account lockout risk)
- [x] XML and JSON response parsing behind one interface
- [x] `search_paged()` — `searchID` / `searchResultPosition` / `responseStatusStrg`
      loop, honouring the 30-row cap, with a MORE-but-empty guard
- [x] Timezone helpers: POSIX sign inversion (`CST-8` = UTC+8), offset-aware
      parse → UTC-naive for Odoo, offset-qualified search bounds
- [x] Capability cache per device + `supports()` helper
- [x] `iter_attendance_events()` / `is_attendance_event()` — filter the
      door-open/close companions out of the punch stream
- [x] `parse_acs_event()` / `parse_user()` normalisers
- [x] 46 unit tests on live-captured fixtures, no hardware needed
- [x] Verified end-to-end against `192.168.10.89`

## Phase 2 — Device model rework (core DONE 2026-07-28)

- [x] Add `device_username`, `device_password` (now the ISAPI login), `use_https`;
      default `port_number` = **80**
- [x] `pyzk_status` → `isapi_status` (+ `_last_attempt`, `_last_success`,
      `_last_error`), views updated
- [x] `connection_mode` relabelled to ISAPI / Push / Hybrid — **stored keys stay
      `direct`/`adms`/`hybrid`** so the whole downstream codebase keeps working
- [x] `_get_isapi()` transport helper + `_record_isapi_result()` bookkeeping
      (savepointed, so a status write can never roll back real work)
- [x] `action_test_connection()` on ISAPI — stores model, firmware, serial, MAC,
      auto-captures `device_serial` for push matching
- [x] **Dynamic timezone detection**: `device_tz_raw`, `device_tz_offset`,
      `device_time_drift`, `device_tz_checked`, read on every connection test.
      Nothing hardcoded; user can still override via Custom Timezone
- [x] `device_tz_warning` — surfaces the offset mismatch that would otherwise
      shift every punch silently
- [x] `_posix_tz_string()` — sign-inverted TZ for `set_device_time`
- [x] Capability detection (`cap_face/fingerprint/card/user_info/events/
      door_control`) + `cap_checked`
- [x] `_resolve_attendance_mode()` — Traditional falls back to Auto when the
      device does not stamp a direction; `device_supplies_direction` learned
      from real punches; `direction_source` explains it in plain words
- [x] `action_set_timezone()` and `action_unlock_door()` on ISAPI
- [x] Read-only ISUP explanation on the device form
- [x] Visible help text under fields (not just hover tooltips)
- [x] `requirements.txt`: added `requests`; `pyzk2` retained until the remaining
      legacy call sites go
- [x] 66 tests passing; verified live against `192.168.10.89`
- [ ] Remaining legacy `zk = ZK(...)` call sites: live capture, LCD/audio,
      user sync, template transfer. These belong to Phases 4–5 and 7 —
      the module still installs and the ISAPI paths do not touch them.

## Phase 3 — Attendance backfill (DONE 2026-07-28)

- [x] `AcsEvent` paged fetch via `iter_attendance_events()`
- [x] **Three de-duplication layers**, all needed:
      1. high-water `serialNo` — skips events imported on an earlier run
      2. `(employee, second)` within the batch — collapses the two auth records
         the device emits for one punch (observed: serials 36 and 37)
      3. `duplicate_threshold` window against stored rows — catches near-repeats
         (serial 35 at 00:00:16 vs 36 at 00:00:20)
- [x] `event_serial_no` on `hikvision.machine.attendance`;
      `last_event_serial` high-water on the device (reset to 0 to re-import)
- [x] Timezone conversion from the offset carried by each event
- [x] `_resolve_attendance_mode()` honoured — Traditional falls back to Auto,
      `_note_direction_support()` learns from real data
- [x] `_isapi_punch_type()` maps `attendanceStatus` when the device sends one
- [x] Verification method taken from `FaceRect` presence, **not**
      `currentVerifyMode` (which is the configured policy, identical on every
      punch)
- [x] Feeds the existing `_process_*_attendance` helpers, so roster, anomaly
      detection and payroll are unchanged
- [x] Push-only devices skipped by `action_download_attendance()`
- [x] Per-device log rows with found/new/duplicate/unmapped counts and the
      unmapped device user IDs
- [x] One bad punch cannot abandon the batch (savepoint per punch)
- [x] 85 tests passing; verified live — 5 device events → 3 stored punches →
      2 `hr.attendance` rows, idempotent across repeated downloads
- [x] Pagination confirmed end to end with a 43-event burst (>30 = multi-page):
      43 fetched → 31 stored → 12 suppressed → 16 `hr.attendance` pairs,
      idempotent across three consecutive downloads
- [x] Verify method mapping confirmed over 28 real punches: `minor=104` always
      carries `FaceRect` (face), `minor=38` never does (fingerprint).
      `cardType: 1` appears on every punch and is **not** a method indicator.
- [ ] Optional: fetch the event JPEG when `picEnable` is set
- [ ] **Card and PIN still uncharacterised** — the test user has
      `numOfCard: 0` and no `password`, so those cannot be punched. Enrol a
      card and a PIN on the device, punch once with each, then record the
      `minor` / `cardNo` behaviour in `docs/ISAPI_REFERENCE.md`.

## Phase 4 — Push listener (DONE 2026-07-28)

- [x] `controllers/hikvision_event_controller.py`, `auth='none'`, `csrf=False`
- [x] Routes `/hikvision/event` and `/hikvision/event/<db>`
- [x] Payload parse: JSON body, XML body, **and** multipart with a JPEG part —
      located by content, not by field name or Content-Type header
- [x] `_log_first_payload()` — first raw payload per device kept in
      `biometric.device.log` for diagnosis
- [x] Device matched by MAC first (stable, present on every alert), then
      device_serial/serial_number, then reported/socket IP — **never** by the
      per-event `serialNo`, which counts events, not devices
- [x] `push_event_count` / `push_last_event` / `adms_status` telemetry
- [x] `action_configure_push()` → `PUT httpHosts/1`; `action_check_push_config()`
      reads it back
- [x] `action_configure_push()` now opens a **review wizard**
      (`hikvision.push.config.wizard`) instead of writing immediately. It shows
      every value the device will be given, all editable, plus the exact ISAPI
      payload, ready-to-run `curl` one-liners for Linux/macOS and the Windows
      Command Prompt, the settings block for the bundled scripts, and the
      click-path for typing it on the device's own web page. This is the only
      workable route on Odoo.sh, where Odoo can never dial into a NAT'd device
      — the button used to be able to do nothing but fail there.
- [x] **The three `tools/` scripts now ask instead of being edited (2026-08-08).**
      Nothing is hardcoded any more: run one and it prompts for device IP,
      port, whether the device page is https, username (default admin) and
      password (hidden on Linux/macOS and in Python; Command Prompt cannot
      hide it, and says so). For Odoo it asks for the **whole Listening
      Endpoint URL** in one go and splits out protocol / host / port / path
      itself — five separate questions were five chances to get one subtly
      wrong. The ipaddress-vs-hostname choice is derived, never asked, because
      nobody answers that correctly from a prompt.
      Every answer can still be pre-supplied as an environment variable for
      unattended runs, so the old fill-it-in-once workflow survives.
      The `.sh` and `.py` were verified interactively against a live HTTPS
      device; the endpoint parser was exercised across six URL shapes
      including the four that must be refused. `.bat` is structurally checked
      (labels, jumps, variables) but still unrun on real Windows.
- [x] **HTTPS device support (2026-08-08, verified on live hardware).** The
      terminals ship a self-signed certificate named `tmp_comm.cert`, which can
      never match an IP or hostname, so every HTTPS call needs verification
      off. The `tools/` scripts only ever spoke `http://` — new `DEVICE_HTTPS`
      setting, plus `-k` and a diagnostic for the exact cert error. The
      wizard's generated commands now carry `-k` for an HTTPS device, and
      `-sS` everywhere so the XML is not buried under curl's progress meter.
      All three read-only commands the wizard emits were run verbatim against
      a live HTTPS unit and return correct bodies.
- [x] **`parse_device_timezone` was not imported** on 15/16/17/19 — the
      `device_tz_readable` compute raised `NameError` and the device form
      would not open. The suite passed anyway because no test read the field.
      Now covered by `test_every_computed_field_can_be_read`, which reads every
      computed field the way opening the form does; verified it reproduces the
      exact NameError when the import is removed again.
- [x] That new test immediately found a second one: `_compute_push_log_count`
      used Odoo 17+'s keyword `_read_group(groupby=, aggregates=)` on **15 and
      16**, where that signature does not exist — same symptom, form would not
      open. Rewritten to the `read_group(..., lazy=False)` form its sibling
      `_compute_device_attendance_count` already used.
- [x] Timezone behaviour pinned by three more tests: the POSIX round-trip
      (`CST-6:00:00` is UTC+6), Sync Time writing the configured zone rather
      than the detected one, and every `_TZ_OFFSET_MAP` entry being a genuine
      fixed offset in both January and July.
- [x] **Timezone override loop fixed (2026-08-08).** A Dhaka device kept ending
      up on UTC-6 no matter what Custom Timezone said. Chain: a detected offset
      of -6 was mapped by `_TZ_OFFSET_MAP` to `America/Chicago`, saved as
      `device_firmware_tz`, and `_get_device_timezone()` gives that priority
      over the user's choice — so "Sync Time" wrote the *detected* zone back to
      the device, re-asserting the error instead of correcting it, and the
      readback then confirmed it. Self-reinforcing.
      Two fixes: (a) new `_configured_timezone()` — Sync Time now writes what
      the user configured, never what was detected; detection still wins for
      *interpreting* punches, which is the one thing it is right for.
      (b) `_TZ_OFFSET_MAP` now uses fixed-offset `Etc/GMT±N` zones. A detected
      offset carries no DST rule, and `America/Chicago` is UTC-6 in January but
      UTC-5 in July, so the old map moved the device by an hour half the year.
- [x] The POSIX sign inversion is no longer left for the reader to work out.
      "Sync Time" now reports `Asia/Dhaka (UTC+6)` and explains that the device
      stores it as `CST-6:00:00`; the device form gained a "Reads As" field
      decoding the raw string, because `CST-6:00:00` reads as UTC-6 to
      everyone and is the opposite.
- [x] **Device clock, Push-only.** `device_tz_offset` was model-level
      `readonly` and filled only by "Test Connection" — which never runs on a
      Push-only device, so nothing could set it. Now editable, surfaced on the
      device form and on a "Device clock" tab in the push wizard that shows the
      device offset against the offset Odoo will apply, with the click-path to
      read it off the device panel. It only affects punches that arrive with no
      offset of their own, but for those it decides the hour they land on.
- [x] The `.sh` and `.bat` setup scripts now print the **MAC address** and the
      **UTC offset** after a successful run (and on their own via `--time`) —
      the two values a Push-only device cannot supply to Odoo any other way.
      The Python script already printed the MAC.
- [x] The wizard's Windows / Linux / macOS terminal walkthroughs now run
      to eight steps, not six: after writing the config they hand over
      the `curl` calls for `System/deviceInfo` (MAC) and `System/time`
      (clock offset), with how to read each value out of the reply and
      which Odoo field it belongs in.
- [x] Setup scripts in `tools/`, all three doing the same job and needing
      nothing installed: `configure_push.bat` (Windows — double-click; curl.exe
      ships with Windows 10 1803+), `configure_push.sh` (Linux/macOS, bash +
      curl), `configure_push.py` (any OS with Python 3, also prints the MAC).
      Each validates ipaddress-vs-hostname, HTTPS-to-bare-IP, localhost, path
      length and unfilled placeholders before touching the device, and reads
      the response *body* rather than trusting the HTTP status.
- [x] Shared `_ingest_punch()` helper — push and ISAPI download use identical
      de-duplication and pairing logic, so they can never drift apart
- [x] Archived (pending-approval) devices do not feed attendance
- [x] Always answers 200, even on internal failure — a terminal that gets an
      error may retry in a tight loop or disable the listening host
- [x] **Live end-to-end test**: configured push on the real device, ran an
      actual Odoo HTTP server, and the device replayed its entire backlog
      through the new channel unprompted — 43 events → 31 punches → 16
      attendance rows, **exactly matching the Phase 3 ISAPI-download result**
      for the same window. Confirms push and polling agree perfectly.
- [x] **Verification-method mapping corrected (2026-08-07).** The reference doc
      contradicted itself — its observation table said `minor=104` is face while
      the prose below said `minor=38` is. The code followed the prose, so
      `_MINOR_EVENT_VERIFY_METHOD` had no entry for `104` at all: every real
      face punch was stored as `other`, and `38` punches were mislabelled as
      face. Fixed to `104 -> face`; `38` is now deliberately unmapped (honest
      `other`) until the device is re-probed one credential at a time. Three
      module tests had been failing on exactly this.
- [x] Push log detail string moved to `_push_log_details()` on the device
      model. `_()` resolves a language by inspecting its caller's frame for
      `self.env`; called from the controller — an `auth='none'` route with no
      user and no request language — it logged a full stack trace per punch.
- [x] Face-upload wizard tests now supply their own photo instead of relying on
      whether the Odoo version auto-fills `image_1920` (16 and below do not).
- [x] 149 tests passing on a clean install, on 15.0 / 16.0 / 17.0 / 18.0 / 19.0
- [ ] Retire the legacy `/iclock/*` ZK routes (deferred to Phase 7 cleanup —
      still needed for existing ZK-suite customers migrating gradually)

## Phase 5 — Users & biometrics (core DONE 2026-07-28)

- [x] Import users via `UserInfo/Search`; wizard shows live
      `numOfFace`/`numOfFP`/`numOfCard` as Face/Fingerprint/Card columns
- [x] User CRUD: `create_user()`/`modify_user()`/`delete_user()`/`user_exists()`
      — full round trip verified live (create → modify → delete → confirm
      gone); duplicate correctly rejected (`employeeNoAlreadyExist`)
- [x] `action_sync_users_to_device()` rewritten onto ISAPI, safe to re-run
- [x] Card enrolment: `hikvision.card.enroll.wizard`, verified live end-to-end,
      device left exactly as found afterwards
- [x] Face enrolment: `hikvision.face.upload.wizard`. **Not** one-click by
      design — caught a real bug: `hr.employee.image_1920` is never empty
      (Odoo fills unset photos with a placeholder avatar), so a not-empty
      check cannot gate this. Fixed with a preview-and-confirm wizard instead.
- [x] Face endpoint found live: this ACS device rejects the camera-style
      `FDLib/FDSetUp` (`methodNotAllowed`) and has no `AccessControl/UserFace`
      (`notSupport`) — correct path is `Intelligent/FDLib/FaceDataRecord`
      with `FPID` = employeeNo, confirmed via two genuine errors without ever
      touching the one real enrolled face on the unit
- [x] Fingerprint: `capture_fingerprint()`/`delete_fingerprint()` client
      methods; capabilities verified live
- [x] PIN is `UserInfo.password` — no separate endpoint
- [x] `employeeNo` handled as a 32-char **string** everywhere
- [x] 145 tests passing; device confirmed left clean after every live test
- [ ] Live fingerprint **capture** end-to-end (needs a person pressing a
      finger on the reader while the ISAPI call is in flight)
- [ ] Face **replace** path (delete-then-reupload on
      `deviceUserAlreadyExistFace`) is unit-tested but not yet exercised live,
      to avoid disturbing the one real enrolled face during testing
- [ ] The old pyzk template-file wizards (`biometric_template_wizard`,
      `bulk_template_wizard`, `adms_template_wizard`) use the ZK binary
      template export format and are unrelated to ISAPI enrolment — retarget
      or retire in Phase 7

## Phase 6 — Control & health (DONE 2026-07-28)

- [x] Remote door unlock (`RemoteControl/door/1`) — built and verified live in
      Phase 2
- [x] Sync device time / timezone from Odoo — built and verified live in
      Phase 2 (`_posix_tz_string`, sign-inversion tested)
- [x] Reboot: `action_restart_device()` rewritten onto ISAPI
      `PUT /ISAPI/System/reboot`. A connection drop right after the request is
      treated as expected (the device often cuts the socket the instant it
      starts rebooting), not as failure.
      **Verified live end-to-end**: device confirmed down (port 80
      unreachable) within seconds of the call, back up ~70s later, and
      `action_test_connection()` afterwards showed full recovery — same
      firmware/serial, `isapi_status: online`.
- [x] Device health: `door_num`/`alarm_out_num`/`alarm_in_num` fields added,
      populated from `deviceInfo` on every Test Connection. **Zero is written
      correctly** — these are legitimately 0 on most access terminals
      (verified live: this unit reports `alarm_out_num=0`, `alarm_in_num=0`,
      matching its own web UI exactly), so the population code explicitly
      checks `is not None` rather than truthiness or it would silently skip
      writing a real zero.
- [x] No alarm *feature* exists anywhere in the module to gate, so "hide
      alarm in/out when zero" simplified to: always show the counts with a
      note that 0 is normal on this device class, rather than building a
      feature toggle for something nothing uses.
- [x] 149 tests passing on a clean install

## Phase 7 — Cleanup & release (core DONE 2026-07-28)

- [x] Deleted `controllers/adms_controller.py` (`/iclock/*` ZK protocol) and the
      whole ADMS command-queue subsystem: `models/adms_device_command.py`
      (`adms.device.command` + `biometric.fp.template`),
      `wizard/adms_template_wizard.py`, `wizard/bulk_template_wizard.py`,
      `wizard/biometric_template_wizard.py`, plus every view/menu/ACL row and
      cron job that pointed at them
- [x] Removed the dead pyzk-only methods from `biometric_device_details.py`:
      live capture (thread worker + start/stop/reset), LCD messages, audio/
      voice feedback, template file download/upload, `action_refresh_device_info`
      (superseded by `action_test_connection`), the old
      `action_download_attendance_legacy_pyzk`, and the commented-out
      "DELETE OPERATIONS" block. File went from ~5900 to ~3700 lines.
      Zero `ZK(` call sites and the `from zk import` block are gone.
- [x] **Caught and fixed a self-introduced regression**: two of the sed-based
      deletions above accidentally swept up `action_download_attendance`
      itself and the `_ingest_punch`/`_isapi_fetch_punches`/
      `_isapi_download_window`/`_isapi_punch_type` helpers everything else
      depends on. Found it because the test suite went from 0 failures to 26
      errors after the cleanup — recovered the exact code from a pre-edit
      backup, re-verified line-by-line with a full method-inventory diff
      against that backup, then re-ran live against the device to confirm.
      **Lesson: after any large sed-based deletion pass, diff the full method
      list against a backup before trusting a green test run** — the test
      suite only catches what it happens to exercise.
- [x] **Discovered and fixed a real cross-module hazard**: this module and
      `dotbd_hr_zk_attendance_suite` still share ~48 model names (only models
      explicitly branded "zk" were renamed in the Phase 0 fork —
      `biometric.device.details`, `biometric.device.log`, `daily.attendance`,
      the entire `dotbd.*` payroll engine and more were never renamed). Odoo
      merges same-named model classes from different addons into one at
      registry-build time, so installing both in the same database would
      silently splice ZK and Hikvision code onto the same tables. Added a
      `pre_init_hook` guard to **both** modules that refuses to install
      alongside the other, verified live in both install orders (module
      correctly rejected, sibling module left untouched and fully functional
      afterward). A full model rename is the correct long-term fix; this
      guard is the safe stopgap.
- [x] `static/description/index.html` rewritten: every PyZK/ADMS/port-4370/
      LCD/voice/ATTLOG/BioTime reference replaced with the real ISAPI
      Direct / Event Push / Hybrid architecture, ZK device-compatibility
      table (uFace/SpeedFace/iClock/K-series) replaced with real Hikvision
      DS-K1T/DS-K2 models marked **Tested** (DS-K1T320EFWX only) vs
      **Expected** (same ISAPI family, not independently verified), setup
      guide and troubleshooting FAQ rewritten to match what was actually
      built and verified this session
- [x] `requirements.txt`: dropped `pyzk2`, kept `requests`
- [x] Manifest version bumped to 19.0.2.0.0
- [x] 149 tests passing on a clean install; live-verified against the
      upgraded V3.9.50 device after the cleanup
- [ ] New `banner.png`, `icon.png`; replace the renamed ZK logo SVG — needs a
      real design pass, not fabricated placeholder art
- [ ] Real Hikvision screenshots for `static/description/screenshot/*` —
      current images are inherited from the ZK fork and show the old UI;
      text captions were corrected to describe the right features, but the
      images themselves still need retaking against the live Hikvision UI
- [ ] Tested-models table: only DS-K1T320EFWX is directly verified; expand as
      more hardware is tested
- [ ] Full model rename (`biometric.device.details` → something
      Hikvision-specific, and the ~47 other shared names) to make the two
      modules genuinely independent instead of mutually-exclusive

---

## Watch list

- QWeb report `template_id` must stay **≤ 20 chars** (63-char Postgres limit)
- Odoo refuses to scan an addons dir containing a folder like `mymodule copy`
- Bump the manifest version whenever a stored field is added (Odoo.sh
  `UndefinedColumn` crash otherwise)
