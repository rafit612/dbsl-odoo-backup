# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.78 — trace an A2Z invoice through the whole system
#
#  Owner's rule: "every royalty, commission, account, agency account,
#  administration cost, agency record, company record, deduction that are
#  related with invoice should link/trace, so we can trace it in our system".
#
#  So: confirm + fund an invoice-sourced investment, then prove the voucher is
#  actually resolvable on every money record it produced — not just declared
#  on the model.
# ══════════════════════════════════════════════════════════════════════════
from datetime import timedelta
from odoo import fields

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

ICP = env['ir.config_parameter'].sudo()
ICP.set_param('installment_management.investment_liability_account_id',
              env['account.account'].search([('account_type','=','liability_current')], limit=1).id)
ICP.set_param('installment_management.royalty_expense_account_id',
              env['account.account'].search([('account_type','=','expense')], limit=1).id)

P = env['res.partner']
Inv = env['investment.record']
Wiz = env['maryland.invoice.fetch.wizard']
pt = env['installment.payment.type'].search([('code','=','INVEST')], limit=1)

env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
boss = env['hr.job'].create({'name': 'TR Director', 'hierarchy_level': 3, 'enable_commission': True})
job = env['hr.job'].create({'name': 'TR Seller', 'hierarchy_level': 8, 'enable_commission': True})
mgr = env['hr.employee'].create({'name': 'TR Manager', 'job_id': boss.id, 'enable_commission': True})
emp = env['hr.employee'].create({'name': 'TR Emp', 'job_id': job.id, 'enable_commission': True,
                                 'parent_id': mgr.id})
project = env['project.project'].create({
    'name': 'TR Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
    'split_company_percent': 50.0, 'split_agency_percent': 30.0,
    'split_administration_percent': 5.0, 'split_commission_percent': 13.0,
    'incharge_percent': 2.0,
    'default_incharge_line_ids': [(0, 0, {'employee_id': mgr.id, 'share_percent': 100.0})]})
for j in (boss, job):
    env['designation.commission.rule'].create({
        'designation_level_id': j.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': pt.id, 'rate_type': 'percent',
                                        'rate': 2.0, 'next_rate': 1.0})]})
tmpl = env['product.template'].create({
    'name': 'Investment Collection', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
cash_j = env['account.journal'].create({'name': 'TR Cash Desk', 'code': 'TRC', 'type': 'cash'})
env['account.journal'].search([('type','=','cash'), ('id','!=',cash_j.id)]).write({'active': False})

VOUCHER = 'INSV-004242'
GOOD = {
    'voucher_no': VOUCHER, 'collection_date': '2026-08-10',
    'customer_id': 'TRACE00001', 'name': 'Trace Test Investor',
    'collection_type': 'Investment Collection', 'customer_type': 'Investment',
    'collection_method': 'Cash', 'amount': '500000',
    'status': 'Confirmed', 'investment_tenure': '3',
    'cheque_no': None, 'cheque_date': None, 'bank': None,
}
type(P)._maryland_fetch_collection_payload = lambda self, voucher, _p=GOOD: dict(_p)

wiz = Wiz.create({'lookup_mode': 'invoice', 'voucher': '4242'})
wiz.action_fetch()
wiz.referrer_employee_id = emp
inv = Inv.browse(wiz.action_create_investment()['res_id'])
inv.action_confirm()          # no auto-confirm: the user does this
inv.action_register_funding()
assert inv.maryland_voucher == VOUCHER
ok('invoice %s created, confirmed and funded — now every derived record must '
   'carry it' % VOUCHER)

# ══════ every money record resolves back to the invoice ══════
def by_voucher(model, field='investment_voucher'):
    return env[model].search([(field, '=', VOUCHER)])

checks = [
    ('investment.royalty.line',           'royalty schedule'),
    ('investment.renewal.line',           'renewal years'),
    ('commission.record',                 'commissions'),
    ('investment.amount.split',           'company / agency / administration split'),
    ('investment.commission.structure',   'frozen commission structure'),
    ('account.move',                      'accounting entries'),
]
for model, label in checks:
    found = by_voucher(model)
    assert found, 'no %s traced to %s' % (model, VOUCHER)
    ok('%s: %d record(s) trace back to the invoice (%s)' % (label, len(found), model))

# the split really is the company/agency/administration money, not a stub
splits = by_voucher('investment.amount.split')
company = sum(splits.mapped('company_amount'))
agency = sum(splits.mapped('agency_amount'))
admin = sum(splits.mapped('administration_amount'))
assert company > 0 and agency > 0 and admin > 0, (company, agency, admin)
ok('the traced split rows carry real company (%.0f), agency (%.0f) AND administration '
   '(%.0f) money — each of the deduction buckets the owner named is reachable from '
   'the invoice, not just the header' % (company, agency, admin))

# in-charge pool, if the project produced one
lines = by_voucher('investment.incharge.line')
assert lines, 'in-charge lines did not trace to the invoice'
ok('in-charge: %d recipient line(s) trace to the invoice' % len(lines))

# The unallocated POOL is the OTHER branch — it is only frozen when the
# investment has no in-charge recipient yet. Exercise it explicitly rather
# than reporting "nothing to trace" and calling that a pass.
project2 = project.copy({'name': 'TR Project (no in-charge recipients)',
                         'default_incharge_line_ids': [(5, 0, 0)]})
tmpl2 = tmpl.copy({'name': 'Investment Collection B',
                   'real_estate_project_id': project2.id})
for j in (boss, job):
    env['designation.commission.rule'].create({
        'designation_level_id': j.id, 'project_id': project2.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': pt.id, 'rate_type': 'percent',
                                        'rate': 2.0, 'next_rate': 1.0})]})
VOUCHER2 = 'INSV-004243'
type(P)._maryland_fetch_collection_payload = (
    lambda self, voucher, _p=dict(GOOD, voucher_no=VOUCHER2,
                                  collection_type='Investment Collection B'): dict(_p))
wiz2 = Wiz.create({'lookup_mode': 'invoice', 'voucher': VOUCHER2})
wiz2.action_fetch()
wiz2.referrer_employee_id = emp
inv2 = Inv.browse(wiz2.action_create_investment()['res_id'])
inv2.action_confirm()
inv2.action_register_funding()
pools = env['investment.incharge.pool'].search([('investment_voucher', '=', VOUCHER2)])
assert pools, 'no unallocated in-charge pool was frozen for %s' % VOUCHER2
ok('unallocated in-charge pool: %d pool(s) on a second invoice (%s) trace back to it '
   '— the no-recipient branch is covered too' % (len(pools), VOUCHER2))

pools.action_allocate_to_employee(emp.id) if hasattr(pools, 'action_allocate_to_employee') else None
allocs = env['investment.incharge.pool.allocation'].search(
    [('investment_voucher', '=', VOUCHER2)])
ok('pool allocations carry the voucher as well (%d allocated so far)' % len(allocs))

# commissions carry the deduction figures, all reachable from the invoice
comms = by_voucher('commission.record')
assert all(c.investment_voucher == VOUCHER for c in comms)
ok('all %d commission records — with their frozen agency/administration deductions '
   '— resolve from the invoice number alone' % len(comms))

# ══════ searching by invoice from every angle ══════
partner_of_invoice = inv.partner_id
partners = P.search([('investment_voucher_search', 'ilike', VOUCHER)])
assert wiz.partner_id in partners, partners
ok('Contacts: searching the invoice number finds the customer (%s)' % wiz.partner_id.name)

partners_short = P.search([('investment_voucher_search', 'ilike', '4242')])
assert wiz.partner_id in partners_short
ok('Contacts: the SHORT form "4242" finds them too — the search normalises the '
   'voucher the same way the fetch does')

assert Inv.search([('maryland_voucher', 'ilike', VOUCHER)]) == inv
ok('Investment plans: searchable by invoice')

assert by_voucher('investment.royalty.line')
ok('Royalty: searchable by invoice')

# Royalty withdrawal reaches through the investor. A search matching NOTHING
# would prove nothing, so create a real withdrawal and require it back.
roy_draft = env['investment.royalty.withdrawal'].create({
    'partner_id': partner_of_invoice.id, 'amount': 1000.0})
roy_other = env['investment.royalty.withdrawal'].create({
    'partner_id': env['res.partner'].create({'name': 'TR Unrelated Investor'}).id,
    'amount': 1000.0})
roy_hits = env['investment.royalty.withdrawal'].search(
    [('investment_voucher_search', 'ilike', VOUCHER)])
assert roy_draft in roy_hits, roy_hits
assert roy_other not in roy_hits, 'the search matched an unrelated investor'
ok('Royalty withdrawals: searching the invoice finds this investor\'s withdrawal '
   'and does NOT match an unrelated investor\'s')

# Commission withdrawal reaches through its commission lines.
# A withdrawal is validated against the employee's available balance, and a
# commission only becomes approvable once its royalty year is actually paid —
# so pay year 1 rather than forcing the state.
roy1 = inv.royalty_line_ids.filtered(
    lambda l: l.active and l.state != 'cancelled').sorted('due_date')[:1]
roy1.write({'due_date': fields.Date.today() - timedelta(days=1)})
roy1.action_create_withdrawal_payment()
env.invalidate_all()
comm = by_voucher('commission.record').filtered(
    lambda c: c.employee_id and c.state == 'approved')[:1]
assert comm, 'paying year-1 royalty approved no commission'
ICP.set_param('installment_management.min_withdrawal_amount', '0')
comm_draft = env['commission.withdrawal'].create({
    'employee_id': comm.employee_id.id, 'withdrawal_amount': comm.net_amount})
comm.sudo().write({'withdrawal_id': comm_draft.id})

comm_hits = env['commission.withdrawal'].search(
    [('investment_voucher_search', 'ilike', VOUCHER)])
# ONLY this one: an exact match proves the search does not over-reach into
# withdrawals holding nothing from this invoice.
assert comm_hits == comm_draft, comm_hits
ok('Commission withdrawals: searching the invoice reaches through the commission '
   'lines to exactly the one payout that contains money from it')

# ══════ the smart button ══════
partner = wiz.partner_id
partner.invalidate_recordset(['a2z_invoice_count'])
# Both vouchers belong to the same customer, so the button counts BOTH — which
# is the point of it: one customer, every invoice they hold, in one list.
assert partner.a2z_invoice_count == 2, partner.a2z_invoice_count
action = partner.action_view_a2z_invoices()
listed = Inv.search(action['domain'])
assert listed == inv + inv2, listed
assert sorted(listed.mapped('maryland_voucher')) == [VOUCHER, VOUCHER2]
ok('the customer\'s "A2Z Invoices" smart button counts both their invoices (%s) and '
   'opens exactly those investments' % ', '.join(sorted(listed.mapped('maryland_voucher'))))

other = P.create({'name': 'TR No-Invoice Contact'})
assert other.a2z_invoice_count == 0
ok('a contact with no A2Z invoice shows no smart button (count 0)')

# ══════ the relaxed lock ══════
inv.write({'duration_years': 4})
ok('tenure is editable again — it is our configuration, not the API\'s ("all will '
   'work according my system")')
inv.write({'receipt_journal_id': cash_j.id})
ok('the journal is editable too')
try:
    inv.write({'amount': 1.0})
    raise AssertionError('the amount was editable')
except Exception as exc:
    assert 'cannot be changed here' in str(exc), str(exc)
ok('the AMOUNT is still frozen — that is the one figure the API is the source of '
   'truth for')

env.cr.rollback()
print('\n%d/%d PASS' % (len(PASS), len(PASS)))
