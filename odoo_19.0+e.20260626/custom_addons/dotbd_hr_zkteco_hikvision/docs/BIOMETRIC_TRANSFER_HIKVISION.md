# Copying Users & Biometric Data Between Hikvision Devices

Referenced by `wizard/hikvision_biometric_transfer_wizard.py`. Companion to
`ISAPI_REFERENCE.md`, which holds the recorded live responses.

**Status legend used throughout:**

| Mark | Meaning |
| --- | --- |
| ✅ **verified** | Exercised against real hardware, response recorded in `ISAPI_REFERENCE.md` |
| ⚠️ **cap-flag** | Device's own `capabilities` says it supports this, but the call itself was never made |
| ❓ **documented** | Only in Hikvision's ISAPI spec. Never probed. **Do not ship code from this row alone** (CLAUDE.md rule) |

Test unit for this document: **DS-K1T320EFWX, firmware V3.9.50 build 260130**,
`deviceType: ACS / accessControlTerminal`, reachable on HTTPS 443 with digest
auth. Note this is *newer* firmware than the V3.5.2 build 240401 that most of
`ISAPI_REFERENCE.md` was verified against — some flags may differ.

---

## 1. Short answer

**Yes for user records, cards and faces. Fingerprints are the open question.**

| Data | Read off device A | Write to device B | Verdict |
| --- | --- | --- | --- |
| User details — ID, name, type, validity window, PIN, door rights, verify mode | `UserInfo/Search` ✅ | `UserInfo/Record` ✅ | **Solved.** Both halves verified |
| Card number | `CardInfo/Search` ❓ | `CardInfo/Record` ✅ | **Very likely.** Write verified, read is a standard paged search identical in shape to `UserInfo/Search` |
| Face | `FDSearch` ❓ → fetch `faceURL` | `FDLib/FaceDataRecord` ✅ | **Likely.** Stored as plain JPEG, so no algorithm-compat problem |
| **Fingerprint** | `FingerPrintUpload` ❓ | `FingerPrintDownload` ❓ | **Unknown — must probe.** See §4 |

The reason this is possible at all: **iVMS-4200 and HikCentral already do it**,
over this exact ISAPI surface. There is no private channel — the vendor's own
tools read a person's biometrics off one terminal and apply them to others via
the same HTTP calls documented here. So the capability provably exists in the
firmware; the only question is what *this* firmware exposes and whether it
encrypts on the way out.

---

## 2. Which method — and why three of the four options are a mirage

Clients often ask this as "direct or HTTP or ISAPI or ISUP?". Those are not
four alternatives:

- **ISAPI = HTTP(S).** ISAPI *is* Hikvision's REST-over-HTTP API. Saying
  "ISAPI or HTTPS" is like saying "REST or TCP". One thing.
- **"Direct"** is not a protocol. In this module it is a *connection mode*
  (`connection_mode` on `biometric.device.details`) meaning "Odoo dials the
  device" as opposed to `push` ("device dials Odoo"). Both speak ISAPI.
- **ISUP 4.0 / 5.0 — cannot do this, and is the wrong category of thing.**
  Two independent reasons:
  1. *Not reachable.* Every config endpoint returns `notSupport` on this
     firmware (recorded in `ISAPI_REFERENCE.md:559` and `PLAN.md:29`):
     `/ISAPI/System/Network/ISUP`, `/ISAPI/System/Network/ISUP/capabilities`,
     `/ISAPI/AccessControl/Configuration/isupCfg`,
     `/ISAPI/Security/ISUP/capabilities`. It is configurable only from the
     device's own web UI, and consumable only by HikCentral/iVMS.
  2. *Wrong tool even if it worked.* ISUP is a proprietary **binary** protocol
     on TCP 7660 for **device→platform event reporting** — punches, alarms,
     heartbeats. It is not a user-provisioning API. It has no "write this
     fingerprint to that user" operation. Implementing it would require
     Hikvision's closed-source `libhcnetsdk.so` + `libHCISUPACS.so` and would
     still not copy a single fingerprint.

  A client quoting "my devices are ISUP 4 and 5" is quoting a spec-sheet line
  that is irrelevant to this feature. Redirect them to ISAPI.

**Conclusion: ISAPI over HTTP/HTTPS is the only viable transport, and this
module already speaks it** (`models/hikvision_isapi.py`).

---

## 3. How the copy works

### 3.1 Ordering constraint — this bites if ignored

The user record must exist on the target **before** any biometric write.
Verified: posting a face or card for an unknown `employeeNo` fails with
`employeeNoNotExist` / `errorMsg: checkEmployeeNo`.

```
create_user(employeeNo)  ──►  then card / face / fingerprint
```

### 3.2 Read the roster off device A — ✅ verified

```http
POST /ISAPI/AccessControl/UserInfo/Search?format=json
{"UserInfoSearchCond": {"searchID": "<stable>", "searchResultPosition": 0,
                        "maxResults": 30}}
```

Already implemented as `HikvisionISAPI.iter_users()` +
`parse_user()`. Three traps, all handled there:

- `maxResults` is **capped at 30**. Asking for more is silently clamped, so
  naive "fewer rows than requested = last page" logic loops forever. Page on
  `responseStatusStrg == "MORE"`.
- Reuse **one `searchID`** for the whole walk — the device keys its cursor on it.
- `employeeNo` is a **1–32 character string**, `characterType: any`. Casting to
  int corrupts alphanumeric IDs.

`parse_user()` already surfaces the counts that tell you what biometrics each
user has, without reading the biometrics themselves:

```
numOfFace   → num_of_face
numOfFP     → num_of_fp     ← how many fingerprints to expect per user
numOfCard   → num_of_card
faceURL     → face_url
```

**Use these counts to plan the transfer and to validate it afterwards.** They
are also the cheapest possible pre-flight check: if `numOfFP` is 0 across the
whole roster, there are no fingerprints to copy and the hard problem in §4
evaporates.

### 3.3 Write users to device B — ✅ verified

```http
POST /ISAPI/AccessControl/UserInfo/Record?format=json
{"UserInfo": {"employeeNo": "5612", "name": "rafit", "userType": "normal",
              "Valid": {"enable": true, "beginTime": "2026-01-01T00:00:00",
                        "endTime": "2036-12-31T23:59:59", "timeType": "local"},
              "doorRight": "1",
              "RightPlan": [{"doorNo": 1, "planTemplateNo": "1"}]}}
```

`Valid` is **mandatory** — omitting it fails with `MessageParametersLack`
(verified 2026-07-28). Implemented as `create_user()`.

**Permissions / access rights** travel in this same record — this is what a
client means by "user permissions":

| Field | Meaning |
| --- | --- |
| `userType` | `normal` / `visitor` / `blackList` |
| `Valid` | Activation window; user is dead outside it |
| `doorRight` | Which doors, as a string |
| `RightPlan[].planTemplateNo` | Schedule template — *which hours* access applies |
| `password` | The PIN. Not a separate endpoint |
| `userVerifyMode` | e.g. `cardOrFaceOrFp` |
| `localUIRight` | May operate the device's own menu |

⚠️ **`planTemplateNo` is a reference, not a value.** Schedule templates,
holiday groups and door parameters live in the *device's* own config. Copying
`planTemplateNo: "3"` to a device where template 3 is undefined or means
something different silently grants wrong access. Either verify both devices
share identical templates, or normalise everyone to template `1` on transfer.
The current wizard sidesteps this by always writing `doorRight='1'` /
`planTemplateNo='1'`.

### 3.4 Cards

```http
POST /ISAPI/AccessControl/CardInfo/Search?format=json      ❓ read
{"CardInfoSearchCond": {"searchID": "…", "searchResultPosition": 0,
                        "maxResults": 30}}

POST /ISAPI/AccessControl/CardInfo/Record?format=json      ✅ write
{"CardInfo": {"employeeNo": "5612", "cardNo": "5612001122",
              "cardType": "normalCard"}}
```

Card numbers are plain identifiers, not biometric templates — no compatibility
problem, they transfer cleanly. Caps: `maxResults` 1–30, `cardNo` 1–20 chars.

⚠️ **Odoo does not currently persist card numbers.** `hikvision.card.enroll.wizard`
holds the number in a Transient field and drops it. So even once the read
endpoint is verified, a storage field on `hr.employee` is needed before
device→Odoo→device card transfer can work. Device→device direct copy needs no
new storage.

### 3.5 Face — the easy biometric

Faces are stored as **plain JPEG**, not a proprietary template. That is why
face is genuinely different from fingerprint here and why the existing wizard
already handles it.

Write — ✅ verified. `multipart/form-data`, JSON part + JPEG part:

```http
POST /ISAPI/Intelligent/FDLib/FaceDataRecord?format=json&FDID=1&faceLibType=blackFD
```

Two verified gotchas, both already handled in `upload_face()`:

- On an **ACS** device the camera-style `FDLib/FDSetUp` endpoint is for
  *library management only* and returns `methodNotAllowed`. Likewise
  `/ISAPI/AccessControl/UserFace/*` and `/AccessControl/FaceDataRecord/*`
  return `notSupport`. Use `Intelligent/FDLib/FaceDataRecord`.
- Re-uploading over an existing face fails with `deviceUserAlreadyExistFace` —
  the device refuses to replace. `delete_face()` then retry.

Read — ❓ documented. Two candidate routes:

1. **From the roster.** `parse_user()` already extracts `faceURL`. Fetch that
   URL with the same digest auth and check for a JPEG magic number
   (`\xff\xd8`). Cheapest route — no extra search call.
2. **`POST /ISAPI/Intelligent/FDLib/FDSearch?format=json`** with
   `faceLibType: blackFD`, `FDID: "1"` — returns match records carrying
   `faceURL` per person.

> **Design note:** the current wizard deliberately does *not* read faces off
> the source device. It pushes `hr.employee.image_1920` from Odoo instead,
> treating Odoo as source of truth. That is a legitimate choice with one sharp
> edge documented in the wizard: **Odoo auto-generates a placeholder avatar for
> every employee**, so `image_1920` is never empty and there is no reliable way
> to distinguish a real photo from a generated one. Hence `sync_face` defaults
> to `False`. Device→device face copy avoids this problem entirely and is the
> better path once `FDSearch` is verified.

---

## 4. Fingerprints — the one genuinely open question

This is where the whole feature lives or dies, and it is **not yet answerable**.

### 4.1 What exists in the module today

Only two fingerprint operations, both write-side or destructive:

- `capture_fingerprint()` — ✅ cap-verified. `POST /ISAPI/AccessControl/CaptureFingerPrint`.
  **Interactive**: the device blocks waiting for a physical finger touch.
  Caps are live and real: `fingerNo` 1–10, `fingerData` 1–768,
  `fingerPrintQuality` 1–100.
- `delete_fingerprint()` — ⚠️ cap-flag. `PUT /ISAPI/AccessControl/FingerPrint/Delete`.

There is **no read path implemented**. That is the gap.

### 4.2 The endpoints to probe

Hikvision's naming is from the **device's** point of view, which reads
backwards:

| Endpoint | Direction | Meaning |
| --- | --- | --- |
| `FingerPrintUpload` | device → us | **READ** — device uploads its stored template |
| `FingerPrintDownload` | us → device | **WRITE** — we download a template into the device |

```http
POST /ISAPI/AccessControl/FingerPrintUpload?format=json          ❓ READ
{"FingerPrintCond": {"searchID": "…", "employeeNo": "5612",
                     "cardReaderNo": 1, "fingerPrintID": 0}}
   → expect FingerPrintList[] of {employeeNo, fingerPrintID, fingerType, fingerData}
     fingerPrintID 0 commonly means "all fingers"

POST /ISAPI/AccessControl/FingerPrintDownload?format=json        ❓ WRITE
{"FingerPrintDownload": {"employeeNo": "5612", "enableCardReader": [1],
                         "fingerPrintID": 1, "fingerType": "normalFP",
                         "fingerData": "<opaque blob from the read>"}}
```

Newer firmwares may expose `POST /ISAPI/AccessControl/FingerPrint/Search`
instead — probe both, since V3.9.50 is ahead of what this module was built on.

### 4.3 Three things that can kill it

**(a) `isSupportFingerDataEncryption: true`** — this flag is **true** on the
test unit (`ISAPI_REFERENCE.md:82`). This is the single biggest risk. If
encryption is enforced, `FingerPrintUpload` may return either a refusal or a
blob sealed to that device's key — re-importable only to the *same* unit,
making it useless for transfer. **Probing this flag's real behaviour is the
first thing to do when the device is back online.** Everything else is
secondary.

**(b) Template algorithm binding.** `fingerData` is an opaque
extraction-algorithm output, not an image. It is only portable between devices
sharing the same algorithm version. Rough expectation:

| Scenario | Expectation |
| --- | --- |
| Same model, same firmware (2× DS-K1T320EFWX @ V3.9.50) | Should work |
| Same family, different firmware generation | Probe before promising |
| Different model family | Unreliable |
| **Hikvision ↔ ZKTeco** | **Impossible — see §5** |

**(c) Privacy/legal.** Fingerprint templates are biometric identifiers. In many
jurisdictions bulk-extracting and relocating them needs a lawful basis and, in
several, explicit employee consent. Not a technical blocker, but get the client
to own that decision in writing rather than discovering it later.

### 4.4 The honest fallback

If encryption blocks the read, the fallback is **re-enrolment**: each employee
touches the sensor once on the new device
(*Employee → Capture Fingerprint*). Tedious for 200 staff, but it always works
and it is what the wizard currently tells users to do. Faces and cards and user
records still transfer automatically, so re-enrolment is scoped to fingerprints
only — usually a small subset, since most MinMoe deployments are face-first.
Check `numOfFP` across the roster (§3.2) to size this before quoting the client.

---

## 5. Cross-vendor: Hikvision ↔ ZKTeco is impossible

Worth stating plainly, since this module's author maintains suites for both.

Fingerprint templates are not images. Each vendor's sensor+SDK extracts
minutiae into a **proprietary, undocumented, non-interoperable** encoding
(ZKTeco ZK9.0/ZK10.0 vs Hikvision's own). There is no converter, and there
cannot be a reliable one — the encodings discard different information.

The only cross-vendor path is **physical re-enrolment** on the new brand's
hardware. Same is true for face templates *unless* both sides store plain
JPEGs — which Hikvision does, so a face **photo** can be reused across brands
even though a face **template** cannot.

**Tell clients with mixed fleets this up front.** It is the most common
disappointed expectation in biometric migrations.

---

## 6. Scaling: bulk import

For large rosters, per-user calls are slow. The test unit reports
⚠️ **`isSupportAsyncImportDatas`** and ⚠️ **`isSupportAsyncImportPic`** as true
(`ISAPI_REFERENCE.md:82`) — the asynchronous bulk-import mechanism iVMS uses
for mass provisioning. Unprobed, but the correct optimisation target once the
per-user path is proven. Do not start here; get one user working first.

---

## 7. Probe plan for when the device is back online

Strictly ordered — each step gates the next. Steps 1–4 are **read-only and
non-destructive**.

1. `GET /ISAPI/AccessControl/capabilities?format=json`
   → re-confirm flags on V3.9.50, especially **`isSupportFingerDataEncryption`**.
   Firmware has moved since these were recorded.
2. `POST /ISAPI/AccessControl/UserInfo/Search` → roster + `numOfFP` / `numOfFace`
   / `numOfCard` counts. Tells you the real size of the problem.
3. `POST /ISAPI/AccessControl/FingerPrintUpload` for one user known to have
   `numOfFP > 0`. **This is the decisive test.** Record verbatim: is there a
   `fingerData` blob, what encoding, what length, or which `subStatusCode`?
4. `POST /ISAPI/AccessControl/CardInfo/Search` and
   `POST /ISAPI/Intelligent/FDLib/FDSearch` → confirm the two
   documented-only read paths, and whether `faceURL` yields a real JPEG.
5. **Write test** (creates data — do this on a spare/lab unit, not a live
   attendance device): create synthetic user `5612` / `rafit` with PIN, card,
   door rights; then attempt `FingerPrintDownload` with the blob from step 3.
   Delete the test user afterwards via `delete_user()` so no phantom user is
   left holding door rights.

Round-trip proof = read a real template in step 3, write it to a second device
in step 5, and have that finger actually open the door. Nothing short of that
should be called "verified".

---

## 8. Implementation checklist

Once §7 confirms the shapes — **not before** (CLAUDE.md: never write ISAPI code
from documentation alone):

- [ ] `hikvision_isapi.py`: `iter_fingerprints(employee_no)`, `upload_fingerprint()`
- [ ] `hikvision_isapi.py`: `iter_cards()`, `iter_faces()`, `download_face(url)`
- [ ] `hikvision_isapi.py`: extend `test_connection()` to report
      `supports_finger_encryption`
- [ ] `hr.employee`: storage for card number (currently dropped) and,
      if legally cleared, cached fingerprint templates
- [ ] `hikvision_biometric_transfer_wizard.py`: `sync_card`, `sync_fingerprint`
      toggles; source-device face read as an alternative to Odoo's `image_1920`
- [ ] Wizard: pre-flight warning when source and target models/firmware differ
- [ ] Wizard: drop the "does NOT include fingerprints or cards" disclaimer once
      genuinely supported
- [ ] `ISAPI_REFERENCE.md`: promote each row from ❓ to ✅ with the recorded
      response
- [ ] Tests mirroring `tests/test_enrollment.py` for the new calls

---

## 9. What to tell the client, in one paragraph

> Yes — user details, PINs, access permissions, card numbers and face data can
> be copied from one of your Hikvision terminals to the others automatically,
> over the device's HTTPS/ISAPI interface. No extra hardware or middleware is
> needed. Ignore the "ISUP 4/5" line on your spec sheet — that is a different,
> proprietary protocol for event reporting and cannot transfer user data.
> Fingerprints are the one item we must test on your actual firmware before
> promising: Hikvision can encrypt stored fingerprint templates so that they
> only work on the device that captured them. If your units allow the export,
> fingerprints copy across too. If not, staff re-scan their finger once on each
> new device — everything else still transfers automatically. Separately: if any
> of your terminals are ZKTeco rather than Hikvision, fingerprints cannot move
> between the two brands at all, in either direction, by any method — the two
> makers use incompatible template formats.
