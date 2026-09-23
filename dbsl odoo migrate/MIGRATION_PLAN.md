# Odoo 18.0 → 20.0 Migration Plan — `dbsl_odoo2`

Prepared 2026-09-20. Audience: DBSL Odoo developers doing the port and cutover.

---

## 1. Where we stand

| Item | Value |
|---|---|
| Source DB | `dbsl_odoo2`, backup `dbsl_odoo2_2026-09-19_15-42-48.zip` (1.5 GB; `dump.sql` 186 MB, 1,927 filestore files) |
| Source version | 18.0 Community |
| Target | 20.0 Community (`odoo-20.0.post20260920`) |
| Installed modules | 234 total — **206 core, 28 non-core** |
| Local PostgreSQL | 18.6 on :5432 (:5433 also running) — meets Odoo 20 minimum |
| Local Python | 3.14.4 — Odoo 20 accepts 3.12–3.14. **We are at the ceiling**; do not upgrade Python further |

Odoo 20.0 is a released branch (`refs/heads/20.0` on odoo/odoo, distinct from `master`).

### Ecosystem reality check

Verified by `git ls-remote` on 2026-09-20:

- **OCA/OpenUpgrade has no `20.0` branch.** Latest is 19.0 (329 scripts, last commit 2026-09-11).
- **No OCA repo surveyed has a `20.0` branch** — `payroll`, `hr`, `hr-attendance`, `account-financial-reporting`, `server-tools`, `web`, `queue`, `reporting-engine` all stop at 19.0.
- `odoo.com/documentation/20.0/` is not published yet (404).

**Consequence: every one of our 28 non-core modules gets ported by us. There is nothing upstream to pull.** This is the dominant cost of the project and the schedule should be built around it.

---

## 2. Blockers, in order of severity

### 2.1 `hr_contract` no longer exists — SEVERITY: HIGH

Odoo 19 merged `hr_contract` into `hr`. The model `hr.contract` became **`hr.version`** (`addons/hr/models/hr_version.py:37`). Contracts are now versions of the employee record, not separate records with their own lifecycle.

Installed modules affected:

| Module | Files touching `hr_contract` | LOC (py) | Owner |
|---|---|---|---|
| `om_hr_payroll` | 87 | 1,284 | Odoo Mates — **abandoned** |
| `om_hr_payroll_account` | 74 | 209 | Odoo Mates — **abandoned** |
| `dotbd_kormi_hr` | 1 | 6,874 | DBSL (in-house) |

`github.com/odoomates/payroll` returns 404 — the upstream is gone. The payroll stack is ours to carry or replace.

Not installed in production but present in `custom/`, so they only matter if someone wants them back: `employee_late_check_in`, `hr_employee_transfer`, `hr_employee_updation`, `hr_multi_company`, `hr_payroll_community`, `ohrms_salary_advance`, `ohrms_core`, `hrms_dashboard`. **Recommend formally dropping these** rather than porting — that is 8 modules of work avoided.

### 2.2 Other removed core modules — SEVERITY: MEDIUM

Installed in 18, gone in 20:

| Removed | Replacement |
|---|---|
| `web_editor` | `html_editor` |
| `hr_contract` | folded into `hr` (`hr.version`) |
| `hr_holidays_contract` | folded into `hr_holidays` |
| `hr_hourly_cost` | folded into `hr` |
| `hr_org_chart` | folded into `hr` |
| `sale_async_emails` | folded into `sale` |

Any custom XML inheriting views from these, or manifests depending on them, fails at install.

### 2.3 Odoo Mates accounting stack — SEVERITY: MEDIUM

`accounting_pdf_reports`, `om_account_accountant`, `om_account_asset`, `om_account_budget`, `om_account_daily_reports`, `om_account_followup`, `om_fiscal_year`, `om_recurring_payments` — ~5,000 py LOC + ~5,300 XML LOC, same abandoned upstream.

**Before porting any of these, check what Odoo 20 core accounting now covers.** Several were written to fill gaps that core has since closed. Measure actual record counts in the dump first; do not port dead modules.

### 2.4 OWL 3 frontend rewrite — SEVERITY: MEDIUM

Odoo 20 ships OWL 3. Mitigations exist:

- `addons/web/static/src/owl2/owl3_compatibility_layer.js` — a real compatibility bridge, so OWL 2 code is not instantly dead.
- `odoo/upgrade_code/owl3-migration.py` automates ~30 transforms: `useEffect`, `onWillRender`, `onRendered`, `useComponent`, `useEnv`, `useSubEnv`, `useChildSubEnv`, `useRef`, `useState`, `reactive`, `useExternalListener`, `t-portal`, **`t-esc` (removed)**.

Modules with meaningful JS/XML: `odoo_chess` (3,882), `dbsl_pharma_product_proposal` (4,003), `dbsl_payment_bkash` (2,759), `dbsl_info_board` (2,038), `qa_bug_tracker` (1,995), `uptime_monitor` (1,813).

### 2.5 Missing sources — SEVERITY: LOW (fix in an hour)

Installed but not in `custom/`:

| Module | Found at |
|---|---|
| `auto_database_backup` | `~/Downloads/custom/auto_database_backup` |
| `dotbd_hr_zk_attendance_suite` | `~/dbsl_store_18_offer/dotbd_hr_zk_attendance_suite` |
| `mutho_sms_odoo` | `~/dbsl_store_18_offer/mutho_sms_odoo` |

Also `custom/employee_log_module_odoo_18` contains only `.git` — no working tree. Run `git checkout`.

### 2.6 Disk — SEVERITY: BLOCKING TODAY

`/` is at **97%, 7.9 GB free**. A restore needs the 2 GB extracted backup plus a 1–2 GB database plus build artifacts. Free space before starting. `~/Downloads/odoo/pgdata` (14 GB) and the several unused 18/19 source trees (~20 GB) are the obvious candidates.

---

## 3. The database schema upgrade: how

With no OpenUpgrade 20.0, there are two routes.

### Route A — Odoo's official upgrade service (recommended)

`upgrade.odoo.com` is free for Community and performs 18 → 20 directly.

**This requires uploading the production database to Odoo's servers.** That dump contains employee records, payroll history, and customer data. This is a data-transfer decision for management, not a technical one — get it signed off in writing before the first upload. Once uploaded, the data is on a third party's infrastructure and may persist in backups after deletion.

Procedure: uninstall custom modules from a *copy*, upload the clean dump, receive the upgraded DB, then reinstall the ported custom modules on top. The service migrates core data only; it will not transform our custom tables.

### Route B — Wait for OpenUpgrade 20.0

Historically lands several months after a release. Keeps all data in-house. Viable if the timeline allows and 18 remains supported (it is — until Odoo 21).

**Recommendation:** start the custom-module porting work now regardless of route, because it is the long pole and it is identical either way. Decide A vs B before the first production-data upload.

---

## 4. Staged plan

### Stage 0 — Prep (½ day)
1. Free ≥ 20 GB on `/`.
2. Collect the 3 missing module sources into `custom/`; `git checkout` the empty one.
3. Create a Python 3.14 venv from `odoo-20.0.post20260920/requirements.txt`.
4. Restore the 18 backup into a scratch DB `dbsl18_work`. Never touch production.

### Stage 1 — Measure before porting (1 day)
5. Query record counts per custom model in `dbsl18_work`. **Any module with no data is a candidate for deletion, not migration.** Expect this to remove a meaningful fraction of the 28.
6. Diff Odoo 20 core accounting against the `om_account_*` feature set.
7. Produce the final "port / replace / drop" list and get it agreed.

### Stage 2 — Automated code migration (1 day)
8. Copy `custom/` → `custom20/`.
9. Run the bundled rewriter standalone (it does not need Odoo installed):
   ```
   python3 odoo-20.0.post20260920/odoo/cli/upgrade_code.py \
       --addons-path custom20 --from 18.0 --to 20.0
   ```
   This applies all 19 scripts: `tree`→`list`, `_sql_constraints`, `route jsonrpc`, deprecated properties, dynamic-date domains, `t-call`, base64-in-XML, **`ir.access` unification**, ormcache, `rec_names_search`, and `owl3-migration`.
10. Commit the mechanical diff on its own so the manual work reviews cleanly.

### Stage 3 — Manual port, module by module (the bulk of the project)
Order by dependency depth, DBSL in-house first (we control them), abandoned third-party last:
`accounting_pdf_reports` → `om_account_*` → `om_hr_payroll*` → DBSL modules → the rest.

### Stage 4 — Known 19/20 API traps to grep for
- `_sql_constraints` is **silently ignored** — constraints vanish with no error. Convert to `_check_company_auto`/`Constraint` declarations.
- `ir.model.access` + `ir.rule` merged into **`ir.access`**. Static CSV/XML from 18 raises `KeyError`.
- `res.groups.category_id` removed → `res.groups.privilege`. `<group expand="0">` invalid in search views.
- Field renames: `groups_id`→`group_ids`, `users`→`user_ids`.
- **FontAwesome is gone.** `fa-*` classes render nothing. Use `<i class="oi" data-icon="name">`; a wrong name is silently invisible.
- `<tree>`→`<list>`, chatter is `<chatter/>`.
- Computed-field `search=` methods: domains normalise to `in` + `OrderedSet`. An `isinstance(value, (list, tuple))` check returns 0 rows **with no error**.
- Adding a stored field without bumping the manifest version = `UndefinedColumn` on deploy.

### Stage 5 — Schema upgrade + integration
11. Run the chosen Route A/B on a copy. Dry run first, always.
12. Install ported modules on the upgraded DB.
13. Reconcile row counts per model, old vs new. Payroll and attendance totals are the ones that must balance exactly.

### Stage 6 — UAT and cutover
14. HR/payroll and accounting users test against a full-data staging instance, not demo data.
15. Cutover with a rollback plan and a tested restore of the 18 backup.


---

## 5. Existing v20 work at `odoo_20.0.20260920/custom_addons` (audited 2026-09-20)

**34 modules already ported.** All bumped to `20.0.*`, none depending on a removed core module. This covers **10 of production's 28**:

`dbsl_birthday`, `dbsl_info_board`, `dbsl_payment_bkash`, `dbsl_pharma_product_proposal`, `dotbd_hr_zk_attendance_suite`, `dotbd_kormi_hr`, `mutho_sms_odoo`, `odoo_messenger_api`, `qa_bug_tracker`, `uptime_monitor`

### What is already right

- **ACLs are fully converted.** 31 of 34 ship `ir.access.csv`; zero ship legacy `ir.model.access.csv`; no manifest references the old filename. Several modules even carry `migrations/20.0.*/pre-migrate.py` scripts that drop orphaned `ir_model_access` / `ir_rule` rows. Verified against core: Odoo 20 has **0** `ir.model.access.csv` files and **226** `ir.access.csv`, and `ir.model.access` survives only inside the upgrade script — there is no runtime shim, so this conversion was mandatory and it is done.
- No `<tree>` remnants outside two modules; no dead dependencies anywhere.

### The one large gap: FontAwesome — 1,831 usages, 245 distinct icons

Odoo 20 core contains **zero** `fa-` classes. Icons are now:

```xml
<i class="oi" data-icon="check"/>
<i class="oi oi-fw oi-filled me-1" data-icon="mail"/>
```

`.oi` is a **ligature font** (`web/static/lib/odoo_ui_icons/`, no per-icon CSS class). Names come from **Google Material Symbols** (`addons/web/static/src/libs/materialsymbols/`) — `star`, `filter_alt`, `arrow_drop_down`, `drag_indicator`, `location_on`. **A wrong name renders nothing and logs nothing.** This is the dangerous part: it will pass any automated check and fail only when a user looks at the screen.

The retained `odoo_ui_icons` font carries just the **203 legacy FontAwesome brand icons** under `oi_`-prefixed ligatures (list: `oi_brand_icons_available.txt`). Of our 245 distinct names, only **4** are covered by it — `birthday-cake`, `facebook`, `instagram`, `whatsapp`. The other ~241 need Material Symbols equivalents.

Worst-affected modules:

| Module | `fa-` usages |
|---|---|
| `dotbd_hr_zk_attendance_suite` | 224 |
| `dotbd_hr_hikvision_attendance_suite` | 217 |
| `installment_management` | 206 |
| `dotbd_hr_zkteco_hikvision` | 199 |
| `healthcare_system` | 48 |
| `dbsl_steadfast_courier` | 51 |
| `dbsl_pharma_product_proposal` | 33 |
| `dotbd_helpdesk_community` | 32 |

Full frequency-ranked inventory: `fa_icon_inventory.txt`. The distribution is very top-heavy — `info-circle` (136), `exclamation-triangle` (102), `check-circle` (86), `clock-o` (70), `users` (48), `money` (47), `refresh` (40) — so **the top ~30 names cover most of the 1,831 usages.** Build and review that mapping once, apply it mechanically, then hand-check the long tail.

Note that `2x`, `lg`, `fw`, `spin` in the inventory are FA *modifiers*, not icons; they map to `oi-2x`, `oi-lg`, `oi-fw`.


### STATUS: icon migration COMPLETE (2026-09-20)

All FontAwesome usage in `odoo_20.0.20260920/custom_addons` is converted. **283 files across 34 modules.**

Three distinct mechanisms had to be handled, not one:

| Mechanism | Count | How |
|---|---|---|
| `class="fa fa-x"` | 1,107 elements / 166 files | `fa_rewrite.py` |
| `icon="fa-x"` button attribute | 589 attrs / 150 files | `fa_rewrite_attrs.py` |
| Paired value+template (py/JS supplies a name, a template wraps it) | 11 sites | by hand |

The button attribute was the easy one to miss: Odoo 20's `view_button.js` hardcodes
`icon.class = "o_button_icon oi"` and emits `t-att-data-icon="this.icon.name"`, so
`icon="fa-eye"` silently produced `data-icon="fa-eye"` — no glyph, no error.

Paired sites, where changing the value alone would have broken the template:
`installment_management` (`_render_tiles` + 14 tile dicts, command palette JS+XML,
3 dynamic dashboard templates), `dotbd_hr_zk_attendance_suite` /
`dotbd_hr_hikvision_attendance_suite` / `dotbd_hr_zkteco_hikvision` (port-scan HTML
builder + 3 state values each), `dbsl_steadfast_courier` (`getStatusIcon` split into
name + modifier-class accessors), `dbsl_pharma_product_proposal` (two icon maps + two
templates), `dbsl_info_board` (theme toggle).

Also fixed, found along the way:
* `icon="oi-arrow-right"` x7 in `dotbd_garment_planning` / `dotbd_metal_coil_trade` —
  no such ligature or class in v20; core's only references are a stale `.po` file.
* `mail.activity.type.icon` and `installment.project.type.icon` data records still held
  `fa-` values. v20's core help text reads "Material Symbols icon e.g. checklist".
* `website_slides_external_video` overrode `_compute_slide_icon_class` with
  `'fa-play-circle-o'`; core v20 labels that field "Slide Icon oi-class" and sets bare names.
* Dead CSS selectors (`.fa-truck`, `.fa-check-circle`, `.fa-spin` + a local `@keyframes`).
* `healthcare_system/views/auto_logout_views.xml` declared `encoding="Big5"` (pre-existing).

**Verification after the change:** 894/894 XML files parse; every `.py` compiles;
**1,210 literal `data-icon` values all resolve** against the shipped fonts; every `oi-*`
class matches core's generated set; zero `fa-` left anywhere.

Artifacts kept beside this plan: `fa_to_oi_map.py` (257 mappings + 14 modifiers, with a
`validate()` that checks targets against both fonts), `fa_rewrite.py`, `fa_rewrite_attrs.py`,
`fa_icon_inventory.txt`, `oi_brand_icons_available.txt`.

**Caveat worth stating plainly:** this guarantees every icon *resolves to a real glyph*.
It does not guarantee every glyph is the one you'd have picked — FontAwesome and Material
Symbols do not map one-to-one. Review the visual result on the busiest screens
(the attendance dashboards and `installment_management`) before cutover.

### Revised remaining work for production

18 of 28 still to port. Grouped by decision:

| Group | Modules | Recommendation |
|---|---|---|
| Odoo Mates accounting (8) | `accounting_pdf_reports`, `om_account_accountant`, `om_account_asset`, `om_account_budget`, `om_account_daily_reports`, `om_account_followup`, `om_fiscal_year`, `om_recurring_payments` | Measure data first; drop what Odoo 20 core now covers |
| Odoo Mates payroll (2) | `om_hr_payroll`, `om_hr_payroll_account` | The `hr.version` rewrite. Biggest single item |
| Small third-party (6) | `auto_database_backup`, `chat_quick_reply`, `document_management`, `employee_purchase_requisition`, `odoo-biometric-attendance`, `odoo_database_restore_manager` | Straight ports |
| Other (2) | `odoo_chess`, `employee_log_module_odoo_18` | `odoo_chess` is 3,882 lines of JS/XML — OWL 3 work, and it is a game. Strong candidate to drop |

---

## 6. Honest cost signal

The automated tooling handles the mechanical syntax. What it cannot do is the `hr.contract` → `hr.version` remodelling across an abandoned payroll stack, or decide which of the 8 Odoo Mates accounting modules Odoo 20 core has made redundant.

Two decisions shrink this project more than any amount of coding:

1. **Formally drop the 8 uninstalled HR modules** in `custom/`.
2. **Delete, rather than port, every custom module holding no data** (Stage 1 measures this).

Do both before writing a line of migration code.

---

## 7. Data audit + code migration — DONE (2026-09-20)

### 7.1 What the database actually contains

The 18.0 backup restored into `dbsl18_work` in 19s with **zero errors**. Counting rows
per model, and separating models a module *owns* from core tables it merely extends:

| Reality | Number |
|---|---|
| Active users / employees | 20 / 20 |
| `hr.attendance` | 9,733 (live through 2026-09-19) |
| `zk.machine.attendance` + `biometric.device.log` | 12,052 + 7,355 |
| `crm.lead` | 1,521 |
| `project.task` | 1,532 |
| `account.move` / lines | 258 / 753 |
| **`hr.payslip` / payslip lines** | **2 / 0** |

This is an HR/attendance + CRM + project system with light accounting. It is not a
payroll system and never was.

### 7.2 Scope cut (agreed with the business)

**11 modules dropped, all holding zero of their own data**, moved to
`custom/_dropped_zero_data/`:

* Payroll: `om_hr_payroll`, `om_hr_payroll_account` — 2 test payslips, 0 lines,
  and the 8 salary rules are the stock Odoo Mates defaults (BASIC/HRA/DA/Travel/
  Meal/Medical/GROSS/NET), never customised. This removed the single biggest item
  in the project: 161 files coupled to the deleted `hr_contract`.
  Config exported first to `dropped_module_data_export/*.csv`.
* Accounting: `om_account_accountant`, `om_account_asset`, `om_account_budget`,
  `om_account_daily_reports`, `om_fiscal_year`, `om_recurring_payments` — all
  literally 0 rows.
* `odoo-biometric-attendance` (0 rows, superseded by the ZK suite's 20,084),
  `chat_quick_reply` (no tables), `odoo_chess` (a game carrying 3,882 lines of OWL 3 work).

A further **28 modules never installed in production** were moved to
`custom/_not_installed_in_odoo18/`.

Kept and ported: `accounting_pdf_reports`, `auto_database_backup`,
`document_management`, `employee_log_module_odoo_18`, `employee_purchase_requisition`,
`odoo_database_restore_manager`, `om_account_followup` — plus the 10 already done.

### 7.3 Odoo 20 API breaks found by actually installing

`odoo-bin -i` on a fresh database, fixed until it exited 0. Each of these is a hard
install failure unless noted:

| Break | Fix |
|---|---|
| `odoo.service.db` moved | `odoo.modules.db`; `check_super`→`verify_admin_password`, `restore_db`→`restore(copy=…)` |
| `dispatch_rpc` moved **and** dropped the `'db'` service | `odoo.tools.config.set_admin_password` + `save()` |
| `res.groups.category_id` removed | new `res.groups.privilege` record + `privilege_id` (7 files) |
| `res.groups.users` renamed | `user_ids` |
| `groups_id` renamed | `group_ids` (9 XML sites + 1 python domain) |
| `<group expand=…>` / `<group string=…>` invalid in search views | attributes stripped (25 + 1 xpath-injected) |
| `ir.actions.report.report_file` removed | field deleted (10 records) |
| `ir.actions.act_window target='inline'` removed | omitted, as core does |
| `account.account.company_id` → `company_ids` m2m | 3 payment modules |
| company-level outstanding accounts removed | now `payment_account_id` per payment method line (4 files) |
| `hr_employee.department_id` moved to `hr_version` | SQL view joins `hr_version ON id = current_version_id` |
| `base.view_partner_tree` lost `complete_name` | anchored to `display_name` |
| `@route(type='json')` deprecated | `type='jsonrpc'` (23 files) |
| `_sql_constraints` silently ignored | 136 `models.Constraint` declarations |
| **`ir.attachment.datas` removed** | see below |
| `fleet` dependency undeclared | added (worked in 18 only by luck) |
| `qa_bug_tracker` imports mangled to a sibling addon | restored to `from . import …` |
| `group_qa_manager` never existed | the "Approve Audit" button was ungated for everyone → `project.group_project_manager` |

### 7.4 The one that would have cost data

`ir.attachment.datas` is gone in Odoo 20, and `_check_contents` does:

```python
if 'datas' in values:
    warnings.warn("Use raw, datas has beeen removed")
    values.pop('datas')   # ignoring
```

An attachment created with `datas` is stored **with no content** — no exception, no
log line, just an empty file. **33 write sites** across payslips, monthly statements,
rosters, mass communications, webhook media and report exports were rewritten to
`raw` (plain bytes, no base64 layer), plus 7 read sites.

Had this shipped, every generated PDF and export would have been silently blank.

### 7.5 Verification

* `odoo-bin -i base,<17 modules>` on a fresh DB: **exit 0, zero ERROR/CRITICAL**
* 122 modules installed; all 17 report `state=installed` at `20.0.*`
* 978 XML files parse; every `.py` compiles
* 1,314 literal `data-icon` values resolve against the shipped fonts
* 15 warnings remain, all cosmetic (alert ARIA roles, duplicate field labels,
  optional `markdown2`)

Environment: `venv20/` (Python 3.14), config `odoo20-migrate.conf`, PostgreSQL on
port 5433. Extra runtime deps: `phonenumbers xlsxwriter firebase_admin html2text
pandas pyzk lxml_html_clean`.

### 7.6 Still to do

1. **The production data upgrade itself** — section 3. Nothing above touches the
   18.0 data; it proves the *code* runs on 20.
2. `rlPyCairo` needs system cairo headers (only `dbsl_steadfast_courier`).
3. `dbsl_steadfast_courier` declares stdlib `json` as an external dependency — a
   manifest bug that will fail its dependency check.
4. Visual review of the busiest screens: FontAwesome and Material Symbols are not
   one-to-one, so some icons are approximations.

---

## 8. Runtime verification + scope correction (2026-09-20)

### 8.1 Office scope is 16 modules

`dbsl_pharma_product_proposal` removed at the business's request (not used in the
office). Its data was exported first to `dropped_module_data_export/`: 30 proposals,
216 country standards, 105 approval-history rows, 40 stages.

`installment_management`, `dbsl_steadfast_courier` and `dbsl_pharma_medicine_database`
were never in the office install list — they are store products and remain untouched
in `custom_addons`.

### 8.2 Runtime bugs the install did not catch

Installing cleanly is not the same as working. Running the server and driving it
found three more, all of which only fire at runtime:

| Bug | Effect |
|---|---|
| `odoo_messenger_api._notify_thread(message, msg_vals=…)` | Odoo 20 dropped `msg_vals` and validates kwargs — **HTTP 500 on every webclient load**. Nobody could log in. |
| `document_management._message_post_after_hook(message, msg_vals)` | same signature change |
| `ir.config_parameter.get_param` / `set_param` **removed** | `AttributeError` — killed the cron on server boot |

The config-parameter rename is not a straight substitution: `get_param(key)` defaulted
to **`False`**, `get_str(key)` defaults to **`''`**. Every one-argument call gets an
explicit `, False` to keep the behaviour identical. 35 calls converted; comments
describing the old behaviour deliberately left alone.

### 8.3 Verification actually performed

* fresh install of `base` + 16 modules: **exit 0, zero ERROR/CRITICAL**
* `-u` of all 16 on the existing DB: **exit 0, zero errors**
* login works; `GET /odoo` returns **200**
* **123/123 module actions load** (every menu, every view mode, via `get_views`)
* **99/99 models read** via `web_search_read`
* server log: **0 errors**

The 53 initial action failures were access-denied on a fresh database, not code
faults — production has real membership in those groups (e.g. ZK Attendance:
Employee has 10 users), a fresh install has none. Granting admin the 23 module
groups took it to 123/123.

### 8.4 The data upgrade — proven to need real migration scripts

Tested directly: cloned the restored 18.0 database and ran Odoo 20 against it.

```
psycopg2.errors.InvalidTextRepresentation: invalid input syntax for type json
DETAIL: Token "base" is invalid.
  odoo/orm/fields.py:1297 _convert_db_column -> sql.convert_column
```

Odoo 20 tries to convert 18.0 text columns to `jsonb` in place and fails. **There is
no shortcut**: the production data cannot be opened by Odoo 20 without a real
migration, and OpenUpgrade has no 20.0 branch. That leaves section 3's Route A
(`upgrade.odoo.com`, which needs an Odoo account and an explicit decision to upload
company data to a third party) or Route B (wait for OpenUpgrade 20.0).

**Everything in this document up to here concerns the code. The production data has
not been migrated and cannot be until that decision is made.**

### 8.5 How to look at it now

```
cd "/home/odoo-dbsl/Downloads/odoo/dbsl odoo migrate/odoo-20.0.post20260920"
../../venv20/bin/python odoo-bin -c ../../odoo20-migrate.conf -d v20_install_test
```
http://127.0.0.1:8099 — `admin` / `admin`. Empty database, 16 office modules installed,
admin holds all 23 module groups.

---

## 9. Browser-side bugs (2026-09-20) — found from the console, not the server

The server can be completely clean while the UI is broken. These only appear
in the browser console.

### 9.1 `ActionManagerPlugin` does not exist in Odoo 20

```
TypeError: Cannot read properties of undefined (reading 'id')
    at usePlugin → AutoDatabaseBackupSystray.setup
```

Three files imported `ActionManagerPlugin` from `@web/webclient/actions/action_plugin`.
**Grep of the whole core tree: zero matches.** The real export is `ActionPlugin`
(`action_plugin.js:1981`). The import resolved to `undefined`, `usePlugin(undefined)`
threw, and the systray took the navbar down with it.

The 18.0 original used `useService("action")` and worked; the v20 port introduced this.

Fixed in `auto_database_backup`, `employee_log_module_odoo_18`,
`odoo_database_restore_manager`. `ActionPlugin`, `NotificationPlugin` and `BusPlugin`
all verified to exist, at the paths used.

### 9.2 `useRef` / `t-ref` — a botched OWL 3 rewrite

`employee_log_module_odoo_18` had:

* `import { useRef } from "@web/owl2/utils"` — that module exports exactly five
  things (`render`, `onWillRender`, `useLayoutEffect`, `useEnv`, `useSubEnv`) and
  **`useRef` is not one of them**. `useRef` does not exist anywhere in OWL 3.
  (Odoo's own `owl3-migration.py` rewrites `useRef` imports to this path, which
  does not resolve — the script is best-effort, as its own docstring says.)
* `t-custom-ref="statusChart"` in the templates — **not an OWL directive at all**,
  so the 11 chart canvases were never bound even before this.

The Odoo 20 pattern, per `expression_editor_dialog`:

```js
this.statusChartRef = signal.ref();        // from @odoo/owl
const canvas = this.statusChartRef();      // CALL it -- no .el
```
```xml
<canvas t-ref="this.statusChartRef"/>      <!-- an expression, not a name -->
```

12 refs converted across 2 components.

### 9.3 A guard against the whole class

`check_js_imports.py` resolves every `@web/...`, `@bus/...` import in our JS to
the real core file and verifies the symbol is actually exported — 228 symbols
checked. This is what catches a removed export before the browser does, because
a missing one is silently `undefined` until something touches it, and then the
TypeError fires far from the cause.

### 9.4 State after the fixes

* served bundle: **0** `ActionManagerPlugin`, **0** `t-custom-ref`, **0** `useRef`; parses under `node --check`
* 123/123 actions, 99/99 models, **0** server-log errors

---

## 10. The data migration itself — DONE (2026-09-20)

The upgrade service was never used. The 18.0 database is read with plain SQL and
every record is written through the **Odoo 20 ORM**, so computes, constraints and
defaults all run. No schema was hand-patched.

**Target**: `v20_work`. 216 production modules reinstalled (248 with dependencies) —
**every module the 18.0 database had exists in Odoo 20; none missing**. Models are
ordered by foreign-key dependency, with an old->new id map rewiring the keys.

### 10.1 Result

| | 18.0 | 20.0 |
|---|---|---|
| employees | 136 | **136** |
| attendances | 9,733 | **9,733** |
| ZK punches | 12,052 | **12,052** |
| device logs | 7,355 | **7,355** |
| late check-ins | 3,026 | **3,026** |
| expenses | 1,283 | **1,283** |
| journal entries / items | 258 / 753 | **258 / 753** |
| payments | 213 | **213** |
| documents (with files) | 472 | **483 (449 files)** |
| CRM leads | 1,521 | 1,518 |
| leaves | 293 | 281 |

Ledger: debit = credit = **4,519,792.55**, imbalance **0.00**, 58 draft / 200 posted —
identical to 18.0.

### 10.2 Things that would have silently corrupted the data

* **Stored-but-writable computed fields.** The migrator skipped computed fields as
  "derived", but `crm.lead.name` is `compute=..., store=True, readonly=False` — an
  editable field with a computed default. **108 such fields across 8 key models.**
  Skipping them replaces real values with recomputed ones.
* **`ir.config_parameter` was excluded** by the blanket `ir.*` filter, yet it holds
  every module's settings. 126 carried; `database.uuid`/`database.secret` deliberately
  not, as they belong to the old database.
* **The filestore is keyed by database name.** `createdb -T` copies the database but
  not the files, so every attachment pointed at a directory that no longer matched —
  which is also why every app icon rendered as a grey box. 1,925 files restored;
  **449 of 449 documents have their files back** (verified by downloading a 457 KB PDF).
* **Modules regenerate derived records on import.** Importing attendances made the
  late-check-in, timesheet and ZK modules manufacture their own rows on top of the
  migrated ones (late check-ins had doubled to 6,779). Removed; **12 data-mutating
  crons are now disabled on this database** so nothing rewrites the history while it
  is being reviewed. **Re-enable them at the real cutover.**

### 10.3 Judgement calls, all reversible and recorded

* **39 employees** shared a device id with archived duplicates of the same person.
  The active record keeps the id; archived copies keep their records so attendance
  history still resolves.
* **20 attendances** had check-out *before* check-in — exactly -6:00:00, and BD is
  UTC+6: a device-sync timezone bug on 2025-11-19. Imported with the real check-in
  and no invented check-out. **The auto-close cron then filled them in before it was
  disabled**, so those 20 now carry module-generated times:
  `REVIEW_attendances_with_invented_checkout.csv`.
* **2,981 overlapping punches** imported with Odoo 20's own `skip_time_rules`.
* **7 invoices** were being inflated by exactly 15% because Odoo re-applied a default
  tax the 18.0 lines never had. Rebuilt with `tax_ids: [(5, 0, 0)]` so the figures
  match 18.0 to the cent.
* `employee.log.*` (2,568 rows) inserted with SQL: its `create()` refuses writes when
  monitoring is off, which is right for live collection and wrong for restoring
  records already collected. No one's privacy setting was changed.

### 10.4 Known gaps

12 overlapping leaves and 3 CRM leads are genuine duplicates/conflicts in the source.
Survey responses, discuss history and gamification goals were not carried.

### 10.5 Running it

```
cd "/home/odoo-dbsl/Downloads/odoo/dbsl odoo migrate/odoo-20.0.post20260920"
../../venv20/bin/python odoo-bin -c ../../odoo20-migrate.conf -d v20_work
```
http://127.0.0.1:8099 — `admin` / `admin`.

