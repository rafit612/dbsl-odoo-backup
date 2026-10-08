## 19.0.1.12.0 (2026-09-28) — one investor, one investment (Kashem Vi list)

Some investors had been entered as several investments — one per customer ID,
one per instalment of their money. The Kashem Vi list names 36 investors whose
50 extra investments (৳1.3 crore) are merged into one each.

### Added
- **Consolidate** (`investment.record._a2z_consolidate`): duplicates are archived
  as Deleted (record kept, "Merged Into" set); every commission type on them
  cancelled; royalty and renewal schedules cancelled; amount splits and in-charge
  pools archived. **Their cash receipts are kept** — the money really came in, so
  the bank ledger still matches the bank statement — and their investor liability
  is moved to the main investor by a transfer entry. The main investment is reset,
  its amount set to the total, and confirmed and funded again **on its original
  funding date, re-using its original receipt**: no new money is posted, the royalty
  calendar does not move, and split and commissions are rebuilt at the full amount.
- **Recovery of commission already withdrawn**: one debit "Correction" adjustment
  per employee with the investments and withdrawals it came from, preceded by a
  claim entry (Dr Employee Advances / Cr Commission Expense) so installment_
  management's own settlement nets the account to zero. Each withdrawal concerned
  gets a note saying why part of it is recovered. A batch recovers once, at the
  end, so a recovery can never settle against a commission about to be cancelled.
- **Chatter**: a change log (what was undone, what was rebuilt), who entered each
  investment and who posted its funding, and a note in Bangla for the person who
  entered it — what went wrong, what could have happened, what was fixed, and that
  investments in Odoo are never entered in instalments. That person also gets one
  summary notification.
- `investment.amount.split` gains `active` so archived splits leave every report.
- Delete Investment and Reset share the same unwind; both archive splits now.

### Fixed along the way
- installment_management generates the year-1 Investment Sale, In-charge and
  Special Bonus commissions only if the investment has none at all — cancelled
  ones included. A rebuilt investment would have silently lost them (8.9% of the
  commission). The old rows are hidden for the length of the rebuild only.

### Verified on a copy of production (28 Sep)
36 investors, 0 failures: commissions before ৳3,00,72,675.00 = after, for every
investor; bank/cash lines untouched; withdrawn ৳5,74,923.81 = recovered, all eight
recoveries settled; expense and retention accounts unchanged (±0.12 rounding).

