# -*- coding: utf-8 -*-
"""
Step 100 — put the wrongly-journalled entries right, and post what nothing
else in Odoo represents

Two problems, found by comparing the mother software's own trial balance
against Odoo's, account by account.

**1. Twenty-six vouchers are in the wrong journal.** Step 97 looked its journal
up by NAME while step 11 uses the journal CODE. Every unmatched voucher fell
through to whichever A2Z journal sorts first, so 24 Payment Vouchers, and the
three vouchers step 95 rebuilt, are all sitting in "A2Z Booking Extend". Step
97 is fixed; this moves the records that were already created.

**2. Thirty-three draft entries have no counterpart anywhere in Odoo.** Every
other draft entry describes money that the invoice-and-payment layer also
describes, which is exactly why the migration leaves them unposted — posting
both would count the same taka twice. These thirty-three do not: they touch
neither the receivable (1010) nor Sales (3001), and their own accounts —
Commission received, Advance Commission, Stamp Fees, Agent Salary Advance,
Construction Material — carry nothing posted at all.

Leaving them in draft does not protect anything. It simply keeps BDT 2,250,498
of real income and expense out of the books. Their peers in A2Z Payment
Voucher (19,755 entries) and A2Z Miscellaneous (129) are posted already; these
belong with them.

The two one-sided vouchers are posted too, with their missing side in
`9999 A2Z Migration Suspense`. A suspense account exists to be seen. Draft
hides the BDT 778,278 of expenditure that IS known, on account of a credit
that is not.
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True))

Move = env['account.move'].sudo()
Journal = env['account.journal'].sudo()

# ── 1. re-journal, by what the voucher number says it is ─────────────────
PREFIX_TO_CODE = [('PAY-', 'A2ZPV'), ('JV--', 'A2ZGL'), ('JV-', 'A2ZGL'),
                  ('RCPT', 'A2ZRC'), ('INSV', 'A2ZIC'), ('CLRC', 'A2ZCC')]
wrong = Move.search([('state', '=', 'draft'),
                     ('journal_id.code', '=', 'A2ZBE')])
moved = 0
for move in wrong:
    ref = (move.ref or '').strip()
    for prefix, code in PREFIX_TO_CODE:
        if ref.startswith(prefix):
            journal = Journal.search([('code', '=', code)], limit=1)
            if journal and journal.id != move.journal_id.id:
                move.journal_id = journal.id
                moved += 1
            break
print('vouchers moved to the journal their number names: %s' % moved)

# ── 2. post what nothing else represents ─────────────────────────────────
env.cr.flush()
env.cr.execute("""
    SELECT m.id FROM account_move m
     WHERE m.state = 'draft'
       AND NOT EXISTS (SELECT 1 FROM account_move_line x
                         JOIN account_account a ON a.id = x.account_id
                        WHERE x.move_id = m.id
                          AND a.code_store->>'1' IN ('1010', '3001'))
""")
ids = [r[0] for r in env.cr.fetchall()]
moves = Move.browse(ids).exists()
print('draft entries with no invoice-layer counterpart: %s' % len(moves))

by_journal = {}
for move in moves:
    by_journal.setdefault(move.journal_id.name, [0, 0.0])
    by_journal[move.journal_id.name][0] += 1
    by_journal[move.journal_id.name][1] += move.amount_total or 0.0
for name, (n, amount) in sorted(by_journal.items()):
    print('   %-26s %4s entries  %14s' % (name, n, '{:,.2f}'.format(amount)))

posted = failed = 0
for move in moves:
    try:
        with env.cr.savepoint():
            move.action_post()
            posted += 1
    except Exception as exc:
        failed += 1
        print('   %s: %s' % (move.ref or move.name, str(exc).split('\n')[0][:90]))

print('')
print('posted : %s' % posted)
print('failed : %s' % failed)

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
