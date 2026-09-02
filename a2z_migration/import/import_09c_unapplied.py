# -*- coding: utf-8 -*-
"""
Step 95 — collection money that still has nowhere to land

After step 91 placed the money for the 32 sales that never had a schedule,
BDT 2,150,845 of received collections were still missing from Odoo. Tracing it
back to the dump found two separate causes, neither of them an import fault.

**Two customers whose schedule is shorter than their plot.** `CUS001020` bought
3 katha at 750,000 (2,250,000) and has paid 2,190,000, but `installmentmst`
gives the sale a 144-line schedule totalling only 260,904. `CUS000274` bought
3 katha at 675,000 (2,025,000), has paid 1,481,973, against a schedule of
1,310,224. The schedules are real but incomplete — they never covered the whole
price. Step 09 applies money oldest-due-first and stops when the schedule runs
out, so the excess was dropped.

These are not overpayments and calling them advances was wrong. The customers
paid towards their plot; the source's schedule simply does not account for all
of it. Each gets one further line carrying exactly the unapplied remainder, the
same treatment step 91 gives a sale with no schedule at all.

**A booking payment for a customer who was never registered.** `0IGF1OEVI7`
paid 50,000 cash on 2026-02-23 against voucher INSV-014829 for a "Land Share",
credited to agent AG-000521 — and that collection row is the ONLY place that
customer code appears in the entire dump. There is no `secus` record, no sale,
no plot. Somebody took the money and never finished the paperwork.

A contact is created for them so the cash exists in Odoo and can be allocated
when the sale is finally entered. Nothing is invented beyond what the voucher
itself records: the code, the date, the agent and the amount. The contact is
named for what it is, so nobody mistakes it for a completed sale.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean, as_float, as_date  # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True))

Plan = env['installment.plan'].sudo()
Sched = env['installment.schedule'].sudo()
Partner = env['res.partner'].sudo()
IMD = env['ir.model.data'].sudo()

# ── 1. money received beyond what the schedule can absorb ────────────────
received = defaultdict(float)
last_date, voucher = {}, {}
for row in load('installmentcoll'):
    if clean(row.get('xstatus')) == 'Bounced':
        continue
    cus = clean(row.get('xcus'))
    amount = as_float(row.get('xamount'))
    if amount <= 0:
        continue
    received[cus] += amount
    date = as_date(row.get('xdate'))
    if date and (cus not in last_date or date > last_date[cus]):
        last_date[cus] = date
    voucher.setdefault(cus, clean(row.get('xvoucher')))

plans = Plan.search([])
by_customer = {}
for plan in plans:
    code = plan.partner_id.maryland_customer_id
    if code:
        by_customer.setdefault(code, plan)

created = 0
placed = 0.0
for cus, total in sorted(received.items()):
    plan = by_customer.get(cus)
    if not plan:
        continue
    lines = Sched.search([('plan_id', '=', plan.id)])
    applied = sum(lines.mapped('paid_amount'))
    short = round(total - applied, 2)
    if short <= 1:
        continue
    key = 'sched_extra_%s' % plan.id
    if IMD.search_count([('module', '=', 'a2z'),
                         ('model', '=', 'installment.schedule'),
                         ('name', '=', key)]):
        continue
    date = last_date.get(cus) or plan.start_date
    line = Sched.create({
        'plan_id': plan.id,
        'installment_number': max(lines.mapped('installment_number') or [0]) + 1,
        'due_date': date,
        'amount': short,
        'paid_amount': short,
        'paid_date': date,
        'state': 'paid',
        'payment_reference': voucher.get(cus) or '',
    })
    IMD.create({'module': 'a2z', 'name': key,
                'model': 'installment.schedule', 'res_id': line.id})
    print('%-12s schedule held %s of %s received -> extra line for %s'
          % (plan.name, '{:,.0f}'.format(applied), '{:,.0f}'.format(total),
             '{:,.0f}'.format(short)))
    created += 1
    placed += short

print('')
print('plans given an extra line : %s' % created)
print('money placed              : %s' % '{:,.0f}'.format(placed))

# ── 2. the payer who was never registered ────────────────────────────────
print('')
known = set(by_customer)
orphans = defaultdict(float)
orphan_date, orphan_agent = {}, {}
for row in load('installmentcoll'):
    if clean(row.get('xstatus')) == 'Bounced':
        continue
    cus = clean(row.get('xcus'))
    if cus in known or not cus:
        continue
    orphans[cus] += as_float(row.get('xamount'))
    orphan_date[cus] = as_date(row.get('xdate'))
    orphan_agent[cus] = clean(row.get('xagent'))

made = 0
for cus, amount in sorted(orphans.items()):
    key = 'orphan_payer_%s' % cus
    found = IMD.search([('module', '=', 'a2z'), ('model', '=', 'res.partner'),
                        ('name', '=', key)], limit=1)
    if found:
        # The contact exists from an earlier run. The receipt is guarded by its
        # own key below, so fall through rather than skipping the whole payer —
        # otherwise a partially-completed run can never finish itself.
        partner = Partner.browse(found.res_id)
    else:
        partner = Partner.create({
            'name': 'Unregistered payer %s (booking received, no sale on file)' % cus,
            'maryland_customer_id': cus,
            'company_type': 'person',
            'comment': ('Paid %s on %s through agent %s. This code appears '
                        'nowhere else in the mother software: no customer '
                        'record, no sale, no plot. Created so the money is '
                        'visible and can be allocated once the sale is entered.'
                        % ('{:,.0f}'.format(amount), orphan_date.get(cus) or '?',
                           orphan_agent.get(cus) or '?')),
        })
        IMD.create({'module': 'a2z', 'name': key,
                    'model': 'res.partner', 'res_id': partner.id})
        print('contact created for %s holding %s' % (cus, '{:,.0f}'.format(amount)))
        made += 1

    # The cash is real — a voucher, a date, an agent and an amount. Book it as
    # a customer receipt so it sits on their account as a credit, unreconciled
    # because there is no invoice to reconcile it against yet. When the sale is
    # finally entered, the accountant allocates it in one click.
    pay_key = 'orphan_payment_%s' % cus
    if not IMD.search_count([('module', '=', 'a2z'), ('model', '=', 'account.payment'),
                             ('name', '=', pay_key)]):
        journal = env['account.journal'].sudo().search(
            [('type', '=', 'bank'), ('company_id', '=', env.company.id)], limit=1)
        if journal:
            payment = env['account.payment'].sudo().create({
                'partner_id': partner.id,
                'partner_type': 'customer',
                'payment_type': 'inbound',
                'amount': amount,
                'date': orphan_date.get(cus) or '2026-02-23',
                'journal_id': journal.id,
                'memo': 'Booking received, no sale on file (%s)' % cus,
            })
            payment.action_post()
            IMD.create({'module': 'a2z', 'name': pay_key,
                        'model': 'account.payment', 'res_id': payment.id})
            print('   receipt posted: %s on their account, unallocated'
                  % '{:,.0f}'.format(amount))

print('unregistered payers recorded: %s' % made)

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
