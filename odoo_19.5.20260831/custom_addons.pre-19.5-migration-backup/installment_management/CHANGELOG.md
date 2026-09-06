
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
