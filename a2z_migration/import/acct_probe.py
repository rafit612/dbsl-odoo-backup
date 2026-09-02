D = env(user=2)['commission.dashboard']
a = D.get_accounting_stats()
def m(v): return '{:,.2f}'.format(v or 0)
for k in ('receivable','cash_and_bank','revenue','expense','payable',
          'total_debit','total_credit','balance_difference'):
    print('   %-20s %s' % (k, m(a.get(k))))
print('   %-20s %s posted / %s draft' % ('entries', '{:,}'.format(a['posted_entries']),
                                          '{:,}'.format(a['draft_entries'])))
