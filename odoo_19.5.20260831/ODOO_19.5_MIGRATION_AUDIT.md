# Odoo 19.0 → 19.5 ("Odoo 20 preview") Migration Audit

**Date:** 2026-08-31
**Target source:** `odoo/odoo` + `odoo/enterprise` branch `master`, `version_info = (19, 5, 0, ALPHA, 1, '')`
**Scope audited:** 28 modules / 728 `.py` / 695 `.xml` / 57 `.csv` in `odoo_19.5.20260831/custom_addons`

> **Caveat:** `master` is 19.5-**alpha** and is a moving target. It is not yet renamed to 20.0.
> Everything below was verified against the actual source tree pulled on 2026-08-31, not from
> release notes or blogs. Re-verify before relying on this for a production cutover.

---

## Summary

| | Count |
|---|---:|
| Modules audited | 28 |
| **Already fixed** (applied 2026-08-31) | **78 files / 17 modules** |
| Security records to migrate (`ir.model.access` + `ir.rule` → `ir.access`) | 931 + 106 = **1,037** |
| `t-esc` / `t-raw` in server-side QWeb (no longer render) | **1,735 + 2** |
| Malformed XML (pre-existing, breaks on 19.0 too) | **7 files** |
| Pre-19.0 legacy debt (17.5/18.x) | **140 files** |
| Modules blocked only by the ACL migration | **9** |
| Dependencies that no longer exist | **0** ✅ |

**Headline findings:**

1. **`ir.model.access` and `ir.rule` are entirely removed** in 19.5 with no back-compat shim.
   26 of 28 modules cannot install until their security files are converted. Automatable.
2. **`t-esc` is removed, not deprecated** — it is absent from the QWeb directive whitelist.
   1,735 occurrences still to convert (the OWL migration only covered `static/src/**`).
3. **⚠️ `_sql_constraints` is silently ignored — already, on 19.0.** 21 files across 10 modules
   declare constraints that Odoo never creates. **This is a live data-integrity bug in your current
   production databases**, not a 19.5 issue. See §3.5 — audit this first.
4. Odoo now ships **first-party source-rewriting migration scripts** (`odoo/upgrade_code/`),
   which did most of the mechanical work here and should be used for every future version bump.

---

## How this was verified

Findings are grounded in three things, in this order of authority:

1. **Source diff** of `odoo/` core between a fresh `19.0` branch clone and the `master` clone.
2. **Live import test** inside the 19.5 venv (`importlib.import_module`) for every module path claimed removed.
3. **Odoo's own migration tooling** — `odoo-bin upgrade_code` (`odoo/upgrade_code/*.py`), run against the real modules.

Where a claim could not be verified, it is marked *unverified*. The two blog links
(ahex.co, erpsoftapp.com) were read and contained **no** technical/breaking-change content —
they cover AI and calendar UX features only. None of the breaking changes below appear in them.

---

## 1. What changed in 19.5 (verified)

### 1.1 Security model rewritten — `ir.model.access` + `ir.rule` → `ir.access`

**The single biggest change.** Both old models are **entirely removed**; there is no
back-compat shim anywhere in the 19.5 codebase.

```
grep "_name = 'ir.model.access'"  odoo/addons/base/models/  ->  (nothing)
grep "_name = 'ir.rule'"          odoo/addons/base/models/  ->  (nothing)
grep "_name = 'ir.access'"        odoo/addons/base/models/ir_access.py:66  ->  found
```

CRUD permissions and record-rule domains are now **merged onto one row**:

| | 19.0 | 19.5 |
|---|---|---|
| File | `security/ir.model.access.csv` | `security/ir.access.csv` |
| Model ref | `model_id:id` → `model_sale_order` (xmlid) | `model_id` → `sale.order` (dotted name) |
| Group ref | `group_id:id` → `group_user` | `group_id/id` → `base.group_user` |
| Permissions | 4 columns: `perm_read,perm_write,perm_create,perm_unlink` = `1/0` | 1 column: `operation` = letters `c` `r` `u` `d` (e.g. `ru`, `crud`) |
| Record rules | separate `<record model="ir.rule">` XML | `domain` column on the same row |

```csv
# 19.0
"id","name","model_id:id","group_id:id","perm_read","perm_write","perm_create","perm_unlink"
"access_x","x","model_decimal_precision","group_system",1,1,0,0

# 19.5
id,name,model_id,group_id/id,operation,domain
access_x,x,decimal.precision,base.group_system,ru,
```

Because the CSV loader derives the target model from the **filename**, a leftover
`ir.model.access.csv` tries to write into a model that no longer exists → module fails to install.

### 1.2 `res.groups.category_id` removed → `res.groups.privilege`

`category_id` no longer exists on `res.groups`. A new model `res.groups.privilege`
(`odoo/addons/base/models/res_groups_privilege.py`) replaces the old
`ir.module.category` grouping.

### 1.3 QWeb `t-esc` and `t-raw` removed

Verified from the directive whitelist, `ir_qweb.py:_directives_eval_order()`:

```python
['elif','else','debug','log','groups','as','foreach','if','call-assets',
 'lang','options','call','att','field','out','tag-open','set','inner-content','tag-close']
```

There is **no `esc` and no `raw`** directive, and only `_compile_directive_out` exists.
Core 19.5 ships 1,324 files using `t-out` and 1 using `t-esc`. This is a hard break, not a deprecation.

### 1.4 `t-call` takes parameters as attributes

```xml
<!-- 19.0 -->
<t t-call="portal.portal_layout">
    <t t-set="breadcrumbs_searchbar" t-value="True"/>
    <t t-call="portal.portal_searchbar"><t t-set="title">Tickets</t></t>
    ...

<!-- 19.5 -->
<t t-call="portal.portal_layout" breadcrumbs_searchbar="True">
    <t t-call="portal.portal_searchbar" title.translate="Tickets"/>
    ...
```

### 1.5 OWL 2 → OWL 3

| 19.0 | 19.5 |
|---|---|
| `import { useState } from "@odoo/owl"` | `import { proxy } from "@odoo/owl"` |
| `this.state = useState({...})` | `this.state = proxy({...})` |
| template: `t-if="state.showWidget"` | template: `t-if="this.state.showWidget"` |
| template: `t-esc="x"` | template: `t-out="x"` |

Component properties must now be addressed through `this.` in templates.

### 1.6 Removed Python import paths

Live-tested inside the 19.5 venv:

| Import | Status | Replacement |
|---|---|---|
| `odoo.osv` / `odoo.osv.expression` | **GONE** | `from odoo.fields import Domain` |
| `odoo.tools.query` | **GONE** | `odoo.orm.query` |
| `odoo.tools.pycompat` | **GONE** | stdlib |
| `odoo.tools.populate` | **GONE** | `odoo/addons/base/populate` |
| `odoo.service.db` | **GONE** | — |
| `odoo.service.security` | **GONE** | — |
| `odoo.tools.cache` | OK (now a package) | unchanged import |
| `odoo.tools.safe_eval` | OK (now a package) | unchanged import |
| `odoo.http` | OK (now a package) | unchanged import |

### 1.7 Other core changes

- **`res.bank` removed** — only `res.partner.bank` remains.
- **New `card` view type** — `ir.ui.view.type` gains `('card', "Card")`, absent in 19.0.
- **`@ormcache` is transaction-aware** — old-style usage needs the `19.4-00-ormcache-on-transaction` rewrite.
- **`type="base64"` → `type="bytes"`** for binary `<field>` data loaded via `file=`.
- **`_rec_names_search`** now expects a tuple.
- `odoo/upgrade_code/` is **new** — Odoo now ships official source-rewriting migration scripts.

### 1.8 View schema (RNG) changes

| Schema | Change |
|---|---|
| `calendar_view.rng` | `date_delay` **removed**, replaced by `schedule`; new `<popover>` element (`card_id`, nested `<field>`, `<templates>`) |
| `list_view.rng` | new `<column>` element grouping several fields under one header (`name`, `string`, `column_invisible`, `width`) |
| `common.rng` | buttons gain `icon_class` + `confirm-title`; `<filter>` gains a nested/parent form; new `column_invisible` / `invisible` |
| `search_view.rng` | **unchanged** from 19.0 |

---

## 2. What is fixed now (already applied)

All applied 2026-08-31. Backup of the original state: `custom_addons.pre-19.5-migration-backup/`.
After every step: **728 Python files parse, 694 XML files parse, 0 errors.**

### 2.1 Automated via Odoo's official `upgrade_code` scripts

| Script | Files | What it did |
|---|---:|---|
| `owl3-migration` | 55 | `useState`→`proxy`, `state.x`→`this.state.x`, `t-esc`→`t-out` in OWL templates |
| `19.4-00-ir-access` | 26 modules | `ir.model.access.csv` → `ir.access.csv`, `ir.rule` records merged into the `domain` column, manifests rewritten |
| `17.5-01-tree-to-list` | 45 | `tree`→`list` (tags, `view_mode`, `tree_view_ref`, xpaths) |
| `18.5-00-domain-dynamic-dates` | 49 | domain date-expression modernization |
| `18.1-02-route-jsonrpc` | 22 | `@route(type='json')` → `'jsonrpc'` |
| `18.1-00-sql-constraint` | 21 | `_sql_constraints = [...]` → `models.Constraint(...)` |
| `19.1-00-t-call` | 17 | nested `<t t-set>` collapsed into `t-call` attributes |
| `19.3-00-base64-in-xml` | 6 | `type="base64"` → `type="bytes"` |
| `19.4-00-ormcache-on-transaction` | 1 | `healthcare_system/models/menu_visibility.py` |
| `18.5-00-deprecated-properties` | 2 | `healthcare_system` patient / product_return_wizard |

**Security migration result:** 0 `ir.model.access.csv` remain, 26 `ir.access.csv` created,
`ir.rule` records 106 → 0 in loaded files. Verified: **no core files were touched**, and security
XML files were *deleted* only where they contained nothing but `ir.rule` records — files that also
define `res.groups` were *updated* and kept.

Two quirks worth knowing (see also §6): `owl3-migration` is not idempotent in one pass, and
`19.4-00-ir-access` silently skipped 4 modules on the first batch run but processed them on a
second pass — **always re-run and verify counts rather than trusting one run.**

### 2.2 Manual fixes (not covered by any script)

| Item | Files | Fix |
|---|---:|---|
| `t-esc` / `t-raw` in server-side QWeb | 1,735 + 2 | bulk `t-esc=`→`t-out=`; the 2 `t-raw` handled individually (both `fields.Html`, so they return `Markup` and render raw correctly under `t-out`) |
| **`res.groups.users` → `user_ids`** | 5 | field renamed in 19; 2 further sites already had a safe `'user_ids' in group._fields` fallback |
| **`groups_id` → `group_ids`** | 4 XML + 1 PY | renamed on `res.users`, `ir.actions.act_window`, `ir.actions.report`, `ir.ui.menu`. Core 19.5 uses `group_ids` in 99 XML files and `groups_id` in **0** |
| **`res.groups.category_id` → `privilege_id`** | 3 | added a `res.groups.privilege` record carrying the `category_id`, groups now point at it (`dbsl_birthday`, `uptime_monitor`, `dbsl_pharma_product_proposal`) |
| `attrs=` on a button | 1 | `dbsl_payment_bkash` — converted to `invisible="..."`; the neighbouring button already used the modern form, so this line was simply missed in the 17.0 migration |
| Malformed XML | 7 | see §3.2 |
| Manifest versions | 28 | `19.0.x` → `19.5.x` |

### 2.3 Two pre-existing bugs found and fixed along the way

Neither is related to 19.5; both were already broken.

1. **`odoo_messenger_api/controllers/fleet.py:290`** — a genuine **Python SyntaxError** (an
   unclosed `('expiration_date', …` tuple plus a stray `]`). A SyntaxError at import time means
   **the entire module could never load, on any Odoo version.** The surrounding
   `date.today().replace(day=1).__class__(…).__class__.fromordinal(today.toordinal() + 30)`
   chain provably collapses to "today + 30 days"; rewritten as
   `date.fromordinal(today.toordinal() + 30)` with the brackets corrected.
2. **`dbsl_journal_entry_print/views/invoice_preview_fix.xml`** — removed entirely. It patched an
   `account.report_invoice_document_preview` crash (`o.tax_totals` being `False`) that **core 19.5
   has since fixed itself**: both call sites are now guarded (`t-if="o.tax_totals"` and
   `t-if="o.tax_totals and o.tax_totals.get(...)"`). Core also moved the parameters onto the
   `t-call`, so 2 of the patch's 3 xpaths no longer matched — which would have failed the install
   outright with "Element cannot be located in parent view".

---

## 3. What is still blocking

### 3.1 Security migration — affects 26 of 28 modules

**931 ACL rows + 106 `ir.rule` records = 1,037 records** must be converted to `ir.access.csv`.

Odoo's `19.4-00-ir-access` script automates this, but it **currently crashes** on
`dbsl_journal_entry_print/views/invoice_preview_fix.xml` (see 3.2) before it can run.
**Fix the XML first, then the ACL migration is largely automatic.**

Only `dotbd_meta_pixel_capi` and `dotbd_tiktok_pixel_eapi` have no ACL file.

### 3.2 Malformed XML — 7 files, pre-existing (breaks on 19.0 too)

These are **not** 19.5 regressions. They are invalid XML today.

| File | Defect |
|---|---|
| `dbsl_journal_entry_print/views/invoice_preview_fix.xml:29` | Python-style `\"` backslash escaping inside an XML attribute — invalid. **Blocks the ACL migration tool.** |
| `healthcare_system/views/doctor_login_views.xml` | whole file incl. `<odoo>` root commented out → no root element |
| `healthcare_system/views/icu_bed_login_view.xml` | same |
| `healthcare_system/views/medical_billing_login_view.xml` | same |
| `healthcare_system/views/reception_login.xml` | same |
| `healthcare_system/views/hospital_icu_booking_line_view.xml` | `<!--odoo>` typo + nested comment (`--` inside a comment) |
| `healthcare_system/views/kiosk_templates.xml` | empty file (0 bytes) |

If these are still listed in `__manifest__.py` `data`, the modules cannot install on any version.

### 3.3 `t-esc` / `t-raw` — 1,735 + 2 occurrences in server-side QWeb

The OWL migration only covered `static/src/**`. Backend reports, portal pages and QWeb templates
still use `t-esc`, which **no longer renders** in 19.5.

| Module | t-esc | t-raw |
|---|---:|---:|
| healthcare_system | 694 | 0 |
| dotbd_hr_hikvision_attendance_suite | 362 | 0 |
| dotbd_hr_zk_attendance_suite | 362 | 0 |
| qa_bug_tracker | 176 | 0 |
| dotbd_helpdesk_community | 32 | 2 |
| dbsl_pharma_product_proposal | 30 | 0 |
| dbsl_steadfast_courier | 23 | 0 |
| dotbd_face_attendance | 17 | 0 |
| dotbd_tiktok_pixel_eapi | 17 | 0 |
| dbsl_journal_entry_print | 10 | 0 |
| others (6 modules) | 2 each | 0 |

Mechanically fixable (`t-esc=` → `t-out=`), but **review `t-raw` by hand** — it did not escape
output, so a blind rename changes escaping behaviour and can introduce XSS.

### 3.4 Individually broken items

> **Corrections to this section after deeper checking — two entries below were wrong:**
>
> - **`dbslmh_otp_auth` / `odoo.osv` is NOT a blocker.** The import is *lazy*, sitting inside an
>   `if isinstance(domain, list):` branch that only executes on Odoo 18. On 19+,
>   `_get_login_domain` returns a `Domain` object, so the branch never runs and the import never
>   executes. The file already does `from odoo.fields import Domain` at line 5. Deliberate
>   back-compat — **left as-is**.
> - **`<tree>` was removed in 17.5, not 19.5.** Odoo 19.0's `ir.ui.view.type` selection is already
>   `list`-only, so this was a pre-existing break. Fixed via `17.5-01-tree-to-list` (45 files —
>   far more than the 1 file a `<tree` grep finds, because it also covers `view_mode="tree,form"`,
>   `tree_view_ref` and xpath expressions).

| Module | File | Issue |
|---|---|---|
| ~~`dbslmh_otp_auth`~~ | `models/res_users.py:28` | **Not a blocker** — see correction above. |
| `dbsl_payment_bkash` | `views/bkash_transaction_search_views.xml:40` | `attrs="{'invisible': ...}"` — removed in **17.0**; `ir_ui_view.py:504` raises `ValidationError`. Pre-existing break. |
| `healthcare_system` | `views/product_return_wizard_views.xml:31,44` | `<tree>` → `<list>`. Removed in **17.5**, not 19.5 — `ir.ui.view.type` in 19.0 is already `list`-only. Pre-existing break. Fixable with `--script=17.5-01-tree-to-list`. |
| `dbsl_pharma_product_proposal` | `security/pharma_proposal_groups.xml:13,19,26` | `res.groups` `category_id` → `privilege_id` |
| `uptime_monitor` | `security/uptime_monitor_security.xml:15,21` | same |

`dotbd_hr_hikvision_attendance_suite` already handled `category_id` (removed with a comment).

### 3.5 Pre-19.0 legacy debt still present — 140 files

Found by running the older `upgrade_code` scripts. These predate 19.5; the modules carry
unmigrated debt from 17.5/18.x. Severity verified individually — **they are not all breakages**:

| Debt | Files | Verified severity |
|---|---:|---|
| **`_sql_constraints` (old list format)** | 21 | 🔴 **Silently dropped — and this is already live on 19.0.** Both `19.0` and `19.5` `orm/model_classes.py` log *"Model attribute '_sql_constraints' is no longer supported"* and **ignore it**; the constraint is never created. No crash, so it is easy to miss. **These constraints are almost certainly already absent from your current production 19.0 databases**, meaning duplicate/invalid rows may already exist. This is a present-day data-integrity bug, not a 19.5 migration item. |
| **`tree` references** (`view_mode="tree,form"`, `tree_view_ref`, xpath `//tree`, `<tree>`) | 45 | 🟠 Breaks at runtime. `_check_view_mode` only validates duplicates/spaces, so it installs fine — but `ir.ui.view.type` has no `tree`, so the action finds no view when opened. |
| **domain dynamic dates** | 50 | 🟡 Unverified severity — modernization of date expressions in domains. |
| **`@route(type='json')`** | 22 | 🟢 **Still works.** `http/routing_map.py:189` treats it as a deprecated alias to `jsonrpc` and warns. Cosmetic for now. |
| **deprecated properties** | 2 | 🟡 `healthcare_system/models/{patient,product_return_wizard}.py` |

Affected by `_sql_constraints` (the important one): `dbsl_info_board`, `dbsl_pharma_medicine_database`,
`dbsl_pharma_product_proposal`, `dbsl_steadfast_courier`, `dotbd_meta_pixel_capi`, `healthcare_system` (8 files),
`messenger` (3), `odoo_messenger_api` (2), `uptime_monitor`, `website_slides_external_video`.

All five are auto-fixable:
```bash
--script=18.1-00-sql-constraint      # do this one first
--script=17.5-01-tree-to-list
--script=18.5-00-domain-dynamic-dates
--script=18.1-02-route-jsonrpc
--script=18.5-00-deprecated-properties
```

### 3.6 Not a problem — checked and clear

- **All `depends` resolve** in community 19.5 (652 core + 860 enterprise modules checked). No removed/renamed dependencies.
- No `res.bank` usage.
- No `@api.one` / `@api.multi`.
- No dead imports (`odoo.tools.query`, `pycompat`, `populate`, `service.db`, `service.security`).
- No `_rec_names_search` overrides.
- No `t-call-assets`.
- No `date_delay` in the 12 calendar views present.

### 3.7 Unresolved — `<group expand="0">` in search views (19 occurrences)

**Status: not a 19.5 regression, but likely broken on both 19.0 and 19.5.** Reported separately
because I could not verify it conclusively either way.

- `search_view.rng` is **byte-identical** between 19.0 and 19.5, and declares `<group>` with only an
  optional `string` attribute — RELAX NG rejects undeclared attributes, which implies `expand` fails.
- Neither 19.0 nor 19.5 core uses `<group expand=` anywhere (0 occurrences in both).
- A previous real install failure (2026-08-22, `dotbd_ecommerce_connector`) hit exactly this and
  required removing `expand` — that is the strongest evidence available.
- My attempt to reproduce it by validating the arch against the RNG directly was **inconclusive**:
  the known-good control case failed identically, so the harness did not reflect how Odoo validates.

**Recommendation:** drop the `expand` attribute (use a bare `<group string="Group By">`, as core does).
It is zero-cost to change and removes the doubt. Affected: `odoo_messenger_api`,
`dbsl_pharma_product_proposal` (×2), `dbsl_pharma_medicine_database`, both attendance suites, and others.

---

## 4. What can be added (new 19.5 capabilities worth adopting)

| Capability | Where it helps here |
|---|---|
| **`<popover>` in calendar views** (`card_id`, nested fields, `<templates>`) | 12 calendar views across `installment_management`, `qa_bug_tracker`, `uptime_monitor`, `dbsl_birthday`, both attendance suites, `healthcare_system` surgery schedule — richer hover cards without a custom OWL widget |
| **`<column>` in list views** — several fields under one header, with `width` | Wide operational lists in the attendance suites, `dbsl_steadfast_courier`, `healthcare_system` |
| **Nested `<filter>` groups in search views** | The many "Group By" search views currently using flat filters |
| **`icon_class` / `confirm-title` on buttons** | Replaces hand-rolled confirm dialogs |
| **New `card` view type** (new in 19.5) | Dashboard-style record cards without a custom OWL component — relevant to `dbsl_info_board`, `uptime_monitor`, the attendance dashboards |
| **Unified `ir.access` domain column** | Collapses the 106 separate `ir.rule` records into the ACL rows — genuinely less code to maintain |
| **`odoo-bin upgrade_code`** | Keep using it for every future version bump; it is now first-party tooling |

---

## 5. Per-module status

Legend: **B** = blocker, ✓ = clear

| Module | ACL rows | ir.rule | t-esc | Other blockers | Overall |
|---|---:|---:|---:|---|---|
| dbsl_birthday | 5 | 0 | 0 | — | ACL only |
| dbsl_info_board | 9 | 0 | 0 | — | ACL only |
| dbsl_journal_entry_print | 1 | 0 | 10 | **B** malformed XML (blocks ACL tool) | **High** |
| dbslmh_otp_auth | 2 | 0 | 0 | **B** `odoo.osv` import | **High** |
| dbsl_payment_aamarpay | 6 | 0 | 2 | — | Low |
| dbsl_payment_bkash | 17 | 0 | 2 | **B** `attrs=` | **High** |
| dbsl_pharma_medicine_database | 33 | 0 | 2 | — | Low |
| dbsl_pharma_product_proposal | 28 | 7 | 30 | **B** `category_id` | **Medium** |
| dbsl_steadfast_courier | 49 | 23 | 23 | — | Medium |
| dotbd_face_attendance | 38 | 5 | 17 | — | Medium |
| dotbd_helpdesk_community | 20 | 6 | 32 (+2 raw) | review `t-raw` escaping | Medium |
| dotbd_hr_hikvision_attendance_suite | 132 | 14 | 362 | — | **High** (volume) |
| dotbd_hr_zk_attendance_suite | 142 | 14 | 362 | — | **High** (volume) |
| dotbd_meta_pixel_capi | 0 | 0 | 2 | — | ✓ Lowest |
| dotbd_pos_product_modifier | 2 | 0 | 0 | — | ACL only |
| dotbd_tiktok_pixel_eapi | 0 | 0 | 17 | — | Low |
| employee_information_form | 4 | 0 | 0 | — | ACL only |
| fraud_check_bd | 4 | 1 | 0 | — | ACL only |
| healthcare_system | 243 | 25 | 694 | **B** 6 malformed XML, `<tree>` | **Highest** |
| installment_management | 114 | 7 | 0 | — | ACL only |
| messenger | 7 | 0 | 2 | — | Low |
| mutho_sms_odoo | 4 | 0 | 0 | — | ACL only |
| odoo_cors_middleware | 3 | 0 | 0 | — | ACL only |
| odoo_messenger_api | 26 | 0 | 0 | — | ACL only |
| qa_bug_tracker | 16 | 2 | 176 | — | Medium |
| shurjopay_odoo | 5 | 0 | 2 | — | Low |
| uptime_monitor | 16 | 2 | 0 | **B** `category_id` | Medium |
| website_slides_external_video | 5 | 0 | 0 | — | ACL only |

**9 modules are clean apart from the ACL migration:** `dbsl_info_board`, `dotbd_pos_product_modifier`,
`employee_information_form`, `fraud_check_bd`, `installment_management`, `mutho_sms_odoo`,
`odoo_cors_middleware`, `odoo_messenger_api`, `website_slides_external_video`.

---

## 6. Recommended order of work

1. **Fix the 7 malformed XML files** (§3.2). Smallest task, unblocks everything else.
   For the 4 fully-commented-out `healthcare_system` files, either delete them and drop them from
   `__manifest__.py`, or replace the content with a valid empty `<odoo></odoo>`.
1b. **Run `18.1-00-sql-constraint` (§3.5) — and audit your live 19.0 databases.** This one fails
   *silently on 19.0 as well*, so the constraints are likely already missing in production today.
   Before assuming it is only a source-code issue, check the real tables:
   ```sql
   \d+ <table>                        -- are the expected unique/check constraints present?
   SELECT conname FROM pg_constraint WHERE conrelid = '<table>'::regclass;
   ```
   If a constraint is missing, **check for duplicate rows that should not exist** before re-adding it —
   re-creating the constraint will fail while violating rows are present.
2. **Run the ACL migration:**
   ```bash
   cd /home/odoo-dbsl/Downloads/odoo/odoo_19.5.20260831
   PYTHONPATH="odoo-19.5.post20260831" ./venv/bin/python \
     odoo-19.5.post20260831/odoo/cli/upgrade_code.py \
     --addons-path="$PWD/custom_addons" --script=19.4-00-ir-access --dry-run
   ```
   Review, then re-run without `--dry-run`. **Do not blind-apply** — this rewrites the permission
   model; verify group/domain mapping per module afterwards.
3. **Bulk `t-esc` → `t-out`** (§3.3). Handle the 2 `t-raw` in `dotbd_helpdesk_community` manually.
4. **Fix the 5 individual items** in §3.4.
5. **Bump manifest versions** — all 28 are still `19.0.x`.
   (Relevant on Odoo.sh: a new stored field with an unchanged manifest version causes `UndefinedColumn`.)
6. **Install-test module by module**, cheapest first — start with the 9 ACL-only modules.
7. Only then consider adopting the §4 additions.

> **Important:** always run `upgrade_code` **standalone** (`python odoo/cli/upgrade_code.py`), not via
> `odoo-bin upgrade_code`. Through `odoo-bin` the `--addons-path` is silently expanded to the entire
> core addons tree, which rewrites thousands of core files and takes minutes.

---

## 7. Environment reference

| | Path |
|---|---|
| Community preview | `odoo_19.5.20260831/` (db `odoo195ce`, menu entry **9**) |
| Enterprise preview | `odoo_19.5+e.20260831/` (db `odoo195ee`, menu entry **10**) |
| Upstream checkouts | `odoo-master/`, `enterprise-master/` (branch `master`) |
| Pre-migration backup | `odoo_19.5.20260831/custom_addons.pre-19.5-migration-backup/` |
| Launcher | `./run-odoo.sh 9` or `./run-odoo.sh 10` |

Your 19.0 instances (`odoo_19.0.20260626`, `odoo_19.0+e.20260626`) were **not** touched. Do not apply
these rewrites there — OWL3 / `t-call` / `ir.access` changes would break them on 19.0.
