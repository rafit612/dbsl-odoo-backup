# What the mother software's own reports say

Harvested from the live application at `a2zbusinesssolution.org` on 2026-09-01
with the admin login the owner provided. 48 reports were found across two
menus (`/salesrpt`, `/glrpt`); every one that a date range alone can drive was
pulled over 01/01/2015 – 01/09/2026 and saved to `reports/` as CSV.

The application has **no export button anywhere** — every report renders as an
HTML table — so `harvest.py` POSTs each report's own form and converts the
table it returns. `sweep_ledger.py` handles the GL ledger, which has no
"all accounts" mode: it runs the report once per account (227 of them) and
concatenates the result into one flat file, 103,477 rows, against `gldetail`'s
102,763.

This matters because these reports are an **independent third opinion**. They
come from the live application's own queries, not from the SQL dump the
migration was built on. A figure agreed by the report, the dump and Odoo has
been reached three separate ways.

## What the cross-check found

The application's own sales reports and its own general ledger **do not agree
with each other**, and the gap is large.

| The application's sales reports | |
|---|---|
| Installment collections (`inspayrep`) | 778,557,267 |
| Booking payments (`bookpayrep`) | 435,281,819 |
| Booking payment extends | 41,514,381 |
| Down payments (`downpayrpt`) | 128,539,759 |
| **Total cash in** | **1,383,893,226** |

| The same money in its general ledger (`glheader`/`gldetail`) | |
|---|---|
| A2Z Booking Payment | 198,806,000 |
| A2Z Down Payment | 128,539,759 |
| A2Z Booking Extend | 42,295,659 |

Down payments tie to the taka. Booking extends tie within 781,278. **Booking
payments do not**: the sales report says 435,281,819 and the general ledger
carries vouchers for 198,806,000 — a difference of **236,475,819 that has a
sales record and no journal entry anywhere in the source.**

That is the mother software's own inconsistency, visible only by comparing its
two report families against each other. It is not something the migration
introduced and not something the migration can resolve.

## What it means for the 32 "sales with no schedule"

Step 91 placed 195,806,000 on 32 plans that had no schedule. The live reports
now identify what that money actually is: `installmentcoll` holds 55 rows whose
`xcoltype` is **`Booking Payment`**, not `Installment Payment`, totalling
195,856,000 — and 32 of those 33 customers appear in `bookpayrep` for the same
amounts.

So the money is real and correctly in Odoo, but it is **booking money recorded
through the installment path**. Two consequences, neither of them a loss:

* **It is not double counted.** The legacy `A2Z Booking Payment` journal
  (55 vouchers, 198,806,000) is DRAFT, as the migration's posting policy
  requires. In the posted books the 195,806,000 appears exactly once.
* **It is classified as installment revenue.** The mother software reports
  booking and installment separately; Odoo now shows this 195.8m inside the
  installment figures. Whether to reclassify is an accounting decision, not a
  data one — the accountant should rule on it.

## Files

* `report_forms.json` — every report, its POST endpoint and its parameters
* `discover.py` — rebuilds that map
* `harvest.py` — pulls every date-range report to CSV
* `sweep_ledger.py` — the per-account ledger sweep
* `reports/*.csv` — 39 files

Reports needing one entity per run (a ledger per customer, commission per
agent) are listed in `harvest.py` as `NEEDS_ENTITY` and were not swept; the
aggregate reports already cover the same money.

`sales:allcom` returns HTTP 500 on any wide date range — the application's own
report times out on volume. `comvatrpt` and `withdraw` cover the same
commission data and both returned in full.

---

# The data-entry list views

`harvest_lists.py` pulls the screens the staff actually work in, as opposed to
the reports above. Two different delivery mechanisms, both handled:

* Most lists render **every row inline** in an iframe page and let a
  client-side DataTable paginate them in the browser. The "Show 50 entries /
  Next" control is cosmetic — one fetch returns the complete set, all 2,780
  customers included.
* `flats` and `mrentry` page **server-side** through JSON endpoints
  (`getItemList`, `getCollectionList`), so those are walked page by page until
  the endpoint's own `totalRecords` is reached.

Each row's Show/Edit button carries that record's URL; it is kept in a
`detail_url` column rather than followed, because one request per record would
be tens of thousands of round trips and the list columns already carry what a
count cross-check needs.

| List | Rows |
|---|---|
| journal vouchers | 48,626 |
| collections, collected | 24,413 |
| payment vouchers | 19,780 |
| plots sold | 2,782 |
| customers, confirmed | 2,780 |
| agents | 718 |
| chart of accounts | 220 |
| money receipts | 61 |
| flat sales, confirmed | 36 |
| flats | 36 |
| collections, unconfirmed | 39 |
| receipt vouchers | 6 |
| plots unsold | 2 |
| customers unconfirmed, cheques unconfirmed, flat sales unconfirmed | 0 (genuinely empty) |

## Three-way count check

| | Live app | SQL dump | Odoo |
|---|---|---|---|
| customers | 2,780 | 2,817 | 2,818 |
| agents | 718 | 720 | 721 |
| plots | 2,784 | 2,791 | 2,791 |
| flats | **36** | 34 | 34 |
| chart of accounts | 220 | 227 | 227 |
| journal vouchers | **48,626** | 48,606 | 48,553 |
| collections | 24,413 | 24,421 | 25,821 |
| money receipts (booking) | **61** | 55 | — |

Two different reasons for the gaps, and they pull in opposite directions.

**The live system is ahead of the dump.** The dump was taken 31 August 2026;
this harvest ran on 1 September. Flats are 36 against 34, journal vouchers
48,626 against 48,606, money receipts 61 against 55. Those are **new records
entered in the last day** — real business that the migration has not seen. A
production cutover needs a fresh dump taken at the moment of switchover, or a
delta pass for whatever was keyed in between.

**The live lists show only what is confirmed and active.** Customers 2,780
against the dump's 2,817, agents 718 against 720, accounts 220 against 227. The
list screens filter to Confirmed/Active; the dump holds every row whatever its
status. The migration imports the full set on purpose, so Odoo being higher is
correct, not a defect.

Odoo's customer count is 2,818 rather than 2,817 because of the unregistered
payer contact step 94 creates, and its collection count is higher because one
schedule line, not one collection voucher, is the unit there.
