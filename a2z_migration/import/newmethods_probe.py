D = env(user=2)['commission.dashboard']
def money(v): return '{:,.0f}'.format(v or 0)
g = D.get_generation_stats()
print('GENERATION  %s records  %s' % ('{:,}'.format(g['total_count']), money(g['total_amount'])))
for k, v in g['by_payment_state'].items():
    print('   %-14s %9s  %s' % (v['name'], '{:,}'.format(v['count']), money(v['amount'])))
r = D.get_records_stats()
print('RECORDS     %s records  %s' % ('{:,}'.format(r['total_count']), money(r['total_amount'])))
for k, v in sorted(r['by_state'].items(), key=lambda x: -x[1]['count']):
    print('   %-14s %9s  %s' % (v['name'], '{:,}'.format(v['count']), money(v['amount'])))
w = D.get_withdrawal_stats()
print('WITHDRAWALS %s requests %s' % ('{:,}'.format(w['total_count']), money(w['total_amount'])))
for k, v in sorted(w['by_state'].items(), key=lambda x: -x[1]['count'])[:4]:
    print('   %-14s %9s  %s' % (v['name'], '{:,}'.format(v['count']), money(v['amount'])))
print('   top employee: %s' % (w['by_employee'][0]['employee_name'] if w['by_employee'] else '-'))
c = D.get_customer_analytics()
print('CUSTOMERS   total %s' % '{:,}'.format(c['total_customers']))
print('   good %s   past due %s   never paid %s'
      % (c['good_standing'], c['bad_standing'], c['non_payers']))
print('   top defaulters: %s' % len(c['top_defaulters']))
