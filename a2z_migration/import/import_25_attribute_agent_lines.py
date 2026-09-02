# -*- coding: utf-8 -*-
"""
Step 25 — put the agent on the journal lines that are about that agent

The A2Z Payment Voucher entries record what each agent was paid, and the source
attributes every taka of it: 18,500 vouchers, 413 agents, ৳290,684,419 on
`7200 Agent Salary Advance` plus ৳36,260,444 on `7005 Commission`, with nothing
unattributable.

None of that reached Odoo. Step 11 loaded the lines with **no partner at all**,
so the General Ledger shows the totals and the Partner Ledger shows nobody —
you can see that ৳290m was paid to agents and not which agents. That is the
difference between a number and a record.

The link is the voucher: `payment.xvoucher` names the agent (`xagentid`), and
step 11 wrote the voucher at the front of each move's `ref`.

Only the AGENT side of the entry is attributed — 7200 and 7005. The cash side
(1029) is left alone: cash has no counterparty, and stamping a partner on it
would double the agent's apparent activity in every partner report.

A note on the account itself, since the name invites the wrong conclusion:
`7200 Agent Salary Advance` is `xacctype = Expenditure` in A2Z's own chart, not
an asset. These are commission payouts expensed under a misleading name — NOT
advances the agents owe back. That is also why the account is only ever
debited: you do not credit an expense account to clear it.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Emp = env['hr.employee'].sudo()

# voucher -> agent code
agent_of = {}
for row in load('payment'):
    voucher = clean(row.get('xvoucher'))
    if voucher:
        agent_of[voucher] = clean(row.get('xagentid'))
print('payment vouchers: %s' % '{:,}'.format(len(agent_of)))

# agent code -> the partner Odoo should show in the ledger
partner_of_code = {}
for emp in Emp.search([('legacy_agent_code', '!=', False)]):
    if emp.work_contact_id:
        partner_of_code[emp.legacy_agent_code] = emp.work_contact_id.id
print('agents with a contact: %s' % '{:,}'.format(len(partner_of_code)))

# the lines to attribute: agent-side accounts on the payment vouchers
env.cr.execute("""
    SELECT l.id, split_part(m.ref, ' ', 1)
      FROM account_move_line l
      JOIN account_move m ON m.id = l.move_id
      JOIN account_account a ON a.id = l.account_id
     WHERE l.partner_id IS NULL
       AND a.code_store->>'1' IN ('7200', '7005')
       AND m.ref LIKE 'PAY%'
""")
rows = env.cr.fetchall()
print('agent-side lines with no partner: %s' % '{:,}'.format(len(rows)))

by_partner = defaultdict(list)
missing_voucher = missing_agent = 0
for line_id, voucher in rows:
    code = agent_of.get(voucher)
    if not code:
        missing_voucher += 1
        continue
    partner_id = partner_of_code.get(code)
    if not partner_id:
        missing_agent += 1
        continue
    by_partner[partner_id].append(line_id)

attributable = sum(len(v) for v in by_partner.values())
print('   attributable            : %s' % '{:,}'.format(attributable))
print('   voucher not in `payment`: %s' % '{:,}'.format(missing_voucher))
print('   agent has no contact    : %s' % '{:,}'.format(missing_agent))
print('   distinct agents         : %s' % '{:,}'.format(len(by_partner)))

if not DRY:
    for partner_id, ids in by_partner.items():
        for i in range(0, len(ids), 5000):
            env.cr.execute("UPDATE account_move_line SET partner_id = %s WHERE id IN %s",
                           (partner_id, tuple(ids[i:i + 5000])))
    env.cr.commit()
    env.invalidate_all()

env.cr.execute("""
    SELECT a.code_store->>'1', count(*), count(l.partner_id),
           round(sum(l.debit - l.credit))::bigint
      FROM account_move_line l
      JOIN account_account a ON a.id = l.account_id
     WHERE a.code_store->>'1' IN ('7200', '7005')
     GROUP BY 1 ORDER BY 1
""")
print('')
print('%-8s %10s %14s %18s' % ('ACCOUNT', 'LINES', 'WITH PARTNER', 'BALANCE'))
for code, lines, with_partner, balance in env.cr.fetchall():
    print('%-8s %10s %14s %18s' % (code, '{:,}'.format(lines),
                                   '{:,}'.format(with_partner), '{:,}'.format(balance)))

env.cr.execute("""
    SELECT p.name, count(*), round(sum(l.debit - l.credit))::bigint
      FROM account_move_line l
      JOIN account_account a ON a.id = l.account_id
      JOIN res_partner p ON p.id = l.partner_id
     WHERE a.code_store->>'1' = '7200'
     GROUP BY 1 ORDER BY 3 DESC LIMIT 10
""")
print('')
print('who took the most (now visible in the Partner Ledger):')
for name, lines, amount in env.cr.fetchall():
    print('   %-34s %6s vouchers %16s' % ((name or '')[:34], '{:,}'.format(lines),
                                          '{:,}'.format(amount)))
print('   control: AG-000037 Md. Abdul Kadir Sikder 728 / 25,831,861')

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    print('\nCOMMITTED')
