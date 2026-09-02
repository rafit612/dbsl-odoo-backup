# -*- coding: utf-8 -*-
"""
Step 99 — pay the residual on invoices whose line was topped up afterwards

Step 98 applied the post-dump collection money to the schedule oldest-due
first. Some of the lines it reached already carried an invoice raised for an
earlier, partial payment. The line is now fully paid but its invoice still
shows the old settlement, so BDT 341,587 sits on the schedule and not in the
books.

Step 19 cannot fix it: that step only invoices lines with NO invoice at all.
This registers the missing payment against the invoice each line already has,
which is what the customer actually did — paid more against the same
installment.

Idempotent: a line whose invoice already settles its paid amount is skipped.
"""
import os
import sys

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True))

ICP = env['ir.config_parameter'].sudo()
# Same two switches step 18 turns off: a paid invoice on a plan generates
# commission, and the payment sync stamps today's date over the real one.
OFF = {'installment_management.enable_auto_commission': 'False',
       'installment_management.enable_installment_payment_sync': 'False'}
previous = {k: ICP.get_param(k, 'True') for k in OFF}
for key, value in OFF.items():
    ICP.set_param(key, value)

Sched = env['installment.schedule'].sudo()
Journal = env['account.journal'].sudo()
bank = Journal.search([('type', '=', 'bank'), ('company_id', '=', env.company.id)], limit=1)
print('payment journal: %s' % (bank.name or 'NONE'))

short = []
for line in Sched.search([('paid_amount', '>', 0), ('invoice_id', '!=', False)]):
    inv = line.invoice_id
    settled = (inv.amount_total or 0.0) - (inv.amount_residual or 0.0)
    gap = round((line.paid_amount or 0.0) - settled, 2)
    if gap > 0.01 and (inv.amount_residual or 0.0) > 0.01:
        short.append((line, inv, min(gap, inv.amount_residual)))

print('invoices short of the money on their line: %s' % len(short))
print('total to register: %s' % '{:,.2f}'.format(sum(a for _, _, a in short)))

done = failed = 0
try:
    for line, inv, amount in short:
        try:
            with env.cr.savepoint():
                wiz = env['account.payment.register'].sudo().with_context(
                    active_model='account.move', active_ids=inv.ids
                ).create({
                    'amount': amount,
                    'payment_date': line.paid_date or line.due_date,
                    'journal_id': bank.id,
                    'communication': line.payment_reference or inv.ref or '/',
                })
                wiz.action_create_payments()
                done += 1
        except Exception as exc:
            failed += 1
            print('   %s: %s' % (inv.name, str(exc).split('\n')[0][:90]))
finally:
    for key, value in previous.items():
        ICP.set_param(key, value)

print('')
print('payments registered: %s' % done)
print('failed             : %s' % failed)

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
