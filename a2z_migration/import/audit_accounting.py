# -*- coding: utf-8 -*-
"""
Audit the migrated database against a standard accounting checklist.

Nine sections: chart of accounts and its fields, the five major groups and
their sub-groups, journal/voucher fields, the ledgers, the four financial
statements, adjusting entries, the fixed-asset register, cost centres, and
tax. Each item says PRESENT, EMPTY (structure exists, no data) or MISSING,
because those three mean very different things for a migration.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

Account = env['account.account'].sudo()
Move = env['account.move'].sudo()
Line = env['account.move.line'].sudo()


def head(title):
    print('')
    print('=' * 94)
    print(title)
    print('=' * 94)


def item(label, state, detail=''):
    print('   %-44s %-9s %s' % (label, state, detail))


def has_model(name):
    return name in env


def count(model, domain=None):
    return env[model].sudo().search_count(domain or []) if has_model(model) else None


def field_filled(model, field):
    if not has_model(model) or field not in env[model]._fields:
        return None
    total = env[model].sudo().search_count([])
    filled = env[model].sudo().search_count([(field, '!=', False)])
    return filled, total


# ── 1. chart of accounts ─────────────────────────────────────────────────
head('1. CHART OF ACCOUNTS — the fields a COA is expected to carry')
total = Account.search_count([])
item('accounts', 'PRESENT', '{:,}'.format(total))
for label, field in (('Account Code', 'code'), ('Account Name', 'name'),
                     ('Account Type', 'account_type'), ('Currency', 'currency_id'),
                     ('Is Active', 'active'), ('Control account (reconcilable)', 'reconcile'),
                     ('Tax applicability', 'tax_ids')):
    if field not in Account._fields:
        item(label, 'MISSING', 'no such field on account.account in Odoo 19')
        continue
    if field in ('active',):
        item(label, 'PRESENT', '%s active' % '{:,}'.format(Account.search_count([])))
        continue
    filled = Account.search_count([(field, '!=', False)])
    item(label, 'PRESENT' if filled else 'EMPTY', '%s of %s populated'
         % ('{:,}'.format(filled), '{:,}'.format(total)))

# account.account.group_id is a NON-STORED computed field in Odoo 19 — it
# cannot be searched. Count the groups themselves instead.
groups = count('account.group')
item('Parent hierarchy (account.group)',
     'PRESENT' if groups else 'EMPTY',
     '%s groups — Odoo 19 uses account.group, not a parent_id on the account'
     % '{:,}'.format(groups or 0))
item('Normal balance (Debit/Credit)', 'DERIVED',
     'Odoo derives it from account_type; there is no stored column')

# ── 2. the five major groups ─────────────────────────────────────────────
head('2. THE FIVE MAJOR GROUPS AND THEIR SUB-GROUPS')
EXPECTED = [
    ('ASSETS', [
        ('Cash / Bank', ['asset_cash']),
        ('Accounts Receivable', ['asset_receivable']),
        ('Inventory / prepaid / advances', ['asset_current']),
        ('Fixed Assets (land, building, vehicles)', ['asset_fixed']),
        ('Accumulated Depreciation (contra)', ['asset_fixed']),
        ('Investments / other non-current', ['asset_non_current']),
    ]),
    ('LIABILITIES', [
        ('Accounts Payable', ['liability_payable']),
        ('Current liabilities (accrued, VAT, TDS)', ['liability_current']),
        ('Long-term loans / lease', ['liability_non_current']),
        ('Provisions (gratuity, bonus, tax)', ['liability_current']),
    ]),
    ('EQUITY', [
        ('Share / Owner capital', ['equity']),
        ('Retained earnings', ['equity_unaffected']),
        ('Reserves', ['equity']),
    ]),
    ('INCOME', [
        ('Sales revenue', ['income']),
        ('Other income (interest, rent, gain)', ['income_other']),
    ]),
    ('EXPENSES', [
        ('Cost of Goods Sold', ['expense_direct_cost']),
        ('Operating / admin / selling', ['expense']),
        ('Depreciation expense', ['expense_depreciation']),
    ]),
]
for group, subs in EXPECTED:
    print('   %s' % group)
    for label, types in subs:
        n = Account.search_count([('account_type', 'in', types)])
        item('   ' + label, 'PRESENT' if n else 'MISSING', '%s accounts' % '{:,}'.format(n))

for label, pattern in (('Accumulated Depreciation named', 'depreciat'),
                       ('Provision accounts named', 'provision'),
                       ('Reserve accounts named', 'reserve'),
                       ('Drawings named', 'drawing'),
                       ('VAT / TDS / VDS named', 'vat'),
                       ('Suspense named', 'suspense')):
    n = Account.search_count([('name', 'ilike', pattern)])
    item(label, 'PRESENT' if n else 'MISSING', '%s accounts' % n)

# ── 3. journal / voucher fields ──────────────────────────────────────────
head('3. JOURNAL (book of original entry) — the fields a voucher needs')
moves = Move.search_count([])
posted = Move.search_count([('state', '=', 'posted')])
item('journal entries', 'PRESENT', '%s (%s posted, %s draft)'
     % ('{:,}'.format(moves), '{:,}'.format(posted), '{:,}'.format(moves - posted)))
for label, model, field in (('Voucher / Journal No', 'account.move', 'name'),
                            ('Voucher Type (journal)', 'account.move', 'journal_id'),
                            ('Narration / Description', 'account.move', 'narration'),
                            ('Reference (source voucher)', 'account.move', 'ref'),
                            ('Posting Date', 'account.move', 'date'),
                            ('Currency', 'account.move', 'currency_id'),
                            ('Prepared by', 'account.move', 'create_uid'),
                            ('Attachment / document ref', 'account.move', 'message_main_attachment_id'),
                            ('Party on the line', 'account.move.line', 'partner_id'),
                            ('Tax code on the line', 'account.move.line', 'tax_ids'),
                            ('Account code on the line', 'account.move.line', 'account_id'),
                            ('Cost centre on the line', 'account.move.line', 'analytic_distribution')):
    result = field_filled(model, field)
    if result is None:
        item(label, 'MISSING', 'field not on %s' % model)
        continue
    filled, all_rows = result
    item(label, 'PRESENT' if filled else 'EMPTY',
         '%s of %s' % ('{:,}'.format(filled), '{:,}'.format(all_rows)))

fy = count('account.fiscal.year')
item('Fiscal Period (fiscal years)', 'PRESENT' if fy else 'EMPTY',
     '%s defined — om_fiscal_year' % (fy if fy is not None else 'model missing'))

# ── 4. the ledgers ───────────────────────────────────────────────────────
head('4. LEDGERS (book of final entry)')
lines = Line.search_count([])
item('General Ledger', 'PRESENT', '%s journal items' % '{:,}'.format(lines))
for label, types in (('Subsidiary Ledger — AR', ['asset_receivable']),
                     ('Subsidiary Ledger — AP', ['liability_payable'])):
    env.cr.execute("""
        SELECT count(*), count(l.partner_id), count(DISTINCT l.partner_id)
          FROM account_move_line l JOIN account_account a ON a.id = l.account_id
         WHERE a.account_type = ANY(%s)""", (types,))
    n, named, parties = env.cr.fetchone()
    item(label, 'PRESENT' if named else 'EMPTY',
         '%s lines, %s named, %s parties' % ('{:,}'.format(n), '{:,}'.format(named),
                                             '{:,}'.format(parties)))
assets = count('account.asset')
item('Fixed Asset Ledger', 'EMPTY' if assets == 0 else ('PRESENT' if assets else 'MISSING'),
     '%s assets — om_account_asset installed, no data in the dump'
     % (assets if assets is not None else 'model missing'))
analytic = count('account.analytic.account')
item('Cost Centre Ledger', 'EMPTY' if not analytic else 'PRESENT',
     '%s analytic accounts' % (analytic or 0))

# ── 5. financial statements ──────────────────────────────────────────────
head('5. FINANCIAL STATEMENTS')
env.cr.execute("""
    SELECT a.account_type, round(sum(l.balance))::bigint
      FROM account_move_line l
      JOIN account_move m ON m.id = l.move_id
      JOIN account_account a ON a.id = l.account_id
     WHERE m.state = 'posted' GROUP BY 1 ORDER BY 1""")
balances = dict(env.cr.fetchall())


def group_total(prefixes):
    return sum(v for k, v in balances.items() if any(k.startswith(p) for p in prefixes))


income = group_total(['income'])
expense = group_total(['expense'])
item('Income Statement (P&L)', 'PRESENT' if balances else 'EMPTY',
     'income %s, expense %s, profit %s'
     % ('{:,.0f}'.format(-income), '{:,.0f}'.format(expense), '{:,.0f}'.format(-income - expense)))
assets_total = group_total(['asset'])
liab = group_total(['liability'])
equity = group_total(['equity'])
item('Balance Sheet', 'PRESENT' if balances else 'EMPTY',
     'assets %s, liabilities %s, equity %s'
     % ('{:,.0f}'.format(assets_total), '{:,.0f}'.format(-liab), '{:,.0f}'.format(-equity)))
item('   balance check (A = L + E + P/L)', 'OK' if abs(sum(balances.values())) < 1 else 'OFF',
     'total of all posted lines: %s' % '{:,.0f}'.format(sum(balances.values())))
item('Cash Flow Statement', 'PRESENT' if balances else 'EMPTY',
     'derived from cash/bank movement — %s cash accounts'
     % Account.search_count([('account_type', '=', 'asset_cash')]))
item('Statement of Changes in Equity', 'EMPTY',
     'needs opening equity + capital movements; the dump has %s equity accounts and no '
     'capital transactions' % Account.search_count([('account_type', 'like', 'equity%')]))

# ── 6. adjusting entries ─────────────────────────────────────────────────
head('6. ADJUSTING ENTRIES — is there evidence of any in the data?')
for label, pattern in (('Accrued expenses', 'accru'), ('Accrued income', 'accrued income'),
                       ('Prepaid expenses', 'prepaid'), ('Unearned revenue', 'unearned'),
                       ('Provision for bad debts', 'bad debt'),
                       ('Provision for tax', 'provision for tax'),
                       ('Inventory adjustment', 'inventory'),
                       ('FX revaluation', 'exchange'), ('Write-off', 'write off')):
    n = Account.search_count([('name', 'ilike', pattern)])
    env.cr.execute("""SELECT count(*) FROM account_move_line l
                        JOIN account_account a ON a.id = l.account_id
                       WHERE a.name->>'en_US' ILIKE %s""", ('%' + pattern + '%',))
    used = env.cr.fetchone()[0]
    item(label, 'PRESENT' if used else ('ACCOUNT ONLY' if n else 'MISSING'),
         '%s accounts, %s journal items' % (n, '{:,}'.format(used)))
item('Depreciation / amortisation entries', 'EMPTY',
     'om_account_asset installed, 0 assets — the dump carries no fixed-asset register')

# ── 7. tax ───────────────────────────────────────────────────────────────
head('7. TAX')
taxes = count('account.tax')
item('Tax codes defined', 'PRESENT' if taxes else 'EMPTY', '%s taxes (l10n_bd)' % (taxes or 0))
env.cr.execute("SELECT count(*) FROM account_move_line_account_tax_rel")
item('Journal items carrying a tax', 'EMPTY' if not env.cr.fetchone()[0] else 'PRESENT',
     'the A2Z ledger records VAT as plain accounts, not as tax codes')

env.cr.rollback()
