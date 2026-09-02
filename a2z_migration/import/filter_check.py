W = env['commission.withdrawal'].sudo()
print('withdrawals total: %s' % '{:,}'.format(W.search_count([])))
try:
    hits = W.search([('employee_drawn_state', '=', 'overdrawn')])
    print('filter matched    : %s' % '{:,}'.format(len(hits)))
    emps = {w.employee_id.legacy_agent_code for w in hits if w.employee_id}
    print('distinct employees: %s' % len(emps))
    bad = hits.filtered(lambda w: w.employee_id.commission_drawn_state != 'overdrawn')
    print('wrongly matched   : %s   (must be 0)' % len(bad))
except Exception as exc:
    print('FILTER FAILED: %s' % str(exc).split('\n')[0][:160])
