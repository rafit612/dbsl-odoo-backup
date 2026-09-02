# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.85 — the payload the mother software will actually send
#
#  The owner supplied the intended response for INSV-001323 verbatim. It
#  differs from what the live endpoint returns TODAY in a way that matters:
#
#      live now        intended
#      "amount": "12083.333333333"    "amount": 200000        <- number, not string
#      "investment_tenure": "0"       "investment_tenure": 5  <- number, not string
#      "year": "2022"                 "year": 2026            <- number, not string
#      "cheque_no": null              "cheque_no": ""         <- empty string, not null
#      "bank": null                   "bank": ""
#      Installment Payment            Investment Collection
#
#  Both shapes have to work, because the switchover will happen without
#  warning. This pins the intended contract; test_invoice_lookup.py pins the
#  current one.
# ══════════════════════════════════════════════════════════════════════════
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
R = env['maryland.collection.resolver']
pt = env['installment.payment.type'].search([('code','=','INVEST')], limit=1)

env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
job = env['hr.job'].create({'name': 'LC Seller', 'hierarchy_level': 8, 'enable_commission': True})
emp = env['hr.employee'].create({'name': 'LC Emp', 'job_id': job.id, 'enable_commission': True})
project = env['project.project'].create({
    'name': 'LC Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 5, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': pt.id, 'rate_type': 'percent',
                                    'rate': 2.0, 'next_rate': 1.0})]})
tmpl = env['product.template'].create({
    'name': 'Investment Collection', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
cash = env['account.journal'].create({'name': 'LC Cash', 'code': 'LCC', 'type': 'cash'})
env['account.journal'].search([('type','=','cash'), ('id','!=',cash.id)]).write({'active': False})

# ══ the owner's payload, copied verbatim (numbers are NUMBERS here) ══
LIVE_CONTRACT = {
    "voucher": "INSV-001323",
    "collection_date": "2026-08-30",
    "year": 2026,
    "month": 8,
    "customer_id": "3NR73DJA3Q",
    "name": "M Kamrul Islam",
    "description": "",
    "mobile": "01679822086",
    "email": "mkamrulislam.dbs@gmail.com",
    "collection_type": "Investment Collection",
    "collection_method": "Cash",
    "amount": 200000,
    "cheque_no": "",
    "cheque_date": None,
    "bank": "",
    "narration": "Test",
    "customer_type": "Investment",
    "status": "Confirmed",
    "investment_tenure": 5,
}
type(P)._maryland_fetch_collection_payload = lambda self, voucher, _p=LIVE_CONTRACT: dict(_p)

# ══════ 1. native numbers parse ══════
assert R._parse_float(LIVE_CONTRACT['amount']) == 200000.0
assert R._parse_int(LIVE_CONTRACT['investment_tenure']) == 5
assert R._parse_float('12083.333333333') == 12083.333333333    # the string form still works
ok('amounts and tenure parse whether the API sends a NUMBER (200000) or a STRING '
   '("12083.333333333") — the switchover cannot break this')

# ══════ 2. empty strings behave like nulls ══════
assert R._clean(LIVE_CONTRACT['cheque_no']) == ''
assert R._clean(LIVE_CONTRACT['bank']) == ''
assert R._clean(None) == ''
assert R.journal_type_for(LIVE_CONTRACT) == 'cash'
ok('cheque_no/bank as "" behave exactly like null, so a cash collection still routes '
   'to a cash journal instead of being mistaken for a cheque')

# ══════ 3. it is recognised as an investment ══════
assert R.check_is_investment(LIVE_CONTRACT) is True
ok('collection_type "Investment Collection" + customer_type "Investment" passes the '
   'type gate (the live INSV-001323 today is an Installment Payment and is blocked)')

# ══════ 4. the whole flow, on the real contract ══════
wiz = Wiz.create({'lookup_mode': 'invoice', 'voucher': '1323'})
wiz.action_fetch()
assert wiz.api_voucher == 'INSV-001323'
assert wiz.api_amount == 200000.0
assert wiz.api_tenure == 5
assert wiz.partner_id.name == 'M Kamrul Islam'
assert wiz.partner_id.maryland_customer_id == '3NR73DJA3Q'
assert wiz.partner_id.phone == '01679822086', wiz.partner_id.phone
assert wiz.partner_id.email == 'mkamrulislam.dbs@gmail.com'
assert wiz.product_id == tmpl.product_variant_id
assert wiz.journal_id == cash
ok('typing "1323" fetches the collection, creates M Kamrul Islam with mobile and '
   'email, and resolves the product and cash journal automatically')

wiz.referrer_employee_id = emp
inv = Inv.browse(wiz.action_create_investment()['res_id'])
assert inv.amount == 200000.0, inv.amount
assert str(inv.funding_date) == '2026-08-30', inv.funding_date
assert inv.duration_years == 5, inv.duration_years
assert inv.maryland_customer_id == '3NR73DJA3Q'
assert inv.maryland_voucher == 'INSV-001323'
assert inv.receipt_journal_id == cash
assert inv.state == 'draft', inv.state
ok('the investment is created as a DRAFT: amount 200,000, funding 2026-08-30, '
   'tenure 5 years, customer 3NR73DJA3Q — the user confirms it after setting '
   'Referred By')
inv.action_confirm()
assert inv.state == 'confirmed', inv.state
ok('confirming it by hand works and produces the royalty schedule')

# ══════ 5. the Customer ID arrived without anyone typing it ══════
assert inv.maryland_customer_id == wiz.partner_id.maryland_customer_id
roy = inv.royalty_line_ids.filtered(lambda l: l.state != 'cancelled')
assert len(roy) == 5, len(roy)
ok('the Customer ID came from the invoice alone, and the 5-year tenure produced '
   'exactly 5 royalty periods')

# ══════ 6. the form path gives the same result ══════
# A DIFFERENT voucher: INSV-001323 was just consumed above, and re-using it
# correctly trips the "already used" guard rather than filling the form.
type(P)._maryland_fetch_collection_payload = (
    lambda self, voucher, _p=dict(LIVE_CONTRACT, voucher='INSV-001324'): dict(_p))
draft = Inv.new({'referrer_employee_id': emp.id})
draft.maryland_voucher_nonce = 'INSV-001324::x'
draft._onchange_maryland_voucher_nonce()
assert draft.maryland_customer_id == '3NR73DJA3Q'
assert draft.amount == 200000.0
assert draft.duration_years == 5
ok('the on-form Fetch fills the same values, including the Customer ID — nothing is '
   'typed by hand')

# and re-using the CONSUMED voucher is refused on the form
type(P)._maryland_fetch_collection_payload = lambda self, voucher, _p=LIVE_CONTRACT: dict(_p)
dup = Inv.new({'referrer_employee_id': emp.id})
dup.maryland_voucher_nonce = 'INSV-001323::x'
res = dup._onchange_maryland_voucher_nonce()
assert res and 'already' in res['warning']['message'].lower(), res
assert not dup.partner_id
ok('fetching the invoice already used by the investment above warns and fills '
   'nothing, instead of creating a second investment for the same collection')

env.cr.rollback()
print('\n%d/%d PASS' % (len(PASS), len(PASS)))
