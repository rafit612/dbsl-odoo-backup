# Copy Users & Fingerprints Between Devices

Move enrolled users and their fingerprint templates from one ZKTeco device to
another without re-enrolling anybody — useful when you add a second entrance,
swap a failed unit, or open a new branch.

Available on **Odoo 17, 18 and 19**.

---

## Read this first — the honest limitation

**A fingerprint template is not a universal file format.** It belongs to the
matching algorithm of the reader that captured it. A template captured on a
**ZKFinger v10** device is normally **not readable by a v9** device, and vice
versa.

The uncomfortable part is *how* it fails: the target device will usually
**accept the upload without any error message**, and then simply never
recognise the finger. There is no exception, no red text — it just silently
does not work until somebody complains they cannot clock in.

Because of that, this tool:

- compares both devices **before** writing anything,
- shows a **red "Not recommended"** panel when the fingerprint algorithm
  versions differ,
- shows an **amber** panel when it cannot verify (e.g. version unknown),
- and still lets you proceed, because sometimes it does work and only you can
  decide.

**It cannot repair a genuine incompatibility.** No Odoo module can.

> **Safest configuration:** same device model, same firmware, same fingerprint
> algorithm version.
>
> **Always test a few employees on the target device before relying on it for
> live attendance.** Testing on the device is the only way to be certain.

---

## What transfers, and what does not

| Data | Transfers? | Notes |
|---|---|---|
| Fingerprint templates | ✅ Yes | Only when the fingerprint algorithm matches |
| User record (PIN + name) | ✅ Yes | Created on the target if missing |
| **Face templates** | ❌ **No** | Not portable between devices |
| **Palm templates** | ❌ **No** | Not portable between devices |
| Passwords | ❌ No | Not handled by this tool |
| RFID card numbers | ❌ No | Not handled by this tool |
| Attendance history | ❌ No | Never touched — this only writes users/templates |

Employees enrolled by **face or palm must re-enrol** on the new device. That is
a hardware/vendor limitation, not an Odoo one.

---

## How to use it

### Step 0 — Set the ZK Device User ID

Employees are matched on **ZK Device User ID** (`device_id_num`) on the employee
record. Anyone without it is **skipped** — and named explicitly in the result
message, so nothing fails silently.

### Step 1 — Pull fingerprints from the source device

Open the **source** device → **Pull Fingerprints to Database**.

This reads the templates off the device and stores them in Odoo
(`biometric.fp.template`). Storing them in Odoo first means:

- both devices never need to be online at the same time,
- you can restore onto a replacement unit later,
- you can repeat a transfer without re-reading the source.

> Only needed for **Direct / Hybrid** devices. A **Cloud (ADMS)** device pushes
> its templates to Odoo automatically, so this button is not applicable there.

### Step 2 — Copy to the target device

**Copy Users to Another Device** (on the device form, or
*Biometric Devices → Copy Users Between Devices*).

Choose:

| Field | Meaning |
|---|---|
| **Source Device** | Where the templates were enrolled |
| **Target Device** | Where they should be written |
| **Employees** | Leave **empty** to send everyone who has stored templates |
| **Create User on Target if Missing** | Usually keep ON — a device refuses templates for a PIN it does not know |
| **Overwrite Existing Fingerprints** | Replace templates already on the target for the same finger |

The wizard shows how many employees/templates it found and the compatibility
verdict. **Read the panel before confirming.**

### Step 3 — Test on the device

Ask a few of the transferred employees to actually place their finger on the
target device. Do not skip this.

---

## User ID conflict check (before writing)

Odoo matches employees to device users by **ZK Device User ID**. If the target
device already has a *different person* on that ID, sending fingerprints as-is
would attach them to the wrong employee. So the wizard checks first.

Click **Check Target Device for User ID Conflicts**. For each employee it
reports one of:

| Result | Meaning |
|---|---|
| user ID free | Nothing there — safe |
| already enrolled under the same name | Same person; treated as normal, not a conflict |
| **CONFLICT** | ID belongs to somebody else on the target |

### Resolving a conflict

| Option | Effect |
|---|---|
| **Skip this employee** *(default)* | Leaves them out. Safest. |
| **Give a new user ID** | Assigns a free ID (pre-filled with the first free one, editable). ⚠️ **This changes the employee's ZK Device User ID everywhere** — re-sync them on the source device too, or their punches there stop matching. |
| **Overwrite the user on the target** | Replaces the other person's record. Only if that record is stale. |

**Auto-assign free IDs to all** resolves every conflict with the next free ID;
**Skip all** returns everything to the safe default.

Name comparison is deliberately loose (case/punctuation-insensitive, prefix
match) because devices truncate names — usually to 24 characters — so an exact
comparison would report false conflicts constantly.

### Cloud (ADMS) targets

A cloud device only talks to the server on its own schedule, so Odoo **cannot
query it on demand**. The wizard says so plainly and lists the user IDs it was
about to use, so you can check them on the device itself. It does not pretend
there are no conflicts.

---

## Connection modes

**Direct / Hybrid (LAN)** — Odoo connects over TCP (port 4370) and writes
immediately. The device is locked (`disable_device`) during the write and always
released afterwards, even if a write fails.

**Cloud (ADMS)** — the device is not directly reachable, so Odoo **queues
commands** (`sync_user`, then `sync_template`). The device applies them on its
next check-in, so **this is not instant**. Track progress in the device's
Commands list.

Requires the `pyzk` (or `pyzk2`) Python library on the Odoo server for the
direct path. If it is missing you get a clear message rather than a crash;
ADMS still works without it.

---

## Technical notes

**`uid` is not the same as `PIN`.** A ZKTeco device stores templates against an
*internal* uid, which is often different from the user's PIN. This module always
reads the device's user list first and resolves the real uid before writing —
including re-reading it after creating a new user, because the device chooses
the uid itself.

Getting this wrong writes fingerprints **onto the wrong employee**, so it is
covered by automated tests.

**Order matters.** The user record is always created/queued *before* templates —
a device rejects templates for a PIN it does not know yet.

**Failures are per-employee.** One employee failing does not abort the batch;
each failure is collected and reported at the end, with the reason.

---

## Troubleshooting

| Message | Cause / fix |
|---|---|
| *"No stored fingerprint templates found for the source device"* | Run **Pull Fingerprints to Database** on the source device first |
| *"… (no numeric device user ID)"* | Set **ZK Device User ID** on that employee |
| *"… template(s) skipped because their device user ID does not match any employee"* | The device has users that no Odoo employee claims — set the field, then pull again |
| *"Neither 'pyzk' nor 'pyzk2' is installed"* | Install `pyzk2` on the server and restart Odoo. Either library works; `requirements.txt` asks for `pyzk2`. (Before v19.0.8.11.16 the wizard only looked for `pyzk` and reported it missing even when `pyzk2` was installed.) |
| Transfer reports success, but the finger is not recognised on the device | Almost certainly a **fingerprint algorithm mismatch** — check the compatibility panel; affected employees must re-enrol |

---

## Testing performed

Verified on **Odoo 17 and 18** (v19 shares the same code):

- compatibility verdicts: mismatched algorithm → *danger*; matching → *ok*;
  unknown version → *warn*; same device on both sides → blocked
- ADMS path queues the correct commands in the correct order
  (`sync_user` before `sync_template`)
- employees without a device ID are skipped **and named** in the result
- face templates are correctly **excluded** from a fingerprint transfer
- **uid ≠ PIN** resolved correctly for existing users, and re-read after
  creating a new user
- device is re-enabled and disconnected even when a write raises
- pull-to-database is idempotent (re-pulling updates, does not duplicate)
- missing `pyzk` produces a friendly error, not a crash
