## 19.0.2.1.85 (2026-08-30) — Customer ID fetch removed; the intended API contract pinned

### The Customer ID is no longer fetchable at all
The owner: *"customer id fetch not needed, it will auto fetch from invoices."* The old
customer-ID lookup is gone from the investment form — both the search/fetch widget and the
"Re-fetch by Customer ID" header button. The field is read-only and arrives filled in by the
invoice fetch. The customer-ID endpoint (`get-investment.php`) is the previous generation of this
integration and is no longer used to create investments.

### The payload the mother software will send
The owner supplied the intended response for `INSV-001323`. It differs from what the live endpoint
returns **today** in ways that would break naive parsing:

| | live today | intended |
|---|---|---|
| `amount` | `"12083.333333333"` (string) | `200000` (**number**) |
| `investment_tenure` | `"0"` (string) | `5` (**number**) |
| `year` / `month` | strings | numbers |
| `cheque_no` / `bank` | `null` | `""` (empty string) |
| `collection_type` | Installment Payment | Investment Collection |

Both shapes work — the defensive parsing added in 2.1.77 handles numbers, strings, nulls and
empty strings alike. `tests/shell/test_invoice_live_contract.py` (8 scenarios) pins the intended
contract using the owner's payload copied verbatim, so the switchover cannot break silently.

**As of this release the live endpoint still returns the old data** (Momena Moonjarin /
Installment Payment / strings), which the type gate correctly blocks. The demo API now serves the
intended payload for `INSV-001323` so the happy path can be exercised today.

Proven end to end on the demo instance over real HTTP: typing **1323** produced
`INV/2026/00011` — M Kamrul Islam created with mobile and email, customer ID `3NR73DJA3Q` filled
in by the fetch alone, ৳200,000, funding 2026-08-30, 5-year tenure, **auto-confirmed**, with 5
royalty periods and 45 commission records generated.

## 19.0.2.1.84 (2026-08-30) — the invoice drives the fetch, not the Customer ID

The Fetch button was still sitting on **Customer ID (A2Z)** — the *previous generation* of this
integration — while the invoice field, which is now the way in, was a plain text box. Swapped:

* **A2Z Invoice / Voucher** now carries the Fetch button (new `maryland_invoice_fetch` widget).
  Type any form and press Fetch (or Enter); the number completes itself to `INSV-001323` as you
  leave the field, because the endpoint matches that exact form only.
* **Customer ID (A2Z)** is now a plain **read-only** field, filled in *by* the invoice fetch.
  Nobody types it any more.

One fetch fills the investor, the Customer ID, the amount, the funding date, the tenure, the
product and the journal.

### Header buttons
"Re-fetch from Maryland" (customer-ID endpoint) is replaced by **"Re-fetch from Invoice"**. The old
button survives only for a record that predates the invoice flow and has no voucher yet, so those
can still be completed.

### Why an onchange and not a button
Same reason as the customer widget: a button forces Odoo to save first, and a brand-new investment
cannot be saved — Investor, Amount and Project are required and still blank, which is precisely
what the fetch is about to fill in. The widget writes a nonce field and a real server-side onchange
does the work, which is also the only thing that converts Many2one values to `[id, display_name]`
and dates to real date objects for the browser.

### Guards on the form path too
A non-investment voucher warns and fills **nothing**; a voucher already used by another investment
warns and points at it instead of duplicating. Verified in `test_invoice_lookup.py`, now 47
scenarios.

## 19.0.2.1.82 (2026-08-30) — month-end funding no longer creates a phantom royalty period

Royalty due dates were stepped **cumulatively** — each one computed from the previous. The first
month too short to hold the day clamped it, and the clamp then stuck for the rest of the schedule:

```
funded 30 Aug -> 28 Feb (clamped) -> 28 Aug -> 28 Feb -> 28 Aug ...
```

Drifting two days early meant the schedule never landed on its own maturity date, and the loop
turned the leftover into an **extra royalty period** — real money paid to the investor, plus the
commissions riding on it.

| Funded | Periods before | Periods after |
|---|---|---|
| 28 Aug 2026 | 6 | 6 |
| **30 Aug 2026** | **7** | 6 |
| **31 Aug 2026** | **7** | 6 |
| 1 Sep 2026 | 6 | 6 |

On a ৳500,000 investment at 12%, that phantom period was worth **৳30,000**.

Each due date is now measured from the royalty start (`base_start + n × interval`), never from the
previous date, so 30 Aug + 12 months lands back on 30 Aug and the final period equals the maturity
date exactly. February still clamps to the 28th/29th — it has to — but August returns to the 30th
instead of the clamp sticking forever.

Partial regeneration after a transfer is unchanged: with a `from_date` the first period still
begins at that date, and only the DUE dates move onto the base_start grid.

### No migration, and nothing to repair
Existing royalty lines are never regenerated, so already-funded investments are untouched. Checked
maryland_live before deploying: **0 of 40 investments** have a stub period, and every funded
investment landed on the 18th, 22nd or 23rd — no production record could have been affected. The
fix is purely preventive.

Found because `test_royalty_approval` began failing on 30 Aug and nowhere else — a calendar-driven
failure, not a code change. That test passes again, and
`tests/shell/test_royalty_schedule_month_end.py` (6 scenarios) now pins the behaviour so it cannot
silently return.

## 19.0.2.1.81 (2026-08-30) — demo API, smarter journal pick, safer auto-confirm

Three fixes, all found by running the invoice flow against a real HTTP endpoint rather than a
mock. The real system still has no Investment Collection voucher, so a **demo API** now stands in.

### Demo API
`/opt/a2z-demo-api/serve.py` on the server (systemd unit `a2z-demo-api`), bound to **127.0.0.1
only** — it serves fabricated data and must never be reachable from the internet. It deliberately
reproduces the real endpoint's quirks, because a friendlier fake would hide the bugs it exists to
catch: string numbers, null cheque fields, exact voucher matching, and `success: true` with an
empty `data` array on a miss.

Six demo vouchers, each exercising a different path:

| Voucher | Exercises |
|---|---|
| 900001 | cash, Confirmed → create + auto-confirm |
| 900002 | cheque via City Bank, same customer → bank match + contact reuse |
| 900003 | Pending upstream → stays draft |
| 900004 | unmapped collection type → product prompt |
| 900005 | Installment Payment → blocked |
| 900006 | unknown bank → journal prompt |

The **demo instance** (odoo192) points at it. **maryland_live stays on the real endpoint** — switch
either one with a single field in Settings.

### Several cash journals no longer nag
Resolution used to prompt whenever more than one journal of the right type existed. It now falls
back to the receipt journal the system is **already configured to use for investments**
(`investment_receipt_journal_id`) — the same journal a manual investment would have defaulted to.
Deliberately NOT applied when the collection names a specific bank it cannot match: booking to the
wrong bank silently is worse than asking.

### A failed auto-confirm no longer throws away the investment
When A2Z says "Confirmed" but `action_confirm()` refuses (a project pending review, missing
commission rules, a permission the user lacks), the whole fetch used to roll back and the employee
lost everything. The investment is now kept as a **draft**, with the exact reason in the chatter
and "press Confirm on this record — there is no need to fetch the invoice again."

### Chatter HTML was being double-escaped
`message_post()` escapes a plain `str`, so every `<b>` in these messages rendered literally as
`&lt;b&gt;`. Bodies are now `Markup`, with the substituted values (including exception text) still
escaped. A regression test asserts no `&lt;b&gt;` reaches the chatter.

`tests/shell/test_invoice_lookup.py` is now 39 scenarios.

## 19.0.2.1.78 (2026-08-30) — trace an A2Z invoice through the whole system

Two things: the API is the source of truth for the **amount**, not for our configuration; and
anything derived from an invoice must be traceable back to it.

### The lock was too tight — relaxed
Owner: *"I just put amount of investment from API, all will work according my system."* Tenure,
product, project and journal are **our** configuration, so they are editable again even on an
invoice-sourced investment. Still frozen, because these are the API's own facts: **investment
amount, funding date, investor, customer ID and voucher**.

### The invoice now travels with the money
`investment_voucher` is a stored, indexed field on every record that hangs off an investment, so
any royalty, commission, journal entry, deduction or split resolves back to the invoice it came
from — 12 tables in all:

| | |
|---|---|
| royalty + renewal lines | `investment.royalty.line`, `investment.renewal.line` |
| commissions | `commission.record`, `investment.commission.structure` |
| company / agency / administration / deductions | `investment.amount.split` |
| in-charge | `investment.incharge.line`, `investment.incharge.pool`, its allocations |
| special bonus | `investment.sb.line`, `investment.sb.candidate` |
| accounting | `account.move` |
| transfers | `investment.transfer` |

### Searchable by invoice everywhere
Investment plans, royalty, commissions, amount splits, contacts, journal entries — plus the two
places with no direct investment link, which reach through instead: **commission withdrawals**
search through their commission lines, and **royalty withdrawals** through the investor. Typing
the short form works everywhere: `4242` finds `INSV-004242`, because the search normalises the
voucher the same way the fetch does.

In Accounting, the voucher is on the core journal-entry list (optional column) and its search, so
an accountant can trace a posted entry back to the collection without leaving the app.

### A2Z Invoices smart button on the customer
The contact form now shows how many A2Z invoices that customer holds and opens the list. Hidden
when they have none.

Verified by `tests/shell/test_invoice_traceability.py` — 23 scenarios that confirm and fund a real
invoice-sourced investment and then require every derived record back by voucher alone, including
the actual agency (৳150,000) and administration (৳25,000) money, both in-charge branches
(recipients configured, and the unallocated-pool case), and negative controls proving the
withdrawal searches do not over-match.

## 19.0.2.1.77 (2026-08-30) — start an investment from an A2Z invoice number

The mother software now exposes a lookup keyed by the **collection voucher** instead of the
Customer ID. An employee types the invoice number and everything else — investor, funding date,
amount, journal, product, tenure — comes back from A2Z and is treated as authoritative.

**Investments → New Investment (A2Z Invoice)**, and "Get by Invoice" is the default lookup method
(Settings → Default Lookup Method can switch it back to the Customer ID route; both always work).

### What the API actually does, verified against the live endpoint
The endpoint is `get-collection.php?secret_key=…&voucher=INSV-001323`, and three things about it
shape the whole implementation:

1. **It does not normalise the voucher.** `1323`, `001323`, `INSV1323` and `INSV-1323` all come
   back empty; only `INSV-001323` matches. So "with or without prefix" is handled entirely on our
   side — digits are extracted, leading zeros dropped, then re-padded to `INSV-` + 6 digits.
2. **A missing voucher returns `success: true` with an empty `data` array**, not `success: false`.
   Code checking only `success` would treat a wrong invoice as a successful fetch of nothing.
3. **Every number arrives as a string** (`"amount":"12083.333333333"`, `"investment_tenure":"0"`)
   and `cheque_no`/`cheque_date`/`bank` arrive as JSON `null` on cash collections.

### The mapping
| From A2Z | Becomes |
|---|---|
| `collection_date` | Funding Date (and Investment Date) |
| `amount` | Investment Amount |
| `investment_tenure` | Tenure, not editable |
| `collection_method` | Receipt Journal — Cash → a cash journal, Cheque/Check → a bank journal |
| `bank` | which bank journal, matched by name |
| `collection_type` | the investment product, matched by name |
| `customer_id` + `name` | the investor contact |
| `status = Confirmed` | the investment is confirmed automatically |

### Blocked: a collection that is not an investment
`collection_type` must contain "investment" (so `Investment Collection (GBC)` works too). Anything
else — and **every voucher in the live INSV- series today is `Installment Payment` / `Plot Sales`**
— is refused with a warning naming its real type. The block runs *before* anything is written, so
a wrong voucher leaves no half-created contact behind. Overriding the match by hand with a
non-investment product is refused the same way.

### Prompting instead of guessing
If the product or the bank journal cannot be resolved to exactly one match, the wizard asks rather
than picking something plausible. An Administrator or Sales Manager gets a "Create" button; a
normal user gets a message naming exactly what is missing and who to ask — never a dead end.

### Locked fields are locked on the server, not just in the form
`readonly=` in a view is a hint an RPC write ignores. Amount, funding date, tenure, product,
journal, investor, customer ID and voucher are refused in `write()` on an invoice-sourced record,
naming the voucher and telling the user to fix the collection in the A2Z panel. Only a *real*
change raises, so internal re-writes still work — and funding registration now uses the A2Z
collection date rather than overwriting it with today.

### Two things the API does not provide
- **Referred By.** It drives the whole commission cascade and confirmation refuses without it, so
  the wizard asks, pre-filled with the logged-in salesperson's own employee record.
- A voucher already used by an investment sends the employee to that record instead of quietly
  creating a second one.

An existing contact is always reused: matched on the A2Z Customer ID, or by exact name for a
contact created before the ID existed (which then adopts the ID rather than being duplicated).

Verified by `tests/shell/test_invoice_lookup.py` — 34 scenarios, API mocked because the live
INSV- series contains no Investment Collection voucher to fetch.

## 19.0.2.1.76 (2026-08-23) — large PDF print jobs now render batch by batch

The `-11` wkhtmltopdf failure came back on a big selection, even with the memory ceiling already
raised to 2.5 GB and the patched wkhtmltopdf installed. Raising the ceiling only moves the wall:
one wkhtmltopdf process still grows with the number of records, and each investment sheet carries
a 20-row royalty schedule plus its commission tables.

`ir.actions.report._render_qweb_pdf()` now splits a job larger than the batch size into several
renders and merges the results, so **peak memory is set by the batch size, not by how many
records were selected**. Default 20 per batch, tunable with
`installment_management.pdf_batch_size` (0 disables it). Each batch is logged.

### Not every report may be batched
A report that combines all selected records into ONE document — a grouped list with subtotals and
a grand total — would come back as several separate tables, each with its own totals, if its
records were split. Those carry `batch_render_allowed = False` and are always rendered whole:
Investment Plans (List), Commission Records (Grouped) and Customer Analytics. The per-record
sheets (investment client/internal, in-charge, Special Bonus, amount split) are batched.

Verified rather than assumed: 12 plans rendered in batches of 3 produce a single valid PDF with
**exactly the same page count** as the unbatched render, and the grouped list still shows exactly
one GRAND TOTAL when batching is forced to 3.

### Tests
`tests/shell/test_pdf_batching.py` — 6 scenarios: the setting and its default, a batched render
staying valid, page-count parity with the unbatched render, the aggregate reports flagged
non-batchable, a grouped list surviving a forced small batch size with one grand total, and small
jobs bypassing batching entirely.

## 19.0.2.1.75 (2026-08-22) — the fetched customer details were invisible, and the contact showed the wrong Customer ID

Reported: opening a legacy investor showed **"Customer ID: A2Z202608046"** — Odoo's own reference,
not the A2Z one — and none of the extra information the API returns appeared anywhere.

### Fixed — the customer-info tab was hidden on exactly the contacts that needed it
The KYC page carried `invisible="not maryland_customer_id"`. Every legacy investor has no Maryland
ID, so the tab never appeared — and the only place to enter the ID was inside the tab that entering
the ID would have revealed. Now always visible, with a short instruction when the ID is still
blank.

All ten fields the API returns are on it: father's name, mother's name, present and permanent
address, NID, occupation, religion, nationality, district, date of birth.

### Changed — "Customer ID" on a contact is now the A2Z one
On the contact header, in the contact list, and in the contact search bar. It is **editable**, so a
legacy contact can simply be given its ID. Odoo's own `customer_code` is relabelled "Odoo Ref" and
hidden from the normal form.

### Added — "Fetch from A2Z" on the contact
`res.partner.action_fetch_from_maryland()` refreshes that one contact from the mother software:
enter the Customer ID, press the button, and the extra details are filled in. Written onto the
record in hand rather than through the ID-matching upsert, so it can never update a different
contact that happens to share an ID. Not-found returns the "register from the A2Z panel" message,
and pressing it with no ID says to enter one first.

Once a contact has its ID, every investment plan of that investor picks it up automatically
through the stored related field — list, search and PDF included, with no further work.

### Tests
`tests/shell/test_contact_kyc_fields.py` — 10 scenarios: the tab always visible, all ten API
fields present on the form and on the model, the header/list/search using the A2Z ID, a legacy
contact starting empty and being given an ID by hand, the no-ID guard, the payload mapping onto
every field, and a plan inheriting the ID afterwards.

## 19.0.2.1.73 (2026-08-22) — nobody could actually fetch a Customer ID, including Admin

Asked whether a salesman / sales manager / admin could set a Customer ID and fetch it onto the
40 existing plans. Probed all three roles against production rather than assuming — **all three
failed**, for two separate reasons:

### Fixed — "Customer: Edit" granted nothing
This module had **no `res.partner` ACL rows at all**, so `group_feature_customer_edit` — which
the Manager and Admin tiers already imply — was inert. Every role, Investment Admin included,
hit *"You are not allowed to create 'Contact' (res.partner) records"* the moment a fetch tried to
save the customer. Added the missing row (read/write/create, no delete).

### Fixed — a salesman could never complete a fetch
A salesperson is legitimately not a contact manager, yet the whole point of the feature is that
the contact is saved when it is missing. `_maryland_upsert_from_payload()` now runs with
`sudo()`, and the chatter records **who** triggered it.

The elevation is narrow by construction: the user authors none of the data. Every value comes
from the A2Z mother software keyed by the customer ID they typed, and the write target is matched
on that same ID — so a user can only cause Odoo to mirror a customer that already exists
upstream, never invent or edit an arbitrary contact. Verified in the test: a salesman can
complete a fetch but still cannot write to contacts by hand.

### Unchanged, and worth stating
A salesman still cannot SEE a plan that is not his (the v60 own-documents rule), so he can
backfill his own plans but not the legacy 40 unless he owns them. Those need a Sales Manager or
Admin, or the salesperson reassigned.

### Tests
`tests/shell/test_customer_id_backfill_roles.py` — 8 scenarios on an already-confirmed plan with
no ID: the Customer: Edit right now granting real access, Manager and Admin setting the ID on a
confirmed plan (upper-cased), the fetch completing for all three roles, the link actually
applying, the own-documents rule still holding for a salesman, a salesman backfilling his own
plan unaided, and contacts still not hand-editable by him.

## 19.0.2.1.72 (2026-08-22) — A2Z Customer ID mandatory, auto-uppercased, and shown everywhere

Client rule: the user types the A2Z customer ID, the system finds the contact or fetches it from
the mother software, and the plan cannot proceed without it. The ID shown everywhere is the **A2Z**
one — not Odoo's own `customer_code`.

### Already existed (unchanged)
The lookup flow itself: search Contacts by customer ID first, call the A2Z API only if not found,
create/update the contact from the payload without ever duplicating, and set it as Investor.

### Added — mandatory, but not at the cost of existing data
Enforced at **confirm**, not as `required=True` on the field, so plans created before this rule
stay openable and editable — which is precisely what lets a user fetch and adjust their ID. The
form also marks the field required so it is obvious up front.

If the chosen investor already carries the ID on their contact, confirm copies it across instead
of blocking the user for something the data already knows.

**Gated on the integration being configured.** Required automatically wherever the A2Z API is
enabled and has a secret key, and overridable either way with
`installment_management.require_customer_id`. Without this, every database with no mother
software behind it — the demo instance, a second company, the whole test suite — became
unusable, because it demanded an ID that nothing could issue. That was not hypothetical: turning
the rule on unconditionally broke 28 of 42 test suites in one run.

### Added — casing no longer creates duplicate customers
IDs are normalised to upper case on create, on write and in the lookup, so `u0zokp09n1` and
`U0ZOKP09N1` are one customer rather than two contacts.

### Changed — "not found" tells the user what to do
An ID that exists neither in Odoo nor upstream now returns *"Please register the customer from the
A2Z panel first"*, naming the ID, instead of echoing a raw API error nobody can act on.

### Added — searchable and visible by A2Z Customer ID
Stored related fields on `investment.record`, `commission.record` (covers Investor Royalty) and
`investment.royalty.withdrawal`, so the same ID finds a customer on every screen and can be
grouped and sorted, not merely displayed. Added to the investment list, search bar and group-by;
to the Investor Royalty and royalty-withdrawal lists and searches; and to the batch PDF and Excel.
Odoo's own `customer_code` is demoted to an optional "Odoo Ref" column.

### Removed — Start and End columns from the batch PDF
As requested.

### Tests
`tests/shell/test_customer_id_mandatory.py` — 14 scenarios: casing normalised on create and
write, an existing contact reused rather than duplicated, the A2Z-panel message for an unknown
ID, confirm refused without an ID while the record stays editable, the ID mirrored from the
investor when already known, storage/search/group, the PDF showing the A2Z ID and no Start/End,
the royalty screens carrying it, and the setting switching the rule off and back on.
`test_batch_exports.py` extended to 43.

## 19.0.2.1.71 (2026-08-22) — Customer ID on the plan list and batch PDF; Receipt column dropped; bulk printing fixed

### Fixed (server) — "Tried to convert multiple documents in wkhtmltopdf using unpatched QT"
Selecting 28 plans and pressing Print failed outright. The server carried Ubuntu's
`wkhtmltopdf 0.12.6-2build2`, which is built against **unpatched Qt**; Odoo refuses to merge
several documents that carry headers/footers on that build. Replaced with the official patched
package (`0.12.6.1 (with patched qt)`) and restarted both instances. Verified by rendering six
per-record sheets in one job — 80 KB PDF, no error. This also affects every other multi-record
print on the server, not just investments.

### Added — Customer ID
- `investment.record.partner_customer_code`, a STORED related field, so the plan list can be
  searched, sorted and grouped by the investor's Customer ID rather than only displaying it.
- Shown in the investment list, in the search bar, on the batch PDF and in the Excel export.

### Removed — the Receipt column
Dropped from the batch PDF and the Excel export, as requested. The accounting-access note was
reworded to match, since it named a column that no longer exists.

### Added — group by
Product and **Funded / Not Funded** joined the existing Investor, Referred By, Project and Status
group-bys on the investment search view, and "Referrer" was relabelled "Referred By" to match the
wording used everywhere else.

### Tests
`tests/shell/test_batch_exports.py` extended to 42 scenarios: Customer ID present (label AND
value) in both PDF and Excel, Receipt column absent from both, the list view carrying Customer
ID / Product / Start / End, all four group-bys available, and the stored field actually being
searchable.

## 19.0.2.1.70 (2026-08-21) — a plain investment user could not Confirm when the project has Special Bonus rules

Reported from production on INV/2026/00025:

    You are not allowed to create 'Investment Renewal Special Bonus Recipient'
    (investment.renewal.sb.line) records.

Confirming an investment runs the whole cascade, and part of that cascade CREATES the Special
Bonus recipient rows — `investment.sb.line` for the sale year and `investment.renewal.sb.line`
for each renewal year. The base Investment/User tier is READ-ONLY on those models, which is
exactly why the user could *see* Special Bonus on screen but could not confirm.

v58 attached the cascade's create rights to `group_feature_investment_confirm` for
`investment.royalty.line`, `investment.renewal.line` and `commission.record`. The three SB models
were missed because that fix was derived from an empirical probe whose fixture project had **no
SB rules configured**, so the Special Bonus branch never executed and never demanded access.
Re-run against Maryland's real configuration, the probe found them immediately.

Granted on `group_feature_investment_confirm` (create, no delete): `investment.sb.line`,
`investment.renewal.sb.line`, `investment.sb.candidate`. Also added
`investment.renewal.sb.line` to `group_feature_sb_write`, which had `investment.sb.line` but not
its renewal counterpart, and gave the installment side the same treatment via
`group_feature_installment_create` — an installment user confirming a plan on an SB-configured
project would have hit the identical wall.

The rights still follow the Confirm right: a user without it is refused as before and still
cannot create SB rows.

The affected record was left in Draft with zero royalty lines, commissions and SB rows — the
failed confirm rolled back cleanly, so nothing needed repairing.

### Tests
`tests/shell/test_plain_user_confirm_with_sb.py` — 7 scenarios on a fixture that deliberately
puts two Deputy Directors on one chain so a duplicate upline is skipped and Special Bonus really
fires: a plain user (no Manager tier, no Settings) can read SB rows, confirm, have the SB rows
actually created, post funding, and get the full cascade; a user without the Confirm right is
still blocked.

## 19.0.2.1.69 (2026-08-20) — Customer ID, Agent-ID employee search, IDs on the paperwork

### Added — automatic Customer ID on every new contact
`res.partner.customer_code`, issued on create from a dedicated sequence:
**A2Z + YYYYMM + running number** (e.g. `A2Z202610201`). Unique at database level, never
overwritten if an import supplies one, and readonly in the UI.

Deliberately NOT issued for invoice/delivery/private addresses under a company — an address is
not a customer in its own right, and numbering those would make the sequence meaningless. The
company itself does get one.

The sequence is `noupdate`, so a module upgrade can never reset the counter and re-issue a code
that is already printed on a customer's paperwork.

### Added — searchable everywhere a customer or investor is picked
The Customer ID was added to `res.partner.name_search` and `_rec_names_search`, so typing it (or
part of it) finds the contact in ANY partner picker — investment plans, installment plans,
royalty and royalty withdrawals included, since all of them pick from `res.partner`. Merged into
the existing results rather than replacing them, so name / phone / email / referring-agent
matches all still work.

Also shown on the contact form, as a list column, and as its own search-bar field.

### Fixed — employee could not be found by Agent ID on the commission withdrawal
`legacy_agent_code` carries `groups="hr.group_hr_user"`, and the employee `name_search` only
searched it for HR users — so a Sales/Investment Manager typing an agent code got nothing, which
is exactly the case that matters on a withdrawal. The lookup now runs for everyone: IDs are
resolved with `sudo()` and then re-searched through the caller's own rights, so the restricted
Agent Code VALUE is still never exposed (verified in the test: the user finds the employee but
still cannot read the field). Same pattern `res_partner.name_search` already used.

### Added — Customer ID on the printed paperwork
Installment plan PDF, investment client sheet and investment internal sheet.

### Migration (19.0.2.1.69)
Backfills every existing `type='contact'` partner that has no code, skipping employees' work
contacts (staff records, not customers — they already carry a legacy Agent Code). Issued through
the same sequence so numbering continues, and written in SQL to avoid firing trackings and
computes across the whole contact database for what is pure reference data.

### Tests
`tests/shell/test_customer_code_and_agent_search.py` — 17 scenarios: format and period correct,
sequential with no duplicates, addresses skipped, imported codes preserved, duplicates refused by
the database, full and partial ID search, name search unaffected, a non-HR Sales Manager finding
an employee by Agent ID while still being unable to read the code, the withdrawal picker's own
domain honoured, and all three PDFs rendered for real and asserted to contain the ID.

## 19.0.2.1.68 (2026-08-20) — dark mode readability; Investment Managers always see every plan

### Fixed — dark mode text, treated per surface rather than globally
Two surfaces, opposite treatments, because the fix is "text must contrast with the box it sits in":

* **Form fields** keep a WHITE background with **BLACK** text (`#0d1117`), per the owner's call
  ("font should be black in dark mode"). The original bug was never the white box — it was that
  the text inside stayed light, so the value was invisible. Placeholders darkened to `#6b7280`
  so they read as hints without disappearing.
* **Kanban cards** (investments / plans / projects) keep a DARK surface, so their text goes
  LIGHT. The light stylesheet hardcodes `#0d1117` for the name and amount and `#6b7280` for the
  sub-lines — near-black on a near-black card. Titles now `#e4e4e4`, sub-lines `#b1b3bc`, and the
  status pill switched from pale lavender to a translucent violet that survives on dark.

Every dark selector deliberately mirrors its light counterpart's specificity (including
`:not([type="checkbox"])`), because the underlying defect all along was a more-specific
`!important` light rule beating a less-specific `!important` dark one regardless of load order.

Verified by compiling the real bundles: dark → field `#ffffff`/`#0d1117`, kanban name `#e4e4e4`
on `#262a36`; light → unchanged.

### Changed — Investment/Installment Managers now IMPLY "See All Records"
Owner: "if user is investment manager, he can see all investment plan too, including him and
others." Previously the v60 migration granted it to existing managers, but a NEWLY created
manager started out restricted until somebody remembered to tick the box. Seeing every plan is a
property of the role, so the Manager and Administrator tiers imply it. It shows
ticked-and-disabled on those users, which is correct — the way to remove it is to demote them.
It remains freely tickable per user for plain Users.

## 19.0.2.1.67 (2026-08-20) — dark mode: form fields rendered as white blocks

Every input, select and textarea on a form page stayed white on the dark background, making the
text unreadable.

Not a missing stylesheet — `dashboard_dark.scss` was loading and already targeted these fields.
It was **CSS specificity**. Both rules carried `!important`, so the more specific selector won:

    light  .o_form_view.o_form_dbsl_modern .o_field_widget input:not([type="checkbox"])   4 classes
    dark   .o_form_view.o_form_dbsl_modern .o_field_widget input                          3 classes

The dark rule lost on specificity no matter how late it loaded.

Fixed on both sides so it cannot regress: the light rule now reads its colour from a
`--dbsl-field-bg` variable instead of a hardcoded `#ffffff`, and the dark rule's selector mirrors
the light one exactly, `:not([type="checkbox"])` included. Also darkened the placeholder colour
and readonly (non-input) field text, which had the same problem less visibly.

Verified by compiling the real bundles rather than by eye: in `web.assets_web_dark` the winning
rule resolves to `#2e3242` and `--dbsl-field-bg` to `#2e3242`; in `web.assets_web` both stay
`#ffffff`.

## 19.0.2.1.66 (2026-08-20) — regeneration lost the sale-year Special Bonus

Follow-on from v65. With the old SB rows now correctly cleared before rebuilding, the
regeneration path had no `_cascade_sb_commission()` call — so the renewal SB rows came back
(via `distribute_renewal`) but the SALE-year SB row did not. On INV/2026/00020 that was a silent
2,500 loss for each of three employees.

`action_regenerate_commission_structure()` now re-runs the SB cascade, and its chatter summary
counts `special_bonus` too, so the before/after totals it reports are the real ones.

## 19.0.2.1.65 (2026-08-20) — regeneration silently DOUBLED Special Bonus

`action_regenerate_commission_structure()` deleted only the designation streams
(`invest_sale` / `invest_renewal` / `referral`) and then re-ran the full cascade — which
recreates Special Bonus as well. The old SB rows were never removed, so one regeneration paid
Special Bonus twice.

Caught on a DRY RUN against INV/2026/00020 before any change was committed: 63 SB rows worth
82,500 would have become 123 rows worth 157,500, with three employees each gaining 25,000 they
had not earned. `special_bonus` is now cleared with the rest, under the same paid/withdrawn
guard, and regeneration is covered by an idempotence test (regenerate twice → identical row
counts and per-stream totals).

## 19.0.2.1.64 (2026-08-20) — regeneration was impossible on upfront-commission investments

`action_regenerate_commission_structure()` explicitly permits APPROVED commission rows (it
refuses only paid / withdrawn / adjusted ones), but `commission.record.unlink()` refuses
`approved` as well — so the two policies disagreed and regeneration could never run on an
investment whose year-1 commissions were auto-approved by "Pay First Commission at Funding".
That is exactly the state INV/2026/00020 was in.

Regeneration now resets those approved-but-unpaid rows to Pending first, posting a chatter note
naming them, so the un-approval is never silent. The paid / withdrawn / adjusted refusal is
untouched.

## 19.0.2.1.63 (2026-08-20) — Direct-sale stacking is RANK-based; Commissions button opened the wrong list

Reported on INV/2026/00020: Jahidul Islam Ratan, a Deputy Director, sold directly and was paid
DD 1.5% + AD 1.5% = 3.0%, while the Marketing Manager rate — 5%, the largest on the ladder —
went unclaimed and stayed with the company. Owner: "his rank DD, so he will get DD + AD + MM
percentage."

### Changed — stacking qualifies by RANK, not by who you employ
The old rule folded a lower designation onto a direct seller only if he had a real subordinate
holding that job. Jahidul's only subordinate was an Assistant Director, so AD folded on and MM
did not — a ৳25,000 difference on a ৳500,000 sale decided purely by an accident of org structure.
The rule is now: **every commission-bearing designation ranked below the seller's own
`hierarchy_level` folds onto him**, because nobody below him worked on that sale either way.
A DD direct sale now pays DD + AD + MM = 8.0%.

Unchanged and still enforced: a designation already claimed in the referral chain is never
stacked (no double payment), a designation with no configured rule is skipped, a Job Position
with Commission switched off is skipped, ranks ABOVE the seller never fold onto him, and the
whole structure still fits inside the ladder's distinct-rate total.

### Added — project option "Direct Sale: Pay All Lower Ranks", default ON
Per project, frozen at confirmation like every other rate. Switching it off restores the old
downline-based behaviour. Turning it off later never moves an investment already sold.

### Fixed — the investment's "Commissions" button opened the Investor Royalty list
`action_view_commissions()` named no views, so Odoo picked the lowest-priority list for
`commission.record` — which is the Investor Royalty one. The button therefore showed
"Royalty Amount" and "Referred By" with **no Designation, Commission Type, Rate or Deduction**
column. It now names its views explicitly, and the Investor Royalty view is given
`priority=99` so it can never win a default pick again.

### Changed — commission list columns
Commission Type (`stream_type`) and Deduction % are now shown by default, and
`deduction_amount` is labelled "Deducted Commission", so the table carries the full row the
owner asked for: commission type, designation, rate, amount, deducted commission, net payable.

### Note on the existing stacking test
`test_direct_sale_designation_stacking.py` created its job positions with **no**
`hierarchy_level`. With every level at 0 the rank-inversion check (which needs both levels)
silently never fired, so one of its regressions asserted an outcome that cannot occur with a
real ladder. The fixture now uses real levels, and that regression asserts what production
actually does: a lower-ranked "manager" is a rank inversion — the designation folds onto the
person who sold it and the manager becomes Special Bonus eligible.

### Tests
New `tests/shell/test_rank_based_direct_stacking.py` — 11 scenarios reproducing the exact
production shape (DD whose only subordinate is an AD): default ON, DD+AD+MM = 8%, the ৳25,000
reaching the seller, no rank above him leaking in, no designation paid twice, the structure never
exceeding the ladder total, the toggle genuinely switching behaviour, frozen-after-confirm, a
bottom-rank seller getting nothing extra, and a commission-disabled Job Position being skipped.
Full suite: 36 green, 3 pre-existing failures unchanged.

## 19.0.2.1.62 (2026-08-20) — readable email log rows

The email log stored the raw subject template ("Your investment {{ object.name }} is now active")
instead of the rendered one. The log exists to answer "what did we actually send them?", and a
page of unrendered placeholders does not answer it. Now rendered per record, with the raw subject
kept as the fallback if rendering fails.

## 19.0.2.1.61 (2026-08-20) — Lifecycle notifications (SMS + Email) and two dashboard cards

Owner: "when post funded, it will go sms or email template to customer and commission employee,
different template, by email/sms, I can edit template. Also in withdraw, also for mature. SMS
features, logs." Plus: add the downloads to the dashboard as icons, and "unnecessary not needed
in dashboard".

### Added — notifications on Post Funding, Maturity and Withdrawal Paid
Six templates, because each event has two audiences and what the customer needs to read is not
what the salesperson needs to read:

| Event | Customer / Investor | Commission employee |
|---|---|---|
| Post Funding | confirmation with amount, tenure, royalty %, maturity date | "funded, your commission was generated" |
| Maturity | "matured, contact us to settle" | "this plan matured" |
| Withdrawal Paid | royalty withdrawal paid (investor) | commission withdrawal paid |

Each exists as **both** an SMS template (`installment.sms.template`) and an email template
(`mail.template`), all shipped `noupdate="1"` so the owner's edits survive module upgrades —
without that, "I can edit template" would be false after the next deploy.

### Added — six Settings toggles, all OFF
`Settings > Investment Notifications`: SMS and Email independently, per event. **Everything
defaults to OFF**, so deploying this sends nothing to a real customer until the wording has been
reviewed. Confirmed as a deliberate choice, not an oversight.

### Design: a notification can never break the business action
Funding, maturity and payment are real financial operations. Every send runs inside its own
savepoint, catches its own exception into the log, and `notify()` has an outer catch as well —
this was not theoretical: the first test run hit `res.partner` having no `mobile` field in this
Odoo build, and funding still completed cleanly with the failure logged. A missing phone number
or a template typo is recorded as a failed log row; the money still posts.

Template rendering uses a forgiving mapping, so a `{variable}` the owner types that the event does
not supply renders blank instead of raising.

### Changed — one log for both channels
`installment.sms.log` gained `channel` (sms/email), `investment_record_id`,
`commission_withdrawal_id`, `employee_id`, `email_to` and `subject`, plus the six new event types.
A second parallel email log was rejected: the question being answered is "was this person told?",
and that deserves one place to look. `phone_number` is no longer `required` (an email row has
none), replaced by a constraint that an SMS row must carry a phone and an email row an address.

### Added — Notification Emails menu
`Configuration > Notification Emails` lists exactly these templates, so the email wording is
edited next to the SMS wording rather than hunted for in Settings > Technical.

### Added — two dashboard cards
Download Commission Records and Download Investment Plans, each shown only to a user who holds
the matching download right (probed the same way the accounting row already is, so the card never
flashes up for someone who would only get an AccessError). Deliberately nothing else was added —
the dashboard already carries five sections and the owner asked to keep it uncluttered.

### Tests
`tests/shell/test_lifecycle_notifications.py` — 16 scenarios: toggles off by default, all 12
templates present and `noupdate`, nothing sent while off, funding notifying both audiences with
genuinely different rendered text, both channels writing to one log, real `mail.mail` records
queued, maturity, a phone-less customer NOT blocking funding, withdrawal-paid linking back to
employee and withdrawal, and a template typo rendering blank rather than crashing.

## 19.0.2.1.60 (2026-08-20) — "Own documents only" for investment plans

Owner: "a checkbox that a user can see others' investment plans, by default it is off, so he
will not see others' investment plan records — like the Sales own-documents option."

### Added — `user_id` (Salesperson) on `investment.record`
Defaults to the creating user, tracked. This is the "owner" the restriction keys off, and it
can be reassigned to hand a plan over.

### Added — `group_feature_investment_see_all` ("Investment Plans: See All Records")
The mirror image of every other group in this module: the default is NOT granted, and not
granting it is what applies the restriction. Ticked = the user sees every plan in the company;
unticked = only the plans where they are the Salesperson **or** which they created.

Enforced by `ir.rule`, not by a view filter — a restricted user gets an AccessError opening
another person's plan by direct URL/ID, not merely a shorter list. Odoo OR's the rules of every
group a user holds, so ticking the box adds the unrestricted rule and immediately opens
everything up; unticking puts the restriction straight back.

### Covered the back door: royalty lines, renewal lines and amount splits
Rules were added on all three child models as well. Restricting only `investment.record` would
have let a restricted user read another salesperson's amounts by opening a royalty line or an
amount split directly.

### Migration (19.0.2.1.60)
- Backfills `user_id` from `create_uid` on existing plans, so nothing becomes invisible to
  everyone the moment the rules apply.
- Grants the new right to Manager/Admin tier holders only — they see everything today and that
  must not change underneath them. Plain Users are deliberately NOT granted it: for them the
  restriction is the new default, which is what was asked for. One-shot flag, as with v58.

**Behaviour change worth stating plainly:** an existing plain investment User who could see every
plan yesterday will now see only their own. That is the requested new default, not a regression.

### Note — the security file load order
The rules live in `security/installment_feature_groups.xml`, not `installment_security.xml`,
because the latter loads FIRST and cannot reference a group defined in the former.

### Tests
`tests/shell/test_own_documents_only.py` — 17 scenarios: checkbox rendering, off by default,
Salesperson auto-set, symmetric restriction, direct-ID read refused (with a cache invalidation,
since Odoo shares the field cache across environments in one transaction and would otherwise
answer from cache without querying), ticking/unticking taking effect live, all three child models
closed and re-opened with the same checkbox, and a restricted user still working normally on
their own plans. Three existing suites had their fixtures updated to grant the right, since they
act on admin-created plans while testing other features.

## 19.0.2.1.59 (2026-08-20) — PDF size guard on the batch downloads

Found by rendering the new reports against the real production database rather than the test
fixture: all 2,198 commission records built a **152 MB** PDF — not a file anyone can open, and
exactly the wkhtmltopdf memory load that crashed this server in v56. The same 2,198 rows came
out of Excel at 250 KB.

`commission.records.export.wizard` now caps PDF at 1,000 records and
`investment.records.export.wizard` at 500 plans, both raising a plain message that points at
Excel and at the filters. Deliberately a refusal, not a silent truncation — a report that
quietly drops rows is worse than one that says it cannot do this. Excel is not capped.

## 19.0.2.1.58 (2026-08-20) — Confirm/Post-Funding rights, admin-only withdrawal deductions, two withdrawal PDFs, batch PDF + Excel downloads

### Added — Confirm and Post Funding as DEFAULT-GRANTED, admin-REMOVABLE rights
Owner: "investment plan can be confirmed by investment user, by default permission is given,
then admin can remove it — also post funding."
- `group_feature_investment_confirm`, `group_feature_investment_post_funding`.
- Deliberately **not** in any tier's `implied_ids`: an implied group renders ticked-AND-DISABLED
  in Odoo 19, so implying them would make removal impossible — the exact opposite of the ask.
  Instead `migrations/19.0.2.1.58` grants them once to every existing tier holder AND to
  `base.default_user_group` (Odoo's "new users start with this" template). On by default,
  untickable by an admin per user.
- Guarded by one config-parameter flag **per right**, so a later upgrade never silently
  re-grants a right an admin deliberately revoked, and a right added later still rolls out.
- Enforced in `action_confirm()` / `action_register_funding()` via `_check_workflow_right()`,
  which names the exact checkbox to re-tick. Skipped under sudo (crons, the Maryland sync,
  migrations) and for `base.group_system` (a technical admin can grant it to themselves in two
  clicks, so blocking them would be theatre). Buttons are also hidden in the form.
- **Found and fixed while testing**: an investment USER could not actually confirm even with the
  right, because the confirmation cascade CREATES `investment.royalty.line`,
  `investment.renewal.line` and `commission.record`, and the v56 read-only base tier grants no
  create on those. Those three ACL rows now hang off `group_feature_investment_confirm` itself,
  so revoking the right revokes the underlying access too.

### Added — withdrawal company/agency deduction figures are Admin / Sales Manager only
Gross `total_commission_earned` and `total_commission_deducted` now carry
`groups="group_installment_manager,group_investment_manager"` on the withdrawal form. A normal
employee sees only the NET numbers — what they actually receive — with wording to match.

### Added — TWO withdrawal PDFs (employee copy + internal copy)
One shared `report_commission_withdrawal_core` template driven by a `show_deductions` flag, so
the layout can never drift between the two:
- **Withdrawal Slip (Employee)** — keeps the pre-existing `report_name`, so anyone hitting the
  old `/report/pdf/...report_commission_withdrawal/<id>` URL now gets the version WITHOUT the
  internal figures. Ungated: it contains nothing an employee should not see about their own payout.
- **Withdrawal Slip (Internal — with Deductions)** — full gross → retention → net breakdown,
  stamped "INTERNAL COPY". Manager/Admin only via `group_ids` AND a server-side `AccessError` in
  `report/commission_withdrawal_report.py`, because `group_ids` alone does not stop a direct
  `/report/pdf/...` request.

### Added — Commission Records: nested grouping, batch PDF and Excel
Owner: "commission record download grouped by project then product then status then commission
type then designation then employee, related invoice number, total amount, commission type
subtotal" + "there will be excel download also, pdf handle should be batch handle."
- `report/commission_records_list_report.py` rewritten for an arbitrary NESTED hierarchy with a
  subtotal and a share-of-total at EVERY level; the QWeb band template recurses into itself, so
  adding a seventh level needs no template change. The old single-level `{group_by: ...}` call
  still works identically.
- New Invoice No. column (the commission's own invoice, or the withdrawal bill it was paid through).
- **Download Commission Records** wizard (Commission menu): date range, source, projects,
  products, employees, designations, status, stream types, six grouping checkboxes, PDF or Excel.
  Excel ships two sheets — *Grouped* (mirrors the PDF, for reading) and *All Records*
  (flat + autofilter, for pivoting).

### Added — Investment Plans: batch list PDF and Excel
Owner: "in list view or investment plan sub menu or wizard I can download all investment plan
records with details and information."
- `report_investment_records_list` prints one ROW per plan rather than one page — a few hundred
  plans become a handful of pages instead of the workload that made wkhtmltopdf run out of
  memory in v56.
- **Download Investment Plans** wizard, reachable from the Investments menu (filters select the
  records, so "all plans" needs no ticking) and from the list view's Action menu (exports exactly
  the ticked rows). Excel ships two sheets — *Investment Plans* and *Royalty Schedules* (every
  scheduled and paid royalty line).
- "Include journal & bank/MFS details" can be unticked for a copy that carries no account numbers
  — verified for the Excel as well as the PDF, not just the PDF.

### Added — per-user download rights
`group_feature_export_commission_records`, `group_feature_export_investment_records`, granted by
default through the same v58 migration and removable per user. Both are checked **in addition to**
the Sales/Investment Manager tier the reports already require, so ticking the box for a plain
salesman still grants nothing: an admin can hand the full list to one trusted manager, or take it
away from one manager without demoting them.

### Note — no sudo() for accounting data
Journal names and invoice numbers are accounting records, so seeing them stays an accounting
permission. A Sales Manager without Accounting access still gets the whole export; the Journal /
Receipt / Invoice No. columns simply come back blank with a note saying why. Grant that user
Accounting > Billing and the columns fill in on the next download, no code change. (The single
`sudo()` in the export is on `hr.employee.job_id`, purely because Odoo 19 resolves it through
`version_id` and it needs HR Officer — the same quirk `mlm_commission_engine._get_upline()`
already works around.)

### Tests
`tests/shell/test_workflow_rights_and_withdrawal_pdf.py` (22) and
`tests/shell/test_batch_exports.py` (35), both green, plus a real rewound 57→58 migration
rehearsal. Full suite re-run: no new failures. `test_investment_only_user.py` updated — its
hand-built user now grants the two default-granted rights explicitly, which a UI-created user
inherits from `base.default_user_group`.

## 19.0.2.1.57 (2026-08-20) — Commission-rule rights, feature groups as CHECKBOXES, first-year royalty rate

### Fixed — feature rights rendered as ONE dropdown instead of checkboxes
The v56 feature groups all shared a `privilege_id`, and Odoo 19 renders every group under a
privilege as a single mutually exclusive selector — so an admin could pick only ONE right.
Privilege removed from all 18 feature groups: they now render as independent **checkboxes**
in the user form's Extra Rights section, which is what they are. The User/Manager/Administrator
tier groups deliberately KEEP their privilege — those genuinely are mutually exclusive.

### Added — commission rules: Read / Edit / Delete / None
`group_feature_commission_rules_read`, `..._edit` (implies read), `..._delete` (implies edit),
covering `designation.commission.rule`, `designation.commission.line` and
`designation.sb.rule`. "None" is the default (grant nothing) — no lowering or migration was
needed here because the base tiers already granted nothing on these models. Admin tiers imply
Delete, so existing behaviour is unchanged.

### Added — different royalty rate for the FIRST YEAR (investor side)
Owner: "for first year he can give specific rate of percentage, so first year his investor
gets that rate, then next year rate will be according to the given royalty rate."
- Settings toggle `installment_management.enable_first_year_royalty` (global, default OFF).
- `project.project.first_year_royalty_percent` — the year-1 rate (admin-only field).
- Frozen onto each investment at confirm: `first_year_royalty_percentage` +
  `first_year_royalty_enabled`, so neither a Settings change nor a project edit can alter an
  investment already sold.
- `_get_royalty_percentage_for_year()` is the single source of truth; the royalty schedule
  writes the per-year rate onto each line and computes each amount from it.
- **Rounding:** with two rates in play a single global total would dump every rounding
  difference onto the last line and blur the rates together, so each RATE GROUP gets its own
  exact total and its own last-line remainder. When the override is off the original
  single-total path runs unchanged, so behaviour is byte-identical.

### Verified
`tests/shell/test_first_year_royalty.py` — 10 checks on ৳10,00,000 / 5 years / 12% normal /
20% first year: OFF gives 5×120,000 unchanged; ON gives year 1 = **200,000 @ 20%** and years
2-5 = **120,000 @ 12%**; no bleed between groups; total exact (680,000); editing the project
AND switching Settings off leaves the confirmed schedule byte-identical; a NEW investment
picks up the new rate; a 0 first-year rate falls back safely; the override survives the
schedule REGENERATION that funding performs; and paying year 1 really pays 200,000.
Regression: master audit 12/12, royalty approval 26/26, upfront commission 13/13, special
bonus 27/27, feature permissions 19/19, investment-only user 10/10, funding details 14/14,
PDF reports 17/17.

## 19.0.2.1.56 (2026-08-20) — Per-feature permissions, module separation, and the cross-axis AccessError fix

### Fixed — reported production bug: investment-only user could not confirm
"You are not allowed to access 'Installment Payment Type'" when clicking Confirm after the
user was moved out of installment groups into investment groups. The investment code path
genuinely reads installment-NAMED shared config models. Read-only rows added for
`group_investment_user` on: `installment.payment.type`, `installment.payment.type.share`,
`installment.project.type`, `installment.company.earning`,
`installment.payment.min.max.rule`. Everything else installment-named stays hidden — that
separation is intended. Found by auditing all 29 models readable by installment groups but
by no investment group, then grepping which the investment path actually touches.

### Fixed — two more blockers on the same path (regressions I introduced earlier)
- `investment.record._default_receipt_journal` / `commission.withdrawal._default_payment_journal`
  (the v53 Cash default) searched `account.journal` as the user, so anyone without accounting
  rights could not even CREATE a record. Now `.sudo()` — a default must never require rights
  on another model.
- `mlm.commission.engine._get_upline()` now sudoes the employee walk: Odoo 19 resolves
  `hr.employee.job_id` through `version_id`, unreadable without HR rights, which broke the
  whole commission cascade for a non-HR salesman.

### Changed — funding tells you what to do instead of leaking an AccessError
Posting funding writes to the general ledger, so it legitimately needs accounting rights —
that is not sudoed away. But `_check_accounting_rights_for_funding()` now raises a clear
UserError naming what to ask for ("Accounting > Billing or higher, or have an accountant
press Post Funding — the investment is already confirmed and nothing is lost") instead of a
raw "not allowed to access Journal" from deep inside the posting code.

### Added — 17 per-feature permission groups (`security/installment_feature_groups.xml`)
Investment/Installment Plan **Edit** and **Create** (Create implies Edit), Reschedule,
Customer Edit, Invoice Create/Edit, Withdrawal Access, **Withdrawal Approve Without Manager**,
Royalty Withdraw Write, Manual Royalty Approval, In-charge Add/Edit, Special Bonus Add/Edit,
Extra Commission Add/Edit, Employee Commission Tab View and Edit, Archive/Delete.

Real `res.groups`, not Settings checkboxes: Odoo enforces groups at the database layer, so a
restriction cannot be bypassed via URL, XML-RPC, import or export.

**Because Odoo ACLs are additive** (a group can only grant, never revoke), the base User
tiers had to be lowered to read-only on `investment.record`, `installment.plan`, and the
in-charge / SB line models, with write/create moved into the feature groups. Existing
Manager/Admin tiers now `imply` the capability groups, so their access is unchanged; the
dangerous two (approve-without-manager, archive/delete) are Admin-only and deliberately NOT
given to Managers. `migrations/19.0.2.1.56/` grants the new groups to everyone who already
had the old broader access, so no existing staff member silently loses a right on upgrade.

Export deliberately reuses Odoo's own `base.group_allow_export` rather than inventing a
competing flag.

### Verified
`tests/shell/test_feature_permissions.py` (14 checks: all groups exist; read-only user is
blocked from write AND create at the DB layer; Edit grants edit but NOT create; Create
implies Edit; Manager keeps every right; approve-without-manager and delete are Admin-only;
both axes independent with no leakage; export via base group; in-charge / SB / extra-commission
line writing each gated).
`tests/shell/test_investment_only_user.py` (10 checks: investment-only user reads the shared
config, creates, CONFIRMS — the reported bug — gets a clear message on funding without
accounting rights, funds successfully once given Billing, full cascade runs; installment-only
models stay denied 4/4; and an installment-only user still cannot read investment plans).
Regression: master audit 12/12, upfront commission 13/13, withdrawal payment 11/11, funding
details 14/14, special bonus 27/27, royalty approval 26/26, PDF reports 17/17, commission
menus 12/12.

## 19.0.2.1.55 (2026-08-20) — PDF buttons + client/internal investment sheets, payout vouchers, grouped commission list

### Added — visible PDF buttons (were buried in the cog menu)
Investment form: **Print (Client)** and **Print (Internal)**. Commission Withdrawal form:
**Print PDF**. Royalty Withdrawal form: **Print PDF**.

### Added — two investment sheets, deliberately different
- **Client** (existing `report_investment_record`, unchanged): investor-facing. Verified by
  test to contain NO bank details, NO amount split, NO commission data.
- **Internal** (`report_investment_record_internal`, new): tenure, royalty tenure/interval,
  **schedules paid-of-total**, renewal years, funding date, receipt **journal** (flagged when
  MFS), funding entry, bank **account/branch/holder + transfer method** or **MFS TrxID/sender**,
  receipt invoice + its payment status, amount split, and the full commission summary with
  rate/gross/net/status. Carries an explicit "internal use only" banner.

### Added — payout vouchers
- Commission Withdrawal PDF now shows **Paid From (journal)**, **invoice number**, **invoice
  payment status**, and the bank (method/account/branch/holder) or MFS (TrxID/receiver) block.
- New **Royalty Payout Voucher** (`investment.royalty.withdrawal`): investor, amount, journal,
  payment entry, status, remaining balance, signature lines.

### Added — Commission Records grouped PDF (Sales Manager / Admin only)
`report_commission_records_list` + `commission_records_list_report.py`. Groups by **Status**
by default, and also supports commission type / payment stream / designation / employee.
Per group: every row (reference, date, employee, designation, type, source, rate %, base,
gross, deducted, net, status), a **subtotal**, and that group's **share % of the total**;
then a grand total. Investor royalty rows are filtered out even if passed in.

### Security — group_ids alone was not enough
`ir.actions.report.group_ids` only hides an entry from the **Print menu**; it does not stop a
direct `/report/pdf/<name>/<id>` request, and a salesman can read `investment.record`. Both
restricted PDFs therefore also raise `AccessError` server-side in `_get_report_values()`
(`investment_internal_report.py`, `commission_records_list_report.py`). Tested both ways.

### Fixed — manifest load order
Report action files referenced by view buttons now load BEFORE those views, otherwise the
`%(action)d` reference in the header button fails at install.

### Verified
New `tests/shell/test_pdf_reports.py` — 17 checks: all four PDFs render as real `%PDF` bytes,
internal sheet contains the requested fields, client sheet leaks none of them, withdrawal PDF
shows journal/invoice/status, royalty voucher renders, grouped list subtotals sum exactly to
the grand total, shares sum to 100%, all five group-by modes balance, investor royalty
excluded, Print-menu gating per role, direct render blocked server-side for a salesman, and a
Manager still renders everything.
Regression: master audit 12/12, upfront commission 13/13, withdrawal payment 11/11, commission
menus 12/12, funding details 14/14, special bonus 27/27.

## 19.0.2.1.54 (2026-08-19) — Commission menus span both sides; Investor Royalty gets its own page

### Fixed — "some page menu show just commsions of installment only, but should be both"
The central **Commission** menu's In-charge Commissions and Special Bonus items pointed at
installment-only actions, so investment-side rows were invisible there. Their domains are
now just `[('stream_type','=',...)]` — both sources. The Investments-menu versions keep
their `investment_record_id != False` scope on purpose (contextually correct there).
Real data check: in-charge went from showing 1 row to showing all 3.

### Changed — Investor Royalty is no longer on Commission Records
`action_commission_record` is now scoped to `[('employee_id','!=',False)]`: Commission
Records lists what EMPLOYEES earn. The investor's own royalty accrual is also stored as a
`commission.record` but carries no employee, and now has its own page.

Filtering on **employee_id, not stream_type**, is deliberate and load-bearing: employees
genuinely earn royalty-stream commissions (18 such rows in the test database), and those
must stay on Commission Records. Only the no-employee investor rows move.

### Added — Investor Royalty page
`action_investor_royalty` + `view_investor_royalty_list` + `view_investor_royalty_search`,
scoped to `[('employee_id','=',False)]`, reachable from **Commission > Investor Royalty**
and **Investments > Investor Royalty (Accrued)**. Columns: created date, maturity date,
maturity year, year #, investor, investment, project, product, **Referred By**, base,
royalty amount, deduction, net payable, status. Filters for Pending/Approved/Paid and
Matures This Year / Already Matured; group-by investor, investment, project, product,
Referred By, status, maturity year/month, created month.

- `commission.record.investment_referrer_id` — related to
  `investment_record_id.referrer_employee_id`, stored+indexed so it can be grouped and
  filtered ("Referred By").
- `investment.royalty.line.referrer_employee_id` — same, so the existing Royalty Schedule
  page also shows Referred By.

### Verified
New `tests/shell/test_commission_menus_investor_royalty.py` — 12 checks (both menu domains
widened, Investments-menu ones still scoped, real counts, Commission Records employee-only,
Investor Royalty action scoped, split is exhaustive 142+3=145, employees keep their royalty
commissions, every requested column present and resolving on real rows, Royalty Schedule
Referred By works, group-by Referred By works).
Regression: master audit 12/12, upfront commission 13/13, withdrawal payment 11/11, funding
details 14/14, special bonus 27/27, royalty approval 26/26.

## 19.0.2.1.53 (2026-08-19) — Withdrawal payout: journal + paperwork + true one-click payment

Owner: "in withdraw journal not showing ... when i click mark payment it will auto invoice
receipt ... so manual invoice confirm pay not needed ... by default journal will be cash ...
for bank add method field NPSB, BFTN other, optional".

### Added — commission.withdrawal payout details (mirrors the funding side)
- `payment_journal_id` ("Pay From" — bank / MFS / cash), **defaulting to the Cash journal**.
- `payment_bank_method` — NPSB / BFTN / RTGS / Cheque / Other, deliberately OPTIONAL
  (never warned about, per the owner).
- `payment_account_number`, `payment_branch_name`, `payment_account_holder` for bank
  payouts; `payment_mfs_txn_id`, `payment_mfs_receiver_number` for wallet payouts. The
  form shows whichever set matches the chosen journal (`is_mfs` / `type`).
- `_get_payment_detail_warnings()` + `commission.withdrawal.payment.wizard`: soft-warning
  popup on "Mark as Paid" when the journal or its paperwork is missing. Warns, never
  blocks — "Mark as Paid" in the popup always proceeds; the warning shrinks live as
  fields are typed. `action_mark_paid_ui()` is the button; `action_mark_paid()` stays a
  pure programmatic API.
- `_get_payment_narration()` writes the wallet/bank, TrxID/account, branch, holder,
  transfer method and reference onto the withdrawal bill, so an accounts officer can
  trace the payout from Accounting alone.

### Changed — one click really is one click
`_register_withdrawal_payment()`: "Mark as Paid" now POSTS the draft withdrawal bill and
registers the payment itself (via Odoo's own `account.payment.register`), from the chosen
journal, so the bill reaches In Payment / Paid with no manual invoice confirm-and-pay step.
If it still cannot settle, the error names the journal and the residual instead of the old
generic "bill is not fully paid yet".

### Added — investment side parity
`investment.record.receipt_journal_id` now also **defaults to Cash**, and gains
`funding_bank_method` (NPSB/BFTN/RTGS/Cheque/Other, optional) shown on the form and in the
funding popup, written into the funding entry's paperwork block.

### Fixed — PDF generation on the production server (not a code bug)
`Wkhtmltopdf failed (error code: -11)` was Odoo's own memory ceiling being inherited by
wkhtmltopdf: `limit_memory_hard` was 450 MB, far too little for Qt WebKit to even
initialise. Proven by running wkhtmltopdf with and without that cap (exit 0 vs
segfault/139 — the identical error). `/etc/odoo19.conf` raised to soft 2 GB / hard 2.5 GB
(box has 7.7 GB), `limit_time_real` 240->900, `limit_time_cpu` 120->600; old config kept at
`/etc/odoo19.conf.bak_before_pdf_fix`. Verified by rendering two real reports on
production (Investment Record 976 KB, Commission Withdrawal 347 KB).

### Verified
New `tests/shell/test_withdrawal_payment_details.py` — 11 checks (Cash default on both
sides, bank-vs-MFS warning switch, Transfer Method stays optional, popup returned without
paying, warning clears live, ONE click settles the bill to paid + withdrawal Paid, a real
account.payment on the chosen journal, paperwork on the narration, commissions flipped to
Paid, cash needs no paperwork).
Regression: master audit 12/12, balance adjustment 13/13, upfront commission 13/13,
royalty approval 26/26, special bonus 27/27, funding payment details 14/14 (test 1 updated
for the new Cash default).

## 19.0.2.1.52 (2026-08-19) — Commission reporting fields, "pay first commission at funding", permission tightening

### Added — commission reporting (owner: "extra field row will be added ... also groupby and filtering")
- `commission.record` gains stored `maturity_date`, `maturity_year` and
  `investment_year_number`, resolved from the renewal/royalty year the commission
  belongs to (falling back to the investment's own maturity). Stored so they can be
  grouped and filtered on directly.
- List view now exposes Investment Plan, Project, Investment Product, Customer/Investor,
  Stream, Year # and Maturity Year (several as optional columns).
- Search view gains those as searchable fields, plus filters (In-charge / Special Bonus /
  Extra Commission / Royalty, From an Investment, From an Installment Plan, Matures This
  Year / Next Year / Already Matured) and group-bys (Project, Investment Plan, Product,
  Customer, Maturity Year, Maturity Month, Investment Year #, Created Year/Month/Day).

### Added — "Pay First Commission at Funding" (project option, admin only)
`project.project.investment_upfront_commission`. Normally a 5-year investment pays the
employee 5 commissions (year 1 when the year-1 royalty posts, then one per renewal year).
With this ON it pays **6**:
- the year-1 commissions of EVERY stream (direct sale, hierarchical, in-charge, Special
  Bonus, Extra Commission, skipped-designation) are approved the moment **Post Funding**
  is clicked and are immediately withdrawable — `_approve_upfront_commissions()`;
- that frees royalty year 1 to back a renewal-rate commission of its own, so
  `_generate_renewal_schedule` emits renewal years **1..N** (mirrored straight off the
  royalty schedule, keeping the `renewal year N <- royalty year N` backing rule intact)
  instead of 2..N.
Frozen onto the investment at confirm (`investment.record.upfront_commission_enabled`),
so flipping the project later never changes an already-sold investment. Only an Investment
Administrator can switch it (`_check_upfront_commission_authorized`, gated on CREATE only
for truthy values so managers can still create projects).
`commission.record._check_related_royalty_payment_confirmed()` exempts these investments
from the year-1 royalty gate — that gate is exactly what the option overrides.

### Changed — permissions (owner request)
- Commission and In-charge smart buttons on the investment form now require
  Investment Manager (hidden from plain salesmen).
- Special Bonus page on the investment form now requires Investment Manager.
- In-charge page is visible to everyone again (salesmen know who was in charge and the
  owner wants them able to add in-charge); its lines stay readonly once out of Draft.

### Changed — accounting tidiness
- Investor funding-receipt SETTLEMENT entries now post to their own
  **Investor Funding Receipts** (`IFR`) journal instead of burying the client's real
  entries in Miscellaneous Operations.

### Verified
`tests/shell/test_upfront_commission.py` (13 checks: OFF unchanged at 5 events, ON gives
renewal years 1-5, toggle frozen at confirm, every stream approved at funding, money in
balance and withdrawn on day one with no royalty posted, both rates kept in the frozen
structure, split still totals 100%, entry still balances, admin-only guard).
Regression: master audit 12/12, special bonus 27/27, unsettled routing 9/9, royalty
approval 26/26, extra commission 11/11, funding payment details 14/14, SB designation
rules 18/18, silent-zero fixes 13/13.

## 19.0.2.1.50 (2026-08-19) — Funding payment paperwork (bank / MFS) + auto-paid investor receipt

Owner's ask: when posting investor funding, warn (never block) if the receipt journal or
its payment details are missing; show bank fields for a bank journal and MFS fields for a
wallet; write whatever is filled onto the accounting so an accounts officer can trace the
money back; and produce an invoice-shaped, Paid-stamped receipt proving the money came in.

### Added
- **`account.journal.is_mfs`** (`models/account_journal.py`): marks bKash / Nagad / Rocket /
  Upay / Bangla QR. Drives which payment-detail fields the funding screens ask for, instead
  of hard-coding journal codes. Set automatically by `hooks.py` for those five journals
  (existing ones are upgraded in place, and switched to `type='bank'` so they get Odoo's
  normal Bank Setup wizard).
- **Payment-detail fields on `investment.record`**: `funding_account_number`,
  `funding_branch_name`, `funding_account_holder` (bank), `funding_mfs_txn_id`,
  `funding_mfs_sender_number` (MFS), plus `funding_payment_note`. All optional by design.
- **`investment.funding.detail.wizard`** — the soft-warning popup. `_get_funding_detail_warnings()`
  is the single checker; the wizard recomputes it live off the values being typed, so the
  warning shrinks as fields are filled. "Post Funding" always proceeds, even with everything
  blank; "Save Details Only" lets the officer go fetch the slip and come back.
- **`action_register_funding_ui()`** — new UI entry point that runs the soft check and opens
  the popup. `action_register_funding()` is deliberately left as a pure programmatic API so
  crons/tests/other callers still post directly and are never handed a window action.
  The form button now calls the `_ui` variant.
- **Auto-paid investor receipt** (`_create_funding_receipt_invoice`): a real `out_invoice`
  addressed to the investor, carrying the product, the project name and the TrxID/account
  number on its line, posted and reconciled to `payment_state='paid'`. Both it and its
  settlement entry hit a dedicated **Investor Funding Receipt Clearing** account, so the
  receipt nets to exactly 0.00 and the cash is still recognised only once — by the funding
  entry. Tax is explicitly cleared on the line (receiving investment capital is not a
  VAT-able sale; the product's default l10n_bd 15% VAT would otherwise inflate it).
- Payment paperwork is written to the funding entry's **ref** (short `[TrxID ...]` /
  `[A/C ...]` tag for bank-statement matching) and its **narration** (full block: investor,
  project, product, wallet/bank, TrxID/account, branch, holder, note). When details were
  skipped, the narration says so explicitly, so the gap is visible in Accounting.

### Verified
- New `tests/shell/test_funding_payment_details.py` — 14 checks: soft-warn returns the popup
  and does not post; warnings switch bank↔MFS by journal; warnings clear as fields fill;
  posting with everything blank still succeeds and records the gap; details land on ref +
  narration; entry still balances; receipt invoice is posted/paid/correct total; product +
  project on the line; clearing account nets to 0.00; complete details skip the popup;
  both documents link back to the investment.
- Regression: `master_test` 28/28, `test_master_audit_full_lifecycle` 12/12,
  `test_special_bonus` 27/27, `test_unsettled_amount_destination` 9/9, plus the rest of the
  shell suite unchanged.

### Known pre-existing (NOT introduced here, NOT fixed here)
- On a **fresh install**, `post_init_hook`'s account/journal creation is rolled back by the
  chart-template application that follows it: every `installment_management.*_account_id`
  parameter (pre-existing ones included) ends up pointing at a deleted account, and the
  Cash/Bank/MFS/per-bank journals are missing. Re-running `_run_setup(env)` after install
  fixes it completely. Worth a proper fix (defer the hook until the chart exists).
- `test_commission_balance_split`, `test_followup_fixes`, `test_permission_split` fail on a
  clean database at assertions unrelated to funding (cadence enforcement, in-charge follow-ups,
  royalty-permission edges) — pre-existing gaps in those features.

## 19.0.2.1.37 (2026-08-17) — Full pre-deployment security audit: fixed 14 confirmed bugs

Five parallel audits (security/permissions, commission engine, investment lifecycle,
installment+dashboard, views/wizards/frontend) run against the whole module ahead of
production deployment. Below: what was actually fixed. Several lower-severity findings
(dashboard shows company-wide commission data to any Salesman with no per-user record
rule scoping, org-chart quick-nav bypass, demo-wizard RPC exposure, a few "worth a
second look" items) were reported but NOT fixed in this pass — noted at the bottom.

### Fixed — pre-existing, critical, live regardless of the v19.0.2.1.36 permission work
- **Public unauthenticated enumeration** (`controllers/portal.py`): every public lookup
  route (`/my/commission`, `/my/commission/records`, `/my/sales`, `/my/customers`,
  `/installment/lookup`) matched on a 4+ character **substring** (`ilike`) of an
  employee/customer's mobile number or ID — trivially enumerable (many real numbers
  share any given 4-digit substring). `_find_employee_public()`'s `exact` parameter now
  defaults to `True` for every caller; `_find_partner_public()` and the `/installment/lookup`
  mobile search switched from `ilike` to `=ilike`. The withdrawal-request route already
  required exact match — unchanged. Callers must now know the FULL identifier, not a
  fragment.
- **Commission withdrawal self-approval**: `action_approve`/`action_reject`/
  `action_mark_paid`/`action_create_invoice` (`commission_withdrawal.py`) had NO
  server-side permission check — only the view buttons were group-gated, and
  `commission.withdrawal.wizard`'s ACL granted plain Salesman full CRUD, so
  `wizard/commission_withdrawal_wizard.py`'s `action_create_withdrawal()` (which itself
  calls `action_approve()`+`action_create_invoice()` in one step, by design, for
  Managers) could be called directly via RPC to self-approve and self-invoice one's own
  withdrawal. New `_check_withdrawal_approver_access()` (Manager on either axis, or
  `account.group_account_user`) added to all four methods; the wizard's ACL for
  `group_installment_user`/`group_investment_user` zeroed to `0,0,0,0`.
- **Refund wizard accepted negative amounts and double-refunds**: neither
  `wizard/installment_refund_wizard.py` nor `installment_payment_refund.py::action_confirm`
  checked `amount > 0` or `receipt_id.is_refunded` — a negative refund amount
  *increased* `schedule.paid_amount` (fabricating a payment), and nothing stopped
  refunding the same receipt twice. Both checks added at both layers (wizard +
  model, defense in depth).
- **Payment reminder SMS silently dead**: `installment_schedule_reminder.py` checked
  `getattr(partner_id, 'mobile', False)` — this Odoo build has no `mobile` field on
  `res.partner` (merged into `phone`, AGENTS.md gotcha #16), so every reminder
  silently no-op'd forever while the cron reported success. Fixed to
  `partner_id.phone or getattr(partner_id, 'mobile', False)`, matching the pattern
  already used correctly in `installment_payment_hybrid.py`.
- **`action_skip` (Hold) on royalty lines had no permission check**: any Salesman
  could Hold any investor's royalty period; since Hold/Skip lines are excluded from
  the "still owed" check, Holding enough periods let a partially-paid year's
  commissions approve on incomplete payment. Added the same Manager-only gate its
  sibling `action_release_hold` already had, in both Python and the view.
- **Royalty-payment reversal left already-approved commissions approved**: year-1
  commissions are anchored to the LAST year-1 royalty line at approval time, not to
  whichever line gets reversed — `_process_year_one_commissions()`'s state filter
  never included `'approved'`, so reversing an earlier (non-anchor) period found
  nothing to demote. Same shape existed for renewal-year commissions in
  `investment_renewal_line.py::_sync_commission_backing_state()`. Both now include
  already-`approved`-but-not-yet-withdrawn commissions in their demotion query;
  `_process_year_one_commissions()`'s subsequent `action_approve()` call was
  correspondingly narrowed to skip already-approved rows (calling it on an
  already-approved record raises `ValidationError`). Also broadened
  `action_reverse_royalty_payment`'s "blocked" check to look at ALL of the year's
  anchor-linked commissions, not just the specific line being reversed, so a payment
  can't be reversed once its year's commissions are already withdrawn/paid via a
  different line's anchor.
- **`sale_order.py` raised `UserError` without importing it** — "Create Installment
  Plan" on an order with no installment product crashed with a raw `NameError`
  instead of the intended message.
- **`sale_order.py`/`account_move.py`'s `commission_count` fields had no `groups=`
  and no `.sudo()`** — fetched for every user opening ANY sale order or invoice,
  including plain Sales/Invoicing/Accounting users with zero ACL on
  `commission.record` at all, who hit `AccessError` just opening an unrelated
  quotation or bill. `.sudo()` added to all three affected computes (matches the
  pattern already used for `amount_split_count`).

### Fixed — regressions from the v19.0.2.1.36 permission overhaul itself (same day)
- `hr_job.py`'s `designation_rule_ids`/`commission_line_ids` are embedded in the
  CORE HR Job Position form (`hr.view_hr_job_form`, inherited) — since
  `designation.commission.rule` became Admin-only ACL, every non-admin opening ANY
  job position (from core HR menus, not just this module's own) hit a hard
  `AccessError`, because `invisible=` still fetches a field's data while `groups=`
  actually strips it from the arch. Wrapped the "Commission Rules" group in
  `groups="...group_investment_admin,...group_installment_admin"`.
- Widened withdrawal buttons (Approve/Reject/Invoice/Mark Paid, "Pay Royalty
  Withdrawal") to also show for `account.group_account_user`, but never added a
  matching `ir.model.access.csv` row — an Accountant couldn't even open the
  Withdrawals list, and `investment_royalty_withdrawal.py::action_pay()`'s own
  Python check still only accepted `group_investment_manager`, so clicking the
  now-visible button raised `UserError` anyway. New ACL rows added for both
  `commission.withdrawal` and `investment.royalty.withdrawal`; `action_pay()`'s
  check widened to match.
- `installment_demo_wizard.py` reads `designation.commission.rule` (create + search)
  with no `.sudo()` — Demo Data now breaks for a Manager (its menu's own gate) since
  that model's ACL is Admin-only. `.sudo()` added at both sites.
- New `res.partner` ir.rules (customer write-restriction) had independent domains
  per axis (`installment_plan_ids=False` / `investment_ids=False`) — Odoo OR's every
  applicable group-rule, so a staff member holding BOTH `group_installment_user` AND
  `group_investment_user` (common) got the union of the two, letting them write a
  customer linked on only one axis. Both "user" rules now check the SAME combined
  domain (`installment_plan_ids=False AND investment_ids=False`), so OR-ing them is
  idempotent regardless of which axis group(s) a user holds.
- `action_mature()`/`action_terminate()` (`investment_record.py`) had no
  server-side permission check at all (view-`groups=` only); `action_terminate`
  additionally had NO state guard, so it could be called from Draft or an
  already-Terminated investment. Both now `has_group`-check server-side, matching
  their view restriction; `action_terminate` also gained the same state guard its
  button's `invisible=` already implied.

### Not fixed in this pass (reported, deliberately deferred)
- Commission/employee data (`commission_dashboard.py`'s KPI methods, main dashboard)
  has no per-user record-rule scoping — any Salesman opening the home dashboard sees
  company-wide earnings/balances. This is a policy question (should upline/downline
  earnings be visible to every salesperson in this MLM structure, or only their own?)
  as much as a code fix, and touches ~10 methods — flagged for the owner's decision
  before scoping a fix.
- The Org Chart dashboard quick-nav card still bypasses its menu's group restriction
  (unchanged from v19.0.2.1.36 — `ir.actions.client` has no `groups_id` in this build).
- `installment_demo_wizard`'s own ACL still grants Salesman full CRUD on the wizard
  model itself (only the two `designation.commission.rule` call sites inside it were
  sudo'd) — a Salesman could still call `action_generate_demo()`/`action_reset_demo()`
  directly via RPC and inject/wipe demo data in the live database. Lower priority
  since impact is bounded (`[DEMO]`-tagged records only) but not zero.
- Minor rounding inconsistency in `commission_record.py::create()` (missing final
  `currency.round()`, sub-cent drift at most); dead live-config-reading code path in
  `installment_plan.py::_calculate_product_commission`/`_calculate_category_commission`
  (unreachable today, would violate "paid as sold" if ever wired up); SB-distribution
  truthiness-vs-marker-field convention deviation in `mlm_commission_engine.py`
  (functionally inert today); `commission_target.py`'s monthly-target cron missing
  the per-iteration savepoint convention.

### Verified
Full module upgrade clean on `test_fresh_full`; master shell suite 28/28 (had to fix
one self-inflicted regression from the year-1 reversal fix — `action_approve()`
raises on an already-approved record, so the write is now scoped to the
not-yet-approved subset); `test_commission_permissions.py`, `test_special_bonus.py`
(27/27), `test_extra_commission.py` (11/11), `test_master_audit_full_lifecycle.py`
(12/12), `test_balance_adjustment.py` (13/13), `test_royalty_approval.py` (26/26),
`test_commission_balance_split.py` (11/11), `test_qa_fixes_maryland2.py` (13/13) all
re-ran clean.

## 19.0.2.1.36 (2026-08-17) — Investment-side role permission overhaul (Sales User / Manager / Admin)

### Changed
Owner-specified, 22-point role matrix for the Investment side, implemented mostly as
view-layer `groups=` restrictions on `installment_management.group_investment_user`
(Salesman) / `group_investment_manager` (Sales Manager) / `group_investment_admin`
(Admin) — Admin implies Manager implies User, so a `groups="...group_investment_manager"`
element is visible to Manager AND Admin; only `group_investment_admin` means Admin-only.
- **Admin-only** (hidden from both Salesman and Manager): Implementation section,
  Royalty Rule schedule (rate preset/start date/interval/tenure/first-due-date/allow-transfer
  — royalty_type + percentage/fixed amount are handled separately, see below), Frozen
  Unsettled Routing, referral upline contact-detail summary (`referral_upline_display`),
  Commission Structure tab, Amount Splits (smart buttons on Investment/Project/Product/
  Partner/Employee forms + the standalone menu), Terminate button, Real Estate Projects
  create/edit, Commission Rules and Special Bonus Rules (`designation.commission.rule`/
  `.line`, `designation.sb.rule` — real ACL tightening, not just view hiding, with
  `.sudo()` added at every internal engine/compute read site so confirm/funding/renewal
  keeps working for every role), Organization Chart menu.
- **Manager+Admin only** (hidden from Salesman): Mark Matured, manually Post Royalty
  Payment, Referral Hierarchy tab (name/designation/mobile/email list), Transfers
  (page, smart button, and the standalone menu — ACL write/create also removed for
  Salesman), Real Estate Projects menu (view access).
- **Salesman read-only, Manager+/Admin edit**: Royalty Amount (`royalty_type`,
  `royalty_percentage`, `fixed_royalty_amount`) — new non-stored
  `investment.record.is_investment_manager` compute (checks the CURRENT user's groups,
  not the record) drives `readonly="not is_investment_manager"` so this is one field
  definition, not a duplicated one per role.
- **State + role dependent**: In-charge tab — visible/editable to a Salesman only while
  the investment is Draft (their own deal setup); Manager/Admin can see it always. Same
  `is_investment_manager` field: `invisible="state != 'draft' and not is_investment_manager"`.
- Extra Commission vs Agency sub-section (inside Special Bonus tab) — Admin-only.
- Receipt Journal (`receipt_journal_id`) — now `readonly="receipt_move_id != False"`;
  cannot be changed once a funding receipt has actually been posted.
- Commission Withdrawal actions (Approve/Reject/Create Invoice/Mark Paid) and the
  investor Royalty Withdrawal ("Pay Withdrawal"/"Withdraw") — previously
  `group_installment_manager`-only (an existing gap: an Investment-only Manager
  couldn't approve investment-side withdrawals at all); now also OR's in
  `group_investment_manager` and `account.group_account_user` (Accountant).
- **New `res.partner` ir.rule pair** (Installment and Investment axes): a Salesman
  may still create new contacts and edit any prospect with no investment/plan linked
  yet, but once a partner has an actual `investment_ids`/`installment_plan_ids` link
  (an established customer), only Manager/Admin may write to it. Deliberately scoped
  to linked-customer records only, not every `res.partner` — vendors, banks, delivery
  addresses, and brand-new prospect entry are all untouched.
- Group `comment` fields on `group_investment_user`/`_manager`/`_admin` rewritten to
  describe the new reality (the old text said Salesman could adjust Royalty Rule
  fields directly — no longer true).

### Known conflict with a prior explicit decision — flagged, not silently overridden
`tests/shell/test_permission_split.py` (pre-existing, written in an earlier session)
encodes and asserts that royalty **tenure and interval** must stay editable by a
Manager ("owner's explicit 'he can change royalty tenure and interval'"). Today's
request said the whole Royalty Rule section, including tenure/interval, should be
Admin-only. Implemented per today's more recent explicit instruction (the owner may
change policy over time), but this reverses that earlier decision — worth the owner
double-checking it's intentional and not a case of forgetting the earlier call.

### Not implemented (flagged as residual gaps, not silently skipped)
- The Organization Chart quick-nav card on the main Commission Dashboard (a JS/OWL
  `ir.actions.client`) has no server-side group check — `ir.actions.client` has no
  `groups_id` field in this Odoo build (confirmed: setting it raises `ValueError:
  Invalid field 'groups_id' in 'ir.actions.client'` on module upgrade). The
  Organization Chart **menu** is Admin-only, but a non-admin who already has the
  dashboard open could still trigger this specific client action directly.
- "Project management... only admin can create and edit" — implemented the "Salesman
  cannot see it at all" half (menu hidden from Salesman) but NOT a hard admin-only
  write block on `project.project` itself — that model's ACL/record rules are shared
  with plain Odoo Projects/Tasks well beyond real estate, and restricting it further
  risked breaking unrelated project-management use of this Odoo instance. Manager can
  still create/edit real estate projects.
- Two known-preexisting, unrelated shell test failures remain exactly as before this
  change (`test_permission_split.py`'s `royalty_percentage` UserError-vs-tenure
  assertion at a different line, `test_followup_fixes.py`'s `AssertionError: 99.0`
  royalty reset-at-confirm assertion) — confirmed pre-existing via `git`/TASKS.md
  history, not introduced today.

### Fixed (found while implementing the above)
- `models/mlm_commission_engine.py`, `models/project_project.py`,
  `models/product_template.py`, `models/commission_dashboard.py`: every internal read
  of `designation.commission.rule` / `designation.sb.rule` now goes through `.sudo()`
  — required once those two models' ACL became Admin-only, otherwise `action_confirm()`,
  the project/product informational status badges, and the dashboard's hierarchy node
  builder would raise `AccessError` for every non-admin.
- `models/investment_record.py::action_register_funding()`,
  `models/res_partner.py`/`models/hr_employee.py::_compute_amount_split_count()`,
  `models/product_template.py`/`models/project_project.py::_compute_amount_split_count()`:
  same `.sudo()` fix, needed once `investment.amount.split`'s view-layer access became
  Admin-gated (the ACL itself was deliberately left unchanged — too many internal
  engine call sites read it directly during confirm/funding/renewal to safely audit
  exhaustively in one pass; Admin-only is enforced at the view layer instead).

## 19.0.2.1.35 (2026-08-11) — Fix: Extra Commission Year 2+ silently repeated the Year 1 rate forever

### Fixed
- **Real bug**: `investment_record.py::_snapshot_commission_structure()`'s `every_year`-scope repeat row
  was built as `dict(extra_row, payment_type_id=trail_type.id, year_number=2, repeat_from_year=True)` —
  a plain dict copy of the Year-1 row with no `rate` override, so Year 2 onward ALWAYS used the exact
  Year-1 percentage, with no way to configure a different renewal rate. Every other per-year mechanism
  in this module (Special Bonus's `sb_rate`/`sb_renewal_rate`, designation commission's `rate`/`next_rate`)
  already supports a different Year 2+ rate; Extra Commission was the one exception, found by the owner
  directly ("1st year rate is different and 2nd year is different... I think you made it fixed").
- New `hr.employee.extra_commission_renewal_percent` (Year 2+ rate for the entitled employee) and
  `hr.employee.extra.commission.line.renewal_percent` (Year 2+ share for each recipient) — both default
  to 0/falsy, in which case they fall back to the Year 1 value (`extra_commission_percent`/`percent`),
  reproducing today's exact behavior for every employee who never sets a renewal rate. Zero migration.
- The snapshot's Year-2 repeat row now uses `rate=line.renewal_percent or line.percent` instead of
  silently inheriting the Year-1 `rate`.
- `_compute_extra_commission_lines_status` extended to also validate the Year 2+ recipient total
  against `extra_commission_renewal_percent` (only shown when scope is Every Renewal/Royalty Year and
  a renewal percent is actually configured) — same non-blocking soft-warning style as before.
- Employee form and Recipients list updated: "Extra Commission % (Year 1)" / new "Extra Commission %
  (Year 2+)" fields, and a "Percent (Year 2+)" recipient column (shown only when Applies To = Every
  Renewal/Royalty Year).
- `tests/shell/test_extra_commission.py` new scenario: an employee with `extra_commission_percent=2%`
  and `extra_commission_renewal_percent=5%` genuinely produces 2000 in Year 1 and 5000 in Year 2 on a
  100000 sale — proving the two years are no longer forced identical — plus an explicit zero-migration
  check that an employee who never sets a renewal rate keeps repeating the Year 1 rate exactly.

## 19.0.2.1.34 (2026-08-11) — Change: Extra Commission is a REAL deduction from Agency %, frozen at confirm

### Changed
- **Extra Commission now actually reduces the Agency % used in a sale's 100% split** — not just an
  informational note next to an unchanged Agency amount (the v19.0.2.1.29 behavior). If Agency is
  configured at 5% and a sale's Extra Commission totals 2%, the sale's own Agency is now really 3%
  in the split (Company absorbs the freed-up 2%, since Company is the remainder bucket) — computed
  and **frozen at confirmation** ("paid as sold", same guarantee as every other rate in this
  module), so a later admin change to either the project's Agency % or an employee's Extra
  Commission % never retroactively changes an already-confirmed sale.
- Only employees who actually generate a payout (Recipients configured, per v19.0.2.1.32's rule)
  count toward the deduction — an employee with a percentage but no Recipients pays out nothing, so
  nothing is deducted from Agency for them either.
- **If total Extra Commission % exceeds Agency's base %, Agency floors at 0%** (never negative) —
  confirmation and funding both succeed regardless; a soft, non-blocking warning
  (`extra_commission_agency_status`) explains the shortfall.
- New frozen fields on `investment.record`: `extra_commission_agency_base_percent` (Agency % before
  the deduction) and `extra_commission_agency_deduction_percent` (the deduction itself), both set by
  new `_freeze_extra_commission_agency_deduction()`, called from `_snapshot_commission_structure()`
  at confirm time — well before funding, so nothing else needs to wait for it.
- `_get_amount_split_percents()` applies the frozen deduction directly to the `agency` bucket for
  any confirmed record (state != 'draft'); draft/preview investments still show the raw
  project/product Agency % live, exactly as before.
- **Removed** the old `extra_commission_adjustment` informational split row and
  `_record_extra_commission_agency_adjustment()` — now redundant, since the real Agency amount in
  the `initial` split already reflects the deduction. (The `extra_commission_adjustment`
  `split_type` Selection value itself is left in place for any historical rows; nothing retroactive
  was touched, and in practice no real production investment had one yet.)
- `extra_commission_agency_status`'s wording changed to describe the percentage reduction directly
  ("Agency reduced from 5.00% to 3.00% because of 2.00% Extra Commission...") instead of comparing
  rupee amounts against an unchanged Agency figure.
- `tests/shell/test_extra_commission_recipient_lines.py` scenarios 5-6 rewritten for the new
  behavior, including a new explicit regression proving a later admin rate change does not affect
  an already-confirmed sale's frozen Agency numbers.

## 19.0.2.1.33 (2026-08-11) — Add: Commission Balance Split (4-category) + per-category withdrawal cadence + Loan receipt

### Added
- **Commission balance can now be split into 4 independently-tracked categories**: Direct/Normal
  designation commission, In-charge, Special Bonus, Extra Commission — keyed off the existing
  `commission.record.stream_type` field via a new `BALANCE_CATEGORY_STREAM_TYPES` mapping
  (`models/commission_record.py`). New `hr.employee` fields: `commission_balance_direct`,
  `commission_balance_incharge`, `commission_balance_special_bonus`,
  `commission_balance_extra_commission` — always computed, always summing back exactly to the
  existing `commission_balance` grand total (open balance adjustments/loans are attributed to the
  `direct` bucket, since they aren't stream-type-tagged at the source).
- **New global setting**: Settings > Installment Management > "Use Combined Commission Balance"
  (`installment_management.use_combined_commission_balance`, **default True**). When True (the
  default): everything behaves byte-identical to before this feature existed — one pooled balance,
  one withdrawal, no cadence restriction. When an admin turns it off: every new withdrawal must pick
  a Balance Category and is subject to that category's own withdrawal cadence.
- **Per-category withdrawal cadence, fully admin-configurable** (not hardcoded): 4 new
  Anytime/Daily/Weekly/Monthly/Custom-N-days settings, one per category, defaulting to the owner's
  own examples — In-charge=Monthly, the other three=Anytime. Enforced by a new
  `commission.withdrawal._check_balance_cadence()`, called from `action_submit()`: finds the
  employee's last **paid** withdrawal of that category, computes the next eligible date, and raises
  a `UserError` naming the exact date if it's too soon. Entirely inert (never fires) while combined
  mode is on.
- `commission.withdrawal.action_approve()`'s commission-record search now filters by the withdrawal's
  `balance_category` stream types when one is set — so a category-tagged withdrawal only consumes
  commission of that category.
- **Journal entries stay on the existing shared accounts** (no new per-category GL accounts, per the
  owner's explicit confirmation) — `action_create_invoice()` now just labels the invoice line and the
  `account.move`'s `ref` with the category (e.g. "Commission Withdrawal - WD/2026/00042 [In-charge]")
  for readability in the books.
- `cron_auto_create_withdrawals()` updated: when split mode is on, it loops per employee **per
  category** instead of one pooled withdrawal, skipping any category still in its cooldown window
  (not an error — just skipped this run). Now calls `action_submit()` instead of writing `state`
  directly, so the cadence gate applies identically to cron and manual withdrawals. Also gained
  per-employee-per-category `cr.savepoint()` isolation + exception logging, which the cron had none
  of before (a single employee's failure used to abort the whole run).
- **New printable receipt for Loan/Advance**: the pre-existing `commission.balance.adjustment`
  feature (category='loan', already fully functional — debit/credit, settles from future approved
  commissions, posts a real `account.move`) had no printable document. Added
  `report/commission_balance_adjustment_report.xml` + `..._report_template.xml` (a "Balance
  Adjustment Voucher", auto-added Print button, mirrors the existing Withdrawal Slip report).
  Loan/advance settlement itself is deliberately left **category-agnostic** — it draws from whatever
  approved commission is available regardless of the 4-way split, per the owner's explicit scoping.
- **Eliminated a pre-existing formula duplication** (flagged in AGENTS.md): `hr.employee._compute_commission_balance`
  and `commission.withdrawal._compute_available_balance` used to independently reimplement the exact
  same balance formula. Both now call one shared `commission.record._read_balance_totals()`.

### Backward compatibility
Zero migration. `use_combined_commission_balance` defaults to True, so every existing employee,
withdrawal, and the cron all behave exactly as they did in v19.0.2.1.32 until an admin explicitly
opts into split mode via Settings. `balance_category` is `False` on every existing withdrawal and
stays that way while combined mode is on (enforced by a constraint).

## 19.0.2.1.32 (2026-08-11) — Change: Extra Commission is now ONLY paid to Recipients

### Changed
- **Removed the direct-payout fallback.** Previously, an employee's Extra Commission % was paid
  directly to that employee whenever no Recipient lines were configured (the zero-migration
  default chosen when Recipient lines shipped in v19.0.2.1.29). The owner explicitly requested this
  be removed: an employee's Extra Commission % is now purely an entitlement SIZE and is **never**
  paid to that employee — it only becomes a real payout once Recipients are added, split among
  them. With no Recipients configured, nobody is paid for that employee on that sale, not even the
  employee themselves.
- Real-world trigger: production employee Md. Babul Hossain has a 2% Extra Commission entitlement
  but (at the time of this fix) no Recipients configured on the live server — he was still being
  paid directly on a real sale (INV/2026/00026). Confirmed this was the described-but-not-yet-real
  business rule, not a code bug — the owner then asked for the direct-payout fallback to be removed
  entirely so this can never happen again for any employee.
- `_snapshot_commission_structure()` in both `investment_record.py` and `installment_plan.py`: the
  `else` branch that created a self-paying row when `extra_commission_line_ids` was empty was
  deleted — that case now just `continue`s (no row at all).
- `hr.employee._compute_extra_commission_lines_status()`: an employee with an Extra Commission %
  set but no Recipients now shows an explicit warning ("NOT being paid to anyone") instead of a
  silent blank status.
- Employee form help text and the Recipients group label updated to state the rule plainly
  ("Recipients (required to activate this percentage)"); the status message is now shown whenever
  a percentage is set, not only once Recipients exist.
- `tests/shell/test_extra_commission.py` and `test_extra_commission_recipient_lines.py` updated:
  the former "no recipients = pay self" backward-compatibility scenario now asserts the opposite
  (no recipients = no row created at all). `test_master_audit_full_lifecycle.py` updated to route
  its Extra Commission scenario through a dedicated recipient employee.
- Only two employees on production had `extra_commission_percent > 0` at the time of this change
  (checked directly): Kasem Sikder (already had real Recipients configured — unaffected) and Md.
  Babul Hossain (no Recipients — was being paid directly, now pays nobody until real Recipients are
  added for him on production).

## 19.0.2.1.31 (2026-08-11) — Fix: Special Bonus paid twice on every renewal year

### Fixed
- **Real production bug, found on live investments INV/2026/00021–00025**: `distribute_renewal()`
  in `mlm_commission_engine.py` had two `if` blocks (not `elif`) deciding how to pay Special Bonus
  at a renewal year — a LEGACY branch (pre-v19.0.2.1.27 flat-pool mechanism) and a NEW branch
  (per-designation rules, v19.0.2.1.27+). The LEGACY branch's guard only checked that
  `record.sb_line_ids` was non-empty, not that those lines were actually legacy rows — but
  `record.sb_line_ids` is non-empty for EVERY investment using the new mechanism too (they're the
  Year-1 per-designation rows). So on every v19.0.2.1.27+ investment reaching a renewal year, BOTH
  branches fired: the correct one (Year-2's own rate) and the wrong one (Year-1's rate re-applied
  to the renewal, via the same Year-1 rows now misread as "legacy"). Result: every skipped employee
  was paid Special Bonus TWICE at each renewal year — once correctly, once as a phantom extra
  payment at the wrong (Year-1) rate. Year 1 itself was never affected (only one distribution path
  exists there). Fixed by filtering the legacy branch to only genuinely-legacy lines
  (`not line.designation_id` — the marker the new mechanism always sets, per AGENTS.md gotcha #31).
- New regression scenario in `tests/shell/test_sb_designation_rules.py` (#6b) asserts the renewal
  year's Special Bonus commission-record count and total match the renewal rate exactly, not
  doubled — this exact bug would have failed that assertion.
- **Production cleanup**: the phantom duplicate `commission.record` rows created by this bug on
  investments 21–25 (all still `pending`, none approved/paid/withdrawn) were identified and removed
  directly — see `TASKS.md` for the exact identification method and row count.

### Changed
- **Special Bonus Rules are now editable directly on the project form**, under a new "Special Bonus
  Rules (this project)" group (new `project.project.sb_rule_ids` one2many), next to the existing
  informational status badge — add a designation and its rate right there instead of navigating to
  the separate MLM Configuration → Special Bonus Rules menu (which still exists, for a company-wide
  view across projects).
- **Extra Commission Recipients are now always visible** on the employee form's Extra Commission
  tab, not hidden until a percent is typed first — removed the `invisible="not
  extra_commission_percent"` guard that was making the feature hard to discover.

## 19.0.2.1.30 (2026-08-10) — Rename: "Administration Amount/Account" → "Administration Cost"

### Changed
- Owner's client request: rename the "Administration" split bucket to "Administration Cost"
  everywhere it's shown as a label — display strings only, no field/technical name or database
  column renamed, no migration needed. Covers: `split_administration_percent`/`administration_percent`
  ("Administration Amount %"/"Administration %" → "Administration Cost %"),
  `administration_amount` ("Administration Amount" → "Administration Cost Amount"), the
  Skipped-Designation-Destination selection option label ("Administration" → "Administration Cost",
  on `investment.commission.structure`, `project.project`, `product.template`,
  `res.config.settings` — the stored value `'administration'` is unchanged), the amount-split list
  column sum label, and every user-facing chatter/status message that names the bucket
  ("100 - Company - Agency - Administration - ..." formulas, funding receipt note, skipped-designation
  adjustment note). Deliberately left unchanged: "Administration Payable Account", "Administration
  Retention Income Account", and "Administration Deduction %" — these name a specific configured GL
  account or a distinct per-commission deduction mechanism, not the investment-split bucket the
  rename request was about.

## 19.0.2.1.29 (2026-08-10) — Extra Commission: split to recipient lines, Agency deduction shown

### Changed
- **Extra Commission is no longer forced to pay the flagged employee personally.** New model
  `hr.employee.extra.commission.line` (`extra_commission_line_ids` one2many on `hr.employee`) lets an
  employee's declared `extra_commission_percent` be split across other people instead — searchable by
  name, mobile, or agent code (already supported everywhere by the existing `hr.employee.name_search`
  override; nothing new needed there). Lines are configured ONCE on the employee, reused on every future
  sale where that employee is in the referral chain — not re-entered per sale. New soft-warning status
  `extra_commission_lines_status` compares the lines' total against the employee's own declared percent,
  same non-blocking three-way message style as `designation_commission_status`/`sb_designation_status`.
  **Backward compatible, zero migration**: an employee with no recipient lines configured (the default,
  and every employee on every already-confirmed sale) keeps paying themselves directly, byte-for-byte
  identical to before — `_snapshot_commission_structure()` (investment) and the plan-side equivalent
  branch per employee on whether `extra_commission_line_ids` is set. New `source_employee_id` field on
  `investment.commission.structure` / `commission.structure.snapshot`, and
  `extra_commission_source_employee_id` on `commission.record`, freeze WHO the entitlement came from
  (audit trail) separately from `employee_id` (who actually got paid).
- **Extra Commission paid on a sale now shows as a deduction against that sale's own Agency amount** —
  informational only, no journal entry, mirroring exactly how undistributed Special Bonus already shows
  as an `sb_adjustment` row. New `investment.amount.split` type `extra_commission_adjustment`
  (unconditionally Agency, unlike the SB remainder helper's ambiguous company-or-agency routing — this
  deliberately does NOT call `_get_frozen_unsettled_routing()`), backfilled at funding time via
  `_record_extra_commission_agency_adjustment()` (same timing as the SB backfill, since `agency_amount`
  doesn't exist until `action_register_funding()`). New per-sale soft-warning field
  `extra_commission_agency_status` on `investment.record` (a new kind of check — comparing one sale's
  actual rupee amounts, not a configured percentage template — never blocks funding or confirmation).
  Installment plans have no Company/Agency/Administration split concept at all, so this part is
  Investment-only; the recipient-line splitting above applies identically to both sides.
- New test file `tests/shell/test_extra_commission_recipient_lines.py` (10 scenarios); existing
  `tests/shell/test_extra_commission.py` needed no changes — it configures no recipient lines anywhere,
  so it doubles as the backward-compatibility regression proof.

## 19.0.2.1.28 (2026-08-10) — Designation Commission Rules: hard balance block removed, soft warning only

### Changed
- **Removed the hard block that prevented saving a Designation Commission Rule line when it would
  desync a project's Commission %.** Owner's explicit instruction: "remove flag option, it is
  headache... instead of flag you will add a field... don't block them, just softwarning." Deleted
  `designation.commission.line._check_invest_rate_keeps_balance`,
  `designation.commission.rule._check_scope_change_keeps_balance`, and the
  `_check_affected_projects_still_balanced()` / `_check_commission_percent_matches_designations()`
  chain they called (all dead code now — the project/product side already never blocked on this,
  only the rule side did, and now neither does). The informational status badge
  (`designation_commission_status`) is unaffected and still shows the live comparison.
- **New "Universal / Global" total field** alongside the existing per-project effective total, on
  both `project.project` and `product.template`: `designation_commission_universal_total` (new
  `designation.commission.rule._invest_percent_total_global()` helper — sums ONLY rules with no
  project override, ignoring any project-specific rate). Both numbers now show as plain fields next
  to the informational banner ("This Project (effective)" / "Universal / Global (no override)"),
  not just buried in a sentence, so the owner can see at a glance whether a project relies on
  global rates, an override, or a mix. The status message also mentions the universal total inline
  when it differs from the effective one.

## 19.0.2.1.27 (2026-08-10) — Special Bonus redesign: per-designation rules, fully automatic

### Added
- **New `designation.sb.rule` model** (designation × project, global fallback via `find_rule`, mirroring
  `designation.commission.rule`'s pattern) — Special Bonus is now configured per designation instead of
  as one flat pool. Owner's request: "SB will be set according to designation... total SB bonus... but
  people on that designation will get equal split amount." New menu: MLM Configuration → Special Bonus
  Rules (`views/designation_sb_rule_views.xml`), plus a button on Settings next to Designation Rules.
- **Fully automatic distribution.** At confirmation, `mlm.commission.engine.generate_sb_lines()` groups
  the frozen `sb_candidate_ids` (eligibility logic — `resolve_designation_winners` — is UNCHANGED) by
  designation, resolves each designation's rate, and splits it EQUALLY among the eligible employees of
  that designation on THIS chain (last member absorbs the rounding remainder so a group's rates always
  sum exactly back to the configured rate). Manual recipient-picking is gone — `investment.sb.line` /
  `installment.plan.sb.line` are now read-only, system-computed result rows (`sb_rate`, `designation_id`,
  `sb_rule_id` frozen per line). New `investment.renewal.sb.line` model handles Year-2-onward using each
  designation's separate `sb_renewal_rate`, generated once when the renewal schedule is created.
- **Non-blocking soft-warning balance check.** The existing "Total SB Bonus %" ceiling
  (`sb_percent`/`sb_renewal_percent`, still configured on project/product, still part of the six-bucket
  100% split) is compared against the sum of configured per-designation rates via new
  `sb_designation_total`/`sb_designation_status` fields on `project.project`/`product.template` — an
  always-visible info banner exactly mirroring the existing (also non-blocking) Commission %
  vs. designation-rules banner. Owner was explicit this must never block saving, unlike Commission %'s
  hard balance constraint — Special Bonus is deliberately softer throughout.
- **Silent-zero + chatter note for unresolved designations**: an SB-eligible designation with no
  configured `designation.sb.rule` anywhere gets 0% (never blocks confirmation, even in a total-zero
  case — this asymmetry with Commission %'s hard block is intentional), and one non-blocking chatter
  note per generation pass names every such designation.

### Removed
- **`auto_special_bonus` field and mechanism**, entirely (System Settings, every project, every
  product, `_get_auto_special_bonus_enabled()`, `_auto_fill_sb_lines()` on both investment and
  installment-plan sides). Its only meaning was "auto-fill vs. leave for manual picking" — once manual
  picking no longer exists, there is no "disabled" state left to mean anything; keeping the field would
  be a dead, confusing setting. `tests/shell/test_auto_special_bonus.py` retired (renamed `.superseded`,
  every scenario asserted the removed toggle behavior).

### Notes on backward compatibility — deliberately ADDITIVE, zero migration
- **No schema rename, no migration script.** `investment.sb.line`/`installment.plan.sb.line` keep their
  old `share_percent` field exactly as-is (now optional instead of required) alongside the three new
  fields. Already-confirmed investments and in-flight installment plans (payments still due after this
  ships) are never touched — their existing rows only ever have `share_percent` set, never `sb_rate`,
  and `mlm.commission.engine.distribute_sb_pool()` now branches PER LINE: a line with `sb_rate` set pays
  `base_amount * sb_rate / 100` directly (new mechanism); a line with only `share_percent` set pays via
  the untouched OLD formula (`base_amount * legacy_pool_percent / 100 * share_percent / 100`). This was
  a deliberate choice over a column-rename-plus-data-conversion migration (which was fully designed and
  rejected) — given how much real production risk this module has already surfaced from routine deploys
  this session, an approach that cannot alter any already-confirmed payout, ever, was worth the small
  cost of two coexisting field-shapes on the same model.
- New regression test `tests/shell/test_sb_designation_rules.py` (17 scenarios) covers: `find_rule`
  fallback/override, the uniqueness constraint, uneven-split rounding, cross-designation independence,
  the unresolved-designation note, Year-1 vs. renewal rates, the installment-plan "frozen once, applied
  every payment" guarantee (proven by editing the rule between two payments), the legacy `share_percent`
  formula still producing byte-identical amounts, and all three soft-warning states.

## 19.0.2.1.26 (2026-08-09) — URGENT FIX: module upgrades silently reset default hierarchy levels

### Fixed
- **`data/investment_data.xml`'s 6 default `hr.job` records (Chairman, Managing Director, Executive
  Director, Deputy Director, Assistant Director, Marketing Manager) were re-synced with their
  hardcoded `hierarchy_level` 1-6 on EVERY module upgrade**, because the whole file was
  `noupdate="0"`. Real production incident (2026-08-09): the admin had already used "Renumber
  Hierarchy Levels" to fix duplicate levels between these 6 defaults and production's own custom
  designations (Company, Board Director, Director, Joint Director) — a routine, unrelated upgrade
  (deploying the v19.0.2.1.25 SB dropdown fix) silently reset the 6 defaults straight back to 1-6,
  recreating the exact collisions the renumbering had just fixed. No error, no warning, nothing on
  screen — just designation commission and Special Bonus splitting differently than expected on the
  next sale. Fixed two ways: (1) the 6 records moved into their own `noupdate="1"` data block so
  fresh installs never touch them again after creation; (2) since that alone doesn't protect
  databases where the module was already installed (the XML attribute only sets the INITIAL
  `ir_model_data.noupdate` flag), a new `migrations/19.0.2.1.26/post-migrate.py` explicitly flips
  the stored flag for all 6 records, once, on every database upgrading through this version.
- New regression test `tests/shell/test_default_jobs_survive_upgrade.py` (4 scenarios): confirms the
  6 defaults are frozen after migration, and that renumbering — with additional custom designations
  present, exactly like production's real shape — survives cleanly.

### Notes
- Re-deployed to the real `maryland2` production database the same day: backed up first, module
  upgraded (v19.0.2.1.25 → v19.0.2.1.26), hierarchy levels re-renumbered via the safe tool, service
  restarted and confirmed healthy. See TASKS.md for the full incident timeline.

## 19.0.2.1.25 (2026-08-09) — Special Bonus recipient dropdown now filters to eligible employees only

### Fixed
- **The Special Bonus Recipients list let the admin pick ANY employee, not just the eligible skipped
  uplines shown in "Eligible Skipped Uplines" right above it** — the `employee_id` field on
  `sb_line_ids` (both Investment and Installment Plan forms) had no domain, so an ineligible pick
  only failed at save time with a validation error, confusing about why someone "shown" couldn't be
  used. Added `domain="[('id', 'in', parent.sb_eligible_preview_ids)]"` to both forms — the dropdown
  itself now only offers eligible names, matching what the constraint already enforced server-side.

## 19.0.2.1.24 (2026-08-08) — Nearest-claim-only rule for skipped designations

### Fixed
- **`resolve_designation_winners()` let a designation "restart the search" for a winner once its nearest holder was skipped.** Real production example: on Md. Almas Ali's referral chain, Md. Rafiqul Islam (Joint Director) is rank-inverted against Jushna Islam below him and correctly becomes SB-eligible — but the OLD logic then let Md. Abdul Kadir Sikder, a second Joint Director much further up the same chain, win the normal Joint Director commission instead, simply because he wasn't the one who was rank-inverted. Owner's explicit correction: only the NEAREST occurrence of a designation should ever decide its fate. If the nearest occurrence is skipped (duplicate or rank-inversion), the designation's money should bridge straight down to the nearest real winner below it (exactly like a genuinely-missing designation already does), and EVERY occurrence of that designation — near or far — becomes Special-Bonus-eligible. It must never hop past the skip to let a distant, unrelated holder of the same title collect it.
- Verified on the real Hasnat Azam / Md. Almas Ali chain: Md. Babul Hossain (the immediate real winner below the whole skip run) now correctly absorbs his own Deputy Director (L7) **and both** the bridged Joint Director (L8, freed by Rafiqul's skip) **and** Assistant Director (L9, freed by Kasem's skip) — matching the owner's explicit "Babul Hossain will get L8 and L9" instruction. Md. Abdul Kadir Sikder moves from normal winner to Special-Bonus-eligible (now 6-way SB split instead of 5-way; pool total unchanged).
- Duplicate-skip explanation text (`investment.sb.candidate` / `installment.plan.sb.candidate` `_compute_reason`) no longer claims the nearer employee "already received it" — a nearer employee can itself have been skipped (rank-inversion), so the wording now says "already claims this designation slot in this chain", accurate either way.
- All 58 existing regression scenarios across `test_rank_inversion_sb.py`, `test_hierarchy_level_gap_stacking.py`, `test_direct_sale_designation_stacking.py`, `test_master_audit_full_lifecycle.py`, and `test_silent_zero_commission_fixes.py` re-verified with zero regressions; new `test_nearest_claim_only_skip.py` locks in the fixed behavior.

### Notes
- No schema change, no migration — a pure resolver-logic fix in `mlm.commission.engine.resolve_designation_winners()`. `seen_designations` (used by hierarchy-level-gap bridging to detect genuinely-missing designations) is now populated ONLY on an actual win, same as before — the fix is that a designation whose nearest occurrence was skipped can never enter it via a farther occurrence either.

## 19.0.2.1.23 (2026-08-06) — Silent-zero-commission guard + two repair tools

Found by restoring and auditing the **real maryland2 production database**, not by unit testing.

### Fixed
- **Investments could confirm and pay ZERO designation commission, silently, with nothing on screen to indicate it.** In production every `designation.commission.line` was configured with Scope = "Project" pointing at one project, but two investments (INV/2026/00006, INV/2026/00007) were created on a **different** project. The RULE is global so `find_rule()` still matched and the designations "won" their slots — but `get_commission_line()` resolved nothing for that project, so the frozen structure came out empty and ৳4,625 of promised commission per investment was never paid to anyone. Two live investments sat like that unnoticed. **Confirming such an investment is now BLOCKED** with an error naming the exact designations and the Scope trap. A *partial* shortfall (some designations have no rate, which can be legitimate) is not blocked — it posts a non-blocking chatter warning showing the gap in % and money.

### Added
- **"Regenerate Commission" button** on the investment form (Investment Manager only). Rebuilds ONLY the designation commission (Investment Sale + Renewal) from the current rules, for an already-confirmed investment whose structure came out empty/incomplete. Needed because `_snapshot_commission_structure()` never re-runs on a record that already has rows and the 19.0.2.1.17 backfill migration only runs once — after fixing the rates there was previously no way to make those investments pay. In-charge, Special Bonus and royalty are deliberately left untouched (they are driven by their own frozen lines), and the action refuses outright if any designation commission is already paid/withdrawn. Verified on the real data: both broken investments repaired to ৳4,250 year-1 + ৳11,000 renewal each, with in-charge/SB untouched.
- **"Renumber Hierarchy Levels" button** on the Job Positions list. Renumbers every designation serially (1, 2, 3, …) so no two share a level, preserving current rank order; level 0 ("not in the sales hierarchy") is left alone. Production had **four** duplicate pairs (Chairman/Company at 1, Managing Director/Board Director at 2, Executive Director/Director at 3, Deputy Director/Joint Director at 4), which meant levels 2-4 could never be resolved for hierarchy-level-gap bridging — that commission silently stayed unclaimed. Fixing them one at a time through the form is impossible because the uniqueness constraint rejects the level you want (it is still taken), so this does it in one atomic set-based statement. The uniqueness error message now points at this tool.

### Notes
- No schema change, no migration — pure logic + two UI actions.
- Renumbering can change **which specific person** wins a designation in a rank-inverted chain (verified on real data: Joint Director shifted from Md. Rafiqul Islam to Md. Abdul Kadir Sikder, because with correct levels Rafiqul is now himself rank-inverted relative to the Deputy Director below him). The pool total is unchanged; only the recipient moves. This is the rank-inversion rule (v19.0.2.1.21) working on correct data.

## 19.0.2.1.22 (2026-08-04) — Extra Commission

### Added
- **New "Extra Commission %" field on the Employee form** (Commission tab) — a personal, per-employee commission override, completely independent of designation/project rules. When someone sells an investment or installment product, EVERY employee in the referral upline chain is checked (not just the ones who win normal designation commission); anyone with a percentage set here receives that percentage of the sale amount as an ADDITIONAL commission, on top of whatever else they already earn.
- **Confirmed with the owner: this is a genuine additional cost, not carved from the existing 100% split** (Company/Agency/Administration/Commission/In-charge/SB) — total payout on a sale can now exceed 100% of the investment amount when Extra Commission applies. It's a separate `commission.record` (type "Extra Commission", stream "Extra Commission") alongside whatever normal commission the same employee earns.
- **Scope is a per-employee choice**: "Initial Sale Only" (paid once, same time as the normal Investment Sale / Booking-Down-Installment commission — the default) or "Every Renewal/Royalty Year" (repeats every year for the life of the investment, same rate). Installment Plans have no renewal concept, so scope only matters on the Investment side; on plans, Extra Commission applies once per active payment-type stream (Booking/Down/Installment), same as normal designation commission already does.
- Frozen at confirmation exactly like every other commission source in this module ("paid as sold") — a later change to an employee's Extra Commission % never rewrites an already-confirmed investment or plan's payout.
- New `investment.commission.structure.is_extra_commission` / `installment.plan.commission.structure.is_extra_commission` fields distinguish these frozen rows from designation-based ones.

## 19.0.2.1.21 (2026-08-04) — Rank-inversion Special Bonus

### Added
- **New Special Bonus eligibility reason: rank inversion.** Real production example: Kasem Sikder (Assistant Director) is the actual upline/manager of several Deputy Directors — but by hierarchy_level, Assistant Director is numerically MORE JUNIOR than Deputy Director. His title doesn't reflect real seniority over the people he manages here, so he no longer wins his own designation's commission the normal way — he becomes Special-Bonus-eligible instead, exactly like the existing "duplicate designation" skip. His designation is freed up so hierarchy-level-gap bridging (v19.0.2.1.18) can fold it onto whoever the properly-ranked senior winner turns out to be further down the chain (Babul, the nearest Deputy Director in the example) — on top of the Joint Director share he was already bridging. This is safe because Special Bonus is paid from a completely SEPARATE pool (carved from Company) — the Commission % pool's Assistant Director share goes to Babul once, Kasem's compensation for being in the chain comes from the SB pool, so nothing is ever paid twice for the same money.
- `investment.sb.candidate` / `installment.plan.sb.candidate` gained a `reason_type` field (Duplicate Designation / Rank Inversion) so the admin can see exactly why someone is SB-eligible, with a tailored explanation for each.
- New shared `mlm.commission.engine.resolve_designation_winners()` — single source of truth for "who wins their own designation slot in this chain", now used consistently by SB eligibility, the frozen commission snapshot, and the renewal-pool guard on both Investment and Installment Plan sides (previously each had its own separate, slightly-diverging implementation of the nearest-wins dedup).
- Applies uniformly everywhere the existing duplicate-designation skip already applied — Investment Sale, Investment Renewal, and Installment Plan sales.

### Fixed
- `investment.record._validate_renewal_commission_structure()`'s Year-1-pool guard now sums renewal amounts from ACTUAL winners only (via the shared resolver) instead of every upline occurrence regardless of duplicate/inversion status — more precise, never under- or over-estimates the real payout.

## 19.0.2.1.20 (2026-08-04) — URGENT FIX: hierarchy_level constraint blocked module upgrades

### Fixed
- **`hr.job._check_hierarchy_level_unique` (added in v19.0.2.1.18) could permanently block a module upgrade** on any server that already had a job position sharing a hierarchy level with one of this module's own default designations (e.g. a manually-created "Company" job at level 1, colliding with the module's built-in "Chairman" at level 1 — confirmed on the real production server). Root cause: `data/investment_data.xml` re-syncs its default designations on **every** upgrade (`noupdate="0"`), and that resync write was itself tripping the brand-new uniqueness constraint — so the constraint's own module data caused the exact failure it was trying to warn the admin about, with no way to fix it (the upgrade wouldn't even complete far enough to reach the migration that flags duplicates). Fixed by skipping the constraint entirely while `env.registry.ready` is False (module install/upgrade in progress) — it still fully applies to live admin edits via the UI/API afterward, unchanged.
- New regression test `tests/shell/test_hierarchy_level_constraint_upgrade_safe.py` locks in both halves of this: a write during "load" is never blocked, and a live edit right after is still correctly blocked.
- No schema change, no migration needed — pure logic fix.

## 19.0.2.1.19 (2026-08-04) — Skipped Designation Destination setting

### Added
- **New "Skipped Designation Destination" setting** (Settings > Installment Management, project/product override — same pattern as every other split setting): controls where a stacked (v19.0.2.1.17) or hierarchy-level-gap-bridged (v19.0.2.1.18) designation's commission goes when nobody occupies that rank in a sale's actual referral chain. Default **"The Employee Who Bridges The Gap"** keeps the exact prior behavior (no change for anyone who doesn't touch this setting). The admin can instead route it to **Company**, **Administration**, or **Agency** — the bridging employee then earns only their own designation's rate, and the skipped/bridged amount is recorded on the Amount Splits page instead (no journal entry — no cash moves; the chosen bucket simply keeps commission that would otherwise have been paid out, same rationale as the existing renewal-year company savings and Special Bonus unsettled adjustments).
- Applies to both Year 1 and every renewal year (recorded at the same funding/renewal-distribution timing as the existing SB/company-saving adjustments) for Investments. Installment Plans have no upfront Company/Agency/Administration split to route into, so there "not Employee" simply means that commission is never created — it stays as ordinary company revenue, exactly as it already implicitly does today.
- New `investment.commission.structure.destination` field (Employee/Company/Administration/Agency); `employee_id` is now empty on a row when destination isn't Employee, with a constraint keeping it required whenever destination IS Employee.
- New `investment.amount.split` split type **"Skipped Designation Adjustment"**, reusing the existing company_amount/administration_amount/agency_amount fields — visible right alongside the existing Renewal-Year and SB Unsettled adjustments.
- New `mlm.commission.engine._get_renewal_diverted_amounts()` helper recomputes a renewal year's diverted amount from the frozen structure (diverted rows create no commission.record to recover it from later, unlike the company-savings calculation which reads actual paid commissions).

## 19.0.2.1.18 (2026-08-03) — Hierarchy-level-gap commission stacking

### Added
- **New `hr.job.hierarchy_level` uniqueness rule**: each level (1 = most senior) must now map to exactly one designation per company (0, "not in the sales hierarchy", stays exempt — many jobs can share it). Enforced going forward on create/write only — never retroactively blocks existing data, so an upgrade with duplicate levels already configured cannot fail.
- **Hierarchy-level-gap commission stacking**: when two employees directly linked by an immediate-manager relationship (`parent_id`) in a sale's actual referral chain have a hierarchy-level gap bigger than 1, the rank(s) numerically between them have nobody occupying that exact link. That commission is now folded onto the senior party who directly bridges the gap, on top of their own normal commission. Example (the owner's, from a real production org chart): a Deputy Director (level 4) reports straight to the Chairman (level 1) — Managing Director (level 2) and Executive Director (level 3) are skipped entirely. The Chairman now earns his own rate **plus** both skipped ranks' rates, since nobody at those ranks took part in this particular sale.
- A skipped rank only stacks when it resolves to **exactly one** designation at that level — an unconfigured level (0 designations) or an ambiguous one (still-duplicate levels, not yet fixed) is silently left unresolved rather than guessed. Bounded the same way as v19.0.2.1.17's stacking: the pool total never exceeds the project's configured Commission % (sum of every designation's rate for that project) — this only re-routes unclaimed money.
- Applies to Investment Sale, Investment Renewal (Year 2+, validated against the Year-1 pool), and Installment Plan direct sales — same scope as v19.0.2.1.17.
- New chatter message on confirmation names exactly which rank(s) were bridged and by whom.
- New shared helper `mlm.commission.engine._resolve_missing_designation_lines()` (refactored out of the v19.0.2.1.17 stacking code) plus `_get_level_gap_bridges()` / `get_level_gap_stacked_lines()`.

### Fixed / Migration
- **`migrations/19.0.2.1.18/post-migrate.py`**: scans for job positions that already share a `hierarchy_level` (real production data has at least 4 such pairs — e.g. "Chairman"/"Company" both at level 1) and creates a To-Do activity on each one, visible in the normal Odoo UI, so the admin knows exactly which levels to renumber before the new stacking feature can resolve them. Informational only — never blocks the upgrade, never changes data, safe to re-run (idempotent per job/level pair).

## 19.0.2.1.17 (2026-08-03) — Direct-sale designation stacking

### Added
- **When a senior employee personally closes a sale that a junior team member under them would normally have made, the junior designation's slice of the Commission % pool is now folded onto the direct seller instead of going unclaimed.** Example: a Deputy Director whose own downline is two Marketing Managers refers/sells an investment herself — nobody at the Marketing Manager rank actually took part in this specific referral chain, so previously that designation's configured rate (e.g. 3%) was never paid to anyone. Now the direct seller's own commission (e.g. Deputy Director's 2%) is stacked with every **unique** designation found anywhere in their org downline that is genuinely absent from that sale's actual referral chain (recursive walk, deduplicated) — she now earns 5% total (2% own + 3% stacked), and the total paid out never exceeds the project's configured Commission % pool (the pool is already defined as the sum of every designation's rate for that project, so this only re-routes money that would otherwise be unclaimed, never inflates it).
- A designation already present anywhere in the actual referral chain (paid normally, or skipped as an SB-eligible duplicate) is **never** stacked a second time — only genuinely missing ranks are folded in.
- Applies to **Investment Sale** commission, **Investment Renewal (Year 2+)** commission (the frozen Year-2-onward rate stacks the same way, validated against the Year-1 pool so it can never overrun it), and **Installment Plan** direct sales (Booking/Down Payment/Installment).
- New chatter message on confirmation explains exactly which downline designation(s) were folded onto the direct seller and why.
- New shared helpers `mlm.commission.engine._get_downline_designations()` / `_get_stackable_designation_lines()`, used by both `investment.record._snapshot_commission_structure()` and `installment.plan._snapshot_commission_structure()`. No new fields or database columns for the stacking feature itself.

### Fixed / Migration
- **`migrations/19.0.2.1.17/post-migrate.py`**: backfills Investment Sale + Renewal designation commission for any already-confirmed investment whose frozen "Commission Structure" came out completely empty because the designation commission rules had no rate configured at confirmation time (the exact bug the owner found in production — an investment referred directly by a Deputy Director never generated her commission at all). Only touches investments with ZERO existing designation commission (never re-processes a normal investment); if the missing rates are still not configured at upgrade time, that investment is left untouched (no crash, no fake data) — **fix the designation commission rates BEFORE upgrading** on a server hitting this symptom, since the migration only runs once. Does not cover Installment Plans (different, per-payment commission lifecycle — flagged as a manual follow-up in TODO.md if the same symptom ever shows up there).

## 19.0.2.1.16 (2026-08-02) — Agency Deduction rename + Special Bonus dedicated records

### Changed
- The 12.5% commission deduction — "Commission Deduction %" / "Commission Retention Income Account" — is now displayed as **"Agency Deduction %"** / **"Agency Retention Income Account"** everywhere in the UI: Settings, project/product Amount Split, commission record fields, withdrawal invoice line text, error messages. **Display labels only** — the underlying field name (`commission_deduction_percent`), `config_parameter` key, and all money/calculation logic are completely unchanged. The existing "Commission Retention Income" account is renamed in place (migration) to "Agency Retention Income" — same account, same balance, same journal entries, new name.

### Added
- **Special Bonus now has the same dedicated records treatment In-charge already had**: new "Special Bonus" menu items (Investments and Commissions menus) listing every SB `commission.record`, split by Investment/Installment source — and a new **Special Bonus Report** wizard (date range, optional employee/project filter) downloadable as **PDF or Excel**, mirroring the existing In-charge Report wizard exactly.
- Confirmed via audit (per the owner's question): In-charge records — already fully implemented (dedicated menus + PDF/Excel wizard, pre-existing). Special Bonus records — **was missing, now built**. Company money — already fully covered by the existing **Amount Splits** page + its own PDF/Excel wizard (shows Company/Agency/Administration/Commission/In-charge/SB per investment); no separate build needed there.

## 19.0.2.1.15 (2026-08-02) — Auto Special Bonus

### Added
- New **Auto Special Bonus** toggle (default **ON**, system-wide, project/product overridable — same override pattern as everywhere else). When on, employees eligible for Special Bonus (skipped same-designation uplines) are **automatically added as SB recipients** with an **equal share each**, splitting 100% of the SB pool evenly — no more requiring the admin to hand-pick every recipient line.
- Auto-fill happens live on the draft form (as soon as the referrer/sales-rep and project are set — same "Referred By" trigger that determines eligibility) so the admin sees and can still edit or remove the auto-filled lines before confirming, AND again as a safety net at confirm time for any path that bypassed the form (API/import/script).
- **Never overwrites lines the admin has already touched** — if even one SB line exists (added or left over after a removal), auto-fill is a complete no-op. Manual curation always wins.
- Settings > Installment Management gained an "Auto Special Bonus" toggle; project/product Amount Split sections gained an "Auto Special Bonus" override (Use System Default / Enabled / Disabled) next to the existing Special Bonus % fields.

## 19.0.2.1.14 (2026-08-02) — Administration Account

### Added
- New **Administration Account** — a 6th bucket in the investment funding split: **Company + Agency + Administration + Commission + In-charge + Special Bonus = 100%**. Configured per project/product (`split_administration_percent`, project overrides product, same pattern as Agency), posted to its own **Administration Payable** account at funding — reclassified out of the main Investment Liability in the SAME funding journal entry, at the same moment as funding (not a separate manual step).
- New uniform **Administration Deduction %** on commission payouts — applies to **installment AND investment** commissions alike, same mechanism as the existing Company Commission Deduction: project overrides product overrides system default, frozen per `commission.record` the moment it's earned, posted to its own **Administration Retention Income** account as a separate invoice line at withdrawal payout (and at balance-adjustment debit recovery).
- Both new percentages **default to 0%** everywhere — no existing funded investment or already-earned commission changes value. Administration only applies where an admin explicitly configures a % going forward.
- Two new accounts auto-provisioned on upgrade (same zero-configuration bootstrap as every other account in this module): **Administration Payable** (liability) and **Administration Retention Income** (income). Settings > Installment Management gained an "Administration Deduction" section and an Administration Payable field next to Agency Payable.

### Changed
- `investment.amount.split` gained `administration_percent`/`administration_amount`; the Amount Split list, form, and pivot views show them.
- `commission.record` gained `administration_deduction_percent`/`administration_deduction_amount`; `net_amount` now subtracts both the Company deduction AND the Administration deduction.
- Commission split/proration logic (partial withdrawal splits, balance-adjustment debit recovery) updated to carry the Administration deduction through consistently, same rounding policy as the existing Company deduction (per-record rounding, a few cents of drift possible on large batches — documented, unchanged policy).

## 19.0.2.1.13 (2026-07-25) — List-view search bar now actually matches mobile/email/Agent ID

### Fixed
- **Root-cause fix**: the v19.0.2.1.11/.12 search widening only worked in the Many2one picker dropdown (e.g. while typing in the "Referred By" field on a form). The **list-view search bar** (Investments list, Installment Plans list) uses a different code path — a plain `ilike` domain on a relational field is optimized by the ORM straight to `display_name`, which never calls the widened `name_search`. So typing a mobile number into the search bar's "Referrer"/"Customer" facet silently matched nothing. Confirmed by direct domain-search reproduction before fixing.

### Added
- New search-only fields — `referrer_contact_search` / `investor_contact_search` on `investment.record`, `referrer_contact_search` / `customer_contact_search` on `installment.plan` — each backed by a custom `search()` method that reuses the already-widened `hr.employee.name_search` / `res.partner.name_search` to build a real domain. These appear as extra facets in the search bar ("Referrer Mobile/Email/Agent ID", "Investor Mobile/Email/Agent ID", etc.) alongside the existing name-only fields.
- **Investments list previously had no dedicated search view at all** (relied on Odoo's bare auto-generated one, name-only). Added `view_investment_record_search` with Investor/Referrer/Product/Project fields, the new contact-search facets, state filters, and group-bys — wired onto `action_investment_record` via `search_view_id`.
- Installment Plan search view gained the two new contact-search facets alongside its existing `partner_id`/`employee_id` fields.

### Notes
- This is the fix that actually delivers "search by mobile/email/agent ID everywhere" for list browsing, not just record creation. The Many2one-picker-only search from v19.0.2.1.11/.12 is now a special case of this — both paths work.

## 19.0.2.1.12 (2026-07-25) — Customer search by agent + referral upline display

### Added
- Customer picker (anywhere `res.partner` is selected) now also matches a customer via their **referring agent's** mobile phone, work phone, or Agent ID — e.g. typing an agent's mobile finds every investor/customer that agent brought in. Additive only; never narrows the normal name/phone/email match; respects the Agent ID field's existing HR-group restriction (no `AccessError` for ordinary sales users).
- New **Referral Upline** display on both Investment and Installment Plan forms: an inline arrow chain (`Employee → Manager → Director...`) shown right under "Referred By"/"Sales Representative" as soon as one is picked, plus a full **Referral Hierarchy** tab (name, designation, mobile, email) listing the same chain as a table. Computed live from the current org chart — informational only, not frozen/stored.

### Notes
- The employee-search widening shipped in v19.0.2.1.11 is a model-level `hr.employee.name_search` override, so it already applies everywhere an employee is picked (org chart, HR search, any module) — no further change needed for that part of this request.

## 19.0.2.1.11 (2026-07-25) — Referral search + PDF agreements

### Added
- "Referred By" (investment) and "Sales Representative" (installment plan) employee pickers now also match on mobile phone, work phone, work/private email, and — when `employee_information_a2z` is installed — the legacy **Agent ID**. Falls back to name-only search when that module isn't installed; never narrows existing results.
- New **Investment Plan** PDF report (Print button on the investment form): investor details, investment/royalty summary, full royalty schedule, notes, and investor + authorized-representative signature blocks — mirrors the existing Installment Plan report.

### Notes
- Agent ID search respects the field's existing `hr.group_hr_user` restriction — a non-HR user searching still finds employees by name/phone/email, just not by Agent ID (no `AccessError`).

## 19.0.2.1.10 (2026-07-23) — Precision-safe rates and project unsettled routing

### Added
- Added project-level **Unsettled Amount Destination** and **Unsettled Agency Partner** fields for real-estate/investment projects.
- Global Settings now act only as defaults for newly created projects; each project can independently route undistributed Special Bonus and unassigned In-charge pools to Company or Agency.
- The selected project routing is copied and frozen on every investment at confirmation, so later global or project edits do not change existing contracts.
- Special Bonus unsettled adjustment rows now record the frozen destination and agency partner for audit.

### Changed
- In-charge pool auto-routing and Special Bonus remainder routing now use the frozen investment snapshot instead of reading live global settings at funding time.
- Commission, royalty, in-charge, Special Bonus, and related percentage comparisons/rounding now use the administrator-configured **Commission Rate** Decimal Accuracy instead of hard-coded two-decimal tolerances.
- Monetary share distribution uses the investment/payment currency's rounding, keeping rate precision independent from accounting amount precision.

### Migration
- Existing projects and investments are backfilled from the current global unsettled destination during upgrade.
- An invalid legacy configuration of Agency without a valid partner is safely repaired to Company.

## 19.0.2.1.9 (2026-07-23) — Reusable Royalty Rate presets

### Added
- New **Investments → Royalty Rates** master list, managed only by Investment Administrators.
- Each preset stores royalty interval, interval unit, tenure, tenure unit, royalty type, annual percentage or fixed amount per interval, company, and expected payment count.
- New **Royalty Rate** selector on draft investments. Selecting a preset copies its values immediately.

### Changed
- Investment Users and Managers may adjust the copied royalty interval, tenure, percentage, or fixed amount on their own draft investment.
- Per-investment changes do not modify the administrator's master preset.
- Confirmation preserves and freezes the final draft royalty rule before generating the schedule.
- Percentage royalties remain annual rates and are automatically prorated by interval; fixed royalties apply once per interval.

## 19.0.2.1.8 (2026-07-23) — Zero-configuration accounting bootstrap

### Added / Changed
- Installation and every versioned upgrade now create or repair all required accounting journals, accounts, and Settings values automatically.
- Added dedicated **Commission Withdrawals** (purchase), **Investment Receipts** (cash), **Royalty Payments** (cash), and **Employee Balance Adjustments** (general) journals when missing.
- Automatically configures Commission Expense, Commission Purchase Journal, investment/royalty accounts and journals, commission-retention income, investor royalty payable, in-charge/employee/agency payable accounts, and employee balance-adjustment accounts.
- The setup is idempotent: valid administrator-selected values are preserved; only empty, deleted, or missing defaults are repaired.
- Replaced the single-account repair button with **Create / Repair Accounting Defaults**, which repairs the full accounting configuration for the current company.

### Fixed
- Commission Expense could be created while the related Settings field remained blank.
- Commission Purchase Journal had no automatic default.
- Existing account detection incorrectly searched the numeric account code for the word “commission”; it now matches the account name correctly.

## 19.0.2.1.7 (2026-07-22) — CRITICAL FIX: Settings page RPC_ERROR

### Fixed — every Settings > Installment Management page load crashed
Reported by Pritom in production: opening Settings raised
`RPC_ERROR: Exception: Field res.config.settings.default_agency_partner_id
without attribute 'default_model'`, breaking the ENTIRE settings screen (not
just the new Unsettled Amount Destination section).

Root cause: `res.config.settings` treats any field whose name starts with
`default_` as a special, unrelated built-in feature — "set a per-model
default value" (see `res/addons/base/models/res_config.py
_get_classified_fields`) — which requires a `default_model` attribute that
has nothing to do with `config_parameter=`. `default_agency_partner_id`
(added in v19.0.2.1.5 for the Unsettled Amount Destination feature)
collided with that reserved prefix and crashed the classification pass for
the WHOLE settings model, not just that one field.

Fix: renamed the field (and its `config_parameter` key) to
`unsettled_agency_partner_id` on `res.config.settings`, the view, and the
one place in code that reads it (`investment.incharge.pool
._auto_route_default`). Migration carries forward any value already saved
under the old config_parameter key. Verified directly: reproduced the exact
`default_get`/`onchange` call chain from the production traceback against a
scratch DB and confirmed it now succeeds — not just "upgrade ran clean."
Full regression: 141 scenarios across 8 suites, all green (checked for any
OTHER field on this model starting with `default_` — none found).

## 19.0.2.1.6 (2026-07-22) — Installment/Investment permission split + Royalty rate gating

### New — Independent Installment and Investment access levels
Owner: an employee's Installment access level and Investment access level
should be settable independently (e.g. Installment Manager but only
Investment User) — previously ONE group (`group_installment_manager`, and its
parent `group_installment_user`) gated every manager/user action on BOTH
sides. Two independent axes now exist, each with a User → Manager →
Administrator hierarchy, shown as separate per-app selectors on the Users form
(Settings > Users):

- **Installment**: `group_installment_user` / `_manager` / `_admin` (new
  Admin tier — implies Manager, no additional restricted capability yet;
  present for structural symmetry).
- **Investment**: `group_investment_user` / `_manager` / `_admin` (all new).
  Manager keeps every action that used to require the old shared manager
  group (post royalty early, terminate/reset investments, in-charge pool
  allocation, funding, transfer approve/reject, royalty withdrawal pay,
  First-Period Extra % approval) — nothing an existing manager could do
  yesterday stops working. Administrator adds exactly one new thing: see and
  set the Royalty Type / Royalty Percent / Fixed Royalty Amount.
- Every investment-specific `has_group()` check (11 call sites), every
  investment-only ACL row (`ir.model.access.csv`), the `investment.transfer`
  record rules, and every investment-specific view `groups=` attribute now
  check the new Investment groups instead of the old Installment ones. Seven
  genuinely shared call sites (commission.record/withdrawal/balance
  adjustment, commission.dashboard bulk actions, the combined Help page, the
  dashboard PDF download) now accept EITHER Installment Manager/User OR
  Investment Manager/User.
- **Migration** (owner's explicit choice): every user currently in
  Installment Manager also gets Investment Manager; every plain Installment
  User also gets Investment User. Nobody's access changes on upgrade — narrow
  specific people down afterward via Settings > Users. Nobody is auto-granted
  Investment Administrator (the new royalty-rate tier); assign it explicitly
  to whoever should see/set those rates.
- Gotcha hit during implementation: this Odoo build's `res.groups` does not
  have a `category_id` field directly — groups link to a `res.groups.privilege`
  (which itself carries `category_id`). Using `category_id` straight on a
  `res.groups` record raises `ValueError: Invalid field 'category_id' in
  'res.groups'` at upgrade with a misleadingly silent exit code 255 and zero
  stdout/stderr (all output goes to the configured logfile, not the console).

### New — Royalty Type / Royalty Percent / Fixed Royalty Amount: Investment Administrator only
Owner: "normal user can not see royalty amount that a investor gets... only
admin can [set it]... he can change royalty tenure and interval" (which stay
open to Investment User/Manager, unrestricted).

- The three rate fields are now hidden from the investment form, and from the
  product/project preset forms, for anyone below Investment Administrator
  (`groups="installment_management.group_investment_admin"` — a normal
  user/manager literally cannot see the field, not just readonly).
- Server-side defense in depth (`_check_royalty_rate_authorized` on
  `investment.record`, `product.template`, and `project.project` — gating the
  product/project preset too closes the bypass where a non-admin edits the
  underlying product/project instead of the investment directly): blocks a
  non-admin `write()`/`create()` from setting a non-zero Royalty Percent or
  Fixed Royalty Amount. On CREATE only, a bare `royalty_type` with no rate is
  exempt (the field's own Python `default='percent'` is silently injected
  into every create() call by the ORM regardless of the caller's intent — a
  real gotcha, not a security decision); on WRITE this exemption does NOT
  apply, so a non-admin flipping `royalty_type` alone (which would silently
  activate a pre-existing `fixed_royalty_amount` without ever touching a
  number) is still blocked.
- Royalty Tenure/Interval and the legacy `royalty.config` embedded list on
  the project form are unaffected by this change (Tenure/Interval stay open
  per the owner's explicit instruction; the legacy list was additionally
  gated to Admin for consistency since it shows the same kind of rate data).
- New `test_permission_split.py` (10/10): axes are independent; a
  Manager-only user cannot set a real rate but an ordinary product create
  with no rate at all is never blocked; Admin can set it; a Manager cannot
  flip `royalty_type` alone via write(); same protections on project and on
  the investment record directly; tenure/interval remain open to Manager.
  Full regression clean: master 28/28, SB 27/27, royalty 26/26, followup
  15/15, QA 13/13, balance 13/13, unsettled-destination 9/9 (141 scenarios
  total).

## 19.0.2.1.5 (2026-07-20) — Non-blocking designation status + Unsettled Amount Destination

### Changed — designation-rule-vs-Commission% mismatch no longer blocks Project/Product save
Owner: setting up a project/product shouldn't be blocked by a different screen's
state (the designation commission rules) — set the project's split first, then
align rules to match. The two-way validation that made BOTH sides block each
other was confusing and forced a specific edit order.

- `product.template._check_amount_split_percents` / `project.project._check_amount_split_percents`
  no longer call `_check_commission_percent_matches_designations()`. Saving a
  project/product now only enforces its OWN 5-bucket total = 100 (Company +
  Agency + Commission + In-charge + SB); it never blocks because designation
  rules elsewhere haven't caught up yet.
- The match is still enforced — moved entirely to the OTHER side: editing a
  **designation commission rule line** that would desync an affected
  project/product's Commission % is still blocked
  (`designation_commission_line._check_invest_rate_keeps_balance`, unchanged).
  So the intended flow now works exactly as described: configure the
  project/product split first (Commission auto-computes), THEN set up
  designation rules to match — and once they match, editing a rule that would
  break that match is still caught immediately.
- New **informational, non-blocking** display on both forms:
  `designation_commission_status` shows the live designation-rules total vs.
  Commission %, and whether it's below, above, or matching — with a
  recommended adjustment — as a plain info alert, never a save-blocker.

### New — Unsettled Amount Destination (Settings > Installment Management)
Client-requested: when pool money is left unassigned (blank In-charge
recipient, undistributed Special Bonus shares), the admin chooses where it
goes — Company (default) or Agency — instead of it always defaulting to
Company silently.

- New setting `unsettled_amount_destination` (Company/Agency, default
  Company) + `default_agency_partner_id` (required only when Agency is
  chosen, used to post a valid partner-tagged accounting entry).
- **Special Bonus**: the undistributed part of the pool (recipients selected
  for less than 100%, or none) now routes to Company or Agency per the
  setting (`_record_sb_company_remainder`, the `sb_adjustment` split's
  `company_amount` or `agency_amount`).
- **In-charge (no recipient selected)**: the reserved pool is no longer left
  sitting "Open" awaiting manual allocation — at funding, it now
  auto-allocates and auto-posts the FULL balance to the configured default
  destination immediately (`investment.incharge.pool._auto_route_default`,
  reusing the existing Unallocated Pool's accounting infrastructure — Company
  needs no partner, Agency requires the Default Agency Partner setting, and
  raises a clear error if that's missing). The Pool + Allocation records still
  exist for audit history; they just don't sit idle waiting for a human
  anymore. Manual allocation (`action_post`, permission-gated) is unchanged
  for any case still needing it.
- New `test_unsettled_amount_destination.py` (9/9): default is Company;
  switching to Agency routes SB leftover correctly; In-charge auto-routing to
  Agency without a configured partner is blocked with a clear message;
  configuring the partner makes it auto-allocate + auto-post; switching back
  to Company auto-allocates with no partner needed; the new informational
  (non-blocking) designation-mismatch status.
- `master_test.py`'s split-guard scenarios rewritten for the new one-way
  design (28/28): editing Company alone on a project never blocks anymore
  (Commission self-rebalances, shown only as an informational mismatch);
  editing a **designation rule line** that would desync the project is still
  blocked. Full regression clean: SB 27/27, royalty 26/26, followup 15/15, QA
  13/13, balance 13/13 (131 scenarios total).

## 19.0.2.1.4 (2026-07-20) — Commission % is now a REAL computed field (critical fix)

### Fixed — Commission % looked right on screen but didn't save (real user bug)
Reported by the owner: a project ("Project Alpha") with Company 82 + Agency 6 +
In-charge 1 + Special Bonus 1 showed "Commission Amount %: 10.00" on the form
(matching the designation rules, which summed to exactly 10) — but clicking
Save raised "must total 100% (currently 90.0%)". The 10% Commission never
actually reached the database.

Root cause: v19.0.2.1.2/.3 made Commission % a **plain field only updated by
an `onchange`**, marked readonly in the view. Onchange-computed values on a
readonly field are not reliably included in the web client's save payload —
they render correctly but can silently fail to persist. This is a fragile
pattern in general, and it was failing for real users.

**Fix**: `split_commission_percent` on both `product.template` and
`project.project` is now a genuine `compute=` field with `store=True`
(`_compute_split_commission_percent`, `@api.depends` on Company/Agency/
In-charge/Special Bonus). The ORM recomputes it automatically on **every**
create/write — through the form, a script, an import, XML-RPC, anywhere —
with no dependency on onchange or view state. The `_onchange_autofill_commission`
methods were removed; they're now dead code the compute replaces entirely.

- One side effect, by design: changing Company/Agency/In-charge/SB now ALWAYS
  keeps the split at exactly 100 (Commission silently rebalances). The only
  way to still get a blocking "must total 100%" error is if the other four
  buckets alone exceed 100 (Commission floors at 0). The **separate**,
  still-blocking check is designation rates vs. the (now always-correct)
  Commission % — that's the one admins actually need to align, exactly as
  before.
- `test_special_bonus.py` gained a direct regression reproducing the reported
  bug (Project Alpha: 82+6+in-charge 1+SB 1 → Commission auto-computes to 10,
  total exactly 100) — 27/27. `master_test.py`'s split-guard scenarios were
  updated to reflect the new self-rebalancing behavior (still catches the
  genuine remaining failure modes) — 28/28. Full regression clean (26/15/13/13
  on the other suites).

## 19.0.2.1.3 (2026-07-20) — Special Bonus % back on Project/Product as a default

### Changed — owner reversed course: SB config lives on Project/Product again
Owner: SB must be part of the 100% equation *at config time* too (not only at
the sale), placed right below the In-charge field. So `split_special_bonus_percent`
and `renewal_special_bonus_percent` are back on `product.template` and
`project.project` (project overrides product), directly under the In-charge group.

- **Commission % auto-fill formula is now the full one**:
  `Commission = 100 − Company − Agency − In-charge − Special Bonus` (still
  read-only, still auto-computed — v19.0.2.1.2's partial formula is superseded).
- **The config SB % is a DEFAULT, not a fixed value.** It pre-fills onto every
  new investment/plan (`_onchange_product_id` / `_onchange_prefill_sb_percent`)
  the moment a product/project is picked, and the admin can still adjust it
  per sale on the Special Bonus tab — matching how In-charge already behaves.
- **Company absorbs the sale-time SB difference.** If the admin leaves SB at
  the config default, Company is unchanged. If they raise or lower SB on a
  specific sale, Company absorbs exactly that difference, so
  `Company + Agency + Commission + In-charge + SB` is still always exactly 100
  for that sale (`_get_amount_split_percents`: `company += config_sb - sale_sb`).
- Validation message restored to include Special Bonus in the 100% total.
- `test_special_bonus.py` extended to 26 scenarios (+5: project auto-fill
  formula, investment/plan pre-fill from config, no-override parity, sale-time
  override absorption). Full regression green (master 27/27, royalty 26/26,
  balance 13/13, follow-up 15/15, QA 13/13).

## 19.0.2.1.2 (2026-07-20) — Commission % auto-fills as the remainder

### Fixed — stale "Special Bonus" in the split validation + Commission % auto-fill
- After SB was moved off product/project, the split-total error message still
  said "Company + Agency + Commission + In-charge + **Special Bonus** must total
  100%", and admins were left 1% short with no SB field to fill it. The message
  now reads "Company + Agency + Commission + In-charge must total 100% (Special
  Bonus is entered on the sale and carved from Company)". The `special_bonus`
  argument was dropped from `_validate_split_percents`.
- **Commission % now auto-fills as the remainder**: on product and project,
  entering Company / Agency / In-charge sets Commission % = 100 − Company −
  Agency − In-charge automatically (read-only in the form). So the split always
  totals 100 and the admin never gets stuck. The designation commission rates
  must then add up to this Commission % (settable per project/product via the
  Scope column on each rate line). Owner's formula, enforced:
  `Commission = 100 − (Company + Agency + In-charge)`; at the sale SB carves
  from Company, keeping the full 5-way total at exactly 100.

## 19.0.2.1.1 (2026-07-20) — SB entered per sale + installment-plan SB

### Changed — Special Bonus is entered on the SALE, not on product/project
Owner: "SB will not be connected in project or product like in-charge — the
admin gives it when selling." So the Special Bonus percentage is no longer
configured on product/project; it is entered directly on the record at sale:

- Investment: `sb_percent` (Year 1) + `sb_renewal_percent` (Year 2 onward) on
  the investment form, editable in draft. The SB pool is **carved from the
  company amount**, so the split still totals EXACTLY 100 —
  `company + agency + commission + in-charge + SB = 100`, never less or more
  (owner's invariant). The undistributed part of the pool and the renewal-year
  differences flow to the company account (the "next year" exceptions).
- The `split_special_bonus_percent` / `renewal_special_bonus_percent` fields
  were removed from product & project; the product/project 100% equation is
  back to `company + agency + commission + in-charge = 100`.
- Confirm-time guard: SB % cannot exceed the company share it is carved from.

### New — Special Bonus on installment plans
The same feature now works on the installment-plan page:

- `sb_percent` entered on the plan; nearest-per-designation dedup on the plan's
  commission snapshot (only the closest upline per designation is paid, the
  farther same-designation upline is skipped) with the skipped uplines frozen
  as `installment.plan.sb.candidate`.
- Per-payment distribution (mirrors plan in-charge): every collected payment
  carves an SB pool of `sb_percent` of the payment and shares it among the
  selected skipped uplines; the undistributed part stays with the company (the
  company residual). SB is generated and approved with each collected payment,
  like in-charge. New `installment.plan.sb.line`, a Special Bonus tab on the
  plan form.
- Shell suite `test_special_bonus.py` extended to 21 scenarios (investment +
  plan). master 27/27, royalty 26/26 (no regression).

## 19.0.2.1.0 (2026-07-20) — Special Bonus (SB) activated [investment side]

### New — nearest-per-designation normal commission + Special Bonus pool
Owner activated the long-parked Special Bonus, with the full-fidelity rule set:

- **Normal commission now pays only the NEAREST employee per designation.**
  When the seller's upline chain holds two people of the same designation, only
  the closest one receives that designation's commission; the farther one is
  SKIPPED. This closes the pool-overrun (duplicate designations were all being
  paid) and is the foundation the SB eligibility rests on. Applied at the frozen
  snapshot, so it is "paid as sold" — existing confirmed investments are
  untouched; only newly confirmed ones use the deduped cascade.
- **Skipped uplines become the SB-eligible pool**, frozen at confirmation as
  `investment.sb.candidate` (who, their designation, and the "blocker" who took
  the slot). Live-previewed in draft from the current hierarchy.
- **SB behaves like In-charge:** a Year-1 rate + a Year-2-onward renewal rate on
  product/project (`split_special_bonus_percent` / `renewal_special_bonus_percent`,
  project overrides product), a per-record recipient list with shares, frozen at
  confirmation. Shares may total UP TO 100% of the SB pool — any undistributed
  remainder is retained by the company (recorded as an `sb_adjustment` amount
  split per year, no journal entry since no cash moves).
- **Eligibility is enforced:** a recipient must be an eligible skipped upline;
  a normal-commission recipient can never receive SB; shares can't exceed 100%.
- **Royalty-driven approval, same as In-charge:** SB commissions are generated at
  confirm (whole tenure), stay Pending, and approve automatically when their
  year's royalty payment posts — year-1 SB with the year-1 royalty, renewal-year
  SB with that year's royalty. The company 12.5% deduction applies to SB too.
- Investment form gains a **Special Bonus tab** (live pool preview, eligible
  skipped-upline list, recipient lines); product & project forms expose the two
  SB rates. New shell suite `tests/shell/test_special_bonus.py` (15/15).
- Scope: **investment side only** for now (owner's choice); installment-plan SB
  is a planned follow-up.

## 19.0.2.0.32 (2026-07-20)

### Fixed — investor royalty commission mislabeled as "Direct Sales"
- Owner spotted it live: Commissions grouped by Employee showed a "None"
  group holding a "Direct Sales" record with no employee. Root cause: the
  investor's own royalty payout (partner-payee, no employee) reused
  `commission_type='direct'` — the same value used for an employee's own
  sale. Added a distinct `investor_royalty` type ("Investor Royalty") and
  switched `distribute_royalty` to use it. Migration relabels existing rows.
  Side effect fixed too: this record was previously counted in the
  dashboard's "Direct Sales" analytics bucket, inflating it with investor
  money that no employee earned.

### Fixed — Amount Splits list footer summed a non-additive column
- Owner spotted a 40,000 investment showing "Investment Amount" total
  120,000 on the Amount Splits page. Cause: every split row (Initial +
  each Renewal-Year Company Adjustment) repeats the SAME investment amount
  for reference — it isn't new money added each row — but the list footer
  summed it anyway. Removed the `sum=` aggregator from that column; the
  Company/Agency/Commission/In-charge columns keep their sums since those
  genuinely accumulate real money across periods.

## 19.0.2.0.31 (2026-07-20)

### Fixed — one extra renewal year beyond the royalty tenure
- Diagnosed from Pritom's CSV exports (INV/2026/00059, 3-year tenure): a
  4th renewal-commission year existed with NO royalty year behind it, so
  its commissions could never be approved. Cause: renewal due dates were
  anchored on the funding date while maturity (end_date) runs from the
  royalty start date — any implementation delay (the Normal preset's 15
  days) squeezed one extra year in before maturity.
- Renewal years are now anchored on royalty_start_date (same anchor as the
  royalty schedule and end_date) AND hard-capped at the royalty schedule's
  last year — a 3-year tenure always gives renewal years [2, 3].
- Migration cancels orphan renewal lines past the last royalty year, cancels
  their commissions (unless withdrawn/recovered), and removes their
  renewal-adjustment splits, with a chatter note per investment.
- Also verified from the same CSVs: year-1 designation payout CAN exceed the
  Commission bucket when the referrer chain holds DUPLICATE designations
  (two Joint Directors + two Board Directors paid 11,200 on an 11,000
  bucket). That is the known parked "commission pool overrun warning"
  (PLAN #16) — data/hierarchy dependent, not a calculation bug.

## 19.0.2.0.30 (2026-07-19)

### Fixed — royalty year N releases YEAR-N commissions (owner mapping)
- The pairing was off by one: renewal year N was released by the year-(N-1)
  royalty payment, so posting a "next year" royalty looked like it generated
  first-year commissions and the Linked Commissions page showed the wrong
  year. Now: royalty year 1 → year-1 commissions; royalty year 2 → the first
  renewal (Next Year rates); royalty year 3 → next; … strictly sequential
  (a year never approves while an earlier year is unpaid).
- The Partial state and the "X of Y paid — N left" counter now track the
  year's OWN periods only; approved commissions link to the year's own last
  royalty payment.
- In-charge renewal years already used the Renewal In-charge % from
  product/project (frozen at confirm) — unchanged, now simply released by
  the right year's payment.
- Migration resets renewal commissions released one year early by the old
  pairing (unless withdrawn/recovered) and re-syncs Partial states.

## 19.0.2.0.29 (2026-07-19)

### Changed — royalty payment is the ONLY approval event (owner rule)
- Funding no longer approves anything. Year-1 commissions (Investment Sale /
  referral / in-charge) now behave exactly like renewal years: Pending →
  Partial (as year-1 royalty periods pay) → Approved when EVERY year-1
  royalty payment is posted, linked to the royalty schedule line. The
  server-side gate blocks manual/bulk/RPC approval before that.
- The WHOLE tenure of commission records (employee + in-charge, year 1
  through maturity) is generated at CONFIRM — everything visible as Pending
  from day one, everything linked (investment ↔ renewal line ↔ royalty
  line), approval strictly year by year.
- An Investment Manager may now post a royalty payment EARLY manually (with
  the confirmation dialog + chatter note); the cron and non-managers still
  wait for the due date.
- Migration resets year-1 commissions wrongly auto-approved by v24–v28 (when
  year-1 royalties are unpaid and nothing was withdrawn), distributes all
  remaining renewal years up front, and re-approves years already fully
  royalty-paid.
- Renewal company-saving records are backfilled at funding (the initial
  split they compare against is created there).

## 19.0.2.0.28 (2026-07-19)

### Added — Investor Royalty Withdraw (new)
- Posting a royalty payment no longer pays cash directly: it CREDITS the new
  **Investor Royalty Payable** account per investor (Dr Royalty Expense /
  Cr Investor Royalty Payable), so the royalty lands on the investor's
  balance and is visible in the journal.
- New **Royalty Withdraw** submenu under Investments:
  - **Investor Balances**: every investor with Royalty Accrued / Withdrawn /
    Ready to Withdraw / Royalties Remaining (unpaid periods), searchable,
    with a Withdraw button per row.
  - **Withdrawals**: ROYW-numbered records; paying one posts
    Dr Investor Royalty Payable / Cr Bank-Cash. Over-balance withdrawals are
    blocked; paid records are delete-protected; manager-only.
- Investor partner form gets a Royalty Withdrawals smart button; the payable
  account is auto-provisioned (23210 range) and changeable in Settings.
- Royalty payments posted before this version paid cash directly and are
  left untouched by the migration.

## 19.0.2.0.27 (2026-07-19)

### Added — Partial commission state + consecutive-year chain
- New commission status **Partial**: the moment the FIRST royalty payment of a
  year is posted, that year's employee + in-charge commission records are
  GENERATED and shown as Partial (orange) instead of invisible/Pending. When
  the LAST royalty payment of the year posts, they approve automatically —
  always the FULL year amount, never a per-period fraction.
- Partial applies only when the year's OWN royalty periods start paying
  (year 3 does not turn Partial just because year 1 paid); a reversal that
  leaves zero periods paid flips Partial back to Pending.
- Renewal cron now also finishes early-distributed years, so the chain runs
  year 1 → 2 → 3 … to the end whether payments are manual or automatic.
- Commission list/form show the Partial badge + a "Partial (Royalty Year
  Running)" filter; approving a Partial record early stays blocked.

## 19.0.2.0.26 (2026-07-19)

### Added — per-year approval visibility + manual-post confirmation
- Post Royalty Payment now asks for confirmation when clicked manually
  ("you are doing this manually — the cron would post it on the due date").
- Renewal Commissions tab shows, per commission year, "Royalty Payments
  (year): X of Y paid — N left", a Waiting Royalty / **Partial** / Year Paid
  status badge, and a red/green "Left to Approve" counter —
  a year can hold 1, 2, 4… royalty periods, and the year's employee +
  in-charge commissions approve only when EVERY period of that year is paid
  (commission is per YEAR, never per individual schedule).

## 19.0.2.0.25 (2026-07-19)

### Fixed — RPC_ERROR on Confirm from the dashboard create button
- Confirming an investment opened from an act_window that passes
  `default_state='draft'` (e.g. the new dashboard "Investment Plan" button)
  crashed with `Wrong value for investment.royalty.line.state: 'draft'` — the
  context default leaked into the royalty/renewal line creates.
  `action_confirm` / `action_register_funding` (investment) and
  `action_confirm` (installment plan) now strip `default_*` context keys
  (`clean_context`), and the dashboard create buttons no longer pass
  `default_state` at all.

## 19.0.2.0.24 (2026-07-19)

### Fixed / Changed — royalty-driven commission approval (completes #61)
- Year-1 commissions (Investment Sale / referral / in-charge) now auto-approve
  when funding posts — previously nothing ever approved them, so every payout
  sat in Pending forever.
- Renewal-year employee + in-charge commissions now auto-approve when their
  backing royalty payment posts (manual button OR cron), are linked to the
  royalty schedule line, and appear on its new "Linked Commissions" page.
  Pairing is by DATE: renewal year N is payable once every active royalty
  period due on or before it is paid.
- The #61 approval gate now also covers renewal-linked commissions (they had
  no royalty link before, so the server-side block never applied to them).
- Amount Split in-charge % now always resolves from the same owner as the
  actual in-charge payout (project overrides product on In-charge % alone).
- Investment form: project default in-charge people appear immediately on
  product selection; new Live Pool Preview (Year-1 %, Year-2+ %, pool amount,
  config source).
- Dashboard: "Designation Rules" → "Commission Rules"; "New Plan" →
  "Installment Plan"; new "Investment Plan" create button/card.
- Migration approves historical stuck year-1 commissions of funded investments
  and renewal commissions already backed by paid royalties.

## 19.0.2.0.23 (2026-07-19)

### Added / Changed — GitHub #56–#63
- **#63:** Investment Commission rules now show **First Year Rate (%)** and
  **Next Year Rate (%)** on the same Investment Sale line. The Next Year value
  repeats from Year 2 through maturity and both values are frozen at confirmation.
- **#62:** Paid royalty schedules, linked commissions and accounting history are
  deletion-protected. Paid schedules may be archived, and corrections require a
  manager reversal with a mandatory reason and offsetting journal entry.
- **#61:** Employee commissions linked to royalty periods cannot be approved or
  marked paid until the source royalty payment has a posted accounting entry.
  The restriction is enforced in ORM create/write/actions, including imports/RPC.
- **#60:** Daily royalty cron now posts eligible due payments through the same
  atomic/idempotent workflow as the manual action, then approves only employee
  commissions linked to that paid royalty period. Failures retain an error reason.
- **#59:** Cancelled royalty history is archived and excluded from default totals.
  A partial unique database index permits only one active investment/year/period.
- **#58:** Financially linked invoices/journal entries cannot be hard-deleted;
  users are directed to cancel, reverse, unreconcile, refund or credit-note them.
- **#57:** **Post Funding** now posts the funding entry and automatically moves the
  investment to Royalty Active in the same transaction. The redundant Activate
  button was removed and concurrent/repeated funding requests are row-locked.
- **#56:** Investments confirmed without in-charge recipients freeze an auditable
  **Unallocated In-charge Pool**. Managers may allocate it partially or fully to
  employees, company or agency; posting reclassifies the frozen liability and
  reversals preserve all accounting and administrator history.

### Upgrade
- Copies the old hidden INVEST_TRAIL Year-2 value into the new visible Next Year
  field without changing already-confirmed frozen contracts.
- Archives legacy cancelled/duplicate royalty rows and creates the active-period
  uniqueness index.
- Provisions configurable Unallocated In-charge, Employee Commission and Agency
  payable accounts when missing.

## 19.0.2.0.22 (2026-07-19)

### Changed
- Replaced separate Year 2 / Year 3 / Year 4 / Year 5 designation renewal tables with one **Renewal Rate (Year 2 Onward)** that repeats unchanged until investment maturity.
- Added **Renewal In-charge % (Year 2 Onward)** on project/product; it may be lower than Year 1 and is frozen on confirmation.
- New frozen renewal snapshots use `repeat_from_year=True`; legacy exact-year snapshots remain supported so old confirmed contracts keep their original paid-as-sold terms.

### Added
- Confirmation-time pool validation: renewal designation payout cannot exceed the original Commission Amount pool, and renewal in-charge cannot exceed the Year-1 in-charge pool.
- Structured renewal adjustment audit fields showing designation paid/retained and in-charge paid/retained; total retained amount continues to increase the company amount record without a journal entry.
- Upgrade migration that converts legacy Year-2 configuration into the repeating structure while leaving existing frozen contracts untouched.


## 19.0.2.0.17

- Added pre-migration that deletes the stale `split_chairman_percent` field
  (`ir_model_fields` row + orphan column, if any) on `product.template`,
  `product.product` and `project.project`. Leftover from an older build, it
  made every product.template fetch crash with
  `UndefinedColumn: product_template.split_chairman_percent does not exist`
  (seen on investment.record list views), and a plain upgrade did not clear it.

## 19.0.2.0.11

- Added migration to create `installment_interest_rate.duration_months_to` for existing databases.
- Keeps existing interest-rate records as exact-duration rows by leaving the new upper-bound column empty.

# Changelog

## 19.0.2.0.8 (2026-06-28)

### Fixed
- **#5 Real-estate price mapping**: the standard Sales Price is now treated as the
  TOTAL property price; the per-unit price is derived as Total ÷ Size (e.g. 20,000
  for a 5-Katha plot → 4,000 / Katha). Plan and quotation lines now produce
  `Size × Price/Unit = Total` instead of double-counting the size. The Sales Price
  field value itself is never overwritten.
- **#4 Product domain on plan lines**: the Product picker on installment plan lines
  (model + view) now only lists products flagged *Installment Product* (or of type
  *installment*), preventing plain inventory goods from being added to a plan.
- **#6 Duplicate "Mark as Paid" button**: removed the redundant button (and its
  dead method) from the installment-schedule form. "Record Payment" stays — it
  already posts a proper invoice + journal entry + reconciliation.

### Changed
- **#2 "Recalculate Schedule" button** is now shown only on Draft plans. Confirmed
  plans generate the schedule automatically on confirm and use "Reschedule Plan".

### Verified (already correct in code; covered by new tests)
- **#1** Reschedule wizard recalculates EMI/interest from live values on duration change.
- **#3** Generated installment/down-payment/structure invoices carry no default tax.
- **#7** Invoices in `in_payment` with zero residual sync the schedule to Paid.
- **#8** Schedule statusbar already presents Pending → Paid; the 4 internal states
  remain because overdue/penalty/SMS crons and analytics depend on them.

## 19.0.2.0.0 (2026-02-16)

### Added
- **Commission Targets** (Phase 6): Target-based tiered commission rates with monthly auto-generation
- **Admin Withdrawal Wizard** (Phase 7): Streamlined admin withdrawal creation with auto-pay
- **Integration Tests** (Phase 11): Comprehensive test suite for plans, commissions, and payments
- **Migration Scripts** (Phase 5): Pre/post migration for data integrity during upgrades
- **Database Indexes** (Phase 10): Performance indexes on plans, schedules, and commission records

### Changed
- Optimized dashboard queries using `read_group()` for aggregations
- Enhanced `hooks.py` with data migration helpers (schedule-to-term linking, receipt-to-payment linking)
- Soft-deprecated `installment.payment.receipt` (kept for backwards compatibility)

### Removed
- 24 obsolete documentation .md files from module root
- Consolidated all documentation into README.md and CHANGELOG.md

## 19.0.1.14.7 (2025-11)

### Added
- Phase 4: Auto portal access for customers and employees
- Phase 4: Automated payment reminders (SMS + email, 6 types)
- Phase 4: Payment terms integration with Odoo accounting

## 19.0.1.12.12 (2025-10)

### Added
- Phase 3: Hybrid payment recording (installments + upfront)
- Phase 3: Real-time payment sync from Accounting module
- Phase 3: Auto-reconciliation with invoices
- Phase 3: Multi-month payment distribution

## 19.0.1.6.0 (2025-10-30)

### Added
- Clickable dashboard cards for quick navigation
- Bulk approve submitted withdrawals
- Auto-creation of commission expense accounts
- Auto-sync commission withdrawals with invoice payment states

### Fixed
- Commission withdrawal state mismatch
- Company mismatch error when approving withdrawals
- PDF download compatibility with Odoo 19

## 19.0.1.0.0 (2025-10-28)

- Initial release with full installment management, commission system, portals, and dashboard
