# ══════════════════════════════════════════════════════════════════════════
#  Dashboard speed — employee_information_a2z 19.0.1.9.0
#
#  The override groups the commission/withdrawal panels in the database
#  instead of loading every row into the worker. Correctness is checked
#  against an INDEPENDENT recomputation done here the slow way (walk every
#  record in Python), so the suite does not depend on which
#  installment_management line the server runs — 19.0.2.1.92 on production,
#  19.0.2.3.x on test. Read-only; everything is rolled back.
# ══════════════════════════════════════════════════════════════════════════
import time

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1) or env.ref('base.user_admin')
env = env(user=_admin)
D = env['commission.dashboard']
NEW_BASE = hasattr(type(D), '_commission_grouped')   # 19.0.2.3.x
print('   installment_management line: %s | %d commission records, %d withdrawals'
      % ('19.0.2.3.x (already grouped)' if NEW_BASE else '19.0.2.1.92 (row-by-row)',
         env['commission.record'].search_count([]), env['commission.withdrawal'].search_count([])))


def reference(model, amount_field, state_keys):
    """The old way, done here: read every row as the current user and add up."""
    by_state, by_employee = {}, {}
    total_count, total_amount = 0, 0.0
    for record in env[model].search([]):
        state, amount = record.state, getattr(record, amount_field) or 0.0
        total_count += 1
        total_amount += amount
        bucket = by_state.setdefault(state, {'count': 0, 'amount': 0.0})
        bucket['count'] += 1
        bucket['amount'] += amount
        employee = record.employee_id
        if not employee:
            continue
        row = by_employee.setdefault(employee.id, dict(
            {'%s_count' % k: 0 for k in state_keys},
            **{'%s_amount' % k: 0.0 for k in state_keys},
            employee_name=employee.name, total_count=0, total_amount=0.0))
        row['total_count'] += 1
        row['total_amount'] += amount
        if state in state_keys:
            row['%s_count' % state] += 1
            row['%s_amount' % state] += amount
    return total_count, total_amount, by_state, by_employee


for label, method, model, amount_field, state_keys in (
        ('commission records', 'get_commission_records_stats', 'commission.record',
         'commission_amount', ('pending', 'approved', 'paid')),
        ('withdrawals', 'get_commission_withdrawal_stats', 'commission.withdrawal',
         'withdrawal_amount', ('submitted', 'approved', 'paid', 'rejected'))):
    env.invalidate_all()
    start = time.time()
    ref_count, ref_amount, ref_state, ref_emp = reference(model, amount_field, state_keys)
    ref_time = time.time() - start

    env.invalidate_all()
    start = time.time()
    new = getattr(D, method)()
    new_time = time.time() - start

    assert new['total_count'] == ref_count, (new['total_count'], ref_count)
    assert round(new['total_amount'], 2) == round(ref_amount, 2), (new['total_amount'], ref_amount)
    for state, data in ref_state.items():
        assert state in new['by_state'], 'state %s missing from the panel' % state
        assert new['by_state'][state]['count'] == data['count'], (state, data)
        assert round(new['by_state'][state]['amount'], 2) == round(data['amount'], 2), (state, data)
    new_emp = {r['employee_id']: r for r in new['by_employee']}
    assert set(new_emp) == set(ref_emp), 'employees differ: %s' % (set(new_emp) ^ set(ref_emp))
    for emp_id, row in ref_emp.items():
        for key, value in row.items():
            other = new_emp[emp_id][key]
            if isinstance(value, float):
                assert round(value, 2) == round(other, 2), (emp_id, key, value, other)
            else:
                assert value == other, (emp_id, key, value, other)
    amounts = [round(r['total_amount'], 2) for r in new['by_employee']]
    assert amounts == sorted(amounts, reverse=True), 'not ranked by amount'
    ties = len(amounts) - len(set(amounts))
    names = [r['employee_name'] for r in new['by_employee']]
    for i in range(1, len(amounts)):
        if amounts[i] == amounts[i - 1]:
            assert names[i] >= names[i - 1], 'tie not ordered by name at %d' % i
    print('      %-19s row-by-row %6.2fs  ->  grouped %6.3fs  (%.0fx)  %d rows, %d employees, total %.2f'
          % (label, ref_time, new_time, (ref_time / new_time) if new_time else 0, ref_count, len(ref_emp), ref_amount))
    ok('%s: totals, every state, every employee row and the ranking match a full row-by-row recount '
       '(%d ties ordered by name) — %.3fs instead of %.2fs' % (label, ties, new_time, ref_time))

# Whatever the dashboard calls next must still answer.
env.invalidate_all()
start = time.time(); stats = D.get_dashboard_statistics(); t1 = time.time() - start
start = time.time(); tops = D.get_top_customers(5); t2 = time.time() - start
assert isinstance(stats, dict) and stats
ok('the rest of the dashboard still answers: get_dashboard_statistics %.2fs, get_top_customers %.2fs' % (t1, t2))

if not NEW_BASE:
    # Only on production's line is there a slow original left to compare with.
    for klass in type(D).mro():
        if getattr(klass, '__module__', '').endswith('installment_management.models.commission_dashboard'):
            env.invalidate_all()
            start = time.time(); old = klass.get_commission_records_stats(D); old_time = time.time() - start
            env.invalidate_all()
            start = time.time(); new = D.get_commission_records_stats(); new_time = time.time() - start
            assert old['total_count'] == new['total_count']
            assert round(old['total_amount'], 2) == round(new['total_amount'], 2)
            ok('against installment_management 19.0.2.1.92 itself: same totals, %.2fs -> %.3fs (%.0fx faster)'
               % (old_time, new_time, old_time / new_time if new_time else 0))
            break

print()
print('=== DASHBOARD SPEED: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
