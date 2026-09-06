# QA_GUIDE.md — Manual Testing Checklist

Step-by-step manual tests for a human QA (no coding needed). Do them in order —
later sections reuse data from earlier ones. Use a test database, or the DEMO
records (everything prefixed "DEMO") on the main DB.

**Login**: admin / admin. **Menus used**: Installments, Commissions, Investments,
Real Estate Projects, Settings → Installment Management.

Last verified: 2026-07-10 on v19.0.2.0.16 (24/24 automated master checks + 18-test suite green).

---

## 1. Configuration

### 1.1 Designation Commission Rules
1. Commissions → Designation Commission Rules → New.
2. Pick a Designation (Job Position), optionally a Project (project rules override global).
3. Add lines per payment type. For **Investment Sale (INVEST)** set a percent rate.
4. For **Renewal Commission (INVEST_TRAIL)**, open the line (arrow icon) and fill the
   **Year Rates** table: Year 2 = 2%, Year 3 = 1%, etc. (years start at 2).
   - ☐ Saving a year below 2 or a negative rate is blocked.

### 1.2 Project / Product Amount Split (the 100% equation)
1. Real Estate Projects → open a project → Amount Split group.
2. Set Company % + Agency % + Commission % + In-charge % — they MUST total 100.
   - ☐ A total ≠ 100 is blocked with a clear message.
   - ☐ Commission % must equal the sum of all designation INVEST rates for the
     project; a mismatch is blocked (try changing either side).
3. Same fields exist on the investment product; **project overrides product**.
4. Special Bonus % is visible but readonly 0 (inactive by owner instruction).

### 1.3 In-charge configuration
1. On the project (or product): In-charge Commission group.
2. Method **Percent of Amount** (in the 100% equation) or **Above Base Price**
   (needs a Base Price; pays % of the amount above it; outside the equation).
   - ☐ Above Base Price without a positive base price is blocked.
3. Optional **Declines in Renewal Years** + year table (Year 2 = 0.75 …).

### 1.4 Company Commission Deduction (service charge)
1. Settings → Installment Management → Company Commission Deduction % (default 12.5).
2. Optional overrides on project/product (Amount Split group). Project > product > system.
3. Check **Commission Retention Income** and **Commission Expense** accounts are set
   (auto-provisioned on install; Settings shows them).

---

## 2. Investment lifecycle

### 2.1 Sell an investment
1. Investments → Investment Records → New: investor (needs phone + street),
   investment product, project, amount, duration, **Referred By** employee.
2. **In-charge tab**: add employees + share %.
   - ☐ Confirm is blocked when shares ≠ 100 (e.g. 50+25).
   - ☐ Confirm is blocked when in-charge is configured but no lines added.
3. Click **Confirm**. Expected:
   - ☐ Commission Structure tab fills with frozen rows (incl. one row per renewal year).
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
   - ☐ Amounts still follow the FROZEN rates from confirmation, not the new ones.

### 2.4 Renewal years + company saving
1. On a renewal line click **Distribute Now** (or backdate its due date and wait for
   the daily cron). Expected:
   - ☐ invest_renewal records at that year's frozen designation rates.
   - ☐ in-charge records at that year's frozen in-charge rate.
   - ☐ A **Renewal-Year Company Adjustment** appears in Amount Splits with a note
     explaining the saved amount (year-1 pool − paid this year → company keeps it).
   - ☐ A year with no configured rates pays 0 and the full pool goes to company.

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

## 5. Record pages & reports

- ☐ Investments → Amount Splits: initial splits + renewal adjustments (filter by Type);
  Print → Amount Split Report gives a PDF with the In-charge column.
- ☐ Investments → Amount Split Report (wizard): date range → PDF and Excel both download.
- ☐ Investments → In-charge Commissions AND Commissions → In-charge Commissions:
  filtered record pages (investment vs installment).
- ☐ In-charge Report wizard (under both menus): date range, source filter,
  employee/project filters → PDF and Excel.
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

---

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
