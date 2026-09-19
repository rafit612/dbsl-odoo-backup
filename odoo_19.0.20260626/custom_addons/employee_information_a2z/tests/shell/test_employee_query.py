# ══════════════════════════════════════════════════════════════════════════
#  Employee Query page backend (a2z.employee.query) — v19.0.1.4.0
#
#  Every figure the page shows is recomputed here a DIFFERENT way (plain
#  searches / the employee form's own fields) and compared, on the busiest
#  agents in the database. Read-only; rolled back anyway.
#
#    odoo-bin shell -c <conf> -d <db> --no-http < test_employee_query.py
# ══════════════════════════════════════════════════════════════════════════
from odoo import fields
from odoo.exceptions import AccessError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1) or env.ref('base.user_admin')
env = env(user=_admin)
Q = env['a2z.employee.query']
Emp = env['hr.employee'].sudo().with_context(active_test=False)
today = fields.Date.context_today(Q)

def close(a, b, label):
    assert abs((a or 0.0) - (b or 0.0)) < 0.02, (label, a, b)

# the busiest agents: most plans, most investments, most commissions
cr = env.cr
cr.execute("""SELECT e.id FROM hr_employee e WHERE e.legacy_agent_code IS NOT NULL
              ORDER BY (SELECT count(*) FROM installment_plan p WHERE p.employee_id=e.id) DESC LIMIT 1""")
by_plans = cr.fetchone()[0]
cr.execute("""SELECT e.id FROM hr_employee e WHERE e.legacy_agent_code IS NOT NULL
              ORDER BY (SELECT count(*) FROM investment_record r WHERE r.referrer_employee_id=e.id) DESC LIMIT 1""")
by_inv = cr.fetchone()[0]
cr.execute("""SELECT e.id FROM hr_employee e WHERE e.legacy_agent_code IS NOT NULL
              ORDER BY (SELECT count(*) FROM hr_employee k WHERE k.parent_id=e.id) DESC LIMIT 1""")
by_team = cr.fetchone()[0]
cr.execute("""SELECT c.employee_id FROM commission_record c JOIN hr_employee e ON e.id = c.employee_id
              WHERE e.legacy_agent_code IS NOT NULL
                AND e.legacy_agent_code NOT IN ('AG-000001', 'AG-000002') AND NOT EXISTS (
                    SELECT 1 FROM installment_plan p WHERE p.employee_id = c.employee_id)
                AND NOT EXISTS (SELECT 1 FROM investment_record r WHERE r.referrer_employee_id = c.employee_id)
              GROUP BY c.employee_id ORDER BY count(DISTINCT coalesce(c.installment_plan_id, 0) + coalesce(c.investment_record_id, 0)) DESC LIMIT 1""")
row = cr.fetchone()
no_direct = row[0] if row else by_team
subjects = Emp.browse(sorted({by_plans, by_inv, by_team, no_direct}))
print('   subjects:', ', '.join('%s %s' % (e.legacy_agent_code, e.name) for e in subjects))

# ══════ 1. search ══════
e0 = subjects[0]
rows = Q.search_employees(e0.legacy_agent_code)
assert rows and rows[0]['id'] == e0.id, rows[:2]
ok('exact agent ID "%s" returns that agent first' % e0.legacy_agent_code)

digits = (e0.legacy_agent_code.split('-')[-1].lstrip('0') or '0').zfill(2)
hits = Q.search_employees(digits)
assert hits and hits[0]['id'] == e0.id, (digits, [h['agent_code'] for h in hits[:4]])
ok('the bare number "%s" puts %s FIRST, although it also matches other codes and mobiles'
   % (digits, e0.legacy_agent_code))

mob = Emp.search([('mobile_phone', '!=', False), ('active', '=', True)], limit=1)
assert any(r['id'] == mob.id for r in Q.search_employees(mob.mobile_phone, limit=25)), mob.mobile_phone
ok('mobile number %s finds %s' % (mob.mobile_phone, mob.name))

mail = Emp.search([('work_email', '!=', False), ('active', '=', True)], limit=1)
if mail:
    assert any(r['id'] == mail.id for r in Q.search_employees(mail.work_email, limit=25)), mail.work_email
    ok('email %s finds %s' % (mail.work_email, mail.name))
else:
    print('      (no employee with a work email in this DB — email search not exercised)')

word = e0.name.split()[-1]
assert any(r['id'] == e0.id for r in Q.search_employees(word, limit=25)), word
assert Q.search_employees('a') == []
ok('name word "%s" finds them; a 1-character query returns nothing' % word)

# ══════ 2. every figure, cross-checked ══════
Commission = env['commission.record'].sudo()
Withdrawal = env['commission.withdrawal'].sudo()
Adjustment = env['commission.balance.adjustment'].sudo()
Plan = env['installment.plan'].sudo().with_context(active_test=False)
Investment = env['investment.record'].sudo().with_context(active_test=False)
Schedule = env['installment.schedule'].sudo()

for emp in subjects:
    s = Q.get_employee_summary(emp.id)
    assert s['found'] and s['profile']['agent_code'] == emp.legacy_agent_code
    b = s['balance']
    close(b['available'], emp.commission_balance, 'available')
    close(b['earned'], emp.total_commission_earned, 'earned')
    close(b['withdrawn'], emp.total_commission_withdrawn, 'withdrawn')
    close(b['pending'], emp.total_commission_pending, 'pending')
    close(b['overdrawn'], max(emp.total_commission_withdrawn - emp.total_commission_earned, 0), 'overdrawn')
    debit = Adjustment.search([('employee_id', '=', emp.id), ('state', '=', 'confirmed'), ('adjustment_type', '=', 'debit')])
    close(b['loan_open'], sum(debit.mapped('open_amount')), 'loan')

    paid_w = Withdrawal.search([('employee_id', '=', emp.id), ('state', '=', 'paid')])
    assert s['withdrawals']['paid_count'] == len(paid_w)
    close(s['withdrawals']['paid_amount'], sum(paid_w.mapped('withdrawal_amount')), 'wd paid')
    close(s['withdrawals']['paid_amount'], emp.total_commission_withdrawn, 'wd vs field')

    for key, states in (('approved', ['approved']), ('pending', ['pending', 'partial']), ('paid', ['paid'])):
        recs = Commission.search([('employee_id', '=', emp.id), ('state', 'in', states)])
        assert s['commissions'][key]['count'] == len(recs), (key, s['commissions'][key]['count'], len(recs))
        close(s['commissions'][key]['amount'], sum(recs.mapped('commission_amount')), key)

    # Referral scope rebuilt through the ORM, independently of the SQL
    CommissionAll = Commission.with_context(active_test=False)
    ref_inv = (Investment.search([('referrer_employee_id', '=', emp.id)])
               | env['investment.commission.structure'].sudo().search(
                   [('employee_id', '=', emp.id), ('source_employee_id', '=', False)]).mapped('record_id')
               | CommissionAll.search([('employee_id', '=', emp.id), ('investment_record_id', '!=', False),
                                       ('stream_type', 'not in', ['incharge', 'extra_commission'])]).mapped('investment_record_id'))
    ref_plan = (Plan.search([('employee_id', '=', emp.id)])
                | env['installment.plan.commission.structure'].sudo().search(
                    [('employee_id', '=', emp.id), ('source_employee_id', '=', False)]).mapped('plan_id')
                | CommissionAll.search([('employee_id', '=', emp.id), ('installment_plan_id', '!=', False),
                                        ('stream_type', 'not in', ['incharge', 'extra_commission'])]).mapped('installment_plan_id'))
    assert s['counts']['investments'] == len(ref_inv), (s['counts']['investments'], len(ref_inv))
    assert s['counts']['plans'] == len(ref_plan), (s['counts']['plans'], len(ref_plan))
    invs = ref_inv.with_context(active_test=False).filtered(lambda r: r.state in ('confirmed', 'active', 'matured'))
    plans = ref_plan.with_context(active_test=False).filtered(lambda r: r.state in ('confirmed', 'in_progress', 'completed'))
    assert s['sales']['plan_count'] == len(plans) and s['sales']['investment_count'] == len(invs)
    assert s['sales']['plan_direct_count'] == len(plans.filtered(lambda r: r.employee_id == emp))
    assert s['sales']['investment_direct_count'] == len(invs.filtered(lambda r: r.referrer_employee_id == emp))
    close(s['sales']['investment_amount'], sum(invs.mapped('amount')), 'inv amount')
    close(s['sales']['plan_amount'], sum(plans.mapped('total_amount')), 'plan amount')
    assert s['sales']['customer_count'] == len(plans.partner_id | invs.partner_id)
    assert s['sales']['project_count'] == len(plans.project_id | invs.project_id)
    assert s['sales']['product_count'] == len(plans.product_line_ids.product_id | invs.product_id)

    scheds = Schedule.search([('plan_id', 'in', plans.ids)])
    open_s = scheds.filtered(lambda r: r.state != 'paid' and (r.amount - r.paid_amount) > 0)
    close(s['installment']['paid_amount'], sum(scheds.mapped('paid_amount')), 'inst paid')
    close(s['installment']['due_amount'], sum((r.amount - r.paid_amount) for r in open_s if r.due_date and r.due_date < today), 'inst due')
    close(s['installment']['upcoming_amount'], sum((r.amount - r.paid_amount) for r in open_s if not r.due_date or r.due_date >= today), 'inst upcoming')

    act = Q.action_open_referred(emp.id, 'plan')
    assert act['res_model'] == 'installment.plan' and set(act['domain'][0][2]) == set(ref_plan.ids)
    act = Q.action_open_referred(emp.id, 'investment')
    assert set(act['domain'][0][2]) == set(ref_inv.ids)
    act = Q.action_open_referred(emp.id, 'customer')
    assert set(act['domain'][0][2]) == set((plans.partner_id | invs.partner_id).ids)

    chain, cur, seen = [], emp.parent_id, {emp.id}
    while cur and cur.id not in seen:
        chain.append(cur.id); seen.add(cur.id); cur = cur.parent_id
    assert [u['id'] for u in s['hierarchy']['upline']] == list(reversed(chain))
    kids = emp.child_ids.filtered('active')
    assert s['hierarchy']['direct_count'] == len(kids)
    assert {d['id'] for d in s['hierarchy']['downline']} <= set(kids.ids)

    assert s['counts']['commissions'] == Commission.search_count([('employee_id', '=', emp.id)])
    assert len(s['charts']['labels']) == 12 and len(s['charts']['commission_earned']) == 12
    print('      %s: balance %.2f, earned %.2f, withdrawn %.2f, loan %.2f | comm A/P/Pd %d/%d/%d | under reference: plans %d (direct %d) inv %d (direct %d) cust %d | inst paid %.0f due %.0f up %.0f | upline %d, direct %d, team %d'
          % (emp.legacy_agent_code, b['available'], b['earned'], b['withdrawn'], b['loan_open'],
             s['commissions']['approved']['count'], s['commissions']['pending']['count'], s['commissions']['paid']['count'],
             s['sales']['plan_count'], s['sales']['plan_direct_count'], s['sales']['investment_count'], s['sales']['investment_direct_count'], s['sales']['customer_count'],
             s['installment']['paid_amount'], s['installment']['due_amount'], s['installment']['upcoming_amount'],
             len(s['hierarchy']['upline']), s['hierarchy']['direct_count'], s['hierarchy']['team_size']))
ok('for %d agents (incl. one with NO direct sales) every figure matches an independent ORM '
   'recomputation: balance = the employee form, withdrawals, loans, commissions by state, sales and '
   'customers UNDER REFERENCE with the direct share, projects, products, installment paid/due/upcoming, '
   'the three list buttons, upline, downline' % len(subjects))
nd = Q.get_employee_summary(no_direct)
assert nd['sales']['direct_count'] == 0
ok('%s sells nothing directly yet shows %d investment + %d installment plans and %d customers under '
   'their reference — the case that showed 0 before' % (nd['profile']['agent_code'], nd['sales']['investment_count'],
                                                        nd['sales']['plan_count'], nd['sales']['customer_count']))

# chart totals agree with the tiles over the same window
emp = Emp.browse(by_plans)
s = Q.get_employee_summary(emp.id)
from dateutil.relativedelta import relativedelta
start = today.replace(day=1) - relativedelta(months=11)
recs = Commission.search([('employee_id', '=', emp.id), ('state', 'in', ['approved', 'paid']), ('date', '>=', start)])
close(sum(s['charts']['commission_earned']), sum(recs.mapped('commission_amount')), 'chart earned')
mix_total = sum(m['amount'] for m in s['charts']['commission_mix'])
close(mix_total, s['commissions']['approved']['amount'] + s['commissions']['pending']['amount'] + s['commissions']['paid']['amount'], 'mix')
ok('the 12-month commission chart and the commission-mix doughnut add up to the same records as the tiles')

# ══════ 3. access ══════
Users = env['res.users'].with_context(no_reset_password=True)
base = env.ref('base.group_user')
nobody = Users.create({'name': 'EQ nobody', 'login': 'eq_nobody_test', 'group_ids': [(6, 0, [base.id])]})
viewer = Users.create({'name': 'EQ viewer', 'login': 'eq_viewer_test', 'group_ids': [(6, 0, [base.id,
    env.ref('installment_management.group_feature_employee_commission_view').id])]})
assert Q.with_user(nobody).can_query() is False
for call in (lambda: Q.with_user(nobody).search_employees(e0.legacy_agent_code),
             lambda: Q.with_user(nobody).get_employee_summary(e0.id)):
    try:
        call(); raise AssertionError('no-rights user got data')
    except AccessError:
        pass
assert Q.with_user(viewer).can_query() is True
vs = Q.with_user(viewer).get_employee_summary(e0.id)
close(vs['balance']['available'], e0.commission_balance, 'viewer balance')
assert vs['can_withdraw'] is env['commission.withdrawal'].with_user(viewer).has_access('create')
ok('a user without "Employee Commission Tab: View" is refused on both calls; a viewer gets the '
   'same figures, and Withdraw is offered only if they may actually create one (%s)' % vs['can_withdraw'])

assert Q.get_employee_summary(999999999) == {'found': False}
ok('an id that does not exist returns found=False instead of crashing')

# ══════ 4. the page is wired in ══════
action = env.ref('employee_information_a2z.action_employee_query')
assert action.tag == 'a2z_employee_query_action'
menus = env['ir.ui.menu'].sudo().search([('action', '=', 'ir.actions.client,%d' % action.id)])
assert len(menus) == 2, menus.mapped('complete_name')
ok('client action and both menus exist (%s)' % ', '.join(menus.mapped('complete_name')))

print()
print('=== EMPLOYEE QUERY: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
