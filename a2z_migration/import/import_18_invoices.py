# -*- coding: utf-8 -*-
"""
Step 18 — invoice and payment for every installment that was actually paid

Decided with the owner: the Odoo documents are the books. Every schedule line
that carries money gets a posted customer invoice and a payment reconciled
against it, so AR, customer statements, aged receivable and Payments Matching
all work natively. The legacy collection/sales journal entries stay UNPOSTED —
they describe the same money, and posting both would recognise every taka
twice.

Three things this has to get right, none of them optional:

1. **Auto-commission must be off while it runs.** A posted, paid out_invoice
   linked to a plan makes `account.move._invoice_paid_hook` generate
   commissions (account_move.py ~380). The 570,480 historical commissions are
   already imported, so letting that fire would double every agent's earnings
   — the exact mistake step 12a made. The module's own switch,
   `installment_management.enable_auto_commission`, is turned off for the run
   and restored afterwards, whatever happens.

2. **Dates come from the history, not from today.** The invoice is dated on the
   installment's due date and the payment on the date the money actually
   arrived, or the run would stamp three years of collections with today's
   date and wreck every aged report.

3. **It has to be resumable.** ~26,000 invoices, each posted and reconciled, is
   a long run. Work is committed per chunk and any line that already has an
   invoice is skipped, so re-running continues instead of duplicating.

Set A2Z_INV_LIMIT to invoice only the first N lines — used to pilot the run
before committing to the full set.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
LIMIT = int(os.environ.get('A2Z_INV_LIMIT', '0'))
CHUNK = int(os.environ.get('A2Z_INV_CHUNK', '200'))
print('MODE: %s%s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***',
                      ' | limit %s' % LIMIT if LIMIT else ''))

# Mail tracking on 26,000 invoices costs more than the invoices do: every
# post writes tracking values and a message. None of it is wanted for history.
env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True, mail_auto_subscribe_no_notify=True))

Sched = env['installment.schedule'].sudo()
Move = env['account.move'].sudo()
Journal = env['account.journal'].sudo()
ICP = env['ir.config_parameter'].sudo()

# Both switches go off for the run:
#   auto_commission  — a paid invoice on a plan generates commissions, and the
#                      570,480 historical ones are already imported
#   payment_sync     — `installment_schedule._sync_with_invoice_payment()`
#                      stamps `paid_date = today` on any line it touches, which
#                      would replace three years of real collection dates
OFF = {
    'installment_management.enable_auto_commission': 'False',
    'installment_management.enable_installment_payment_sync': 'False',
}
previous = {k: ICP.get_param(k, 'True') for k in OFF}
for key, value in OFF.items():
    ICP.set_param(key, value)
    print('%-58s %s -> %s' % (key, previous[key], value))

bank = Journal.search([('type', '=', 'bank'), ('company_id', '=', env.company.id)], limit=1)
if not bank:
    bank = Journal.search([('type', 'in', ('bank', 'cash')), ('company_id', '=', env.company.id)], limit=1)
print('payment journal: %s' % (bank.name or 'NONE — cannot register payments'))

product = env['product.product'].sudo().search(
    [('name', '=', 'Installment Payment Service')], limit=1)
if not product:
    plan_any = env['installment.plan'].sudo().search([], limit=1)
    product = plan_any._get_or_create_service_product('Installment Payment Service')
print('invoice product : %s' % product.display_name)

lines = Sched.search([('paid_amount', '>', 0), ('invoice_id', '=', False)],
                     order='paid_date, id', limit=LIMIT or None)
print('schedule lines with money and no invoice: %s' % '{:,}'.format(len(lines)))

invoiced = paid_ok = failed = 0
errors = {}
try:
    for i in range(0, len(lines), CHUNK):
        chunk = lines[i:i + CHUNK]
        for line in chunk:
            try:
                with env.cr.savepoint():
                    plan = line.plan_id
                    account = plan._get_income_account_from_product(product)
                    invoice = Move.create({
                        'partner_id': line.partner_id.id,
                        'move_type': 'out_invoice',
                        'company_id': line.company_id.id or env.company.id,
                        # dated from the history, never from today
                        'invoice_date': line.due_date,
                        'invoice_date_due': line.due_date,
                        'installment_plan_id': plan.id,
                        'installment_schedule_id': line.id,
                        'ref': '%s/INS-%02d' % (plan.name, line.installment_number),
                        'invoice_payment_term_id': False,
                        'invoice_line_ids': [(0, 0, {
                            'name': 'Installment #%s - %s' % (line.installment_number, plan.name),
                            'product_id': product.id,
                            'account_id': account.id,
                            'quantity': 1,
                            'price_unit': line.amount,
                            'tax_ids': [(5, 0, 0)],
                        })],
                    })
                    invoice.action_post()
                    line.write({'invoice_id': invoice.id})
                    invoiced += 1

                    if bank and line.paid_amount > 0:
                        wiz = env['account.payment.register'].sudo().with_context(
                            active_model='account.move', active_ids=invoice.ids
                        ).create({
                            'amount': min(line.paid_amount, invoice.amount_total),
                            'payment_date': line.paid_date or line.due_date,
                            'journal_id': bank.id,
                            'communication': line.payment_reference or invoice.ref,
                        })
                        wiz.action_create_payments()
                        paid_ok += 1
            except Exception as exc:
                failed += 1
                key = '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:90])
                errors[key] = errors.get(key, 0) + 1
        if not DRY:
            env.cr.commit()
        # Drop the ORM cache each chunk. Without this the run starts at ~300
        # invoices/minute and decays to ~35 by the 9,000th: every record
        # touched stays in the cache and every subsequent flush walks more of
        # it. Measured on this exact data — it is not a precaution.
        env.invalidate_all()
        if (i // CHUNK) % 10 == 0:
            print('   ... %s invoiced, %s paid, %s failed'
                  % ('{:,}'.format(invoiced), '{:,}'.format(paid_ok), '{:,}'.format(failed)))
finally:
    for key, value in previous.items():
        ICP.set_param(key, value)
        print('restored %s = %s' % (key, value))
    if not DRY:
        env.cr.commit()

print('')
print('invoices created & posted : %s' % '{:,}'.format(invoiced))
print('payments registered       : %s' % '{:,}'.format(paid_ok))
print('failed                    : %s' % '{:,}'.format(failed))
for key, n in sorted(errors.items(), key=lambda kv: -kv[1])[:6]:
    print('   %5s x %s' % ('{:,}'.format(n), key))

env.invalidate_all()
print('')
print('%-30s %10s %18s' % ('INVOICES', 'COUNT', 'AMOUNT'))
for label, domain in (
        ('posted', [('move_type', '=', 'out_invoice'), ('state', '=', 'posted')]),
        ('draft', [('move_type', '=', 'out_invoice'), ('state', '=', 'draft')]),
        ('fully paid', [('move_type', '=', 'out_invoice'), ('payment_state', '=', 'paid')]),
        ('partially paid', [('move_type', '=', 'out_invoice'), ('payment_state', '=', 'partial')])):
    moves = Move.search(domain)
    print('%-30s %10s %18s' % (label, '{:,}'.format(len(moves)),
                               '{:,.0f}'.format(sum(moves.mapped('amount_total')))))
print('')
print('commission records (must still be 570,480): %s'
      % '{:,}'.format(env['commission.record'].sudo().search_count([])))
print('legacy entries left unposted (by design)  : %s'
      % '{:,}'.format(Move.search_count([('move_type', '=', 'entry'), ('state', '=', 'draft')])))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    print('\nCOMMITTED')
