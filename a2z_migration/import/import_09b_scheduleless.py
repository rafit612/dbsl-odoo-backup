# -*- coding: utf-8 -*-
"""
Step 09b — the money paid against plans that have no schedule at all

Step 09 applies each customer's collections to their schedule, oldest due
first. Thirty-five confirmed plans have NO schedule rows — not because the
import dropped them, but because `installmentmst` holds none for those sales
either. They read as outright purchases that the mother software booked
through the installment screen without ever generating a term.

Their customers did pay: BDT 197,906,846 across 62 collection vouchers. With
nowhere to put it, step 09 silently dropped every taka of it, so the money
existed in the source and did not exist in Odoo. That is the one thing a
migration is not allowed to do.

This step gives each of those plans a single schedule line carrying exactly
what was received, marked paid and dated from the last voucher. Step 18 then
invoices and pays it like any other line, so the money reaches AR, the
customer statement and the GL through the same path as the other 25,787
payments — no special case downstream.

The line's amount is the money actually received, NOT the plan's total: five
of these customers paid more than the plan's face value, and inventing a
balance they do not owe would be a second falsehood on top of the first.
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
IMD = env['ir.model.data'].sudo()

plans = Plan.search([])
plans = plans.filtered(lambda p: not p.installment_schedule_ids)
print('plans with no schedule row: %s' % len(plans))

# customer code -> plan, for the plans that need one
by_customer = {}
for plan in plans:
    code = plan.partner_id.maryland_customer_id
    if code:
        by_customer[code] = plan

received = defaultdict(float)
last_date = {}
voucher = {}
rows = 0
for row in load('installmentcoll'):
    cus = clean(row.get('xcus'))
    if cus not in by_customer:
        continue
    if clean(row.get('xstatus')) == 'Bounced':
        continue
    amount = as_float(row.get('xamount'))
    if amount <= 0:
        continue
    received[cus] += amount
    rows += 1
    date = as_date(row.get('xdate'))
    if date and (cus not in last_date or date > last_date[cus]):
        last_date[cus] = date
    voucher.setdefault(cus, clean(row.get('xvoucher')))

print('collection vouchers against those plans: %s' % rows)
print('money to place: %s' % '{:,.0f}'.format(sum(received.values())))

created = skipped = 0
for cus, amount in sorted(received.items()):
    plan = by_customer[cus]
    key = 'sched_full_%s' % plan.id
    existing = IMD.search([('module', '=', 'a2z'), ('name', '=', key)], limit=1)
    if existing and Sched.browse(existing.res_id).exists():
        skipped += 1
        continue
    date = last_date.get(cus) or plan.start_date or plan.create_date
    line = Sched.create({
        'plan_id': plan.id,
        'installment_number': 1,
        'due_date': date,
        'amount': amount,
        'paid_amount': amount,
        'paid_date': date,
        'state': 'paid',
        'payment_reference': voucher.get(cus) or '',
    })
    IMD.create({'module': 'a2z', 'name': key,
                'model': 'installment.schedule', 'res_id': line.id})
    created += 1

print('schedule lines created : %s' % created)
print('already present, kept  : %s' % skipped)

placed = sum(Sched.search([('plan_id', 'in', plans.ids)]).mapped('paid_amount'))
print('money now on those plans: %s' % '{:,.0f}'.format(placed))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
