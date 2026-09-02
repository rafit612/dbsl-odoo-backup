# -*- coding: utf-8 -*-
"""
Step 7 — salesdt (2,814) -> installment.plan

One sale = one plan, carrying the customer, the plot (as a product line) and
the referring agent. 2,780 are plot sales and 34 are flat sales.

Plans are created in DRAFT and left there. Confirming a plan runs the whole
commission cascade, and the historical commissions belong to step 10 — letting
confirm generate its own would double-count against the 570,480 rows already
in `agentcommission`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_float, as_date   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Plan = env['installment.plan'].sudo()
Product = env['product.product'].sudo()
step = Step(env, 'Step 7 — sales (salesdt -> installment.plan)',
            'installment.plan', 'sale')

admin = env.ref('base.user_admin')
company = env.company

# resolve the imported masters once, rather than per row
def _index(prefix, model):
    out = {}
    for d in env['ir.model.data'].sudo().search(
            [('module', '=', 'a2z'), ('name', '=like', prefix + '%')]):
        out[d.name[len(prefix):]] = d.res_id
    return out

cust_by_key = _index('secus_', 'res.partner')
# salesdt.xbase_amount is 0 on every row and xstdprice is only the PLOT's list
# price. The contract money lives on the customer: verified against the
# schedules, sum(installmentmst.xamount) == xtotalamt - xbookpay - xdownpay for
# 82% of customers exactly. So the plan total is xtotalamt and the up-front
# money (booking + down payment) is Odoo's down_payment, which makes
# financed_amount equal the schedule.
money = {}
for r in load('secus'):
    money[clean(r.get('xcus'))] = (
        as_float(r.get('xtotalamt')), as_float(r.get('xbookpay')), as_float(r.get('xdownpay')))
item_by_key = _index('item_', 'product.template')
item_by_key.update(_index('flat_', 'product.template'))   # FN- flat codes
agent_by_key = _index('agent_', 'hr.employee')
print('resolved masters: %s customers, %s items, %s agents'
      % ('{:,}'.format(len(cust_by_key)), '{:,}'.format(len(item_by_key)),
         '{:,}'.format(len(agent_by_key))))

tmpl_to_variant = {}
n = 0
for row in load('salesdt'):
    n += 1
    key = clean(row.get('salesdtsl'))
    cus = clean(row.get('xcus'))
    item = clean(row.get('xitemcode'))
    if not key:
        step.reject('(no id)', 'sale row has no salesdtsl', row)
        continue
    if clean(row.get('xstatus')) == 'Deleted':
        step.reject(key, 'sale marked Deleted in the source', row)
        continue
    partner_id = cust_by_key.get(cus.replace('-', '_'))or cust_by_key.get(cus)
    if not partner_id:
        step.reject(key, 'customer %s not imported' % cus, row)
        continue
    tmpl_id = item_by_key.get(item.replace('-', '_')) or item_by_key.get(item)
    if not tmpl_id:
        step.reject(key, 'plot %s not imported' % item, row)
        continue
    if tmpl_id not in tmpl_to_variant:
        v = Product.search([('product_tmpl_id', '=', tmpl_id)], limit=1)
        tmpl_to_variant[tmpl_id] = v.id if v else False
    variant_id = tmpl_to_variant[tmpl_id]
    if not variant_id:
        step.reject(key, 'plot %s has no product variant' % item, row)
        continue

    total, book, down = money.get(cus, (0.0, 0.0, 0.0))
    amount = total or as_float(row.get('xstdprice')) or as_float(row.get('xrate'))
    upfront = book + down
    if upfront >= amount:          # never let the up-front exceed the contract
        upfront = 0.0
    sale_date = as_date(row.get('xdate'))
    vals = {
        'partner_id': partner_id,
        'user_id': admin.id,
        'company_id': company.id,
        'billing_date': min(max(int(sale_date[8:10]), 1), 28) if sale_date else 1,
        'down_payment': upfront,
        'product_line_ids': [(0, 0, {
            'product_id': variant_id,
            'quantity': 1.0,
            'price_unit': amount,
            'name': item,
        })],
    }
    agent_id = agent_by_key.get(clean(row.get('xagent')).replace('-', '_')) \
        or agent_by_key.get(clean(row.get('xagent')))
    if agent_id:
        vals['employee_id'] = agent_id       # Sales Representative
    try:
        step.upsert(key, vals)
    except Exception as exc:
        step.reject(key, '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:90]), row)

print('salesdt rows read: %s' % '{:,}'.format(n))
step.report(expected=n - len(step.rejects))
print('')
print('installment plans now: %s' % '{:,}'.format(Plan.search_count([])))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
