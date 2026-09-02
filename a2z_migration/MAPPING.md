# How the mother software maps into Odoo

The reference for `migrate.py`. One section per source table: what it holds,
where it lands in Odoo, **which column the link is made on**, and the traps.

The traps matter more than the mappings. Every one below cost real debugging
time, and several are columns whose name says the opposite of their contents.

* Source: MariaDB dump of the mother software (`a2zbusiness_db*.sql`)
* Target: Odoo 19 + `installment_management`
* Every importer filters `bizid` (`--bizid`, default **100**)
* Everything is keyed through `ir.model.data`, module **`a2z`**, so re-running
  updates instead of duplicating

---

## The shape of the source

129 tables, but only ~22 carry data. The rest are configuration shells or
views. Six companies exist as configuration (`pabuziness`, bizid 100-105) and
**only bizid 100 has ever traded** — every transactional table holds company
100 alone. Import one bizid at a time or the chart of accounts loads six times
over.

---

## Masters

| # | Source | Rows | Odoo model | Key / link | Traps |
|---|--------|------|-----------|-----------|-------|
| 1 | `glchart` | 1,362 | `account.account` | `xacc` -> `code` | `xaccusage` states AR/AP/Bank/Cash outright — **use it, don't guess types**. Odoo 19 allows only alphanumerics and dots in a code, source uses hyphens (`7005-0001` -> `7005.0001`). Code `7084` appears twice for different people; the second becomes `7084.2`. |
| 2 | `designation` | 42 (7 x 6) | `designation.commission.rule` + `.line` | `xdoctype` -> `hr.job.name` | Three rates per rank by what the money is FOR: `xpctbm` booking, `xpctdp` down payment, `xflat_percent` installment/flat. **The seven installment rates sum to exactly 12.5%**, the same figure the source carries as `xservice_pct`. Created as GLOBAL rules (no project) so they act as the fallback. |
| 3 | `agent`, `emp` | 743 / 729 | `hr.employee` | `xagent` (`AG-000637`) | `xrefid`/`xagsl` is a SERIAL, **not** the number in the agent code: serial 662 is AG-000637. Match `hr.job` by NAME — never overwrite `hierarchy_level`, it collides. Codes are reused across bizid. |
| 4 | `salesagentparent` | 26,376 | `hr_employee.parent_id` | `xparent` -> `agent.xagsl` | **`xparent` is a materialised path** (`0,2,3,4,21,…`), not a parent id. The upline is the LAST element, resolved through `xagsl`. Reading it as an id gives real but wrong uplines. |
| 5 | `secus` | 2,817 | `res.partner` | `xcus` (`CUS000001`) -> `maryland_customer_id` | **`xbillingadd` is the FATHER's name and `xdeliveryadd` is the MOTHER's** — confirmed with the client. Not addresses. |
| 6 | `seitem`, `flats` | 2,791 / 34 | `product.template` | `xitemcode` -> `default_code` (`PN-`/`FN-`) | **`xcolor` is the road number and `xsize` is the plot number.** Not colour and size. Flats key on `xflatcode`, never `xflat` — that column literally contains the word "No", which collapses 34 flats into 1. |

## Transactions

| # | Source | Rows | Odoo model | Key / link | Traps |
|---|--------|------|-----------|-----------|-------|
| 7 | `salesdt` | 2,814 | `installment.plan` | `salesdtsl`; customer via `xcus` | The contract total is **`secus.xtotalamt`**, not `xbase_amount` (always 0) and not `xexamt` (which is NOT the down payment). Verified: `sum(installmentmst.xamount) == xtotalamt - xbookpay - xdownpay` for 82% of plans. 2 rows are `xstatus = 'Deleted'` and are rejected; the other 2,812 are `Confirmed`. |
| 8 | `installmentmst` | 442,220 | `installment.schedule` | `xsl`; plan via the CUSTOMER | There is no plan-number column — `xinsnum` is empty here. The only link is the customer, which is safe because **no customer holds more than one plan** (checked: 0). |
| 9 | `installmentcoll` | 24,421 | `paid_amount` on the schedule | `xvoucher` (`INSV-000001`) | Applied oldest-due-first per customer, because the source has **no voucher-to-installment map**. Any per-line link would be invented. `xno_of_installment` is 0 on all 24,421 rows — see "no investments" below. |
| 10 | `glheader`, `gldetail` | 48,606 / 102,763 | `account.move` + lines | `xvoucher` | phpMyAdmin puts tuples on the lines AFTER `VALUES` — quote-aware parsing required. Debits equal credits on import (17,136,546,045 each). |
| 12 | `payment` | 19,434 | `commission.withdrawal` | `xpaymentid` | ৳6,077,333 of VAT withheld is recorded in the note. 291 agents were paid MORE than `agsalary` says they earned, so the module's balance guard is bypassed for history with a documented `skip_balance_check` context. |
| 13 | `agentcommission` | 570,480 | `commission.record` | `xsl` | See the `xcomm` section below — the single most important thing in this document. |
| 16 | link-up | — | `commission_record.installment_plan_id`, `project_id` | **`xnum`** (the customer code) | `xsaleid` is NOT usable as the key: it mixes sales-invoice numbers (`SINV639-000001`) with collection vouchers (`INSV-`, `CLRC`) and only ~62% resolve. `xnum` is populated on every row and resolves 570,480 / 570,480. |

## Not imported, on purpose

| Source | Rows | Why not |
|--------|------|---------|
| **`agsalary`** | 27,241 | **It is `agentcommission` aggregated per agent per period, and the row counts prove it**: AG-000001's 28,622 commission rows collapse into 67 salary rows, AG-000004's 132,778 into 120. Of the 425 agents in both, **147 have identical totals** and 18 agree within 1%. The other 260 are all in the same direction — `agsalary` is LOWER, by 105,496,630 net — because it only aggregates periods that have been rolled up, while `agentcommission` holds every earning as it happens. Loading both double-counts; loading `agsalary` instead of `agentcommission` would lose the detail and 105m of earnings. Odoo holds the 570,480 detail rows, which is strictly the richer of the two. |
| `salestarget` | 5,255 | **It is not A2Z's, and A2Z's own row is empty.** 5,253 rows carry `bizid = 1`. Exactly **one** row is A2Z's, and it is a placeholder: agent `AG-000001` "Company Account", year 2025, status Open, with all **96** of its target / achieved / percentage columns at `0.000000`. Somebody opened the screen and saved. There is no sales-target data to import, and the application has no target screen in A2Z's menu. `salesmantarget` is empty in every company. |
| purchasing, inventory, manufacturing, sale orders | 0 | Empty in the source, confirmed. |
| the 34 views | — | Derived. Rebuild as Odoo reports if wanted. |
| customer password hashes | — | Portal users get fresh invitations instead. |

---

## `agentcommission.xcomm` is a SHARE, not a commission

The one finding that changes every number downstream.

For **24,293 of 24,368** collections, the rows against one voucher sum to
**exactly 100%** of the money collected. It is a full apportionment of every
taka, not a list of what agents are owed. The company takes most of it through
its own agent codes:

| Code | Name | Share |
|------|------|-------|
| AG-000001 | Company Account | 49.5% |
| AG-000004 | Company | 21.3% |
| AG-000002 | Company Share Holder | — |
| | **company combined** | **70.8%  ৳972,802,376** |
| | **real agents** | **29.2%  ৳400,750,824** |

So only 29.2% is agent commission. Company shares ARE imported, for
traceability, with `state = 'cancelled'` so they can never read as money owed.

Reading the whole ৳1.37bn as agent commission overstates agent debt by ~2.4x
(it put outstanding at ৳786m instead of ৳67.5m) and is what made 291 agents
look overpaid.

---

## There are no investments in the source

`installmentcoll.xno_of_installment` is **0 on all 24,421 rows**. Upstream, an
investment was recorded as an installment plan with a very long tenure — the
client confirmed it ("20 years tenure or more, basically investment product").

So step 14 **migrates nothing**. It BUILDS the chain the investment feature
needs, because a record fetched by invoice inherits its whole configuration
from the project:

```
project (royalty terms, amount split)
   └── product (is_investment_product, points at the project)
          └── investment.record (partner, amount, tenure)
```

Per-project `designation.commission.rule` rows are created too — without them
`action_confirm()` refuses (`_validate_designation_commission_resolvable`).

---

## An agent is a customer first — one human, one contact

The business rule, from the owner: **to become an agent you must first be a
customer.** The company then decides whether to make that customer an agent. So
the same person is legitimately in `secus` AND `agent`, and in Odoo must be ONE
partner — otherwise their own plans, payments and commission never meet on one
record.

Establishing that identity is the hardest matching problem in this migration.
What each candidate key is actually worth, measured on the data:

| Key | Verdict |
|-----|---------|
| **`xnid`** | **Unusable.** It is not a National ID — the owner's developer filled it with generated numbers. Lengths run 2 to 20 digits (a real Bangladeshi NID is 10, 13 or 17) and **277 customer values are shared by more than one customer**; `3720569304` alone belongs to four people. An earlier version of the step matched on it, produced 217 links, and they had to be reversed. |
| `xcusemail` | Right idea, no data: 2 agents and 42 customers have an email, and **not one address appears in both sets**. |
| `xmobile` | **The key — but never alone.** 299 numbers appear in both sets. Alone it produced 202 "matches" including one to an account literally named "A2Z", because families and joint accounts share a number. |
| name | Never alone. Two different men called Md. Yousuf already caused a wrong customer ID to be stamped on an agent. |

**The rule: same mobile AND the same name.** Names are normalised first — and the
honorifics matter in both genders. Stripping only Md./Mr./Alhaj left
"Mst . Masuda Thakur" (employee) and "Mosammat Masuda Thakur" (customer) looking
like two people; they are one woman. Mst, Most, Mosammat and Musammat are all
stripped too, along with the joint-account words below.

Two guards the data demanded:
* **Company accounts are excluded by name** ("Company", "Share Holder", "Head
  Office") — they are not people.
* **More than 5 same-name accounts on one mobile goes to review, not linked.**
  One agent matched 52; that is the signature of an agent registering customers
  under his own number, not one man buying 52 plots.

Result: **177 linked**, 545 written to `a2z_agent_customer_review.csv` for a
human. Every surviving link was verified to share the customer's mobile.

## "& Gong" means a group

`Gong` / `Gonj` / `Gonh` is Bengali for a group: several people buying one plot
or flat together. So `Abdul Jalil & Gong` is one customer account for several
buyers, and the co-buyers' names are frequently inside the name itself, comma
separated: `Md. Anwar Hossain, Sakira Khatun`. Any name comparison has to strip
the suffix, and a shared mobile across "& Gong" accounts is expected, not
suspicious.

## There is no project dimension either

`salesdt.xproj` is null or one repeated value, and `seitem` has no site column.
The only geography is block and sector. Sector is the only project-like level,
so step 15 derives projects from it:

| Project | Products | Plans | Contract value |
|---------|---------:|------:|---------------:|
| A2Z Land — Sector-1 | 2,777 | 2,764 | ৳14,839,721,598 |
| A2Z Apartments (Flats) | 34 | 34 | ৳272,000,000 |
| A2Z Land — Sector-A | 11 | 11 | ৳62,116,800 |
| A2Z Land — Sector-B | 3 | 3 | ৳18,000,000 |

Linked through `product_template.real_estate_project_id`, which is the module's
own route to `plan.project_id` (`_onchange_product_lines_set_project`) — so a
sale made tomorrow classifies itself the same way. **The names are invented;
the source never says what these sites are called.**

---

## Two different "companies": `bizid` and `res.company`

The word means two things in this migration and confusing them costs a reload.

**`bizid` is the company in the SOURCE.** The dump carries six of them. Every
transactional table holds only `bizid = 100` (A2Z), but the configuration
tables — `glchart` (227 accounts x 6), `glchartsub`, `designation` (7 ranks x
6), `agent`, `emp` — carry all six. Loading without the filter multiplies the
chart of accounts by six and mixes five other companies' commission rates into
A2Z's. `_base.load()` filters on it; `--bizid` changes it.

This is also why `salestarget` is not imported (see above): it is `bizid = 1`,
another company's data sitting in the same dump.

**`res.company` is the company in the TARGET.** Fourteen import steps read
`env.company` — the acting user's default. That is correct while the target
holds one company and a silent mis-file the moment it holds two. `--company`
(name or id) pins it: `tools/run_step.sh` prepends a line to the script stream
that rebinds `env` to that company before the step's own code runs, so every
later `env.company` follows it.

The Odoo side only started isolating companies properly in
`installment_management` **19.0.2.1.94**: before that a `company_id` was stamped
on 42 models and filtered by none, accounts and journals were one system-wide
value, and designation-rate resolution could return another company's rule. If
you are loading into a target older than that, everything lands in one company
whether you ask for it or not.

| | Source | Target |
|---|---|---|
| Field | `bizid` | `res.company` |
| A2Z's value | `100` | whatever you name |
| How many exist | 6 | as many as configured |
| Flag | `--bizid` | `--company` |
| Read by | `_base.load()` | `env.company` in 14 steps |

**Today's target (`odoo192_db`) has exactly one company**, id 1, "My Company" —
570,550 commission rows, 2,812 plans and 722 employees all belong to it. So
`--company` is unnecessary right now, and every isolation rule matches its only
company. Two things to do before a second company is ever added: rename company
1 to the real business name, and assign the rows that predate 19.0.2.1.94 on
`investment.tier`, `promotion.rule`, `incharge.year.rate` and
`installment.payment.min.max.rule`, whose company is blank and therefore reads
as "shared by everyone".

---

## Every plot and flat is unique — so stock is a real number

Checked before anything was built on it: **2,812 products sit on exactly one
plan each, none on two, and 13 have never been sold.** A plot is a place; it is
sold once. That makes a quantity of 1 per product a true statement about the
world rather than a modelling convenience, and it makes "13 on hand" a real
answer to "what is left to sell".

Step 29 therefore sets all 2,825 plot/flat products to `type='consu'` with
`is_storable = True` and receives 1 unit of each unsold product into WH/Stock
through an inventory adjustment (`stock.quant` with `inventory_mode`, then
`_apply_inventory()`), which is how Odoo 19 books opening stock — writing
`quantity` directly leaves no move and no audit trail.

| | |
|---|---:|
| Plot/flat products | 2,825 |
| Sold (on exactly one plan) | 2,812 |
| On more than one plan | 0 |
| Unsold, now on hand | 13 |
| List value of the 13 | ৳45,850,000 |

**Valuation is deliberately left at zero.** `seitem` carries selling prices
only — there is no acquisition cost, development cost or land cost anywhere in
the source. A cost per plot would have to be invented, and an invented cost
becomes a balance-sheet number that reads as fact. Supply real costs and the
inventory valuation becomes meaningful; until then the quantity is true and the
value is honestly blank.

One counting trap, since it cost time: an inventory adjustment writes the
counterpart to a location of usage `inventory`, so a naive `SUM(quantity)`
across all quants returns 0. Count only `internal` locations.

---

## 35 plans have no schedule — and 32 of them were paid

`installmentmst` holds no rows for 35 of A2Z's confirmed sales. This is not a
dropped import: the mother software booked those sales through the installment
screen without ever generating a term, and they read as outright purchases.

Step 09 applies each customer's collections to their schedule, oldest due
first. With no schedule to apply to, it silently dropped every taka — and 32 of
those 35 customers had in fact paid, BDT 195,806,000 across 54 vouchers. Money
that existed in the source and did not exist in Odoo is the one outcome a
migration is not allowed to produce, so **step 91 (`import_09b_scheduleless.py`)
gives each of them a single schedule line carrying exactly what was received**,
marked paid and dated from the last voucher. Step 18 then invoices and pays it
down the same path as every other line, so it reaches AR, the customer statement
and the GL with no special case anywhere downstream.

Two decisions inside it, both deliberate:

* The line's amount is **the money actually received, not the plan's total**.
  Several of these customers paid more than the plan's face value (BDT 10.0m
  against an 8.0m plan is the common shape). Writing the plan total instead
  would invent a balance they do not owe, on top of already having lost their
  money once.
* The three plans with no collections at all (`INS00048`, `INS00184`,
  `INS00195`) get **nothing**. They stay schedule-less, which is what the
  source says about them.

Separately, two customers whose plans *do* have a schedule paid BDT 2,100,846
more than that schedule totals. That is an advance, not a missing line, and it
is left alone for the accountant to rule on.

## Two defects found while writing the reconciliation report

Both were invisible to the verifiers, because the verifiers checked Odoo
against itself. Comparing against the source found them.

**1. 144 schedule rows never imported, and Odoo invented 12 in their place.**
Step 08 links a schedule row to a plan through the customer, using a map built
from `salesdt` at the start of the run. A plan created *after* that map is
built — which happens on a re-run, where step 07 adds a sale a previous step 08
never saw — lands its rows in "no plan match", and nothing retries them. Nobody
notices, because the plan still shows a schedule: Odoo generated one when the
plan was created. `INS00079` carried 12 invented lines of BDT 437,500 starting
2026-09-20 against a real schedule of 144 lines of BDT 36,111.11 running
2024-04-20 to 2036-03-20.

Step 92 (`import_08b_missed_schedules.py`) is the sweep step 08 lacks: it
re-reads `installmentmst`, keeps only rows whose external ID does not exist,
and deletes Odoo-generated lines on the plans it touches — but only lines that
carry no money.

**2. Every migrated commission had a NULL `net_amount`, so every agent's
balance read zero.** `commission.record.create()` fills `deduction_amount`,
`administration_deduction_amount` and `net_amount` inside a block guarded by
`if vals.get('deduction_percent') is None:`. Step 13 passes
`deduction_percent = 0.0` on purpose — the source's `xcomm` is already what the
agent earned. **0.0 is not None**, so the guard skipped and all 570,480 rows
were left with those three fields NULL.

`net_amount` is what the balance formula sums, so the agent-facing balance was
BDT 0 instead of BDT 90.2m. The money was migrated correctly; it was invisible.
Step 93 (`import_13b_net_amount.py`) sets `net_amount = commission_amount`, and
refuses to run if any row carries a non-zero deduction percent.

**The lesson for any future step: `vals.get(x) is None` is not the same test as
`not vals.get(x)`.** A deliberate zero walks straight through it.

## The reconciliation, to the row

| | Rows |
|---|---|
| `installmentmst`, A2Z's own (bizid 100) | 442,220 |
| less the corrupt `INS-002278` (50,000 lines to year 6191) | −50,000 |
| less rows for 5 customers who have no sale at all in `salesdt` | −10 |
| plus lines step 91 created for sales that never had a schedule | +32 |
| **expected, and present in Odoo** | **392,242** |

Odoo-generated schedule rows: **0**.

## Where the booking payment money actually is — a correction

I reported that A2Z's own sales report and its own general ledger disagreed by
BDT 236,475,819. **That was wrong, and the error was mine.**

`bookpayrep` reports booking payments of 435,281,819. I compared that against
the journal *named* `A2Z Booking Payment` — 55 vouchers, 198,806,000 — and
concluded the rest had no journal entry. It does. **Most booking money is a
credit line inside the Sales Voucher itself**, not a separate voucher:

    SINV639-000018   Dr 1010 Trade receivables   7,150,000
                     Cr 1010 Trade receivables     150,000   <- the booking

Totalling every credit to `1010` by the voucher type that carries it:

| Voucher type | Lines | Credited to receivable |
|---|---|---|
| Installment Collection | 16,632 | 485,832,399 |
| Clearing Cheque | 7,687 | 291,767,535 |
| **Sales Voucher** | **2,774** | **247,162,654** |
| **Booking Payment** | **55** | **198,806,000** |
| Down Payment Voucher | 646 | 128,539,759 |
| Booking Payment Extend | 828 | 41,514,381 |
| **Total** | **28,622** | **1,393,622,728** |

Booking money is therefore 247,162,654 + 198,806,000 = **445,968,654**, which
is 10,686,835 MORE than the report shows, not 236m less. Tested per customer:
**2,799 of 2,807 match exactly, 99.7%.** Of the remainder, four customers
appear only in the report (8,848,965) because the report was read on 1
September and the dump is dated 31 August.

Against the application's own four reports — installment 778,557,267, booking
435,281,819, extends 41,514,381, down payments 128,539,759, total
1,383,893,226 — the general ledger's 1,393,622,728 agrees **within 0.7%**, and
the gap is post-dump timing.

**A2Z's books are internally consistent.** The lesson is the one this migration
keeps teaching: a journal named for a document type does not necessarily hold
all of that document type's money. Sum by what the line does, not by what the
journal is called.

Odoo carries all of it, journal for journal, exactly:

| Journal | Dump | Odoo | |
|---|---|---|---|
| A2Z Sales | 247,162,654 | 247,162,654 | exact |
| A2Z Booking Payment | 198,806,000 | 198,806,000 | exact |
| A2Z Down Payment | 128,539,759 | 128,539,759 | exact |
| A2Z Installment Collection | 485,832,399 | 496,473,912 | + post-dump delta |
| A2Z Cheque Clearing | 291,767,535 | 292,452,707 | + post-dump delta |
| A2Z Booking Extend | 41,514,381 | 41,770,181 | + post-dump delta |

## Commission state: paid vs owed

`agentcommission` says a commission exists; it does NOT say whether the agent
has been paid it. Importing every record as `paid` makes each agent's balance
read **zero** — the module counts as available only records in state `approved`
with no withdrawal (`commission_record._read_balance_totals`). Earned
৳400,750,882 and withdrawn ৳333,220,237 were both right while the one number an
agent actually looks at was wrong by ৳67,530,645.

Step 22 walks each agent's records oldest first, marks them `paid` up to what
that agent actually withdrew (from `payment`), and `approved` beyond. FIFO, the
same order step 9 applies collections in.

**41 agents were paid more than their records account for**, so their balance
goes negative. That is the honest result — either they were genuinely overpaid
or the dump's earnings history is incomplete — and it is better visible than
hidden behind a zero.

**No loans exist in the dump.** The module has a full loan/advance feature
(`commission.balance.adjustment`), and zero records came from A2Z. If agents do
take advances upstream, that data has not been supplied and it changes what
agents are owed.

## The legacy ledger IS the books (step 101)

Odoo was carrying two parallel sets of books in different accounts. The legacy
general ledger, imported from `glheader`/`gldetail`, sat DRAFT and therefore in
none of Odoo's reports. On top of it an invoice-and-payment layer — 25,862
invoices, 25,886 payments — was posted, describing the same money by a
different route and only for what had been collected.

Odoo's posted trial balance was BDT 2.45bn against the application's 15.37bn,
and **the balance sheet carried no receivable at all** while customers owed
13.92bn.

The legacy ledger never needed that layer. It is Odoo-native as imported:
`1010 Trade receivables` is `asset_receivable` and reconcilable, every bank and
cash account is `asset_cash`, and step 27 had already put a party on 31,428 of
its 31,485 lines. Posted, it drives Partner Ledger, Aged Receivable and
Payments Matching off the same accounts the client reads.

**Step 101** resets the invoices and payments to draft — kept, not deleted,
with every schedule link intact — and posts all 28,709 legacy entries. They
cannot both be posted: `3001 Sales` would be credited twice, 1,029,928,399 of
it, and two receivable balances would show.

`A2Z_REPOST_UNDO=YES` reverses it. A `pg_dump` is taken first regardless.

### The result, against the application's own trial balance

| | Before | After |
|---|---|---|
| Accounts agreeing within 1 taka | 95 of 108 | **99 of 106** |
| Sum of every difference | 30,659,620,353 | **3,805,855** |
| Receivable on the balance sheet | 0 | **13,923,823,685** |
| A2Z journals fully posted | 2 of 9 | **9 of 9** |

The seven remaining differences net to **minus one taka** and each is Odoo
being more correct, not less: 778,278 is the suspense treatment of two
vouchers the source cannot balance, 3,000 is a duplicated credit line removed,
and ~1.12m is entries dated 1 September that the application's own report cut
off at its end date.

### Two faults this uncovered

**Step 97 keyed its journal by name where step 11 uses the code**, so 72
vouchers fell through to whichever A2Z journal sorts first. Fixed in both, and
step 100 moved the records.

**Step 27 could not reach the delta vouchers.** It maps a voucher to its party
through the extracted CSVs, and the 73 delta vouchers came from the live
application, so it walked past them — leaving 57 receivable lines holding
51,099,912 with no partner. **Step 102** attributes them from
`delta__voucher_lines.sub_account`, and rescues a final six from their own
narration, which names the customer outright. Receivable lines with no partner:
**zero**, across 2,816 named customers.

## What WAS posted, and why it was safe

Thirty-three draft entries touched neither `1010` nor `3001`, and their own
accounts — Commission received, Advance Commission, Stamp Fees, Agent Salary
Advance, Construction Material — carried nothing posted at all. Nothing else
in Odoo represented them, so keeping them draft protected nothing and simply
left BDT 2,250,498 of real income and expense out of the books. Step 100 posts
them, alongside their already-posted peers in A2Z Payment Voucher and A2Z
Miscellaneous.

The same step fixed a fault it uncovered: **step 97 looked its journal up by
name where step 11 uses the code**, so every voucher whose document type did
not match a journal name fell through to whichever A2Z journal sorts first.
Seventy-two vouchers — 24 agent salary payments among them — were sitting in
"A2Z Booking Extend". Step 97 now uses the same `DOC_TO_CODE` map as step 11,
and step 100 moved the records already created. **A fallback that silently
succeeds is worse than one that fails.**

## The books: which entries get posted

Decided with the owner: **the Odoo documents are the books.** A legacy entry is
posted only where no Odoo document books that money, so nothing is counted
twice.

| Legacy journal | Entries | Posted? | Because |
|----------------|--------:|---------|---------|
| A2Z Payment Voucher | 19,755 | **yes** | agent payouts; the withdrawal records carry no entry of their own |
| A2Z Miscellaneous | 129 | **yes** | no Odoo equivalent |
| A2Z Installment Collection | 16,632 | no | the invoice + its payment book it |
| A2Z Cheque Clearing | 7,687 | no | the payment posts to Bank directly; clearing again double-debits the bank |
| A2Z Sales | 2,812 | no | recognised the FULL contract value at signing (৳15,292,651,898); revenue is now recognised per installment |
| Booking / Extend / Down Payment | 1,529 | no | collections |

Land-sale income is **`3001 Sales`** — the account A2Z's own entries credit.
Invoices must land there, or revenue splits across two accounts.

---

## Amount split configuration

Commission on land is **12.5%**, and that is migrated, not chosen: it is what
the seven designation rates sum to. The remaining 87.5% is internal policy and
appears nowhere in the dump — the owner chose:

| | Company | Agency | Admin | In-charge | SB | Commission |
|---|---:|---:|---:|---:|---:|---:|
| Land projects | 62.5 | 20 | 5 | 0 | 0 | **12.5** |
| Investment (GBC) | 50 | 20 | 5 | 0 | 0 | **25** |

Commission % is a COMPUTED remainder in the module — set the other five and it
follows.

Note: the project's `designation_commission_total` badge sums **INVEST** rates
only, so it reads 0.00 on land projects and warns "12.5% BELOW". That warning
is an investment-side metric misfiring on a land project, not a data fault.

---

## Guards you must not trip

Learned the hard way; `migrate.py` handles all of these.

1. **`action_confirm()` on a migrated plan REGENERATES the schedule** and would
   destroy 392,210 lines and every paid amount. States are written directly,
   the way `_check_plan_completion` writes them.
2. **A paid invoice on a plan generates commission** via
   `_invoice_paid_hook`. Step 18 turns `enable_auto_commission` off and
   restores it, or the 570,480 historical records get doubled.
3. **`_sync_with_invoice_payment()` stamps `paid_date = today`.** Step 18 turns
   `enable_installment_payment_sync` off too, or three years of collection
   dates become today's date.
4. **Odoo 19 payments need an outstanding account.** `_generate_journal_entry`
   only builds a move for payments that have one; without it the payment sits
   in the new `in_process` state, no entry, nothing reconciled, invoice
   residual unchanged. Step 18a points the payment method at the bank account.
5. **`commission_record.unlink()` refuses state approved/paid**, and
   `account_move.unlink()` refuses anything in the audit trail. Take documents
   out of the trail first (payments -> schedule link -> draft -> plan link);
   never patch the guard.
6. **A project's royalty rate is gated to Investment Administrators and
   `sudo()` does not satisfy it** — the guard tests `has_group` on the acting
   user. Steps 14 and 19 act as `base.user_admin`.
7. **ORM `write()` on 570k records does not finish.** Step 16 updates the two
   many2one columns in SQL, then recomputes the single stored field that
   depends on them (`partner_id`) in one pass. Check field by field before
   doing this — it is only safe because nothing else depends on those columns.
8. **Re-running a step's update path can ADD one2many lines instead of
   replacing them.** Three designation rules ended up with every rate twice;
   Marketing Manager would have paid 80% of booking money instead of 40%.
   `fix_duplicate_commission_lines.py` is in the pipeline for this reason.

9. **`odoo-bin -i` is a no-op on a module Odoo already has installed.** The
   custom modules must be deployed BEFORE the import steps run (that is why
   `legacy_agent_code` came out blank on all 721 employees the first time), and
   deploying an UPDATE to one already installed needs `-u`, not `-i`. Without
   it the new code lands on disk, the schema and views never move, and the
   deploy reports success. `tools/deploy_modules.py --update <module>`.

---

## Step 18a deletes every invoice and payment — it is a pilot cleanup

`import_18a_invoice_config.py` does two unrelated things: it fixes the payment
method and income account configuration, and it removes the 200-invoice pilot
that exposed those faults. The second half searches `out_invoice` and
`account.payment` with **no filter at all**.

On 2026-09-01 a resumed pipeline re-entered it against the finished database.
It would have deleted all 25,787 invoices and all 25,787 payments; it was
stopped mid-run, before the delete loop began, and nothing was lost.

The step now refuses: more than `A2Z_PILOT_MAX` (500) documents means this is
real history, so it applies the configuration and exits 0 without deleting.
`A2Z_PILOT_WIPE=YES` is the only way past it, and has to be typed on purpose.

**When resuming, skip step 18.** Its configuration is already applied and
permanent (the Bank journal's inbound method line points at the Bank account,
and `Installment Payment Service` credits `3001 Sales`); only step 19 needs to
run again, and it is idempotent — it invoices only lines that have money and no
invoice yet.

## Before this goes to production

**The dump in hand is A2Z's, not the database the live API serves.** The same
voucher `INSV-001323` returns different customers and amounts in each, and none
of the live customer IDs exist in it. The schema is identical, so every
importer here runs unchanged against the correct dump — but until that dump
arrives, this is a rehearsal.

```
./migrate.py --dump /path/to/real_dump.sql            # dry run first, always
./migrate.py --dump /path/to/real_dump.sql --commit
./migrate.py --verify-only                            # the match, any time
```


## The commission classification, and a correction

`agentcommission` classifies every commission **twice**, and the difference
matters:

* `xcomtype` — five values: Installment, Sales, Booking Payment, Booking
  Payment Extend, Down Payment.
* `xdoctype` — **twenty-nine** values: `Installment SB Bonus`,
  `Down Payment Company Bonus`, `Booking Extra Rest Of Money`,
  `Installment Company Account`, and so on.

Step 13 migrated `xcomtype` as `commission_record.stream_type` and dropped
`xdoctype` entirely. Every taka still arrived — the totals tie to the taka and
721 of 723 agents reconcile — but the *reason* for each taka did not. SB Bonus
became indistinguishable from ordinary installment commission.

I got this wrong once in a report to the owner. Asked whether SB Bonus and
in-charge existed in the source, I checked `xcomtype`, found five values, and
answered that they did not exist. They do:

| category | rows | amount |
|---|---:|---:|
| SB Bonus | 162,274 | 31,449,578 |
| in-charge (`Rest Of Money`) | 72,900 | 270,816,197 |
| company share (`Company Account` + `Company Bonus`) | 81,055 | 705,457,122 |
| extra bonus | 116,297 | 19,662,210 |

**Step 104** puts the classification back, on a new field
`commission_record.legacy_doctype` (module 19.0.2.1.97). Every commission
carries the external ID `a2z.comm_<xsl>`, so the mapping is one to one with
nothing to guess: 570,480 of 570,480 matched, and all 29 classifications have
the same row count in Odoo as in the dump.

The lesson worth keeping: a column that answers a question is not the same as
the column that answers it *well*. Two classification columns existed and I
checked the coarser one.


## The 778,278 in suspense — resolved

`9999 A2Z Migration Suspense` was the one open accounting question. It is not
a mystery balance: it is **exactly two source vouchers that have a debit and no
credit at all**, which step 95 balanced by parking the missing side there.

| voucher | amount | the source's own narration |
|---|---:|---|
| `JV--68300087` | 614,275 | Being the amount paid for construction material, labours, Noc, Business Development and Baina for land purchase |
| `JV--68300130` | 164,003 | Being the amount paid to SEL tritend tower as office rent by cheque no 0503976 |

614,275 + 164,003 = **778,278**, and nothing else is in the account.

Confirmed three ways: the live application's own record pages show the same two
vouchers unbalanced by the same amounts, the dump's `gldetail` carries a debit
row and no credit row for each, and Odoo's suspense account holds exactly those
two entries and no others.

Both narrations describe money **paid out**, so the missing credit is almost
certainly a bank or cash account — the third voucher, `PAY-68807601`, names its
cheque. The accountant needs to say which account each was paid from; once
posted, suspense reaches zero.

## Three-way verification of the ledger

Every A2Z voucher was read a third time, from the application's own record
pages (`webexport/harvest_details.py`), giving 102,807 GL lines across 48,626
vouchers:

| | debit |
|---|---:|
| the 48,553 vouchers the dump also has — record pages | 17,137,327,326 |
| the same vouchers in the dump | 17,137,327,326 |
| every voucher on the record pages | 17,186,211,034 |
| Odoo, posted A2Z journals | 17,186,211,031 |

Exact against the dump; **3 taka** apart from Odoo across 17.19 billion. The 73
vouchers the dump lacks were entered after it was taken and came in through
step 97.

Three conventions had to be reconciled first, each of which looked like a data
fault until it was understood: `gldetail` has one amount column plus a
Debit/Credit flag rather than two columns; it signs credits negative while the
record page prints them positive; and every `PAY-` voucher appears on two
different lists, so reading both counts its lines twice.


## The booking-payment question, settled

I twice reported that BDT 236,475,819 of booking payments had a sales record
and no journal entry anywhere. **That was wrong**, and the reason is worth
keeping: booking payments are mostly **not their own voucher**. They are a
credit line *inside* the Sales Voucher.

One customer's Sales Voucher, `CUS000023`:

| account | debit | credit |
|---|---:|---:|
| `1010` Trade receivables | 3,500,000 | |
| `3001` Sales | | 3,500,000 |
| `1010` Trade receivables | | **100,000** ← the booking payment |

Summed across the whole ledger:

| | lines | amount |
|---|---:|---:|
| booking folded into `A2ZSA` (receivable credits) | 2,774 | 247,162,654 |
| `A2ZBP` dedicated booking vouchers | 55 | 198,806,000 |
| **booking in Odoo's ledger** | **2,829** | **445,968,654** |
| the application's own sales report | 2,837 | 435,281,819 |

Odoo carries **10,686,835 MORE** than the report, not 236m less — a 2.4%
difference over 8 rows. Booking extend agrees too: app 41,514,381, Odoo
41,770,181.

What *is* genuinely unmatched is far smaller: 37 customers, all 2026 sales,
whose booking money the app reports while `secus.xbookpay` is zero —
208,159,165 between them, of which **173,306,000 is already in Odoo** through
steps 91/97/98. The real shortfall is 11,853,165, mostly the four customers
added after the dump was taken.

The lesson: a total that does not match is not evidence of missing money until
you have found where the money is *classified*. Comparing a report family
against a journal of the same name is not the same as comparing it against the
ledger.
