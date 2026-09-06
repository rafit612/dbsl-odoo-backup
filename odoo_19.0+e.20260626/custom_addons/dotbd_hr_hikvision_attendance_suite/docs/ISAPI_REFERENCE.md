# Hikvision ISAPI Reference

Endpoints **verified against a live DS-K1T320EFWX**, originally firmware
V3.5.2 build 240401 (2026-07-27), then re-verified after the unit was
upgraded to **V3.9.50 build 260130** on 2026-07-28. Anything not marked
*verified* is from documentation and must be probed before it is relied on.

**Cross-firmware confirmation (2026-07-28, V3.5.2 → V3.9.50):** every
load-bearing behaviour this module depends on was re-checked non-destructively
after the upgrade and is byte-identical: capability flags, `System/time`
shape (still defaults to `CST-8:00:00`), the `httpHosts` push config
(survived the upgrade untouched), `AcsEvent` structure (`minor=104` +
`FaceRect` still marks a face punch), and all four user/face/card error
signatures (`MessageParametersLack`/`Valid`, `employeeNoAlreadyExist`,
`deviceUserAlreadyExistFace`, `employeeNoNotExist`). The full module was also
re-run end to end post-upgrade: connection test, attendance download (34
punches, high-water serial advanced correctly), and the user-import wizard —
all succeeded with no code changes required. Treat this as one data point, not
a guarantee that every future firmware behaves identically — re-verify after
any subsequent upgrade using the same non-destructive probes.

Auth: **HTTP Digest**, port 80 (443 for HTTPS). Ports observed open on the test
unit: 80, 443, 8000 (SDK), 554 (RTSP). 8080 closed.

```bash
curl -s --digest -u admin:PASSWORD "http://DEVICE_IP/ISAPI/System/deviceInfo"
```

> **A 200 response does not mean success.** Hikvision returns HTTP 200 with an
> error body. Always inspect `statusCode` / `errorMsg`:
> ```json
> {"statusCode": 4, "statusString": "Invalid Operation",
>  "subStatusCode": "notSupport", "errorCode": 1073741825, "errorMsg": "notSupport"}
> ```

---

## System

| Method | Endpoint | Status | Notes |
| --- | --- | --- | --- |
| GET | `/ISAPI/System/deviceInfo` | **verified** | model, serialNumber, macAddress, firmwareVersion, `electroLockNum`, `alarmOutNum`, `localZoneNum` |
| GET | `/ISAPI/System/capabilities` | **verified** | reboot / factory-reset / firmware-update support, network caps |
| GET/PUT | `/ISAPI/System/time` | **verified (GET)** | `timeMode`, `localTime`, `timeZone` |
| PUT | `/ISAPI/System/reboot` | documented | |

Live `deviceInfo` from the test unit:

```xml
<deviceName>Access Controller</deviceName>
<model>DS-K1T320EFWX</model>
<serialNumber>DS-K1T320EFWX20240401V030502ENFG1948136</serialNumber>
<macAddress>04:03:12:2d:03:23</macAddress>
<firmwareVersion>V3.5.2</firmwareVersion>
<deviceType>ACS</deviceType>
<subDeviceType>accessControlTerminal</subDeviceType>
<localZoneNum>0</localZoneNum>
<alarmOutNum>0</alarmOutNum>
<electroLockNum>1</electroLockNum>
```

### Time — the timezone trap

```xml
<timeMode>manual</timeMode>
<localTime>2026-07-27T23:43:52+08:00</localTime>
<timeZone>CST-8:00:00</timeZone>
```

The unit ships set to **China time (UTC+8)** while the site is UTC+6. Event
timestamps carry the device's offset. Parse the offset from the string and
convert; never assume UTC and never assume the device matches the Odoo server.

---

## Access control capabilities

`GET /ISAPI/AccessControl/capabilities` — **verified**. Drive UI visibility from
these flags so one codebase spans the Hikvision range.

True on the test unit: `isSupportUserInfo`, `isSupportCardInfo`, `isSupportFDLib`,
`isSupportFingerPrintCfg`, `isSupportCaptureFingerPrint`, `isSupportFingerPrintDelete`,
`isSupportCaptureFace`, `isSupportFaceRecognizeMode`, `isSupportCaptureCardInfo`,
`isSupportRFCardCfg`, `isSupportRemoteControlDoor`, `isSupportAcsEvent`,
`isSupportAcsEventTotalNum`, `isSupportEventOptimizationCfg`, `isSupportDoorCfg`,
`isSupportCardReaderCfg`, `isSupportMaskDetection`, `isSupportUserInfoDetailDelete`,
`isSupportAsyncImportDatas`, `isSupportAsyncImportPic`, `isSupportFingerDataEncryption`.

False: `isSupportNFCCfg`.

`EmployeeNoInfo.employeeNo` is **1–32 characters, `characterType: any`** — a
string, not an integer.

`LocalAttendanceCap` is present (device-side shifts/reports) with
`dataTimeRange: 62` days, but `/ISAPI/AccessControl/AttendanceMode?format=json`
returns `notSupport` on this firmware. Do attendance logic in Odoo.

---

## Events (attendance backfill)

`POST /ISAPI/AccessControl/AcsEvent?format=json` — **verified**

```json
{"AcsEventCond": {
  "searchID": "odoo-<uuid>",
  "searchResultPosition": 0,
  "maxResults": 30,
  "major": 5,
  "minor": 0,
  "startTime": "2026-07-01T00:00:00+06:00",
  "endTime": "2026-07-28T23:59:59+06:00"
}}
```

Response envelope:

```json
{"AcsEvent": {
  "searchID": "p3", "totalMatches": 28,
  "responseStatusStrg": "MORE", "numOfMatches": 5,
  "InfoList": [ ... ]
}}
```

**Pagination contract** — `maxResults` is capped at **30** (from
`/ISAPI/AccessControl/AcsEvent/capabilities?format=json`). Loop, advancing
`searchResultPosition` by `numOfMatches`, while `responseStatusStrg == "MORE"`.
Terminal values: `OK` (last page), `NO MATCH` (empty).

`major` accepts `0,1,2,3,5`:

| major | Meaning |
| --- | --- |
| 0 | all |
| 1 | alarm |
| 2 | exception |
| 3 | operation |
| **5** | **event — this is where authentications live** |

Observed event record (non-auth, from the test unit):

```json
{"major": 2, "minor": 1024, "time": "2026-07-27T21:26:55+08:00",
 "serialNo": 1, "currentVerifyMode": "invalid", "mask": "unknown"}
```

### HTTPS on the device — verified 2026-08-08

A second live unit (same model DS-K1T320EFWX, firmware V3.9.50 build 260130,
reached over the internet on `443`) was switched to HTTPS. Its certificate is
self-signed with subject **`tmp_comm.cert`**, so it can never match a hostname
or IP:

```
curl: (60) SSL: certificate subject name 'tmp_comm.cert'
      does not match target hostname '103.107.240.76'
```

**Every ISAPI call to an HTTPS terminal needs certificate verification off** —
`curl -k`, `requests(verify=False)`. The module's own client already does this
(hence the `InsecureRequestWarning` in Odoo logs); the bundled `tools/` scripts
and the push wizard's generated commands now do too, via `DEVICE_HTTPS=yes`
and `-k` respectively.

Verified over HTTPS on that unit, all returning 200 with correct bodies:

| Endpoint | Result |
| --- | --- |
| `GET /ISAPI/System/deviceInfo` | `macAddress 04:03:12:2d:03:23` |
| `GET /ISAPI/System/time` | `localTime 2026-08-08T17:29:22+06:00`, `timeZone CST-6:00:00` |
| `GET /ISAPI/Event/notification/httpHosts` | live push config, `hostName` addressing to an Odoo.sh domain on 443 |

> **POSIX inversion re-confirmed on hardware.** That unit is configured for
> Dhaka and reports `timeZone CST-6:00:00` alongside `localTime ...+06:00`.
> `CST-6:00:00` is **UTC+6**. This is now the second unit to show it, after the
> lab unit's `CST-8:00:00` / `+08:00`.

> Generated commands use `-sS`. Without it curl prints its progress meter
> ahead of the XML, and the reply is unreadable for the person following the
> steps.

### Authentication events — verified 2026-07-28

A real punch, captured live:

```json
{"major": 5, "minor": 104, "time": "2026-07-28T00:00:16+08:00",
 "cardType": 1, "name": "rafit", "cardReaderNo": 1, "doorNo": 1,
 "employeeNoString": "1", "serialNo": 35, "userType": "normal",
 "currentVerifyMode": "faceOrFpOrCardOrPw", "mask": "no",
 "FaceRect": {"height": 0.659, "width": 0.373, "x": 0.191, "y": 0.245}}
```

> **One punch produces THREE `major=5` records**, each with its own `serialNo`:
> `minor=21` door-open, the authentication itself, `minor=22` door-close. The
> door records carry **no** `employeeNoString`. Ingesting all three trebles
> every punch.
>
> Filter on **presence of `employeeNoString`**, not on `minor` — the codes vary
> across the range. Implemented as `is_attendance_event()` /
> `iter_attendance_events()`.

Observed `minor` codes for authentications — 28 real punches, 2026-07-28:

| minor | hex | `FaceRect` | `mask` | Interpretation |
| --- | --- | --- | --- | --- |
| 104 | 0x68 | **always Y** | `no` | Face recognition |
| 38 | 0x26 | **always N** | `unknown` | Fingerprint |
| 75 | 0x4b | Y | `no` | Face variant (1 occurrence) |

`FaceRect` presence tracked the method perfectly across the first 28 samples,
but this did **not** hold up: a live fingerprint-only push on 2026-07-28
(`minor=75`, no card/face used) arrived with `FaceRect` present anyway. The
device appears to attach a captured face image to the event regardless of
which credential actually verified the person. **`FaceRect` is not a reliable
method indicator — do not use it.** `cardType: 1` appears on **every** punch
including fingerprint ones too, so it is *not* a method indicator either.

**`minor` (subEventType) is the only field confirmed reliable so far:**
- `104` → face (confirmed live — every captured face punch carries `minor=104`
  with a `FaceRect` **and** a `mask` verdict; see the raw sample above and the
  table's first row)
- `75` → fingerprint (confirmed live 2026-07-28 — corrected from an earlier
  guess of "fingerprint-and-card"; the test device has no card enrolled, so
  this event cannot have involved a card)
- `1` → card (documented from device caps, **not yet live-confirmed** — no
  card enrolled on the test unit)
- `38` → **unresolved, deliberately left unmapped.** It is common in the
  captures, but the two accounts of it disagree and neither carries a sample
  that settles it. What is certain is that it is *not* face: it arrives with
  no `FaceRect` and `mask: unknown`, and the device only returns a mask
  verdict when it actually looked at a face. The observation table above reads
  it as fingerprint. Until someone re-probes the device with one credential at
  a time, `_MINOR_EVENT_VERIFY_METHOD` leaves it out so it surfaces as an
  honest `other` rather than a confident wrong label.

> **Correction, 2026-08-07.** An earlier revision of this section asserted
> `38 → face` in prose while the observation table directly above it said
> `104 → Face recognition` and `38 → Fingerprint`. The code followed the prose,
> so `_MINOR_EVENT_VERIFY_METHOD` had no entry for `104` at all and every real
> face punch was being stored as `other`, while `38` punches were being
> mislabelled as face. Three module tests had been failing on exactly this
> since before the contradiction was noticed. The table and the captured
> samples are authoritative; the prose was wrong.

Card and PIN punches are **not yet characterised**: the enrolled test user has
`numOfCard: 0` and no `password`, so those credentials cannot be presented.
Enrol a card and a PIN before assuming any mapping for them.

> **A second de-duplication layer is still required.** At `00:00:20` the device
> emitted *two* authentication records for one physical punch — `serialNo` 36
> (`minor=104`) and 37 (`minor=75`) — same employee, same second, both with a
> `FaceRect`. `serialNo` cannot collapse these because it differs. Apply the
> module's existing duplicate-punch time window on `(employee, timestamp)`
> downstream of ingestion.

> **`currentVerifyMode` is the configured policy, not the method used.** It
> reads `faceOrFpOrCardOrPw` no matter how the person authenticated, so it
> cannot be shown as "verified by face". Use `minor` (subEventType) instead —
> see the confirmed mapping above. (`FaceRect` was once thought to be a
> better hint; it is not — see above.)

> **`attendanceStatus` is absent entirely** on this firmware — the documented
> enum (`undefined`, `checkIn`, `checkOut`, `breakIn`, `breakOut`,
> `overtimeIn`, `overTimeOut`; note Hikvision's own inconsistent casing) never
> appears. Direction must be decided Odoo-side by the auto check-in/out rule.

Other documented fields that may appear: `cardNo`, `pictureURL`, `attendanceStatus`.

> `serialNo` is monotonic per device. **Use `(device_id, serialNo)` as the
> dedupe/idempotency key** and store the high-water mark for incremental sync.
> Do not dedupe on timestamp.

`minorEvent` values relevant to punches (from device caps, decimal):
`1` card (not yet live-confirmed), `38` face (confirmed live), `75`
fingerprint (confirmed live 2026-07-28), plus `2–5`, `40–68` for various
combined verify modes — none of these ranges are confirmed yet. Confirm
empirically before mapping any of them.

---

## Users

| Method | Endpoint | Status |
| --- | --- | --- |
| GET | `/ISAPI/AccessControl/UserInfo/capabilities?format=json` | **verified** |
| POST | `/ISAPI/AccessControl/UserInfo/Search?format=json` | **verified** |
| POST | `/ISAPI/AccessControl/UserInfo/Record?format=json` | documented — create |
| PUT | `/ISAPI/AccessControl/UserInfo/Modify?format=json` | documented — update |
| PUT | `/ISAPI/AccessControl/UserInfo/Delete?format=json` | documented — delete |

Search request / live response:

```json
{"UserInfoSearchCond": {"searchID": "x", "searchResultPosition": 0, "maxResults": 30}}
```

```json
{"UserInfoSearch": {
  "searchID": "odoo-probe-2", "responseStatusStrg": "OK",
  "numOfMatches": 1, "totalMatches": 1,
  "UserInfo": [{
    "employeeNo": "1", "name": "rafit", "userType": "normal",
    "Valid": {"enable": false, "beginTime": "2026-07-27T00:00:00",
              "endTime": "2036-07-26T23:59:59", "timeType": "local"},
    "password": "", "doorRight": "1",
    "RightPlan": [{"doorNo": 1, "planTemplateNo": "1"}],
    "gender": "unknown",
    "numOfCard": 0, "numOfFP": 1, "numOfFace": 1, "groupId": 1,
    "faceURL": "http://192.168.10.89/LOCALS/pic/enrlFace/0/0000000001.jpg@WEB000000000001"
  }]
}}
```

`maxResults` capped at **30**; `EmployeeNoList.maxSize` 30; `fuzzySearch` 0–128
chars; filters `hasFace` / `hasCard` / `hasFingerprint` supported.

`numOfFace` / `numOfFP` / `numOfCard` give per-user enrolment state for free —
surface them as columns in the import wizard.

### Create / modify / delete — verified 2026-07-28

Tested live end to end: created employeeNo `999`, confirmed it via search,
renamed it, deleted it, confirmed it was gone. All three calls return the
generic success envelope `{"statusCode":1,"statusString":"OK","subStatusCode":"ok"}`.

**Create** — `Valid` is mandatory. Omitting it fails with
`subStatusCode: MessageParametersLack, errorMsg: Valid` — the field named in
`errorMsg` is literally the one missing, useful for building a general
"missing required field" error message rather than hardcoding one field.

```json
POST /ISAPI/AccessControl/UserInfo/Record?format=json
{"UserInfo": {
  "employeeNo": "999", "name": "Claude Test User", "userType": "normal",
  "Valid": {"enable": true, "beginTime": "2026-01-01T00:00:00",
            "endTime": "2036-01-01T00:00:00", "timeType": "local"},
  "doorRight": "1", "RightPlan": [{"doorNo": 1, "planTemplateNo": "1"}]
}}
```

**Duplicate `employeeNo`** — distinct error, only appears once `Valid` is
present (a missing-field error masks it):

```json
{"statusCode": 6, "statusString": "Invalid Content",
 "subStatusCode": "employeeNoAlreadyExist", "errorCode": 1610637344,
 "errorMsg": "checkUser"}
```

**Modify** — partial update; only send the fields that changed:

```json
PUT /ISAPI/AccessControl/UserInfo/Modify?format=json
{"UserInfo": {"employeeNo": "999", "name": "Claude Test Renamed"}}
```

**Delete**:

```json
PUT /ISAPI/AccessControl/UserInfo/Delete?format=json
{"UserInfoDelCond": {"EmployeeNoList": [{"employeeNo": "999"}]}}
```

`userVerifyMode` accepted values (from capabilities): `cardAndPw`, `card`,
`fp`, `fpAndPw`, `fpOrCard`, `fpAndCard`, `fpAndCardAndPw`,
`faceOrFpOrCardOrPw`, `faceAndFp`, `faceAndPw`, `faceAndCard`, `face`,
`faceAndFpAndCard`, `faceAndPwAndFp`, `fpOrface`, `cardOrFace`,
`cardOrFaceOrFp`. `maxRecordNum: 500` on this unit.

---

## Biometrics

| Purpose | Endpoint | Status |
| --- | --- | --- |
| Face record add | `POST /ISAPI/Intelligent/FDLib/FaceDataRecord?format=json&FDID=1&faceLibType=blackFD` | **verified** |
| Face search | `POST /ISAPI/Intelligent/FDLib/FDSearch?format=json` | documented |
| Fingerprint capture | `POST /ISAPI/AccessControl/CaptureFingerPrint` | **verified capabilities** |
| Fingerprint download | `POST /ISAPI/AccessControl/FingerPrintDownload?format=json` | documented |
| Fingerprint delete | `PUT /ISAPI/AccessControl/FingerPrint/Delete?format=json` | cap flag true |
| Card add | `POST /ISAPI/AccessControl/CardInfo/Record?format=json` | **verified shape** |
| Card search | `POST /ISAPI/AccessControl/CardInfo/Search?format=json` | documented |
| Capture card | `POST /ISAPI/AccessControl/CaptureCardInfo?format=json` | cap flag true |

PIN/password is the `password` field on the `UserInfo` record — not a separate
endpoint.

### Face enrolment — verified 2026-07-28, on an ACS (access-control) device

This model reports `deviceType: ACS`. The generic camera-style
`/ISAPI/Intelligent/FDLib/FDSetUp` endpoint is for **library management**
(create/delete an `FDID`), **not** for adding a face — posting a record there
returns `methodNotAllowed`. Access-control terminals also do **not** expose
`/ISAPI/AccessControl/UserFace/*` or `/ISAPI/AccessControl/FaceDataRecord/*`
(`notSupport`); use the `Intelligent/FDLib` path instead:

```
POST /ISAPI/Intelligent/FDLib/FaceDataRecord?format=json&FDID=1&faceLibType=blackFD
Content-Type: multipart/form-data

--boundary
Content-Disposition: form-data; name="FaceDataRecord"
Content-Type: application/json

{"faceLibType":"blackFD","FDID":"1","FPID":"1","name":"rafit"}
--boundary
Content-Disposition: form-data; name="img"; filename="face.jpg"
Content-Type: image/jpeg

<jpeg bytes>
--boundary--
```

`FPID` is the **employeeNo** — confirmed via two distinct real errors, tested
without ever overwriting the live enrolled face on the reference unit:

- `FPID` naming a user that does not exist on the device →
  `employeeNoNotExist` / `errorMsg: saveFacePic`
- `FPID` naming a user that **already has** a face enrolled →
  `deviceUserAlreadyExistFace` / `errorMsg: saveFacePic` (confirms shape is
  correct; a real replace needs the existing face deleted first — not yet
  tested, since it would destroy the live test employee's enrolment)

`FDLib` list on this unit: `FDID 1` = `blackFD` (access control), `FDID 2` =
`infraredFD`. `FDLib/capabilities`: `FDNameMaxLen 48`, `FDMaxNum 2`,
`FDRecordDataMaxNum 500`, image formats `jpg`/`png`.

### Card enrolment — verified shape 2026-07-28

```json
POST /ISAPI/AccessControl/CardInfo/Record?format=json
{"CardInfo": {"employeeNo": "1", "cardNo": "1234567890", "cardType": "normalCard"}}
```

Confirmed via the same non-destructive method: posting against a non-existent
`employeeNo` returns `employeeNoNotExist` / `errorMsg: checkEmployeeNo`,
proving the field names and structure are correct without writing anything.
`CardInfoSearchCond` caps: `maxResults` 1–30, `cardNo` 1–20 chars.

### Fingerprint capture

`CaptureFingerPrint` capabilities are live and real:
`fingerNo` 1–10, `fingerData` 1–768, `fingerPrintQuality` 1–100. Capture is an
interactive flow — the device waits for a physical finger touch, so it must be
called with a long timeout and surfaced in the UI as "place your finger on the
device now", not a fire-and-forget request. Not yet exercised end-to-end.

---

## Door control

| Method | Endpoint | Status |
| --- | --- | --- |
| GET | `/ISAPI/AccessControl/Door/param/1` | **verified** — `openDuration: 5` |
| PUT | `/ISAPI/AccessControl/RemoteControl/door/1` | documented — body `<RemoteControlDoor><cmd>open</cmd></RemoteControlDoor>` |

---

## Push notification (the ADMS analogue)

| Method | Endpoint | Status |
| --- | --- | --- |
| GET | `/ISAPI/Event/notification/httpHosts/capabilities` | **verified** |
| GET | `/ISAPI/Event/notification/httpHosts` | **verified** — 2 empty slots |
| PUT | `/ISAPI/Event/notification/httpHosts/1` | to write Odoo's URL |

Verified capabilities:

```xml
<hostNumber>2</hostNumber>
<urlLen max="128"/>
<protocolType opt="HTTP,HTTPS,EHome"/>
<addressingFormatType opt="ipaddress,hostname"/>
<portNo min="0" max="65535"/>
<userNameLen min="1" max="32"/>
<passwordLen min="8" max="16"/>
<httpAuthenticationMethod opt="MD5digest,none,basic"/>
<SubscribeEventCap>
  <heartbeat min="1" max="30"/>
  <eventMode opt="all,list"/>
  <EventList>
    <Event><type>AccessControllerEvent</type>...</Event>
    <Event><type>LocalUserChange</type></Event>
  </EventList>
</SubscribeEventCap>
```

### Addressing format: `<ipAddress>` vs `<hostName>` — verified 2026-08-06

`addressingFormatType` is **not** cosmetic. The device stores the address in a
different element depending on it, and rejects a mismatch:

| addressingFormatType | element to send |
| --- | --- |
| `ipaddress` | `<ipAddress>192.168.1.50</ipAddress>` |
| `hostname`  | `<hostName>mycompany.odoo.com</hostName>` |

Sending a domain inside `<ipAddress>` fails with:

```
statusCode=6  subStatusCode=badXmlContent  errorMsg=ipAddress
```

and the device then stores an **empty host**, so a read-back shows
`https://:443/hikvision/event`. Seen live on a DS-K1T320EFWX pointed at an
Odoo.sh domain. Any cloud-hosted Odoo is reached by domain, so
`action_configure_push` picks the element from the host shape.

### Configuring it — verified 2026-07-28

`PUT /ISAPI/Event/notification/httpHosts/1` with a body containing **only**
`id`, `url`, `protocolType`, `parameterFormatType`, `addressingFormatType`,
`ipAddress`, `portNo`, `httpAuthenticationMethod` succeeds and the device
applies a sensible default subscription (`eventMode: all`, already covering
`AccessControllerEvent`).

**Do not send an explicit `<SubscribeEvent>` block requesting `eventMode:
list`.** On this firmware it demands every child tag under `<Event>` be
present — even empty (`minorAlarm`, `minorException`, `minorOperation`,
`minorEvent`, `pictureURLType`) — or the whole PUT is rejected:

```xml
<statusCode>6</statusCode><statusString>Invalid Content</statusString>
<subStatusCode>MessageParametersLack</subStatusCode><errorMsg>type</errorMsg>
```

Omitting `SubscribeEvent` entirely avoids this and is what the module sends.

**End-to-end proof (2026-07-28):** configured push at
`http://192.168.10.32:8069/hikvision/event/hikvision_test`, then ran a live
Odoo HTTP server. The device immediately began **replaying its entire stored
backlog** through the new push channel — not just new punches. 43 events
arrived as individual POSTs; the receiver produced **31 stored punches and 16
`hr.attendance` rows, identical to the ISAPI-download result for the same
window**, with the 12 door-companion and repeat events correctly rejected as
non-attendance or duplicates. Confirms: dedup logic is transport-agnostic, the
push controller and the ISAPI downloader agree exactly, and a device with
history can be switched to push mode without losing anything.

Current (unconfigured) state — both slots `ipAddress 0.0.0.0`, `portNo 0`:

```xml
<HttpHostNotification>
  <id>1</id><url></url><protocolType>HTTP</protocolType>
  <addressingFormatType>ipaddress</addressingFormatType>
  <ipAddress>0.0.0.0</ipAddress><portNo>0</portNo>
  <httpAuthenticationMethod>none</httpAuthenticationMethod>
</HttpHostNotification>
```

The device then POSTs `multipart/form-data` to that URL per event: an XML or JSON
`EventNotificationAlert` part, optionally plus a JPEG part. Handle **both**
payload formats — it varies by firmware.

---

## ISUP — not usable from Python

`ISUP5.0` / `ISUP4.0` on TCP **7660** is a proprietary **binary** protocol. It is
configurable only from the device web UI on this firmware — every ISAPI path is
rejected:

```
/ISAPI/System/Network/ISUP                     -> notSupport
/ISAPI/System/Network/ISUP/capabilities        -> notSupport
/ISAPI/AccessControl/Configuration/isupCfg     -> notSupport
/ISAPI/Security/ISUP/capabilities              -> notSupport
```

Implementing an ISUP server requires Hikvision's closed-source
`libhcnetsdk.so` + `libHCISUPACS.so` via `ctypes`, under licence. Not viable for
an Apps Store module. **Use HTTP Host Notification instead** — same push
architecture, open protocol.

---

## Reference module

`/home/odoo-dbsl/Downloads/hikvision_odoo_integration-18.0.1.0.0` (Cybrosys,
AGPL-3, Odoo 18) is polling-only and uses exactly seven endpoints:
`System/deviceInfo`, `System/time`, `AccessControl/AcsEvent`,
`UserInfo/Search|Record|Modify|Delete`. It has **no push support** and depends on
OCA `queue_job`. Useful as a sanity check on request shapes; not as an
architecture. Note the licence differs from this module's OPL-1 — do not copy its
code.
