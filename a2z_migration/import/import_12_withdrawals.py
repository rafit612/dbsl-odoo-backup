# -*- coding: utf-8 -*-
"""
Step 12 — payment (19,434) -> commission.withdrawal
          agsalary (27,241) -> the agent balance ledger

This is the part of the commission story that is NOT blocked. `agsalary` is a
signed ledger and it settles the debit/credit question on its own:

    xsign = +1    7,810 rows    1,119,475,339    commission EARNED
    xsign = -1   19,431 rows      333,218,137    PAID OUT
                                 -------------
    outstanding balance                786,257,202

The 19,431 debit rows line up with `payment` (19,434 disbursements, 2 still
Pending), which carries the document detail — date, method, and VAT withheld
(xgvat + xcvat, 6,077,333 in total).

Deliberately NOT touched: `agentcommission` (570,480 rows). It is the
per-collection apportionment detail and nobody has yet confirmed what `xcomm`
means. It also does not agree with this ledger — 1,373,553,200 against
1,119,475,339 earned — so guessing would corrupt every historical figure.
Balances and payouts migrate from `agsalary`/`payment`, which do agree.

VAT withheld has no field on commission.withdrawal yet; it is recorded in the
note until one exists.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_float, as_date   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

# skip_balance_check: these payouts already happened. See the comment on
# commission.withdrawal._check_withdrawal_amount — 291 agents were paid more
# than the agent ledger records as earned, so validating history against a
# balance we cannot fully reconstruct would drop real payment records.
W = env['commission.withdrawal'].sudo().with_context(skip_balance_check=True)
company = env.company

emp_by_code = {}
for d in env['ir.model.data'].sudo().search(
        [('module', '=', 'a2z'), ('name', '=like', 'agent_%')]):
    emp_by_code[d.name[6:]] = d.res_id
print('employees available: %s' % '{:,}'.format(len(emp_by_code)))

STATE = {'Paid': 'paid', 'Pending': 'submitted', 'Rejected': 'rejected'}

# NOTE — earnings are NOT imported here.
#
# `agsalary` (+1) and `agentcommission` are the SAME money at two levels of
# detail: agsalary aggregates per agent per period what agentcommission records
# per collection. Importing both would double every agent's earnings.
#
# Step 13 loads `agentcommission` as the commission records, because it is the
# granular version — it names the voucher each share came from and separates
# the company's own margin from real agent commission. `agsalary` stays what it
# is best at: the reconciliation reference, read below but not turned into rows.

# ── 12b. the payouts ─────────────────────────────────────────────────────
step = Step(env(context=dict(env.context, skip_balance_check=True)),
            'Step 12b — agent payouts (payment -> commission.withdrawal)',
            'commission.withdrawal', 'payout')
items = []
n = no_emp = 0
total = vat_total = 0.0
for row in load('payment'):
    n += 1
    code = clean(row.get('xagentid'))
    emp_id = emp_by_code.get(code.replace('-', '_')) or emp_by_code.get(code)
    if not emp_id:
        no_emp += 1
        step.reject(clean(row.get('xsl')), 'agent %s not imported' % code, row)
        continue
    amount = as_float(row.get('xamount'))
    vat = as_float(row.get('xgvat')) + as_float(row.get('xcvat'))
    total += amount
    vat_total += vat
    note = 'A2Z payout %s' % clean(row.get('xvoucher'))
    if vat:
        note += ' | VAT withheld %.2f (gvat %s + cvat %s)' % (
            vat, clean(row.get('xgvat')), clean(row.get('xcvat')))
    if clean(row.get('xpaidby')):
        note += ' | paid by %s' % clean(row.get('xpaidby'))
    vals = {
        'employee_id': emp_id,
        'withdrawal_amount': amount,
        'state': STATE.get(clean(row.get('xstatus')), 'draft'),
        'company_id': company.id,
        'notes': note,
    }
    pay_date = as_date(row.get('xpaiddate')) or as_date(row.get('xdate'))
    if pay_date:
        vals['payment_date'] = pay_date
    items.append((clean(row.get('xsl')), vals))

print('payment rows read : %s' % '{:,}'.format(n))
print('   agent not found: %s' % '{:,}'.format(no_emp))
print('   to import      : %s' % '{:,}'.format(len(items)))
print('   value          : %s' % '{:,.0f}'.format(total))
print('   VAT withheld   : %s' % '{:,.0f}'.format(vat_total))

if items:
    step.bulk(items, chunk=1000)
step.report(expected=len(items))

# ── the ledger, for reconciliation ───────────────────────────────────────
print('')
print('agsalary — the agent ledger (read for reconciliation, not imported as rows)')
earned = paid = 0.0
per_agent = defaultdict(float)
rows = 0
for row in load('agsalary'):
    rows += 1
    amt = as_float(row.get('xamount'))
    if clean(row.get('xsign')) == '1':
        earned += amt
        per_agent[clean(row.get('xagent'))] += amt
    else:
        paid += amt
        per_agent[clean(row.get('xagent'))] -= amt
print('   rows            : %s' % '{:,}'.format(rows))
print('   earned (+1)     : %s' % '{:,.0f}'.format(earned))
print('   paid out (-1)   : %s' % '{:,.0f}'.format(paid))
print('   outstanding     : %s' % '{:,.0f}'.format(earned - paid))
print('   agents with a balance: %s' % '{:,}'.format(len([v for v in per_agent.values() if abs(v) > 0.5])))
top = sorted(per_agent.items(), key=lambda kv: -kv[1])[:5]
print('   largest balances:')
for code, bal in top:
    print('      %-12s %s' % (code, '{:,.0f}'.format(bal)))

print('')
print('withdrawals in Odoo now: %s  (paid: %s)'
      % ('{:,}'.format(W.search_count([])), '{:,}'.format(W.search_count([('state', '=', 'paid')]))))
print('CONTROL: payments 333,220,752 | earned 1,119,475,339 | outstanding 786,257,202')

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
