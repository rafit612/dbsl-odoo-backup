from odoo import fields
S = env['installment.schedule'].sudo()
today = fields.Date.today()
current_month = today.replace(day=1)

dom = ['|',
           ('state', '=', 'overdue'),
           '&', ('state', '=', 'partial'), ('due_date', '<', today),
       '|',
           ('sms_overdue_sent', '=', False),
           ('sms_overdue_date', '<', current_month)]
hits = S.search(dom)
print('domain matches            : %s' % '{:,}'.format(len(hits)))
by_state = {}
for r in hits:
    by_state[r.state] = by_state.get(r.state, 0) + 1
print('   by state               : %s' % by_state)

# it must NOT reach a paid row or a partial row that is not yet due
bad = hits.filtered(lambda r: r.state == 'paid'
                    or (r.state == 'partial' and r.due_date and r.due_date >= today))
print('rows it should not match  : %s   (must be 0)' % len(bad))

print('')
print('for comparison, the old state-only filter:')
old = S.search([('state', '=', 'overdue'),
                '|', ('sms_overdue_sent', '=', False),
                     ('sms_overdue_date', '<', current_month)])
print('   matched                : %s' % '{:,}'.format(len(old)))
print('   newly reachable        : %s' % '{:,}'.format(len(hits) - len(old)))
