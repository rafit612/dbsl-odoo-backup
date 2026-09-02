U = env['res.users'].sudo()
users = U.search([('share','=',False)], order='id')
print('internal users: %s' % [(u.id, u.login) for u in users][:6])
for u in users[:4]:
    e = env(user=u.id)
    try:
        st = e['commission.dashboard'].get_dashboard_statistics()
        print('')
        print('as %s (uid %s)' % (u.login, u.id))
        for k in ('total_plans','total_schedules','total_amount_paid','total_commission'):
            print('   %-22s %s' % (k, st.get(k)))
        # what can this user actually see?
        print('   plans readable       : %s' % e['installment.plan'].search_count([]))
        print('   schedules readable   : %s' % e['installment.schedule'].search_count([]))
        print('   commissions readable : %s' % e['commission.record'].search_count([]))
    except Exception as exc:
        print('')
        print('as %s (uid %s) -> RAISED: %s' % (u.login, u.id, str(exc).split(chr(10))[0][:110]))
