# -*- coding: utf-8 -*-
"""
Step 102 — put the customer or agent on the delta vouchers' lines

Step 27 gives every legacy line its party, and it is written to be safely
re-runnable. It still could not fix these: it maps a voucher to a customer
through `installmentcoll.xvoucher` and the other extracted tables, and the 73
delta vouchers came from the live application, not the dump. They are in no
CSV step 27 reads, so it walks straight past them.

The result was 57 receivable lines carrying BDT 51,099,912 with no partner —
money the General Ledger shows and the Partner Ledger and Aged Receivable do
not. As step 27 puts it: a receivable you cannot attribute to a customer is
not a receivable, it is a number.

`delta__voucher_lines.csv` already holds what is needed: every line's
`sub_account` is the party's own code, `CUS000195` or `AG-000037`. This matches
on voucher plus account plus that code and writes the partner.

Cash and bank lines are left alone, exactly as step 27 leaves them: a cash
line's counterparty is the bank, not the customer, and stamping the customer
there would show them moving money they never touched.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean  # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_notrack=True))

Line = env['account.move.line'].sudo()
Partner = env['res.partner'].sudo()
Employee = env['hr.employee'].sudo()
IMD = env['ir.model.data'].sudo()

# code -> partner, for both kinds of party the vouchers name
partner_by_code = {}
for partner in Partner.search([('maryland_customer_id', '!=', False)]):
    partner_by_code[partner.maryland_customer_id] = partner.id
for employee in Employee.search([('legacy_agent_code', '!=', False)]):
    contact = employee.work_contact_id
    if contact:
        partner_by_code.setdefault(employee.legacy_agent_code, contact.id)

print('parties resolvable by code: %s' % '{:,}'.format(len(partner_by_code)))

# voucher + account code -> party code, from the delta lines themselves
want = {}
for row in load('delta__voucher_lines', bizid=''):
    sub = clean(row.get('sub_account'))
    if not sub:
        continue
    want[(clean(row.get('voucher')), clean(row.get('account')))] = sub
print('delta lines naming a party  : %s' % len(want))

# the move for each delta voucher
move_by_voucher = {}
for data in IMD.search([('module', '=', 'a2z'), ('model', '=', 'account.move'),
                        ('name', '=like', 'move_%')]):
    move_by_voucher[data.name[5:]] = data.res_id

set_ = missing_party = no_move = 0
for (voucher, account_code), code in sorted(want.items()):
    move_id = move_by_voucher.get(voucher)
    if not move_id:
        no_move += 1
        continue
    partner_id = partner_by_code.get(code)
    if not partner_id:
        missing_party += 1
        print('   %-16s no party in Odoo for %s' % (voucher, code))
        continue
    lines = Line.search([
        ('move_id', '=', move_id),
        ('partner_id', '=', False),
        ('account_id.code', '=', account_code.replace('-', '.')),
    ])
    # Never the cash or bank side — that counterparty is the bank.
    lines = lines.filtered(lambda l: l.account_id.account_type != 'asset_cash')
    if lines:
        lines.write({'partner_id': partner_id})
        set_ += len(lines)

print('')
print('lines given a party      : %s' % set_)
print('party not found in Odoo  : %s' % missing_party)
print('voucher not in Odoo      : %s' % no_move)

# ── the last few, from the narration itself ──────────────────────────────
# Six original vouchers survived every mapping step and still had no party.
# Their own reference names the customer outright —
#   "CLRC004337 Received from customer: CUS000576-Sumaiya Rahman ..."
# — so there is nothing to infer: the code is written on the line. This reads
# it rather than leaving BDT 3,140,423 anonymous over a lookup that missed.
import re  # noqa: E402

CODE = re.compile(r'customer:\s*([A-Z0-9]{6,12})-')
rescued = 0
for line in Line.search([('partner_id', '=', False),
                         ('account_id.code', '=', '1010')]):
    match = CODE.search(line.move_id.ref or '')
    if not match:
        continue
    partner_id = partner_by_code.get(match.group(1))
    if partner_id:
        line.partner_id = partner_id
        rescued += 1
        print('   %-14s -> %s' % (match.group(1), (line.move_id.ref or '')[:44]))
print('rescued from the narration: %s' % rescued)

env.cr.execute("""
    SELECT count(*), coalesce(round(sum(abs(l.debit - l.credit))::numeric, 0), 0)
      FROM account_move_line l
      JOIN account_move m ON m.id = l.move_id
      JOIN account_account a ON a.id = l.account_id
     WHERE m.state = 'posted' AND a.code_store->>'1' = '1010'
       AND l.partner_id IS NULL""")
n, value = env.cr.fetchone()
print('receivable lines still anonymous: %s (%s)' % (n, '{:,.0f}'.format(value or 0)))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
