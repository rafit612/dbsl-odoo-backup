# -*- coding: utf-8 -*-
"""
The match: does every figure tie to the source, and is anything counted twice?

Six checks. Each states what it compares and why a mismatch would matter, so a
failure names its own cause instead of just going red.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

Move = env['account.move'].sudo()
Sched = env['installment.schedule'].sudo()
Plan = env['installment.plan'].sudo()
CR = env['commission.record'].sudo()
CW = env['commission.withdrawal'].sudo()
Payment = env['account.payment'].sudo()

ok = True


def check(label, got, want, tol=1.0, unit=''):
    global ok
    good = abs(got - want) <= tol
    ok = ok and good
    print('   %-46s %18s   vs %18s   %s'
          % (label, '{:,.0f}'.format(got) + unit, '{:,.0f}'.format(want) + unit,
             'MATCH' if good else '*** MISMATCH ***'))
    return good


def line(label, value, unit=''):
    print('   %-46s %18s%s' % (label, '{:,.0f}'.format(value) if isinstance(value, (int, float))
                               else value, unit))


print('=' * 96)
print('1. COLLECTED MONEY — the schedule, the invoices and the payments must agree')
print('=' * 96)
collected = sum(Sched.search([('paid_amount', '>', 0)]).mapped('paid_amount'))

# Money received from somebody who has no sale in the source cannot sit on a
# schedule — there is no plan to put it against. It is booked as an
# unallocated credit on their account instead, so it has to come out of this
# comparison or the schedule will always look short by exactly that amount.
# Step 94 creates these and keys them, which is what makes them identifiable.
# Two steps book unallocated credits: 94 for the payer who was never
# registered, 98 for the two flat buyers whose sale postdates the dump. Both
# are money with no schedule to sit on, so both come out of this comparison.
orphan_ids = env['ir.model.data'].sudo().search([
    ('module', '=', 'a2z'), ('model', '=', 'account.payment'),
    '|', ('name', '=like', 'orphan_payment_%'),
         ('name', '=like', 'delta_receipt_%')]).mapped('res_id')
orphans = Payment.browse(orphan_ids).exists()
inv_paid = sum((Payment.search([]) - orphans).mapped('amount'))
invoices = Move.search([('move_type', '=', 'out_invoice')])
line('schedule lines carrying money', Sched.search_count([('paid_amount', '>', 0)]))
line('collected per the schedule (from installmentcoll)', collected)
check('payments registered in Odoo', inv_paid, collected, tol=1000)
if orphans:
    line('unallocated receipts (payer has no sale on file)',
         sum(orphans.mapped('amount')))
line('invoices raised', len(invoices))
line('invoiced value', sum(invoices.mapped('amount_total')))
line('still outstanding on those invoices', sum(invoices.mapped('amount_residual')))

print('')
print('=' * 96)
print('2. RECONCILIATION — a payment that is not matched leaves the invoice unpaid')
print('=' * 96)
for state in ('paid', 'in_payment', 'partial', 'not_paid'):
    moves = invoices.filtered(lambda m: m.payment_state == state)
    if moves:
        line('invoices %s' % state, len(moves))
unmatched = Payment.search([('is_matched', '=', False)])
line('payments NOT matched to an invoice', len(unmatched))
no_entry = Payment.search([('move_id', '=', False)])
line('payments with NO journal entry', len(no_entry))
if no_entry:
    print('      ^ Odoo 19 only builds the entry when the payment method has an')
    print('        outstanding account. If this is not 0, that config is missing.')

print('')
print('=' * 96)
print('3. NO DOUBLE COUNTING — revenue must be recognised once, not twice')
print('=' * 96)
env.cr.execute("""
    SELECT j.name->>'en_US', m.state, count(*), coalesce(sum(l.credit), 0)
      FROM account_move m
      JOIN account_journal j ON j.id = m.journal_id
      LEFT JOIN account_move_line l ON l.move_id = m.id
      LEFT JOIN account_account a ON a.id = l.account_id AND a.account_type IN ('income','income_other')
     WHERE m.move_type = 'entry'
     GROUP BY 1, 2 ORDER BY 3 DESC
""")
print('   %-34s %-8s %10s %18s' % ('LEGACY JOURNAL', 'STATE', 'ENTRIES', 'INCOME CREDIT'))
for name, state, n, credit in env.cr.fetchall():
    print('   %-34s %-8s %10s %18s' % ((name or '')[:34], state, '{:,}'.format(n),
                                       '{:,.0f}'.format(credit or 0)))
env.cr.execute("""
    SELECT coalesce(sum(l.credit - l.debit), 0)
      FROM account_move_line l
      JOIN account_move m ON m.id = l.move_id
      JOIN account_account a ON a.id = l.account_id
     WHERE m.state = 'posted' AND a.account_type IN ('income','income_other')
""")
print('')
line('income recognised in POSTED entries only', env.cr.fetchone()[0])
line('   (the legacy A2Z Sales journal booked)', 15292651898)
print('      Those two must NOT be added together: the legacy journal recognised')
print('      the whole contract at signing, the invoices recognise each')
print('      installment as it is billed.')

print('')
print('=' * 96)
print('4. COMMISSION — imported history must not have been added to')
print('=' * 96)
check('commission records', CR.search_count([]), 570550, tol=0)
line('   (570,480 from agentcommission + 70 from the 10 investments)', '')
check('linked to a plan', CR.search_count([('installment_plan_id', '!=', False)]), 570480, tol=0)
check('linked to a project', CR.search_count([('project_id', '!=', False)]), 570550, tol=0)
line('unlinked', CR.search_count([('installment_plan_id', '=', False),
                                  ('investment_record_id', '=', False)]))
# The control figures are the SOURCE's own split (MAPPING.md: 29.2% agents,
# 70.8% company). Compare like with like: commission the module generated
# itself, from investments created in Odoo AFTER the migration, was never in
# the source and must be excluded or this check is permanently red for a
# reason that is not a fault. It is reported on its own line instead.
migrated = CR.search([('installment_plan_id', '!=', False)])
generated = CR.search([('installment_plan_id', '=', False)])
agent = sum(migrated.filtered(lambda c: c.state != 'cancelled').mapped('commission_amount'))
company = sum(migrated.filtered(lambda c: c.state == 'cancelled').mapped('commission_amount'))
generated_amount = sum(generated.mapped('commission_amount'))
# tol=2000 on ~400m: each of 570,480 rows is rounded to 2 decimals on import,
# and the source rounds its own way, so the two totals drift by tens of taka.
# A tolerance smaller than the accumulated rounding would fail on correct data.
check('agent commission (from the source)', agent, 400750824, tol=2000)
check('company margin (not payable)', company, 972802376, tol=2000)
line('commission generated in Odoo since', '{:,.0f}'.format(generated_amount))
line('   (investments created after the migration; not in the source)', '')
check('withdrawals paid', sum(CW.search([('state', '=', 'paid')]).mapped('withdrawal_amount')),
      333220752, tol=1000)

print('')
print('=' * 96)
print('5. RECEIVABLE — what customers still owe')
print('=' * 96)
env.cr.execute("""
    SELECT coalesce(sum(l.debit - l.credit), 0)
      FROM account_move_line l
      JOIN account_move m ON m.id = l.move_id
      JOIN account_account a ON a.id = l.account_id
     WHERE m.state = 'posted' AND a.account_type = 'asset_receivable'
""")
line('receivable balance in the GL (posted)', env.cr.fetchone()[0])
line('unpaid on the schedule (not yet invoiced)',
     sum(Sched.search([('state', 'in', ('pending', 'overdue'))]).mapped('amount')))
print('      The GL receivable covers only what has been INVOICED. Future')
print('      installments are a contractual commitment, not yet a receivable —')
print('      which is why the two differ, and should.')

print('')
print('=' * 96)
print('6. PLANS AND PROJECTS')
print('=' * 96)
for state in ('draft', 'confirmed', 'in_progress', 'completed', 'cancelled'):
    n = Plan.search_count([('state', '=', state)])
    if n:
        line('plans %s' % state, n)
line('plans with no project', Plan.search_count([('project_id', '=', False)]))
line('plans with no schedule', Plan.search_count([('installment_schedule_ids', '=', False)]))

print('')
print('=' * 96)
print('OVERALL: %s' % ('every checked figure ties' if ok else '*** SOMETHING DOES NOT TIE ***'))
print('=' * 96)
env.cr.rollback()
