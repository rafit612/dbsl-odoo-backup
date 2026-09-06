---
name: hikvision-isapi
description: Workflow and verified endpoint knowledge for the dotbd_hr_hikvision_attendance_suite Odoo module. Use when working on Hikvision device connectivity — ISAPI polling, HTTP host notification push, attendance event backfill, user/face/fingerprint/card enrolment, door control, or device health — or when probing a Hikvision terminal.
---

# Hikvision ISAPI integration

## Before writing any device code

Probe the live device. Never write ISAPI code from memory.

```bash
DEV=192.168.10.89; AUTH="admin:tiger2026"
curl -s --digest -u $AUTH --max-time 15 "http://$DEV/ISAPI/System/deviceInfo"
curl -s --digest -u $AUTH --max-time 15 "http://$DEV/ISAPI/AccessControl/capabilities"
```

Paste the real response into `docs/ISAPI_REFERENCE.md` and mark it **verified**.
Anything you have not probed stays marked *documented*.

`notSupport` is a normal answer — many endpoints vary by model and firmware.
Handle it as a capability signal, not an error.

## Use the client, don't hand-roll requests

`models/hikvision_isapi.py` already handles digest auth, XML/JSON, error bodies,
retries, pagination and timezones. Extend it rather than calling `requests`
directly.

```python
from .hikvision_isapi import HikvisionISAPI, HikvisionNotSupported

with HikvisionISAPI(ip, port=80, username=u, password=p) as api:
    info = api.test_connection()
    for event in api.iter_attendance_events(start, end):
        row = api.parse_acs_event(event)
```

Catch `HikvisionNotSupported` around optional features and hide the feature;
catch `HikvisionAuthError` / `HikvisionConnectionError` for user-facing errors.

## One punch is three events

A single authentication emits three `major=5` records with different
`serialNo`s: door-open (`minor=21`), the authentication, door-close
(`minor=22`). Only the middle one carries `employeeNoString`.

**Filter on presence of `employeeNoString`, never on `minor`** — the codes vary
across models. `is_attendance_event()` and `iter_attendance_events()` do this.

### Three de-duplication layers, all required

Implemented in `_isapi_fetch_punches()` / `_download_attendance_isapi()`:

1. **High-water `serialNo`** (`device.last_event_serial`) — skips events already
   imported on an earlier run. Set it to 0 to force a re-import.
2. **`(employee, second)` within the batch** — the device emits *two* auth
   records for one punch under *different* serials (observed: 36 and 37), so
   serial alone cannot collapse them.
3. **`duplicate_threshold` window against stored rows** — catches near-repeats
   a few seconds apart (serial 35 at 00:00:16 vs 36 at 00:00:20).

Removing any one of them produces inflated worked hours.

### Verification method

Take it from **`FaceRect` presence**, never from `currentVerifyMode` — the
latter is the configured policy and reads `faceOrFpOrCardOrPw` on every punch
regardless of how the person authenticated.

`currentVerifyMode` is the **configured policy** (`faceOrFpOrCardOrPw`), not the
method actually used — never label it "verified by face". `attendanceStatus` is
absent on this firmware, so direction comes from Odoo's auto check-in/out rule.

## The five rules that cause bugs when ignored

1. **HTTP 200 ≠ success.** Errors return 200 with a body:
   `{"statusCode":4,"subStatusCode":"notSupport","errorMsg":"notSupport"}`.
   Inspect the body on every call.
2. **Timezone.** The device reports e.g. `2026-07-27T23:43:52+08:00` with
   `timeZone: CST-8:00:00` while the site is UTC+6. Parse the offset from each
   timestamp; convert to UTC-naive for Odoo. Never assume alignment.
3. **`employeeNo` is a 1–32 char string.** Never cast to int.
4. **Dedupe on `(device_id, serialNo)`.** `serialNo` is monotonic per device.
   Timestamp dedupe is wrong — punches collide within a second.
5. **`maxResults` caps at 30** for `AcsEvent` and `UserInfo/Search`. Always page.

## Pagination contract

```python
pos = 0
while True:
    body = {"AcsEventCond": {"searchID": search_id, "searchResultPosition": pos,
                             "maxResults": 30, "major": 5, "minor": 0,
                             "startTime": start_iso, "endTime": end_iso}}
    r = post("/ISAPI/AccessControl/AcsEvent?format=json", body)["AcsEvent"]
    yield from r.get("InfoList", [])
    status = r.get("responseStatusStrg")      # OK | MORE | NO MATCH
    if status != "MORE":
        break
    pos += r["numOfMatches"]
```

Reuse the same `searchID` for the whole loop; use a fresh one per new search.

## Endpoint quick reference

Full detail with live responses: `docs/ISAPI_REFERENCE.md`.

| Purpose | Call |
| --- | --- |
| Identity / health | `GET /ISAPI/System/deviceInfo` |
| Capability probe | `GET /ISAPI/AccessControl/capabilities` |
| Clock | `GET,PUT /ISAPI/System/time` |
| Attendance backfill | `POST /ISAPI/AccessControl/AcsEvent?format=json` (`major=5`) |
| User list | `POST /ISAPI/AccessControl/UserInfo/Search?format=json` |
| User CRUD | `POST Record` / `PUT Modify` / `PUT Delete` under `/ISAPI/AccessControl/UserInfo/` |
| Face | `POST /ISAPI/Intelligent/FDLib/FaceDataRecord?format=json` |
| Fingerprint | `POST /ISAPI/AccessControl/CaptureFingerPrint`, `FingerPrintDownload` |
| Card | `POST /ISAPI/AccessControl/CardInfo/Record?format=json` |
| PIN | `password` field on the `UserInfo` record — no separate endpoint |
| Door unlock | `PUT /ISAPI/AccessControl/RemoteControl/door/1` |
| Push config | `GET,PUT /ISAPI/Event/notification/httpHosts[/1]` |

`major` for `AcsEvent`: `0` all, `1` alarm, `2` exception, `3` operation,
**`5` event — authentications live here**.

## Push mode (the ADMS analogue)

Configure `httpHosts/1` with Odoo's URL; the device then POSTs
`multipart/form-data` per event — an XML **or** JSON `EventNotificationAlert`
part plus an optional JPEG. Handle both formats; firmware varies. Two host slots
exist; auth options are `MD5digest`, `basic`, `none`; heartbeat 1–30s.

**Do not send `<SubscribeEvent>` with `eventMode: list`** — verified on the
reference unit, it demands every child tag under `<Event>` present even empty,
or the PUT fails with `MessageParametersLack`. Omit the block; the device
defaults to `eventMode: all`, which already covers `AccessControllerEvent`.

**Match devices by MAC address**, not by the per-event `serialNo` in the
alert — that field counts events on that device, not identifies the device,
and matching on it would attach punches to the wrong record.

**Push and ISAPI download must share one ingestion path.** Both call
`device._ingest_punch()`. Verified live: configuring push on a device with
existing history makes it replay its entire backlog through the new channel,
and the push path produced results identical to the ISAPI download for the
same window (43 events → 31 punches → 16 attendance rows, both ways). If you
add logic to one path and not the other, they will silently disagree.

Log the first raw payload per device to `biometric.device.log` — field naming
differs across models and that log is what makes new hardware debuggable.

The route must **always answer 200**, even on internal error — a device that
gets an error response may retry in a tight loop or give up on the listening
host entirely.

## ISUP: do not implement

Proprietary binary protocol on TCP 7660, rejected on every ISAPI path
(`/ISAPI/System/Network/ISUP`, `/ISAPI/Security/ISUP/capabilities`, …), requires
Hikvision's closed-source `libhcnetsdk.so` under licence. Not shippable in an
Apps Store module. If asked for ISUP, explain this and point to HTTP Host
Notification, which gives the same push architecture over an open protocol.

## hr.employee.image_1920 is never empty

Odoo fills an employee's `image_1920` with a generated placeholder avatar the
moment the record is created — there is no reliable "no photo" check via
emptiness. A face-enrolment action that gates on `if not image_1920` will
never trigger and will happily enrol a cartoon placeholder as someone's
biometric face. The fix used here: show the actual image in a confirmation
wizard (`hikvision.face.upload.wizard`) and require a human to look at it and
confirm, rather than trying to infer "real photo" from the field alone.

## Scope discipline

The device layer is fully ported (Phases 1–7 complete) — pure ISAPI, no pyzk,
no ADMS, no `/iclock/*`. Attendance pairing, roster, anomaly detection, late
penalties, reporting, dashboards and the native payroll engine are
device-agnostic and untouched by the port.

## Cross-module hazard

This module and `dotbd_hr_zk_attendance_suite` share ~48 model names (only
"zk"-branded models were renamed in the fork). Both modules' `pre_init_hook`
now refuse to install alongside the other — do not remove that guard without
doing a full model rename first. See CLAUDE.md.

## After any large sed-based deletion pass

Diff the full method list (`grep -oP "(?<=^    def )[a-zA-Z_0-9]+"`) against a
pre-edit backup before trusting a green test run. A real regression during
Phase 7 cleanup (accidentally deleting `action_download_attendance` and the
`_ingest_punch` family) passed silently until the test suite was re-run — the
tests only catch what they happen to exercise.
