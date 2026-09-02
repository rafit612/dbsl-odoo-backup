# A2Z → Odoo migration

Runs from **this machine**. Nothing needs to be installed on the server.

```
a2z_migration/
├── migrate.py          <- the only command you need
├── MAPPING.md          <- what maps to what, and every trap in the data
├── PLAN.md  TODO.md    <- the plan and the running log of findings
├── extract/            <- reads the .sql dump into out/*.csv
├── import/             <- the steps (one file each)
├── out/                <- extracted CSVs (regenerated, not precious)
└── tools/
    ├── conn.py           ssh/sftp to the server
    ├── run_step.sh       runs one step inside odoo-bin shell
    └── target.env.example
```

## One-time setup

```bash
pip install --user paramiko                       # the only dependency
cp a2z_migration/tools/target.env.example ~/.config/a2z-migration/target.env
$EDITOR ~/.config/a2z-migration/target.env        # fill in host, users, passwords
chmod 600 ~/.config/a2z-migration/target.env
```

The credentials file lives **outside the repo on purpose** — it holds
passwords, and this directory is a git repository.

## When a new dump arrives

```bash
cd a2z_migration

./migrate.py --dump ~/Downloads/new_dump.sql              # DRY RUN — writes nothing
./migrate.py --dump ~/Downloads/new_dump.sql --commit     # for real
```

The dry run reports, for every step, what it would create / update / reject
against a control total taken from the dump itself. Read it before committing.
`--commit` takes a `pg_dump` of the target first (`--no-backup` to skip, don't).

Expect a few hours end to end; the invoice step alone is ~90 minutes for
26,000 invoices. Steps commit as they go, so it survives an interruption.

## Everyday use

```bash
./migrate.py --list                    # the pipeline, in order, with timings
./migrate.py --verify-only             # the match: does everything still tie?
./migrate.py --steps 16,17 --commit    # re-run just those steps
./migrate.py --from 13 --commit        # resume from step 13
./migrate.py --skip 8,11 --commit      # skip the two slow ones while testing
./migrate.py --reset --commit          # wipe migrated data, keep the database
./migrate.py --bizid 101 --commit      # a different company from the DUMP
./migrate.py --company "A2Z" --commit  # a named company in ODOO to import INTO
./migrate.py --target /path/other.env  # point at a different instance
```

`--bizid` and `--company` are not the same axis. `--bizid` picks which of the
six companies inside the source dump to read (A2Z is 100). `--company` picks
which `res.company` in the target Odoo to write into — leave it unset for a
single-company target, which is what `odoo192_db` is today. See "Two different
companies" in MAPPING.md.

Deploy the custom modules **before** running any step, and use `--update` for a
module Odoo already has installed — `-i` is a no-op on an installed module, so
the new code ships and the schema never moves:

```bash
tools/deploy_modules.py --list                          # what is on the server
tools/deploy_modules.py employee_information_a2z        # install a new one
tools/deploy_modules.py --update installment_management # upgrade an installed one
```

Every step is **idempotent**: records are keyed through `ir.model.data` under
module `a2z`, so re-running a step updates its own rows instead of creating
duplicates. Safe to re-run any step at any time.

## If a step fails

The step prints its last 14 lines and the run carries on (`--stop-on-error` to
halt instead). Then:

1. Re-run that step alone: `./migrate.py --steps N --commit`
2. Rejected rows land in `/tmp/a2z_rejects_*.csv` **on the server**, one line
   per row with the reason.
3. `./migrate.py --verify-only` says whether the totals still tie.

## Read this before changing anything

**MAPPING.md** is the important document. It records which source column feeds
which Odoo field, which column the link is made on, and the traps — including
the ones whose names say the opposite of their contents (`xcolor` is a road
number, `xbillingadd` is a father's name), the money finding that changes every
downstream number (`xcomm` is a share, not a commission), and the eight module
guards that will bite an importer that ignores them.

## Known state

Run end to end against `a2zbusiness_db_31.08.2026.sql` on `odoo192_db`, then
reconciled against the live application's own 48 reports (harvested into
`webexport/`, see its README) and audited table by table with
`tools/full_audit.py`.

Where it stands:

* **The legacy general ledger IS the books.** All 48,626 A2Z journal entries
  are posted. Trial balance debit − credit = 0. Receivable 13,923,823,685
  across 2,816 named customers, none anonymous.
* Against the application's own trial balance: **99 of 106 accounts agree
  within 1 taka**; the seven that differ net to minus one taka.
* The invoice-and-payment layer (51,748 documents) was **invented by step 18**,
  not migrated — there is no invoice table anywhere in the dump. Step 101 took
  it out of the accounts, step 103 cancels it so it cannot be posted by
  accident.

### The steps added after the first pass

| Step | What it fixes |
|---|---|
| 91 | 32 sales that were paid but had no schedule — 195,806,000 placed |
| 92 | 144 schedule rows step 08 missed on a re-run, and 12 Odoo invented |
| 93 | `net_amount` on 570,480 commissions — agent balances read 0 without it |
| 94 | the last 2,150,845 of collections, and one unregistered payer |
| 95 | the 3 live vouchers whose own debits and credits disagree |
| 96 | 4 customer phone numbers held in `xphone`, not `xmobile` |
| 97 | everything entered after the dump was taken (73 vouchers, 8 masters) |
| 98 | 45 collections received after the dump, 11,326,688 |
| 99 | 341,587 on invoices whose line was topped up afterwards |
| 100 | 33 entries nothing else in Odoo represented |
| 101 | **the legacy ledger becomes the books** — see MAPPING.md |
| 102 | party onto the delta vouchers' lines |
| 103 | cancel the invoice layer we invented |
| 104 | put back the commission classification step 13 dropped |
| 105 | delete the chatter of the invoice layer we invented |
| 106 | attach a sale order to all 2,812 plans, schedule untouched |
| 107 | cancel the delivery orders step 106 brought with it |
| 108 | recompute customer classification — 0 defaulters was wrong |
| 109 | set project.total_units so Sell-through has a denominator |

Both 101 and 103 are reversible (`A2Z_REPOST_UNDO=YES`, `A2Z_UNCANCEL=YES`) and
take a `pg_dump` first.

Step 103 cancels in chunks rather than one document at a time. `button_cancel`
is a batch method throughout — no `ensure_one`, every step a recordset
operation — so a chunk of 500 does exactly what 500 separate calls do, at
0.010s a document instead of 0.22s: 8 minutes across the layer instead of 2.2
hours. A chunk that refuses is retried one at a time, so a single bad document
costs one document, not five hundred.

One thing to know before watching a long step: `run_step.sh` pipes through
`grep | tee`, and that **buffers**. A step that has printed nothing for forty
minutes is not stalled — watch the database, not the log.

### Auditing it

```bash
python3 tools/full_audit.py              # all five sections
python3 tools/full_audit.py --section D  # just the accounting
python3 tools/tb_vs_app.py               # trial balance vs the application's own
python3 tools/commission_audit.py        # commission, all six sections
python3 tools/commission_audit.py --section 2      # agent by agent
python3 tools/commission_audit.py --agent AG-000037  # one agent in full
python3 tools/crosscheck_details.py      # the app's own record pages vs dump vs Odoo
python3 tools/audit_exceptions.py --csv exceptions   # every exception, named
python3 tools/watch_remote.py            # live progress of whatever runs on the server
python3 tools/deploy_migration.py --check            # is the repo in sync with the server
python3 tools/watch101.py                # live progress while a long step runs
```

`full_audit.py` checks the source against itself (orphans, unbalanced
vouchers), every source table against Odoo, the live application against both,
Odoo's accounting integrity, and cross-model consistency. It writes nothing.

## Looking up one person

```bash
A2Z_PERSON="masuda thakur" python3 - <<'EOF'
import sys; sys.path.insert(0, 'tools'); import conn as C, os
c = C.connect()
print(C.run_odoo_script(c, 'person_report.py',
      env={'A2Z_PERSON': os.environ['A2Z_PERSON']})[1])
EOF
```

Takes a name, agent code, customer ID or mobile and prints both sides of that
human — because in this business an agent is a customer first:

* **as an agent**: designation, upline, downline, every plan sold with what has
  been collected on it, their customers, commission by stream and state,
  earned / withdrawn / balance, withdrawal history
* **as a customer**: every customer account they hold (people commonly hold
  one per plot), plans bought, the schedule with paid vs pending, invoices,
  investments

Worked example — AG-000219, Mst. Masuda Thakur, Assistant Director: 21 plans
sold worth ৳72,970,000 with ৳66,517,548 of instalments still to run, and two
customer accounts of her own totalling ৳11,650,000.
