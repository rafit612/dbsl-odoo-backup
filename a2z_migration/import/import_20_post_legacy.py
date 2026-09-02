# -*- coding: utf-8 -*-
"""
Step 20 — post the legacy entries that nothing else replaces

Money that actually moved must show in the books. But only ONCE, so which
legacy journals get posted follows directly from what the Odoo documents now
cover:

  POSTED — nothing else represents this money
    A2Z Payment Voucher   19,755   agent payouts: "PAY-… Paid to AG-000505
                                   Abdul Jalil for Advance Salary", 7200 Agent
                                   Salary Advance Dr / 1029 Cash Cr. The 19,434
                                   commission.withdrawal records carry no
                                   journal entry of their own, so these ARE the
                                   accounting for those payouts.
    A2Z Miscellaneous        129   adjustments with no Odoo-side equivalent

  LEFT UNPOSTED — an invoice or payment already books the same money
    A2Z Installment Collection  16,632  -> the invoice + its payment
    A2Z Cheque Clearing          7,687  -> the payment posts to Bank directly,
                                            so clearing it again would debit
                                            the bank twice
    A2Z Sales                    2,812  -> recognised the FULL contract value
                                            as income at contract date
                                            (৳15,292,651,898). Revenue is now
                                            recognised per installment invoice.
    A2Z Booking Payment / Extend / Down Payment  1,529  -> collections

That is the whole of the owner's decision made concrete: the Odoo documents are
the books, and a legacy entry is posted only where no Odoo document exists to
book that money.

Entries are posted oldest first so the sequence numbers read chronologically.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
CHUNK = int(os.environ.get('A2Z_POST_CHUNK', '500'))
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Move = env['account.move'].sudo()
Journal = env['account.journal'].sudo()

POST = ['A2Z Payment Voucher', 'A2Z Miscellaneous']

print('')
print('%-32s %8s %10s %16s' % ('JOURNAL', 'ENTRIES', 'ACTION', 'DEBITS'))
targets = Move.browse()
for journal in Journal.search([]):
    drafts = Move.search([('journal_id', '=', journal.id), ('state', '=', 'draft'),
                          ('move_type', '=', 'entry')])
    if not drafts:
        continue
    action = 'POST' if journal.name in POST else 'leave draft'
    total = sum(drafts.mapped('amount_total_signed')) or sum(
        l.debit for l in drafts.mapped('line_ids'))
    print('%-32s %8s %10s %16s' % (journal.name[:32], '{:,}'.format(len(drafts)),
                                   action, '{:,.0f}'.format(total)))
    if action == 'POST':
        targets |= drafts

print('')
print('to post: %s entries' % '{:,}'.format(len(targets)))

posted = failed = 0
errors = {}
targets = targets.sorted(lambda m: (m.date, m.id))
for i in range(0, len(targets), CHUNK):
    chunk = targets[i:i + CHUNK]
    for move in chunk:
        try:
            with env.cr.savepoint():
                move.action_post()
            posted += 1
        except Exception as exc:
            failed += 1
            key = '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:100])
            errors[key] = errors.get(key, 0) + 1
    if not DRY:
        env.cr.commit()
    if (i // CHUNK) % 5 == 0:
        print('   ... %s posted, %s failed' % ('{:,}'.format(posted), '{:,}'.format(failed)))

print('')
print('posted: %s | failed: %s' % ('{:,}'.format(posted), '{:,}'.format(failed)))
for key, n in sorted(errors.items(), key=lambda kv: -kv[1])[:6]:
    print('   %6s x %s' % ('{:,}'.format(n), key))

env.invalidate_all()
print('')
print('%-24s %10s %18s' % ('ALL JOURNAL ENTRIES', 'COUNT', ''))
for state in ('posted', 'draft', 'cancel'):
    moves = Move.search([('move_type', '=', 'entry'), ('state', '=', state)])
    if moves:
        print('%-24s %10s' % (state, '{:,}'.format(len(moves))))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    print('\nCOMMITTED')
