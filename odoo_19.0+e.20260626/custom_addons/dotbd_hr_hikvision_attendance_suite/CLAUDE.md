# CLAUDE.md — dotbd_hr_hikvision_attendance_suite

Odoo 19 attendance + payroll suite dedicated to **Hikvision** access-control
terminals. Forked from `dotbd_hr_zk_attendance_suite` on 2026-07-27.

Read [PLAN.md](PLAN.md) for the architecture, [TODO.md](TODO.md) for current
state, and [docs/ISAPI_REFERENCE.md](docs/ISAPI_REFERENCE.md) for endpoints.
**Keep all three updated as work lands** — that is the point of them.

---

## Non-negotiables

1. **Verify against the real device before claiming an endpoint works.**
   Test unit: `192.168.10.89`, `admin` / `tiger2026`, port 80, DS-K1T320EFWX,
   firmware V3.9.50 build 260130 (upgraded 2026-07-28 from V3.5.2 build 240401
   — every load-bearing behaviour was re-verified after the jump, see
   docs/ISAPI_REFERENCE.md). Never write ISAPI code from memory or from documentation
   alone — probe with `curl --digest` first and paste the real response into
   `docs/ISAPI_REFERENCE.md`. Mark anything unprobed as *documented*, not
   *verified*.

2. **A HTTP 200 from Hikvision is not success.** Errors come back 200 with a
   `statusCode` / `subStatusCode` / `errorMsg` body. Every call must inspect the
   body.

3. **Never assume the device clock matches Odoo.** The test unit ships at
   `CST-8:00:00` while the site is UTC+6. Event timestamps carry an offset —
   parse it. A silent two-hour shift on every punch is the worst possible bug
   here.

4. **`employeeNo` is a 1–32 character string.** Never cast to int.

5. **Dedupe events on `(device_id, serialNo)`**, never on timestamp. `serialNo`
   is monotonic per device and is the reliable idempotency key.

6. **Pagination is mandatory.** `maxResults` is capped at 30 for both `AcsEvent`
   and `UserInfo/Search`. Loop while `responseStatusStrg == "MORE"`.

7. **QWeb report `template_id` ≤ 20 characters.** Report models become
   `report_dotbd_hr_hikvision_attendance_suite_<template_id>`; the prefix is 43
   chars against Postgres' 63-char identifier limit. This already forced
   `report_review_history` → `review_history`.

8. **Do not copy code from the Cybrosys reference module.** It is AGPL-3; this
   module is OPL-1. Read it for request shapes only.

---

## Architecture

Three connection modes, mirroring the ZK suite:

| Mode | Direction | Transport |
| --- | --- | --- |
| `isapi` | Odoo → device | HTTP Digest, port 80 (pyzk equivalent) |
| `push` | device → Odoo | ISAPI HTTP Host Notification (ADMS equivalent) |
| `hybrid` | both | push for live events, ISAPI for backfill and control |

**ISUP is deliberately not implemented.** It is a proprietary binary protocol on
TCP 7660, unreachable via ISAPI on this firmware, and needs Hikvision's
closed-source SDK. If asked to add it, say no and point at PLAN.md §1. The device
form carries a read-only note explaining this to users.

Everything above the device layer — attendance pairing, roster, anomaly
detection, late penalties, reporting, dashboards, the native payroll engine — is
device-agnostic and inherited working. **Do not refactor it while porting the
device layer.**

---

## Legacy ZK code — removed in Phase 7

All pyzk/ADMS transport code is gone: no `ZK(` call sites, no `/iclock/*`
routes, no `adms.device.command` command queue, no template-file wizards.
`requirements.txt` no longer lists `pyzk2`. The device layer is 100% ISAPI.

## Cross-module hazard with `dotbd_hr_zk_attendance_suite`

This module and its ZK sibling still share ~48 model names — only models
explicitly branded "zk" were renamed during the Phase 0 fork
(`biometric.device.details`, `biometric.device.log`, `daily.attendance`, the
entire `dotbd.*` payroll engine and more were never renamed). Odoo merges
same-named model classes from different addons into one at registry-build
time, so installing both in the same database would silently splice ZK and
Hikvision code onto shared tables.

**Both modules' `hooks.py` now refuse to install while the other is present**
(`pre_init_hook` → `_check_no_conflicting_module`), verified live in both
install orders. This is a stopgap, not a fix — the correct long-term solution
is a full model rename, listed as an open TODO item. Do not remove the guard
without doing that rename first.

---

## Environment

```bash
# PostgreSQL (the repo's pg-start.sh has a stale path — start it directly)
/usr/lib/postgresql/18/bin/pg_ctl -D /home/odoo-dbsl/Downloads/odoo/pgdata \
    -l /home/odoo-dbsl/Downloads/odoo/pgdata/server.log -o "-p 5432" start

# Install into a scratch DB
createdb -h /tmp -U odoo hikvision_test
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/odoo-19.0.post20260626
../venv/bin/python -m odoo -d hikvision_test --db_host=/tmp --db_user=odoo \
    --data-dir=../data-dir --addons-path=<scratch-addons>,./odoo/addons \
    -i dotbd_hr_hikvision_attendance_suite \
    --stop-after-init --log-level=warn --without-demo=1 --max-cron-threads=0
```

- There is no `odoo-bin`; run `python -m odoo` **from the source root**.
- Odoo aborts scanning an addons dir if any subfolder name is not a valid Python
  identifier (e.g. a leftover `... copy` folder) → `Invalid module name`. For
  tests, symlink just this module into a scratch addons dir.
- `odoo.conf` sets `logfile`, so test output is silent unless you pass
  `--logfile=/dev/stdout`. Piping through `grep`/`tail` masks Odoo's exit code —
  check module state in `ir_module_module` instead.

---

## Odoo 19 gotchas that bite in this module

- `ir.actions.report` groups field is `group_ids`, not `groups_id`
- List views are `<list>`, not `<tree>`
- SQL constraints via `models.Constraint`, not `_sql_constraints`
- HR personal fields (`identification_id`, `marital`, `sex`, `private_*`) are
  delegated from `hr.version`
- Bump the manifest version when adding a stored field, or Odoo.sh crashes with
  `UndefinedColumn`

---

## Working style

- Probe first, code second. Paste real responses into the reference doc.
- Prefer capability-gated UI over deleting features — this module must span the
  whole Hikvision range, not just DS-K1T320EFWX.
- Log the first raw payload per device to `biometric.device.log`; firmware
  variation is the main source of field surprises.
- Update PLAN/TODO in the same change that implements the work.
