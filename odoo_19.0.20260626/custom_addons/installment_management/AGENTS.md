# AGENTS.md — Working on installment_management

Guidance for AI agents (and humans) developing this module. Read this before touching code.
Companion docs: INFO.md (module overview), QA_GUIDE.md (manual test checklist),
PLAN.md (roadmap), TODO.md (pending), TASKS.md (work log). Keep ALL of them updated
after every completed step — standing owner instruction.

## Environment

- **Odoo 19 CE**, source at `/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/odoo-19.0.post20260626/` (no `odoo-bin`; run as `python -m odoo` from that directory).
- **Venv**: `/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/venv/`
- **PostgreSQL**: self-contained cluster, no sudo. Start with `bash /home/odoo-dbsl/Downloads/odoo/pg-start.sh`. Socket `/tmp`, port 5432, user `odoo`, trust auth. `psql -h /tmp -p 5432 -U odoo`.
- **Config**: `odoo.conf` one level above the source dir. `db_name = odoo19ce` is the main DB (dbfilter locks to it) — **use a scratch DB for testing**, e.g. `test_fresh_full`.
- **Accounting**: company uses the free `om_account_accountant` suite (at `/home/odoo-dbsl/Downloads/om_account_accountant-19.0.1.0.3`). It sits on standard `account` — all our journal entries appear in its reports. Do not depend on Enterprise accounting.

### Commands

```bash
# Start DB
bash /home/odoo-dbsl/Downloads/odoo/pg-start.sh

# Upgrade module on scratch DB
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/odoo-19.0.post20260626
../venv/bin/python -m odoo -c ../odoo.conf -d test_fresh_full --db_host /tmp \
    --stop-after-init -u installment_management --log-level warn

# Run the module test suite
../venv/bin/python -m odoo -c ../odoo.conf -d test_fresh_full --db_host /tmp \
    --stop-after-init --test-enable --test-tags /installment_management

# Functional testing via shell (pipe a script; end it with env.cr.rollback())
../venv/bin/python -m odoo shell -c ../odoo.conf -d test_fresh_full --db_host /tmp < script.py
```

## Critical gotchas (learned the hard way)

1. **Logs go to the logfile, not stderr.** `odoo.conf` sets `logfile = odoo-server.log`. Test runs look silent on stdout — grep the logfile by PID or db name. `--log-level warn` hides the test-summary INFO lines, but failures still appear as ERROR and Odoo exits non-zero. Piping through `tail`/`grep` masks the exit code.
2. **Odoo 19 ignores `_sql_constraints`.** Declare table constraints as class attributes: `_x_uniq = models.Constraint('UNIQUE(...)', 'message')`.
3. **Search views**: `<group string="..." expand="0">` is invalid in Odoo 19 RelaxNG. Use plain `<group>` with `<filter ... domain="[]" context="{'group_by': ...}"/>` children.
4. **QWeb `%%` gets eaten.** The XML data loader interpolates `%`, so `'%.2f%%' % x` in a `t-out` becomes a broken `'%.2f%'`. Put literal `%` outside the expression: `<t t-out="'%.2f' % x"/>%`.
5. **Report data context**: variables like `date_from` passed via `report_action(data=...)` must be guaranteed by a custom `report.<template_name>` AbstractModel `_get_report_values`, or direct printing (empty data) raises NameError in the template.
6. **`ir.actions.report` groups field is `group_ids`** (not `groups_id`). List views use `<list>` not `<tree>`.
7. **hr personal fields** (identification_id, marital, sex, private_*) are delegated from `hr.version`.
8. **IDE/LSP warnings** "odoo.fields not found" / "modelsModel not found" are false positives (odoo not on the LSP path) — ignore them; trust `python -m py_compile` and a real module upgrade.
9. **Data files with `noupdate="1"`** still CREATE new records on upgrade — safe to append payment types etc.
10. **Menu load order matters**: a `<menuitem parent="...">` must load after the file defining the parent. Menus for new features go in `views/investment_amount_split_views.xml` or another file loaded after `views/investment_menu.xml` (see `__manifest__.py` data order).
11. **First PDF print on a fresh DB** shows the "Configure your document layout" dialog wrapping the report action — that's core Odoo, not a bug.
12. **Upgrade-time setup**: Odoo has no manifest upgrade hook. `hooks.py:_run_setup(env)` (journals, accounts, config params) is re-run via versioned scripts under `migrations/<version>/post-migrate.py`. When a change needs setup to re-run on existing DBs, bump `version` in `__manifest__.py` AND add a migration script.
13. **`res.groups` has NO `category_id` field on this Odoo build** (v19.0.2.1.6
    finding) — it links to a `res.groups.privilege` instead, which itself
    carries `category_id`. Setting `category_id` directly on a `res.groups`
    record raises `ValueError: Invalid field 'category_id' in 'res.groups'`
    at upgrade — and per gotcha #1, that failure is SILENT on stdout (exit
    255, zero output; the real traceback is only in `odoo-server.log`). To
    give a group a proper per-app selector on the Users form: create a
    `res.groups.privilege` record (with `category_id` on IT) and set
    `privilege_id` on the group, not `category_id`. See
    `security/installment_security.xml`'s `res_groups_privilege_installment`/
    `res_groups_privilege_investment` for the pattern.
14. **`res.groups`'s users field is `user_ids`, not `users`** on this build
    (same discovery pass) — `some_group.users` raises `AttributeError:
    'res.groups' object has no attribute 'users'`. Matches the established
    `group_ids`/`user_ids` rename pattern already in `odoo19-api-gotchas`
    memory; this is one more instance of it, on `res.groups` specifically.
15. **Never name a `res.config.settings` field `default_*`** — that prefix is
    reserved by Odoo core (`_get_classified_fields` in
    `addons/base/models/res_config.py`) for an unrelated "set a per-model
    default value" feature requiring a `default_model` attribute. A field
    named that way crashes `default_get`/`onchange` for the WHOLE settings
    model (`Exception: Field ... without attribute 'default_model'`), not
    just that one field — broke every Settings > Installment Management page
    load in production (v19.0.2.1.6, fixed in .7). Applies regardless of
    `config_parameter=` — that attribute does not exempt the name.

16. **This Odoo 19 build's `res.partner` has no `mobile` field** — it was
    merged into `phone` in this version. `t-field="o.partner_id.mobile"` in a
    QWeb report raises `AttributeError` at render time (not at module
    install). `installment_plan.py`'s `_compute_partner_mobile` already
    guards this with `'mobile' in self.env['res.partner']._fields`; new
    partner-facing templates should just omit the row instead of guarding it
    (v19.0.2.1.11, hit while building the Investment Plan PDF report).
17. **Soft-dependency-on-a-field pattern** (v19.0.2.1.11): to optionally use a
    field that only exists when another, NOT-depended-on module happens to be
    installed (e.g. `legacy_agent_code` from `employee_information_a2z`,
    which itself depends on `installment_management` — so the reverse
    dependency is impossible), check `'field_name' in self._fields` at
    runtime rather than adding it to `depends`. See
    `models/hr_employee.py`'s `name_search()` override. Also respect any
    `groups=` restriction already on that field — check
    `self.env.user.has_group(...)` before adding it to a search/read,
    otherwise a user without that group gets an `AccessError` instead of the
    field just being silently skipped.
18. **Cross-model `name_search` widening needs `sudo()` on the derivation
    query, not the final result.** `res.partner.name_search`'s agent-based
    widening (v19.0.2.1.12) searches `investment.record`/`installment.plan`
    to find which customers a matched agent referred — those two models are
    Investment/Installment-group-restricted, so without `sudo()` a plain
    sales user searching a customer by agent mobile hit a hard `AccessError`
    (`You are not allowed to access 'Investor Stake'`), not just an empty
    result. `sudo()` is safe here because the lookup is only used to derive a
    set of partner IDs — no investment/plan field value is ever returned to
    the caller — so it doesn't leak restricted data, it just lets the
    customer-search feature work regardless of the searching user's
    Investment/Installment access level.
19. **`name_search()` overrides do NOT affect list-view search-bar facets or
    any plain domain search.** (v19.0.2.1.13, found during a full-module
    search-filter audit.) A `<search>` view `<field name="employee_id"/>`
    facet, or any code doing `search([('employee_id', 'ilike', value)])`,
    goes through the ORM's domain optimizer
    (`_optimize_relational_name_search` in `odoo/orm/domains.py`), which
    rewrites a relational `ilike` leaf into a `display_name` match — it never
    calls `name_search`. Proven by direct reproduction:
    `env['installment.plan'].search([('employee_id','ilike','+8801...')])`
    returned nothing even though `hr.employee.name_search()` itself matched
    that mobile number correctly. `name_search` overrides ONLY affect the
    Many2one WIDGET's dropdown (which calls `name_search` as an RPC
    directly). To make a list-view search bar match on a field outside
    `_rec_names_search`/`display_name`, add a dedicated non-stored Char field
    with `search='_search_my_method'` whose method builds and returns a real
    domain (see `referrer_contact_search`/`investor_contact_search` on
    `investment.record`, same pattern on `installment.plan`) — a `search=`
    method IS invoked for both facets and raw domain searches, unlike
    `name_search`.
20. **Adding a new bucket to the 100% split equation touches more files than
    it looks like.** (v19.0.2.1.14, Administration Account.) The equation is
    NOT centralized — it's re-derived in parallel in several places that must
    all move together: the shared `ProductTemplate._validate_split_percents`
    validator, BOTH `product_template.py` and `project_project.py`'s
    `_compute_split_commission_percent` (Commission = 100 − everything else,
    duplicated per model), `investment_record._get_amount_split_percents`'s
    `_bucket_dict`, and `investment.amount.split._create_for_investment`'s
    amount computation (which subtracts each bucket from Company's
    remainder). Missing any one of these leaves Commission % silently wrong
    on one side of the equation while looking right on the other — there is
    no single source of truth to grep for, you have to touch all of them.
21. **A commission-record deduction added after Company Commission Deduction
    already existed must be threaded through every place that SPLITS a
    commission.record, not just where it's created.** (v19.0.2.1.14,
    Administration Deduction — same lesson would apply to any 3rd deduction
    added later.) `create()` computing the new field is not enough:
    `commission_withdrawal.py`'s partial-withdrawal proration and
    `commission_balance_adjustment.py`'s partial-debit-recovery split both
    manually prorate `deduction_amount`/`net_amount` on the split-off
    `commission.record` piece — miss updating those and the split piece's
    `administration_deduction_amount` stays stale (either the FULL parent
    value, via `copy()`'s default field copy, or silently zero), breaking
    `net_amount = commission_amount − deduction_amount −
    administration_deduction_amount` on exactly the records that get split,
    which are disproportionately the ones large withdrawals go through.
22. **A commission SEARCH filter used for eligibility (like SB eligible
    employees) doubles as a great input for an "auto-fill" feature — reuse
    it, don't recompute it.** (v19.0.2.1.15, Auto Special Bonus.)
    `_get_sb_eligible_employee_ids()` / `_get_plan_sb_eligible_employee_ids()`
    already existed for validation and the live preview field; `_auto_fill_sb_lines()`
    just calls the same method rather than re-deriving the skipped-upline
    logic a second time. When adding an "auto" version of something that was
    previously manual-only, check whether the manual version's *validation*
    or *preview* code already computes exactly the set you'd auto-select —
    it usually does, in this codebase.
23. **An "auto-fill this list unless the user already touched it" feature
    needs its emptiness check to run on EVERY call site that can populate the
    list, not just the obvious one.** (v19.0.2.1.15.) `_auto_fill_sb_lines()`
    checks `if record.sb_line_ids: continue` and is called from BOTH the
    onchange (draft form) AND `action_confirm()` (safety net for API/import
    paths) — if only one call site had the guard, the other would either
    silently do nothing (onchange never ran) or clobber a manual selection
    (confirm-time call missing the guard). Both must independently check
    emptiness; the guard cannot live in only one caller.
24. **Renaming a user-facing label is NOT the same as renaming a
    `config_parameter` key or a field's Python name — never do the latter for
    a cosmetic rename.** (v19.0.2.1.16, "Commission Deduction" →
    "Agency Deduction".) `config_parameter` values are looked up by literal
    string key (`installment_management.commission_deduction_percent`); if
    the field's `config_parameter=` were renamed to match the new label, the
    live production value saved under the OLD key would become invisible —
    the field would silently reset to its Python default. Only change
    `string=`/help text/error messages/view labels for a display rename;
    leave the field name and `config_parameter=` untouched. The ONE
    exception is an actual `account.account` record's `name` — that IS a
    real stored value users see directly (Chart of Accounts, journal
    entries), so a genuine rename needs an explicit migration to update the
    existing row in place (see `migrations/19.0.2.1.16/post-migrate.py`),
    since `hooks.py`'s account-provisioning only creates-or-keeps, it never
    renames an account that already exists.
25. **When a user's mid-message correction contradicts existing terminology
    already in the same module, flag the collision and confirm rather than
    silently complying or silently overriding.** (v19.0.2.1.16.) The owner's
    first message said "Company Deduction"; a follow-up message mid-turn
    corrected it to "Agency Deduction" — but this module already has an
    unrelated, pre-existing "Agency %" / "Agency Payable Account" concept
    (the actual agency/agent's cut of an investment), so naming the 12.5%
    commission deduction "Agency Deduction" too creates two same-named but
    functionally different things. Paused and asked which name was actually
    intended, named the collision explicitly, and proceeded only after the
    owner confirmed "Agency Deduction" with the collision risk stated
    plainly — don't just pick the more sensible-sounding option unilaterally
    when the user explicitly restated their instruction.
26. **The "live" `odoo19ce` database this environment upgrades/tests against
    is a LOCAL copy on this dev machine — it is NOT the real production
    server.** Discovered 2026-08-03 via an RPC_ERROR pasted from the field:
    the actual production Odoo runs at `161.248.188.208:8090` from
    `/opt/odoo19`, a path/host that does not exist on this machine (confirmed:
    this machine's IP is `192.168.1.113`, `/opt/odoo19` is absent here). Every
    "deployed to live" / "verified on live" claim made by upgrading `odoo19ce`
    on this machine only proves the LOCAL copy is correct — it does NOT mean
    the code has reached production. Code reaches the real server through a
    SEPARATE manual sync step (FileZilla is installed on this machine,
    suggesting SFTP is the normal transfer method) that is outside this
    environment and outside Claude's access (no SSH/SFTP credentials
    configured here for that host). A sync can be partial — e.g. an updated
    `security/ir.model.access.csv` copied without the new `.py` file it
    references, breaking `button_immediate_upgrade` with "No matching record
    found for external id 'model_x'" — so after ANY release that adds new
    files (not just edits existing ones), explicitly call out the full file
    list needed for a correct sync, don't assume "the changes" were fully
    transferred just because the local upgrade succeeded. **Second confirmed
    instance (2026-08-03):** `KeyNotFoundError: Cannot find key
    "commission_dashboard_action" in the "actions" registry" — a JS client
    action (`static/src/js/dashboard/commission_dashboard.js`) correctly
    listed in the manifest here but missing from production's compiled asset
    bundle. Same lesson, plus a new one: JS/static assets need the SAME
    "was it actually synced AND was the bundle regenerated" scrutiny as
    Python files — a file copy alone doesn't refresh Odoo's cached compiled
    JS bundle; the service needs a restart (or the cached `ir.attachment`
    bundle records need clearing) and the browser needs a hard refresh.

27. **Any new blocking `@api.constrains` must be checked against this module's own
    `noupdate="0"` data files before shipping.** `data/investment_data.xml` has
    `noupdate="0"` at its root, so Odoo re-applies every field on its default records
    (the 6 default `hr.job` designations, etc.) on EVERY module upgrade, whether or
    not anything changed. A constraint that's perfectly safe for admin-entered data
    can still break the upgrade if it fires during that resync and the server already
    has unrelated data colliding with the module's own defaults. Real incident
    (2026-08-04): `hr.job._check_hierarchy_level_unique` (v19.0.2.1.18) blocked
    production's `button_immediate_upgrade` outright — production had a manually
    created "Company" job at hierarchy_level 1, and the module's own "Chairman"
    default (also level 1) got re-synced during the SAME upgrade that shipped the
    constraint, so it was blocked by its own module's data before the companion
    migration (which flags such duplicates) ever got a chance to run. Fixed by
    guarding the constraint with `if not self.env.registry.ready: return` — the
    standard idiom for "a module install/upgrade is in progress" — so it only
    applies to live admin edits, never to data loading. **When adding a similar
    constraint in future**, either add this guard preemptively, or explicitly
    verify (e.g. by reproducing a duplicate via raw SQL and running a real
    `-u installment_management` upgrade locally) that nothing in this module's own
    `noupdate="0"` data can trip it.

28. **A designation rule matching does NOT mean a commission RATE will
    resolve — check `get_commission_line`, not just `find_rule`.**
    `designation.commission.rule.find_rule()` matches on (designation,
    project) and falls back to a GLOBAL rule, so it happily returns a rule for
    any project. But the money comes from `designation.commission.line`, whose
    `scope_type` can be 'product' / 'product_category' / 'project' / 'all' —
    and `get_commission_line()` returns EMPTY when a line is scoped to a
    different project/product than the sale. Real incident (2026-08-06, found
    only by restoring the maryland2 production database): every line was
    scoped to one project, two investments were created on another, so
    designations "won" their slots but resolved no rate — empty frozen
    structure, ZERO commission paid, no error, nothing on screen, on a live
    system, unnoticed. Guarded since v19.0.2.1.23 by
    `investment.record._validate_designation_commission_resolvable()`, which
    blocks confirmation when the Commission % pool is positive but nothing
    resolves. **When writing any new code that reasons about "who gets paid",
    resolve the LINE for the actual product/project — never infer payment from
    rule existence alone.**

29. **A designation appearing twice in a chain must be decided ONCE, by its
    nearest occurrence — never let a farther occurrence "retry".** Real
    incident (2026-08-08): `resolve_designation_winners()` only added a
    designation to `seen_designations` when someone actually WON it. So when
    the nearest holder of Joint Director (Md. Rafiqul Islam) was skipped for
    rank-inversion, a SECOND, much farther Joint Director (Md. Abdul Kadir
    Sikder) further up the same chain won the normal commission instead —
    even though he had nothing to do with why the nearer one was skipped.
    The owner's correction was explicit: only the nearest occurrence of a
    designation ever decides its fate; if it's skipped (duplicate or
    rank-inversion), the money bridges down to the nearest real winner below
    it (like a genuinely-missing designation already does), and EVERY
    occurrence of that designation — near or far — becomes SB-eligible.
    Fixed by tracking `first_claim_by_designation` (first occurrence,
    win-or-skip) separately from `seen_designations` (win-only, used by
    bridging). **When resolving "who wins" across a chain where the same
    category/designation/tier can repeat, the decision belongs to the
    nearest occurrence alone — a farther occurrence of the same key must
    never get an independent chance to succeed where the nearer one failed.**

30. **When redesigning a "frozen at confirm, paid as sold" field's meaning,
    prefer ADDING a new field over renaming/reinterpreting the old one —
    even if it means two field-shapes coexist for a while.** Real example
    (v19.0.2.1.27, Special Bonus redesign): `investment.sb.line.share_percent`
    meant "% of a shared pool" (old manual-picking mechanism). The redesign
    needed a different concept — "% of the base amount directly" — for
    system-computed rows. A migration that renamed the column and
    algebraically converted every existing value was fully designed (see the
    git history / earlier plan draft) and then REJECTED: it would have
    changed what an in-flight installment plan (confirmed before the
    upgrade, with payments still due after it) actually pays on its next
    payment, since plan SB is "frozen once, re-applied every payment" — the
    exact kind of behavior-change-for-existing-contracts this module's
    entire "paid as sold" philosophy exists to prevent. Instead: added a new
    `sb_rate` field alongside the untouched `share_percent`, and made
    `mlm.commission.engine.distribute_sb_pool()` branch PER LINE on which
    field is populated. Old rows keep using the old field and the old
    formula, forever; new rows use the new field and formula. Zero
    migration, zero risk to anything already confirmed. **When a rename
    feels "cleaner," ask whether ANY already-confirmed record could still be
    read by future code under the new meaning — if yes, add a field instead
    of renaming one.**

31. **A boolean/enum truthiness check is the wrong way to distinguish "new
    mechanism, legitimately zero" from "old mechanism, never set."** Real bug
    (same v19.0.2.1.27 redesign, caught by regression tests): initial code
    classified `investment.sb.line` rows as "legacy" via `not line.sb_rate`
    — but a genuine NEW-style row for an SB-eligible designation with no
    configured rate anywhere is SUPPOSED to freeze at `sb_rate=0.0` (silent
    zero, visible and auditable rather than silently absent). `0.0` and
    "never set because this is an old row" are indistinguishable by
    truthiness alone, so the check fired the wrong validation path. Fixed by
    checking `not line.designation_id` instead — a field the new mechanism
    ALWAYS sets (even at a zero rate) and the old mechanism never did.
    **When two data-generation eras coexist on one model, distinguish them
    by a field the NEW era always populates as a marker, never by whether a
    value happens to be falsy — a legitimate zero must remain indistinguishable
    from a non-zero value for every OTHER purpose.**

32. **Same additive/zero-migration pattern, applied a second time**
    (v19.0.2.1.29, Extra Commission redesign): the owner wanted an employee's
    `extra_commission_percent` to be payable to OTHER people (recipient
    lines) instead of the employee themselves, going forward — but every
    already-confirmed sale's frozen structure/commission rows must keep
    paying exactly what they already promised. Solution: `employee_id` on
    `investment.commission.structure` / `commission.structure.snapshot` /
    `commission.record` keeps its existing meaning ("who gets paid"); a NEW
    `source_employee_id` field records "whose entitlement this was" only
    when they differ. The branch lives in `_snapshot_commission_structure()`
    (investment) and its plan-side equivalent, decided once, at freeze time
    — `if employee.extra_commission_line_ids: <one row per recipient> else:
    <today's single row, byte-for-byte>`. No column was renamed, no existing
    row was touched, and the only new field is nullable and empty everywhere
    except on Extra Commission rows created after this shipped. Also
    reinforces the module's non-blocking soft-warning family
    (`designation_commission_status`, `sb_designation_status`,
    `extra_commission_lines_status`): a percent-total check that "should"
    match but must never block a save. Where this ONE differed from the two
    template-level precedents: it needed a per-SALE (rupee-amount) check too
    — `extra_commission_agency_status` on `investment.record`, comparing
    actual money on one specific record rather than configured percentages
    on a project/product template — a new shape of check, but the same
    display-only Char-field-in-a-group style, never a constraint.

- **Never pass `default_state` (or other `default_*`) in act_window/doAction contexts
  that open a form whose buttons cascade-create other models.** The context flows into
  `action_confirm` etc., and Odoo applies `default_*` to every `create()` inside —
  `investment.royalty.line` has no 'draft' state, so Confirm crashed with a raw
  ValueError. The investment/plan confirm+funding actions now `clean_context()`
  defensively; keep that in place and don't add new default_state contexts.

- **libsass, not a browser, compiles this module's SCSS — `min()` and `max()` are Sass
  functions there.** `width: min(720px, 100%)` raised "Incompatible units: '%' and 'px'"
  and killed the *entire database's* stylesheet, so every page rendered unstyled with a
  "style compilation failed" banner. Use `width: 100%; max-width: 720px;` instead. CSS
  grid's `minmax()` is a different name and passes through fine. Compile any new SCSS with
  the server's own libsass (`/opt/odoo192/venv/bin/python3 -c "import sass; ..."`) before
  shipping — the failure is invisible until a user loads a page.

- **Look a mapping up by the key the other steps use, never by display name.**
  `import_11_ledger.py` maps a source document type to a journal by CODE
  (`A2ZPV`, `A2ZGL`); `import_97_delta.py` looked the same thing up by journal
  NAME and fell through to whichever A2Z journal sorts first. Seventy-two
  vouchers landed in "A2Z Booking Extend" and nothing failed. A fallback that
  silently succeeds is worse than one that raises.

- **A hardcoded control total in a verifier becomes a lie the moment the data
  is legitimately corrected.** `verify.py` asserted 48,550 journal entries.
  Importing the three live vouchers that step 11 had rejected made it 48,553,
  and the suite reported "SOME COUNTS DO NOT TIE" for a fix that was correct.
  When changing what the migration produces, update the baseline in the same
  commit and say in a comment why the number moved — a stale expectation is
  indistinguishable from a regression to the next person reading the output.

- **`vals.get(x) is None` is not `not vals.get(x)` — a deliberate 0.0 walks
  through it.** `commission.record.create()` fills `deduction_amount`,
  `administration_deduction_amount` and `net_amount` inside
  `if vals.get('deduction_percent') is None:`. A caller that passes
  `deduction_percent = 0.0` on purpose (meaning "nothing was deducted") skips
  the whole block and gets NULL in all three fields. `net_amount` is what
  `_read_balance_totals` sums, so 570,480 migrated commissions produced an
  agent balance of BDT 0 instead of BDT 90.2m — the money was there and
  invisible. When a caller may legitimately pass zero, test for the key's
  presence (`'deduction_percent' not in vals`), not its truthiness.

- **A `fields.Binary` has no column — migration SQL cannot test it.**
  `project.project.map_background` is stored as an `ir.attachment` row
  (`res_model` / `res_id` / `res_field`), so `WHERE map_background IS NULL` in a
  migration script raises `UndefinedColumn` and takes the whole registry down
  with it — the module fails to load and the database will not start. Test
  `NOT EXISTS (SELECT 1 FROM ir_attachment WHERE res_model=... AND res_field=...)`
  instead. Learned on 19.0.2.1.96, which left odoo192 refusing to boot until the
  script was fixed.

- **A map of the wrong place is worse than no map.** `project.project.map_lat/map_lng`
  gate the map page's Location tab: empty coordinates mean the tab does not render at all.
  Never fall back to a hardcoded centre, and never apply one estate's survey drawing to
  every project — `map_survey_asset` is stamped on exactly one project by
  `migrations/19.0.2.1.96/`, and an uploaded `map_background` always wins over it.

### The A2Z (Maryland) invoice lookup — verified endpoint behaviour
`get-collection.php?secret_key=…&voucher=INSV-001323` (parameter is `voucher`;
`get-investment.php` is the older Customer-ID endpoint). Three traps, all
confirmed by probing the live endpoint, all of which silently produce wrong
results rather than erroring:

1. **It does not normalise the voucher.** `1323`, `001323`, `INSV1323` and
   `INSV-1323` all return an empty result — only `INSV-001323` matches
   (case-insensitively). `res.partner.normalise_voucher()` does the padding;
   never send the raw user input.
2. **A missing voucher returns `success: true` with an empty `data` array.**
   Checking `success` alone reads a wrong invoice as a successful fetch of
   nothing. Always check `data` too.
3. **Every number is a string** (`"amount":"12083.333333333"`,
   `"investment_tenure":"0"`) and `cheque_no`/`cheque_date`/`bank` are JSON
   `null` on cash collections. Use the resolver's `_parse_float`/`_parse_int`/
   `_parse_date`/`_clean`, never `float(data['amount'])`.

Also: as of 2026-08-30 **every voucher in the live INSV- series is
`Installment Payment` / `Plot Sales` with tenure 0** — there is no real
Investment Collection voucher to test against, so
`tests/shell/test_invoice_lookup.py` mocks
`_maryland_fetch_collection_payload` on the CLASS. And `collection_type` does
double duty: it gates investment-vs-installment AND names the product, which is
why the gate is a substring match on "investment" rather than an exact list.

**Never step a date schedule cumulatively.** Royalty due dates used to be
computed from the previous due date; the first month too short to hold the day
clamped it and the clamp stuck forever, so the schedule missed its own end date
and the residual became a PHANTOM extra royalty period (real money). Always
anchor on the start: `base_start + relativedelta(months=interval * n)`. The
same trap applies to any installment/renewal schedule added later. Pinned by
`tests/shell/test_royalty_schedule_month_end.py`.

**Demo API**: the server runs `/opt/a2z-demo-api/serve.py` (systemd
`a2z-demo-api`, 127.0.0.1:8099) serving fabricated collection vouchers
900001–900006, because the real A2Z system still has no Investment Collection
voucher to test against. odoo192 points at it via
`installment_management.maryland_collection_api_url`; **maryland_live points at
the real endpoint** — check which one a database is on before trusting a fetch.
The demo deliberately reproduces the real API's quirks; do not "fix" it to be
friendlier, that is the point of it.

**`message_post()` escapes a plain `str`.** Every `<b>` in these bodies rendered
as literal `&lt;b&gt;` until they were wrapped in `Markup`. Use
`Markup(_('... <b>%(x)s</b> ...')) % {...}` — `Markup.__mod__` still escapes the
substituted values, so exception text stays safe.

**Invoice traceability**: `investment_voucher` is a stored, indexed related
field on every model that hangs off an investment (12 tables — royalty/renewal
lines, commission records + structures, amount splits, in-charge lines/pools/
allocations, SB lines/candidates, account moves, transfers). Add it to any NEW
investment-derived model too, or that model becomes a hole in the audit trail.
The two models with no direct investment link (`commission.withdrawal`,
`investment.royalty.withdrawal`) and `res.partner` instead expose a search-only
`investment_voucher_search` with a `search=` method that reaches through — keep
them normalising the input with `normalise_voucher()` so the short form works.

Fields sourced from an invoice are locked in `investment.record.write()`
(`_MARYLAND_LOCKED_FIELDS` — amount, funding date, investor, customer ID and
voucher ONLY; tenure/product/project/journal are our own configuration and must
stay editable, per the owner's "I just take the amount from the API"), not just
`readonly=` in the view — a view's
readonly is a hint an RPC write ignores. The check raises only on a REAL change
so internal re-writes keep working; funding registration therefore reuses the
A2Z collection date instead of overwriting `funding_date` with today.

## Module conventions

- **Rule precedence** everywhere: **customer > project > product > global/default**. A project value overrides the product value if set (checked per-field, "if truthy").
- **"Paid as sold"**: commission cascades are FROZEN at sale/confirm time into snapshot tables (`installment.plan.commission.structure` for plans, `investment.commission.structure` for investments). Engines read the snapshot first, live rules only as fallback for pre-snapshot records. Never let a promotion or rate edit change an existing contract's payout.
- **Rounding**: schedules use the "last line absorbs the remainder" pattern (like core `account_payment_term`) so lines always sum exactly.
- **Idempotency**: generators (schedules, splits, cascades) check for existing records before creating; commissions guard with a `search_count` on the stream.
- **Crons that iterate records** must wrap each iteration in `self.env.cr.savepoint()` and log with `_logger.exception`.
- **Accounting**: no silent account fallbacks — raise a clear UserError telling the user which setting to configure. Defaults are auto-created by `hooks.py` (Investment Liability 23010, Royalty Expense 62030). Foreign-currency contracts are refused by `_check_company_currency` (no amount_currency handling yet).
- **Escape hatches** are context flags: `skip_investment_sync`, `skip_commission_balance_check`. Use the same pattern for new invariants that legitimate multi-step edits must cross temporarily.
- **Money semantics**: `investment.royalty.line.expected_amount` IS the investor's payout (not a pool). The staff royalty share is computed ON TOP using the royalty.config investor:staff ratio.

## Commission stream map (payment-type codes → commission.record.stream_type)

| Code | Stream | When | Base |
|---|---|---|---|
| BOOK/DOWN/INSTALL/… | booking/down/installment | installment plan payments | payment amount |
| INVEST | invest_sale | investment CONFIRM (one-time) | full investment amount |
| INVEST_TRAIL | invest_renewal | yearly from year 2 → maturity (cron) | full investment amount, one frozen Year-2-onward rate/amount repeated until maturity |
| ROYALTY | royalty | royalty line matures (cron) | staff pool derived from royalty.config ratio |
| REFERRAL | referral | legacy investor onboarding | investment amount |
| (no code) | incharge | investment confirm + each renewal year; every installment payment | in-charge pool (percent-of-amount or percent-of-premium-above-base), split by per-record share % |

## Invariants to never break

- Company% + Agency% + Commission% + In-charge% + SpecialBonus% = 100 on product/project
  (`_validate_split_percents`; in-charge counts only for the 'percent' method — 'above_base'
  lives on the premium outside the equation). Commission% is a REAL COMPUTED field
  (`_compute_split_commission_percent`, `store=True`, both models — v19.0.2.1.4) —
  don't make it a plain field again, it must recompute on every write/create
  regardless of caller. SpecialBonus% on product/project is a DEFAULT that pre-fills
  each sale and stays editable there (v19.0.2.1.3) — see the SB invariant below.
- **The designation-rule-vs-Commission% match is ONE-WAY (v19.0.2.1.5) — do not
  re-add it to the project/product side.** `product.template._check_amount_split_percents`
  / `project.project._check_amount_split_percents` deliberately do NOT call
  `_check_commission_percent_matches_designations()` anymore — saving a
  project/product only enforces its OWN 100% total, never blocks on a
  DIFFERENT model's (designation rule) state. The match is enforced ONLY from
  `designation_commission_line._check_invest_rate_keeps_balance` (editing a
  rule's rate/scope re-validates every affected project/product) — that side
  is unchanged, still blocking. `_check_commission_percent_matches_designations`
  itself is still defined on both product.template and project.project (called
  FROM the rule side via `_check_affected_projects_still_balanced`) — don't
  delete it, just don't call it from the project/product's own constrain.
  Project/product forms instead show `designation_commission_status`
  (non-stored compute, informational `alert-info` div) — never raises.
- In-charge shares on a record (investment/plan/project-default) must total exactly 100 —
  enforced on EVERY create/write via `incharge.line.mixin._check_group_total` (each concrete
  model sets `_parent_field_name` to point at its owner FK), not only at confirm. This is
  deliberate defense-in-depth: the confirm-time check (`_validate_incharge_lines`) alone once
  let stale/copied lines through when the live in-charge config happened to be blank at that
  moment — never gate this check on live config being truthy. Rates freeze at confirm: every renewal line carries the same frozen Year-2-onward `incharge_rate` plus `incharge_pool_base`; plans carry a frozen `incharge_rate`.
- First-Period Extra % (delayed-implementation royalty compensation) lives on
  `investment.record`, never on `project.project` — the project only holds an optional policy
  cap (`first_period_extra_max_percent`). Don't move per-contract decisions onto the project;
  it breaks the "paid as sold" freeze the moment someone edits the project later.
- `royalty_percentage`/`royalty_type`/`fixed_royalty_amount`/interval/tenure fields are
  overwritten from the product/project by `_sync_product_defaults()` on EVERY confirm
  (no `keep_existing`) — they're readonly in the view once a product is selected so editing
  them isn't a silent no-op. Don't add UI that implies these are independently editable
  while a product is set.
- **Payment-triggered side effects (schedule sync, commission generation) MUST run
  under `sudo()`.** They fire from invoice/payment reconciliation for WHOEVER records
  that payment — an accountant, a bank import, a portal payment — never assume that
  user is the plan's own salesperson or a manager. `installment_plan_user_rule` /
  `installment_schedule_user_rule` (ir.rule keyed on `user_id`) and
  `group_installment_user`'s read-only ACL on `commission.record` will otherwise
  silently no-op these hooks for anyone else — caught by a blanket `except Exception`
  with no UI-visible error. See `account_move.py:_installment_invoice_change_hooks`.
- Renewal-year commission savings become `investment.amount.split` records of type
  'renewal_adjustment' (company amount + note). No journal entry — no money moves.
- Commission% must equal the sum of designation INVEST rates for the project — enforced from BOTH sides (`_check_commission_percent_matches_designations` / `_check_affected_projects_still_balanced`).
- Renewal schedule length == royalty tenure; year 1 is the sale commission; renewal years start at 2; last due date strictly BEFORE maturity. New contracts freeze ONE repeating renewal structure (`repeat_from_year=True`, starts at year 2); legacy exact-year snapshots remain valid and take precedence.
- Investment min/max: project overrides product, enforced in `investment.record._check_investment_rules`.
- `commission.record.deduction_percent` is frozen at `create()` time (same "paid as sold" rule as everything else) — resolved via project > product > system default (`installment_management.commission_deduction_percent`, default 12.5). Changing the config/project/product later never touches already-earned commissions.
- `commission.withdrawal` balance/matching is NET-based (`net_amount`, not gross `commission_amount`). The 2-line invoice split (gross expense debit + retention income credit) only happens when `deduction_amount > 0`; a configured `commission_retention_income_account_id` is required whenever there's a nonzero deduction, or `action_create_invoice` raises `UserError`.
- The deduction is visible in two places: the accounting invoice (`wd.invoice_id`, 2-line split) AND a standalone printable Withdrawal Slip (`report/commission_withdrawal_report*.xml`, bound to `commission.withdrawal` via `binding_model_id` — shows under the record's Print menu, no manual button needed).

- **Employee balance = net approved unconsumed commissions + open credit adjustments −
  open debit adjustments − pending withdrawals** — the SAME formula in
  `hr.employee._compute_commission_balance` and
  `commission.withdrawal._compute_available_balance`; change one, change both.
  Adjustment-consumed commissions carry `balance_adjustment_id` and state 'paid' — every
  balance/matching domain must exclude them (`balance_adjustment_id = False`).
- Balance-adjustment accounting must CLOSE: debit recovery posts Dr Commission Expense /
  Cr Retention / Cr Employee Advances at settle time; credit grant posts Dr Adjustment
  Expense / Cr Employee Balance Clearing, and the paying withdrawal's bill carries the
  matching Dr Clearing line — the clearing account must net to zero per employee once
  everything is paid (asserted in tests/shell/test_balance_adjustment.py).

- **Commission approval events are fixed (v19.0.2.0.29)** — do not add other
  auto-approval paths and do not remove these: (a) installment commissions approve
  when the plan invoice goes paid/in-payment; (b) year-1 investment commissions
  (invest_sale/referral/incharge, no renewal/royalty/pool link) approve in
  `investment.royalty.line._process_year_one_commissions` once EVERY year-1
  royalty payment is posted — funding approves NOTHING (owner rule, do not bring
  the old funding auto-approval back); (c) renewal-year commissions approve in
  `investment.renewal.line._approve_if_backed` once every royalty payment of the
  SAME year_number (and every earlier year) is posted — the owner's mapping is
  royalty year N → year-N commissions, strictly sequential; the Partial state
  and the "left to approve" counter track the year's OWN periods only. The WHOLE tenure of
  commission records is generated at CONFIRM
  (`_distribute_all_renewal_commissions`); the per-year company-saving records
  are backfilled at FUNDING because they need the initial split. A partially
  royalty-paid year shows commission state 'partial'. Approved commissions get
  `royalty_line_id` of the latest backing royalty line.
  `commission.record._check_related_royalty_payment_confirmed` enforces the gate
  server-side for royalty-linked, renewal-linked AND year-1 records.

- **Renewal years must never outnumber royalty years (v19.0.2.0.31)** —
  `_generate_renewal_schedule` anchors due dates on `royalty_start_date` (the
  SAME anchor end_date uses) and caps `year_number` at the royalty schedule's
  max year. The original funding_date anchor + royalty_start end_date let any
  implementation delay (Normal preset = 15 days) generate one extra renewal
  year with no royalty backing — commissions that could never be approved
  (found via Pritom's CSV exports, INV/2026/00059). Regression scenarios 24–25
  in tests/shell/test_royalty_approval.py.

- **`commission_type` values are not interchangeable with `stream_type` or
  `is_direct_sale` (v19.0.2.0.32)** — the investor's own royalty payout
  (partner-payee, `employee_id=False`) must use `commission_type=
  'investor_royalty'`, never `'direct'` — `'direct'` means "this specific
  employee made the sale" and is filtered on directly (dashboard analytics,
  employee portal badges). Reusing it for a no-employee record silently
  mixes investor money into employee "Direct Sales" totals and groups it
  under "None" when a list is grouped by Employee.

- **List view `sum=` on `investment.amount.split.total_amount` was removed
  on purpose** — every split row (Initial + each Renewal-Year Company
  Adjustment) repeats the SAME investment amount for context; it is not
  new money each row. Do not re-add a `sum=` there; the Company/Agency/
  Commission/In-charge columns are fine to sum because those are real
  incremental amounts per period.

- **Special Bonus (SB) — BOTH sides (v19.0.2.1.3).** Normal designation
  commission is DEDUPED at the snapshot on BOTH investments and installment
  plans: only the nearest upline per designation is paid (both
  `_snapshot_commission_structure` methods track `seen_designations`); skipped
  duplicates are frozen as `investment.sb.candidate` /
  `installment.plan.sb.candidate` and are the ONLY employees eligible for SB
  (enforced in the sb.line `_check_eligibility` and again at confirm). Do not
  un-dedupe (reopens the pool overrun) and never let a normal-commission
  recipient receive SB.
  - **SB % is configured on Project/Product as a DEFAULT (v19.0.2.1.3
    reversal — do NOT remove `split_special_bonus_percent` /
    `renewal_special_bonus_percent` again)**, placed directly below the
    In-charge fields in both forms (owner-specified position). It participates
    in the 100% equation and Commission % auto-computation
    (`_compute_split_commission_percent`: `commission = 100 - company - agency -
    incharge - sb`, both product and project — a real stored compute field, see
    the v19.0.2.1.4 fix above). The config value PRE-FILLS onto
    each new sale (`investment_record._onchange_product_id` /
    `installment_plan._onchange_prefill_sb_percent`) and stays editable per
    sale — same UX pattern as In-charge. Investment: `sb_percent` (Year 1) +
    `sb_renewal_percent` (Year 2+) on the record. Plan: `sb_percent` on the record.
  - **Investment SB: company absorbs the SALE-vs-CONFIG difference**, not the
    full sale SB, in `_get_amount_split_percents`:
    `company += config_sb - sale_sb` (via `_get_config_sb_percent()` /
    `_get_sb_config()`). If the admin leaves SB at the config default, Company is
    unchanged (it's already priced in). If they raise/lower it per sale, Company
    absorbs exactly that delta — the 5-way total stays EXACTLY 100 either way.
    Do not go back to a flat `company -= sale_sb` (v19.0.2.1.1/.2 behavior) —
    that double-subtracts when SB is already budgeted in Company at config time.
    Shares may total UP TO 100 (unlike In-charge's exact 100); the remainder
    is recorded by `_backfill_sb_company_remainders` at funding as
    `sb_adjustment` splits (no journal — no cash moves), routed to Company OR
    Agency per the `unsettled_amount_destination` setting (v19.0.2.1.5,
    default Company — see the Unsettled Amount Destination gotcha below).
    Investment SB approves
    through the EXISTING royalty-driven gate unchanged (year-1 SB has no renewal
    link → year-1 gate; renewal SB carries `renewal_line_id` → renewal gate).
  - **Plan SB is per-payment** (mirrors `_cascade_incharge_for_payment`):
    `_cascade_sb_for_payment` runs after in-charge in the collection flow, carves
    `sb_percent` of each payment, shares it among skipped uplines; undistributed
    part stays with the company residual — plans have NO amount-split ledger to
    route it through, so the Unsettled Amount Destination setting does NOT
    apply to plan SB (investment-side only; there's simply no accounting home
    for "unspent plan SB" the way there is for investments). Plan SB has no
    royalty/renewal links, so it is NOT gated — it approves with each collected
    payment like every plan commission. Keep the royalty gates stream-agnostic.
    Stream `special_bonus`, commission type `sb_bonus` on both sides.

- **Unsettled Amount Destination (v19.0.2.1.5) — Settings > Installment
  Management, `unsettled_amount_destination` (company/agency, default
  company) + `unsettled_agency_partner_id`.** Governs where TWO specific
  leftover-money cases go by default. **Do NOT name a `res.config.settings`
  field `default_*`** — that prefix is reserved by Odoo core for an unrelated
  "set a per-model default value" feature requiring a `default_model`
  attribute; a field named `default_agency_partner_id` crashed EVERY
  Settings > Installment Management page load in production (v19.0.2.1.6→.7,
  `Exception: Field ... without attribute 'default_model'`) even though it
  had nothing to do with that feature. Fixed by renaming to
  `unsettled_agency_partner_id`. See `odoo19-api-gotchas` memory / the
  gotchas list above for the general rule.
  1. Investment SB's undistributed remainder (`_record_sb_company_remainder`
     — see above).
  2. The In-charge pool when NO employee is selected at confirm
     (`investment.incharge.pool._auto_route_default`, called from
     `action_register_funding` right after `_backfill_sb_company_remainders`).
     This auto-creates an `investment.incharge.pool.allocation` for the FULL
     `remaining_amount` and posts it immediately via `_post_allocation()` —
     the pool ends up `state='allocated'` instead of sitting `'open'` waiting
     for a manager to allocate it later.
  - `action_post` (manual, permission-gated) was split into a thin guard +
    `_post_allocation()` (the actual accounting/commission logic, NO
    permission check). `_auto_route_default` calls `_post_allocation()`
    directly — do NOT make it call `action_post()`, which would re-check
    `env.user.has_group(...)` against whatever user triggered funding (often
    not a manager) and wrongly block the automated routing.
  - Agency requires `unsettled_agency_partner_id` to be configured — if
    destination is 'agency' and it's empty, `_auto_route_default` raises
    `UserError` naming exactly what's missing (same no-silent-fallback pattern
    as every other account/journal config in this module). Company needs no
    partner (posts to Commission Retention Income, same account a manual
    Company allocation already uses).
  - This does NOT touch or replace the manual allocation/reversal workflow
    (`action_post`, `action_reverse` on `investment.incharge.pool.allocation`)
    — that stays exactly as it was, still available for any case that needs a
    human decision after the fact. This only changes what happens by DEFAULT
    when nobody manually allocates before/at funding.

- **`split_commission_percent` is a REAL `compute=`/`store=True` field
  (v19.0.2.1.4 — `_compute_split_commission_percent`, `@api.depends` on
  Company/Agency/In-charge/SB), NOT a plain field + onchange.** It was a
  plain field for one release and that was a real bug: onchange-computed
  values on a readonly field can render correctly in the form yet silently
  fail to persist on save (reported by the owner as "shows 10.00 on screen,
  save says only 90%"). Do not go back to onchange-only — the ORM must
  recompute this on EVERY write/create regardless of caller (form, script,
  migration, import, XML-RPC). A plain `write()` from a test/migration now
  recomputes it correctly with no special handling needed. One consequence:
  changing Company/Agency/In-charge/SB now ALWAYS keeps the split at 100
  (Commission silently rebalances) — the only way to still get a "must total
  100%" error is the OTHER four buckets alone exceeding 100. See
  `master_test.py`'s split-guard scenarios (PASS 04/05/06) for the updated
  still-blocking cases (PASS 06 is the rule-side block, per the one-way
  validation gotcha above).
- `_ensure_and_approve_employee_commissions` must decide whether to call
  `distribute_royalty` from records WITHOUT `renewal_line_id` only — renewal
  commissions share the royalty link, and counting them would silently skip the
  investor royalty row.
- The in-charge bucket in `_get_amount_split_percents` is always overridden from
  `_get_incharge_config()` — split preview/records and the actual pool payout must
  resolve from the same owner (project overrides product on In-charge % alone,
  even when the core split percents come from the product).

33. **Never back up a module's code by copying it to a sibling directory
    INSIDE the addons path — even a differently-named one.** Real incident
    (v19.0.2.1.30 production deploy): the pre-upgrade backup was placed at
    `/opt/odoo19/custom/installment_management_OLD_19.0.2.1.28_<timestamp>`
    — a perfectly reasonable-looking name, but the dots from the version
    number make it an invalid Python identifier. Odoo's module scanner
    (`ir_module_module.update_list()` → `Manifest.all_addon_manifests()`)
    treats every subfolder of every addons-path entry as a candidate module
    and raises `FileNotFoundError: Invalid module name` the moment it hits
    one — crashing the ENTIRE registry load, not just skipping that folder,
    which took production down for the whole deploy window. Compounding
    this: production's `odoo19.conf` sets `logfile`, so the crash traceback
    went only to `/var/log/odoo/odoo19.log` — the SSH session running the
    upgrade command showed zero output and just an exit code, making the
    real cause invisible until the logfile was checked directly. **Always
    back up module code OUTSIDE any addons_path directory** (e.g.
    `/home/<user>/` or `/opt/<product>/backups/`), and when a deploy command
    produces suspiciously empty output with a nonzero exit code, check the
    configured `logfile` before assuming the command silently no-op'd.

34. **When a distribution method has both a LEGACY and a NEW code path guarded
    by separate `if` blocks (not `if`/`elif`), the LEGACY guard must check a
    marker field that proves the data is ACTUALLY legacy — never just
    non-emptiness.** Real production bug (v19.0.2.1.31,
    `mlm.commission.engine.distribute_renewal()`): the legacy Special Bonus
    branch's guard was `if renewal_line.sb_rate and record.sb_line_ids:` —
    but `record.sb_line_ids` is non-empty for every NEW-style investment too
    (the Year-1 per-designation rows), and `renewal_line.sb_rate` is always
    frozen regardless of mechanism (see investment_record.py's renewal-line
    generation). So both branches fired on every renewal year for every
    investment, silently double-paying Special Bonus — found only when the
    owner spotted it by eye on a real investment, not by any test, because no
    existing test exercised "confirm → mature a renewal year → check the
    exact SB commission total" together (gotcha #31's own marker-field
    pattern was correctly applied INSIDE `distribute_sb_pool`'s per-line
    branching, but the OUTER caller in `distribute_renewal()` never applied
    the same check before deciding whether to invoke the legacy branch at
    all). Fixed by filtering to `record.sb_line_ids.filtered(lambda line:
    not line.designation_id)` before the legacy branch's guard. **Whenever
    two mechanisms coexist via sibling `if` blocks on the same data source,
    write a test that actually exercises the full pipeline (not just the
    generation/freezing step) and asserts an exact total — "it looks right
    at a glance" is not the same as "the count and sum are exactly right."**

35. **A "zero-migration backward-compatible fallback" is a deliberate design
    choice, not a permanent guarantee — when the owner's business rule
    changes, the fallback can become the bug.** v19.0.2.1.29 added Extra
    Commission Recipient lines with an explicit fallback: no Recipients
    configured meant the entitled employee got paid directly, exactly as
    before Recipients existed — a correct, intentional zero-migration
    default at the time. v19.0.2.1.32: the owner saw this fallback fire on
    real production data (Md. Babul Hossain, no Recipients yet configured,
    still self-paying on INV/2026/00026) and clarified the real rule was
    always meant to be absolute — Extra Commission is *only* for Recipients,
    full stop, even when none are configured (in which case nobody is paid).
    Removing the fallback was a one-line-per-call-site change
    (`_snapshot_commission_structure()` in both investment_record.py and
    installment_plan.py: `if not recipient_lines: continue` instead of a
    self-pay `else` branch), but it touched every test that had been written
    against the old fallback as if it were permanent (`test_extra_commission.py`,
    `test_extra_commission_recipient_lines.py` scenario 1,
    `test_master_audit_full_lifecycle.py`'s Stage 1/4/5). Before assuming a
    documented "backward compatible" behavior is closed for discussion,
    check whether it's actually the CURRENT business rule or just the
    original migration-safety default.

36. **`@api.constrains(*fields)` only re-validates on `create()` for fields
    actually present in the create `vals` — not every record's full field
    set.** Odoo's `create()` calls `_validate_fields(name for data in
    data_list for name in data['stored'])` (`odoo/orm/models.py`), i.e. only
    the field names that were actually written. A constraint declared as
    `@api.constrains('balance_category')` to enforce "this field is required
    when X" **silently never fires** if a caller creates a record without
    passing `balance_category` at all (v19.0.2.1.33,
    `commission.withdrawal._check_balance_category_required` — a test
    creating a withdrawal with only `employee_id`/`withdrawal_type`/
    `withdrawal_amount` sailed through with no error, even though the field
    should have been required in split mode). Fixed by adding a field that
    IS always present to the constrains list — `@api.constrains
    ('balance_category', 'employee_id')`, since `employee_id` is required
    and therefore always in `vals`. **Whenever a constraint's whole purpose
    is "field X must be set/unset depending on some other condition," always
    include a required, always-present field in the `@api.constrains` list
    — never rely solely on the conditional field's own name if it's legal
    for that field to be entirely absent from a create() call.**

37. **"Shown as an informational deduction" and "actually deducted" are two
    different features — confirm which one the owner means before building
    either.** v19.0.2.1.29 built Extra Commission's Agency interaction as a
    separate informational split row (`extra_commission_adjustment`, a
    negative `agency_amount` next to an UNCHANGED real Agency amount) — a
    reasonable reading of "show this as a deduction against Agency" at the
    time. v19.0.2.1.34: the owner's own worked example ("if agency is 5% and
    extra commission is 2%, then agency amount will be 3%, not 5") revealed
    they meant the real thing all along — the actual Agency % used in the
    100% split should shrink, not just display a note beside an unchanged
    number. The fix (`_freeze_extra_commission_agency_deduction()`,
    `_get_amount_split_percents()`) removed the old informational row
    entirely rather than keeping both, per the owner's explicit choice, to
    avoid the same fact being explained two different ways on one sale. When
    a request says "show X as a deduction against Y," get a concrete
    worked example (numbers in, numbers out) before choosing between an
    informational note and a real recalculation — they read as the same
    instruction in prose but are very different amounts of change.

38. **`dict(base_row, ...)` copies for a "repeat this row for year 2" pattern
    silently inherit EVERY field from year 1, including ones that should
    differ.** v19.0.2.1.35: Extra Commission's every-year repeat row was
    built as `dict(extra_row, payment_type_id=trail_type.id, year_number=2,
    repeat_from_year=True)` — no `rate=` override, so Year 2 always got the
    exact Year-1 percentage forever, with no way to configure a different
    renewal rate (a real bug, found by the owner: "1st year rate is
    different and 2nd year is different... I think you make it fixed").
    Every other per-year mechanism in this module (Special Bonus's
    `sb_rate`/`sb_renewal_rate`, designation commission's `rate`/`next_rate`)
    already had two distinct rate fields; Extra Commission was the one place
    a `dict(row, year_number=2, ...)` copy was used instead, and nobody
    added the missing `rate=` override. **Whenever a "same as year 1, but
    for year 2" row is built via a dict copy, explicitly check whether every
    field that COULD legitimately differ between years has its own
    override — a missing override is silent, not an error, and looks
    correct at a glance since the row still gets created.**

39. **Tightening a model's ACL to "role X only" is not safe until every internal
    (non-UI) read of that model is confirmed to use `.sudo()`.** v19.0.2.1.36:
    restricting `designation.commission.rule`/`.line` and `designation.sb.rule`
    to Admin-only would have broken `action_confirm()` for every non-admin —
    `mlm_commission_engine.py` (7 call sites), `project_project.py`/
    `product_template.py`'s informational status badges, and
    `commission_dashboard.py`'s hierarchy builder all read these models
    directly under the ACTING USER's own permissions, with no `.sudo()`,
    because until that change every role could read them anyway. Caught by
    grepping for every `self.env['<model>']` instantiation of the model
    being restricted BEFORE touching the CSV, not after a test failure —
    none of this module's shell tests run as a non-admin user through the
    UI layer, so a broken ACL here would not have been caught by the
    existing suite at all. Two similar candidates
    (`investment.amount.split`, `investment.commission.structure`) were
    read via plain One2many field access from far more call sites
    (`record.commission_structure_ids`, `tmpl.amount_split_ids`, etc.
    across 6+ files) — too many to exhaustively verify in one pass, so
    their ACL was deliberately left unrestricted and "Admin only" was
    enforced at the view layer instead (smart buttons/menus hidden). Rule:
    **before adding a restrictive ACL row for a model that already has a
    permissive one, grep every internal reader of that model first — a
    model access change with no matching `.sudo()` audit is not a safe
    "just tighten the CSV" edit.**

40. **`ir.actions.client` (and, in this Odoo 19 build, `ir.actions.act_window`
    too) has no `groups_id` field** — setting one raises `ValueError: Invalid
    field 'groups_id' in 'ir.actions.client'` at module upgrade, caught only
    by actually running `-u installment_management --stop-after-init` against
    a scratch DB, not by XML well-formedness checks (the XML is valid; the
    field just doesn't exist on the model in this build). Action-level access
    restriction in this codebase has to go through `<menuitem groups="...">`
    instead — which only hides the menu entry, not the action itself, so a
    client action triggered directly from JS (e.g. a dashboard quick-nav card
    calling `this.openAction(...)`) is NOT covered by a menu-only restriction.

41. **View-only `groups=`/`invisible=` gating a button is not real access
    control — a security audit must check the underlying Python method has
    its own `has_group()` check too.** v19.0.2.1.37 found this exact gap on
    `action_mature`/`action_terminate` (`investment_record.py`) and
    `action_skip` (`investment_royalty_line.py`): all three were restricted
    only in the view, while the model's own ACL granted the "User" tier
    full write — meaning any Salesman could call them directly via RPC. The
    module already had the right pattern in `action_reset_to_draft`/
    `action_regenerate_commission_structure` (explicit `has_group()` at the
    top of the method) — new state-changing `action_*` methods should copy
    that template by default, not just add a `groups=` to the button and
    assume it's covered.

42. **Broadening a search filter to also catch already-`approved` records
    (to fix a "reversal leaves stale approved rows" bug) can break the
    NORMAL approval path if the same query result is then blindly passed
    to `.action_approve()`.** v19.0.2.1.37: fixing
    `_process_year_one_commissions()` to include `state='approved'` rows
    (so a reversed, no-longer-fully-paid year could demote them back to
    partial/pending) initially broke first-time approval too, because the
    method's own `commissions.action_approve()` call then ran on rows that
    were ALREADY approved, and `action_approve()` raises `ValidationError`
    for any commission not in `('forecast','new','pending','partial')`.
    Caught immediately by re-running the master shell suite (28/28 → 1
    failure), not by review — fixed by scoping the actual `.action_approve()`
    call to `commissions.filtered(lambda c: c.state != 'approved')` while
    leaving the broader search untouched for the demotion logic above it.
    **Whenever a search filter is widened to catch a state it previously
    excluded on purpose, re-check every place that result set is used
    afterward, not just the one broken case being fixed.**

43. **A `company_id` field is not multi-company support; the record rule is.**
    v19.0.2.1.94: 42 of 61 models already carried a company, defaulted or
    related to their parent, and every one of them was readable across
    companies because only 8 models had a rule and those 8 were **group**
    rules. A group rule is OR-ed with the other rules a user's groups grant,
    so a user in any group without one sees everything; company isolation has
    to be a **global** rule (no `groups`), which Odoo AND-s onto everything
    else. Two consequences worth remembering: `sudo()` bypasses record rules
    entirely, so every `sudo()` search in a money path still needs its company
    filtered by hand (three of them did); and a related `company_id` that is
    not stored cannot appear in a rule domain at all — the rule has to
    traverse the parent (`plan_id.company_id`).

44. **`ir.config_parameter` is system-wide, so it must never hold an id of
    something a company owns.** v19.0.2.1.94: 19 of this module's 97 settings
    named an account, journal, partner or product. With one global value a
    second company posted into the first company's ledger. Those moved to
    `res.company` with `res.config.settings` related fields; the old parameter
    is kept as a fallback so existing databases resolve exactly what they
    resolved before, but only after checking the record actually belongs to
    the company asking. Note `account.account` is shared through `company_ids`
    (many2many) in Odoo 19 while journals and partners use `company_id` —
    an ownership check has to handle both.

## Testing checklist for any change

1. `python -m py_compile` changed .py files; `xml.etree.ElementTree.parse` changed .xml files.
2. Upgrade on scratch DB (`-u installment_management`), check exit code AND grep logfile for ERROR/CRITICAL.
3. Run the automated suite (`--test-enable --test-tags /installment_management`) — must stay 0 failed.
4. Functional shell script exercising the new flow end-to-end (create → confirm → distribute → assert amounts), ending with `env.cr.rollback()`.
5. If views changed: `Model.get_views([(False, 'list'/'form'/'search')])` smoke test.
