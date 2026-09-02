# -*- coding: utf-8 -*-
"""
Step 13 — agentcommission (570,480) -> commission.record

What `xcomm` actually is, established from the data rather than assumed:

  * For 24,293 of 24,368 collections, the rows against a voucher sum to
    EXACTLY 100% of the money collected. So it is not "commission payable" —
    it is a full apportionment of every taka across the parties.
  * The company's own agent codes take most of it:
        AG-000001  Company Account        680,486,909   49.5%
        AG-000004  Company                291,978,065   21.3%
        AG-000002  Company Share Holder
        ------------------------------------------------------
        company combined                 972,802,376   70.8%
        real agents                       400,750,824   29.2%

So `xcomm` is each party's SHARE of the money: retained margin for the company
accounts, commission for everyone else. Only the 29.2% belongs to agents.

That is why the earlier reading looked wrong. Treating the whole 1.37bn as
agent commission overstates what is owed by roughly 2.4x, and made 291 agents
appear to have been overpaid.

Company shares are imported too, but flagged in the note and left OUT of the
agent balance by giving them state 'cancelled' — they are not commission owed
to a salesperson, and counting them would inflate every payable figure.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_float, as_date   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
LIMIT = int(os.environ.get('A2Z_COMM_LIMIT', '0'))
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

CR = env['commission.record'].sudo()
company = env.company

emp_by_code = {}
for d in env['ir.model.data'].sudo().search(
        [('module', '=', 'a2z'), ('name', '=like', 'agent_%')]):
    emp_by_code[d.name[6:]] = d.res_id
print('employees available: %s' % '{:,}'.format(len(emp_by_code)))

# which agent codes are the company itself
company_codes = set()
for row in load('agent'):
    name = clean(row.get('xshort')).lower()
    if 'company' in name or 'share holder' in name:
        company_codes.add(clean(row.get('xagent')))
print('company accounts (not agent commission): %s' % ', '.join(sorted(company_codes)))

# the A2Z commission stream -> the module's stream_type
STREAM = {
    'Installment': 'installment',
    'Sales': 'legacy',
    'Booking Payment': 'booking',
    'Booking Payment Extend': 'booking',
    'Down Payment': 'down',
}

step = Step(env, 'Step 13 — commission history (agentcommission -> commission.record)',
            'commission.record', 'comm')
items = []
n = no_emp = 0
agent_total = company_total = 0.0
by_stream = defaultdict(float)
for row in load('agentcommission'):
    n += 1
    if LIMIT and len(items) >= LIMIT:
        break
    code = clean(row.get('xagentid'))
    emp_id = emp_by_code.get(code.replace('-', '_')) or emp_by_code.get(code)
    if not emp_id:
        no_emp += 1
        continue
    amount = as_float(row.get('xcomm'))
    if amount == 0:
        continue
    is_company = code in company_codes
    if is_company:
        company_total += amount
    else:
        agent_total += amount
        by_stream[clean(row.get('xcomtype'))] += amount
    service = as_float(row.get('xservice_pct'))
    items.append((clean(row.get('xsl')), {
        'employee_id': emp_id,
        'base_amount': amount,
        'commission_rate': as_float(row.get('xcompct')),
        'commission_amount': amount,
        'deduction_percent': 0.0,
        'administration_deduction_percent': 0.0,
        'stream_type': STREAM.get(clean(row.get('xcomtype')), 'legacy'),
        'commission_type': 'hierarchy',
        # Company margin is recorded for traceability but must never count as
        # money owed to a salesperson.
        'state': 'cancelled' if is_company else 'paid',
        'date': as_date(row.get('xdate')) or False,
        'company_id': company.id,
        'notes': ('A2Z %s on %s%s' % (
            clean(row.get('xcomtype')), clean(row.get('xsaleid')),
            ' | COMPANY SHARE, not agent commission' if is_company else
            (' | service %s%%' % service if service else ''))),
    }))

print('agentcommission rows read : %s' % '{:,}'.format(n))
print('   agent not imported     : %s' % '{:,}'.format(no_emp))
print('   to import              : %s' % '{:,}'.format(len(items)))
print('   agent commission       : %s' % '{:,.0f}'.format(agent_total))
print('   company margin         : %s' % '{:,.0f}'.format(company_total))
print('   agent commission by stream:')
for k, v in sorted(by_stream.items(), key=lambda kv: -kv[1]):
    print('      %-26s %s' % (k, '{:,.0f}'.format(v)))

if items:
    step.bulk([(k, {kk: vv for kk, vv in v.items() if vv is not False}) for k, v in items],
              chunk=2000)
step.report(expected=len(items))
print('')
print('CONTROL: agent share 400,750,824 | company share 972,802,376 | paid out 333,220,752')

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
