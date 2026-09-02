import time
D = env(user=2)['commission.dashboard']
calls = [
    ('statistics',           lambda: D.get_dashboard_statistics()),
    ('analytics',            lambda: D.get_commission_analytics(period='month')),
    ('top_performers',       lambda: D.get_top_performers(period='month', limit=10)),
    ('top_customers',        lambda: D.get_top_customers(limit=5)),
    ('top_products',         lambda: D.get_top_products(limit=10)),
    ('employee_targets',     lambda: D.get_employee_targets(limit=10)),
    ('generation_stats',     lambda: D.get_generation_stats()),
    ('records_stats',        lambda: D.get_records_stats()),
    ('withdrawal_stats',     lambda: D.get_withdrawal_stats()),
    ('customer_analytics',   lambda: D.get_customer_analytics()),
    ('investment_analytics', lambda: D.get_investment_analytics()),
    ('accounting_stats',     lambda: D.get_accounting_stats()),
]
rows = []
for name, fn in calls:
    env.invalidate_all()
    t = time.time()
    try:
        fn()
        rows.append((time.time() - t, name, 'ok'))
    except Exception as exc:
        rows.append((time.time() - t, name, 'FAILED: %s' % str(exc)[:40]))
rows.sort(reverse=True)
total = sum(r[0] for r in rows)
print('%-24s %9s   %s' % ('endpoint', 'seconds', 'share'))
for secs, name, status in rows:
    print('%-24s %9.2f   %5.1f%%  %s' % (name, secs, 100*secs/total, status))
print('')
print('TOTAL (they run in parallel, so wall time is nearer the slowest): %.2fs' % total)
print('slowest single endpoint: %.2fs' % rows[0][0])
