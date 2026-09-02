# Shell functional tests

Not part of the automated suite (not imported). Pipe into an Odoo shell against a
scratch DB — each script ends with `env.cr.rollback()` so nothing persists:

    cd .../odoo-19.0.post20260626
    ../venv/bin/python -m odoo shell -c ../odoo.conf -d test_fresh_full --db_host /tmp \
        --log-level warn < custom_addons/installment_management/tests/shell/master_test.py

`test_commission_balance_split.py` — 11-scenario verification of
v19.0.2.1.33's Commission Balance Split: combined mode (the default) pools
every stream type exactly as before this feature existed, with no cadence
restriction; flipping `use_combined_commission_balance` off splits the
balance into 4 categories (Direct/Normal, In-charge, Special Bonus, Extra
Commission) that always sum back to the existing grand total exactly, even
with an open credit adjustment folded into the `direct` bucket; a withdrawal
created in split mode without `balance_category` is rejected; a monthly
cadence on In-charge blocks a same-category repeat withdrawal with a
`UserError` naming the exact next eligible date, while a different category
(cadence=anytime) is completely unaffected in the same run; a custom 7-day
cadence blocks on day 6 and allows exactly on day 7 (inclusive boundary);
the pre-existing Loan/Advance feature (`commission.balance.adjustment`,
category='loan') is proven to stay category-agnostic even in split mode
(settles from whatever commission is available); its new printable "Balance
Adjustment Voucher" report renders; and a per-category `_read_balance_totals`
query correctly isolates only that category's paid-withdrawn portion.

`test_agency_deduction_rename_and_sb_records.py` — 11-scenario verification
of v19.0.2.1.16 (updated for v19.0.2.1.27's SB redesign): every renamed
field's `.string` checked directly against the model
(`res.config.settings.commission_deduction_percent` → "Agency Deduction %",
`commission_retention_income_account_id` → "Agency Retention Income
Account", `commission.record.deduction_percent` → "Agency Deduction %"); the
actual `account.account` row is renamed "Agency Retention Income"; the
underlying `config_parameter` key/value is proven untouched by the rename;
the new Special Bonus dedicated list actions/menus exist with the correct
`stream_type='special_bonus'` domain and are wired to the right menu items;
a confirmed investment (with a `designation.sb.rule` configured for the
skipped designation, since v19.0.2.1.27 requires a rule to pay anything) is
proven reportable through the new `sb.report.wizard` in BOTH PDF and Excel
format. Handles the pre-existing "Configure your document layout" dialog
gotcha (AGENTS.md #11) on a fresh DB's first PDF print.

`test_auto_special_bonus.py.superseded` — RETIRED (do not run) by
v19.0.2.1.27's Special Bonus redesign: the `auto_special_bonus` toggle it
tested (auto-fill vs. manual picking) was removed entirely — SB is now
always fully automatic, computed per-designation. Kept on disk renamed, not
deleted, for historical reference only. See `test_sb_designation_rules.py`
for the replacement coverage.

`test_sb_designation_rules.py` — 18-scenario verification of v19.0.2.1.27's
Special Bonus redesign: `designation.sb.rule.find_rule` global-fallback and
project-override resolution (mirrors `designation.commission.rule`); the
`(designation, project)` uniqueness constraint; a 3-person Deputy Director
duplicate group splits its configured rate with exact last-one-absorbs-the-
remainder rounding; a single-person Assistant Director group is distributed
independently of the Deputy Director group (different designations never
share one pool); every frozen line records which designation/rule it came
from; **renewal-year distribution pays Special Bonus EXACTLY ONCE, at the
renewal rate — regression test for a real production bug (v19.0.2.1.31)
where a legacy/new sibling `if` guard in `distribute_renewal()` double-paid
every renewal year**; an SB-eligible designation with NO configured rule gets 0% and posts
exactly one non-blocking chatter note per generation pass (Year 1, plus
each renewal year); a pre-existing manually-created (legacy `share_percent`)
SB line is never touched by the new generator and pays via the EXACT old
pool/share formula (byte-for-byte, proving the additive/zero-migration
design); Year-2-onward correctly uses each designation's separate
`sb_renewal_rate`; and — the critical regression — an installment plan's
SECOND payment reuses the exact same frozen `sb_rate` even after the
underlying `designation.sb.rule` was edited in between, proving "frozen
once, applied every payment" holds. Also verifies the non-blocking
`sb_designation_total`/`sb_designation_status` soft-warning badge never
raises in any of the three (match/below/above) states.

`test_extra_commission_recipient_lines.py` — 11-scenario verification of
v19.0.2.1.29's Extra Commission redesign, updated for v19.0.2.1.32 and
v19.0.2.1.34: an employee with NO recipient lines pays NOBODY at all (not
even themselves — the old pay-self fallback was removed at the owner's
explicit request); lines summing exactly to the declared percent split the
payout correctly and both the frozen structure row and the resulting
`commission.record` carry `source_employee_id` pointing at the entitled
employee, not the recipient; lines summing below/above never raise, only the
informational status text differs; `every_year` scope with a recipient line
repeats correctly at year 2, still audit-trailing to the source employee;
Extra Commission's Agency deduction is frozen at CONFIRM (before funding
even exists) and is a REAL reduction of the Agency % used in that sale's
100% split (e.g. Agency 5% - Extra Commission 2% = a real 3%/3000 on a
100000 sale, Company absorbing the difference) — not merely an informational
note next to an unchanged Agency amount, and the old separate
`extra_commission_adjustment` split row no longer gets created at all; a
later admin change to the project's Agency % or the employee's Extra
Commission % does NOT retroactively change an already-confirmed sale's
frozen numbers; Extra Commission exceeding Agency's base % floors Agency at
0% (never negative) with a soft, non-blocking `extra_commission_agency_status`
warning; and the installment-plan side gets the identical recipient-line
split with no Agency-adjustment concept at all (plans have no
Company/Agency/Administration split). `test_extra_commission.py`
(v19.0.2.1.22, updated v19.0.2.1.32) covers the same additive-on-top-of-
normal-commission mechanics using one recipient per manager, plus an
explicit regression proving a percent set with no recipients creates no row
at all; updated again for v19.0.2.1.35 with a scenario proving Year 1 and
Year 2+ can now genuinely use different rates (`extra_commission_renewal_percent`
/ recipient line `renewal_percent`) — the real bug being that Year 2 used to
silently copy Year 1's rate forever — plus a zero-migration check that
leaving the new fields unset still repeats the Year-1 rate exactly.

`test_administration_account.py` — 8-scenario verification of v19.0.2.1.14: the
Administration Payable and Administration Retention Income accounts are
auto-provisioned; the system-default Administration Deduction % is 0 (no
retroactive change); Commission % auto-computes correctly with Administration
in the 6-bucket equation; all six buckets (Company/Agency/Administration/
Commission/In-charge/SB) sum to exactly the investment amount; the funding
journal entry actually credits Administration Payable for the right amount; a
project with NO Administration % configured is completely unaffected
(explicit backward-compatibility check); `commission.record` freezes both the
Company AND Administration deductions at earn time and `net_amount` subtracts
both; an already-earned commission stays frozen after a later config change.

`master_test.py` — 28-scenario end-to-end pass over both lifecycles (investment +
installment), all money guards, crons, withdrawal accounting, and reports.
Split-percent guards updated for v19.0.2.1.5 (one-way designation validation):
changing Company alone on a project now ALWAYS succeeds (Commission
self-rebalances, total stays 100) — it's shown only as an informational
mismatch against the designation rules, never a save-blocker; a genuine "must
total 100%" failure now requires the other four buckets (Company/Agency/
In-charge/SB) alone to exceed 100; the designation-vs-Commission match itself
moved entirely to the rule side — editing a designation rule LINE that would
desync an affected project is still blocked. Grants both `group_installment_
manager` AND `group_investment_admin` up front (v19.0.2.1.6 — every project/
investment fixture here sets a real royalty rate, which is now Investment
Admin-only). Last green: 2026-07-22 on v19.0.2.1.6.

`test_referral_search_and_pdf.py` — 20-scenario verification of v19.0.2.1.11
through v19.0.2.1.13: `hr.employee.name_search` widened to also match mobile
phone, work phone, work/private email, and (only when `employee_information_a2z`
is installed) the legacy Agent ID, while still matching by name and never
raising `AccessError` for a non-HR user; the Investment Plan and Installment
Plan PDF reports both render without error; `res.partner.name_search` widened
to find a customer via their referring agent's mobile/Agent ID (sudo'd
derivation, verified it does NOT raise for a user without Investment/
Installment access); `referral_upline_ids`/`referral_upline_display` on both
`investment.record` and `installment.plan` computed correctly across a
2-level manager chain; direct **domain-search** assertions (`search([('field',
'ilike', value)])`, the actual list-view search-bar code path — NOT the
Many2one picker) proving `referrer_contact_search`/`investor_contact_search`/
`customer_contact_search` genuinely match by mobile/email/Agent ID, unlike the
plain `employee_id`/`partner_id`/`referrer_employee_id` fields which only
match by name via that path (see AGENTS.md gotcha #19); `get_views` smoke on
both search views. Run it twice if you want to check the Agent ID branch —
once with only `installment_management` installed (branch is skipped, soft
dependency confirmed) and once with `employee_information_form` +
`employee_information_a2z` also installed
(`-i employee_information_form,employee_information_a2z`).

`test_permission_split.py` — 10-scenario verification of the Installment/
Investment permission split and Royalty rate gating (v19.0.2.1.6): the two
axes are independent (Installment Manager does not imply Investment Manager,
and vice versa) with an intact User→Manager→Admin hierarchy on each; a user
granted only Installment Manager does not get Investment Manager; Investment
Manager (not Admin) is blocked from setting a real Royalty Percent on a
product, project, or investment directly, but an ordinary product create with
NO royalty rate at all is never blocked (the ORM's harmless `default='percent'`
injection is not mistaken for a real value); Investment Admin can set it;
Manager cannot flip `royalty_type` alone via write() (closing the gap of
silently activating a pre-existing Fixed Royalty Amount without touching a
number — CREATE has a default-injection exemption, WRITE does not); Royalty
Tenure/Interval remain editable by Manager, unlike the rate itself. Last
green: 2026-07-22.

`test_unsettled_amount_destination.py` — verifies global default →
project override → frozen investment routing, plus precision-safe rate math.
The global Company/Agency selection is copied only to newly created projects;
each project remains independent and Agency requires its own partner. Special
Bonus leftovers and unassigned In-charge pools follow the route frozen on the
investment at confirmation, even when the project is changed later. It also
checks that a 4-decimal `Commission Rate` accuracy produces the correct split
remainder. Added for 19.0.2.1.10.

`test_qa_fixes_maryland2.py` — 13-scenario verification of the Maryland2 QA
bug-report fixes (v19.0.2.0.17). Last green: 2026-07-16.

`test_followup_fixes.py` — 15-scenario verification of the owner's follow-up fixes after
the Maryland2 QA pass (v19.0.2.0.18/.19): in-charge 100% enforced at save time (not just
confirm) on all 3 line models, royalty fields readonly, Reset to Draft on installment
plans (SO cancellation), product type auto-sync, referrer required, First-Period Extra %
relocated to investment-level with delay calc + approval snapshot. Last green: 2026-07-19.

`test_commission_permissions.py` — reproduces (and verifies the fix for) the
"commissions stuck pending / never created" bug: a non-manager user (only
`group_installment_user` + standard Invoicing rights) records an invoice
payment. Before v19.0.2.0.20 this silently created zero commission records
(ir.rule + ACL denial swallowed by a blanket `except Exception`); after the
fix the whole `_installment_invoice_change_hooks` → `_generate_commissions_for_invoice`
chain runs under `sudo()` since it's a system side effect, not a manual CRUD
action gated by the triggering user's own record visibility. Last green: 2026-07-19.

`test_balance_adjustment.py` — 13-scenario verification of Employee Balance
Adjustments (v19.0.2.0.21): debit recovery from commissions with the
Dr Expense/Cr Retention/Cr Advances entry, negative balance + auto-recovery on
new commission approval, credit (bonus) grant + payout through a withdrawal
with the clearing line, clearing account netting to zero, guards. Last green: 2026-07-19.

`test_royalty_approval.py` — 26-scenario verification of royalty-driven
commission approval (v19.0.2.0.24): onchange shows project default in-charge
people + live pool preview before saving; split in-charge % always matches the
resolved config owner; year-1 commissions Pending at confirm → auto-approved at
funding posting; renewal cron distributes but leaves commissions Pending while
the backing royalty is unpaid; manual approval blocked server-side (issue #61);
royalty payment posting auto-approves + links (royalty_line_id) the year's
employee and in-charge commissions; investor royalty row still created; retry
idempotency; later years stay gated; confirm+funding survive a polluted default_state context (v19.0.2.0.25 hotfix); an implementation delay never
adds a renewal year past the royalty tenure (v19.0.2.0.31 regression — renewal
years exactly [2, 3] on a 3-year tenure, no orphan commissions); the
investor's own royalty payout is labeled `investor_royalty`, not
`direct`/"Direct Sales" (v19.0.2.0.32). Last green: 2026-07-20.

`test_special_bonus.py` — 27-scenario verification of Special Bonus, configured
on project/product as a pre-filling default and adjustable per sale, on BOTH
sides (v19.0.2.1.4). Investment (16 + 4 config): SB % entered on the
investment; nearest-per-designation dedup skips the duplicate Marketer from
normal commission and freezes it as an SB candidate; SB lines reject a
normal-commission recipient and shares over 100; a valid skipped upline gets 60%
of the SB pool (600 of 1000), 12.5% deduction applies (net 525); SB is carved
from company (initial split company 90%->89%, SB 1%, total 100); the
undistributed 40% (400/year) is recorded as company `sb_adjustment` splits;
renewal-year SB frozen and distributed; SB approves only when its year's royalty
payment posts; project Commission % auto-COMPUTES (real stored compute field,
not onchange) from a plain write() with SB in the formula
(100-Company-Agency-In-charge-SB=12); new investment SB % pre-fills from the
project default on product selection; sale SB == config default leaves Company
unchanged; sale SB overridden above the config default shifts Company by
exactly the difference and the split still totals 100. Installment plan (5 + 1
config): SB % on the plan; dedup freezes the skipped Marketer; SB line rejects a
normal recipient; the plan BOOK cascade skips the duplicate upline; a 50000
payment distributes SB pool 500, 60% = 300 to the skipped upline (undistributed
200 to company); new plan SB % pre-fills from the project default. Regression
(1): the exact reported "Project Alpha" bug — Commission showed 10.00 on
screen but saved as 90% total because it was onchange-only — now saves
correctly with Commission auto-computed to 10 and total exactly 100. Last
green: 2026-07-20.

## test_workflow_rights_and_withdrawal_pdf.py — 22 scenarios (v19.0.2.1.58)

Confirm / Post Funding as default-granted, admin-removable rights, and the two
withdrawal PDFs. Proves: both rights render as checkboxes (no `privilege_id`)
and are NOT implied by any tier — which is precisely what makes them removable;
the v58 migration granted them to every existing tier holder and to
`base.default_user_group`, with a one-shot flag PER right; an investment user
holding them can confirm AND post funding end-to-end; with a right removed the
user is blocked, the message names the exact checkbox, and the record is
untouched; each right gates independently; sudo/system callers pass through;
both buttons are stripped from the form arch for a blocked user. Then: the
withdrawal form hides `total_commission_earned`/`total_commission_deducted`
from a normal user and shows them to a manager; two Print entries exist (the
employee one ungated, the internal one Manager-only); the employee PDF has no
"Company Retention" row, no "Gross Commission" column and no internal banner
while still showing Net; the internal PDF is stamped "INTERNAL COPY"; and
rendering the internal report directly — the `/report/pdf/...` URL a
`group_ids`-only gate would NOT stop — raises AccessError for a normal user
while their own employee copy still works. Last green: 2026-08-20.

## test_batch_exports.py — 35 scenarios (v19.0.2.1.58)

Batch PDF + Excel downloads for commission records and investment plans, on a
2-projects x 2-products fixture so the nesting is real. Proves: the commission
report nests all six requested levels (project → product → status → commission
type → designation → employee); every record lands in exactly one leaf band,
none lost or double-counted; every band subtotal equals the sum of its children
and the top bands sum to the grand total (a subtotal can never disagree with its
own rows); per-band shares sum to 100%; the OLD single-level `{group_by: state}`
call is unchanged. Both PDFs render a real `%PDF` file in one document (the
batch handling), and both Excel workbooks contain their two sheets with the real
band labels, headers and GRAND TOTAL rows — checked by reading `sharedStrings`
out of the .xlsx, not by trusting the byte count. Filters narrow the selection;
an empty selection and a no-grouping-level selection are both refused with a
clear message. Investment plans: the list-view path exports exactly the ticked
rows, unticking "include journal & bank/MFS details" really removes the account
numbers from the Excel as well as the PDF, and "only the plans I selected" with
nothing selected explains itself instead of dumping the database. Permissions:
a plain investment user is blocked even holding the download right (the Manager
tier is still required — two conditions, not one); a manager with the right
removed is blocked and told which checkbox to re-tick; a manager with NO
accounting rights at all still gets the full export, minus the journal/receipt
columns and plus a note saying why — and granting them Accounting > Billing
mid-test makes those columns appear and the note disappear, proving the
behaviour is permission-driven and not hard-coded; and both menu entries are
genuinely hidden via `_visible_menu_ids()`. Last green: 2026-08-20.

### `test_invoice_lookup.py` — "Get by Invoice" (v19.0.2.1.77, 34 scenarios)
Covers the whole A2Z voucher path. Normalisation: every form an employee might
type ("1323", "insv-1323", "INSV-00001323") lands on `INSV-001323`, which is
the only form the live endpoint matches. Blocking: an `Installment Payment`
voucher — what every live INSV- voucher actually is — is refused with a warning
naming its real type, and the refusal happens before anything is written, so no
half-created contact is left behind; hand-picking a non-investment product is
refused too. Parsing: string amounts with commas, `"0000-00-00"` dates and null
cheque fields. Mapping: collection date → funding date, Cash → cash journal,
a cheque naming "City Bank" → the City Bank journal (and an unknown bank →
prompt, not a guess). Permissions: an admin may create a missing product or
journal, a plain Investment User may not and is told exactly what to ask for.
Locking: amount/funding date/tenure/journal are refused by the SERVER on an
invoice-sourced record — an RPC write bypasses the form's readonly and this
does not — while a no-op write still succeeds so funding registration is not
broken, and manual records are untouched. Also: a reused voucher points at the
existing investment, an existing contact is connected rather than duplicated
(including one that predates the A2Z ID, which adopts it), and "Referred By" is
asked for because the API does not send it. The API is monkeypatched on the
CLASS — the live INSV- series holds no Investment Collection voucher to fetch.
Last green: 2026-08-30.

### `test_invoice_traceability.py` — trace an invoice through everything (v19.0.2.1.78, 23 scenarios)
Confirms and funds a real invoice-sourced investment, then demands every
derived record back by voucher alone: royalty schedule, renewal years,
commissions, frozen commission structure, company/agency/administration split,
accounting entries, in-charge. The split check sums across rows and requires
agency AND administration money specifically to be non-zero — checking only the
first row passed while both were 0, which proved nothing. In-charge is covered
on both branches: recipients configured (in-charge lines) and no recipients (a
second invoice, which freezes an unallocated pool). Search is proven from every
angle including the short form "4242", with negative controls: the royalty-
withdrawal search must not match an unrelated investor, and the commission-
withdrawal search must return exactly the one payout containing money from that
invoice. Also the customer smart button (counts both invoices of one customer,
zero for a contact with none) and the relaxed lock (tenure and journal
editable, amount still frozen). Last green: 2026-08-30.

### `test_royalty_schedule_month_end.py` — month-end schedules (v19.0.2.1.82, 6 scenarios)
Pins the phantom-period fix. A 3-year/6-month royalty must give exactly 6
periods for every funding day 28-31 Aug (the 30th and 31st used to give 7);
30 Aug must clamp to 28 Feb but return to 30 Aug, not stay on the 28th; the
final period must land exactly on the maturity date so there is no stub to pay
an extra royalty on; monthly from 31 Jan must give exactly 12 periods ending on
31 Jan; an ordinary mid-month yearly schedule must be byte-identical to before
(the fix touches only dates a short month cannot hold); and the total royalty
promised must be the same whether funded on the 28th or the 30th — the phantom
period was real money. Last green: 2026-08-30.

### `test_invoice_live_contract.py` — the intended A2Z payload (v19.0.2.1.85, 8 scenarios)
Uses the response the owner supplied for INSV-001323, copied verbatim. It
differs from today's live response in ways that would break naive parsing:
amounts and tenure arrive as real JSON NUMBERS rather than strings, and
cheque_no/bank arrive as "" rather than null. Proves both shapes parse, that a
cash collection with cheque_no="" is not mistaken for a cheque, that the type
gate accepts it (today's live INSV-001323 is an Installment Payment and is
blocked), and that the whole flow runs on it: contact created with mobile and
email, Customer ID filled from the invoice alone, 200,000 / 2026-08-30 /
5 years, auto-confirmed, 5 royalty periods. Also that the same voucher fetched
twice warns instead of creating a second investment. Last green: 2026-08-30.

### `test_multi_company.py` — multi-company isolation (v19.0.2.1.94, 8 scenarios)
Creates a second company and proves the three failures this release fixes.
Accounting: a legacy `ir.config_parameter` account still resolves for its own
company (the backward-compatibility guarantee), a company's own setting beats
it, and company B is REFUSED company A's globally-configured account rather
than handed it. Rates: `find_rule` returns each company its own designation
rule, and a company with no rule of its own falls back to the SHARED rule, never
to another company's. Isolation: a user whose only company is B cannot read a
company-A commission record. Balances: an employee's totals count only their own
company's commission — including the deliberate case of a company-A row stamped
onto a company-B employee — and a mixed-company batch reads each employee against
their own company rather than a union of both.
