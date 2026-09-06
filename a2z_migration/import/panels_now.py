D = env(user=2)['commission.dashboard']
def m(v): return '{:,.0f}'.format(v or 0)

print('=== TOP EMPLOYEES (correct keys this time) ===')
for period in ('month','quarter','year'):
    r = D.get_top_performers(period=period, limit=5)
    print('  period=%-8s %s employees' % (period, len(r)))
    for e in r[:3]:
        print('     %-30s sales %14s  qty %s  plans %s'
              % (str(e['employee_name'])[:30], m(e['total_sales_amount']),
                 e['products_qty'], e['sales_count']))

print('')
print('=== CUSTOMER ANALYTICS (what the panel will render) ===')
c = D.get_customer_analytics_data()
for k in ('total_customers','good_standing','bad_standing','defaulters','non_payers'):
    if k in c: print('  %-18s %s' % (k, c[k]))
print('  classification_data: %s' % c.get('classification_data'))
print('  top_defaulters: %s' % len(c.get('top_defaulters') or []))

print('')
print('=== TOP PROJECTS (units) ===')
s = D.get_dashboard_statistics()
print('  units_total %s  units_sold %s  sell-through %s'
      % (s.get('units_total'), s.get('units_sold'), s.get('sell_through_rate')))
for p in (s.get('top_projects') or [])[:5]:
    print('     %-32s %s / %s units' % (str(p.get('name'))[:32],
          p.get('units_sold'), p.get('total_units')))
