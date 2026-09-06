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
| INVEST_TRAIL | invest_renewal | yearly from year 2 → maturity (cron) | full investment amount, declining per-year rate table |
| ROYALTY | royalty | royalty line matures (cron) | staff pool derived from royalty.config ratio |
| REFERRAL | referral | legacy investor onboarding | investment amount |
| (no code) | incharge | investment confirm + each renewal year; every installment payment | in-charge pool (percent-of-amount or percent-of-premium-above-base), split by per-record share % |

## Invariants to never break

- Company% + Agency% + Commission% + In-charge% + SpecialBonus% = 100 on product/project
  (`_validate_split_percents`; in-charge counts only for the 'percent' method — 'above_base'
  lives on the premium outside the equation). Special Bonus is an INACTIVE readonly-0 placeholder.
- In-charge shares on a record (investment/plan) must total exactly 100 — blocking at confirm
  (`incharge.line.mixin._validate_shares_total`). Rates freeze at confirm: renewal lines carry
  `incharge_rate`/`incharge_pool_base` per year; plans carry a frozen `incharge_rate`.
- Renewal-year commission savings become `investment.amount.split` records of type
  'renewal_adjustment' (company amount + note). No journal entry — no money moves.
- Commission% must equal the sum of designation INVEST rates for the project — enforced from BOTH sides (`_check_commission_percent_matches_designations` / `_check_affected_projects_still_balanced`).
- Renewal schedule length == royalty tenure; year 1 is the sale commission; renewal years start at 2; last due date strictly BEFORE maturity.
- Investment min/max: project overrides product, enforced in `investment.record._check_investment_rules`.
- `commission.record.deduction_percent` is frozen at `create()` time (same "paid as sold" rule as everything else) — resolved via project > product > system default (`installment_management.commission_deduction_percent`, default 12.5). Changing the config/project/product later never touches already-earned commissions.
- `commission.withdrawal` balance/matching is NET-based (`net_amount`, not gross `commission_amount`). The 2-line invoice split (gross expense debit + retention income credit) only happens when `deduction_amount > 0`; a configured `commission_retention_income_account_id` is required whenever there's a nonzero deduction, or `action_create_invoice` raises `UserError`.
- The deduction is visible in two places: the accounting invoice (`wd.invoice_id`, 2-line split) AND a standalone printable Withdrawal Slip (`report/commission_withdrawal_report*.xml`, bound to `commission.withdrawal` via `binding_model_id` — shows under the record's Print menu, no manual button needed).

## Testing checklist for any change

1. `python -m py_compile` changed .py files; `xml.etree.ElementTree.parse` changed .xml files.
2. Upgrade on scratch DB (`-u installment_management`), check exit code AND grep logfile for ERROR/CRITICAL.
3. Run the automated suite (`--test-enable --test-tags /installment_management`) — must stay 0 failed.
4. Functional shell script exercising the new flow end-to-end (create → confirm → distribute → assert amounts), ending with `env.cr.rollback()`.
5. If views changed: `Model.get_views([(False, 'list'/'form'/'search')])` smoke test.
