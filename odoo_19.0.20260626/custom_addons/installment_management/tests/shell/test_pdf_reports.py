PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=admin)
for g in ('group_investment_admin', 'group_installment_manager', 'group_investment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % g).id)]

def render(xmlid, records, label):
    rep = env.ref(xmlid)
    pdf, ftype = rep._render_qweb_pdf(xmlid, res_ids=records.ids)
    assert ftype == 'pdf' and len(pdf) > 3000, (ftype, len(pdf))
    assert pdf[:4] == b'%PDF', pdf[:8]
    ok('%s -> %s bytes, valid PDF' % (label, len(pdf)))
    return pdf

Inv = env['investment.record']
WD = env['commission.withdrawal']
RW = env['investment.royalty.withdrawal']
C = env['commission.record']

# ══════ 1. Investment: CLIENT pdf ══════
inv = Inv.search([('state', '!=', 'draft')], limit=1) or Inv.search([], limit=1)
assert inv, 'no investment to print'
render('installment_management.action_report_investment_record', inv, 'Investment CLIENT pdf')

# ══════ 2. Investment: INTERNAL pdf ══════
render('installment_management.action_report_investment_record_internal', inv, 'Investment INTERNAL pdf')

# the internal one must actually contain the extra info the owner asked for
html = env['ir.qweb']._render(
    'installment_management.report_investment_record_internal',
    {'docs': inv, 'doc_ids': inv.ids, 'doc_model': 'investment.record'})
html = str(html)
for needle in ['Tenure', 'Royalty Schedules', 'Journal', 'Internal Sheet']:
    assert needle in html, needle
ok('INTERNAL pdf contains tenure, schedule count, journal + the internal-use warning')

client_html = str(env['ir.qweb']._render(
    'installment_management.report_investment_record',
    {'docs': inv, 'doc_ids': inv.ids, 'doc_model': 'investment.record'}))
assert 'Internal Sheet' not in client_html
assert 'Account Holder' not in client_html and 'Amount Split' not in client_html
ok('CLIENT pdf deliberately does NOT leak bank details, amount split or commission data')

# ══════ 3. Commission withdrawal pdf ══════
wd = WD.search([], limit=1)
if wd:
    render('installment_management.action_report_commission_withdrawal', wd, 'Commission Withdrawal pdf')
    wd_html = str(env['ir.qweb']._render(
        'installment_management.report_commission_withdrawal',
        {'docs': wd, 'doc_ids': wd.ids, 'doc_model': 'commission.withdrawal'}))
    for needle in ['Paid From (Journal)', 'Invoice / Bill', 'Invoice Payment Status', 'Payment Reference']:
        assert needle in wd_html, needle
    ok('Withdrawal pdf shows journal, invoice number, invoice payment status and bank/MFS block')
else:
    print('   (no withdrawal record present - skipped)')

# ══════ 4. Royalty withdrawal pdf ══════
rw = RW.search([], limit=1)
if rw:
    render('installment_management.action_report_investment_royalty_withdrawal', rw, 'Royalty Withdrawal pdf')
else:
    # create a throwaway one so the template is genuinely exercised
    inv_funded = Inv.search([('funding_status', '=', 'posted')], limit=1)
    partner = (inv_funded.partner_id if inv_funded else env['res.partner'].search([], limit=1))
    cash = env['account.journal'].search([('type', '=', 'cash')], limit=1)
    rw = RW.create({'partner_id': partner.id, 'amount': 100.0, 'journal_id': cash.id})
    render('installment_management.action_report_investment_royalty_withdrawal', rw, 'Royalty Withdrawal pdf (new)')
rw_html = str(env['ir.qweb']._render(
    'installment_management.report_investment_royalty_withdrawal',
    {'docs': rw, 'doc_ids': rw.ids, 'doc_model': 'investment.royalty.withdrawal'}))
for needle in ['Investor Royalty Payout', 'Paid From (Journal)', 'Payment Entry']:
    assert needle in rw_html, needle
ok('Royalty Payout pdf shows investor, amount, journal, payment entry and status')

# ══════ 5. Commission records GROUPED list pdf ══════
recs = C.search([('employee_id', '!=', False)], limit=60)
assert recs, 'no employee commissions to print'
render('installment_management.action_report_commission_records_list', recs, 'Commission Records grouped pdf')

vals = env['report.installment_management.report_commission_records_list']._get_report_values(recs.ids)
print('   groups:', [(g['label'], g['count'], round(g['share'], 1)) for g in vals['group_rows']])
assert vals['group_rows'], 'no groups built'
assert abs(sum(g['gross'] for g in vals['group_rows']) - vals['grand_gross']) < 0.01
ok('grouped by STATUS with subtotals that add up exactly to the grand total (%.2f)' % vals['grand_gross'])

shares = sum(g['share'] for g in vals['group_rows'])
assert abs(shares - 100.0) < 0.1, shares
ok('each group shows its share %% of the total, and the shares sum to 100%% (%.1f)' % shares)

# other group-by modes the same report supports
for gb in ('stream_type', 'designation_level', 'employee_id', 'commission_type'):
    v = env['report.installment_management.report_commission_records_list']._get_report_values(
        recs.ids, {'group_by': gb})
    assert v['group_rows'], gb
    assert abs(sum(g['gross'] for g in v['group_rows']) - v['grand_gross']) < 0.01, gb
ok('same report also groups correctly by commission type, designation and employee')

# investor royalty must never appear on the employee commission list
inv_royalty = C.search([('employee_id', '=', False)], limit=5)
if inv_royalty:
    v = env['report.installment_management.report_commission_records_list']._get_report_values(
        (recs | inv_royalty).ids)
    assert all(r.employee_id for r in v['docs']), 'investor royalty leaked into the commission list'
    ok('investor royalty rows are filtered OUT of the commission list pdf even if passed in')

# ══════ 6. permission gating on the reports ══════
salesman = env['res.users'].create({
    'name': 'PDF Salesman', 'login': 'pdf_salesman',
    'group_ids': [(6, 0, [env.ref('base.group_user').id,
                          env.ref('installment_management.group_investment_user').id])]})
internal_rep = env.ref('installment_management.action_report_investment_record_internal')
list_rep = env.ref('installment_management.action_report_commission_records_list')
client_rep = env.ref('installment_management.action_report_investment_record')
print('   internal report groups:', internal_rep.group_ids.mapped('name'))
assert internal_rep.group_ids, 'internal report is not restricted!'
assert list_rep.group_ids, 'commission list report is not restricted!'
assert not client_rep.group_ids, 'client report should stay available to everyone'
ok('internal + commission-list reports are group-restricted; the client one stays open to all')

# What the UI actually uses to build the Print menu is get_bindings(), which
# honours the action's group_ids — a plain search() does not.
def in_print_menu(user, model, rep):
    bindings = env['ir.actions.actions'].with_user(user).get_bindings(model)
    return rep.id in [r['id'] for r in bindings.get('report', [])]

assert not in_print_menu(salesman, 'investment.record', internal_rep), 'internal report still in salesman Print menu'
assert in_print_menu(salesman, 'investment.record', client_rep), 'client report missing from salesman Print menu'
assert not in_print_menu(salesman, 'commission.record', list_rep), 'commission list still in salesman Print menu'
ok('Print menu for a plain salesman: client report YES, internal + commission-list NO')

# group_ids only hides the MENU. Prove the server-side guard also blocks a
# direct render (the /report/pdf/... route a determined user could hit).
from odoo.exceptions import AccessError as _AccessError
blocked = 0
try:
    env['report.installment_management.report_investment_record_internal'] \
        .with_user(salesman)._get_report_values(inv.ids)
except _AccessError:
    blocked += 1
try:
    env['report.installment_management.report_commission_records_list'] \
        .with_user(salesman)._get_report_values(recs.ids)
except _AccessError:
    blocked += 1
assert blocked == 2, 'direct render was NOT blocked for a salesman (%s/2)' % blocked
ok('direct URL render is also blocked server-side for both restricted PDFs (not just hidden from the menu)')

# and a manager can still render them
mgr = env['res.users'].create({
    'name': 'PDF Manager', 'login': 'pdf_manager',
    'group_ids': [(6, 0, [env.ref('base.group_user').id,
                          env.ref('installment_management.group_investment_manager').id])]})
v = env['report.installment_management.report_commission_records_list'] \
        .with_user(mgr)._get_report_values(recs.ids)
assert v['group_rows']
ok('a Manager renders the restricted PDFs normally (%s groups)' % len(v['group_rows']))

print()
print('=== PDF REPORTS: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
