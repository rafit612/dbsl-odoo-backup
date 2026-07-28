# Hikvision Integration — Implementation Plan

Target module: `dotbd_hr_hikvision_attendance_suite` (Odoo 19, v19.0.1.0.0)
Reference device: **DS-K1T320EFWX**, `192.168.10.89`, firmware V3.9.50 build
260130 (upgraded 2026-07-28 from V3.5.2 build 240401; all Phase 1-6 behaviour
re-verified identical post-upgrade)
Plan written: 2026-07-27. All endpoint claims below were **verified against the
live device**, not taken from documentation.

---

## 1. The headline decision: ISAPI push, not ISUP

You asked for two things, mirroring the ZK suite:

1. a direct connection like pyzk → **ISAPI polling over HTTP port 80**
2. an ADMS-like push mode → **ISAPI HTTP Host Notification**, *not* ISUP

### Why not ISUP

ISUP (formerly EHome) is Hikvision's proprietary **binary** protocol on TCP 7660.
It is not HTTP and not documented publicly. Speaking it requires Hikvision's
closed-source server SDK (`libhcnetsdk.so` + `libHCISUPACS.so`), a Linux
shared-library blob wrapped through `ctypes`, with a per-vendor licence.

Probing your device confirms it is not reachable from Python in any practical way:

```
GET /ISAPI/System/Network/ISUP            -> notSupport
GET /ISAPI/System/Network/ISUP/capabilities -> notSupport
GET /ISAPI/AccessControl/Configuration/isupCfg -> notSupport
GET /ISAPI/Security/ISUP/capabilities     -> notSupport
```

ISUP on this firmware is configurable **only from the device web UI** (your
screenshot) and only usable by HikCentral / iVMS. Building an ISUP server would
mean shipping a binary SDK inside an Odoo Apps Store module — not viable.

### What replaces it

`/ISAPI/Event/notification/httpHosts` — the device POSTs every access event to a
URL you configure. This is the true ADMS analogue: no polling, no port-forward
into the device, device pushes to Odoo. Verified capabilities on your unit:

```
hostNumber                 2          (two independent listener slots)
protocolType               HTTP, HTTPS, EHome
addressingFormatType       ipaddress, hostname
portNo                     0..65535
httpAuthenticationMethod   MD5digest, none, basic
urlLen                     max 128
SubscribeEventCap.heartbeat 1..30
SubscribeEventCap.eventMode all | list
EventList                  AccessControllerEvent, LocalUserChange
```

So the module ships **three connection modes**, exactly parallel to the ZK suite:

| Mode | Transport | Equivalent in ZK suite |
| --- | --- | --- |
| `isapi` | Odoo → device, HTTP Digest, port 80 | pyzk direct TCP 4370 |
| `push` | device → Odoo, HTTP Host Notification | ADMS `/iclock/*` |
| `hybrid` | push for live events, ISAPI for backfill/enrolment/control | existing hybrid mode |

ISUP will be represented in the UI as a **read-only "not supported" note** on the
device form so users who see it on the panel understand why it is not offered.

---

## 2. Verified device facts that shape the design

| Finding | Consequence |
| --- | --- |
| Digest auth on port 80 works; 443, 8000, 554 also open | Use `requests` + `HTTPDigestAuth`. Default port **80**, not 4370. |
| `deviceInfo` returns model, serial, MAC, firmware, `electroLockNum=1`, `alarmOutNum=0`, `localZoneNum=0` | Device-health tab maps cleanly. Hide alarm in/out fields — this model has none. |
| Device clock reads `2026-07-27T23:43:52+08:00`, `timeZone=CST-8:00:00` | **Timezone mismatch is real.** Device ships China time; site is UTC+6. All event timestamps carry an offset — parse it and convert, never assume UTC. |
| `AcsEvent` search works; `totalMatches` 28, paged, `responseStatusStrg` = `OK`/`MORE`/`NO MATCH` | Backfill must loop on `searchResultPosition` until status ≠ `MORE`. |
| `AcsEvent` `maxResults` capped at **30** | Page size 30. A month of punches = many round trips; make it a cron-friendly batched job. |
| `UserInfo/Search` returns `employeeNo`, `name`, `numOfFace`, `numOfFP`, `numOfCard`, `faceURL`, `Valid`, `RightPlan` | Import wizard maps directly. Face/finger/card counts drive the enrolment status column. |
| `UserInfo` `maxResults` capped at **30**, `employeeNo` max length 32, `fuzzySearch` supported | Same pagination rule. `employeeNo` is a **string**, not an int — store as char. |
| Capabilities confirm `isSupportCaptureFingerPrint`, `isSupportCaptureFace`, `isSupportCardInfo`, `isSupportFDLib`, `isSupportRemoteControlDoor` | Face + finger + card + PIN all supported, matching your hardware. |
| `isSupportAcsEventTotalNum`, `isSupportEventOptimizationCfg` true | Can query total count cheaply before paging. |
| `AttendanceMode` endpoint → `notSupport`; but `LocalAttendanceCap` exists in capabilities | Device-side attendance status is not settable the usual way. **Use Odoo-side auto check-in/out**, same as the ZK suite's auto mode. |
| `Door/param/1` returns `openDuration=5` | Remote unlock available on door 1. |
| Live events currently show `major` 1/2/3 only (`currentVerifyMode: invalid`) | No real punches recorded yet. Authentication events are `major=5`. Needs a live punch test — see TODO. |

---

## 3. Phases

### Phase 1 — ISAPI client foundation
Build `models/hikvision_isapi.py`: a thin, well-tested transport layer.

- `HikvisionISAPI(host, port, username, password, use_https, timeout)`
- Digest auth, session reuse, retry with backoff, XML **and** JSON responses
- Uniform error mapping: Hikvision replies HTTP 200 with a `statusCode`/`errorMsg`
  body on failure, so a 200 is **not** success — parse and raise
- `search_paged()` helper encapsulating the `searchID` / `searchResultPosition` /
  `responseStatusStrg` loop with the 30-row cap
- Timezone helper: parse `2026-07-27T23:43:52+08:00` → aware datetime → UTC naive
  for Odoo storage

Deliverable: connection test button on the device form that returns real model,
serial, firmware.

### Phase 2 — Device model rework
Rewrite the device layer in `models/biometric_device_details.py`.

- Add `username`, `password`, `use_https`; default `port_number` 80
- Replace `pyzk_status`/`pyzk_last_attempt`/`pyzk_last_success` with
  `isapi_status`/`isapi_last_attempt`/`isapi_last_success`
- `connection_mode` selection → `isapi` / `push` / `hybrid`
- Rewrite ~20 `zk = ZK(...)` call sites against the endpoint table in
  [docs/ISAPI_REFERENCE.md](docs/ISAPI_REFERENCE.md)
- **Hide, don't delete**, features Hikvision has no analogue for (see §4)
- Delete `requirements.txt` dependency on `pyzk2`; add `requests`

### Phase 3 — Attendance backfill (the pyzk-parity feature)
`POST /ISAPI/AccessControl/AcsEvent?format=json`, `major=5`.

- Page in 30s, dedupe on `(device, serialNo)` — `serialNo` is monotonic per device
  and is the reliable idempotency key, better than timestamp matching
- Store the high-water `serialNo` per device so incremental sync is O(new events)
- Map `employeeNoString` → employee, `time` → tz-converted datetime,
  `currentVerifyMode` → verify method, `attendanceStatus` → direction hint
- Feed `hikvision.machine.attendance`, then the existing pairing/anomaly pipeline
  untouched
- Optionally pull the event JPEG when `picEnable` is set

### Phase 4 — Push listener (the ADMS-parity feature)
New `controllers/hikvision_event_controller.py`.

- Route `/hikvision/event/<db>` and `/hikvision/event`, `auth='none'`, `csrf=False`
- Parse `multipart/form-data`: an XML **or** JSON `<EventNotificationAlert>` part
  plus an optional `image/jpeg` part — handle both payload formats
- Filter `eventType == AccessControllerEvent`, `majorEventType == 5`
- Auto-register unknown devices by serial, same as the ADMS flow does today
- Heartbeat handling → device online/offline status
- A **"Configure Push on Device"** button that writes
  `PUT /ISAPI/Event/notification/httpHosts/1` with Odoo's URL, so the user never
  has to touch the device web UI
- Keep the legacy `/iclock/*` ZK routes until migration completes, then delete

### Phase 5 — User & biometric enrolment
- Import users: `UserInfo/Search` → wizard → link to `hr.employee`
- Push users: `UserInfo/Record`, `/Modify`, `/Delete`
- Face: `FDLib/FDSetUp` + `FaceDataRecord` (upload employee photo to device)
- Fingerprint: `CaptureFingerPrint` → store → `FingerPrintDownload` to other devices
- Card: `CardInfo/Record`
- PIN: the `password` field on `UserInfo`
- Reuse the existing template-transfer wizards; swap their transport

### Phase 6 — Device control & health
Door unlock, reboot, time sync (push Odoo's tz to the device — fixes the CST-8
default), capability-driven UI so unsupported buttons hide themselves.

### Phase 7 — Cleanup & release
Rebrand `static/description/index.html`, new banner/icon, `tests/` package,
multi-model verification.

---

## 4. Features to hide (no Hikvision analogue)

Rather than delete code, gate these behind a computed `capability_*` field read
from `/ISAPI/AccessControl/capabilities` at connection test, so the same codebase
adapts across the Hikvision range you plan to support:

| ZK feature | Status on Hikvision | Action |
| --- | --- | --- |
| 55-voice audio index / custom sounds | No equivalent | Hide |
| LCD free-text welcome message | No equivalent; only `Verification` display config | Hide, revisit in Phase 6 |
| Device comm key (numeric) | Replaced by Digest username/password | Replace field |
| `ATTLOG`/`OPERLOG` plain-text parsing | Replaced by JSON/XML events | Delete in Phase 7 |
| Alarm in/out counts | `alarmOutNum=0`, `localZoneNum=0` on this model | Hide when capability is 0 |

---

## 5. Risks

| Risk | Mitigation |
| --- | --- |
| 30-row page cap makes large backfills slow | High-water `serialNo`, batched cron, progress on the device form |
| Device tz ≠ site tz silently shifts every punch | Parse the offset from the event; add a "Sync Device Time" action; warn on the form when they differ |
| Payload format varies by firmware (XML vs JSON, field names) | Parse defensively; log the raw first payload per device to `biometric.device.log` |
| Push needs Odoo reachable from the device LAN | Document; keep `hybrid` so polling still works behind NAT |
| Only one model available to test | Capability-driven UI; keep a tested-models table in the README |
| `employeeNo` is a 32-char string | Store as char; never cast to int |

---

## 6. Test strategy

Every phase ends with a check against the real device at `192.168.10.89`:

1. **Live punch test** — face, fingerprint, card and PIN, one each, then verify
   four `major=5` events arrive with the right `currentVerifyMode`. *This is the
   single most important outstanding test; the device has no auth events yet.*
2. Backfill a known date range; row count must equal `totalMatches`.
3. Push test: configure the host, punch, confirm the event lands within seconds.
4. Enrol a user from Odoo, confirm it appears on the device panel.
5. Install + upgrade on a clean DB with zero warnings (already passing).
