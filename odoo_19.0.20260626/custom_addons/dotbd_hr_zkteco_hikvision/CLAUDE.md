# CLAUDE.md — dotbd_hr_zkteco_hikvision

Combined ZKTeco + Hikvision attendance/payroll master module for Odoo 19,
merging `dotbd_hr_zk_attendance_suite` and `dotbd_hr_hikvision_attendance_suite`
into one installable module that supports both vendors in one database.

Read [PLAN.md](PLAN.md) for the architecture and why it's shaped this way,
[TODO.md](TODO.md) for current state. **Keep both updated as work lands.**

---

## Non-negotiables

1. **This module owns single, de-duplicated copies of the 36 shared
   models** — it does not `depends` on either source module and re-export
   their models. Verified inventory of the collision set (payroll engine,
   roster, anomaly detection, `daily.attendance`, `biometric.device.log`,
   `biometric.device.details`, several report/wizard models) lives in
   PLAN.md §"The one fact that decides everything". If you're about to
   `depends` on `dotbd_hr_zk_attendance_suite` or
   `dotbd_hr_hikvision_attendance_suite` from this module — stop, that's the
   exact hazard the source modules' `pre_init_hook` guards exist to prevent,
   just moved up one level.

2. **Never merge a module-qualified string blindly.** Every
   `self.env.ref('dotbd_hr_zk_attendance_suite.xxx')`,
   `self.env.ref('dotbd_hr_hikvision_attendance_suite.xxx')`,
   `get_param('dotbd_hr_zk_attendance_suite.xxx')` and the Hikvision
   equivalent must be repointed to `dotbd_hr_zkteco_hikvision.xxx` during the
   Phase 1 de-duplication pass (see TODO.md). `env.ref()` typos fail loudly;
   `get_param()` typos fail silently by returning the default — audit these
   with grep, not memory.

3. **`biometric.device.details` gets a `vendor` field, not merged fields.**
   ZK's `adms_*` fields and Hikvision's `push_*`/ISAPI fields sit side by
   side on the same model, unmerged — they describe different transports
   (TCP command-queue polling vs HTTP push) and forcing one field to serve
   both would be the complex version of this module, not the simple one the
   user asked for. Every method that behaves differently per vendor
   dispatches explicitly on `self.vendor` at the top.

4. **No cross-vendor device transfer, ever.** `dotbd.biometric.transfer.wizard`
   (ZK) and `hikvision.biometric.transfer.wizard` (Hikvision) stay two
   separate wizards, each with a `domain="[('vendor','=', ...)]"` filter on
   their device pickers. A ZKTeco fingerprint template and a Hikvision face
   JPEG are not the same kind of data — do not attempt to unify them into
   one wizard or one data format. This was an explicit, repeated user
   requirement, not just a simplification choice.

5. **Controller routes that collide between the two source modules
   (`/payroll/dashboard/*`, `/attendance/main/dashboard/*`,
   `/attendance/export/status`, `/attendance/anomaly/dashboard*`) must be
   merged into single implementations**, not copy-pasted from both sources.
   Odoo raises a hard error on duplicate route registration inside one
   module, so this fails loudly if missed — but merge it correctly the
   first time rather than "first one wins" by accident of file load order.

6. **QWeb `template_id` ≤ 20 characters, recompute the budget for this
   module's name.** The Hikvision module already had to shorten
   `report_review_history` → `review_history` because
   `report_dotbd_hr_hikvision_attendance_suite_<id>` was too close to
   Postgres' 63-char identifier limit. `dotbd_hr_zkteco_hikvision` is a
   different length — don't assume either source module's short names still
   fit, check the arithmetic for every report model you add here.

7. **Fresh `-i` install, not just `-u`, after every phase.** This session
   found a real bug (menu-load-order) in *both* source modules that was
   completely invisible under `-u` on an existing database and only
   surfaced on a genuinely clean install. This module is a large mechanical
   merge with many chances to reproduce that class of bug — test accordingly
   at every phase, not just at the end.

8. **`hooks.py` in this module has no mutual-exclusion guard against
   itself.** The guard pattern from both source modules (refuse to install
   if the other is present) doesn't apply here — this module IS the merge.
   Decide explicitly (see TODO.md Phase 0) whether this module should block
   co-install with the two *standalone* modules, and implement that
   decision deliberately, not by leftover copy-paste of the old guard logic.

9. **Diff fields, methods AND plain class attributes when touching a merged
   model.** Phase 8 found `_MINOR_EVENT_VERIFY_METHOD` — a bare class-level
   `dict` — referenced but never defined after the merge. It sat inside
   `_ingest_punch`'s `except Exception: return 'duplicate'` savepoint, so
   **every pushed Hikvision punch was silently discarded**: no error, no
   warning, no missing view, just no attendance. Field-level and
   method-level AST diffs both missed it because it is neither. All three
   audits now live in `tools/merge_audit/` (`file_diff.sh`,
   `model_diff.py`, `class_attr_diff.py`) with a README listing the
   leftovers that are deliberate decisions rather than omissions — run all
   three before claiming any merge work is finished.

10. **When the two sources disagree, find out which copy is newer — don't
    just keep the one you copied from.** Two real bugs came in this way:
    `_compute_device_tz_warning` arrived without its `@api.depends` (so the
    timezone warning never recomputed) and `_TZ_OFFSET_MAP` arrived as the
    ZKTeco city-name map, which puts a **fixed** detected device offset onto
    **DST-observing** zones and moves every punch by an hour for half the
    year. Both had already been fixed in the Hikvision source. "They're the
    same file" is the assumption to check hardest, not the one to rely on.

11. **Run the tests. They are the cheapest verification here.**
    `python -m odoo -d <db> -u dotbd_hr_zkteco_hikvision --test-enable
    --test-tags /dotbd_hr_zkteco_hikvision --stop-after-init` — currently
    **179 tests, 0 failures**. A clean install proves far less: the push
    ingestion bug above installed perfectly. New device fixtures must set
    `vendor` explicitly, since the field defaults to `'zk'`, and any new
    vendor-dispatching behaviour belongs in
    `tests/test_vendor_dispatch.py` with a branch asserted for **both**
    vendors — per rule 3, a dispatcher tested on one vendor is a dispatcher
    that works for whichever vendor you tested last.

12. **A `domain=` on a relational field is a UI hint, not a rule.** Odoo
    never enforces it on `create()`/`write()`, so any vendor restriction
    that matters needs a real `@api.constrains` alongside the domain — and
    `connection_mode`, being a Selection shared by both vendors, can only be
    guarded that way. Every cross-vendor test in
    `tests/test_vendor_dispatch.py` deliberately asserts at `create()`
    rather than through a form for this reason.

13. **Before declaring any part of this merge complete, run the leftover-file
    diff** (`tools/merge_audit/file_diff.sh` — basename-level, both source
    modules against this one). Scoping a phase from what it
    is *about* is how 44 unclaimed files — the whole settings layer, the
    employee form, six wizards, both test suites — went unnoticed through
    seven phases of otherwise-correct work.

14. **One `device_id_num`, two vendors that number users independently —
    resolved with a per-device mapping, not just guarded.**
    `hr.employee.device_id_num` is UNIQUE per company, so a ZKTeco terminal
    numbering 1..n and a Hikvision terminal numbering 1..m *will* eventually
    claim the same ID for two different people. Confirmed on live hardware:
    ZKTeco F18 user 12 is one person, Hikvision employeeNo 12 is another.

    The first fix (guard-and-drop) stopped mis-attribution but forced the
    admin to renumber hardware and re-enrol biometrics for a clash Odoo can
    represent on its own. **`biometric.device.enrollment`** now records,
    per device, `(device_user_id) -> employee` — so the same ID can mean two
    different people on two different devices, with neither losing
    attendance. Resolution order in `_employee_for_device_user()`:

    1. **The per-device mapping**, if one exists — written from that
       device's own roster at import time, so it is authoritative and
       overrides everything else, including a matching `device_id_num`.
    2. **`device_id_num`**, name-checked against what the device calls the
       ID (`_device_identity_matches()`) — the fallback for the ordinary
       case of one person, one ID, everywhere, which needs no mapping row
       and is why no existing database needs migrating.

    A mapping is created automatically when an "ID Conflict" row is
    imported (the import wizards' `action_import_selected()` now creates
    the colliding user as a *separate* employee and maps them, instead of
    refusing). For a user already **deleted** from the device — so the
    importer cannot see them, but their punch history is still on the
    device — add the mapping by hand under Biometric Devices → Device User
    Mapping.

    **Anything that maps a device ID to an employee must go through
    `_employee_for_device_user()`**, not a bare
    `search([('device_id_num', '=', pin)])` — that bare search is exactly
    the bug this replaces. Both vendors hand you a name for free (ZKTeco's
    `get_users()` roster is fetched before a bulk download; every Hikvision
    event carries the name inline), so `_device_identity_matches()` costs
    nothing to call at the `device_id_num` fallback step.

    Two properties of that name comparison are load-bearing, do not
    "tighten" them: it is **loose** (casefolded alphanumerics, prefix
    match) because devices truncate names to ~24 chars, and it **returns
    True when either name is empty** because a missing name is not evidence
    of a collision. An exact match, or treating no-name as a mismatch,
    would drop real attendance for real employees — worse than the bug it
    guards.

    Verified against the live devices, not just in tests: after mapping,
    a full Hikvision re-download stored **all 378 punches against the
    correct person** — 268 from re-importing the still-enrolled roster, 110
    more (`rafit`, `md`) from hand-mapping the two users already deleted
    from the device.

15. **The two standalone modules are NOT deprecated** (user decision,
    2026-08-21) — they stay on sale as individual products, so all three
    `pre_init_hook` guards are permanent and three near-identical copies of
    the shared code exist on purpose. **When you fix something here, check
    whether the same bug is in the other two**, and vice versa. This is not
    hypothetical: the ZKTeco module's DST-unsafe `_TZ_OFFSET_MAP` and its
    `biometric_transfer_wizard.py` with no `pyzk2` import fallback both came
    into this module unnoticed because they were assumed identical to the
    Hikvision copies. Both were back-ported to the ZKTeco module on
    2026-08-21. `tools/merge_audit/model_diff.py` and `class_attr_diff.py`
    compare in both directions and answer this in seconds.

    Two things a back-port has to get right here: the ZKTeco module ships
    for **15/16/17/18/18e/19/19e — seven folders, not one** — and not every
    file exists in every copy (the transfer wizard is only in 17/18/19/19e).
    Bump each manifest version (or Odoo.sh raises `UndefinedColumn`) and add
    a dated entry to each `doc/RELEASE_NOTES.md`.

    And **check before you assert what a source module contains, including
    when the assertion is your own earlier conclusion.** This file previously
    also blamed the ZKTeco module for a `_compute_device_tz_warning` with no
    `@api.depends`; it has no such field or compute at all, in any of the
    seven copies. That bug was introduced *here* in Phase 2/3.

    AGENTS.md still forbids *editing* the standalone modules without asking —
    check, report, then ask.

---

## Source-module facts this module depends on being true

(Confirmed by direct inspection this session — re-verify if either source
module changes before this project starts.)

- Both source modules' manifests `depends` on the same three modules:
  `base_setup`, `hr_attendance`, `hr_holidays`.
- The payroll engine (`dotbd_employee_salary.py`, `dotbd_festive_bonus.py`,
  `dotbd_salary_template.py`) is byte-for-byte identical between the two
  source modules. `dotbd_payslip.py`, `dotbd_salary_certificate.py`, and
  `dotbd_monthly_statement.py` differ only in module-qualified strings.
- `biometric.device.details` is defined in both with mostly-identical shared
  fields (`connection_mode`, `attendance_mode`, `duplicate_threshold`,
  capacity/count fields, location fields) plus vendor-specific blocks that do
  not share field names (`adms_*` vs `push_*`/ISAPI-prefixed).
- Neither source module's transfer wizard (`dotbd.biometric.transfer.wizard`,
  `hikvision.biometric.transfer.wizard`) collides by name with the other —
  they can be brought into this module unchanged except for the vendor
  domain filter.

---

## Environment

Same as both source modules — see either one's own CLAUDE.md for the
PostgreSQL start command and the `python -m odoo` install invocation (there
is no `odoo-bin`; run from the source root with `--addons-path` pointing at
this module's directory).

## Odoo 19 gotchas that already bit in the source modules

- `ir.actions.report` groups field is `group_ids`, not `groups_id`
- List views are `<list>`, not `<tree>`
- SQL constraints via `models.Constraint`, not `_sql_constraints`
- Bump the manifest version when adding a stored field, or Odoo.sh crashes
  with `UndefinedColumn`
- A field `default=` cannot depend on another field's value, and an
  `@api.onchange` never fires for a record created from code, an import, the
  API or a test. Anything vendor-dependent at creation time needs a `create()`
  override — that is why `port_number` (4370 for ZKTeco, 80 for Hikvision)
  has both an onchange and `_apply_vendor_default_port`.

16. **A device-picking search without a `company_id` filter is a recurring
    bug, not a one-off.** Found and fixed 2026-08-22 in three places at
    once: `hr.employee._adms_capable_zk_devices()` /
    `action_enroll_fingerprint` (ZK), `hr.employee._isapi_capable_device()`
    (Hikvision), and `biometric.device.details.action_adms_sync_users`
    (bulk). All three searched `biometric.device.details` (or
    `hr.employee`) with no company clause, so a multi-company database could
    default an action onto — or bulk-queue commands for — a device or
    employee belonging to a different company. **Any new code that searches
    `biometric.device.details` or `hr.employee` scoped to "this device" or
    "this employee's devices" needs `('company_id', '=', self.company_id.id)`
    explicitly** — Odoo's multi-company record rules restrict what a user
    can *see*, not what a `sudo()` search or an unscoped domain will *return*.

## Working style

- Read PLAN.md before starting any phase — the order matters (payroll
  de-duplication before `biometric.device.details` redesign before
  vendor-specific device layer), and later phases assume earlier ones are
  correct.
- Update TODO.md checkboxes in the same commit/change that does the work.
- When in doubt about whether something is a "collision to de-duplicate" or
  a "vendor-specific thing to keep separate," check PLAN.md's collision
  list first — it was built from a direct `grep _name` inventory of both
  modules, not from memory.
