# Functional Comparison Report

**Client module under review:** `dps_zkteco_hr_payroll` — *ZKTeco Integration / Payroll* (Dotsprime System) — v`18.0.3.2.1`
**Reference / stable module:** `dotbd_hr_zk_attendance_suite` — *ZKteco Biometric HR Attendance Suite and Payroll* (Dot BD Solutions) — v`18.0.5.11.3`
**Purpose:** Compare equivalent functions, identify where the client module is *backdated* (uses an older/weaker approach you have already solved) or *defective*.
**Date:** 2026-06-27

> ⚠️ These are two **independent** codebases from two different authors — not two versions of the same module. The comparison is **function-for-function on overlapping features** (ADMS push, timezone handling, device identification, attendance pairing, etc.), using your stable suite as the known-good baseline.

---

## 1. Headline Verdict

| Dimension | `dps_zkteco_hr_payroll` (client) | `dotbd_hr_zk_attendance_suite` (your stable) |
|-----------|----------------------------------|----------------------------------------------|
| Maturity (version) | 18.0.**3.2.1** | 18.0.**5.11.3** |
| Migration scripts | ❌ none | ✅ 11 versioned migrations |
| ADMS controller robustness | Basic, single-DB, serial-only | Hardened, multi-DB, IP-aware, advisory locks |
| Timezone handling | Partly **hard-coded `Asia/Kolkata`** | Per-device TZ + DST + firmware auto-detect + offset |
| Logging | `print()` everywhere | structured `_logger` |
| Security (endpoints/ACL) | Public endpoints, all-user ACL | `auth='none'` superuser env, scoped, save_session=False |
| Duplicate-punch handling | None on ADMS path | Exact + time-window threshold |
| Dependency declaration | Missing (`convertdate`, `xlsxwriter`) | Declared, with graceful pyzk fallback |

**Bottom line:** the client module implements roughly the same feature *list*, but its ADMS/attendance core is essentially where your suite was several minor versions ago — minus the correctness and safety fixes you have since shipped. Several of its behaviours are not just "older" but actively buggy (see §2).

---

## 2. Function-by-function comparison (overlapping features)

### 2.1 ADMS handshake — `/iclock/cdata` (GET)

| Aspect | Client (`controllers/main.py:45` `zkteco_cdata`) | Your suite (`adms_controller.py:402` `_handle_handshake`) |
|---|---|---|
| Device lookup | `search([('serial_number','=',sn)])` only | `_find_device_by_serial`: device_serial → serial_number → **single-IP fallback**, proxy/NAT aware, `connection_mode` aware |
| Multi-database | ❌ not supported | ✅ `/db/<db>/iclock/...` routes + thread-local cursor |
| Auto-registration of unknown devices | ❌ returns 405 | ✅ creates **INACTIVE** record under advisory lock (crc32, not salted `hash()`) |
| Stamp initial value | `Stamp=0` / `OpStamp=0` | `ATTLOGStamp=9999` (correct "upload everything" marker; 3.x firmware ignores 0) |
| Concurrency safety | none | `pg_try_advisory_xact_lock` to stop duplicate registration |
| Superuser env in `auth` route | `request.env(user=1)` | `api.Environment(cr, SUPERUSER_ID, {})` via `_senv()` to avoid `Expected singleton: res.users()` in compute/mail hooks |

**Backdated/at-risk in client:** no multi-DB, no IP fallback, `Stamp=0` (newer ZKTeco PUSH 3.x firmware may never upload buffered punches), and unknown devices are simply rejected with a 405 instead of safely captured.

---

### 2.2 Attendance ingestion — ATTLOG (POST)

| Aspect | Client (`zkteco_device_settings.py:806` `action_create_device_zkteco_logs`) | Your suite (`adms_controller.py:633` `_process_attendance`) |
|---|---|---|
| Per-line failure isolation | one big `try/except` around whole call in controller; a bad line can abort the batch | per-line `env.cr.savepoint(flush=False)` → one bad line never loses the rest |
| Duplicate prevention | only an exact `(user, timestamp)` check on the *raw log* | exact match **+** configurable time-window threshold (`_is_duplicate_punch`) |
| Concurrency across devices | none | `pg_advisory_xact_lock(employee.id)` to avoid "could not serialize access" with many devices |
| Unknown user handling | creates a `zkteco.attendance.machine` mapping only | auto-creates a real `hr.employee` with company guard + fallback company |
| Raw vs HR record separation | writes only `zkteco.device.logs`; hr.attendance built later by a cron | stores raw `zk.machine.attendance` **and** processes hr.attendance immediately, with nested savepoint so HR validation failure keeps the raw punch |
| Stamp advance | n/a (uses its own scheme) | advances stamp even on duplicate-only batches to avoid infinite resend loop |

**Defect in client (not just backdated):** punch status is decided by *time-window* config (`check_in_time_from/to`) or sequence, and the later pairing in `calculate_attendance` pairs check-outs with **any** still-open check-in regardless of date (`wizard/zkteco_device_attendance_create.py:30`). Your suite pairs deterministically per record and per day. The client approach corrupts overnight/forgotten-punch cases.

---

### 2.3 Timezone conversion

| Aspect | Client | Your suite |
|---|---|---|
| Operation-log TZ | 🔴 **hard-coded `pytz.timezone('Asia/Kolkata')`** (`zkteco_device_settings.py:770`) | per-device `_get_device_timezone_for_adms` |
| ATTLOG TZ | uses `rec.time_zone` (OK) but no DST-gap handling | `localize(..., is_dst=None)` + explicit `NonExistentTimeError` / `AmbiguousTimeError` handling |
| Firmware clock drift | none | auto-detects firmware TZ from live punches, queues `set_time` correction within ~10s |
| Fixed offset correction | none | `adms_time_offset_hours` (±1–12h) for uncorrectable clocks |

**Backdated + buggy:** the hard-coded India timezone in `create_oplog` is an outright bug for any non-IST client; your suite solved this generically long ago.

---

### 2.4 Device command / getrequest

| Aspect | Client (`controllers/main.py:414`) | Your suite |
|---|---|---|
| Command batching | one command per poll (`limit=1`) | `_CMD_BATCH_SIZE = 10` newline-batched commands per poll |
| Heartbeat throttling | writes `last_seen` on every request | `_HEARTBEAT_THROTTLE_SECONDS = 60` to stop ~8,640 writes/device/day |
| Command model | `zkteco.dcmmand` (note the misspelling, now permanent) | `adms.device.command` with typed `command_type` |

**Backdated:** no batching (slow bulk sync) and unthrottled heartbeat writes (write amplification / mail-tracking bloat on chatty devices) are exactly the problems your throttle/batch constants were introduced to fix.

---

### 2.5 Security & access

| Aspect | Client | Your suite |
|---|---|---|
| Public data endpoints | 🔴 `/employee/attendance`, `/get/attendance/tiles/data`, portal report all `auth='public'` | dashboards behind `auth='user'`; ADMS routes `auth='none'` but only ever touch device-scoped data under SUPERUSER |
| ACL granularity | 🔴 biometric data writable by **all** internal users (`base.group_user`) | scoped groups |
| `save_session` on device routes | not set (creates a session per device hit) | `save_session=False` |
| Debug output | `print()` of raw device payloads | `_logger` at appropriate levels |

**These are the most urgent items** and are covered in detail in the separate `QA_REVIEW_REPORT.md` (findings C1–C3, M2).

---

### 2.6 Engineering hygiene

| Aspect | Client | Your suite |
|---|---|---|
| Migrations | ❌ none — schema changes will break upgrades in the field | ✅ `migrations/18.0.*` pre/post scripts |
| External deps in manifest | ❌ `convertdate`, `xlsxwriter`, `pytz` imported but undeclared | ✅ `external_dependencies: {python: ['xlsxwriter']}` + documented optional pyzk |
| `_create_multi` / ORM idioms | `@api.model def create` + blanket `try/except→UserError` | standard idioms |
| Relational model correctness | 🔴 `multiple.punch.attendance_id` is `Many2many` used as a `One2many` inverse | n/a (correct relations) |
| Dead/commented code | ~200 lines commented in controller, `.backup` file shipped | clean |

---

## 3. "Is it backdated?" — direct answer

**Yes, functionally backdated, and additionally buggy.** Concretely, the client module lacks the hardening your suite accumulated across its 5.10.x → 5.11.x line:

- multi-database ADMS routing,
- IP/proxy-aware device matching,
- advisory-lock concurrency safety,
- `Stamp=9999` initial marker for 3.x firmware,
- DST-safe timezone localisation,
- firmware-TZ auto-detection + `set_time` drift correction,
- duplicate-punch time-window,
- heartbeat throttling + command batching,
- per-line savepoint isolation,
- structured logging, migrations, and declared dependencies.

On top of being behind, it ships genuine defects your suite does not have: hard-coded `Asia/Kolkata` timezone, the `multiple.punch` relation mismatch, the cross-day check-in/out pairing, the broken overtime PDF, and the public/over-permissive security surface.

---

## 4. Recommendation

For the client, two realistic paths:

1. **Remediate in place** — apply the fixes in `QA_REVIEW_REPORT.md` (security first: C1–C3; then data-integrity: C4–C6, H1–H8). This brings the existing module to "safe to run" but it will still lag your suite's feature depth.
2. **Migrate to `dotbd_hr_zk_attendance_suite`** — if the client's requirements are within your suite's scope (they appear to be: ADMS, payroll, reports, dashboards), your stable module is the lower-risk option. Note the data-model field names differ (`device_id_num`, `zk.machine.attendance`, `biometric.device.details` vs the client's `zkteco_device_attend_id`, `zkteco.device.logs`, `zkteco.device.setting`), so a one-time data migration mapping would be required.

I can produce either the concrete patch set for path 1, or a field-mapping/migration plan for path 2, on request.

---

### Note on scope
This comparison focused on the **overlapping core** (ADMS, timezone, attendance, security, hygiene). Your suite additionally has whole feature areas the client module does not implement at all — payroll engine, salary templates/certificates, festive bonus, anomaly analysis, late-check-in penalties, device map, monthly statements — so a feature-parity comparison is not applicable there; those are simply absent on the client side.
