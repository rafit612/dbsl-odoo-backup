# Test the names the CONTROLLER calls, not the names the routes are spelled
# with. Probing the route spelling is what led me astray before.
import time
D = env(user=2)['commission.dashboard']
calls = [
    ('get_dashboard_statistics',        lambda: D.get_dashboard_statistics()),
    ('get_commission_analytics',        lambda: D.get_commission_analytics(period='month')),
    ('get_top_performers',              lambda: D.get_top_performers(period='month', limit=10)),
    ('get_top_customers',               lambda: D.get_top_customers(limit=5)),
    ('get_top_products',                lambda: D.get_top_products(limit=10)),
    ('get_employee_targets',            lambda: D.get_employee_targets(limit=10)),
    ('get_commission_generation_stats', lambda: D.get_commission_generation_stats()),
    ('get_commission_records_stats',    lambda: D.get_commission_records_stats()),
    ('get_commission_withdrawal_stats', lambda: D.get_commission_withdrawal_stats()),
    ('get_customer_analytics_data',     lambda: D.get_customer_analytics_data()),
    ('get_investment_analytics',        lambda: D.get_investment_analytics()),
    ('get_accounting_stats',            lambda: D.get_accounting_stats()),
]
rows = []
for name, fn in calls:
    env.invalidate_all()
    t = time.time()
    try:
        r = fn()
        rows.append((time.time()-t, name, 'ok  %s keys' % (len(r) if hasattr(r,'__len__') else '?')))
    except Exception as exc:
        rows.append((time.time()-t, name, 'FAILED %s: %s' % (type(exc).__name__, str(exc)[:60])))
for secs, name, st in sorted(rows, reverse=True):
    print('  %6.2fs  %-34s %s' % (secs, name, st))
print('')
print('failures: %s' % [n for _s,n,st in rows if st.startswith('FAILED')] or 'none')
r = D.get_commission_records_stats()
print('records_stats: %s records, %s' % ('{:,}'.format(r['total_count']),
      '{:,.0f}'.format(r['total_amount'])))
for k,v in sorted(r['by_state'].items(), key=lambda x:-x[1]['count']):
    print('   %-12s %9s  %s' % (v['name'], '{:,}'.format(v['count']), '{:,.0f}'.format(v['amount'])))
print('   top employee: %s' % (r['by_employee'][0]['employee_name'] if r['by_employee'] else '-'))
