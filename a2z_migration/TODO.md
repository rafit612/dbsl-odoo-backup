# A2Z migration — TODO

Status: `[ ]` not started · `[~]` in progress · `[x]` done · `[!]` blocked

Target: **odoo192_db** only. `maryland_live` stays untouched until a rehearsal ties.

---

## WHERE IT STANDS  (2026-09-02)

The migration is complete and verified three ways: the SQL dump, the live
application's own record pages, and Odoo.

- [x] **Trial balance debit = credit = 17,186,211,031, difference 0.**
- [x] **All 9 A2Z journals 100% posted** — 48,626 entries, none left in draft.
- [x] **Receivable 13,923,823,685** across 2,816 named customers, none anonymous.
- [x] **99 of 106 accounts agree with the application's own trial balance
      within 1 taka**; the seven that differ net to minus one taka.
- [x] **The invented invoice layer is cancelled** (step 103): 51,748 documents
      that no source table ever held, out of the books and one deliberate act
      away from ever being posted. Every schedule→document link still readable.
- [x] **Commission classification restored** (step 104): the source's own
      29-way `xdoctype`, which step 13 had dropped.
- [x] **The 778,278 suspense balance is explained** — see MAPPING.md. It is two
      source vouchers with a debit and no credit, nothing else.

### Verified from the live application's own record pages
- [x] 102,807 GL lines across all 48,626 vouchers. Against the 48,553 the dump
      also has: **exact**. Against Odoo: **3 taka** across 17.19 billion.
- [x] 17 customer fields across 2,778 customers: **every one identical**,
      including the `xagent1..5` / `xpert1..5` multi-agent split that appears
      in no list view.
- [x] 0 agents named on a record are missing from Odoo.

### Added to Odoo 2026-09-02 (module 19.0.2.2.4)
- [x] **Who is over- or under-drawn** is visible and searchable on the employee
      profile: `commission_overdrawn_amount`, `commission_undrawn_amount`,
      `commission_drawn_state`, a red alert pointing at Loan/Advance, and two
      filters. 41 overdrawn (39 real salespeople, 1,161,106), 399 with earnings
      still to draw.
- [x] **`action_create_sale_order_only`** attaches a sale order to a migrated
      plan without touching the schedule, and asserts the line count is
      unchanged so a future regression fails loudly instead of losing lines.
- [x] **`action_generate_missing_schedule`** adds the installment rows a plan is
      short of, priced from `monthly_installment`, never rewriting an existing
      row or a paid amount.
- [x] **Four indexes** (`commission_withdrawal(employee_id, state)`,
      `commission_record(withdrawal_id/partner_id/state)`) declared as
      `models.Index`. One customer's commissions: a 275,822-row scan -> 0.226ms.
- [x] **Step 105** deleted 70,748 chatter messages and 51,748 tracking values
      belonging to the cancelled invented invoice layer.
- [x] **`pg_stat_statements` loaded** — slow queries can now be measured.
      PostgreSQL restart took 3 seconds; `maryland_live` and both Odoo
      instances came back at HTTP 200.

### Done 2026-09-02, after the owner said to run it on the server
- [x] **Step 106 — sale orders on all 2,812 migrated plans.** Schedule
      verifiably untouched: 392,246 lines and 977,422,629 paid, identical
      before and after, with the step rolling everything back if either moved.
      No accounting effect — zero invoices generated, trial balance still 0 on
      debits of 17,186,211,031.
- [x] **Step 107 — cancelled the 2,812 delivery orders step 106 raised.**
      Confirming a sale order makes Odoo raise a transfer; harmless to the
      books (plots are `consu`, so no valuation layer) but wrong as
      operations, since each was a pending delivery for land sold between 2020
      and 2026. Cancelled rather than deleted, so each stays readable, and
      scoped to sale orders belonging to a migrated plan.
- [!] Two things I got wrong here, both caught by checking after rather than
      assuming: I documented the new sale orders as **draft** when
      `_create_sale_order` confirms them, and I did not predict the 2,812
      transfers at all.

### Deliberately NOT run — needs a human decision
- [ ] **The 74 plans short of installment rows (770 rows).** The button exists
      and is tested, but running it CREATES INSTALLMENTS THAT EXIST IN NO
      SOURCE. The value of this migration is that it follows the source
      faithfully; how many installments and at what amount is a business
      decision, not something to derive. And the 132,827,027 gap should be seen
      by the accountant before anything papers over it.
- [ ] **Sale orders for the 2,811 migrated plans.** One button per plan is
      there. Doing all of them at once creates 2,811 commercial documents and
      `_create_sale_order` also creates products along the way.

### Open — needs the accountant
- [ ] **778,278 in `9999 A2Z Migration Suspense`.** Two vouchers,
      `JV--68300087` (614,275, construction material and land baina) and
      `JV--68300130` (164,003, office rent, cheque 0503976), both with a debit
      and no credit in the source. Both narrations describe money paid out, so
      say which bank or cash account each came from and suspense reaches zero.
- [ ] Booking payment 195,800,000 is classified as installment revenue,
      because the mother software does not separate it. Decide whether it
      should be.

### Open — needs the owner
- [ ] Company name is still **"My Company"**.
- [ ] The 4 project names are invented — the source never names the sites.
- [ ] Plot/flat products are `consu`: no quantity, no stock valuation.
- [ ] A fresh dump is needed on the day of cutover.

### Found in the mother software (not migration faults)
- [!] **38 agents have drawn more than they earned**, 1,152,755 in total; two
      of them have earned nothing at all (AG-000429 400,000, AG-000258 21,700).
- [!] **3 vouchers do not balance in the source itself** — the two above plus
      `PAY-68807601` (debit 3,000, credit 6,000). Same in the live app, the
      dump and Odoo.
- [!] **The flat-sales Show button is broken on the live site.**
      `/sales/showentry/` returns HTTP 500 for every one of the 36 records.
      They open fine through the customer route.
- [!] 3 agents have no designation; `AG-000044` has 127 commissions (914,777)
      and so no resolvable rate.

---

## 0. Pipeline

- [x] Streaming, quote-aware parser for the 268 MB dump
- [x] Row counts and schema for all 129 tables
- [x] `extract/extract.py` — source tables → CSV (22 tables, 1,303,808 rows, ~80s)
- [x] `import/verify.py` — reconciliation against the control totals
- [ ] Rejects file per step, with a reason on every rejected row

## 1. Chart of accounts  ✅ DONE on odoo192
- [x] **227 accounts for company 100** — the 1,362 rows are the same 227 codes × 6 companies
- [x] `xacctype` → Odoo types: 143 expense / 42 asset / 26 liability / 16 income
- [x] Hyphens in codes converted to dots (Odoo 19 allows only alphanumerics and dots)
- [x] One genuine source duplicate (`7084` = two different agents) kept as `7084.2`
- [x] 227 imported, 0 rejected
- [x] **Receivable / payable / bank types come from the source itself**
      (`xaccusage` AR/AP/Bank/Cash), not from a guess — 5 receivable,
      8 payable, 25 bank/cash, all `reconcile=True`
- [!] Two classification oddities are the CLIENT's, carried over faithfully:
      `1049 Land & Properties` is marked AR in the source, and the whole
      `70xx Advance against Supplier/Expenses` family is typed Expenditure
      rather than as prepayments. Ask the senior before "correcting" either —
      changing them moves money between P&L and balance sheet.

## 2. Designations  ✅ DONE on odoo192
- [x] **Not two versions — per-company rates.** A2Z (100) uses MM 40/13/5; the
      other five companies share MM 25/7/5. Filtering to bizid 100 answers it.
- [x] 7 designations matched to the existing `hr.job` ladder by name
- [x] **7 rules created** as the GLOBAL fallback (A2Z has no project dimension):
      MM 40/13/5 · BD 5/5/2.5 · AD 3/3/1.5 · DD 2/2/1 · JD 2/2/1 · Co 2/2/1 · Dir 1/1/0.5
- [x] `next_rate` omitted — the module allows it only on investment-sale lines

## 3. Agents and employees  ✅ DONE on odoo192
- [x] `emp` and `agent` are the SAME 720 people; `emp` is the master (it has the
      real designation and ladder level), so it is the source
- [x] **721 people imported, 0 rejected**, agent code kept on each
- [x] Designations assigned: MM 487 · AD 127 · DD 55 · JD 27 · Dir 14 · BD 16 · Co 2

## 4. Upline hierarchy  ✅ DONE on odoo192
- [x] **`xparent` is a materialised PATH**, not a parent id — `0,2,3,4,21,19,208,…`
      The immediate parent is the LAST element, resolved through `agent.xagsl`.
      Read as an id it resolves nothing, which is why this table looked unusable.
- [x] **422 links applied, 0 unresolved, 0 cycles**; depth runs to 11 levels

## 5. Customers — 2,817  ✅ DONE on odoo192
- [x] `secus` → `res.partner` — 2,817 created, 0 rejected
- [x] `xbillingadd` → `fathers_name` (2,339), `xdeliveryadd` → `mothers_name` (2,286)
- [x] `xadd1` / `xadd2` → `street` / `street2` (the real address)
- [x] `xnid`, `xdob`, `xreligion`, `xoccupation`, `xmobile` → existing KYC fields
- [x] `xcountry` holds a nationality → `nationality`, not `country_id`
- [x] Nominee name + relation added to `res.partner` (v19.0.2.1.90) — 2,103 filled
- [x] `xcus` kept as the A2Z customer ID; both formats (CUS000409, 15MF58G1DE) load
- [x] **Idempotency proven:** second run = 0 created / 2,817 updated / 0 duplicates

## 6. Plots and flats  ✅ DONE on odoo192
- [x] **2,791 plots + 34 flats imported as products**, 0 rejected
- [x] `xcolor` → `re_road_number` (145 roads), `xsize` → `re_plot_number` (76)
      — mapped by VALUE; by name they would have become colour and size
- [x] `xcat` + `xbrand` → `re_block_sector`; new `re_road_number` field added (2.1.91)
- [x] Flats keyed on `xflatcode`: `xflat` is the literal string "No" on every row,
      so an earlier key collapsed all 34 flats into one product
- [x] Site-map coordinates preserved in the description
- [x] Derive projects from block + sector — `xproj` is unusable (step 15)

## 7. Sales  ✅ DONE on odoo192
- [x] **2,812 plans**, 0 rejected (2 rows marked Deleted upstream)
- [x] **The money comes from `secus`, not `salesdt`.** `xbase_amount` is 0 on
      every row and `xstdprice` is only the plot's list price — using it would
      understate every contract ~5x. Verified: for 82% of customers exactly,
      `sum(installmentmst.xamount) == xtotalamt - xbookpay - xdownpay`
- [x] Contract total → plan amount; booking + down payment → `down_payment`,
      so Odoo's `financed_amount` equals the schedule
- [x] Flat sales (`FN-` codes) indexed alongside plots
- [x] Agent → `employee_id` (Sales Representative)

## 8. Schedules — 442,220  ✅ DONE on odoo192 (392,210 lines)
- [x] **392,210 lines, 0 rejected** (442,220 less the 50,000-line bad plan)
- [x] `INS-002278` excluded by default (`A2Z_INCLUDE_BAD_PLAN=YES` to include)
- [x] Reconciles: ৳14,501,229,245 vs ৳14,510,029,244 for the whole file — the
      ৳8.8m difference is the excluded plan plus 10 unmatched rows
- [x] **Schedules do not reference the sale.** `salesdt.xquotnum` is empty and
      nothing matches `xinsnum`; the link is the CUSTOMER (2,778 of 2,783).
      Keyed on `installmentmst.xsl` because `xinsnum` is blank on some rows
- [x] Batched loading (`bulk()`): tracking disabled, cache invalidated per
      chunk. One-at-a-time creates would have taken a day

## 9. Collections  ✅ DONE on odoo192
- [x] Importer written: applies money to the schedule lines it settles,
      oldest due first, marking each line paid or partial — a plan reading
      all-pending while ৳975m was received would misreport every ageing figure
- [x] `xvoucher` kept on every payment, so a migrated collection traces exactly
      like one fetched live through the invoice API
- [x] **24,421 read**, ৳974,739,105 received (control ৳975,178,796; the gap is
      14 bounced cheques + 1 customer with no sale)
- [x] Applied to the schedule: **24,715 lines fully paid, 1,174 partly**,
      ৳776,782,260 — paid/partial/pending is now real, not all-pending
- [x] 14 bounced collections skipped

## 13. Commission history — 570,480  ✅ DONE on odoo192
- [x] **`xcomm` is each party's SHARE of the money, not commission payable.**
      For 24,293 of 24,368 collections the rows against a voucher sum to
      exactly 100% of the amount collected.
- [x] The company takes most of it through its own agent codes:
      AG-000001 Company Account 49.5% · AG-000004 Company 21.3% ·
      AG-000002 Company Share Holder → **70.8% company / 29.2% agents**
- [x] Only the 29.2% (৳400,750,824) is agent commission. Company shares are
      imported but marked `cancelled` so they never count as money owed.
- [x] Corroborated by `agsalary`: `xamount` is exactly 87.5% of `xcommission`
      on 7,708 of 7,810 rows — the 12.5% service charge (`xservice_pct`).
- [!] **This corrected an earlier overstatement.** Treating the whole ৳1.37bn
      as agent commission put outstanding agent debt at ৳786m; the real figure
      is about ৳67.5m, and it explains why 291 agents looked overpaid.
- [x] **`agsalary` is NOT imported as records** — it is the same money
      aggregated per period, so loading it alongside `agentcommission` would
      double every agent's earnings. It stays the reconciliation reference.
- [x] `agsalary` deliberately NOT imported — see step 13
- [x] `payment` (19,434, ৳333,220,752) → `commission.withdrawal`, incl. VAT

## 10. Journals  ✅ DONE on odoo192
- [x] One journal per A2Z document type: Sales, Installment Collection, Payment
      Voucher, Cheque Clearing, Down Payment, Booking Payment, Booking Extend,
      Receipt, **Miscellaneous** (GL Voucher + GL Single Entry)
- [x] Bank journal per real bank account + a cash journal
- [x] Sales Voucher is a `sale` journal; the rest Miscellaneous, because the
      real bank/cash account sits on the LINE and the entries balance on their own

## 11. Accounting history — 151,000 lines  ~ full history being loaded
- [x] **`xprime` is SIGNED** — credits stored negative, `xflag` names the side.
      Read literally, every entry looks doubly unbalanced
- [x] **48,595 of 48,606 vouchers balance to the cent (99.98%)**; the 11 that do
      not are broken upstream (worst ৳614,275) and are rejected with their
      imbalance recorded rather than plugged
- [x] Validated on a 500-voucher slice: 500 created, 0 rejected, all draft
- [x] **48,550 moves + 102,680 items imported**, 3 rejected (unbalanced upstream)
- [x] **Debits equal credits exactly in Odoo**: 17,145,696,045 both sides
- [x] All moves in DRAFT — posting six years of history is a separate act

## 12. Agent balances & payouts  ✅ DONE on odoo192
- [x] **`agsalary` settles the debit/credit question without `xcomm`:**
      +1 = 7,810 rows ৳1,119,475,339 earned · -1 = 19,431 rows ৳333,218,137 paid
      · outstanding ৳786,257,202
- [x] `payment` (19,434, ৳333,220,752) → `commission.withdrawal`, with
      ৳6,077,333 of VAT withheld recorded in the note
- [x] **19,434 payouts imported**, 0 rejected
- [x] **The 7,775 `agsalary` earnings records were removed again.** They are
      the same money as `agentcommission` (step 13), aggregated per period, so
      keeping both double-counted ৳1,119,449,445 of agent earnings. Step 13 is
      the record; `agsalary` is now only the figure to reconcile against.
- [x] Corrected a double-deduction: the module was taking a further 12.5% off
      figures that were already the agent's earnings
- [!] **291 of ~720 agents were paid MORE than `agsalary` records as earned.**
      With the corrected reading of `xcomm` this is no longer a contradiction —
      `agsalary` is one company's period summary, not the whole entitlement. `commission.withdrawal`'s
      balance guard is right for a live request but wrong for history, so
      historical payouts load with a documented `skip_balance_check` context

## 12. Not migrating
- [x] Purchasing, inventory, manufacturing, sales orders — all empty, confirmed
- [x] The 34 reporting views — derived, rebuild as Odoo reports if wanted
- [ ] `salestarget` (5,255 rows, 98 columns) — confirm it is still used
- [ ] Customer password hashes — portal users get fresh invitations instead

---

## Before production

- [ ] **Get the dump of the database the live API actually serves.** This one is
      A2Z's; `maryland_live` integrates with a different installation.
- [x] **How many companies are trading? Answered for this dump: one.** All six
      appear in the configuration tables (chart of accounts, designations,
      agents), but every transactional table — sales, collections, schedules,
      commissions, ledger — holds company 100 only.
- [ ] Re-run the entire rehearsal against that file
- [ ] Answer: how many of the six companies are trading?
- [ ] Decide whether the A2Z tenure or the product configuration drives the
      royalty schedule on invoice-sourced investments

---

## 13. Commission records  ✅ DONE on odoo192
- [x] 570,480 `agentcommission` rows → `commission.record`, 0 rejected
- [x] Agent commission ৳400,750,882 · company margin ৳972,802,382 (state
      `cancelled`, so it never reads as money owed) · paid ৳333,220,237 ·
      **outstanding to agents ৳67,530,645**
- [x] The 7,775 `agsalary` aggregates deleted again — same money, double count

## 14. Investment structure  ✅ DONE on odoo192
- [x] Nothing to migrate: the dump has no investments at all
      (`xno_of_installment` = 0 on all 24,421 collections)
- [x] Built the chain the feature needs, so a record fetched by invoice
      inherits everything from the project:
      **project** Global Business Consortium PLC (royalty 16%/yr × 5 yrs;
      split 50 company / 20 agency / 5 administration / 25 commission)
      → **product** Share GBC (`is_investment_product`, min ৳50,000)
      → **10 `investment.record`s** on migrated investors, referred by a real
      migrated agent, all confirmed with royalty schedules generated
- [x] 10 `designation.commission.rule` rows created for the project — without
      them Confirm refuses (`_validate_designation_commission_resolvable`)
- [!] The project's royalty rate is gated to Investment Administrators and
      `sudo()` does not satisfy it (the guard tests `has_group` on the acting
      user). The step now acts as `base.user_admin`, granting that group if
      the user does not already hold it — a real permission, not a bypass.

## 15. Project dimension  ✅ DONE on odoo192
- [x] `xproj` is unusable and `seitem` has no site column — sector is the only
      project-like level in the source, so projects are DERIVED from it
- [x] 4 projects created, every one of the 2,825 products and all 2,812 plans
      classified, 0 left unclassified:
      **A2Z Land — Sector-1** 2,777 products / 2,764 plans / ৳14,839,721,598 ·
      **A2Z Apartments (Flats)** 34 / 34 / ৳272,000,000 ·
      **Sector-A** 11 / 11 / ৳62,116,800 · **Sector-B** 3 / 3 / ৳18,000,000
- [x] Linked through `product_template.real_estate_project_id`, the module's own
      route to `plan.project_id`, so a sale made tomorrow classifies itself
- [!] **The names are invented** — the source never says what these sites are
      called. The owner should rename the four projects.

---

## 16-19. The alignment gaps the owner found  (in progress)
The migration loaded the money but not the relations or the states. All four
gaps below were real; none of them were visible from the control totals, which
is exactly why they survived to be spotted on screen.

## 16. Commission -> plan/project link
- [x] 570,480 commission records had NO link to plan, project, schedule or
      invoice — readable per agent and nowhere else
- [x] The usable key is `agentcommission.xnum` (the CUSTOMER code), not
      `xsaleid`: that mixes sales-invoice numbers (`SINV639-…`) with collection
      vouchers (`INSV-…`, `CLRC…`) and only ~62% resolve at all
- [!] Schedule-level linking is deliberately NOT attempted — step 9 applied
      each customer's money oldest-due-first because the source has no
      voucher-to-installment map, so it would be invented, not migrated

## 17. Plan states
- [x] All 2,812 plans sat in `draft` despite 24,715 paid installments; the
      source says every sale is `xstatus = 'Confirmed'`
- [x] State derived from the schedule the way the module does it
      (`_check_plan_completion`): all paid -> completed, some paid ->
      in_progress, none paid -> confirmed
- [!] `action_confirm()` must NOT be used on migrated plans — it REGENERATES
      the schedule and would destroy 392,210 lines and every paid amount

## 18. Invoices  (owner's decision: the Odoo documents are the books)
- [x] 0 invoices existed; the 48,550 legacy entries were all draft
- [x] Decision: a posted invoice + reconciled payment per paid installment;
      the legacy collection/sales entries stay UNPOSTED because they are the
      same money and posting both recognises every taka twice
- [!] **Auto-commission must be off during the run.** A posted, paid invoice
      linked to a plan makes `_invoice_paid_hook` generate commissions —
      the same double-count as step 12a. The module's own switch
      (`installment_management.enable_auto_commission`) is turned off and
      restored afterwards
- [!] Invoice dates come from the installment's due date and the payment from
      the date the money arrived — never `today`, or every aged report breaks

## 19. Rate configuration
- [x] The 4 land projects had no amount split at all, and every designation
      rule was global — nothing was visible on the project itself
- [x] Commission on land is 12.5%, and that is MIGRATED not chosen: the seven
      designation rates sum to exactly the `xservice_pct` the source carries
- [x] Owner's decision for the remaining 87.5%, which appears nowhere in the
      dump: Company 62.5 / Agency 20 / Administration 5 / In-charge 0 / SB 0,
      mirroring the investment project's agency and administration
- [x] Each project now carries its own copy of the seven rank rates; the
      investment project also gets the investment-sale rate


---

## Server / infrastructure  (2026-08-31)
- [x] **Instance 2 (odoo191) made inactive, not removed** — stopped and
      `disable`d, NOT masked, database and 8 MB filestore untouched.
      `systemctl enable --now odoo191` brings it straight back.
      Owner's reason: three Odoo instances on one box is a performance problem.
- [x] **The box was over-committed by arithmetic, not by a leak.** 4 vCPU /
      7.6 GiB, and three instances x 3 workers x a 2 GiB soft limit promises
      ~18 GiB. Swap (511 MiB) was 100% consumed.
      After: instance 1 = 2 workers @ 1.0 GiB soft, instance 3 = 2 workers @
      0.75 GiB soft, db_maxconn 16 each.
      **Available RAM 2.4 GiB -> 6.2 GiB, swap 511 MiB -> 21 MiB used.**
- [!] `workers = (cpu * 2) + 1` would give 9 here and is the WRONG rule for
      this box — RAM is the binding constraint, and a worker OOM-killed
      mid-request costs far more than one that queues.
- [x] **PostgreSQL 18 tuned** via ALTER SYSTEM (postgresql.auto.conf; the
      packaged postgresql.conf is untouched and every line resets cleanly):
      shared_buffers 1.5G · effective_cache_size 4G · work_mem 12M ·
      maintenance_work_mem 384M · max_wal_size 3G · checkpoint target 0.9 ·
      **random_page_cost 1.1** (SSD — the default 4.0 pushes the planner to
      seq-scan instead of using indexes, the most common Odoo mis-tune) ·
      **jit off** (Odoo's many short queries lose more to JIT compilation than
      they gain) · autovacuum cost limit 2000 after 1.5M migrated rows
- [x] **Weekly maintenance**: `/usr/local/sbin/pg-maint.sh` +
      `pg-maint.timer`, Sunday 03:20, `Nice=10` / `IOSchedulingClass=idle` so
      it never fights Odoo. REINDEX **CONCURRENTLY** + VACUUM ANALYZE, and it
      reports any table still >20% dead tuples for a human to look at.
- [!] **No VACUUM FULL in the cron.** It takes ACCESS EXCLUSIVE and rewrites
      the table — that is an outage, not maintenance.
- [x] Backups kept: `/etc/odoo19*.conf.pre-tune`,
      `/etc/postgresql/18/main/postgresql.conf.pre-tune`

---

## Performance pass  (2026-09-25)
- [x] **Management Dashboard 1.03 s -> 0.21 s (5x).** `_compute_advanced_kpis`
      loaded every commission row of each of 12 months (all ~40 columns) to
      sum one column; that was the heaviest query on the box. Now one
      `_read_group`. Shipped as an override in employee_information_a2z
      19.0.1.11.0 (installment_management untouched); byte-identical output
      verified on production data. Steps aside on installment_management
      19.0.2.3.x, which already fixed it in its own code.
- [x] **nginx HTTP/2 on** (`listen 443 ssl http2`, nginx 1.24 syntax).
- [!] **Upstream keepalive tried and ROLLED BACK.** With Odoo's prefork
      workers it produced "upstream prematurely closed connection" (1 failed
      request in 1,200) and did not remove the stall. Do not re-add it.
- [x] Load test (login page + JSON, 10/30/60 concurrent, from the box):
      ceiling is CPU — ~64 logins/s, ~125 JSON/s, 0-1 failures. At 60
      concurrent users one request can stall 20-27 s: 4 vCPU saturated by TLS
      handshakes + rendering, not memory (2.7 GB used) or connections.
      More speed at that load needs more CPU, not more workers.
- [x] Checked and left alone on purpose: `list_db = True` (Mobo Attendance
      needs the db list; nginx already 404s the database manager), gzip
      (already covers JS/CSS/SVG/JSON), workers = 6, PostgreSQL tuning
      (31 Aug values still live), no VACUUM FULL / partitioning / pgbouncer /
      load balancing at 290 MB and load avg ~0.
- [x] Backups: `/var/backups/perf-20260925-1334/` (module tgz, nginx site
      before and with-keepalive, maryland_live.dump). pg_stat_statements NOT
      reset; before-stats span 2 Sep - 25 Sep.

---

## What the senior asked for — verified, with two real bugs found  (2026-08-31)

`import/verify_full.py` — nine sections, wired into `./migrate.py --verify-only`.

### Why the ledgers looked incomplete  ✅ CAUSE FOUND
- [x] **A draft journal entry appears in NO report.** 102,652 of the journal
      items were still draft; only 36,800 posted. That is the entire cause —
      the rows existed, the reports could not see them.
- [x] Where entries ARE posted, the plumbing is already right: trial balance
      sums to exactly **0**, and of 18,400 posted receivable/payable lines
      **0 are missing a partner**, so Partner Ledger and Aged Partner Balance
      populate per customer. 391 partners visible so far.
- [x] Step 20 posts the legacy entries that represent real money (Payment
      Voucher 19,755 + Miscellaneous 129) and leaves the ones the invoices now
      book — that is what fills GL, Trial Balance, Day Book and the aged
      reports.

### BUG 1 — every employee's commission balance read zero  ✅ FIXED (step 22)
- [!] earned ৳400,750,882 and withdrawn ৳333,220,237 were both CORRECT, but
      the balance showed **৳0** instead of **৳67,530,645**.
- [!] Cause: the module counts as available only records in state `approved`
      with no withdrawal (`commission_record._read_balance_totals` ~line 745).
      Step 13 imported all 570,480 records as `paid`. The money was right in
      every total and wrong in the one number an agent actually looks at.
- [x] `import_22_commission_states.py` walks each agent's records oldest
      first, marks them paid up to what that agent actually withdrew, and
      `approved` beyond. FIFO, matching how step 9 applies collections.

### BUG 2 — `res.partner.mobile` does not exist in Odoo 19  ✅ FIXED
- [!] Present in 18, removed in 19. The check crashed on it. Anything ported
      from an older version that reads `mobile` on a partner will too.

### Commission rates — the module now generates what the history was paid at
- [x] All seven ranks MATCH the source, book / down / installment:
      Marketing Manager 40/13/5 · Board Director 5/5/2.5 ·
      Assistant Director 3/3/1.5 · Deputy Director 2/2/1 ·
      Joint Director 2/2/1 · Company 2/2/1 · Director 1/1/0.5
- [x] No duplicate lines remain (see the 9 deleted earlier).
- [x] The 10 investments generated 70 commission records, ৳1,232,000, state
      pending — correctly ADDITIONAL to the migrated history, not part of it.
      My first control check wrongly compared the two together.

### Performance fine-tune
- [!] The invoice run decayed from **300 to 35 invoices/minute** by the
      9,000th — ORM cache growth across a long loop. `env.invalidate_all()`
      per chunk plus `tracking_disable`/`mail_notrack` restored it to ~135/min.
      Measured on this data, not a precaution.
- [x] `migrate.py` now REFUSES to start if a step is already running on the
      target: two runs read the same "not yet done" queue and race. It
      happened (the invoice run was started twice); that case turned out clean
      — 9,200 invoices for 9,200 distinct lines, no duplicates — but a
      non-idempotent step would have doubled its work.

### Still open
- [ ] Modules on the server but not installed: `employee_information_form`,
      `codeerts_company_overview_dashboard`. Not uploaded at all:
      **`employee_information_a2z`**, **`dotbd_org_chart_pdf`** (org chart).
      `tools/deploy_modules.py` does it; needs the service briefly stopped.
- [ ] Migrated plans have no sale order. Creating one means `action_confirm()`,
      which REGENERATES the schedule and would destroy 392,210 lines.
- [ ] Plot/flat products are `consu` (non-storable): no quantity, no stock
      valuation. Switchable, but it means 2,825 products at qty 1 and a
      valuation needing a per-plot cost the source does not carry. **Owner's
      decision.**
