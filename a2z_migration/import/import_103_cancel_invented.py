# -*- coding: utf-8 -*-
"""
Step 103 — cancel the invoice layer the migration invented

These 25,862 invoices and 25,886 payments are not A2Z's data. Two proofs:

* **They carry no `a2z` external ID.** Every genuinely migrated record does.
  These were built by step 18 out of the schedule, not read from any table.
* **There is no invoice, receipt or bill table anywhere in the 280 MB dump.**
  The application prints a receipt on demand from the collection row
  (`showinvoice/<collection>`), and stores nothing.

Step 101 already took them out of the accounts, because the legacy ledger says
the same thing and posting both would credit `3001 Sales` twice. But leaving
25,862 documents in DRAFT leaves a loaded gun on the table: draft is one click
from posted, and that click would add BDT 1,029,928,399 of revenue that does
not exist.

Cancelling closes that. A cancelled move has no accounting effect, cannot be
posted without being deliberately reset to draft first, and — unlike deleting —
keeps every document, every link to its schedule line, and every reference
readable.

`ondelete='set null'` on `installment_schedule.invoice_id` means nothing breaks
either way; cancelling does not even disturb the link, so each installment
still points at the document that was raised for it.

A2Z_UNCANCEL=YES puts them back to draft.
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
BACK = os.environ.get('A2Z_UNCANCEL') == 'YES'
CHUNK = int(os.environ.get('A2Z_POST_CHUNK', '500'))
print('MODE: %s%s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***',
                      '  | UNCANCEL' if BACK else ''))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True, mail_auto_subscribe_no_notify=True))

Move = env['account.move'].sudo()

DOCS = ['|', ('move_type', '=', 'out_invoice'), ('origin_payment_id', '!=', False)]
state = 'cancel' if BACK else 'draft'
action = 'button_draft' if BACK else 'button_cancel'

# Nothing here may touch a legacy entry. Belt and braces: the domain excludes
# the A2Z journals outright, so a mistake in DOCS still cannot reach the books.
moves = Move.search(DOCS + [('state', '=', state),
                            ('journal_id.code', 'not like', 'A2Z%')])
print('documents to %s: %s' % ('re-draft' if BACK else 'cancel', '{:,}'.format(len(moves))))

env.cr.execute("""
    SELECT count(*) FROM account_move m
      JOIN account_journal j ON j.id = m.journal_id
     WHERE m.state = 'posted' AND j.code LIKE 'A2Z%'""")
print('legacy entries posted before this runs: %s' % '{:,}'.format(env.cr.fetchone()[0]))

# `button_cancel` (and `button_draft`) are batch methods end to end — no
# ensure_one, every step a recordset operation — so calling one on a chunk of
# 500 does exactly what 500 separate calls do. It is also 22x faster: 0.010s a
# document instead of 0.22s, which is 8 minutes across the whole layer instead
# of 2.2 hours. The chunk still gets its own savepoint, and if a chunk refuses,
# it is retried one at a time so a single bad document costs one document and
# not five hundred.
done = failed = 0
for i in range(0, len(moves), CHUNK):
    chunk = moves[i:i + CHUNK]
    try:
        with env.cr.savepoint():
            getattr(chunk, action)()
            env.flush_all()
        done += len(chunk)
    except Exception:
        for move in chunk:
            try:
                with env.cr.savepoint():
                    getattr(move, action)()
                    env.flush_all()
                done += 1
            except Exception as exc:
                failed += 1
                if failed <= 5:
                    print('   %s: %s' % (move.name, str(exc).split('\n')[0][:80]))
    if not DRY:
        env.cr.commit()
    print('   %s / %s' % ('{:,}'.format(done), '{:,}'.format(len(moves))), flush=True)

print('')
print('done   : %s' % done)
print('refused: %s' % failed)

env.cr.execute("""
    SELECT m.state, count(*) FROM account_move m
      JOIN account_journal j ON j.id = m.journal_id
     WHERE j.code NOT LIKE 'A2Z%' GROUP BY 1 ORDER BY 2 DESC""")
for st, n in env.cr.fetchall():
    print('   invoice layer now %-10s %s' % (st, '{:,}'.format(n)))

env.cr.execute("""
    SELECT count(*) FROM account_move m
      JOIN account_journal j ON j.id = m.journal_id
     WHERE m.state = 'posted' AND j.code LIKE 'A2Z%'""")
print('legacy entries still posted: %s' % '{:,}'.format(env.cr.fetchone()[0]))

env.cr.execute("""
    SELECT round((sum(l.debit) - sum(l.credit))::numeric, 0)
      FROM account_move_line l JOIN account_move m ON m.id = l.move_id
     WHERE m.state = 'posted'""")
print('trial balance debit minus credit: %s' % (env.cr.fetchone()[0] or 0))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
