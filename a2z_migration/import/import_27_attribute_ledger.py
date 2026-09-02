# -*- coding: utf-8 -*-
"""
Step 27 — no anonymous lines: put the customer or agent on every legacy entry

The ledgers were loading but reading as one anonymous mass. Worst of all,
`1010 Trade receivables` held **31,434 lines and ৳13,899,029,173 with not one
partner on them** — so the General Ledger showed the money and the Partner
Ledger and Aged Receivable showed nobody. A receivable you cannot attribute to
a customer is not a receivable, it is a number.

Every voucher type in the source names its party, so none of this had to stay
anonymous:

    PAY   19,795   the agent      payment.xvoucher -> xagentid
    INSV  16,687   the customer   installmentcoll.xvoucher -> xcus
    CLRC   7,687   the customer   installmentcoll (cheque clearing)
    SINV   2,812   the customer   the narration begins with the code:
                                  "CUS000001-MD. ABDUL KA..." — all 2,812 do
    EXTV   1,474   the customer   downpayment_collection.xvoucher -> xcus
    JV       144   usually none   genuine journal adjustments
    RCPT       7   usually none

WHICH LINES GET THE PARTNER — every line of the voucher EXCEPT the cash and
bank ones. A cash line's counterparty is the bank, not the customer; stamping
the customer there would make them appear to have moved money they never
touched, and would double their activity in every partner report. Receivable,
income and expense lines carry the party, which is what the Partner Ledger,
Aged Partner Balance and Partner-grouped P&L actually read.

Runs after step 25, which did the PAY/7200 side; this covers everything else
and is safe to re-run — it only ever touches lines whose partner is still null.
"""
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Partner = env['res.partner'].sudo()
Emp = env['hr.employee'].sudo()

# ── voucher -> party code ────────────────────────────────────────────────
party = {}
for row in load('installmentcoll'):
    voucher = clean(row.get('xvoucher'))
    if voucher:
        party[voucher] = ('C', clean(row.get('xcus')).upper())
for row in load('downpayment_collection'):
    voucher = clean(row.get('xvoucher'))
    if voucher:
        party[voucher] = ('C', clean(row.get('xcus')).upper())
for row in load('payment'):
    voucher = clean(row.get('xvoucher'))
    if voucher:
        party[voucher] = ('A', clean(row.get('xagentid')))
# SINV: the customer code is the first token of the narration
sinv = 0
for row in load('glheader'):
    voucher = clean(row.get('xvoucher'))
    if not voucher.startswith('SINV'):
        continue
    match = re.match(r'^\s*([A-Z0-9]{6,12})\s*-', clean(row.get('xnarration')))
    if match:
        party[voucher] = ('C', match.group(1).upper())
        sinv += 1
print('vouchers with a known party: %s  (of which SINV from the narration: %s)'
      % ('{:,}'.format(len(party)), '{:,}'.format(sinv)))

# ── party code -> partner id ─────────────────────────────────────────────
customer_of = {(p.maryland_customer_id or '').upper(): p.id
               for p in Partner.search([('maryland_customer_id', '!=', False)])}
agent_of = {e.legacy_agent_code: e.work_contact_id.id
            for e in Emp.search([('legacy_agent_code', '!=', False)]) if e.work_contact_id}
print('customers: %s | agents with a contact: %s'
      % ('{:,}'.format(len(customer_of)), '{:,}'.format(len(agent_of))))

# ── the anonymous lines, excluding cash and bank ─────────────────────────
env.cr.execute("""
    SELECT l.id, split_part(m.ref, ' ', 1)
      FROM account_move_line l
      JOIN account_move m ON m.id = l.move_id
      JOIN account_account a ON a.id = l.account_id
     WHERE l.partner_id IS NULL
       AND a.account_type <> 'asset_cash'
       AND m.ref IS NOT NULL
""")
rows = env.cr.fetchall()
print('anonymous non-cash lines: %s' % '{:,}'.format(len(rows)))

by_partner = defaultdict(list)
stats = defaultdict(int)
for line_id, voucher in rows:
    found = party.get(voucher)
    if not found:
        stats['voucher has no party in the source'] += 1
        continue
    kind, code = found
    partner_id = (customer_of.get(code) if kind == 'C'
                  else agent_of.get(code) or agent_of.get(code.replace('_', '-')))
    if not partner_id:
        stats['party %s not in Odoo' % ('customer' if kind == 'C' else 'agent')] += 1
        continue
    by_partner[partner_id].append(line_id)
    stats['attributable'] += 1

for label, n in sorted(stats.items(), key=lambda kv: -kv[1]):
    print('   %-42s %s' % (label, '{:,}'.format(n)))
print('   %-42s %s' % ('distinct parties', '{:,}'.format(len(by_partner))))

if not DRY:
    for partner_id, ids in by_partner.items():
        for i in range(0, len(ids), 5000):
            env.cr.execute("UPDATE account_move_line SET partner_id = %s WHERE id IN %s",
                           (partner_id, tuple(ids[i:i + 5000])))
    env.cr.commit()
    env.invalidate_all()

print('')
env.cr.execute("""
    SELECT a.code_store->>'1', left(a.name->>'en_US', 30), a.account_type,
           count(*), count(l.partner_id), round(sum(l.debit - l.credit))::bigint
      FROM account_move_line l JOIN account_account a ON a.id = l.account_id
     GROUP BY 1,2,3 HAVING count(*) > 100 ORDER BY count(*) - count(l.partner_id) DESC LIMIT 12
""")
print('%-7s %-30s %-16s %8s %8s %16s' % ('CODE', 'ACCOUNT', 'TYPE', 'LINES', 'NAMED', 'BALANCE'))
for code, name, atype, lines, named, balance in env.cr.fetchall():
    print('%-7s %-30s %-16s %8s %8s %16s'
          % (code, name, atype, '{:,}'.format(lines), '{:,}'.format(named),
             '{:,}'.format(balance)))

env.cr.execute("""
    SELECT count(*) FILTER (WHERE l.partner_id IS NULL) AS anonymous,
           count(*) AS total
      FROM account_move_line l JOIN account_account a ON a.id = l.account_id
     WHERE a.account_type IN ('asset_receivable', 'liability_payable')
""")
anon, total = env.cr.fetchone()
print('')
print('receivable/payable lines with NO partner: %s of %s'
      % ('{:,}'.format(anon), '{:,}'.format(total)))

env.cr.execute("""
    SELECT p.name, round(sum(l.debit - l.credit))::bigint
      FROM account_move_line l
      JOIN account_account a ON a.id = l.account_id
      JOIN res_partner p ON p.id = l.partner_id
     WHERE a.account_type = 'asset_receivable'
     GROUP BY 1 ORDER BY 2 DESC LIMIT 8
""")
print('')
print('biggest customer receivable balances (Partner Ledger now has these):')
for name, balance in env.cr.fetchall():
    print('   %-40s %16s' % ((name or '')[:40], '{:,}'.format(balance)))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    print('\nCOMMITTED')
