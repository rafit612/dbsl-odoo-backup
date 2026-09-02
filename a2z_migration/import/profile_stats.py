import time
D = env(user=2)['commission.dashboard']
company = env.company
env.invalidate_all()
t = time.time(); D._compute_advanced_kpis(company); a = time.time() - t
env.invalidate_all()
t = time.time(); D._compute_project_investment_kpis(company, []); b = time.time() - t
env.invalidate_all()
t = time.time(); D.get_dashboard_statistics(); whole = time.time() - t
print('_compute_advanced_kpis          %6.2fs' % a)
print('_compute_project_investment_kpis %6.2fs' % b)
print('whole get_dashboard_statistics  %6.2fs' % whole)
print('unaccounted for                 %6.2fs' % (whole - a - b))
