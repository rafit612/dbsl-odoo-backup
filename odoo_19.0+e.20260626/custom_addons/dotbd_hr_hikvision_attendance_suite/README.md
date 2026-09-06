# Hikvision Biometric HR Attendance Suite and Payroll

Odoo 19 module dedicating the DotBD attendance + payroll suite to **Hikvision**
access-control and face/fingerprint terminals.

- **Technical name:** `dotbd_hr_hikvision_attendance_suite`
- **Version:** `19.0.1.0.0`
- **License:** OPL-1
- **Author:** Dot BD Solutions Limited

---

## Status

This module was forked from `dotbd_hr_zk_attendance_suite`. **All 7 phases are
complete**: the device layer runs entirely on Hikvision ISAPI (direct polling
and event push), the legacy ZK/ADMS/pyzk code has been removed, and the module
installs cleanly on Odoo 19 with 149 passing tests.

> **Do not install this module in the same database as
> `dotbd_hr_zk_attendance_suite`.** The two still share most of their internal
> model names (only models explicitly branded "zk" were renamed in the fork),
> so Odoo would merge them into shared tables. Each module refuses to install
> while the other is present — see `hooks.py`.

- [PLAN.md](PLAN.md) — architecture and phased implementation plan
- [TODO.md](TODO.md) — current state, phase by phase
- [docs/ISAPI_REFERENCE.md](docs/ISAPI_REFERENCE.md) — endpoints verified against a live DS-K1T320EFWX
- [CLAUDE.md](CLAUDE.md) — working rules for this module

**Connection modes** (planned): `isapi` polling (pyzk equivalent), `push` via
ISAPI HTTP Host Notification (ADMS equivalent), and `hybrid`. ISUP is
deliberately not implemented — see PLAN.md §1.

Everything that is *not* device I/O — attendance processing, roster, anomaly
detection, late-penalty engine, reporting, dashboards and the full native
payroll engine — is device-agnostic and works today.

---

## Installation

```bash
pip install XlsxWriter pytz
# optional, only while the legacy direct-TCP transport is still in place:
pip install pyzk2
```

1. Copy the folder into your `addons_path`.
2. Update the apps list.
3. Install **Hikvision Biometric HR Attendance Suite and Payroll**.

### Dependencies

| Kind | Value |
| --- | --- |
| Odoo modules | `base_setup`, `hr_attendance`, `hr_holidays` |
| Python (required) | `xlsxwriter` |
| Python (optional) | `pyzk` or `pyzk2` — legacy direct-TCP transport only |
| Odoo (optional) | `hr_payroll_community` — wired up by `post_init_hook` if present |

---

## What's inside

### Device management
- `biometric.device.details` — device registry, health, connection mode
- `biometric.device.log` — per-device operation log
- `hikvision.machine.attendance` — raw punch records straight off the device
- `adms.device.command` — outbound command queue for push-protocol devices
- `hikvision.import.users.wizard` — pull device users and map them to employees
- Template wizards for fingerprint/face template transfer

### Attendance processing
- `daily.attendance` — consolidated per-day view
- `attendance.anomaly.analysis` / `attendance.summary.analysis` — SQL views
- `late.check.in` — late tracking with a Draft → Approved/Refused → Deducted workflow
- `dotbd.shift.template`, `dotbd.shift.assignment`, `dotbd.roster.line` — roster & shifts
- `dotbd.review.report` — HR review / correction workflow

### Reporting
- Monthly calendar-style attendance sheets (PDF + XLSX)
- `dotbd.monthly.statement` — attendance + financial summary PDF
- `dotbd.attendance.statement.wizard` — native-payroll bridge statement
- Roster grid and review-history QWeb reports
- Batch PDF generation wizard

### Payroll (native engine)
- `dotbd.salary.template` / `dotbd.salary.component` / `dotbd.employee.salary`
- `dotbd.payslip`, `dotbd.payslip.line`, `dotbd.payslip.batch`, `dotbd.payslip.payment`
- `dotbd.festive.bonus`, `dotbd.salary.certificate`
- Payslip PDF template and e-mail delivery
- Payroll dashboard (OWL component)

### Dashboards & maps
- Main attendance dashboard and payroll dashboard (OWL + SCSS)
- Anomaly dashboard
- Device map and attendance map — `/hikvision/device/map`, `/hikvision/attendance/map`

---

## HTTP endpoints

| Route | Purpose |
| --- | --- |
| `/iclock/cdata`, `/iclock/getrequest`, `/iclock/devicecmd`, `/iclock/ping` | Push-protocol endpoints (**still the ZK ADMS dialect** — to be replaced by Hikvision ISAPI event notification) |
| `/db/<db>/iclock/...` | Same, multi-database variant |
| `/attendance/main/dashboard/data`, `/attendance/main/dashboard/filters` | Main dashboard JSON |
| `/attendance/anomaly/dashboard`, `/attendance/anomaly/dashboard/data` | Anomaly dashboard |
| `/payroll/dashboard/data`, `/payroll/dashboard/filters` | Payroll dashboard JSON |
| `/hikvision/device/map`, `/hikvision/device/map/data` | Device map |
| `/hikvision/attendance/map`, `/hikvision/attendance/map/data` | Attendance map |
| `/attendance/export/status` | Async export polling |

---

## Naming constraint — read before adding QWeb reports

PostgreSQL caps identifiers at **63 characters**. A QWeb report AbstractModel is
named `report.<module>.<template_id>`, and its table becomes
`report_dotbd_hr_hikvision_attendance_suite_<template_id>` — the prefix alone is
43 characters.

> **Keep every QWeb report `template_id` at 20 characters or fewer.**

This already bit the port once: `report_review_history` (21 chars) had to be
shortened to `review_history`.

---

## Development

Start PostgreSQL and install into a scratch database:

```bash
/usr/lib/postgresql/18/bin/pg_ctl -D ~/Downloads/odoo/pgdata \
    -l ~/Downloads/odoo/pgdata/server.log -o "-p 5432" start

createdb -h /tmp -U odoo hikvision_test

cd ~/Downloads/odoo/odoo_19.0.20260626/odoo-19.0.post20260626
../venv/bin/python -m odoo \
    -d hikvision_test --db_host=/tmp --db_user=odoo \
    --data-dir=../data-dir \
    --addons-path=<path-to-this-modules-parent>,./odoo/addons \
    -i dotbd_hr_hikvision_attendance_suite \
    --stop-after-init --log-level=warn --without-demo=1 --max-cron-threads=0
```

> Odoo refuses to scan an addons directory containing a folder whose name is not
> a valid Python identifier. A leftover `... copy` directory in `custom_addons`
> will abort startup with `FileNotFoundError: Invalid module name`.

---

## Support

- Email: info@dotbdsolutions.com
- Website: https://dotbdsolutions.com
