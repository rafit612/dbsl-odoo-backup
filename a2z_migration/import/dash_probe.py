D = env['commission.dashboard'].sudo()
try:
    stats = D.get_dashboard_statistics()
    print('get_dashboard_statistics returned %s keys' % len(stats))
    for k in ('total_plans','total_sales','total_schedules','total_amount_paid',
              'total_amount_due','total_overdue_amount','total_commission',
              'total_withdrawn','total_invoices','total_receipts'):
        print('   %-24s %s' % (k, stats.get(k, '<<< MISSING')))
except Exception as exc:
    import traceback; traceback.print_exc()
    print('STATISTICS FAILED: %s' % exc)
