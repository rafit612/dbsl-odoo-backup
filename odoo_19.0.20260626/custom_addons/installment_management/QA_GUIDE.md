# QA_GUIDE.md — Manual Testing Checklist

Step-by-step manual tests for a human QA (no coding needed). Do them in order —
later sections reuse data from earlier ones. Use a test database, or the DEMO
records (everything prefixed "DEMO") on the main DB.

**Login**: admin / admin. **Menus used**: Installments, Commissions, Investments,
Real Estate Projects, Settings → Installment Management.

Last verified: 2026-08-02 on v19.0.2.1.16 (28/28 master + 27/27 special-bonus + 26/26 royalty-approval + 15/15 follow-up + 13/13 QA-fix + 13/13 balance-adjustment + 9/9 unsettled-amount-destination + 10/10 permission-split + 20/20 referral-search-and-pdf + 8/8 administration-account + 8/8 auto-special-bonus + 11/11 agency-deduction-rename-and-sb-records — 196 scenarios, all green).

**Note (2026-08-03)**: the above was verified against the LOCAL `odoo19ce` dev copy, not the
real production server (`161.248.188.208`) — that server is currently out of sync and its
last upgrade failed (see AGENTS.md gotcha #26 / TASKS.md 2026-08-03 entry). Do not treat
"verified" here as "live for real users" until that sync + upgrade is confirmed done.

---

## 0. Access levels (v19.0.2.1.6)

1. Settings → Users → open a test employee's user form → Access Rights (or
   the app icons on the top of the user form).
   - ☐ **Installment** and **Investment** show as TWO separate selectors
     (User / Manager / Administrator each), not one combined group.
   - ☐ Setting Installment = Manager and Investment = User is possible (an
     employee can be a full installment manager but only an investment
     viewer/creator) — the two do not force each other.
2. As a user with **Investment User** only (not Manager, not Admin):
   - ☐ Can create a new investment and pick a product/project.
   - ☐ Cannot post royalty payments, terminate, register funding, or
     allocate the unassigned in-charge pool (all blocked, manager-only).
   - ☐ On the investment form, the **Royalty Type / Annual Royalty Percent /
     Fixed Royalty Amount** fields are NOT VISIBLE at all (not just greyed
     out) — but Royalty Tenure and Royalty Interval ARE visible and editable.
3. As a user with **Investment Manager** (not Admin):
   - ☐ Can post royalty payments, terminate, register funding, allocate the
     in-charge pool — everything a manager could do before this version.
   - ☐ Royalty Type/Percent/Fixed Amount are still NOT VISIBLE on the
     investment form, nor on the product/project preset forms.
   - ☐ Attempting to set them via the product or project form (if somehow
     visible via API/import) is blocked with a clear error.
4. As a user with **Investment Administrator**:
   - ☐ Royalty Type/Percent/Fixed Amount ARE visible and editable on the
     investment form, the product form, and the project form.
5. A user who only has **Installment Manager** (not Investment anything):
   - ☐ Cannot open Investments-side manager actions (royalty payment,
     terminate, funding) — those require Investment Manager specifically.
   - ☐ CAN still do everything on the Installment side as before.

## 1. Configuration

### 1.1 Commission Rules (formerly "Designation Commission Rules")
1. Commissions → Commission Rules → New.
2. Pick a Designation (Job Position), optionally a Project (project rules override global).
3. Add lines per payment type. For **Investment Sale (INVEST)** set a percent rate.
4. For **Renewal Commission (INVEST_TRAIL)**, open the line and set one
   **Renewal Rate (Year 2 Onward)** or one flat renewal amount.
   - ☐ The same value is used in Year 2, Year 3, Year 4, Year 5 and every later year until maturity.
   - ☐ A negative rate/amount is blocked.

### 1.1b Investment Type presets (Normal / Shareholder)
1. Real Estate Projects → open a project → Investment Type Preset group.
2. Pick **Normal Investment**: implementation delay fills with 15 days;
   **Shareholder Investment**: 75 days. If the split is empty, the standard
   allocation is proposed (Company 82 / Agency 6 / Commission 11 / In-charge 1)
   plus the 12.5% service charge — all still editable.
   - ☐ Saving a preset project with a blank/zero Company, Commission or
     In-charge % is blocked, and the message names the missing fields.
3. Default In-charge Distribution table (e.g. John 10 / Rakib 70 / Rafit 20):
   - ☐ New investments of the project are created with these lines pre-filled
     (still editable in draft; shares must total 100 at confirm).

### 1.2 Project / Product Amount Split (the 100% equation)
1. Real Estate Projects → open a project → Amount Split group.
2. Set Company % + Agency % + Administration % (v19.0.2.1.14) — then, in the
   In-charge Commission group, set In-charge % and Special Bonus % (Year 1 +
   Renewal). Commission % is **read-only and auto-fills** as the remainder:
   `Commission = 100 - Company - Agency - Administration - In-charge - Special Bonus`.
   - ☐ Changing any of Company/Agency/Administration/In-charge/SB recomputes
     Commission % live and the total is always 100 (no manual math needed).
   - ☐ Leaving Administration % at 0 (the default) behaves exactly as before
     this version — no Administration line appears on the funding entry.
   - ☐ Fund an investment with Administration % > 0 set: the funding journal
     entry has a line crediting Administration Payable for the right amount,
     and the Amount Split record shows Administration % / Amount.
   - ☐ Settings → Installment Management → "Administration Deduction": set a
     system default %, confirm a commission, check the record shows
     Administration Deduction %/Amount and Net Payable subtracts it too. Pay
     out a withdrawal with that commission — the invoice shows a separate
     "Administration Retention" line next to "Company Commission Retention".
3. Intended flow (v19.0.2.1.5): set THIS project/product's split first, THEN
   go align the designation rules to match.
   - ☐ Saving the project/product with Commission % NOT matching the
     designation rules' total (e.g. rules total 8%, Commission auto-computed
     to 11%) is **NOT blocked** — it saves fine.
   - ☐ Instead, an info banner shows: "Designation Commission Rules total X%,
     which is Y% below/above Commission % (Z%)..." — informational only.
   - ☐ Now go to Commissions → Commission Rules, open a rule for this
     project, and edit an INVEST line's rate so the total would still not
     match Commission % → **this IS blocked** with a clear error. The match
     is enforced from the rules side, not the project/product side.
4. Same fields exist on the investment product; **project overrides product**.

### 1.2b Unsettled Amount Destination (Global Default → Project → Investment)
1. Settings → Installment Management → **Unsettled Amount Destination**.
   - ☐ This is only the default copied to newly created projects.
   - ☐ Agency requires a Default Agency Partner before Settings can be saved.
2. Create Project A while the global default is Company.
   - ☐ Project A shows Company.
3. Change the global default to Agency and choose a partner; create Project B.
   - ☐ Project B shows Agency + that partner.
   - ☐ Project A remains Company — existing projects are not rewritten.
4. On a specific real-estate project, an Investment Administrator may change
   the destination to Company or Agency.
   - ☐ Agency cannot be saved without an Unsettled Agency Partner.
5. Create and confirm an investment under an Agency project.
   - ☐ The investment shows the same frozen destination/partner.
   - ☐ Change the project back to Company after confirmation; funding still
     routes that investment's SB remainder and unassigned In-charge pool to
     the frozen Agency partner.
6. Create a new investment after the project is changed to Company.
   - ☐ The new investment routes to Company.
7. Change Technical → Database Structure → Decimal Accuracy → Commission Rate
   from 2 to 4 digits.
   - ☐ Commission/SB/In-charge/Royalty rate fields show/use 4 decimals.
   - ☐ 100% validations and computed Commission remainder use the same precision.
   - ☐ Money remains rounded by the transaction currency, not by rate precision.

### 1.3 In-charge configuration
1. On the project (or product): In-charge Commission group.
2. Method **Percent of Amount** (in the 100% equation) or **Above Base Price**
   (needs a Base Price; pays % of the amount above it; outside the equation).
   - ☐ Above Base Price without a positive base price is blocked.
3. Set **Renewal In-charge % (Year 2 Onward)**. It may be equal to or lower than Year 1, and repeats unchanged until maturity. A value above the Year-1 In-charge % is blocked.

### 1.4 Agency Deduction (service charge) — renamed from "Commission Deduction" in v19.0.2.1.16
1. Settings → Installment Management → **Agency Deduction %** (default 12.5) — same field,
   same 12.5% behavior, just relabeled. A pre-existing installation's saved value (e.g. 12.5)
   is untouched by the rename.
   - ☐ The label reads "Agency Deduction", not "Commission Deduction", everywhere: Settings,
     project/product Amount Split group, the commission record form, the withdrawal invoice
     line ("Agency Retention (...%) - ...").
2. Optional overrides on project/product (Amount Split group). Project > product > system.
3. Check **Agency Retention Income** and **Commission Expense** accounts are set
   (auto-provisioned on install; Settings shows them). On an UPGRADED install, the account
   that used to say "Commission Retention Income" now says "Agency Retention Income" —
   ☐ same account (same ID, same historical journal entries), just renamed.

### 1.5 In-charge totals are enforced at SAVE time, not just confirm
1. Try saving a set of in-charge lines (investment, plan, OR a project's Default
   In-charge Distribution table) that doesn't total exactly 100 — e.g. 60+30+20=110.
   - ☐ Blocked immediately on save with "...must total exactly 100%...", regardless
     of whether In-charge is currently configured on the project/product.
2. This closes the gap where a project's own default distribution could be saved
   with a wrong total and silently get copied onto every new investment.

---

## 2. Investment lifecycle

### 2.1 Sell an investment
1. Investments → Investment Records → New: investor (needs phone + street),
   investment product, project, amount, duration, **Referred By** employee
   (now a required field — confirm is also blocked if it's ever empty via API).
2. Royalty Rule / Implementation fields are readonly once a product is selected —
   they're driven by the product/project, edit them there instead.
2. **In-charge tab**: add employees + share %.
   - ☐ Confirm is blocked when shares ≠ 100 (e.g. 50+25).
   - ☐ Confirm is blocked when in-charge is configured but no lines added.
3. Click **Confirm**. Expected:
   - ☐ Commission Structure tab fills with frozen rows, including one repeating renewal row starting from Year 2.
   - ☐ Commissions smart button: designation records (invest_sale) for the seller's
     upline + in-charge records — each shows Gross / Deduction / Net.
   - ☐ Renewal Commissions tab: one line per year from 2 to maturity, with the
     frozen In-charge % column.
   - ☐ Royalty Schedule generated.

### 2.2 Fund it
1. Click **Register Funding**. Expected:
   - ☐ A posted journal entry (Funding Entry smart button).
   - ☐ Amount Splits smart button: one **Initial Split** whose 4–5 buckets sum
     exactly to the investment amount.
   - ☐ Clicking Register Funding again is blocked.
2. Click **Activate**.

### 2.3 Paid as sold (the big rule)
1. Promote the selling employee to another designation, or change designation rates.
2. Distribute a renewal year (Renewal tab → line → Distribute Now) or wait for the cron.
   - ☐ Year 2 and every later year still follow the SAME frozen renewal structure from confirmation, not new promotions or rule edits.

### 2.4 Renewal years + company saving
1. On a renewal line click **Distribute Now** (or backdate its due date and wait for
   the daily cron). Expected:
   - ☐ invest_renewal records at that year's frozen designation rates.
   - ☐ in-charge records at that year's frozen in-charge rate.
   - ☐ A **Renewal-Year Company Adjustment** appears in Amount Splits with a note
     explaining the saved amount (year-1 pool − paid this year → company keeps it).
   - ☐ A year with no configured rates pays 0 and the full pool goes to company.

### 2.4b First-period dividend override (delayed projects)
Lives on the INVESTMENT, not the project (project only holds an optional policy cap).
1. On the project (manager only, optional): set a First-Period Extra % Cap.
2. On the investment's "First-Period Override" tab (manager only): enter the Actual
   Implementation End Date once known — Delayed Days computes automatically
   (informational only). Approve a First-Period Extra % + reason if warranted;
   Approved By / Approved On stamp automatically.
   - ☐ Exceeding the project's cap is blocked.
   - ☐ Non-managers cannot set this field (view + a write()-level guard).
3. Confirm/fund the investment. Open its Royalty Schedule:
   - ☐ ONLY period 1 is increased by extra% of the investment amount; later
     periods keep the standard amount; the line note shows the reason + approver.
   - ☐ Changing the project's cap afterwards does NOT alter this investment's
     already-applied extra.

### 2.4c Reset to Draft (fix a confirmed investment)
1. On a CONFIRMED (not funded) investment click **Reset to Draft** (manager only).
   - ☐ Unpaid commissions, frozen structure, royalty + renewal schedules removed.
   - ☐ In-charge lines are editable again; re-confirm regenerates everything
     from the edited configuration.
   - ☐ Reset is blocked once funding is posted or any commission is paid/withdrawn.

### 2.4d Reset to Draft also works on installment plans
1. On a CONFIRMED plan click **Reset to Draft** (manager only).
   - ☐ Schedules, frozen structure, unpaid commissions removed; the linked Sales
     Order is CANCELLED and unlinked (plan confirmation always auto-confirms its
     SO, so there's no "still draft" SO to keep).
   - ☐ Blocked if any schedule is paid, any commission is paid/withdrawn, or the
     Sales Order already has a posted invoice.
   - ☐ Re-confirming creates a brand-new Sales Order.

### 2.4e Commission approval follows the money (v19.0.2.0.24)

1. Confirm an investment (with referred-by + in-charge people) → Commissions
   smart button shows sale + in-charge records in **Pending**.
2. Post Funding → the same records flip to **Approved** automatically and the
   chatter logs "year-1 commission record(s) approved".
3. Let a renewal year mature (cron or Distribute Now) while its royalty is
   unpaid → renewal + in-charge commissions exist but stay **Pending**; trying
   to approve one manually shows a blocking error naming the unpaid royalty.
4. Post the royalty payment (button or cron) → those commissions approve
   automatically AND appear on the royalty line's "Linked Commissions" page.
   Manual posting first shows a confirmation dialog ("you are doing this
   manually…").
4b. With multiple royalty periods per year (quarterly etc.): the Renewal
   Commissions tab shows "X of Y paid — N left" per year; the year's
   commissions approve only when the LAST period of the year is paid —
   commission is per YEAR, never per individual schedule.
4c. Pay the FIRST period of a year → the year's commission records appear
   immediately with the orange **Partial** badge (full-year amounts). They
   cannot be approved manually while Partial; the last period's payment
   approves them. Only that year's own payments trigger Partial — year 3
   stays Pending while year 1 pays.
5. Retry Post Royalty Payment on the same line → no duplicate entries or
   commissions.

### 2.4f In-charge realtime + consistency

1. New investment → pick a product whose project has default in-charge lines →
   the In-charge tab fills immediately (before saving) and the Live Pool
   Preview shows Year-1 %, Year-2+ % and the pool amount with its source
   (project vs product).
2. Set the In-charge % ONLY on the project while the product carries the core
   split → the Amount Split record's in-charge amount must use the PROJECT
   rate (same owner as the actual payout).

### 2.4g Investor Royalty Withdraw
1. Post a royalty payment → open the journal entry: Dr Royalty Expense /
   Cr **Investor Royalty Payable** (investor-tagged). No cash moves yet.
2. Investments → Royalty Withdraw → Investor Balances: the investor shows
   Accrued / Withdrawn / Ready / Royalties Remaining; searchable.
   - ☐ Ready equals the posted royalty total not yet withdrawn.
3. Click Withdraw (manager only) → prefilled withdrawal → Pay Withdrawal:
   - ☐ Entry: Dr Investor Royalty Payable / Cr Bank-Cash; Ready drops to 0.
   - ☐ Withdrawing more than Ready is blocked.
   - ☐ A paid withdrawal cannot be deleted.

### 2.4h Renewal years = royalty years (v19.0.2.0.31)
1. Confirm an investment with a 15-day implementation delay (Normal preset)
   and a 3-year yearly royalty tenure.
   - ☐ Royalty schedule: years 1–3. Renewal Commissions tab: years 2 and 3
     ONLY — no year 4.
   - ☐ Commission count for a 100k investment: 1 year-1 block + exactly 2
     renewal blocks (no third renewal block that can never approve).
2. On a DB upgraded from an older build: any phantom extra renewal year is
   Cancelled with a chatter note, its commissions Cancelled, and its
   Renewal-Year Company Adjustment split removed.

### 2.4i Investor royalty labeling + split totals (v19.0.2.0.32)
1. Post a royalty payment → open the resulting commission record for the
   investor (no employee).
   - ☐ Type shows "Investor Royalty", not "Direct Sales".
   - ☐ Commissions list grouped by Employee does NOT bucket it under "None"
     next to real employee direct-sale records.
   - ☐ Dashboard's Direct Sales analytics total does not include this amount.
2. Open Investments → an investment's Amount Splits (Initial + at least one
   Renewal-Year Company Adjustment row).
   - ☐ The Investment Amount column footer is NOT a sum of every row (it no
     longer shows a multiple of the real invested amount).
   - ☐ Company/Agency/Commission/In-charge column footers still sum
     correctly (those are real incremental amounts).

### 2.4j Special Bonus (SB) — investment side (v19.0.2.1.3)
Setup: a referrer whose upline chain has TWO employees of the SAME designation
(e.g. two Marketers), each designation with an active rule. On the project (or
product): In-charge Commission group → set Special Bonus % (Year 1) and
Renewal Special Bonus % (Year 2 Onward), directly below the In-charge fields.
Commission % auto-fills to make Company+Agency+In-charge+SB+Commission = 100.
1. Open a new investment under that project, pick the product:
   - ☐ On the **Special Bonus tab**, SB % (Year 1) and (Year 2 Onward)
     **pre-fill automatically** from the project/product default the moment the
     product is selected.
   - ☐ Live Pool Preview shows the pool amount (SB % of the investment amount).
   - ☐ Before confirm, the eligible list shows the FARTHER same-designation
     upline (the one who will be skipped), not the nearer one.
2. Leave SB % at the pre-filled default, then fund the investment:
   - ☐ On the Amount Splits page, Company matches the CONFIGURED value exactly
     (SB was already budgeted into Company at config time, so no shift when
     the sale uses the default).
3. Now try a DIFFERENT investment where you raise SB % on the investment above
   the configured default (e.g. config was 1%, set 3% on this sale):
   - ☐ Company on the Amount Splits page is reduced by exactly the difference
     (e.g. config Company 81 → sale Company 79 for a +2% SB override).
   - ☐ Company + Agency + Commission + In-charge + SB still totals exactly 100.
4. Auto Special Bonus (v19.0.2.1.15, default ON): on a FRESH investment (no
   manual SB line added yet), just set the referrer and project:
   - ☐ The SB tab auto-fills the eligible skipped upline(s) as recipients with
     an equal share each (e.g. 2 eligible people → 50%/50%, summing to 100%).
   - ☐ You can still edit or delete the auto-filled lines before confirming.
   - ☐ Once you've touched the SB lines (added/removed one), auto-fill never
     re-adds or changes anything — your manual selection is final.
   - ☐ Settings → Installment Management → turn Auto Special Bonus OFF (or
     set the project override to Disabled): a fresh investment now leaves the
     SB tab empty by default, same as before this version.
5. Add an SB recipient manually:
   - ☐ Picking the nearer employee (who gets normal commission) is REJECTED.
   - ☐ Picking the eligible skipped upline is accepted; total share can be < 100;
     a total over 100 is rejected.
6. Confirm:
   - ☐ Only the NEAREST of the duplicate designation appears in normal (Sale)
     commissions — the farther one does not.
   - ☐ The skipped upline is frozen in "Eligible Skipped Uplines" with its blocker.
   - ☐ An SB commission (share % of the pool) is created, Pending, 12.5% deducted.
7. Fund the investment:
   - ☐ The undistributed part of the SB pool appears as a "Special Bonus Company
     Adjustment" row on the Amount Splits page (per year), added to Company.
8. Post the year-1 royalty payment:
   - ☐ The year-1 SB commission approves automatically and links to the royalty line.
   - ☐ Year-2 SB stays Pending until the year-2 royalty is posted.
   - ☐ SB cannot be approved manually before its royalty is posted.

### 2.4k Special Bonus (SB) — installment plan (v19.0.2.1.3)
Setup: an installment plan whose salesperson's upline has two same-designation
employees (each with an active rule), under a project with a configured
Special Bonus %.
1. New plan, add a product from that project:
   - ☐ On the plan's **Special Bonus tab**, Special Bonus % pre-fills
     automatically from the project/product default.
   - ☐ The eligible list shows the skipped (farther) same-designation upline
     only; picking a normal-commission recipient is rejected.
2. Add the skipped upline as an SB recipient with a share, confirm the plan:
   - ☐ Only the nearest same-designation upline is paid normal commission; the
     farther one is skipped and frozen in "Eligible Skipped Uplines".
3. Collect a payment (register payment on an invoice):
   - ☐ An SB commission of (share % of SB % of the payment) is generated for the
     skipped upline and approved with that collection.
   - ☐ If the SB shares total under 100, the undistributed part is not paid (it
     stays with the company).

### 2.5 Terminate
1. Click Terminate. ☐ Pending royalty AND renewal lines become Cancelled.

---

## 3. Installment plan lifecycle

1. Installments → New plan: customer (phone + street required), employee, products,
   months; **In-charge tab**: add employees (shares must total 100).
2. Confirm. Expected:
   - ☐ Schedules generated (one per month).
   - ☐ In-charge tab shows the frozen In-charge % (project beats product).
   - ☐ Frozen Commission Structure created.
3. Record a payment (schedule → invoice → register payment). Expected:
   - ☐ Commission records per the payment-type stream (booking/down/installment)
     for the seller's upline, from the frozen structure.
   - ☐ In-charge records: frozen % of the payment, split by share %.
   - ☐ All records carry the company deduction (Gross / Deduction / Net).
4. Promote the employee, pay another installment. ☐ Rates unchanged (paid as sold).

---

## 4. Withdrawal + accounting

1. Approve some commission records (Commissions → Commission Records → Approve).
2. Commissions → Withdrawals → New: employee, type Full.
   - ☐ Available Balance equals the NET (after deduction) of approved commissions.
3. Submit → Approve. Expected:
   - ☐ Purchase receipt (bill) auto-created with TWO lines when a deduction exists:
     gross commission (positive) + Company Commission Retention (negative).
   - ☐ Journal items: Dr Commission Expense (gross) / Cr Commission Retention
     Income (deduction) / Cr Account Payable (net).
4. Print → **Withdrawal Slip**. ☐ PDF lists each commission with stream, gross,
   deduction (with %), net; summary = Earned − Retention = Net; signature blocks.
5. Pay the bill, then Mark Paid on the withdrawal. ☐ States sync.

---

## 4b. Employee Balance Adjustments

1. Settings → Installment Management → Employee Balance Adjustments: check the
   journal + 3 accounts are filled (auto-provisioned); leave "Allow Negative
   Commission Balance" OFF for now.
2. Commissions → Balance Adjustments → New: pick an employee with approved
   commissions, Type = Debit, Category = Purchase, amount less than their
   balance, a reason. Confirm.
   - ☐ Balance drops immediately; the Commissions Consumed tab lists the
     recovered records; a posted journal entry exists (Dr Commission Expense /
     Cr Retention Income / Cr Employee Advances).
3. Try a debit LARGER than the balance. ☐ Blocked with a message pointing at
   the Settings toggle.
4. Enable "Allow Negative Commission Balance", retry.
   - ☐ Confirms; the uncovered part shows as Open Amount; the employee's
     balance is negative (red on the Employee Balances page).
   - ☐ Approve a new commission for that employee → the open debit settles
     automatically and the balance recovers.
5. Type = Credit (bonus): confirm, then make a full withdrawal.
   - ☐ Withdrawal balance includes the bonus; after approval the withdrawal
     shows "Paid From Balance Credits"; its bill has an Employee Balance
     Clearing line; the credit adjustment shows Settled.
6. Commissions → Employee Balances (also the button on the dashboard's
   Withdrawals card): ☐ every commission-enabled employee with earned /
   withdrawn / adjustments / available balance; negatives in red.
7. ☐ Confirmed adjustments cannot be deleted; employee form has an
   Adjustments smart button listing their full history.

## 5. Record pages & reports

- ☐ Investments → Amount Splits: initial splits + renewal adjustments (filter by Type);
  Print → Amount Split Report gives a PDF with the In-charge column.
- ☐ Investments → Amount Split Report (wizard): date range → PDF and Excel both download.
- ☐ Investments → In-charge Commissions AND Commissions → In-charge Commissions:
  filtered record pages (investment vs installment).
- ☐ In-charge Report wizard (under both menus): date range, source filter,
  employee/project filters → PDF and Excel.
- ☐ (v19.0.2.1.16) Investments → Special Bonus AND Commissions → Special Bonus:
  filtered record pages (investment vs installment), same as In-charge.
- ☐ (v19.0.2.1.16) Special Bonus Report wizard (under both menus): date range,
  source filter, employee/project filters → PDF and Excel.
- ☐ Smart buttons: In-charge on investment + plan forms; Amount Splits on
  product / project / employee / contact.

---

## 6. Guard-rail quick list (each must show a blocking error)

| # | Action | Expected error |
|---|--------|----------------|
| 1 | Split percents totalling ≠ 100 | "…must total 100%…" |
| 2 | Commission % ≠ Σ designation INVEST rates (either side) | balance message |
| 3 | In-charge shares ≠ 100 on confirm | "…must total exactly 100%…" |
| 4 | In-charge configured, no lines, confirm | "…no in-charge employees are added…" |
| 5 | Above Base Price method without base price | "Set a positive In-charge Base Price…" |
| 6 | Investment below min / above max amount | min/max message |
| 7 | Register funding twice | "Funding is already posted…" |
| 8 | Confirm plan without products / without customer phone/street | respective message |
| 9 | Withdrawal above available (net) balance | balance message |
| 10 | Delete a confirmed investment | "…Terminate the investment first…" |
| 11 | Confirm an investment whose royalty resolves to 0.00% | "…Set a valid Royalty Percentage…" |
| 12 | Save a preset project with blank allocation | message naming the missing fields |
| 13 | Reset to Draft on a funded investment | "…funding is already posted…" |
| 14 | Save in-charge lines (any of the 3 models) totalling ≠ 100 | "…must total exactly 100%…" (fires on save, not just confirm) |
| 15 | Confirm an investment with no Referred By employee | "…drives the whole commission cascade…" |
| 16 | Set First-Period Extra % above the project's cap, or as a non-manager | cap message / permission error |
| 17 | Reset to Draft on a plan with a posted invoice | "…already has posted invoice(s)…" |

---

## 6b. Display checks (from the Maryland2 QA report)

- ☐ Dashboard: toggle Light/Dark with the in-page switch — labels stay readable
  in BOTH, including when the OS itself is in dark mode (BUG_001).
- ☐ Customers & Settings → All Customers lists every customer the dashboard
  counts; "Has Installment Plans" filter narrows it (BUG_002).
- ☐ Royalty Schedule: open lines/projects from the list — no front-end error;
  totals row renders (BUG_008). Cancelled lines hidden unless the Cancelled
  filter is enabled (ENH_011).
- ☐ In-charge Commissions show Commission Type "In-Charge Commission" (BUG_012).
- ☐ Funded investment shows its Receipt Journal (BUG_013).
- ☐ Deduction rounding: per-record rounding is the documented policy — totals can
  differ from document-level 12.5% by cents, like per-line tax rounding (BUG_015).
- ☐ Confirming an investment where one employee sits at several cascade levels
  posts a chatter warning with the combined % (ENH_014).
- ☐ Approving a renewal-year commission while any royalty period due before it
  is unpaid → blocking error naming the royalty schedule (issue #61,
  v19.0.2.0.24). Works for manual, bulk and RPC approval.
- ☐ Re-clicking Post Royalty Payment on a paid line → returns the existing
  entry, never a duplicate move/commission.

## 7. Crons to watch (Settings → Technical → Scheduled Actions)

| Cron | What it does |
|---|---|
| Process due royalty lines | pays investor royalty + staff cascade when a line matures |
| Distribute renewal commissions | pays yearly renewal + in-charge, records company saving |
| Payment reminders | SMS/email before due dates |
| Auto-create withdrawals | monthly net-balance withdrawals when enabled |
| Sync invoice payment status | keeps schedules in step with invoices |

One failing record must not stop the rest (savepoint per record) — check the log
and the record's chatter for the error message.
