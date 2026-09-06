D = env(user=2)['commission.dashboard']
for period in ('month', 'quarter', 'year'):
    r = D.get_top_performers(period=period, limit=5)
    print('period=%-8s -> %s employees' % (period, len(r)))
    for e in r[:3]:
        print('     %-32s %s' % (str(e.get('employee_name'))[:32],
              '{:,.0f}'.format(e.get('total_sales') or e.get('sales_amount') or 0)))
