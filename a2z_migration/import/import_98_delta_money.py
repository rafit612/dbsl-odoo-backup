# -*- coding: utf-8 -*-
"""
Step 98 — the collection money received after the dump was taken

Forty-five collections exist in the live application's own "Collected
Installment" list and in neither the dump nor Odoo, BDT 11,326,688 in total,
all dated 31 August or 1 September 2026. Step 97 loaded the journal vouchers
that describe them; those are draft, like every other legacy entry, so on their
own they put nothing in the posted books.

This applies the money the same way step 09 applied the original 24,421
collections: to the customer's schedule, oldest due first. Step 19 then
invoices and pays each touched line, so the money reaches AR and the GL by the
same path as everything before it — no special case anywhere downstream.

Two shapes in the list, and they are handled differently:

* **A row with an installment number** is an ordinary collection. The money
  goes onto the plan's existing schedule.
* **A row with a blank installment number** is a Booking Payment — the live
  application's Money Receipt screen types them that way explicitly. Those
  plans have no schedule row to take the money, so one line is created for it,
  the same treatment step 91 and 94 use, and labelled as booking money so the
  accountant can find it again.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean, as_float  # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True))

Plan = env['installment.plan'].sudo()
Sched = env['installment.schedule'].sudo()
Partner = env['res.partner'].sudo()
IMD = env['ir.model.data'].sudo()


def as_iso(text):
    """The live list prints dd-mm-yyyy; Odoo wants yyyy-mm-dd."""
    parts = clean(text).split('-')
    if len(parts) == 3 and len(parts[2]) == 4:
        return '%s-%s-%s' % (parts[2], parts[1], parts[0])
    return False


plan_by_customer = {}
for plan in Plan.search([], order='id'):
    code = plan.partner_id.maryland_customer_id
    if code:
        plan_by_customer.setdefault(code, plan)

rows = list(load('delta_collections', bizid=''))
print('collections to place: %s' % len(rows))

applied = created = skipped = no_plan = 0
money = unallocated = 0.0
for row in rows:
    key = 'delta_coll_%s' % clean(row.get('SL'))
    if IMD.search_count([('module', '=', 'a2z'),
                         ('model', '=', 'installment.schedule'),
                         ('name', '=', key)]):
        skipped += 1
        continue
    cus = clean(row.get('Customer No'))
    amount = as_float(row.get('Amount'))
    date = as_iso(row.get('Date'))
    plan = plan_by_customer.get(cus)
    if not plan or amount <= 0:
        # Money from a customer whose sale is not in Odoo — the two flat-sale
        # buyers signed after the dump, so their plan does not exist here yet.
        # Their cash is real and dropping it would lose it, so it is booked as
        # an unallocated credit on their account, the same treatment step 94
        # gives the unregistered payer. It allocates in one click once the sale
        # is entered.
        no_plan += 1
        partner = Partner.search([('maryland_customer_id', '=', cus)], limit=1)
        pay_key = 'delta_receipt_%s' % clean(row.get('SL'))
        if partner and amount > 0 and not IMD.search_count([
                ('module', '=', 'a2z'), ('model', '=', 'account.payment'),
                ('name', '=', pay_key)]):
            journal = env['account.journal'].sudo().search(
                [('type', '=', 'bank'), ('company_id', '=', env.company.id)], limit=1)
            if journal:
                payment = env['account.payment'].sudo().create({
                    'partner_id': partner.id,
                    'partner_type': 'customer',
                    'payment_type': 'inbound',
                    'amount': amount,
                    'date': date or '2026-08-31',
                    'journal_id': journal.id,
                    'memo': 'MR %s — sale not yet in Odoo (%s)' % (
                        clean(row.get('SL')), cus),
                })
                payment.action_post()
                IMD.create({'module': 'a2z', 'name': pay_key,
                            'model': 'account.payment', 'res_id': payment.id})
                unallocated += amount
                print('   %-12s %14s  no sale in Odoo -> posted as a credit on '
                      'their account' % (cus, '{:,.2f}'.format(amount)))
                continue
        print('   %-12s %14s  no sale and no contact — nothing done'
              % (cus, '{:,.2f}'.format(amount)))
        continue

    ins = clean(row.get('Installment No'))
    left = amount
    touched = None
    if ins:
        # ordinary collection: oldest unpaid line first, exactly like step 09
        lines = Sched.search([('plan_id', '=', plan.id)],
                             order='due_date, installment_number')
        for line in lines:
            if left <= 0:
                break
            room = (line.amount or 0.0) - (line.paid_amount or 0.0)
            if room <= 0:
                continue
            take = room if left >= room else left
            vals = {'paid_amount': (line.paid_amount or 0.0) + take,
                    'paid_date': date or line.due_date}
            vals['state'] = 'paid' if take >= room - 0.01 else 'partial'
            line.write(vals)
            left -= take
            touched = line
            applied += 1

    if left > 0.01:
        # a booking payment, or money beyond what the schedule can take
        line = Sched.create({
            'plan_id': plan.id,
            'installment_number': max(
                Sched.search([('plan_id', '=', plan.id)]).mapped('installment_number')
                or [0]) + 1,
            'due_date': date or plan.start_date,
            'amount': left,
            'paid_amount': left,
            'paid_date': date or plan.start_date,
            'state': 'paid',
            'payment_reference': 'MR %s%s' % (
                clean(row.get('SL')),
                ' booking payment' if not ins else ' beyond schedule'),
        })
        touched = line
        created += 1

    if touched:
        IMD.create({'module': 'a2z', 'name': key,
                    'model': 'installment.schedule', 'res_id': touched.id})
    money += amount

print('')
print('existing lines topped up : %s' % applied)
print('new lines created        : %s' % created)
print('already applied, kept    : %s' % skipped)
print('no plan in Odoo          : %s' % no_plan)
print('money placed             : %s' % '{:,.2f}'.format(money))
print('booked as unallocated    : %s' % '{:,.2f}'.format(unallocated))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
