from odoo import fields
from odoo.exceptions import UserError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
expense = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.royalty_expense_account_id', expense.id)
ICP.set_param('installment_management.commission_deduction_percent', '12.5')
ICP.set_param('installment_management.administration_deduction_percent', '5.0')
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

# clearing account for the receipt invoice (normally auto-created by post_init_hook)
clearing = env['account.account'].search([('name', 'like', 'Investor Funding Receipt Clearing')], limit=1)
if not clearing:
    clearing = env['account.account'].create({
        'name': 'Investor Funding Receipt Clearing', 'code': '236100',
        'account_type': 'liability_current', 'reconcile': True,
        'company_ids': [(6, 0, [env.company.id])],
    })
ICP.set_param('installment_management.investment_receipt_clearing_account_id', clearing.id)

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)

# ---- fixtures ----
job = env['hr.job'].create({'name': 'FD Seller', 'hierarchy_level': 23})
seller = env['hr.employee'].create({'name': 'FD Seller Emp', 'job_id': job.id, 'enable_commission': True})
partner = env['res.partner'].create({'name': 'FD Investor', 'phone': '01755550000'})
project = env['project.project'].create({
    'name': 'FD Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 3.0, 'next_rate': 1.0})]})
project.write({'split_company_percent': 96.5, 'split_agency_percent': 0.0,
               'split_administration_percent': 0.5})
tmpl = env['product.template'].create({
    'name': 'FD Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

from odoo.addons.installment_management import hooks
hooks._setup_accounting_journals(env)

bank_journal = env['account.journal'].search([('code', '=', 'DBBL')], limit=1)
mfs_journal = env['account.journal'].search([('code', '=', 'BKASH')], limit=1)
assert bank_journal and mfs_journal, (bank_journal, mfs_journal)
ok('fixtures: Dutch-Bangla bank journal + bKash MFS journal exist; bKash is_mfs=%s type=%s'
   % (mfs_journal.is_mfs, mfs_journal.type))

def make_inv():
    inv = env['investment.record'].create({
        'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
        'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
        'referrer_employee_id': seller.id,
    })
    inv.action_confirm()
    return inv

# ══════ TEST 1: no journal at all -> soft warn wizard, NOT an error ══════
# NOTE: receipt_journal_id now DEFAULTS to Cash (v19.0.2.1.53, owner request),
# and a cash receipt needs no bank/MFS paperwork -> no warning. Clear it
# explicitly so this test still exercises the "journal missing" branch.
inv1 = make_inv()
inv1.receipt_journal_id = False
res = inv1.action_register_funding_ui()
assert isinstance(res, dict) and res.get('res_model') == 'investment.funding.detail.wizard', res
assert inv1.funding_status != 'posted'
ok('no journal selected -> popup wizard returned (soft warn), funding NOT posted, no exception raised')

# ══════ TEST 2: warning text names the right missing BANK fields ══════
wiz = env['investment.funding.detail.wizard'].with_context(
    default_investment_id=inv1.id).create({'investment_id': inv1.id})
wiz.receipt_journal_id = bank_journal.id
wiz._compute_warning_text()
wt = wiz.warning_text or ''
assert 'Account Number' in wt and 'Branch' in wt and 'Account Holder' in wt, wt
assert 'Transaction ID' not in wt, wt
ok('bank journal selected -> warning asks for Account Number / Branch / Account Holder (not MFS fields)')

# ══════ TEST 3: MFS journal -> warning switches to TrxID / sender ══════
wiz.receipt_journal_id = mfs_journal.id
wiz._compute_warning_text()
wt = wiz.warning_text or ''
assert 'Transaction ID' in wt and 'Sender' in wt, wt
assert 'Branch' not in wt, wt
ok('MFS journal selected -> warning switches to Transaction ID / Sender Number (not bank fields)')

# ══════ TEST 4: warning clears as fields get filled ══════
wiz.funding_mfs_txn_id = '9F7X2K1QAB'
wiz.funding_mfs_sender_number = '01712345678'
wiz._compute_warning_text()
assert not (wiz.warning_text or '').strip(), wiz.warning_text
ok('warning disappears once the MFS details are typed in (live recompute, nothing saved yet)')

# ══════ TEST 5: user IGNORES the warning and posts anyway -> must succeed ══════
inv2 = make_inv()
wiz2 = env['investment.funding.detail.wizard'].with_context(
    default_investment_id=inv2.id).create({'investment_id': inv2.id})
wiz2.receipt_journal_id = bank_journal.id   # journal only, all details blank
wiz2.action_post_funding()
inv2.invalidate_recordset()
assert inv2.funding_status == 'posted', inv2.funding_status
assert inv2.state == 'active', inv2.state
ok('user ignores the warning and clicks Post Funding with blank details -> funding POSTS anyway (never blocked)')

narration = inv2.receipt_move_id.narration or ''
assert 'not fully recorded' in narration, narration
ok('the gap is still recorded on the journal entry narration, so the accounts officer can see it was skipped')

# ══════ TEST 6: full MFS details -> written onto the journal entry ══════
inv3 = make_inv()
wiz3 = env['investment.funding.detail.wizard'].with_context(
    default_investment_id=inv3.id).create({'investment_id': inv3.id})
wiz3.receipt_journal_id = mfs_journal.id
wiz3.funding_mfs_txn_id = '9F7X2K1QAB'
wiz3.funding_mfs_sender_number = '01712345678'
wiz3.funding_payment_note = 'Slip 4471'
wiz3.action_post_funding()
inv3.invalidate_recordset()
assert inv3.funding_status == 'posted'
move = inv3.receipt_move_id
assert move.journal_id == mfs_journal, move.journal_id.name
assert '9F7X2K1QAB' in (move.ref or ''), move.ref
nar = move.narration or ''
for needle in ['9F7X2K1QAB', '01712345678', 'Slip 4471', 'FD Project', 'FD Share', 'bKash']:
    assert needle in nar, (needle, nar)
ok('MFS funding: TrxID appears in the entry REF, and TrxID+sender+note+project+product+wallet all in its narration')

assert sum(move.line_ids.mapped('debit')) == sum(move.line_ids.mapped('credit')) == 100000.0
ok('MFS funding journal entry still balances exactly (DR = CR = 100,000)')

# ══════ TEST 7: receipt invoice created, PAID, and nets to zero ══════
receipt = inv3.funding_receipt_invoice_id
assert receipt, 'no receipt invoice created'
assert receipt.move_type == 'out_invoice', receipt.move_type
assert receipt.state == 'posted', receipt.state
assert receipt.payment_state in ('paid', 'in_payment'), receipt.payment_state
assert receipt.amount_total == 100000.0, receipt.amount_total
assert receipt.partner_id == partner
ok('investor receipt invoice auto-created: out_invoice, posted, payment_state=%s, total=100,000, addressed to the investor'
   % receipt.payment_state)

assert receipt.invoice_line_ids.product_id == tmpl.product_variant_id
line_name = receipt.invoice_line_ids[0].name or ''
assert 'FD Project' in line_name and '9F7X2K1QAB' in line_name, line_name
ok('receipt invoice line carries the PRODUCT, the PROJECT name and the TrxID (product+project tracking)')

clearing_bal = sum(env['account.move.line'].search([
    ('account_id', '=', clearing.id), ('parent_state', '=', 'posted'),
]).mapped(lambda l: l.debit - l.credit))
assert abs(clearing_bal) < 0.01, clearing_bal
ok('clearing account nets to exactly 0.00 -> the receipt document does NOT double-count the investor cash')

# ══════ TEST 8: full BANK details path ══════
inv4 = make_inv()
inv4.write({
    'receipt_journal_id': bank_journal.id,
    'funding_account_number': '1234567890123',
    'funding_branch_name': 'Gulshan Branch',
    'funding_account_holder': 'FD Investor',
})
assert inv4._get_funding_detail_warnings() == [], inv4._get_funding_detail_warnings()
res4 = inv4.action_register_funding_ui()
assert res4 is True, res4
inv4.invalidate_recordset()
assert inv4.funding_status == 'posted'
nar4 = inv4.receipt_move_id.narration or ''
for needle in ['1234567890123', 'Gulshan Branch', 'FD Investor', 'Dutch-Bangla']:
    assert needle in nar4, (needle, nar4)
assert '1234567890123' in (inv4.receipt_move_id.ref or '')
ok('complete BANK details -> NO popup at all (posts straight through), a/c+branch+holder+bank all on the entry')

# ══════ TEST 9: everything still reachable from the Accounting module ══════
moves = env['account.move'].search([('investment_record_id', '=', inv3.id)])
assert inv3.receipt_move_id in moves and receipt in moves, moves.mapped('name')
ok('both the funding entry and the receipt invoice are linked back to the investment (traceable from Accounting)')

print()
print('=== FUNDING PAYMENT DETAIL / RECEIPT INVOICE: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
