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

## Update, Phase 3 landed (2026-08-01)

The ~250-method gap left open by Phase 2's rescoping is closed. Every
same-named method between the two source files was classified by AST-diffing
the actual source (not guessed): 36 were byte-identical, 13 differed only in
an `ir.config_parameter` module prefix, 13 differed only in a vendor field/
model name or wording, and only 7 were genuinely different transport code
(pyzk/TCP vs ISAPI/HTTP) needing a real dispatcher pair. The lesson from
Phase 2 — "actually open the file before scoping" — paid off here: what
looked like it might need ~70 dispatcher pairs turned out to need 7, because
most of the apparent duplication was config-key branding and field-name
branding, not real logic divergence. See TODO.md's Phase 3 section for the
full breakdown and verification (fresh install + a manual vendor-dispatch
smoke test on scratch DB `zkhik_p3`).

Remaining before this module is genuinely usable: the device form view
(Phase 5 — right now every field/action here is only reachable via
Settings > Technical), the transfer wizards (Phase 4), and the controllers
(Phase 6). Recommend Phase 4 next, since it's the smallest remaining phase
and the transfer wizards were explicitly called out by the user as a
must-have feature from the very first message in this project.

## Update, Phase 4 landed (2026-08-01)

Both transfer wizards are in, same-vendor-only. The plan's assumption of
"minimal new work" mostly held — both wizard `.py` files needed zero logic
changes, only a domain addition — but testing surfaced a real gap the plan
missed: `fields.Many2one(domain=...)` is a UI hint only, not a server-side
guarantee, so "no cross-vendor transfer, ever" needed an actual
`@api.constrains` on both wizards, not just the domain. Verified live via
shell: a cross-vendor pair now raises `ValidationError` regardless of how
the wizard record is created, not just when created through the form.

The plan also assumed existing test suites to re-run (`tcp_test.py`,
`hik_transfer_test.py`) — neither exists in either source module. Corrected
in TODO.md.

Next: Phase 5 (device form view) is now the biggest blocker to this module
being genuinely usable — every field and action landed in Phases 2-4 is
currently only reachable via Settings > Technical or scripted access, with
no menu and no form. Recommend Phase 5 next.

## Update, Phase 5 landed (2026-08-01)

The device form/list/search/menu is in — this module is now genuinely
clickable, not just installable. Same honest-rescoping approach as the
model layer: identical content between the two source views became one
shared page, genuinely different content (ADMS vs Push/ISAPI setup) became
two vendor-gated pages, rather than forcing everything into one page with
branches on every field.

Two real correctness gaps were found and fixed while building this, not
just planning it:
1. `connection_mode` (one Selection field, 4 options, shared by both
   vendors) had no server-side guard against a ZK device being set to
   `push` or a Hikvision device to `adms` — Selection fields can't be
   domain-filtered per record in the view the way Many2one fields can,
   so a `@api.constrains` was added.
2. `action_import_employees_from_device` — one of Phase 3's 7 true
   dispatch-pair methods — was fully implemented for ZK but the original
   ZK view never exposed a button for it (only Hikvision's did). The
   merged Users page now offers it for both vendors.

Also closed before starting this phase (user flagged it, correctly): the
`zk.import.users.wizard` / `hikvision.import.users.wizard` preview wizards
that `action_import_employees_from_device` creates records in existed in
neither Phase 3 nor Phase 4's scope — they were referenced but never
brought in. Both are now in, smoke-tested end-to-end (create wizard line →
import → confirm the `hr.employee` record actually exists).

Remaining: Phase 4's transfer wizards and Phase 5's import wizards are only
reachable via their menu/button now — no automated test suite exists yet
for any of it (Phase 8). Phase 6 (controllers) is the next planned phase.

## Update, Phase 6 landed (2026-08-01)

Controllers merged cleanly — the three true route collisions
(`/payroll/dashboard/*`, `/attendance/main/dashboard/*`,
`/attendance/anomaly/dashboard*`) were, once again, mostly mechanical
(config-key repointing) with one real piece of engineering: three raw
`FROM zk_machine_attendance` SQL queries were switched to
`FROM daily_attendance`, reusing Phase 3's UNION view instead of writing a
second one. The two vendor-only controllers (ADMS push, Hikvision push)
needed nothing but an absolute-import repoint.

The real finding this phase: merging the controllers required reading what
fields they touch, which surfaced a core model — `hr.attendance`'s late
check-in / HR review extension — that no earlier phase had actually
ported, despite Phase 1's `late_check_in.py` depending on it. This is the
same class of gap as Phase 1's `hr_employee.py` discovery: grepping for
`_name =` model definitions finds new models, but misses `_inherit`
extension files unless something downstream forces you to go looking. Now
closed.

`device_map.py` was deliberately deferred to Phase 7 rather than force-fit
into Phase 6 — its code is genuinely vendor-agnostic already (a rarity in
this project) and just needs the vendored Leaflet asset Phase 7 already
plans to bring in; landing the controller without the asset would ship a
broken page.

Remaining before this module is feature-complete: Phase 7 (frontend
assets — dashboards' JS/QWeb templates, Leaflet, device_map), Phase 8 (test
discipline pass across everything built so far), Phase 9 (docs & pricing).

## Update, Phase 7 landed (2026-08-01)

Frontend assets are in and — for the first time this session — actually
verified against a live HTTP server with a real authenticated session, not
just a fresh install. That distinction mattered: two of this phase's real
findings (the missing `hr.attendance` review views, the missing dashboard
client-action records) would install cleanly and only fail the moment a
user actually clicked a button, which a fresh-install check alone would
never catch. Worth keeping this heavier verification step for any future
phase that touches JS/QWeb.

`device_map.py` confirmed the pattern first spotted when it was deferred
out of Phase 6: its logic was already vendor-agnostic in both source
copies, so it became one controller under new routes rather than staying
split — the opposite of the "two vendor-gated pages" approach used for
genuinely-different content elsewhere in this project. Worth remembering
for Phase 9's remaining backlog items (daily_attendance_views.xml,
zk_machine_attendance_views.xml, the payroll menus) — check whether each
one is genuinely vendor-specific before assuming it needs a vendor split.

Module is now functionally complete for day-to-day use: payroll, roster,
anomaly detection, both vendors' device layer, both transfer wizards, the
device form, both dashboards, and the attendance/device map all work
end-to-end. Remaining phases are process, not features: Phase 8 (proper
automated test suite — every phase so far has relied on manual smoke tests
via `odoo shell` and curl, which caught real bugs but isn't a substitute for
tests that run on every future change) and Phase 9 (docs, pricing, the
`static/description/index.html` App Store listing, and a decision on what
happens to the two standalone modules).

## Update, Phase 8/9/10 landed (2026-08-21) — and the check that should have run at Phase 1

Phases 1-7 each scoped their work from what the phase was *about*: "the
payroll models", "the device model", "the controllers". That is a reasonable
way to sequence a merge, and it produced correct work. What it never did was
ask the merely mechanical question — **what files exist in the two source
modules that this module still does not have?**

Asking it at the start of Phase 8 turned up **44 unclaimed files**. Not
loose ends of known areas: whole features nobody had noticed were absent —
the entire `res.config.settings` layer (~60 config parameters that
already-ported code reads), the employee form and every biometric enrolment
action on it, six vendor wizards, the cron jobs, the raw-punch and
ADMS-command views, and both source modules' test suites.

**Run that diff first, not last.** It is now one command, kept in the module
so it cannot be lost:

```bash
./tools/merge_audit/file_diff.sh
```

The phases would have been sequenced the same way — the order in this
document was right — but each would have started knowing its true size,
instead of Phase 8 discovering that Phase 5's device form had three buttons
wired to wizards that did not exist.

### The second lesson: a field diff is not a model diff

Phase 2 verified its field merge by AST-diffing field lists, which was the
right instinct and caught real omissions. But three of the worst bugs found
in this pass were invisible to it, because they are not fields:

1. **`_MINOR_EVENT_VERIFY_METHOD`** — a plain class-level `dict`. Referenced
   by `_verify_method_from_event`, never defined after the merge. Because
   the call sat inside `_ingest_punch`'s `except Exception: return
   'duplicate'` savepoint, **every pushed Hikvision punch was silently
   discarded and logged as a duplicate.** No error, no warning, no missing
   view — just no attendance. A class attribute is neither a field nor a
   method; diff those separately (`tools/merge_audit/class_attr_diff.py`).
2. **Eight methods** dropped from `biometric.device.details`, four of which
   the (unported) push-config wizard called. Method-level AST diffing found
   these the moment it was run — it just had not been run since Phase 3.
3. **Silently *older* copies of shared logic.** The merged model had
   inherited the ZKTeco version of `_compute_device_tz_warning` (missing its
   `@api.depends` entirely, so it never recomputed) and of `_TZ_OFFSET_MAP`
   (mapping fixed device offsets onto DST-observing city zones, moving every
   device by an hour for half the year). Both had already been fixed in the
   Hikvision source. **When two source modules disagree, "they're both the
   same file" is the assumption to check hardest** — one of them may have
   learned something the other has not.

Generalised: when de-duplicating a model, diff *fields*, *methods*, **and**
*class attributes*, and when a method differs, find out which copy is newer
rather than taking whichever module you copied from.

### The third lesson: the tests were the fastest bug-finder available

Both source modules were believed to have no test suite (Phase 4 recorded
that, having looked for two specific filenames). The Hikvision module has
five test files and 153 tests. Porting them took one `sed` pass plus adding
`'vendor': 'hikvision'` to nine device fixtures — and the first run's 24
failures are what surfaced most of the model-layer bugs above, including the
silent push-ingestion failure that no amount of install testing would ever
have shown.

The new `tests/test_vendor_dispatch.py` covers what neither source module
can test, because neither ever has two vendors in one database: per-vendor
defaults and constraints, method dispatch, the cross-vendor guards asserted
at `create()` rather than through the form, the per-vendor enrolment
actions, and the `daily.attendance` UNION. It immediately earned its place
by finding `action_open_transfer_wizard` opening the ZKTeco wizard for a
Hikvision device — a bug the device form's own vendor gating hid, and that
only a server action, menu or API call would have hit.

**179 tests, 0 failures.** Any future change to this module should keep that
true; it is now the cheapest verification available here, well ahead of a
fresh install.

### What is left

Two items, both genuinely outside what can be finished here:

1. ~~**The standalone modules' future**~~ — **decided (2026-08-21): both stay
   on sale as individual products.** This module is a third product, not a
   replacement, so all three `pre_init_hook` guards are permanent rather
   than transitional, and the three-way model-name collision they protect
   against is a permanent property of this family.

   The real cost of that decision is **drift between three copies of the
   same code**, and this session measured it: the ZKTeco module's
   `_TZ_OFFSET_MAP` was *older* than the Hikvision module's, so its
   DST-unsafe timezone mapping came straight into this merge. Back-ported to
   all 7 ZKTeco copies on 2026-08-21 (with the user's go-ahead — AGENTS.md
   forbids editing the standalone modules unasked), along with a second bug
   found during live testing: the ZKTeco transfer wizard imported only
   `pyzk`, silently disabling itself on the `pyzk2` install its own
   `requirements.txt` asks for.

   Worth recording how one of those "drift" claims turned out: this document
   previously also blamed the ZKTeco module for a `_compute_device_tz_warning`
   with no `@api.depends`. Checking before patching showed the ZKTeco module
   has no such field or compute at all — that bug was introduced *here*,
   during Phase 2/3, and attributed upstream from memory rather than from a
   grep. The rule against asserting what a source module contains without
   checking (CLAUDE.md rule 10) applies to one's own earlier conclusions too.

   Practical rule going forward: **when you fix something in any of the
   three, check the other two for the same code.** `tools/merge_audit/`'s
   `model_diff.py` and `class_attr_diff.py` answer that in seconds — they
   compare this module against both sources, so running them after any
   upstream change shows what has diverged in either direction.
2. **The migration path has never been run against a real database.** The
   script (`migrations/19.0.1.0.0/pre-migrate.py`) is written and its vendor
   backfill reasons from evidence already in the database rather than asking
   the installer a question they can answer wrongly. But every database in
   this workspace was a fresh install of this module, so the one thing that
   would actually validate it — restoring a copy of a live standalone-module
   database and running the documented procedure end to end — is still owed.
   Do not run it on production without that.


## Update, live-hardware test (2026-08-21): the bug that only two real devices could show

Everything up to here was verified by fresh installs, 186 passing tests and
scripted end-to-end runs. Then the module was pointed at the user's actual
hardware — a ZKTeco F18 and a Hikvision DS-K1T320EFWX, both reachable, both
in one database — and the first download quietly corrupted the data.

**`hr.employee.device_id_num` is one field, unique per company, and both
vendors match punches on it.** Two terminals numbered independently — the
normal case, because nobody coordinates PINs across brands — reuse IDs for
different people. On these two devices, three IDs collided, and the first
attendance download attributed **158 real punches to the wrong employees**:
109 of *rafit*'s onto *Hasnat Azam*, 49 of *kabir*'s onto *Md Junayed
Hasan*, 1 of *md*'s onto *M.KamrulIslam*. Nothing errored. Nothing warned.
The dashboard looked fine.

This is the deepest kind of merge bug: not a missing file, not a dropped
method, but an **assumption that was true in both source modules and false in
their union**. Single-vendor, "the device ID identifies the person" holds.
Merge two vendors and it stops holding, and every line of code that ever
wrote `search([('device_id_num', '=', pin)])` — code that was correct when it
was written, in both modules — becomes wrong.

The fix uses what the devices already send: ZKTeco's bulk download has
fetched the device roster before the loop starts, and every Hikvision event
carries the person's name inline. A punch whose ID belongs to a
differently-named person is dropped and logged with both names, never
attributed. Per-event names turned out to matter more than a roster lookup
would have: two of the three colliding IDs had already been *deleted* from
the Hikvision device, so there was no roster entry to check — but their
historical punches still carried "rafit" and "md".

Verified by wiping and re-downloading against the live device: 219 punches
stored, all correct; three IDs dropped with an actionable log entry; ID 999
("John", nobody in Odoo) correctly reported as *unmapped* rather than a
conflict. On the ZKTeco device — correctly numbered, all 17 users matching —
**nothing was dropped**, which is the other half of the requirement: a guard
that costs real attendance on a healthy site is not a fix.

### The lesson worth keeping

**Test a merge against the thing it merges.** Seven phases of careful review,
three audit scripts, 186 tests and a scripted end-to-end run all passed
while this was live in the code, because every one of them tested the module
against *itself*. It took ten minutes with two real terminals to find it.

If any future work adds a second identity axis to this module — a second
device family, multi-company device sharing, anything where two sources
number the same people independently — assume the same class of bug exists
and go looking for it with real hardware, not with a fixture.


## ADMS feature-coverage audit (2026-08-22)

Prompted by a user question after watching a competing ZKTeco Odoo module's
demo video: does this module cover old vs new ADMS protocol versions, and is
Hikvision's ISAPI surface fully implemented? Answered by reading the actual
controller/model code, not by guessing:

- **Protocol negotiation is solid.** `controllers/adms_controller.py`'s
  handshake responds correctly to both ordinary Push 2.x firmware and Push
  3.x firmware announcing `PushOptionsFlag=1` (echoing
  `MultiBioDataSupport,MultiBioPhotoSupport` back — without that echo, some
  3.x builds never start uploading ATTLOG).
- **`OPERLOG` is received but discarded.** `_process_operation_log()` only
  extracts timestamps for clock-drift detection; the actual admin-log lines
  (enrolments, user add/delete, admin logins on the device) have nowhere to
  land in Odoo. Not fixed in this pass — flagged as an open item.
- **Outbound command vocabulary is a working subset, not the full ADMS
  surface.** `info`, `reboot`, `set_time`, `sync_user`, `delete_user`,
  `enroll_fp`, `sync_template`, `clear_data`, `custom` exist;
  `CLEAR PHOTO`, `CLEAR ADMIN`, `TESTVOICE`, `POWEROFF`, batch `DATA QUERY`,
  and workcode fields do not. `custom` is an escape hatch for a raw command
  string, but there is no UI for it. Not fixed in this pass.
- **Two real gaps closed this session** (see TODO.md's Phase 8d): no
  per-employee "create user on device" action existed (only a
  company-unscoped bulk one), and a command the device explicitly rejected
  had no retry path at all — only the automatic sweeper for timeouts.
- **Hikvision offline behaviour has a real architectural gap, documented but
  not fixed**: `cron_download()` and the manual "Download Attendance"
  button both explicitly skip `connection_mode == 'push'` devices (correct —
  Odoo genuinely cannot dial a device behind NAT), but that means a push-only
  device that misses delivering an event while offline has **no backfill
  path** in this module. The existing, already-correct answer is to run
  such devices in `hybrid` mode instead of pure `push` — hybrid keeps
  real-time push *and* gets picked up by `cron_download`'s serial-deduped
  ISAPI bulk pull. Whether the DS-K1T320EFWX itself retries a failed push
  is genuinely unverified — nothing in `docs/ISAPI_REFERENCE.md` documents a
  retry/store-and-forward parameter on `HttpHostNotification`, and per this
  module's own rule 1, that is not claimed without probing the device.

## Update, migration-procedure verification (2026-09-07): the documented upgrade path silently ran no migration at all

TODO.md Phase 10 flagged the standalone→combined migration path as
untestable in this workspace for lack of a real production database. Built
synthetic-but-structurally-real substitutes instead: fresh installs of each
standalone module, seeded with devices covering every evidence tier
`pre-migrate.py` checks, then ran the procedure documented at the bottom of
that file exactly as written.

**Found**: step 4 as originally documented (`-i dotbd_hr_zkteco_hikvision`
after re-homing `ir_model_data` and marking the standalone module
`uninstalled`) never invokes `migrate()`. Verified against Odoo core, not
assumed: `odoo/modules/migration.py`'s `MigrationManager.migrate_module()`
returns immediately unless `pkg.load_state == 'to upgrade'`, and a module
installed fresh via `-i` — regardless of how much pre-existing data its
tables already hold from a re-homed predecessor — gets `load_state ==
'to install'`. The install log showed zero output from the script,
including its unconditional closing summary line, and every device landed
on the ORM's plain `vendor` default (`'zk'`) instead of an evidence-based
value. A Hikvision-origin site following the documented steps exactly would
have had every device silently relabeled ZKTeco — the precise failure this
script exists to prevent, reintroduced by the install path around it rather
than by the script itself.

**Why this couldn't be fixed in `hooks.py`**: the natural instinct is a
`pre_init_hook` that detects pre-existing tables and registers the module
into `registry._force_upgrade_scripts` (the mechanism Odoo itself provides
for forcing migration scripts on a non-upgrade install). Checked against
`odoo/modules/loading.py`'s per-module loop before writing any code: the
`'pre'` migration check for a module runs *before* that same module's own
`pre_init_hook` is called (lines ~171-174 vs ~182 in that file), so a
module cannot register itself into that set in time for its own pre-migrate
stage. `post_load` is earlier still but takes no `env`/cr argument at all.
Neither hook is usable here.

**Fix, in the procedure rather than the code**: seed the combined module's
own `ir_module_module` row as `state = 'to upgrade'` with `latest_version`
below `19.0.1.0.0` *before* starting Odoo, then run `-u`, not `-i`. This
gives it `load_state == 'to upgrade'` the normal way — the same field the
`MigrationManager` check reads — so `migrate()` runs exactly as designed,
with no runtime hook logic needed. Re-verified both directions after the
fix: a ZK-origin synthetic set backfilled to `{'zk': 3}` and a
Hikvision-origin set to `{'hikvision': 2}`, both matching seeded ground
truth. `pre-migrate.py`'s worked procedure now documents the corrected
steps and the failure mode inline.

Still open, and still cannot be closed from this workspace: running this
corrected procedure against an actual restored production dump rather than
synthetic data.
