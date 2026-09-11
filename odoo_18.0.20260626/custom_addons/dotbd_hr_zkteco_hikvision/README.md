# ZKTeco + Hikvision Biometric HR Attendance Suite and Payroll

Odoo 19 module running **both** ZKTeco and Hikvision biometric terminals from
one database, one attendance pipeline and one payroll engine.

- **Technical name:** `dotbd_hr_zkteco_hikvision`
- **Version:** `19.0.1.0.0`
- **License:** OPL-1
- **Author:** Dot BD Solutions Limited

---

## Why this module exists

`dotbd_hr_zk_attendance_suite` (ZKTeco) and
`dotbd_hr_hikvision_attendance_suite` (Hikvision) were built from the same
codebase and still share 36 model names. Each refuses to install while the
other is present, because Odoo would merge the same-named model classes into
shared tables. A customer with both brands of hardware therefore had to run
two databases and reconcile payroll by hand.

This module is the **de-duplicated merge** of the two: it owns a single copy
of every shared model, adds a `vendor` field to `biometric.device.details`,
and dispatches every transport-level method on it. It does **not** depend on
either source module — depending on both would reproduce the exact collision
the guards exist to prevent, one level up. See [PLAN.md](PLAN.md).

> **Do not install alongside either standalone module.** `hooks.py` refuses,
> for the same reason those two refuse each other.

Both standalone modules remain on sale as individual products for
single-vendor sites — this module does not replace them, it is a third
option for sites that genuinely run both brands. Pick one of the three per
database:

| Module | For | Price |
| --- | --- | --- |
| `dotbd_hr_zk_attendance_suite` | ZKTeco hardware only | $69.99 |
| `dotbd_hr_hikvision_attendance_suite` | Hikvision hardware only | $54.99 |
| `dotbd_hr_zkteco_hikvision` (this one) | Both brands in one database | $299 |

Because all three ship near-identical copies of the shared attendance and
payroll code, **a fix in one needs checking against the other two** — run
`tools/merge_audit/model_diff.py` and `class_attr_diff.py` after any change
upstream; they report divergence in both directions.

---

## Documentation

| File | What it covers |
| --- | --- |
| [PLAN.md](PLAN.md) | Architecture, the collision inventory, and why each merge decision was made |
| [TODO.md](TODO.md) | Phase-by-phase state, including what was deliberately left out |
| [CLAUDE.md](CLAUDE.md) | Non-negotiable rules for anyone changing this module |
| [AGENTS.md](AGENTS.md) | Working agreement, definition of done for a phase |
| [docs/BIOMETRIC_TRANSFER.md](docs/BIOMETRIC_TRANSFER.md) | Copying users between devices — start here |
| [docs/BIOMETRIC_TRANSFER_ZKTECO.md](docs/BIOMETRIC_TRANSFER_ZKTECO.md) | ZKTeco fingerprint transfer, including the algorithm-version trap |
| [docs/BIOMETRIC_TRANSFER_HIKVISION.md](docs/BIOMETRIC_TRANSFER_HIKVISION.md) | Hikvision user/card/face transfer over ISAPI |
| [docs/ISAPI_REFERENCE.md](docs/ISAPI_REFERENCE.md) | Hikvision endpoints, verified against a live DS-K1T320EFWX |

---

## Installation

```bash
pip install XlsxWriter pytz requests pyzk2
```

`requirements.txt` lists all four, so `run-odoo.sh` installs them
automatically. `pyzk2` is only needed for the ZKTeco Direct (TCP 4370)
transport — ADMS/cloud mode and the entire Hikvision side work without it,
and its absence produces a clear log line rather than a crash. Note the code
accepts either the original `pyzk` (imports as `zk`) or the maintained
`pyzk2` fork.

1. Copy the folder into your `addons_path`.
2. Update the apps list.
3. Install **ZKTeco + Hikvision Biometric HR Attendance Suite and Payroll**.

### Dependencies

| Kind | Value |
| --- | --- |
| Odoo modules | `base_setup`, `hr_attendance`, `hr_holidays` |
| Python (required) | `xlsxwriter`, `pytz`, `requests` |
| Python | `pyzk2` (or `pyzk`) — ZKTeco direct-TCP transport only |
| Odoo (optional) | `hr_payroll_community` — wired up by `post_init_hook` if present |

Without `pyzk`, ZKTeco ADMS (cloud) mode and the whole Hikvision side still
work; only the ZKTeco direct-TCP path is unavailable, and it says so rather
than crashing.

---

## Connection modes

| Mode | ZKTeco | Hikvision |
| --- | --- | --- |
| `direct` | pyzk over TCP 4370 — Odoo dials the device | ISAPI over HTTP/HTTPS — Odoo dials the device |
| `adms` | Device dials Odoo (`/iclock/*`), commands queued | *(not applicable — constraint blocks it)* |
| `push` | *(not applicable — constraint blocks it)* | HTTP Host Notification (`/hikvision/event`) — device dials Odoo |
| `hybrid` | Push for attendance + direct for hardware control | Push for attendance + ISAPI for enrolment/door |

`connection_mode` is a single Selection shared by both vendors, so an
`@api.constrains` — not a domain — is what keeps a ZKTeco device out of
`push` and a Hikvision device out of `adms`.

---

## Tests

```bash
python -m odoo -d <db> -u dotbd_hr_zkteco_hikvision --test-enable \
    --test-tags /dotbd_hr_zkteco_hikvision --stop-after-init
```

179 tests. The Hikvision ISAPI/push/enrolment suites came over from the
Hikvision source module (with `vendor: 'hikvision'` added to every device
fixture, since this module defaults to ZKTeco);
`tests/test_vendor_dispatch.py` is new and covers the behaviour that only
exists because of the merge — vendor defaults, vendor dispatch, the
cross-vendor guards, per-vendor enrolment, and the `daily.attendance` UNION
where both vendors deliberately meet.

---

## Verified on real hardware

Both vendors were tested live from one database (2026-08-21):

| Vendor | Device | Transport |
| --- | --- | --- |
| ZKTeco | F18, firmware Ver 6.60, ZMM210_TFT | pyzk over TCP 4370 (Direct) |
| Hikvision | DS-K1T320EFWX, firmware V3.9.50 | ISAPI over HTTPS 443, digest auth (Direct) |

Test Connection, device info, user import and attendance download all
dispatch to the right transport from the same buttons on the same model.

### One thing to know before you add a second brand

An employee has **one** `Device User ID` (`device_id_num`), and it is unique
per company. Two terminals numbered independently will eventually claim the
same ID for two different people — this happened in the live test above
(ZKTeco user 12 and Hikvision employeeNo 12 were different people).

**The module resolves this — no hardware renumbering, no re-enrolling
biometrics.** A `biometric.device.enrollment` model records, per device, what
one ID means; a colliding user imports as a separate employee mapped to that
device only, and a user already deleted from the device (so the importer
can't see them) can be mapped by hand under **Biometric Devices → Device User
Mapping**. The ordinary case — one person, one ID, every device — needs no
mapping at all, so nothing changes for a single-vendor site.

Verified on the live devices above: after mapping, a full re-download stored
**all 378 Hikvision punches against the correct person**, kabir included.
See [docs/BIOMETRIC_TRANSFER.md](docs/BIOMETRIC_TRANSFER.md).

---

## Migrating from a standalone module

See `migrations/19.0.1.0.0/pre-migrate.py`. Switching an existing
single-vendor database over is **not** a plain module swap — read that
script's docstring before attempting it on live data.
