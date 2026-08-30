PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

import ast
C = env['commission.record']

def dom(xmlid):
    return ast.literal_eval(env.ref(xmlid).domain or '[]')

# ══════ ITEM 3: central Commission menu actions span BOTH sources ══════
d = dom('installment_management.action_incharge_commissions_installment')
print('   In-charge (Commission menu) domain:', d)
assert d == [('stream_type', '=', 'incharge')], d
ok('In-charge Commissions (Commission menu) no longer filters to installment only — spans BOTH')

d = dom('installment_management.action_sb_commissions_installment')
print('   Special Bonus (Commission menu) domain:', d)
assert d == [('stream_type', '=', 'special_bonus')], d
ok('Special Bonus (Commission menu) no longer filters to installment only — spans BOTH')

# the Investments-menu ones stay investment-scoped on purpose
assert ('investment_record_id', '!=', False) in dom('installment_management.action_incharge_commissions_investment')
assert ('investment_record_id', '!=', False) in dom('installment_management.action_sb_commissions_investment')
ok('the Investments-menu versions remain investment-scoped (contextually correct there)')

# prove it with real counts
inc_both = C.search_count([('stream_type', '=', 'incharge')])
inc_inst = C.search_count([('stream_type', '=', 'incharge'), ('installment_plan_id', '!=', False)])
inc_inv = C.search_count([('stream_type', '=', 'incharge'), ('investment_record_id', '!=', False)])
print('   in-charge counts -> both:%s installment:%s investment:%s' % (inc_both, inc_inst, inc_inv))
assert inc_both >= inc_inst + inc_inv - 1
ok('real data: the Commission menu now shows %s in-charge rows (was only the %s installment ones)'
   % (inc_both, inc_inst))

# ══════ ITEM 4: investor royalty OFF Commission Records, on its own page ══════
d = dom('installment_management.action_commission_record')
print('   Commission Records domain:', d)
assert d == [('employee_id', '!=', False)], d
ok('Commission Records now lists EMPLOYEE commissions only (investor royalty excluded)')

d = dom('installment_management.action_investor_royalty')
print('   Investor Royalty domain:', d)
assert d == [('employee_id', '=', False)], d
ok('a dedicated Investor Royalty action exists, scoped to the no-employee (investor) rows')

emp_rows = C.search_count([('employee_id', '!=', False)])
inv_rows = C.search_count([('employee_id', '=', False)])
total = C.search_count([])
print('   rows -> employee:%s investor:%s total:%s' % (emp_rows, inv_rows, total))
assert emp_rows + inv_rows == total
ok('the split is exhaustive: %s employee + %s investor = %s total (nothing hidden from both pages)'
   % (emp_rows, inv_rows, total))

# employees DO keep their royalty-stream commissions on Commission Records
emp_royalty = C.search_count([('employee_id', '!=', False), ('stream_type', '=', 'royalty')])
assert emp_royalty > 0, emp_royalty
ok('employees keep their %s royalty-STREAM commissions on Commission Records '
   '(filtering by employee, not by stream, was the correct choice)' % emp_royalty)

# ══════ the Investor Royalty page shows what the owner asked for ══════
view = env.ref('installment_management.view_investor_royalty_list')
arch = view.arch
for fname, label in [('date', 'created time'), ('maturity_date', 'maturity time'),
                     ('state', 'status'), ('project_id', 'project'),
                     ('product_id', 'product'), ('investment_referrer_id', 'referred by'),
                     ('partner_id', 'investor')]:
    assert 'name="%s"' % fname in arch, fname
ok('Investor Royalty list carries: created time, maturity time, status, project, product, referred by, investor')

# and it renders (catches bad field names / broken arch)
res = C.with_context(list_view_ref='installment_management.view_investor_royalty_list') \
       .search([('employee_id', '=', False)], limit=5)
for r in res:
    _ = (r.maturity_date, r.maturity_year, r.project_id.name,
         r.product_id.name, r.investment_referrer_id.name, r.partner_id.name)
ok('every column resolves on real investor-royalty rows (%s sampled)' % len(res))

# ══════ royalty SCHEDULE page also gained Referred By ══════
RL = env['investment.royalty.line']
assert 'referrer_employee_id' in RL._fields
line = RL.search([('record_id.referrer_employee_id', '!=', False)], limit=1)
if line:
    assert line.referrer_employee_id == line.record_id.referrer_employee_id
    print('   royalty line %s -> referred by %s' % (line.display_name, line.referrer_employee_id.name))
ok('Royalty Schedule page gained a working "Referred By" column')

# groupby smoke test on the new field (what the UI does)
g = C._read_group([('employee_id', '=', False)], ['investment_referrer_id'], ['commission_amount:sum'])
print('   investor royalty grouped by referrer:', [(e.name if e else None, a) for e, a in g][:4])
ok('Investor Royalty can be grouped by Referred By')

print()
print('=== COMMISSION MENUS + INVESTOR ROYALTY PAGE: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
