# The values MUST be identical to what the slow code returned. Speed that
# changes the numbers is not an optimisation, it is a new bug.
D = env(user=2)['commission.dashboard']
st = D.get_dashboard_statistics()
expect = {
    'total_plans': 2812,
    'total_schedules': 392246,
    'total_amount_paid': 977422628.88,
    'total_overdue_amount': 2587452899.58,
    'total_commission': 400750882.03,
    'total_withdrawn': 333220237.02,
}
bad = 0
for k, want in expect.items():
    got = st.get(k)
    ok = abs((got or 0) - want) < 1
    if not ok: bad += 1
    print('   %-24s %18s  want %18s  %s'
          % (k, '{:,.2f}'.format(got or 0), '{:,.2f}'.format(want), 'ok' if ok else '<<< CHANGED'))
print('')
tc = D.get_top_customers(limit=5)
print('top_customers: %s rows, biggest %s (%s)'
      % (len(tc), '{:,.0f}'.format(tc[0]['total_purchase']) if tc else '-',
         tc[0]['customer_name'] if tc else '-'))
an = D.get_commission_analytics(period='month')
print('analytics: %s periods, total across them %s'
      % (len(an), '{:,.0f}'.format(sum(a['total_commission'] for a in an))))
print('')
print('CHANGED VALUES: %s' % bad)
