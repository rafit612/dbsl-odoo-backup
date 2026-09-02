# -*- coding: utf-8 -*-
"""
Step 101 — make the legacy general ledger the books, and post all of it

A migration is supposed to end with the mother software's data inside Odoo, so
that Odoo's reports read like the client's own. It was not doing that.

Comparing the two trial balances account by account showed Odoo carrying **two
parallel sets of books**. The legacy general ledger — 28,709 entries, imported
from `glheader`/`gldetail` — was left DRAFT and therefore in none of Odoo's
reports. On top of it sat an invoice-and-payment layer, 25,862 invoices and
25,886 payments, built so Odoo's native AR tooling would work. That layer was
posted. It describes the same money by a different route, in different
accounts, and it only covers what has been collected.

The result: Odoo's posted trial balance was BDT 2.45bn against the
application's 15.37bn, its balance sheet carried no receivable at all, and the
13.92bn customers actually owe existed nowhere in the books.

**The legacy ledger does not need the invoice layer to work.** It is already
Odoo-native: `1010 Trade receivables` is `asset_receivable` and reconcilable,
31,428 of its 31,485 lines carry a partner, and every bank and cash account is
`asset_cash`. Posted, it gives Partner Ledger, Aged Receivable and Payments
Matching natively, off the same accounts the client already reads.

So this step:

1. **Takes the invoice layer out of the accounts.** The invoices and payments
   are reset to draft, NOT deleted — every document, every link to its
   schedule line, every reference survives and can be read. What goes away is
   the duplicate posting. Left posted they would credit `3001 Sales` twice,
   1,029,928,399 of it, and show two receivable balances.
2. **Posts every legacy entry.** All of it, including the sales vouchers that
   recognise the full contract value and put the 13.92bn receivable where the
   client expects it.

Afterwards Odoo's trial balance should equal the application's. That is the
test, and the step prints both sides of it.

Reversible: A2Z_REPOST_UNDO=YES puts the legacy entries back to draft and
re-posts the documents. A pg_dump is taken before this runs regardless.
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
UNDO = os.environ.get('A2Z_REPOST_UNDO') == 'YES'
CHUNK = int(os.environ.get('A2Z_POST_CHUNK', '500'))
print('MODE: %s%s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***',
                      '  | UNDO' if UNDO else ''))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True, mail_auto_subscribe_no_notify=True))

Move = env['account.move'].sudo()
ICP = env['ir.config_parameter'].sudo()

# A paid invoice on a plan generates commission, and the schedule sync stamps
# today over the real collection date. Both off for the run, restored after.
OFF = {'installment_management.enable_auto_commission': 'False',
       'installment_management.enable_installment_payment_sync': 'False'}
previous = {k: ICP.get_param(k, 'True') for k in OFF}
for key, value in OFF.items():
    ICP.set_param(key, value)

LEGACY = [('journal_id.code', '=like', 'A2Z%')]
# Odoo 19 renamed the move's back-link to its payment: it is `origin_payment_id`,
# not `payment_id`. Reading the wrong one raises "Invalid field" rather than
# quietly matching nothing, which is the one mercy of it.
DOCS = ['|', ('move_type', '=', 'out_invoice'), ('origin_payment_id', '!=', False)]


def report():
    env.cr.execute("""
        SELECT coalesce(round(sum(l.debit)::numeric, 0), 0),
               coalesce(round(sum(l.credit)::numeric, 0), 0)
          FROM account_move_line l JOIN account_move m ON m.id = l.move_id
         WHERE m.state = 'posted'""")
    dr, cr = env.cr.fetchone()
    print('   posted trial balance: dr %s  cr %s  difference %s'
          % ('{:,.0f}'.format(dr), '{:,.0f}'.format(cr), '{:,.0f}'.format(dr - cr)))


def flip(records, action, label):
    done = failed = 0
    for i in range(0, len(records), CHUNK):
        chunk = records[i:i + CHUNK]
        for move in chunk:
            try:
                with env.cr.savepoint():
                    getattr(move, action)()
                    done += 1
            except Exception as exc:
                failed += 1
                if failed <= 5:
                    print('   %s: %s' % (move.name, str(exc).split('\n')[0][:80]))
        if not DRY:
            env.cr.commit()
        print('   %-30s %s / %s' % (label, '{:,}'.format(done),
                                    '{:,}'.format(len(records))), flush=True)
    return done, failed


try:
    print('before:')
    report()

    if UNDO:
        legacy = Move.search(LEGACY + [('state', '=', 'posted')])
        print('reverting %s legacy entries to draft' % '{:,}'.format(len(legacy)))
        flip(legacy, 'button_draft', 'legacy -> draft')
        docs = Move.search(DOCS + [('state', '=', 'draft')])
        print('re-posting %s documents' % '{:,}'.format(len(docs)))
        flip(docs, 'action_post', 'documents -> posted')
    else:
        docs = Move.search(DOCS + [('state', '=', 'posted')])
        print('taking %s invoices and payments out of the accounts'
              % '{:,}'.format(len(docs)))
        ok, bad = flip(docs, 'button_draft', 'documents -> draft')
        print('   drafted %s, refused %s' % (ok, bad))

        legacy = Move.search(LEGACY + [('state', '=', 'draft')])
        print('posting %s legacy entries' % '{:,}'.format(len(legacy)))
        ok, bad = flip(legacy, 'action_post', 'legacy -> posted')
        print('   posted %s, refused %s' % (ok, bad))

    print('after:')
    report()
finally:
    for key, value in previous.items():
        ICP.set_param(key, value)

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
