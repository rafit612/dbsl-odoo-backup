# Profile-first, per the Odoo performance guide: find the slow QUERIES rather
# than reading code and guessing which line costs the time.
import time, collections
D = env(user=2)['commission.dashboard']
company = env.company

queries = []
orig = env.cr.execute
def spy(query, params=None, log_exceptions=None):
    t = time.time()
    res = orig(query, params) if params is not None else orig(query)
    queries.append((time.time() - t, ' '.join(str(query).split())[:150]))
    return res
env.cr.execute = spy
env.invalidate_all()
t0 = time.time()
D._compute_advanced_kpis(company)
adv = time.time() - t0
n_adv = len(queries)

t0 = time.time()
D._compute_project_investment_kpis(company, [])
proj = time.time() - t0
env.cr.execute = orig

print('_compute_advanced_kpis           %6.2fs  %s queries' % (adv, n_adv))
print('_compute_project_investment_kpis %6.2fs  %s queries' % (proj, len(queries) - n_adv))
print('')
print('SLOWEST QUERIES')
for secs, q in sorted(queries, reverse=True)[:8]:
    print('  %6.2fs  %s' % (secs, q))
print('')
print('MOST REPEATED (N+1 candidates)')
counts = collections.Counter(q for _s, q in queries)
totals = collections.defaultdict(float)
for s_, q in queries:
    totals[q] += s_
for q, n in counts.most_common(6):
    if n > 1:
        print('  x%-5s %6.2fs total  %s' % (n, totals[q], q[:110]))
print('')
print('total queries: %s   total sql time: %.2fs' % (len(queries), sum(s for s, _ in queries)))
