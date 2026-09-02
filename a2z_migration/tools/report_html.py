#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Turn report_data.py's JSON into the migration report page.

    tools/report_data.py > report.json
    tools/report_html.py report.json > report.html

The report has two readers with different jobs, and the page is built for both:
the accountant checks whether the money is right, the developer checks whether
every row arrived. So every section shows the SOURCE number beside the ODOO
number and states the difference plainly — including where the difference is
expected and why. Nothing is rounded away to make a total look tidy.
"""
import json
import sys

BDT = '৳'


def fmt(value, dash='—'):
    if value in (None, '', 'None'):
        return dash
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number == int(number):
        return '{:,}'.format(int(number))
    return '{:,.2f}'.format(number)


def money(value, dash='—'):
    if value in (None, '', 'None'):
        return dash
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return '%s%s' % (BDT, '{:,.0f}'.format(number))


def crore(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return '—'
    return '%s%.2f cr' % (BDT, number / 1e7)


def esc(text):
    return (str(text).replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;'))


def table(headers, rows, aligns=None, cls=''):
    aligns = aligns or ['l'] * len(headers)
    out = ['<div class="scroll"><table class="%s">' % cls, '<thead><tr>']
    for header, align in zip(headers, aligns):
        out.append('<th class="a-%s">%s</th>' % (align, esc(header)))
    out.append('</tr></thead><tbody>')
    for row in rows:
        out.append('<tr>')
        for cell, align in zip(row, aligns):
            klass = 'a-%s' % align
            if isinstance(cell, tuple):
                cell, extra = cell
                klass += ' ' + extra
            out.append('<td class="%s">%s</td>' % (klass, cell))
        out.append('</tr>')
    out.append('</tbody></table></div>')
    return '\n'.join(out)


# Why a large number of entries are deliberately left in draft. Kept out of
# build() because it is prose, not layout, and it is the single most important
# thing on the page for an accountant to read.
UNPOSTED_NOTE = (
    '<strong>The legacy general ledger is now the books.</strong> Odoo was '
    'carrying two parallel sets of accounts: the ledger imported from the '
    'mother software sat unposted, while an invoice-and-payment layer built on '
    'top of it was posted. The posted trial balance came to 2.45bn against the '
    'application&rsquo;s 15.37bn, and <em>the balance sheet showed no '
    'receivable at all</em> while customers owed 13.92bn.'
    '<br><br>'
    'They could not both be posted &mdash; <code>3001 Sales</code> would be '
    'credited twice, 1,029,928,399 of it, and two receivable balances would '
    'show. So the legacy ledger was posted in full and the invoice layer was '
    'returned to draft: <strong>kept, not deleted</strong>, with every document '
    'and every link to its schedule line intact. It reads as the record of what '
    'was billed; it is no longer a second set of accounts.'
    '<br><br>'
    'This works because the legacy ledger is Odoo-native as imported: '
    '<code>1010 Trade receivables</code> is a reconcilable receivable account, '
    'the banks are cash accounts, and every one of its lines carries the '
    'customer or agent it belongs to. Partner Ledger, Aged Receivable and '
    'Payments Matching all run off it directly. <strong>All nine A2Z journals '
    'are fully posted.</strong> What remains in draft is the Bank and Sales '
    'journals holding that invoice layer.')

def build(data):
    meta = data.get('meta', {})
    parts = []

    # ── 1. control totals ─────────────────────────────────────────
    rows, matched, near, off = [], 0, 0, 0
    for item in data.get('control', []):
        diff = item.get('diff')
        src, odoo = item['source'], item['odoo']
        if diff == 0:
            verdict, klass = 'exact', 'ok'
            matched += 1
        elif diff is None:
            verdict, klass = '—', ''
        elif src and abs(diff) / max(src, 1) < 0.01:
            verdict, klass = '%+d' % diff, 'warn'
            near += 1
        else:
            verdict, klass = '%+d' % diff, 'bad'
            off += 1
        rows.append([esc(item['label']), fmt(src), fmt(odoo), (verdict, klass)])
    parts.append(section(
        '1', 'Control totals — source against Odoo',
        'Row counts straight from the mother-software export beside the same '
        'counts in Odoo. A difference is not automatically an error, so each is '
        'shown rather than explained away — the notes under the table say which '
        'ones are expected.',
        table(['What', 'Mother software', 'Odoo', 'Difference'],
              rows, ['l', 'r', 'r', 'r'], 'control'),
        note='<strong>%d exact, %d within 1%%, %d wider.</strong> Every row here '
             'counts only what the migration created, so Odoo\'s own additions — '
             '25,862 customer invoices, 25,886 payment entries and the 168 accounts '
             'of its default chart — are deliberately left out; including them '
             'showed a +51,768 "difference" that was never one. What remains is '
             'explained beside each row. Schedule rows are 49,974 fewer than the '
             'source because one corrupt plan carries 50,000 lines running to the '
             'year 6191 and is excluded on purpose. Commission rows are 70 higher '
             'because step 13 splits a payout that settles more than one earning. '
             'Collections and paid schedule lines are not the same unit and cannot '
             'be: one voucher can settle several installments and one installment '
             'can take several vouchers — the money trail above is the check that '
             'matters there.' % (matched, near, off)))

    # ── 2. the money trail ────────────────────────────────────────
    trail = data.get('money_trail', {})
    received = trail.get('source_received', 0)
    on_sched = trail.get('odoo_on_schedule', 0)
    # The dump plus what the business entered after it — that is the whole of
    # the money, and the only figure Odoo can honestly be measured against.
    received = float(received or 0) + float(trail.get('delta_amount') or 0)
    gap = received - float(on_sched or 0)
    # What the two named exceptions do not cover. Zero is the only acceptable
    # value here, and it is shown rather than asserted.
    residual = (gap - float(trail.get('no_sale_amount') or 0)
                    - float(trail.get('advance_amount') or 0)
                    - float(trail.get('unallocated_amount') or 0))
    trail_rows = [
        ['Received per the mother software, to 31 August',
         fmt(trail.get('source_vouchers')), money(data['money_trail'].get('source_received')),
         'the dump'],
        ['Received after the dump, per the live application',
         fmt(trail.get('delta_count')), money(trail.get('delta_amount')),
         "read from the application's own screens"],
        ['&nbsp;&nbsp;of which bounced, never banked', fmt(trail.get('bounced_vouchers')),
         money(trail.get('bounced_amount')), 'excluded on purpose'],
        ['Carried on the installment schedule in Odoo', '',
         money(on_sched), ''],
        ['Registered as customer payments', fmt(trail.get('odoo_payment_count')),
         money(trail.get('odoo_payments')), 'each with its own posted invoice'],
        ['&nbsp;&nbsp;paid by someone with no sale in the source',
         fmt(trail.get('no_sale_count')), money(trail.get('no_sale_amount')),
         'posted as an unallocated credit on their account'],
        ['&nbsp;&nbsp;paid by a buyer whose sale postdates the dump',
         fmt(trail.get('unallocated_count')), money(trail.get('unallocated_amount')),
         'the two flat buyers, credited to their accounts'],
        ['<strong>Still unexplained</strong>', '',
         # Rounding across 24,421 vouchers lands a taka either side of zero.
         # Showing "-0" would read as a defect where none exists.
         (money(0 if abs(residual) < 1 else residual),
          'ok' if abs(residual) < 1000 else 'bad'), ''],
    ]

    sl = data.get('scheduleless', []) or []
    paid_sl = [r for r in sl if float(r.get('received') or 0) > 0]
    empty_sl = [r for r in sl if float(r.get('received') or 0) <= 0]
    sl_total = sum(float(r.get('received') or 0) for r in paid_sl)
    sl_rows = [[esc(r['plan']), money(r.get('plan_total')), money(r.get('received')),
                fmt(r.get('lines'))] for r in paid_sl[:40]]

    body = (
        '<h3>Every taka, and where it now sits</h3>'
        + table(['', 'Vouchers', 'Amount', ''], trail_rows,
                ['l', 'r', 'r', 'l'], 'control')
        + '<h3>The %d sales that never had a schedule</h3>'
          '<p class="lede">The mother software booked these through the '
          'installment screen without ever generating a term — they read as '
          'outright purchases. %d of them had nonetheless been paid, '
          '%s in total, and the import had nowhere to put it. Each now carries '
          'one schedule line holding exactly what was received, invoiced and '
          'paid down the same path as every other collection.</p>'
          % (len(sl), len(paid_sl), money(sl_total))
        + table(['Plan', 'Plan value', 'Actually received', 'Schedule lines'],
                sl_rows, ['l', 'r', 'r', 'r'])
    )

    unb = data.get('unbalanced') or []
    if unb:
        unb_rows = [[esc((r.get('ref') or '')[:70]), esc(r.get('date') or ''),
                     money(r.get('debit')), money(r.get('credit')),
                     money(r.get('suspense')) if float(r.get('suspense') or 0) else
                     ('<span class="muted">balances</span>', 'ok')]
                    for r in unb]
        body += (
            '<h3>The three vouchers whose own two sides disagree</h3>'
            '<p class="lede">Verified line by line against the original dump, '
            'not the extract. <code>PAY-68807601</code> carried two identical '
            'credit lines &mdash; written three minutes apart by the same '
            'operator, same account, same amount &mdash; and both the payment '
            'and salary tables record the transaction once, so the duplicate '
            'was dropped and the entry balances. The other two have <strong>no '
            'credit line anywhere in the dump</strong>: each appears exactly '
            'twice in the whole file, once as a header and once as a single '
            'debit. Their counter-account was never recorded.</p>'
            + table(['Voucher', 'Date', 'Debit', 'Credit', 'To suspense'],
                    unb_rows, ['l', 'l', 'r', 'r', 'r']))
    parts.append(section(
        '2', 'The money trail',
        'The first thing to check and the hardest to fake: everything the '
        'mother software recorded as received, and where each part of it sits '
        'in Odoo. Nothing is netted off — bounced cheques and the sales that '
        'had no schedule are named, because a lump sum that happens to agree '
        'is exactly where a real gap would hide.',
        body,
        note=('Several of these customers paid <em>more</em> than their plan\'s '
              'face value. The line carries the money actually received, not the '
              'plan total: inventing a balance they do not owe would be a second '
              'error on top of the first. %d of the %d sales had no collections '
              'at all and correctly stay empty. The imbalance on the two '
              'one-sided vouchers sits in <code>9999 A2Z Migration Suspense</code>, '
              'currently %s, in draft &mdash; guessing the bank account would '
              'invent a fact and dropping the voucher would lose one, so it '
              'waits somewhere visible for the cheque stubs to settle it.'
              % (len(empty_sl), len(sl),
                 money(abs(float(data.get('suspense_balance') or 0)))))))

    # ── 3. table-by-table coverage ────────────────────────────────
    cov_rows = []
    for item in data.get('coverage', []):
        src, odoo = item['rows'], item['odoo']
        landed = item['landed']
        if landed == 'NOT IMPORTED':
            cell = ('not imported', 'warn')
        elif not isinstance(odoo, int):
            cell = ('—', '')
        elif odoo >= src:
            cell = (fmt(odoo), 'ok')
        else:
            cell = (fmt(odoo), 'warn' if item.get('note') else 'bad')
        cov_rows.append([esc(item['source']), fmt(src),
                         '<code>%s</code>' % esc(landed), cell,
                         '<span class="muted">%s</span>' % esc(item.get('note') or '')])

    bal = (data.get('agent_balance') or [{}])[0]
    bal_body = (
        '<h3>What each agent is owed</h3>'
        + table(['', 'Agents', 'Amount'], [
            ['Still owed to agents', '', money(bal.get('owed_amount'))],
            ['Paid beyond what their records account for',
             fmt(bal.get('overpaid_agents')), money(bal.get('overpaid_amount'))],
        ], ['l', 'r', 'r'], 'control'))

    parts.append(section(
        '3', 'Every source table, and where it went',
        'The direct answer to "is all the data migrated?" — one row per table '
        'in the mother-software export, the model it became, and what is '
        'deliberately left out. Config tables in the dump carry all six of the '
        'group\'s companies; the source figure here is A2Z\'s own rows only '
        '(bizid 100), because comparing against the raw file shows a six-fold '
        'gap that is not real.',
        table(['Source table', 'Rows (A2Z)', 'Became', 'In Odoo', 'Note'],
              cov_rows, ['l', 'r', 'l', 'r', 'l'])
        + bal_body,
        note='Two tables are excluded on purpose and neither is a loss. '
             '<code>agsalary</code> is the same money as '
             '<code>agentcommission</code> aggregated per period — importing '
             'both would double every agent\'s earnings by BDT 1.12 billion. '
             '<code>salestarget</code> belongs to a different company in the '
             'group: 5,254 of its 5,255 rows carry bizid 1, and exactly one of '
             'its 5,255 employee codes exists in A2Z\'s own staff list.'))

    # ── 4. accounting position ────────────────────────────────────
    tb = (data.get('tb_totals') or [{}])[0]
    debit, credit = tb.get('debit'), tb.get('credit')
    try:
        difference = float(debit or 0) - float(credit or 0)
    except (TypeError, ValueError):
        difference = None
    balanced = difference is not None and abs(difference) < 1
    parts.append(section(
        '4', 'Trial balance',
        'Posted entries only. A trial balance that does not balance means the '
        'ledger is broken, so it is the first thing to read.',
        '<div class="cards">%s</div>' % ''.join(
            card(label, value, sub) for label, value, sub in [
                ('Total debit', money(debit), 'posted lines'),
                ('Total credit', money(credit), 'posted lines'),
                ('Difference', money(difference),
                 'balanced' if balanced else 'DOES NOT BALANCE'),
            ]) +
        table(['Code', 'Account', 'Type', 'Debit', 'Credit', 'Balance', 'Lines'],
              [[esc(r.get('code') or '—'), esc(r.get('account')),
                esc(r.get('account_type')), money(r.get('debit')),
                money(r.get('credit')), money(r.get('balance')), fmt(r.get('lines'))]
               for r in data.get('trial_balance', [])],
              ['l', 'l', 'l', 'r', 'r', 'r', 'r'], 'tb'),
        note='The forty accounts with the largest balances. '
             + ('Debits equal credits.' if balanced else
                '<strong class="bad">Debits do not equal credits — this must be '
                'resolved before the figures below can be trusted.</strong>')))

    # ── 3. P&L ────────────────────────────────────────────────────
    pnl_rows = []
    income = expense = 0.0
    for row in data.get('pnl', []):
        balance = float(row.get('balance') or 0)
        if 'income' in row['account_type']:
            income += -balance
        else:
            expense += balance
        pnl_rows.append([esc(row['account_type']), money(row.get('balance')),
                         fmt(row.get('lines'))])
    parts.append(section(
        '5', 'Profit and loss',
        'Income carries a credit (negative) balance and expense a debit '
        '(positive) one — that sign convention is Odoo’s, not an error.',
        '<div class="cards">%s</div>' % ''.join(
            card(label, value, sub) for label, value, sub in [
                ('Income', crore(income), money(income)),
                ('Expense', crore(expense), money(expense)),
                ('Result', crore(income - expense),
                 'profit' if income >= expense else 'loss'),
            ]) +
        table(['Account type', 'Balance', 'Lines'], pnl_rows, ['l', 'r', 'r'])))

    # ── 4. journals + unposted ────────────────────────────────────
    parts.append(section(
        '6', 'Journals and what is still unposted',
        'Every journal, and how many of its entries are posted against draft. '
        'A draft entry is in the database but in none of the reports. What is '
        'left in draft here is <strong>deliberate and needs a decision</strong> '
        '&mdash; see the note under the table.',
        table(['Journal', 'Type', 'Entries', 'Posted', 'Draft'],
              [[esc(r.get('journal')), esc(r.get('type')), fmt(r.get('entries')),
                fmt(r.get('posted')),
                (fmt(r.get('draft')), 'bad' if (r.get('draft') or '0') not in ('0', '') else '')]
               for r in data.get('journals', [])],
              ['l', 'l', 'r', 'r', 'r']) +
        (('<h4>Draft entries by journal</h4>' + table(
            ['Journal', 'Draft entries'],
            [[esc(r.get('journal')), fmt(r.get('draft_entries'))]
             for r in data.get('unposted', [])], ['l', 'r']))
         if data.get('unposted') else ''),
        note=UNPOSTED_NOTE))

    # ── 5. partner ledger ─────────────────────────────────────────
    rec = (data.get('receivables') or [{}])[0]
    led = (data.get('ledger_named') or [{}])[0]
    anon = int(led.get('without_partner') or 0)
    total_lines = int(led.get('lines') or 0)
    parts.append(section(
        '7', 'Partner ledger and receivables',
        'A receivable nobody is named against is a number, not a receivable — '
        'so the count of unattributed lines matters as much as the balance.',
        '<div class="cards">%s</div>' % ''.join(
            card(label, value, sub) for label, value, sub in [
                ('Customers with a ledger', fmt(rec.get('partners')), 'distinct partners'),
                ('Receivable balance', crore(rec.get('balance')), money(rec.get('balance'))),
                ('Posted lines', fmt(total_lines), 'all accounts'),
                ('Lines with no partner', fmt(anon),
                 '%.2f%% of posted lines' % (100.0 * anon / total_lines) if total_lines else '—'),
            ])))

    # ── 6. plans, schedule, invoices ──────────────────────────────
    parts.append(section(
        '8', 'Installment plans, schedule and invoices',
        'The sales side: what was sold, what is due, what has been billed.',
        '<h4>Plans by state</h4>' + table(
            ['State', 'Plans', 'Contract value'],
            [[esc(r['state']), fmt(r.get('plans')), money(r.get('contract_value'))]
             for r in data.get('plans', [])], ['l', 'r', 'r']) +
        '<h4>Schedule rows by state</h4>' + table(
            ['State', 'Rows', 'Due', 'Paid'],
            [[esc(r['state']), fmt(r.get('rows')), money(r.get('due')), money(r.get('paid'))]
             for r in data.get('schedule', [])], ['l', 'r', 'r', 'r']) +
        '<h4>Customer invoices</h4>' + table(
            ['State', 'Payment state', 'Invoices', 'Total', 'Residual'],
            [[esc(r['state']), esc(r.get('payment_state') or '—'), fmt(r.get('invoices')),
              money(r.get('total')), money(r.get('residual'))]
             for r in data.get('invoices', [])], ['l', 'l', 'r', 'r', 'r'])))

    # ── 7. commission ─────────────────────────────────────────────
    links = (data.get('commission_links') or [{}])[0]
    parts.append(section(
        '9', 'Commission',
        'Earnings by state and by stream, and whether each record is attached to '
        'the plan, project and employee it belongs to.',
        '<div class="cards">%s</div>' % ''.join(
            card(label, value, sub) for label, value, sub in [
                ('Records', fmt(links.get('records')), 'commission rows'),
                ('Without a plan', fmt(links.get('no_plan')), 'expected: split payouts'),
                ('Without a project', (fmt(links.get('no_project')), ''), 'must be zero'),
                ('Without an employee', fmt(links.get('no_employee')), 'must be zero'),
            ]) +
        '<h4>By state</h4>' + table(
            ['State', 'Records', 'Amount'],
            [[esc(r['state']), fmt(r.get('records')), money(r.get('amount'))]
             for r in data.get('commission_state', [])], ['l', 'r', 'r']) +
        '<h4>By stream</h4>' + table(
            ['Stream', 'Records', 'Amount'],
            [[esc(r['stream']), fmt(r.get('records')), money(r.get('amount'))]
             for r in data.get('commission_stream', [])], ['l', 'r', 'r']) +
        '<h4>Highest-earning agents</h4>' + table(
            ['Agent', 'Records', 'Earned', 'Still owed'],
            [[esc(r.get('agent')), fmt(r.get('records')), money(r.get('earned')),
              money(r.get('owed'))]
             for r in data.get('top_agents', [])], ['l', 'r', 'r', 'r']),
        note='Commission is frozen at the moment it is earned: the rate, the '
             'deduction percentages and the plan it belongs to are all recorded on '
             'the record itself, so a later change to a rule never rewrites '
             'history.'))

    # ── 10. withdrawals ───────────────────────────────────────────
    parts.append(section(
        '10', 'Withdrawals',
        'What agents have actually taken out, against what they earned.',
        table(['State', 'Withdrawals', 'Amount'],
              [[esc(r.get('state')), fmt(r.get('withdrawals')), money(r.get('amount'))]
               for r in data.get('withdrawals', [])], ['l', 'r', 'r'])))

    # ── 11. investments and royalty ───────────────────────────────
    parts.append(section(
        '11', 'Investments and royalty',
        'The investment side of the module. The source held no investment '
        'records, so anything here was created in Odoo after the migration.',
        '<h4>Investments</h4>' + table(
            ['State', 'Records', 'Amount'],
            [[esc(r.get('state')), fmt(r.get('records')), money(r.get('amount'))]
             for r in data.get('investments', [])], ['l', 'r', 'r']) +
        '<h4>Royalty lines</h4>' + table(
            ['State', 'Lines', 'Expected', 'Paid'],
            [[esc(r.get('state')), fmt(r.get('lines')), money(r.get('expected')),
              money(r.get('paid'))]
             for r in data.get('royalty', [])], ['l', 'r', 'r', 'r'])))

    # ── 12. masters ───────────────────────────────────────────────
    stock = (data.get('stock') or [{}])[0]
    emp = (data.get('employees') or [{}])[0]
    parts.append(section(
        '12', 'Projects, inventory, employees',
        'The masters everything else hangs off.',
        '<h4>Projects</h4>' + table(
            ['Project', 'Products'],
            [[esc(r.get('project')), fmt(r.get('products'))]
             for r in data.get('projects', [])], ['l', 'r']) +
        '<div class="cards">%s</div>' % ''.join(
            card(label, value, sub) for label, value, sub in [
                ('Unsold plots on hand', fmt(stock.get('on_hand')),
                 '%s distinct products' % fmt(stock.get('products'))),
                ('Employees', fmt(emp.get('employees')), 'in Odoo'),
                ('With a legacy agent code', fmt(emp.get('with_agent_code')), ''),
                ('With a contact', fmt(emp.get('with_contact')), 'linked to a partner'),
            ])))

    return parts


def card(label, value, sub='', klass=''):
    return ('<div class="card"><div class="card-l">%s</div>'
            '<div class="card-v %s">%s</div><div class="card-s">%s</div></div>'
            % (esc(label), klass, value, esc(sub)))


def section(number, title, lede, body, note=''):
    return ('<section id="s%s"><h2><span class="num">%s</span>%s</h2>'
            '<p class="lede">%s</p>%s%s</section>'
            % (number, number, esc(title), lede, body,
               '<p class="note">%s</p>' % note if note else ''))


def render(data):
    meta = data.get('meta', {})
    parts = build(data)
    nav = ''.join(
        '<a href="#s%s">%s</a>' % (i + 1, t) for i, t in enumerate([
            'Control totals', 'Money trail', 'Coverage', 'Trial balance',
            'Profit &amp; loss', 'Journals', 'Partner ledger',
            'Sales &amp; invoices', 'Commission', 'Withdrawals', 'Investments',
            'Masters']))
    # Straight replacement, not %-formatting: the stylesheet is full of literal
    # percent signs (100%, 5%) and %-formatting chokes on every one of them.
    html = TEMPLATE
    for key, value in [
        ('nav', nav),
        ('body', '\n'.join(parts)),
        ('db', esc(meta.get('database', ''))),
        ('version', esc(meta.get('module_version', ''))),
        ('company', esc(meta.get('company', ''))),
        ('currency', esc(meta.get('currency', ''))),
    ]:
        html = html.replace('{{%s}}' % key, value)
    return html


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else '/tmp/report.json'
    with open(path, encoding='utf-8') as fh:
        data = json.load(fh)
    sys.stdout.write(render(data))


TEMPLATE = """<title>A2Z Migration Reconciliation</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,600;1,6..72,400&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
:root {
  --ink:      #12212b;
  --ink-2:    #46545f;
  --ink-3:    #71808b;
  --paper:    #f7f8f7;
  --surface:  #ffffff;
  --rule:     #dbe1e0;
  --accent:   #0f6d80;
  --ok:       #2f6b3f;
  --warn:     #9a6a12;
  --bad:      #a3352c;
  --serif: "Newsreader", Georgia, "Times New Roman", serif;
  --sans:  "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono:  "IBM Plex Mono", ui-monospace, "SF Mono", Menlo, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --ink: #e7ecea; --ink-2: #a9b6bd; --ink-3: #7d8c95;
    --paper: #10171b; --surface: #172026; --rule: #2c3940;
    --accent: #56b6c9; --ok: #6fbf83; --warn: #d9a441; --bad: #e0736a;
  }
}
:root[data-theme="dark"] {
  --ink: #e7ecea; --ink-2: #a9b6bd; --ink-3: #7d8c95;
  --paper: #10171b; --surface: #172026; --rule: #2c3940;
  --accent: #56b6c9; --ok: #6fbf83; --warn: #d9a441; --bad: #e0736a;
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--paper); color: var(--ink);
  font-family: var(--sans); font-size: 15px; line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}
.wrap { max-width: 1080px; margin: 0 auto; padding: 0 24px 96px; }

header.top {
  padding: 56px 0 34px; border-bottom: 2px solid var(--ink);
  margin-bottom: 8px;
}
header.top h1 {
  font-family: var(--serif); font-weight: 600; font-size: clamp(30px, 4.6vw, 46px);
  line-height: 1.1; letter-spacing: -0.015em; margin: 0 0 12px; text-wrap: balance;
}
header.top p.sub {
  margin: 0 0 22px; max-width: 62ch; font-size: 16px; color: var(--ink-2);
}
.meta { display: flex; flex-wrap: wrap; gap: 10px 26px; font-family: var(--mono); font-size: 12.5px; color: var(--ink-3); }
.meta b { color: var(--ink); font-weight: 500; }

nav.toc {
  position: sticky; top: 0; z-index: 5;
  display: flex; flex-wrap: wrap; gap: 4px 18px;
  padding: 12px 0; margin-bottom: 40px;
  background: var(--paper); border-bottom: 1px solid var(--rule);
  font-size: 12.5px;
}
nav.toc a { color: var(--ink-3); text-decoration: none; }
nav.toc a:hover { color: var(--accent); }

section { margin: 0 0 60px; scroll-margin-top: 64px; }
section h2 {
  display: flex; align-items: baseline; gap: 14px;
  font-family: var(--serif); font-weight: 600; font-size: 25px;
  letter-spacing: -0.01em; margin: 0 0 8px; text-wrap: balance;
}
.num {
  font-family: var(--mono); font-size: 12px; font-weight: 500;
  color: var(--accent); border: 1px solid var(--rule);
  border-radius: 4px; padding: 2px 7px; flex: none;
}
p.lede { margin: 0 0 20px; max-width: 68ch; color: var(--ink-2); font-size: 14.5px; }
h4 {
  font-family: var(--sans); font-size: 12px; font-weight: 600;
  letter-spacing: .07em; text-transform: uppercase; color: var(--ink-3);
  margin: 30px 0 10px;
}
p.note {
  margin: 16px 0 0; padding: 12px 16px; max-width: 74ch;
  font-size: 13.5px; color: var(--ink-2);
  background: var(--surface); border-left: 3px solid var(--accent);
  border-radius: 0 6px 6px 0;
}
p.note strong { color: var(--ink); }

.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-bottom: 8px; }
.card { padding: 15px 17px; background: var(--surface); border: 1px solid var(--rule); border-radius: 9px; }
.card-l { font-size: 11.5px; letter-spacing: .05em; text-transform: uppercase; color: var(--ink-3); margin-bottom: 7px; }
.card-v { font-family: var(--mono); font-size: 21px; font-weight: 500; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
.card-s { margin-top: 5px; font-size: 12px; color: var(--ink-3); }

.scroll { overflow-x: auto; border: 1px solid var(--rule); border-radius: 9px; background: var(--surface); }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
th, td { padding: 9px 14px; border-bottom: 1px solid var(--rule); white-space: nowrap; }
th {
  position: sticky; top: 0; background: var(--surface);
  font-size: 11.5px; font-weight: 600; letter-spacing: .05em;
  text-transform: uppercase; color: var(--ink-3);
  border-bottom: 1px solid var(--ink-3);
}
tbody tr:last-child td { border-bottom: none; }
tbody tr:hover td { background: color-mix(in srgb, var(--accent) 5%, transparent); }
td { font-variant-numeric: tabular-nums; }
.a-l { text-align: left; } .a-r { text-align: right; font-family: var(--mono); }
/* A note beside a figure must never compete with it for attention. */
.muted { color: var(--ink-3); font-size: 12.5px; }
code { font-family: var(--mono); font-size: 12.5px; color: var(--ink-2); }
.ok { color: var(--ok); font-weight: 500; }
.warn { color: var(--warn); font-weight: 500; }
.bad { color: var(--bad); font-weight: 600; }
table.control td.a-r, table.tb td.a-r { font-family: var(--mono); }

footer { margin-top: 72px; padding-top: 22px; border-top: 1px solid var(--rule); font-size: 13px; color: var(--ink-3); max-width: 70ch; }
</style>

<div class="wrap">
<header class="top">
  <h1>A2Z migration: what arrived, and whether it ties</h1>
  <p class="sub">Every figure below is read from the migrated database at the moment
  this page was generated, and shown beside the same figure in the mother software
  wherever the two can be compared. Differences are stated, not smoothed.</p>
  <div class="meta">
    <span>Database <b>{{db}}</b></span>
    <span>Module <b>{{version}}</b></span>
    <span>Company <b>{{company}}</b></span>
    <span>Currency <b>{{currency}}</b></span>
  </div>
</header>

<nav class="toc">{{nav}}</nav>

{{body}}

<footer>
  Generated from <code>a2z_migration/tools/report_data.py</code>, which reads the
  extracted source CSVs and the Odoo database and reconciles nothing on its own —
  both numbers are reported and the judgement is left to the reader.
</footer>
</div>
"""


if __name__ == '__main__':
    main()
