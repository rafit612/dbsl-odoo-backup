D = env(user=2)['commission.dashboard']
calls = [
    ('statistics',          lambda: D.get_dashboard_statistics()),
    ('analytics',           lambda: D.get_commission_analytics(period='month')),
    ('top_performers',      lambda: D.get_top_performers(period='month', limit=10)),
    ('top_customers',       lambda: D.get_top_customers(limit=5)),
    ('top_products',        lambda: D.get_top_products(limit=10)),
    ('employee_targets',    lambda: D.get_employee_targets(limit=10)),
    ('generation_stats',    lambda: D.get_generation_stats()),
    ('records_stats',       lambda: D.get_records_stats()),
    ('withdrawal_stats',    lambda: D.get_withdrawal_stats()),
    ('customer_analytics',  lambda: D.get_customer_analytics()),
    ('investment_analytics',lambda: D.get_investment_analytics()),
]
bad = []
for name, fn in calls:
    try:
        r = fn()
        n = len(r) if hasattr(r, '__len__') else '?'
        print('  OK      %-22s %s keys/items' % (name, n))
    except Exception as exc:
        bad.append(name)
        print('  FAILS   %-22s %s: %s' % (name, type(exc).__name__,
              str(exc).split(chr(10))[0][:100]))
print('')
print('failing endpoints: %s' % (bad or 'none'))
print('Promise.all rejects if ANY of these fail -> every card renders 0')
