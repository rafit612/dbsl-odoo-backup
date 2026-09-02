#!/usr/bin/env python3
"""Extract the tables the migration needs into out/*.csv."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import a2z_reader

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'out')

# Only what the plan actually consumes. The other 74 tables are empty and the
# 34 views are derived.
TABLES = [
    ('glchart', 'chart of accounts'),
    ('glchartsub', 'account sub-codes'),
    ('designation', 'designation commission rates'),
    ('agent', 'sales agents'),
    ('emp', 'employees'),
    ('salesagentparent', 'upline hierarchy'),
    ('secus', 'customers'),
    ('seitem', 'plots'),
    ('flats', 'flats'),
    ('plot_rate_dtls', 'plot rates'),
    ('salesdt', 'sales'),
    ('installmentmst', 'installment schedules'),
    ('installmentcoll', 'collections'),
    ('downpayment_collection', 'down payments'),
    ('agentcommission', 'commission apportionment'),
    ('agsalary', 'agent ledger'),
    ('payment', 'agent disbursements'),
    ('designation_by_sale', 'designation snapshot per sale'),
    ('glheader', 'vouchers'),
    ('gldetail', 'journal lines'),
    ('glchequereg', 'cheque register'),
    ('pabuziness', 'company register'),
]

if __name__ == '__main__':
    only = set(sys.argv[1:])
    print('%-26s %12s  %s' % ('TABLE', 'ROWS', 'WHAT'))
    print('-' * 68)
    total = 0
    for table, what in TABLES:
        if only and table not in only:
            continue
        t0 = time.time()
        try:
            n = a2z_reader.to_csv(table, OUT)
        except KeyError as exc:
            print('%-26s %12s  %s' % (table, 'MISSING', exc))
            continue
        total += n
        print('%-26s %12s  %-32s %.1fs' % (table, '{:,}'.format(n), what, time.time() - t0))
    print('-' * 68)
    print('%-26s %12s' % ('total', '{:,}'.format(total)))
    print('\nwritten to %s' % OUT)
