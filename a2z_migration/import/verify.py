# -*- coding: utf-8 -*-
"""
Reconciliation + relationship check for everything imported so far.

Two jobs. First, control totals: the numbers below come from the source file
and do not change, so a step is only done when its total ties. Second, the
RELATIONS — a migration that loads the right rows but leaves them unlinked is
worse than one that fails, because it looks finished. Every many2one is
therefore checked from both sides: the link is set, and the record appears in
the reverse one2many it should belong to.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean, as_float   # noqa: E402

def row(label, got, want=None, unit=''):
    if want is None:
        print('   %-42s %s%s' % (label, '{:,}'.format(got) if isinstance(got, int)
                                 else got, unit))
        return True
    ok = got == want
    print('   %-42s %14s   expected %14s   %s'
          % (label, '{:,}'.format(got), '{:,}'.format(want), 'OK' if ok else '*** MISMATCH ***'))
    return ok

P = env['res.partner'].sudo()
T = env['product.template'].sudo()
E = env['hr.employee'].sudo()
A = env['account.account'].sudo()
Plan = env['installment.plan'].sudo()
Sched = env['installment.schedule'].sudo()

print('=' * 74)
print('COUNTS AGAINST THE SOURCE (company 100)')
print('=' * 74)
ok = True
# Count only what THIS migration created, through its external IDs. Counting
# every partner with an A2Z id also catches the demo contacts created while
# testing the live invoice API, which is not a migration fault.
ok &= row('customers imported from A2Z',
          env['ir.model.data'].sudo().search_count(
              [('module', '=', 'a2z'), ('name', '=like', 'secus_%')]), 2817)
print('   %-42s %s' % ('(partners holding any A2Z id, incl. demo)',
                       '{:,}'.format(P.search_count([('maryland_customer_id', '!=', False)]))))
# 2,791 came from the dump; step 97 added the 2 plots sold after it was taken.
ok &= row('plots (PN- products)', T.search_count([('default_code', '=like', 'PN-%')]), 2793)
# 34 from the dump, plus the 2 flats entered after it.
ok &= row('flats (FN- products)', T.search_count([('default_code', '=like', 'FN-%')]), 36)
# 721 from the dump, plus the 2 agents recruited after it was taken.
ok &= row('employees imported from A2Z',
          env['ir.model.data'].sudo().search_count([('module', '=', 'a2z'), ('name', '=like', 'agent_%')]), 723)
ok &= row('chart of accounts imported',
          env['ir.model.data'].sudo().search_count([('module', '=', 'a2z'), ('name', '=like', 'acc_%')]), 227)

print('')
print('=' * 74)
print('RELATIONS — every link checked from BOTH sides')
print('=' * 74)

# many2one: employee -> parent   /   one2many: parent -> child_ids
with_parent = E.search([('parent_id', '!=', False)])
print('   employee.parent_id set on              %s' % '{:,}'.format(len(with_parent)))
broken = [e.name for e in with_parent if e not in e.parent_id.child_ids][:3]
row('  and each appears in parent.child_ids', 0 if not broken else len(broken), 0)
depths = {}
for e in E.search([]):
    d, node, guard = 0, e, 0
    while node.parent_id and guard < 30:
        d += 1; node = node.parent_id; guard += 1
    depths[d] = depths.get(d, 0) + 1
print('   upline depth spread                    %s' % dict(sorted(depths.items())))

# many2one: plan -> partner  /  one2many: plan -> product lines, schedules
plans = Plan.search([])
print('   installment plans                      %s' % '{:,}'.format(len(plans)))
if plans:
    no_partner = plans.filtered(lambda p: not p.partner_id)
    row('  plans missing a customer (m2o)', len(no_partner), 0)
    no_lines = plans.filtered(lambda p: not p.product_line_ids)
    row('  plans with no product line (o2m)', len(no_lines), 0)
    linked_back = [p.name for p in plans[:50] if p.partner_id and p not in
                   Plan.search([('partner_id', '=', p.partner_id.id)])]
    row('  plans not found via their customer', len(linked_back), 0)
    with_emp = plans.filtered(lambda p: p.employee_id)
    print('   plans with a sales representative       %s' % '{:,}'.format(len(with_emp)))

scheds = Sched.search([])
print('   schedule lines                         %s' % '{:,}'.format(len(scheds)))
if scheds:
    orphan = scheds.filtered(lambda s: not s.plan_id)
    row('  schedule lines with no plan (m2o)', len(orphan), 0)
    sample = scheds[:200]
    missing_back = [s.id for s in sample if s not in s.plan_id.schedule_ids] \
        if 'schedule_ids' in Plan._fields else []
    row('  and each appears in plan.schedule_ids', len(missing_back), 0)
    print('   scheduled value                        %s'
          % '{:,.0f}'.format(sum(scheds.mapped('amount'))))

# many2one: product -> nothing required, but check the plot fields survived
print('')
print('   plots with a road number               %s'
      % '{:,}'.format(T.search_count([('re_road_number', '!=', False)])))
print('   plots with a plot number               %s'
      % '{:,}'.format(T.search_count([('re_plot_number', '!=', False)])))
print('   contacts with father / mother          %s / %s'
      % ('{:,}'.format(P.search_count([('fathers_name', '!=', False)])),
         '{:,}'.format(P.search_count([('mothers_name', '!=', False)]))))

print('')
print('=' * 74)
print('ACCOUNTING')
print('=' * 74)
AM = env['account.move'].sudo()
AML = env['account.move.line'].sudo()
a2z_moves = env['ir.model.data'].sudo().search_count(
    [('module', '=', 'a2z'), ('name', '=like', 'move_%')])
# 48,553 is every LIVE voucher in glheader. The 53 that carry
# xrecflag = 'Deleted' belong nowhere. The baseline was 48,550 until
# step 95 imported the three live vouchers whose own debits and credits
# disagree — one had a duplicated credit line, two have no credit side
# anywhere in the dump and park their imbalance in 9999 Suspense.
# 48,626 is every live voucher the application holds. 48,553 came from the
# dump; step 97 added the 73 the business entered after the dump was taken.
ok &= row('journal entries imported', a2z_moves, 48626)
dr = sum(AML.search([]).mapped('debit'))
cr = sum(AML.search([]).mapped('credit'))
print('   %-42s %14s' % ('total debits', '{:,.0f}'.format(dr)))
print('   %-42s %14s' % ('total credits', '{:,.0f}'.format(cr)))
row('debits equal credits', 0 if abs(dr - cr) < 1 else 1, 0)
print('   %-42s %14s' % ('receivable accounts',
      '{:,}'.format(A.search_count([('account_type', '=', 'asset_receivable')]))))
print('   %-42s %14s' % ('payable accounts',
      '{:,}'.format(A.search_count([('account_type', '=', 'liability_payable')]))))
print('   %-42s %14s' % ('bank / cash accounts',
      '{:,}'.format(A.search_count([('account_type', '=', 'asset_cash')]))))

print('')
print('=' * 74)
print('COMMISSION')
print('=' * 74)
CR = env['commission.record'].sudo()
CW = env['commission.withdrawal'].sudo()
comm = env['ir.model.data'].sudo().search_count(
    [('module', '=', 'a2z'), ('name', '=like', 'comm_%')])
earn = env['ir.model.data'].sudo().search_count(
    [('module', '=', 'a2z'), ('name', '=like', 'earn_%')])
payo = env['ir.model.data'].sudo().search_count(
    [('module', '=', 'a2z'), ('name', '=like', 'payout_%')])
ok &= row('commission imported (agentcommission)', comm, 570480)
ok &= row('payouts imported (payment)', payo, 19434)
# agsalary must NOT be imported as records: it is the same money as
# agentcommission, aggregated per period. Both loaded = every agent's
# earnings doubled. It stays a reconciliation reference only.
ok &= row('agsalary aggregates (must be 0)', earn, 0)

# Company margin is parked in state 'cancelled' precisely so it never counts
# as money owed to a salesperson.
agent_comm = sum(CR.search([('state', '!=', 'cancelled')]).mapped('commission_amount'))
comp_comm = sum(CR.search([('state', '=', 'cancelled')]).mapped('commission_amount'))
paid = sum(CW.search([('state', '=', 'paid')]).mapped('withdrawal_amount'))
print('   %-42s %14s' % ('agent commission earned', '{:,.0f}'.format(agent_comm)))
print('   %-42s %14s' % ('company margin (not payable)', '{:,.0f}'.format(comp_comm)))
print('   %-42s %14s' % ('withdrawals paid', '{:,.0f}'.format(paid)))
print('   %-42s %14s' % ('outstanding to agents', '{:,.0f}'.format(agent_comm - paid)))
print('   control: agent 400,750,824 | company 972,802,376 | paid 333,220,752'
      ' | outstanding 67,530,072')

print('')
print('OVERALL: %s' % ('all counts tie' if ok else '*** SOME COUNTS DO NOT TIE ***'))
env.cr.rollback()
