# Shell functional tests

Not part of the automated suite (not imported). Pipe into an Odoo shell against a
scratch DB — each script ends with `env.cr.rollback()` so nothing persists:

    cd .../odoo-19.0.post20260626
    ../venv/bin/python -m odoo shell -c ../odoo.conf -d test_fresh_full --db_host /tmp \
        --log-level warn < custom_addons/installment_management/tests/shell/master_test.py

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

`test_sb_designation_rules.py` — 17-scenario verification of v19.0.2.1.27's
Special Bonus redesign: `designation.sb.rule.find_rule` global-fallback and
project-override resolution (mirrors `designation.commission.rule`); the
`(designation, project)` uniqueness constraint; a 3-person Deputy Director
duplicate group splits its configured rate with exact last-one-absorbs-the-
remainder rounding; a single-person Assistant Director group is distributed
independently of the Deputy Director group (different designations never
share one pool); every frozen line records which designation/rule it came
from; an SB-eligible designation with NO configured rule gets 0% and posts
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
