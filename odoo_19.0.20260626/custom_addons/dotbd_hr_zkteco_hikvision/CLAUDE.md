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
