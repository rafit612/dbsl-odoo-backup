# Crescent Syndicate — local Odoo 19 Enterprise test

Backup: `crescentsyndicate-production-24723814_2026-10-28_184634_test_fs.zip` (Odoo.sh production, 28 Oct 2026)
Code: `https://github.com/CrescentSyndicate/odoo.git`, branch `Production` (copied into this folder)

## Setup

| Item | Value |
|---|---|
| Database | `crescent_prod` (PostgreSQL port 5433) |
| Filestore | `data-dir/filestore/crescent_prod` |
| Config | `odoo_19.0+e.20260626/odoo-crescent.conf` (custom addons = this folder only) |
| URL | http://127.0.0.1:8069 |
| Login | `admin` / `admin` (original login was `cs.haroonrauf@gmail.com`, uid 2) |
| Master password | `admin` |
| Log file | `crescent_modules/odoo-crescent.log` |

Start: `cd odoo_19.0+e.20260626/odoo-19.0+e.20260626 && ../venv/bin/python -m odoo -c ../odoo-crescent.conf`

Safety changes on the local copy: outgoing mail servers deactivated (2), incoming mail servers set to draft. Only 2 crons were active (auto-vacuum, update notification), so nothing talks to real devices.

Restore note: the dump needs the `vector` extension (pgvector), which is not installed locally. Column `ai_embedding.embedding_vector` was restored as `text` and its ivfflat index skipped. Only the AI embedding feature is affected.

## Startup log result (after start + smoke test)

Smoke test: login, `search_count` on 14 models, `get_views` on all 215 window actions of the custom modules: 0 failures.
No traceback, no CRITICAL.

| Level | Message | Meaning / fix |
|---|---|---|
| WARNING | `db_password reads 'False' ... isn't a boolean option` | Harmless config note. Remove `db_password` line from conf. |
| WARNING | `attachment_indexation: 'pdfminer.six' cannot be found` | Standard module; PDF text indexing off. `pip install pdfminer.six` if wanted. |
| ERROR | `biometric_device_details: Please install 'pyzk' or 'pyzk2'` | ZK direct-TCP features off (ADMS still works). `pip install pyzk` in venv. Same cause for the 3 lines below. |
| ERROR | `biometric_template_wizard: Neither pyzk nor pyzk2` | same |
| WARNING | `biometric_transfer_wizard: Neither pyzk nor pyzk2` | same |
| ERROR | `zk_import_users_wizard: Please install pyzk` | same |
| WARNING | `odoo.models: @api.onchange('systemic_category_id',) parameters must be field names -> not valid` | Real code issue in `dev_vehicle_incident/models/dev_driver_testing.py:141`. The onchange names a field that does not exist on that model. Harmless at runtime, onchange never fires. |

## Modules (15 in repo, 14 installed in this DB)

| Module | Version | Installed | What it does |
|---|---|---|---|
| dev_bi_attendance | 19.0.2.1 | yes | Manual attendance entries, late/attendance issue history, leave allocation lines; links attendance and leaves into payslips (late deductions). |
| dev_bi_attendance_portal | 19.0.1.1 | yes | Portal page for employees to see their attendance. |
| dev_bi_employee_tax_deduction | 19.0.1.1 | yes | Employee tax deduction on payslips. |
| dev_bi_hr_bonus | 19.0.1.1 | yes | Bonus batches (`hr.bonus`) for employees, carried into payslips. |
| dev_employee_promotion | 19.0.1.3 | yes | Employee promotion records with PDF letter. |
| dev_employee_purchase_request | 19.0.1.4 | yes | Employees raise purchase requests; department manager then HR approve; creates RFQ. Email notifications. |
| dev_employee_training | 19.0.1.3 | yes | Training programs, courses, subjects, per-employee training records with PDF. |
| dev_training_analysis_report | 19.0.1.3 | yes | Analysis (pivot/list) report of employee training. |
| dev_fleet_training_analysis_report | 19.0.1.4 | yes | Same kind of analysis report for fleet / driver training. |
| dev_payslip_report_pdf_xls | 19.0.1.1 | yes | Batch payslip report as PDF and Excel. |
| dev_garage_workshop | 19.0.5.0 | yes | Base fleet/transport and QHSE module: vehicle data (engine, tyres, capacities), contracts, trip vouchers, petrol pumps, tariffs, audits and drills, counselling/warning forms, document checklists; extends vehicles, projects, sales, invoices, partners. |
| dev_garage_management | 19.0.4.0 | yes | Garage job cards: repair requests, work orders, inspections, yard expenses, part issue, external repairs, appointment time slots, CRM lead and sale history reports. Depends on dev_garage_workshop. |
| dev_vehicle_incident | 19.0.2.7 | yes | Incident management (QHSE): incidents, statements, causes, loss detail, recommendations, driver testing, medical exams, laboratory investigation, insurance claims, calibration, waste disposal, incident reports. |
| dotbd_hr_zk_attendance_suite | 19.0.8.14.1 | yes | ZKTeco biometric attendance: ADMS push + PyZK, device logs and health, users/fingerprints sync, rosters and shifts, anomaly analysis, daily/monthly reports, monthly salary statement, fines, festive bonus, salary assignment. |
| dev_payment_approval | 19.0.1.1 | no | Adds an "approval" state to account.payment: confirm goes to approval, an Approve button posts it. Not installed in production. |
| README.md | n/a | n/a | Repo readme. |

Dependency chain: dev_employee_purchase_request -> dev_garage_management -> dev_garage_workshop -> (dev_bi_attendance, dev_fleet_training_analysis_report, dev_vehicle_incident). Installing any of those pulls the garage modules and their large dependency list (sale, purchase, crm, fleet, project, website, repair, maintenance, hr_payroll).

## Update 2026-10-30 (after installs)

Installed: `pyzk`, `pdfminer.six` (venv), module `dev_payment_approval` (now 15/15 installed). Removed `db_password` line from conf.
Fresh start log: 0 WARNING, 0 ERROR, 0 traceback, so the pyzk, pdfminer and db_password rows above are resolved.
Open: the `@api.onchange('systemic_category_id')` code issue (it shows only when that form is opened), and pgvector (needs system package, not installed).

## How the Enterprise expiry was extended (30 days shown)

The restored DB came from Odoo.sh with `database.expiration_date = 2026-11-01` and `database.expiration_reason = renewal`. The banner on the home screen warned about expiry. This is a local test copy, so the date was moved forward by editing the system parameter.

### Steps

1. Look at the current values:
   ```
   psql -h /tmp -p 5433 -U odoo -d crescent_prod -Atc "select key,value from ir_config_parameter where key like 'database.%'"
   ```
2. Find how the banner counts days. Source: `odoo-19.0+e.20260626/odoo/addons/web_enterprise/static/src/webclient/home_menu/expiration_panel.js`.
   With reason `renewal` the panel counts a 15-day grace period:
   - days left > 15: shows `Your subscription expires in (daysLeft - 15) days`
   - days left <= 15: shows `Your subscription expired N days ago. This database will be blocked soon.`
   So for the banner to say "30 days", the date must be today + 45 days.
3. Set the date (today 2026-10-30 + 45 = 2026-12-14):
   ```
   psql -h /tmp -p 5433 -U odoo -d crescent_prod -Atc "update ir_config_parameter set value='2026-12-14 00:00:00' where key='database.expiration_date'"
   ```
4. Restart Odoo. Editing with SQL bypasses the ORM, so Odoo keeps the old value in its cache until restart.
   ```
   kill $(ss -ltnp | grep ':8069 ' | grep -oP 'pid=\K[0-9]+')
   cd odoo_19.0+e.20260626/odoo-19.0+e.20260626 && ../venv/bin/python -m odoo -c ../odoo-crescent.conf
   ```
5. Refresh the browser. Banner shows "Your subscription expires in 30 days."

### Notes
- First attempt used 2026-11-29 without the 15-day grace, so the banner showed 14 days. Second attempt fixed it.
- To extend again later: new date = today + (wanted days + 15), then restart.
- Do not click "I paid, please recheck!". It contacts odoo.com and can overwrite the date.
- Local test DB only. Do not use this on a client production DB.
