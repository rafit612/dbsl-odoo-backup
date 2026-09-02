# A2Z → Odoo 19 migration plan

## What this is

A one-time data migration from the A2Z mother software (MariaDB, phpMyAdmin dump)
into Odoo 19 running the `installment_management` custom module.

Target for all development and rehearsal: **odoo192_db** (instance 3,
`http://161.248.189.66:8071/`). Nothing is run against `maryland_live` until a
rehearsal on odoo192 reconciles cleanly.

## The money, and how the two systems disagree

Established from the data, not assumed. For 82% of customers, exactly:

```
sum(installmentmst.xamount)  ==  secus.xtotalamt - xbookpay - xdownpay
```

So the contract total is `xtotalamt`, the booking money and down payment are
paid up front, and the installment schedule covers only the remainder. That
maps cleanly onto the module, where `financed_amount = total - down_payment`.

Using `salesdt.xstdprice` instead — the obvious-looking "price" column — would
understate every contract by roughly five times, because it is the plot's list
price rather than what the customer agreed to pay.

## `bizid` is the company, and it changes what "this database" means

Six companies are registered, and the CONFIGURATION tables carry all six:

| Table | Rows | Actually |
|-------|------|----------|
| `glchart` | 1,362 | 227 accounts x 6 companies |
| `glchartsub` | 1,506 | 251 x 6 |
| `designation` | 42 | 7 ranks x 6 |
| `agent` / `emp` | 743 / 729 | 720 for company 100, 23 for the rest |

Every TRANSACTIONAL table — sales, schedules, collections, commissions, the
ledger, customers, plots — holds **company 100 only**. So all six exist as
configuration shells and only A2Z has ever traded here.

Two consequences. Every importer filters on `bizid` (`A2Z_BIZID`, default 100);
without it the chart of accounts loads six times over. And the "two designation
rate schedules" that looked like versioning are simply per-company rates —
A2Z pays Marketing Manager 40/13/5, the other five pay 25/7/5.

## Source of truth, and a caveat that must be resolved

The dump in hand is `a2zbusiness_db_31.08.2026.sql` (268 MB, 129 tables,
1,340,744 rows). **It is not the database the live API serves** — the same
voucher `INSV-001323` returns different customers and amounts in each, and none
of the live customer IDs exist in it. See the migration survey for the evidence.

That does not block development: the schema is identical, so every importer
written against this file works unchanged against the correct dump. It does
block go-live. **Before production: obtain the dump of the database behind
`app.marylandhomesltd.com` and re-run the whole rehearsal against it.**

## Why scripts and not an Odoo module

A one-time migration adds no models and no UI. What it needs is repeatability
and the ability to re-run without duplicating, which Odoo already provides
through external IDs (`ir.model.data`). Every imported record is created with a
deterministic xmlid — `a2z.secus_00QK0LJ585`, `a2z.item_PN_000001` — so a second
run updates the same record instead of creating a twin. That makes each step
idempotent and safely resumable, which matters far more here than a menu.

## Shape of the pipeline

```
a2zbusiness_db_31.08.2026.sql
        │
        │  extract/extract.py        streaming parse, quote-aware
        ▼
   out/*.csv                          one file per source table
        │
        │  import/import_NN_*.py      run through `odoo-bin shell`
        ▼
   Odoo 19 records                    each carrying an a2z.* external ID
        │
        │  import/verify.py
        ▼
   reconciliation report              control totals must tie
```

The extractor never touches Odoo and the importers never touch the SQL file.
That separation means a bad import can be re-run from the CSVs in seconds
without re-parsing 268 MB, and the CSVs can be inspected by hand or in Excel
when a mapping looks wrong.

## Order of work

Dependencies dictate the order. Each step must reconcile before the next starts.

| # | Step | Source | Target | Rows |
|---|------|--------|--------|------|
| 1 | Chart of accounts | `glchart` | `account.account` | 1,362 |
| 2 | Designations | `designation` | `hr.job` + commission rules | 7 |
| 3 | Agents & employees | `agent`, `emp` | `hr.employee` | 743 + 729 |
| 4 | Upline hierarchy | `salesagentparent` | `hr.employee.parent_id` | 26,376 |
| 5 | Customers | `secus` | `res.partner` | 2,817 |
| 6 | Plots & flats | `seitem`, `flats` | `product.template` | 2,791 + 34 |
| 7 | Sales | `salesdt` | `installment.plan` | 2,814 |
| 8 | Schedules | `installmentmst` | plan schedule lines | 442,220 |
| 9 | Collections | `installmentcoll` | payments + journal entries | 24,421 |
| 10 | Commission history | `agentcommission` | `commission.record` | 570,480 |
| 11 | Accounting history | `glheader`, `gldetail` | `account.move` | 48,606 + 102,763 |
| 12 | Withdrawals | `payment` | `commission.withdrawal` | 19,434 |
| 13 | Commission history | `agentcommission` | `commission.record` | 570,480 |
| 14 | Investment structure | *(none — built)* | project + product + `investment.record` | 10 |

Steps 1-6 are masters and can be verified independently. Steps 7-9 are the
transactional core.

**`agsalary` is deliberately not a step.** It holds the same money as
`agentcommission`, aggregated per agent per period instead of per collection.
An earlier revision loaded both, which doubled every agent's earnings
(৳1.12bn of duplicates on top of step 13's ৳1.37bn). Step 13 is the single
source of commission records because it is the granular one — it names the
voucher each share came from — and `agsalary` is kept only as the figure to
reconcile against.

**Step 14 migrates nothing.** The dump contains no investments at all
(`xno_of_installment` is 0 on all 24,421 collections; upstream an investment
is booked as a long-tenure installment). The step builds the
project → product → investment chain the feature needs, so a record fetched
by invoice inherits its royalty terms and commission cascade from the
project.

## Field mappings that are not obvious

Established by inspecting values, not column names — several columns hold
something other than what they are called.

| Source | Holds | Target |
|--------|-------|--------|
| `seitem.xcolor` | road number | plot road attribute — **not** colour |
| `seitem.xsize` | plot number | plot number attribute — **not** size |
| `seitem.xcat` | Block-A … Block-D | block |
| `seitem.xbrand` | Sector-1 / A / B | sector |
| `seitem.xtaxcodepo` | Confirmed / Created | status — **not** a tax code |
| `seitem.xtopcords/xbottomcords` | site-map pixel coordinates | keep for the plot map |
| `secus.xbillingadd` | **father's name** | `res.partner.fathers_name` |
| `secus.xdeliveryadd` | **mother's name** | `res.partner.mothers_name` |
| `secus.xnoname` / `xnorelation` | nominee name + relation | needs two new fields |
| `secus.xcountry` | nationality ("Bangladeshi") | `nationality`, not `country_id` |
| `secus.xnoage` | a date | not an age |
| `secus.xadd1` / `xadd2` | the real address | `street` / `street2` |
| `installmentcoll.xno_of_installment` | the API's `investment_tenure` | 0 = installment, >0 = investment |
| `salesdt.xproj` / `xbranch` | blank or "Head Office" | unusable — derive projects from block/sector |
| `salesdt.xbase_amount` | **0 on every row** | do not use |
| `salesdt.xstdprice` | the PLOT's list price, not the contract | product line reference only |
| `secus.xtotalamt` | **the contract total** | the plan's amount |
| `secus.xbookpay` + `xdownpay` | money paid up front | Odoo `down_payment` |
| `salesdt.xexamt` | equals `xbookpay` — booking money | not a down payment |
| `installmentmst.xsl` | the row's own primary key | the stable import key (`xinsnum` is blank on some rows) |
| `salesagentparent.xparent` | **materialised PATH** of serials `0,2,3,4,…` | last element = immediate parent, via `agent.xagsl` |
| `emp.xfullname` / `xdesig` / `xlevel` | name, designation, ladder level | `emp` is the people master, not `agent` |
| `flats.xflatcode` | the unique flat key | `xflat` is the literal string "No" on every row |
| `glchart.xacc` with hyphens | Odoo 19 allows only alphanumerics and dots | convert `-` to `.` |

## Known bad data to handle at extract time

* **`INS-002278`** — 50,000 installments running to 6191-03-08. Every
  out-of-range due date in the file belongs to this one plan; every other plan
  ends by 2038. Excluded by default, with a flag to include it.
* **`installmentmst.xplantype`** — NULL on all 442,220 rows. Ignored.
* **Duplicate designation rows** — 42 rows holding only two distinct rate
  schedules. Needs a decision on which is current before step 2 can run.

## Blocked, and why

1. **~~Commission history~~ — RESOLVED from the data.** `xcomm` is each
   party's SHARE of the money, not commission payable. Two facts settle it:
   for 24,293 of 24,368 collections the rows against a voucher sum to exactly
   100% of the amount collected; and the company's own agent codes take most
   of it —

   ```
   AG-000001  Company Account        680,486,909   49.5%
   AG-000004  Company                291,978,065   21.3%
   AG-000002  Company Share Holder
   company combined                  972,802,376   70.8%
   real agents                       400,750,824   29.2%
   ```

   So only the 29.2% is agent commission; the rest is retained margin.
   Corroborated by `agsalary`, which carries `xcommission` (gross) and
   `xamount` at exactly 87.5% of it on 7,708 of 7,810 rows — the 12.5%
   service charge that also appears as `xservice_pct`.

   This corrected an earlier overstatement: treating the whole 1.37bn as agent
   commission put outstanding agent debt at ৳786m when the real figure is
   about ৳67.5m (৳400.75m earned less ৳333.2m paid), and made 291 agents look
   overpaid.
2. **~~Designation rates~~ — RESOLVED.** Not two versions: per-company rates.
   A2Z (bizid 100) pays Marketing Manager 40/13/5; the other five companies
   share 25/7/5. Filtering to company 100 answers it.
3. **Company scope.** `bizid` is the company. Six are registered and each has its
   own database. How many are trading decides single- vs multi-company Odoo, and
   that must be settled before the first record moves.
4. **Accounting depth (step 11).** Six years and 151,000 journal lines can move
   in full, or as opening balances at a cut-off. Opening balances are far safer
   and faster; full history only earns its cost if Odoo must reproduce old
   statements.

## Reconciliation

A step is done when its control total ties. These come from the source file and
do not change:

| Control | Value |
|---------|-------|
| Collections received | ৳975,178,796 |
| — of which installments | ৳779,322,796 (24,366) |
| — of which flat bookings | ৳195,856,000 (55) |
| Agent disbursements | ৳333,220,752 (19,434) |
| Scheduled receivable | ৳14,510,029,244 |
| Customers | 2,817 |
| Plots | 2,791 |
| Agents | 743 |
| Accounts | 1,362 |

## Rules for every importer

1. **Idempotent.** Re-running updates through the external ID; it never
   duplicates.
2. **No silent skips.** A row that cannot be imported is written to a rejects
   CSV with the reason. A step reports created / updated / rejected.
3. **Map by value, never by column name.** The source has columns holding
   something other than their name; see the table above.
4. **Nothing invented.** Where the source has no value, the field is left empty
   rather than guessed at.
5. **maryland_live is never a target** until a full rehearsal on odoo192 ties.
