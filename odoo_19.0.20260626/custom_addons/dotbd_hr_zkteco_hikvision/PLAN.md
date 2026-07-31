# PLAN.md — dotbd_hr_zkteco_hikvision

Combined "master" attendance suite that supports **both** ZKTeco (pyzk/TCP +
ADMS push) and Hikvision (ISAPI/HTTP) devices from one Odoo install, one
database, one payroll engine, one dashboard.

Source modules (not modified by this plan, kept as standalone legacy
options):
- `dotbd_hr_zk_attendance_suite`
- `dotbd_hr_hikvision_attendance_suite`

This document is the honest starting point: what has to change, why it is
hard, and what order to do it in. Read [TODO.md](TODO.md) for the live task
list and [CLAUDE.md](CLAUDE.md) for the non-negotiable rules this project
must follow.

---

## The one fact that decides everything

Both source modules were built from the same original codebase. **36 of
their model names are still identical and unrenamed** (payroll engine,
roster, anomaly detection, `daily.attendance`, `biometric.device.log`, and —
the important one — `biometric.device.details` itself, the model the whole
device layer is built on).

Today, that's handled by each module's `pre_init_hook` refusing to install if
the other is already installed, with an honest error message explaining why.
That guard is *why this combined module has to exist* — customers who need
both vendors are currently told to run two separate databases, which is a
real limitation.

Combining them is **not** "depend on both modules and remove the guard." If
you did that, Odoo would merge same-named model classes from both addons
into one registry class, silently splicing ZK fields/methods and Hikvision
fields/methods onto the same table — the exact hazard the guard exists to
prevent, just moved one level up. The combined module has to **own single,
de-duplicated copies of the 36 shared models**, not depend on two modules
that each define their own copy.

Verified inventory of the collision (36 shared names), confirmed by directly
reading both modules' `models/`/`wizard/` files and both `hooks.py` files —
see the research summary in this session's history for the full list. The
short version: the entire `dotbd.*` payroll engine, `daily.attendance`,
`biometric.device.log`, `biometric.device.details`, and about a dozen
report/wizard models collide. `zk.machine.attendance`,
`hikvision.machine.attendance`, and both vendors' transfer/import wizards
(`dotbd.biometric.transfer.wizard` vs `hikvision.biometric.transfer.wizard`)
do **not** collide — those are already uniquely named per vendor.

---

## The good news: most of the collision is mechanical, not logical

Diffing the shared payroll files between the two modules:

| File | Result |
|---|---|
| `dotbd_employee_salary.py` | byte-for-byte identical |
| `dotbd_festive_bonus.py` | byte-for-byte identical |
| `dotbd_salary_template.py` | byte-for-byte identical |
| `dotbd_payslip.py` | differs only in module-qualified strings (`ir.config_parameter` keys, `self.env.ref('<module>.xxx')` XML IDs) |
| `dotbd_salary_certificate.py` | differs only in one module-qualified XML-ID string |
| `dotbd_monthly_statement.py` | differs only in module-qualified config keys |

The payroll/roster/anomaly business logic is **not forked** — it's the same
code with the module name baked into config-parameter keys and `env.ref()`
lookups because each file currently lives in a different addon. That means
de-duplicating those 36 models is mostly "pick one copy, repoint every
module-qualified string to `dotbd_hr_zkteco_hikvision`, delete the other
copy" — a large mechanical pass, not a redesign. Still real work, and easy to
get subtly wrong (see Challenges).

`biometric.device.details` is the one model in the collision set that
**does** need actual redesign, not just repointing — see below.

**Update, found during Phase 1 implementation:** `models/hr_employee.py` (an
`_inherit = 'hr.employee'` extension, not caught by the original `_name`
grep since it doesn't define a new model) has the same shape as
`biometric.device.details` — a mix of shared payroll fields
(`dotbd_payslip_count`, `dotbd_salary_*`, the weekend-day helpers,
`device_id_num`) and vendor-specific biometric enrollment action methods
(ZK: `action_enroll_fingerprint` via ADMS; Hikvision:
`action_enroll_card`/`action_upload_face_to_device`/
`action_capture_fingerprint_isapi` via ISAPI — genuinely different
implementations, not a renamed field). **The vendor-dispatch design in
§"Unified device model, vendor field" below applies to `hr.employee`'s
enrollment actions too, not only to `biometric.device.details`.** Anyone
resuming this project should assume other `_inherit`-only extension files
may have the same shape and re-check with a fresh `grep _inherit` pass, not
just the original `_name` inventory — inherited-model files don't show up in
a `grep _name` search.

---

## Architecture

### 1. Unified device model, vendor field

`biometric.device.details` becomes one model with:

```python
vendor = fields.Selection([('zk', 'ZKTeco'), ('hikvision', 'Hikvision')],
                           required=True, default='zk')
```

- Shared fields stay as-is (`connection_mode`, `attendance_mode`,
  `duplicate_threshold`, `custom_timezone`, capacity/count fields, location
  fields, etc. — these were already identically named in both modules).
- Vendor-specific fields keep their vendor-specific names side by side on the
  same model (`adms_*` block from ZK, `push_*`/ISAPI block from Hikvision,
  ZK's LCD/audio/live-capture fields, Hikvision's door/lock fields) —
  **no attempt to merge `adms_server_url` and `db_scoped_server_url` into one
  field.** They mean different things on the wire (ADMS command-queue polling
  vs ISAPI HTTP Host Notification push) and forcing one field to serve both
  is exactly the kind of complexity the user asked to avoid.
- Business methods that differ per vendor (`action_test_connection`, the
  attendance-download cron logic, user CRUD) dispatch on `self.vendor` at the
  top and delegate to a `_zk_*` or `_hik_*` private method — same pattern
  Hikvision's `_get_isapi()` context manager already uses, just gated by an
  `if self.vendor == 'hikvision':` instead of being the only path.

### 2. Device form: vendor-conditional tabs, one button per vendor

The form view uses `invisible="vendor != 'zk'"` / `invisible="vendor !=
'hikvision'"` on whole `<page>` tabs:

- **ZK devices**: LCD/audio tab, Live Capture tab, ADMS fields, "Users" tab
  with the existing **"Copy Users to Another Device"** button → opens
  `dotbd.biometric.transfer.wizard`, `target_device_id` domain filtered to
  `[('vendor', '=', 'zk')]`.
- **Hikvision devices**: door/lock tab, push-config fields, "Users" tab with
  its own **"Copy Users to Another Device"** button → opens
  `hikvision.biometric.transfer.wizard`, domain filtered to
  `[('vendor', '=', 'hikvision')]`.

**No cross-vendor transfer.** This was an explicit requirement and it also
happens to be the only sane option: a ZKTeco fingerprint template and a
Hikvision face JPEG are not the same kind of data, uid-vs-PIN and
employeeNo-vs-uid are different identity models, and pyzk/TCP vs ISAPI/HTTP
are different transports. Trying to unify them into one wizard would be the
complex, fragile version of this feature — keeping the two existing,
already-tested wizards as-is and just scoping their device pickers by vendor
is the simple version, and it's what was asked for.

### 3. Controllers: merge, don't duplicate

Both modules define `/payroll/dashboard/*`, `/attendance/main/dashboard/*`,
`/attendance/export/status`, and `/attendance/anomaly/dashboard*` with
**identical paths**. In two separate modules that's fine (only one is ever
installed). In one combined module, defining the same route twice raises an
Odoo route-registration error at load time. These need to become **one**
controller method each, vendor-agnostic (they already operate on the
shared/de-duplicated models, so there's nothing vendor-specific to branch
on).

Vendor-specific routes stay separate and prefixed as they already are:
`/zkteco/device/map*`, `/zkteco/attendance/map*`, `/iclock/*` (ADMS) stay
ZK-only; `/hikvision/device/map*`, `/hikvision/attendance/map*`,
`/hikvision/event*` stay Hikvision-only.

### 4. Frontend assets

`attendance_dashboard` and `payroll_dashboard` OWL components/templates are
structurally identical between the two modules (same QWeb `t-name` pattern,
scoped by module name). Take one copy, rescope the `t-name` prefix to
`dotbd_hr_zkteco_hikvision.*`, delete the other. No JS logic changes expected
since both already read from the shared/de-duplicated models.

### 5. QWeb `template_id` budget shrinks further

The Hikvision module already had to shorten `report_review_history` →
`review_history` because `report_dotbd_hr_hikvision_attendance_suite_<id>`
was too close to Postgres' 63-char identifier limit. The new module name
(`dotbd_hr_zkteco_hikvision`) is a different length than either original —
**recompute the budget before naming any report template**, don't assume the
old short names still fit or that new headroom exists.

### 6. Data migration for existing customers

Anyone currently on the standalone ZK or Hikvision module who wants to move
to the combined one needs a migration path: their `biometric.device.details`
rows need a `vendor` value backfilled (trivial — the source module tells you
which), and — because the combined module owns different `ir.model.data` XML
IDs for the de-duplicated models — a `noupdate` / XML-ID remapping step so
Odoo's module-uninstall-on-switch doesn't cascade-delete their data. This is
its own migration script, written after the merge is stable, not before.

---

## Phased build order

1. **Model de-duplication pass** (the 36 shared models): copy one version
   into the new module, repoint every module-qualified `ir.config_parameter`
   key and `env.ref()` XML ID, delete the duplicate. Payroll engine first
   (lowest risk, already proven identical), then roster/anomaly, then
   `daily.attendance` / `biometric.device.log` last (most other models
   depend on these).
2. **`biometric.device.details` redesign**: add `vendor` field, merge the
   field lists side-by-side (no field-level merging), split business methods
   by vendor dispatch.
3. **Vendor-specific device layer**: bring in `zk.machine.attendance` +
   pyzk/ADMS code and `hikvision.machine.attendance` + `hikvision_isapi.py`
   unchanged (no collision, no redesign needed).
4. **Transfer wizards**: bring in both existing wizards unchanged except for
   adding the `vendor` domain filter on their device Many2one fields.
5. **Device form view**: vendor-conditional tabs, per-vendor transfer
   button placement (mirrors what both standalone modules already do on
   their own device forms).
6. **Controllers**: merge the four colliding routes into single
   implementations; keep vendor-prefixed routes as-is.
7. **Frontend assets**: one copy of each dashboard component, rescoped.
8. **Fresh-install test discipline**: every phase gets a scratch-DB `-i`
   install test, not just `-u` — this session already found one real
   fresh-install-only bug (menu load order) in both source modules that
   `-u` testing completely hid. Assume the same trap exists here until
   proven otherwise.
9. **Docs & pricing**: `BIOMETRIC_TRANSFER.md`/index.html-equivalent update,
   `docs/ISAPI_REFERENCE.md` carried over from Hikvision, manifest price
   bump (+$20/version per the original ask) once the module is functionally
   complete — not before.
10. **Migration script** for existing single-vendor customers who want to
    switch (see §6 above) — last, once the schema is stable.

---

## Update, found during Phase 1 implementation (2026-08-01): `biometric.device.details` is a much bigger blocking dependency than scoped

The original phase order (payroll → device model redesign → vendor layer)
assumed only `biometric.device.details`'s *own* features waited on Phase 2.
In practice, six other Phase-1 files have a hard dependency on it and had to
be deferred mid-phase:

- **Field-level blockers** (a `Many2one`/`Many2many` pointing at
  `'biometric.device.details'`) — Odoo validates `comodel_name` at registry
  setup, so this crashes the whole install immediately, not just when the
  field is used: `attendance_report_wizard.py`, `employee_attendance_sheet_wizard.py`,
  `biometric_device_log.py`, `biometric_log_cleanup_wizard.py`,
  `attendance_download_wizard.py`.
- **SQL-view blockers** (an `_auto = False` model whose `init()` runs
  `CREATE VIEW ... FROM biometric_device_details` directly against Postgres)
  — worse than a field, because it doesn't even show up as a suspicious
  field type; you only catch it by grepping for the underscored SQL table
  name, not the dotted ORM model string: `daily_attendance.py`,
  `attendance_anomaly_analysis.py`.

All six are written and sitting on disk, deliberately not imported (see the
NOTE blocks in `models/__init__.py` and `wizard/__init__.py`). This means
**Phase 2 should be prioritized immediately after Phase 1's remaining
mechanical items**, not treated as "whenever" — it's unblocking six files,
not just its own device form.

## Update, Phase 2 landed (2026-08-01): rescoped from the plan below, and why

Reading both source files' `biometric_device_details.py` in full — not just
grepping field names — found 5324 (ZK) + 4168 (Hikvision) lines, ~250
combined methods, ~4000 diff lines. The pyzk/ADMS and ISAPI/Push transport
code lives directly in this one model, not in separate files as the phase
plan below assumed. A hand-merge of that scale, done carefully enough to
trust without extensive per-method testing, is not a same-session task.

Phase 2 as actually delivered: the **full, correct field schema** (vendor
field + every shared/merged/vendor-exclusive field, verified via AST-level
diffing before copying — not manual eyeballing) plus **only the compute
methods that were safe to merge now** — either truly identical logic, or
logic that only touches already-installed models. Two fields
(`device_attendance_count`, and a dropped `log_raw_count`) use a defensive
`'model_name' in self.env` guard so they read as 0 instead of crashing
until Phase 3 lands the vendor attendance models.

This was enough to unblock all six Phase-1 stragglers, because none of them
actually call the ~250 still-missing action methods at install time — they
only needed the model and its basic fields to *exist*. The ~250 methods
(`action_test_connection`, ADMS handshake processing, ISAPI calls, live
capture, LCD/audio, door control, user CRUD, template download/upload) are
now Phase 3's real scope, itemized by an AST-generated method-name diff in
TODO.md — not a vague "port the rest," an actual list to check off.

**Lesson for whoever continues this**: before scoping any phase from a
field-name or model-name grep, actually open the file and check its size.
The original phase plan's confidence that Phase 2 was "add a field, dispatch
a few methods" came from the field-level research in this document, which
never established how many *methods* existed or how large the file was.

## Challenges

1. **The 36-model de-duplication is the real project.** Not hard
   individually, but there are 36 of them, each touching config-parameter
   keys and XML-ID references that fail *silently* if missed
   (`get_param()` returns a default instead of erroring; only `env.ref()`
   raises loudly). This is the single biggest source of subtle bugs in this
   plan.
2. **`biometric.device.details` needs real design work**, not just a merge
   — every method that currently assumes "the only vendor" needs an explicit
   vendor branch, and it's easy to miss one (it'll work fine for whichever
   vendor you tested last and silently misbehave for the other).
3. **Controller route collisions** are a hard Odoo error at module load if
   missed, so this one at least fails loudly and early — but the four
   shared routes need real merging, not copy-paste-first-wins.
4. **QWeb template_id length budget** is a recurring, easy-to-forget trap in
   this module family; the new module name changes the arithmetic again.
5. **Testing surface roughly doubles** — every device-layer test now needs
   both a ZK and a Hikvision device (or mock) to prove vendor dispatch
   didn't regress the other vendor.
6. **Migration for existing customers** is a second, separate project after
   the merge itself — moving live device/attendance data from a standalone
   module's tables into the combined module's de-duplicated tables without
   data loss.
7. **Keeping the guard removed correctly.** The old `pre_init_hook` mutual
   exclusion guard must be deleted from *this* module's install (it doesn't
   apply — there's only one module now) but it stays correct and necessary
   in both *standalone* modules, since they still can't coexist with each
   other or with this combined module using old collision names. Don't
   accidentally weaken the standalone modules' guards while building this.

## Benefits

1. **Solves a real, currently-honest limitation.** Today two vendors on one
   site means two databases. This removes that.
2. **Most of the hard part is already mechanical, not logical** — the
   payroll/roster/anomaly engine is proven identical between the two source
   modules, so the merge is largely string-repointing plus careful testing,
   not a rewrite.
3. **The transfer feature needs almost no new work.** Same-vendor-only was
   already the design in both standalone wizards; this plan only adds a
   `vendor` domain filter, not new transfer logic.
4. **One dashboard, one payroll run, one report set** for mixed-hardware
   sites — a genuine UX improvement over running two apps side by side.
5. **Justifies the combined pricing** the user wants to apply (+$20/version)
   — it is measurably more capability than either standalone module, not a
   relabeling.
