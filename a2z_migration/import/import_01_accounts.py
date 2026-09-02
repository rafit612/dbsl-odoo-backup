# -*- coding: utf-8 -*-
"""
Step 1 — glchart (1,362) -> account.account

The source keeps a five-level account tree (xacclevel1..5). Odoo has a flat
account list plus groups, so the levels are folded into the account code and
the account's group, not recreated as a hierarchy.

Source types map: Expenditure 858 -> expense, Asset 252 -> asset, Liability 156
-> liability, Income 96 -> income. The finer Odoo type (receivable, payable,
bank, …) cannot be derived from the source, so a sensible default is used per
family and flagged for review rather than guessed per account.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

# The family from xacctype, and the SPECIFIC type from xaccusage. The source
# states which accounts are receivable, payable, bank and cash outright — AR 2,
# AP 1, Bank 7, Cash 1, Ledger 216 — so none of it has to be guessed. Getting
# this wrong matters: Odoo only tracks a partner balance, and only reconciles,
# on accounts typed receivable or payable.
TYPE = {
    'Asset': 'asset_current',
    'Liability': 'liability_current',
    'Income': 'income',
    'Expenditure': 'expense',
    'Expense': 'expense',
    'Equity': 'equity',
}
USAGE = {
    'AR': 'asset_receivable',
    'AP': 'liability_payable',
    'Bank': 'asset_cash',
    'Cash': 'asset_cash',
}

step = Step(env, 'Step 1 — chart of accounts (glchart -> account.account)',
            'account.account', 'acc')
company = env.company
seen = set()
duplicates = []
n = 0
by_type = {}
by_usage = {}

for row in load('glchart'):
    n += 1
    code = clean(row.get('xacc'))
    name = clean(row.get('xdesc')) or code
    src_type = clean(row.get('xacctype'))
    if not code:
        step.reject('(no code)', 'account has no xacc', row)
        continue
    # Odoo 19 accepts only alphanumerics and dots in an account code; the
    # source uses hyphens for sub-accounts ("7005-0001").
    code = code.replace('-', '.').replace(' ', '')
    if code in seen:
        # A real duplicate in the source: 7084 is both "AG-192, Moyen Uddin"
        # and "AG-000070 Md. Ruhul Amin". Suffixing keeps both accounts and
        # their ledger entries rather than silently dropping one; the pair is
        # listed below so someone can merge them by hand.
        suffix = 2
        while '%s.%d' % (code, suffix) in seen:
            suffix += 1
        duplicates.append((code, '%s.%d' % (code, suffix), name))
        code = '%s.%d' % (code, suffix)
    seen.add(code)
    usage = clean(row.get('xaccusage'))
    account_type = USAGE.get(usage) or TYPE.get(src_type)
    if not account_type:
        step.reject(code, 'unmapped account type %r' % src_type, row)
        continue
    if usage in USAGE:
        by_usage[usage] = by_usage.get(usage, 0) + 1
    by_type[account_type] = by_type.get(account_type, 0) + 1
    vals = {
        'code': code[:64],
        'name': name[:120],
        'account_type': account_type,
        'company_ids': [(6, 0, [company.id])],
        'reconcile': account_type in ('asset_receivable', 'liability_payable'),
    }
    try:
        step.upsert(code, vals)
    except Exception as exc:
        step.reject(code, '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:90]), row)

print('glchart rows read: %s' % '{:,}'.format(n))
print('by Odoo account type: %s' % by_type)
print('typed from xaccusage: %s' % (by_usage or 'none'))
step.report(expected=n - len(step.rejects))
if duplicates:
    print('')
    print('%d account code(s) duplicated in the SOURCE — both kept, renamed:' % len(duplicates))
    for original, renamed, desc in duplicates:
        print('   %-12s -> %-14s %s' % (original, renamed, desc[:44]))
print('')
print('accounts in this company now: %s'
      % '{:,}'.format(env['account.account'].search_count([])))
print('')
print('receivable / payable / bank / cash, typed from the source:')
for acc in env['account.account'].search(
        [('account_type', 'in', ('asset_receivable', 'liability_payable', 'asset_cash'))],
        order='account_type, code'):
    print('   %-10s %-42s %-20s reconcile=%s'
          % (acc.code, (acc.name or '')[:42], acc.account_type, acc.reconcile))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
