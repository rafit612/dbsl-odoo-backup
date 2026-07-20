# Shell functional tests

Not part of the automated suite (not imported). Pipe into an Odoo shell against a
scratch DB — each script ends with `env.cr.rollback()` so nothing persists:

    cd .../odoo-19.0.post20260626
    ../venv/bin/python -m odoo shell -c ../odoo.conf -d test_fresh_full --db_host /tmp \
        --log-level warn < custom_addons/installment_management/tests/shell/master_test.py

`master_test.py` — 24-scenario end-to-end pass over both lifecycles (investment +
installment), all money guards, crons, withdrawal accounting, and reports.
Last green: 2026-07-10 on v19.0.2.0.16.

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
