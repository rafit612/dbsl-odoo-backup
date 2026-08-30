# Copying Users Between Devices — read this first

This module ships **two** device-to-device copy features, one per vendor:

| Wizard | Vendor | Doc |
|---|---|---|
| Copy Users Between Devices (ZKTeco) | ZKTeco | [BIOMETRIC_TRANSFER_ZKTECO.md](BIOMETRIC_TRANSFER_ZKTECO.md) |
| Copy Users Between Devices (Hikvision, Beta) | Hikvision | [BIOMETRIC_TRANSFER_HIKVISION.md](BIOMETRIC_TRANSFER_HIKVISION.md) |

---

## There is no cross-vendor transfer, and there will not be one

You cannot copy users from a ZKTeco device to a Hikvision device, or the
other way round. This is not a missing feature or a roadmap item — the two
sides have nothing compatible to exchange:

- **The biometric data is a different kind of thing.** A ZKTeco fingerprint
  template is a proprietary binary blob produced by that reader's matching
  algorithm (and, as the ZKTeco doc explains, often not even portable between
  two *ZKTeco* devices with different algorithm versions). A Hikvision face
  template is a JPEG the device re-encodes on receipt. Neither device can do
  anything with the other's data.
- **The identity model is different.** ZKTeco has a numeric PIN plus a
  separate internal `uid` the device assigns itself. Hikvision has a
  1–32-character `employeeNo` string. Odoo's `device_id_num` field feeds both,
  but the devices do not agree on what it means.
- **The transports are different.** ZKTeco is pyzk over TCP 4370, or ADMS
  commands queued for the device's next check-in. Hikvision is ISAPI over
  HTTP(S) with digest auth.

A wizard that pretended to bridge those would either silently write garbage or
silently write nothing — the exact failure mode the ZKTeco doc warns about for
fingerprint-algorithm mismatch, but guaranteed rather than occasional.

**This is enforced, not just documented.** Each wizard's device pickers carry a
`domain=[('vendor', '=', ...)]`, and — because a Many2one domain in Odoo is a
UI hint that `create()`/`write()` never checks — each also carries a real
`@api.constrains` that raises `ValidationError` on a cross-vendor pair,
whether it was built through the form, a server action, or an API call.

The same rule applies to the other vendor-specific wizards in this module:

| Wizard | Restricted to |
|---|---|
| `dotbd.biometric.transfer.wizard` | ZKTeco devices |
| `biometric.template.wizard`, `bulk.template.wizard`, `adms.template.wizard` | ZKTeco devices |
| `hikvision.biometric.transfer.wizard` | Hikvision devices |
| `hikvision.card.enroll.wizard`, `hikvision.face.upload.wizard` | Hikvision devices |
| `hikvision.push.config.wizard` | Hikvision devices |

The employee form's enrolment buttons follow the same rule: the ZKTeco block
appears only when a ZKTeco device exists in the database, the Hikvision block
only when a Hikvision device does, and each action's device search is filtered
by vendor before it picks a target.

---

## Before you point a second brand at the same database: check your user IDs

This is the one thing that will bite a mixed-vendor site, and it has nothing
to do with transfer — it is about **identity**.

An employee has **one** `Device User ID` in Odoo (`device_id_num`), it is
**unique per company**, and both vendors match punches on it. A ZKTeco
terminal numbering its users 1, 2, 3… and a Hikvision terminal numbering its
own 1, 2, 3… will therefore eventually claim the same number for two
different people — and nobody coordinates PINs across brands, so this is the
normal case, not an edge case.

Found on live hardware while testing this module: a ZKTeco F18 where user
**12** is *Md Junayed Hasan*, and a Hikvision DS-K1T320EFWX where employeeNo
**12** is *kabir*. Both map to one Odoo employee, so every punch kabir makes
would be recorded against Md Junayed Hasan — silently, and forever.

**The module resolves this, not just detects it.** `hr.employee.device_id_num`
answers "what is this person's ID?", which is only the right question while
one numbering scheme covers every device. Two vendors numbered independently
is the normal case — nobody coordinates PINs across brands — so the module
also has a `biometric.device.enrollment` model recording, per device, what
one ID means:

    (device, device user ID) → employee

**One person, one ID, every device — the ordinary case — needs no mapping row
at all.** Attribution still falls back to `device_id_num` exactly as before,
so nothing has to be migrated and every existing single-vendor database
behaves identically.

**A mapping row exists only for a colliding ID**, and it is created for you:

1. *Importing employees from a device* — any device user whose ID already
   belongs to a *differently-named* person in Odoo is flagged **ID Conflict**
   in the wizard. Tick it anyway and it imports as a **separate** employee,
   mapped to that device only — nothing on the hardware changes, nobody gets
   re-enrolled. The wizard also writes a mapping row for every "Already in
   Odoo" line, so a later rename on either side can never turn a settled
   match back into a guess.
2. *A user already deleted from the device* — the import wizard can only see
   what the device's roster reports right now, so a deleted user's history
   cannot be recovered that way. Add the mapping by hand under **Biometric
   Devices → Device User Mapping**: device, ID, employee. Their already-stored
   punches on the device come through on the next download.

*Attendance download* checks the mapping first, `device_id_num` second. A
punch is only ever dropped when **neither** applies — no mapping, and the
device's own name on the event does not match the `device_id_num` holder — in
which case it is dropped rather than attributed to the wrong person, and the
device log names the person and explains both fixes above.

**Verified on live hardware, not just in tests.** Before any of this existed,
the first download on the user's real ZKTeco F18 + Hikvision DS-K1T320EFWX
put 109 of *rafit*'s punches onto *Hasnat Azam*, 49 of *kabir*'s onto *Md
Junayed Hasan*, and 1 of *md*'s onto *M.KamrulIslam* — silently. After adding
the mapping (via the import wizard for the still-enrolled users, by hand for
the two since deleted from the device), a full re-download stored **all 378
Hikvision punches against the correct person**, with the one genuinely
unmapped ID ("John", enrolled on the device but never imported into Odoo)
still correctly reported as *unmapped* rather than a conflict — and the
ZKTeco side, which needed no mapping at all, was untouched throughout. Name comparison is
deliberately loose (case- and punctuation-insensitive, prefix match) because
devices truncate names — "Md. Monjurul Haque" and "Md Monjurul Haque" are the
same person, and a warning that cries wolf gets clicked through.

**What it cannot do is renumber your hardware for you.** Two fixes, both on
the device:

1. **Best — give each brand a disjoint ID range** before enrolling anybody.
   For example ZKTeco 1–999, Hikvision 1000–1999. Hikvision `employeeNo` is a
   1–32 character *string*, so a letter prefix works too (`H001`, `H002`) and
   is the clearest option. ZKTeco PINs are numeric.
2. **If the collision already exists**, change the ID on one of the two
   devices and re-enrol that person's biometrics under the new ID, then
   import again. Do not edit `device_id_num` in Odoo alone — the device would
   keep sending the old number.

Zero-padding does **not** count as disjoint on the Hikvision side but does on
the ZKTeco side: in the live test above, Hikvision's `007`, `010`, `011`
happened not to collide with ZKTeco's `7`, `10`, `11` because Hikvision
stores the string as typed. Do not rely on that — it depends on how each user
was typed in, not on a rule.

---

## What running both vendors together *does* give you

Mixed-hardware sites get one database, one payroll run, one attendance
dashboard and one set of reports across both vendors' punches — the
`daily.attendance` SQL view UNIONs `zk.machine.attendance` and
`hikvision.machine.attendance`, so downstream everything (payslips, roster
comparison, anomaly detection, the maps, the dashboards) sees a single
attendance stream regardless of which brand of terminal recorded it.

What it does **not** give you is the devices talking to each other.
