# -*- coding: utf-8 -*-
"""
Everything the system knows about one person — as an agent and as a customer.

    A2Z_PERSON="masuda thakur" ... person_report.py

In this business the same human is often both: to become an agent you must
first be a customer. So the report always looks for both sides and says
plainly when one is missing.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

WHO = os.environ.get('A2Z_PERSON', '').strip()
if not WHO:
    print('set A2Z_PERSON to a name, agent code, customer id or mobile')
    raise SystemExit(0)

Emp = env['hr.employee'].sudo()
Partner = env['res.partner'].sudo()
Plan = env['installment.plan'].sudo()
Sched = env['installment.schedule'].sudo()
CR = env['commission.record'].sudo()
CW = env['commission.withdrawal'].sudo()
Move = env['account.move'].sudo()
Inv = env['investment.record'].sudo()


def money(value):
    return '{:,.0f}'.format(value or 0)


def head(title):
    print('')
    print('=' * 92)
    print(title)
    print('=' * 92)


def digits(value):
    out = re.sub(r'\D', '', value or '')
    return out[-10:] if len(out) >= 10 else ''


employees = Emp.search(['|', '|', ('name', 'ilike', WHO),
                        ('legacy_agent_code', '=ilike', WHO),
                        ('work_phone', 'ilike', WHO)])
partners = Partner.search(['|', '|', ('name', 'ilike', WHO),
                           ('maryland_customer_id', '=ilike', WHO),
                           ('phone', 'ilike', WHO)])
# pull in the other side through the shared mobile, which is how this data
# links a person to themselves
phones = {digits(p) for p in employees.mapped('work_phone') if digits(p)}
phones |= {digits(p) for p in partners.mapped('phone') if digits(p)}
for phone in phones:
    employees |= Emp.search([('work_phone', 'ilike', phone)])
    partners |= Partner.search([('phone', 'ilike', phone)])

print('SEARCH: %r' % WHO)
print('matched %s employee record(s) and %s contact(s)' % (len(employees), len(partners)))

for emp in employees:
    head('AS AN AGENT — %s' % emp.name)
    print('   agent code      : %s' % (emp.legacy_agent_code or '(none)'))
    print('   designation     : %s' % (emp.job_id.name or '(none)'))
    print('   mobile          : %s' % (emp.work_phone or '-'))
    print('   contact record  : %s%s' % (emp.work_contact_id.name or '-',
                                         ' [%s]' % emp.work_contact_id.maryland_customer_id
                                         if emp.work_contact_id.maryland_customer_id
                                         else ' (own contact, not linked to a customer)'))
    print('   upline          : %s (%s)' % (emp.parent_id.name or '(none)',
                                            emp.parent_id.job_id.name or '-'))
    team = Emp.search([('parent_id', '=', emp.id)])
    print('   direct downline : %s%s' % (len(team),
                                         ('  ' + ', '.join(team.mapped('name')[:6])) if team else ''))

    sold = Plan.search([('employee_id', '=', emp.id)])
    print('')
    print('   SALES — plans where she is the salesperson')
    print('     plans sold      : %s' % len(sold))
    print('     contract value  : %s' % money(sum(sold.mapped('total_amount'))))
    print('     collected       : %s' % money(sum(
        Sched.search([('plan_id', 'in', sold.ids)]).mapped('paid_amount'))))
    if sold:
        print('     %-14s %-26s %14s %14s  %s' % ('PLAN', 'CUSTOMER', 'VALUE', 'COLLECTED', 'STATE'))
        for plan in sold[:15]:
            got = sum(plan.installment_schedule_ids.mapped('paid_amount'))
            print('     %-14s %-26s %14s %14s  %s'
                  % (plan.name, (plan.partner_id.name or '')[:26],
                     money(plan.total_amount), money(got), plan.state))
        if len(sold) > 15:
            print('     ... and %s more' % (len(sold) - 15))

    print('')
    print('   HER CUSTOMERS (people she sold to)')
    buyers = sold.mapped('partner_id')
    print('     distinct customers: %s' % len(buyers))
    for partner in buyers[:10]:
        print('       %-12s %s' % (partner.maryland_customer_id or '-', (partner.name or '')[:44]))

    rows = CR.search([('employee_id', '=', emp.id)])
    print('')
    print('   COMMISSION')
    print('     records         : %s' % len(rows))
    for state in ('pending', 'approved', 'paid', 'cancelled'):
        part = rows.filtered(lambda r: r.state == state)
        if part:
            print('       %-12s %6s records %16s' % (state, len(part),
                                                     money(sum(part.mapped('commission_amount')))))
    print('     earned          : %s' % money(emp.total_commission_earned))
    print('     withdrawn       : %s' % money(emp.total_commission_withdrawn))
    print('     BALANCE         : %s' % money(emp.commission_balance))
    by_stream = {}
    for row in rows:
        by_stream[row.stream_type] = by_stream.get(row.stream_type, 0) + row.commission_amount
    for stream, amount in sorted(by_stream.items(), key=lambda kv: -kv[1]):
        print('       %-16s %s' % (stream, money(amount)))

    withdrawals = CW.search([('employee_id', '=', emp.id)])
    print('')
    print('   WITHDRAWALS      : %s' % len(withdrawals))
    for wd in withdrawals[:10]:
        print('       %-16s %12s  %-10s %s'
              % (wd.name, money(wd.withdrawal_amount), wd.state, wd.payment_date or ''))
    if len(withdrawals) > 10:
        print('       ... and %s more' % (len(withdrawals) - 10))

# One person often holds SEVERAL customer accounts — one per plot. Report every
# one of them, and search names loosely enough to catch the honorific
# differences this data is full of ("Mst .", "Mosammat", "Most. ... and Gong"
# are all the same woman).
words = [w for w in re.split(r'[^A-Za-z]+', WHO) if len(w) > 2]
if words:
    extra = Partner.search([('name', 'ilike', words[-1])])
    keep = {digits(p.phone) for p in partners if digits(p.phone)}
    partners |= extra.filtered(lambda p: digits(p.phone) in keep)

for partner in partners.sorted('id'):
    if not partner.maryland_customer_id and not partner.installment_plan_ids:
        continue
    head('AS A CUSTOMER — %s  [%s]' % (partner.name, partner.maryland_customer_id or 'no customer id'))
    print('   customer id     : %s' % (partner.maryland_customer_id or '-'))
    print('   Customer ID (new): %s' % (partner.customer_code or '(not issued)'))
    print('   mobile          : %s' % (partner.phone or '-'))
    print('   father / mother : %s / %s' % (partner.fathers_name or '-', partner.mothers_name or '-'))
    print('   NID             : %s' % (partner.nid or '-'))
    print('   address         : %s' % ', '.join(
        p for p in (partner.street, partner.street2, partner.city) if p) or '-')

    plans = Plan.search([('partner_id', '=', partner.id)])
    print('')
    print('   PLANS BOUGHT    : %s' % len(plans))
    for plan in plans:
        lines = plan.installment_schedule_ids
        paid = lines.filtered(lambda s: s.state == 'paid')
        print('     %-14s %-28s value %14s' % (plan.name, plan.project_id.name or '-',
                                               money(plan.total_amount)))
        print('        product      : %s' % ', '.join(
            l.product_id.display_name for l in plan.product_line_ids)[:70])
        print('        salesperson  : %s' % (plan.employee_id.name or '-'))
        print('        state        : %s' % plan.state)
        print('        schedule     : %s installments, %s paid, %s pending'
              % (len(lines), len(paid), len(lines) - len(paid)))
        print('        collected    : %s of %s   outstanding %s'
              % (money(sum(lines.mapped('paid_amount'))), money(plan.total_amount),
                 money(plan.total_amount - sum(lines.mapped('paid_amount')))))
        if paid:
            print('        last payment : %s' % max(paid.mapped('paid_date') or ['-']))

    invoices = Move.search([('partner_id', '=', partner.id), ('move_type', '=', 'out_invoice')])
    print('')
    print('   INVOICES        : %s   value %s   unpaid %s'
          % (len(invoices), money(sum(invoices.mapped('amount_total'))),
             money(sum(invoices.mapped('amount_residual')))))
    for move in invoices[:8]:
        print('     %-18s %-12s %12s  %s' % (move.name, move.invoice_date or '',
                                             money(move.amount_total), move.payment_state))
    if len(invoices) > 8:
        print('     ... and %s more' % (len(invoices) - 8))

    investments = Inv.search([('partner_id', '=', partner.id)])
    if investments:
        print('')
        print('   INVESTMENTS     : %s' % len(investments))
        for rec in investments:
            print('     %-16s %14s  %s  royalty %s%%'
                  % (rec.name, money(rec.amount), rec.state, rec.royalty_percent))

env.cr.rollback()
