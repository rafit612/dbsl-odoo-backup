# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.58 — batch downloads
#   * Commission Records: nested grouping (project -> product -> status ->
#     commission type -> designation -> employee), PDF *and* Excel,
#     with invoice number, totals and per-level subtotals
#   * Investment Plans: batch PDF (one row per plan) + Excel, from the menu
#     (all matching) or from the list view (ticked rows)
#   * Admin / Sales Manager only, plus a removable per-user right
# ══════════════════════════════════════════════════════════════════════════
import base64
import io
import zipfile

from odoo.exceptions import AccessError, UserError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
# The two Download rights are default-granted in production by the v58
# migration; this hand-built admin fixture grants them explicitly.
for _g in ('group_investment_admin', 'group_installment_manager',
           'group_feature_export_commission_records',
           'group_feature_export_investment_records'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

REF = env.ref
G_EXP_COMM = 'installment_management.group_feature_export_commission_records'
G_EXP_INV = 'installment_management.group_feature_export_investment_records'
G_INV_MGR = 'installment_management.group_investment_manager'
G_INV_USER = 'installment_management.group_investment_user'

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
expense = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.royalty_expense_account_id', expense.id)

# ══════ fixtures: TWO projects x TWO products, so nesting is real ══════
invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
job_a = env['hr.job'].create({'name': 'EX Director', 'hierarchy_level': 41})
job_b = env['hr.job'].create({'name': 'EX Officer', 'hierarchy_level': 42})
emp_a = env['hr.employee'].create({'name': 'EX Emp A', 'job_id': job_a.id, 'enable_commission': True})
emp_b = env['hr.employee'].create({'name': 'EX Emp B', 'job_id': job_b.id,
                                   'enable_commission': True, 'parent_id': emp_a.id})
partner = env['res.partner'].create({'name': 'EX Investor', 'phone': '01711000000'})

def make_project(name):
    p = env['project.project'].create({
        'name': name, 'is_real_estate': True,
        'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
        'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
        'royalty_type': 'percent', 'royalty_percent': 10.0,
        'split_company_percent': 96.5, 'split_agency_percent': 0.0,
        'split_administration_percent': 0.5})
    for job in (job_a, job_b):
        env['designation.commission.rule'].create({
            'designation_level_id': job.id, 'project_id': p.id,
            'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                            'rate_type': 'percent', 'rate': 2.0,
                                            'next_rate': 1.0})]})
    return p

proj1, proj2 = make_project('EX Project One'), make_project('EX Project Two')
prods = {}
for proj in (proj1, proj2):
    for tag in ('Alpha', 'Beta'):
        t = env['product.template'].create({
            'name': 'EX %s %s' % (proj.name, tag), 'is_investment_product': True,
            'real_estate_project_id': proj.id,
            'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
        prods[(proj.id, tag)] = t.product_variant_id

# A deliberately unique name: the stock journal is called "Bank", which also
# appears in the "Bank / MFS Details" column header, so a substring check
# against it would pass for the wrong reason.
bank_journal = env['account.journal'].create({
    'name': 'EXPORT-TEST-JOURNAL-ZQX', 'code': 'EXZQ', 'type': 'bank'})
plans = env['investment.record']
for (pid, tag), prod in prods.items():
    inv = env['investment.record'].create({
        'partner_id': partner.id, 'product_id': prod.id, 'project_id': pid,
        'amount': 400000.0, 'duration_years': 3, 'referrer_employee_id': emp_b.id,
        'receipt_journal_id': bank_journal.id,
        'funding_account_number': 'AC-%s-%s' % (pid, tag),
        'funding_account_holder': 'EX Holder', 'funding_branch_name': 'Gulshan'})
    inv.action_confirm()
    inv.action_register_funding()
    plans |= inv

comms = env['commission.record'].search([('employee_id', 'in', (emp_a | emp_b).ids)])
assert len(comms) >= 4, len(comms)
print('   fixture: %d plans, %d commission records, 2 projects x 2 products'
      % (len(plans), len(comms)))

# ══════ 1. the grouped report engine nests to six levels ══════
Rep = env['report.installment_management.report_commission_records_list']
LEVELS = ['project_id', 'product_id', 'state', 'stream_type',
          'designation_level', 'employee_id']
vals = Rep._get_report_values(comms.ids, {'group_by_levels': LEVELS})

def depth_of(nodes, d=0):
    return max([depth_of(n['children'], d + 1) for n in nodes if n['children']] + [d + 1])

assert depth_of(vals['nodes']) == 6, depth_of(vals['nodes'])
ok('the report nests all SIX requested levels: project -> product -> status -> '
   'commission type -> designation -> employee')

assert {n['label'] for n in vals['nodes']} == {'EX Project One', 'EX Project Two'}
ok('the top band is Project, with one band per project (%s)'
   % ', '.join(sorted(n['label'] for n in vals['nodes'])))

def leaves(nodes):
    out = []
    for n in nodes:
        out += leaves(n['children']) if n['children'] else [n]
    return out

leaf_nodes = leaves(vals['nodes'])
assert all(n['records'] for n in leaf_nodes), 'a leaf band has no rows'
assert sum(len(n['records']) for n in leaf_nodes) == len(comms)
ok('every commission record lands in exactly one leaf band — %d records across '
   '%d leaf bands, none lost or double-counted' % (len(comms), len(leaf_nodes)))

# ══════ 2. subtotals genuinely add up at every level ══════
def check_totals(nodes, path='root'):
    for n in nodes:
        if n['children']:
            child_gross = sum(c['gross'] for c in n['children'])
            child_net = sum(c['net'] for c in n['children'])
            assert abs(child_gross - n['gross']) < 0.01, (path, n['label'], child_gross, n['gross'])
            assert abs(child_net - n['net']) < 0.01, (path, n['label'])
            check_totals(n['children'], '%s/%s' % (path, n['label']))
        else:
            rec_gross = sum(n['records'].mapped('commission_amount'))
            assert abs(rec_gross - n['gross']) < 0.01, (path, n['label'])

check_totals(vals['nodes'])
top_gross = sum(n['gross'] for n in vals['nodes'])
assert abs(top_gross - vals['grand_gross']) < 0.01, (top_gross, vals['grand_gross'])
ok('every band subtotal equals the sum of its children, and the top bands sum to '
   'the grand total %.2f — a subtotal can never disagree with its own rows'
   % vals['grand_gross'])

shares = sum(n['share'] for n in vals['nodes'])
assert abs(shares - 100.0) < 0.1, shares
ok('the per-band "%% of total" figures sum to 100%% at the top level (%.1f%%)' % shares)

# ══════ 3. the single-level (old) call still works — no regression ══════
old_vals = Rep._get_report_values(comms.ids, {'group_by': 'state'})
assert depth_of(old_vals['nodes']) == 1
assert old_vals['group_rows'] == old_vals['nodes']
assert abs(old_vals['grand_gross'] - vals['grand_gross']) < 0.01
ok('the previous single-level call ({group_by: state}) still returns a flat, '
   'one-level report with the same grand total — nothing that already used this '
   'report changed')

# ══════ 4. commission PDF renders, batch, with invoice numbers ══════
Report = env['ir.actions.report'].sudo()
html = Report._render_qweb_html(
    'installment_management.report_commission_records_list', comms.ids,
    data={'group_by_levels': LEVELS})[0].decode()
assert 'Commission Records' in html
assert 'EX Project One' in html and 'EX Project Two' in html
assert 'Invoice No.' in html
assert 'Subtotal' in html and 'GRAND TOTAL' in html
ok('the commission PDF renders %d records in ONE document (batch) with an Invoice '
   'No. column, a Subtotal row per band and a GRAND TOTAL' % len(comms))

pdf = Report._render_qweb_pdf(
    'installment_management.report_commission_records_list', comms.ids,
    data={'group_by_levels': LEVELS})[0]
assert pdf[:4] == b'%PDF', pdf[:20]
ok('it produces a real PDF file (%d KB) — wkhtmltopdf handles the batch' % (len(pdf) // 1024))

# ══════ 5. commission EXCEL ══════
wiz = env['commission.records.export.wizard'].create({
    'report_format': 'xlsx', 'source_type': 'all', 'state_filter': 'all',
    'project_ids': [(6, 0, (proj1 | proj2).ids)]})
res = wiz.action_export()
assert res['type'] == 'ir.actions.act_url' and 'download=true' in res['url']
raw = base64.b64decode(wiz.xlsx_file)
assert raw[:2] == b'PK', raw[:8]
assert wiz.xlsx_filename.endswith('.xlsx')
ok('the commission Excel download returns a real .xlsx (%d KB) named %s'
   % (len(raw) // 1024, wiz.xlsx_filename))

names = zipfile.ZipFile(io.BytesIO(raw)).namelist()
book = zipfile.ZipFile(io.BytesIO(raw)).read('xl/workbook.xml').decode()
assert 'Grouped' in book and 'All Records' in book, book
ok('the workbook has BOTH sheets: "Grouped" (mirrors the PDF, for reading) and '
   '"All Records" (flat, for pivoting)')

shared = ''
for n in names:
    if n.startswith('xl/sharedStrings'):
        shared = zipfile.ZipFile(io.BytesIO(raw)).read(n).decode()
assert 'EX Project One' in shared and 'EX Emp A' in shared, 'grouping labels missing'
assert 'Invoice No.' in shared
assert 'GRAND TOTAL' in shared
ok('the Excel really contains the band labels, the Invoice No. header and the '
   'GRAND TOTAL row — not an empty shell')

# ══════ 6. commission wizard filters actually filter ══════
wiz_one = env['commission.records.export.wizard'].create({
    'report_format': 'pdf', 'project_ids': [(6, 0, proj1.ids)]})
only1 = wiz_one._records()
assert only1 and all(r.project_id == proj1 for r in only1)
assert len(only1) < len(comms)
ok('filtering by one project narrows the export from %d to %d records'
   % (len(comms), len(only1)))

wiz_none = env['commission.records.export.wizard'].create({
    'report_format': 'pdf', 'employee_ids': [(6, 0, [])],
    'date_from': '2000-01-01', 'date_to': '2000-01-02'})
try:
    wiz_none.action_export()
    raise AssertionError('an empty selection should be reported, not exported')
except UserError as e:
    assert 'No commission records' in str(e), str(e)
ok('an empty selection gives a plain "No commission records match these filters" '
   'instead of an empty PDF')

wiz_bad = env['commission.records.export.wizard'].create({
    'report_format': 'pdf', 'group_project': False, 'group_product': False,
    'group_state': False, 'group_stream': False, 'group_designation': False,
    'group_employee': False})
try:
    wiz_bad.action_export()
    raise AssertionError('no grouping level should be refused')
except UserError as e:
    assert 'at least one grouping level' in str(e), str(e)
ok('unticking every grouping level is refused with a clear message')

# ══════ 7. investment plans: batch PDF ══════
inv_html = Report._render_qweb_html(
    'installment_management.report_investment_records_list', plans.ids,
    data={'group_by': 'project_id', 'show_funding': True})[0].decode()
assert 'Investment Plans' in inv_html
for plan in plans:
    assert plan.name in inv_html, plan.name
ok('the Investment Plans PDF lists ALL %d plans as rows in ONE document — this is '
   'the batch handling (one page per plan would be hundreds of pages)' % len(plans))

assert 'AC-' in inv_html and 'Gulshan' in inv_html and 'Journal' in inv_html
ok('with funding details ON the PDF carries the receipt journal, account number, '
   'holder and branch for each plan')

inv_html_safe = Report._render_qweb_html(
    'installment_management.report_investment_records_list', plans.ids,
    data={'group_by': 'project_id', 'show_funding': False})[0].decode()
assert 'AC-' not in inv_html_safe and 'Gulshan' not in inv_html_safe
for plan in plans:
    assert plan.name in inv_html_safe
ok('with funding details OFF the same PDF still lists every plan but carries no '
   'account numbers — a copy that can be shared more widely')

inv_pdf = Report._render_qweb_pdf(
    'installment_management.report_investment_records_list', plans.ids,
    data={'group_by': 'project_id'})[0]
assert inv_pdf[:4] == b'%PDF'
ok('the Investment Plans batch PDF is a real PDF file (%d KB)' % (len(inv_pdf) // 1024))

# ══════ 8. investment plans: Excel, both sheets ══════
iwiz = env['investment.records.export.wizard'].create({
    'report_format': 'xlsx', 'group_by': 'project_id', 'show_funding': True,
    'project_ids': [(6, 0, (proj1 | proj2).ids)]})
ires = iwiz.action_export()
assert ires['type'] == 'ir.actions.act_url'
iraw = base64.b64decode(iwiz.xlsx_file)
assert iraw[:2] == b'PK'
izip = zipfile.ZipFile(io.BytesIO(iraw))
ibook = izip.read('xl/workbook.xml').decode()
assert 'Investment Plans' in ibook and 'Royalty Schedules' in ibook, ibook
ok('the Investment Plans Excel has both sheets: "Investment Plans" and '
   '"Royalty Schedules" (every scheduled and paid royalty line)')

ishared = ''.join(izip.read(n).decode() for n in izip.namelist()
                  if n.startswith('xl/sharedStrings'))
for plan in plans:
    assert plan.name in ishared, plan.name
assert 'EX Investor' in ishared and '01711000000' in ishared
assert 'AC-' in ishared and 'Royalty Paid' in ishared and 'Referred By' in ishared
ok('the Excel carries each plan, the investor and their phone, the account '
   'numbers, Referred By and the royalty figures — the "details and information" asked for')

isafe = env['investment.records.export.wizard'].create({
    'report_format': 'xlsx', 'group_by': 'none', 'show_funding': False,
    'project_ids': [(6, 0, (proj1 | proj2).ids)]})
isafe.action_export()
sraw = base64.b64decode(isafe.xlsx_file)
szip = zipfile.ZipFile(io.BytesIO(sraw))
sshared = ''.join(szip.read(n).decode() for n in szip.namelist()
                  if n.startswith('xl/sharedStrings'))
assert 'AC-' not in sshared, 'funding details leaked into the "excluded" Excel'
assert plans[0].name in sshared
ok('unticking funding details really removes the account numbers from the Excel too, '
   'not just from the PDF')

# ══════ 9. list-view path: only the ticked rows ══════
two = plans[:2]
lwiz = env['investment.records.export.wizard'].with_context(
    default_use_selection=True, default_selected_ids=two.ids
).create({'report_format': 'pdf', 'use_selection': True,
          'selected_ids': [(6, 0, two.ids)]})
assert lwiz._records() == two
ok('launched from the list view it exports EXACTLY the %d ticked plans, ignoring '
   'the filters' % len(two))

binding = env.ref('installment_management.action_investment_records_export_from_list')
assert binding.binding_model_id.model == 'investment.record'
assert 'list' in (binding.binding_view_types or '')
ok('and it is wired into the investment list view\'s Action menu (binding_view_types=list)')

lempty = env['investment.records.export.wizard'].create({
    'report_format': 'pdf', 'use_selection': True})
try:
    lempty.action_export()
    raise AssertionError('empty selection should be refused')
except UserError as e:
    assert 'nothing was selected' in str(e), str(e)
ok('"only the plans I selected" with nothing selected explains itself instead of '
   'exporting the whole database')

# ══════ 9a. Customer ID in / Receipt out (owner request) ══════
# v72: the Customer ID printed everywhere is the A2Z (mother-software) one,
# not Odoo's own customer_code — the client was explicit about that.
partner.write({'maryland_customer_id': 'BX9TESTCID1'})
env['res.partner'].browse(partner.id).invalidate_recordset()
code = partner.maryland_customer_id
assert code, 'the fixture investor has no A2Z Customer ID'
inv_html_cols = Report._render_qweb_html(
    'installment_management.report_investment_records_list', plans.ids,
    data={'group_by': 'project_id', 'show_funding': True})[0].decode()
assert 'Customer ID' in inv_html_cols, 'Customer ID column missing from the PDF'
assert code in inv_html_cols, 'the Customer ID VALUE is not printed'
assert '<th>Receipt</th>' not in inv_html_cols, 'the Receipt column is still in the PDF'
ok('the Investment Plans PDF now shows Customer ID (%s) and no longer shows the '
   'Receipt column' % code)

cwiz = env['investment.records.export.wizard'].create({
    'report_format': 'xlsx', 'group_by': 'project_id', 'show_funding': True,
    'project_ids': [(6, 0, (proj1 | proj2).ids)]})
cwiz.action_export()
czip = zipfile.ZipFile(io.BytesIO(base64.b64decode(cwiz.xlsx_file)))
cstr = ''.join(czip.read(n).decode() for n in czip.namelist()
               if n.startswith('xl/sharedStrings'))
assert 'Customer ID' in cstr and code in cstr
assert 'Receipt / Journal Entry' not in cstr
ok('the Excel export matches: Customer ID present, Receipt column gone')

assert '<th>Start</th>' not in inv_html_cols and '<th>End</th>' not in inv_html_cols
ok('Start and End columns are gone from the batch PDF, as asked')

# ══════ 9c. list view + group-bys the owner asked for ══════
lst = env.ref('installment_management.view_investment_record_list').arch_db
for f in ('partner_maryland_customer_id', 'product_id', 'start_date', 'end_date'):
    assert f in lst, f
ok('the investment list carries the A2Z Customer ID, Product, Start and End')

srch = env.ref('installment_management.view_investment_record_search').arch_db
for gb in ('referrer_employee_id', 'product_id', 'partner_id', 'funding_status'):
    assert "'group_by': '%s'" % gb in srch, gb
ok('group-by is available for Referred By, Product, Customer and Funded/Not Funded')

rec = env['investment.record'].search([('partner_id', '=', partner.id)], limit=1)
assert rec.partner_maryland_customer_id == code, (rec.partner_maryland_customer_id, code)
found = env['investment.record'].search([('partner_maryland_customer_id', '=', code)])
assert rec in found
ok('Customer ID is stored on the plan, so plans can be searched and grouped by it')

# ══════ 9b. the PDF size guard (measured on live data: 2,198 records = 152 MB) ══════
CommWiz = env['commission.records.export.wizard']
# The limit lives on the model CLASS; a recordset attribute is read-only, so the
# temporary lowering has to go through type(). Restored in the finally block.
CommClass = type(CommWiz)
orig_limit = CommClass._PDF_RECORD_LIMIT
assert orig_limit == 1000, orig_limit
CommClass._PDF_RECORD_LIMIT = 5        # pretend the fixture is huge
try:
    small = CommWiz.create({'report_format': 'pdf',
                            'project_ids': [(6, 0, (proj1 | proj2).ids)]})
    try:
        small.action_export()
        raise AssertionError('the PDF size guard did not fire')
    except UserError as e:
        msg = str(e)
    assert 'too large to open' in msg and 'Excel' in msg, msg
    # ...and Excel is NOT capped: the same selection must still work.
    xl = CommWiz.create({'report_format': 'xlsx',
                         'project_ids': [(6, 0, (proj1 | proj2).ids)]})
    xl.action_export()
    assert base64.b64decode(xl.xlsx_file)[:2] == b'PK'
finally:
    CommClass._PDF_RECORD_LIMIT = orig_limit
ok('an oversized PDF request is REFUSED with a message pointing at Excel and the '
   'filters, and never silently truncated — while Excel handles the same selection fine')

InvWiz = env['investment.records.export.wizard']
InvClass = type(InvWiz)
orig_inv = InvClass._PDF_RECORD_LIMIT
assert orig_inv == 500, orig_inv
InvClass._PDF_RECORD_LIMIT = 2
try:
    big = InvWiz.create({'report_format': 'pdf',
                         'project_ids': [(6, 0, (proj1 | proj2).ids)]})
    try:
        big.action_export()
        raise AssertionError('the investment PDF size guard did not fire')
    except UserError as e:
        assert 'too large to open' in str(e), str(e)
finally:
    InvClass._PDF_RECORD_LIMIT = orig_inv
ok('the Investment Plans PDF has the same guard (capped at %d plans)' % orig_inv)

# ══════ 10. permissions ══════
def make_user(login, groups):
    return env['res.users'].sudo().create({
        'name': login, 'login': login,
        # v60: investment plans are "own documents only" unless this right
        # is ticked. These fixtures act on plans created by admin, and are
        # testing other features, so they get it explicitly.
        'group_ids': [(6, 0, [REF('base.group_user').id,
                              REF('installment_management.group_feature_investment_see_all').id]
                             + [REF(g).id for g in groups])]})

# a plain salesman: has the checkbox (it is default-granted) but NOT a manager tier
salesman = make_user('ex_salesman', (G_INV_USER, G_EXP_COMM, G_EXP_INV))
assert not salesman.has_group('base.group_system')
for model, wizvals in (('commission.records.export.wizard', {'report_format': 'pdf'}),
                       ('investment.records.export.wizard', {'report_format': 'pdf'})):
    try:
        env[model].with_user(salesman).create(wizvals).action_export()
        raise AssertionError('%s exported for a plain salesman!' % model)
    except AccessError as e:
        assert 'restricted to Sales' in str(e), str(e)
ok('a plain investment USER cannot download either list even with the right ticked — '
   'the Manager/Admin tier is still required (two conditions, not one)')

# a manager WITHOUT the right
mgr_no_right = make_user('ex_mgr_no_right', (G_INV_MGR,))
try:
    env['commission.records.export.wizard'].with_user(mgr_no_right).create(
        {'report_format': 'pdf'}).action_export()
    raise AssertionError('a manager without the right exported anyway')
except AccessError as e:
    assert 'Download: Commission Records' in str(e), str(e)
ok('a MANAGER with the download right removed is blocked, and the message names the '
   'exact checkbox to re-tick — this is the "particular permission" being removable')

# a manager WITH the right
# Deliberately NO accounting groups: a real Sales Manager has none, and both
# exports print journal/invoice names, so this is the case that used to crash.
mgr = make_user('ex_mgr', (G_INV_MGR, G_EXP_COMM, G_EXP_INV))
assert not mgr.has_group('account.group_account_invoice')
assert not env['account.journal'].with_user(mgr).has_access('read')
mgr_wiz = env['commission.records.export.wizard'].with_user(mgr).create(
    {'report_format': 'xlsx', 'project_ids': [(6, 0, (proj1 | proj2).ids)]})
mgr_res = mgr_wiz.action_export()
assert mgr_res['type'] == 'ir.actions.act_url'
assert base64.b64decode(mgr_wiz.xlsx_file)[:2] == b'PK'
ok('a Sales/Investment Manager holding the right downloads successfully — the gate '
   'lets the right people through')

mgr_iwiz = env['investment.records.export.wizard'].with_user(mgr).create(
    {'report_format': 'xlsx', 'project_ids': [(6, 0, (proj1 | proj2).ids)]})
mgr_iwiz.action_export()
assert base64.b64decode(mgr_iwiz.xlsx_file)[:2] == b'PK'
ok('the same manager downloads the Investment Plans Excel — with NO accounting '
   'rights at all, which is what a real Sales Manager has')

# No sudo anywhere: the journal / invoice names are an ACCOUNTING permission and
# stay one. Without it the export still works, minus those two columns.
izip2 = zipfile.ZipFile(io.BytesIO(base64.b64decode(mgr_iwiz.xlsx_file)))
istr2 = ''.join(izip2.read(n).decode() for n in izip2.namelist()
                if n.startswith('xl/sharedStrings'))
assert 'AC-' in istr2, 'the plan\'s own bank details should NOT need accounting rights'
assert 'no Accounting access' in istr2, 'missing the explanatory note'
assert bank_journal.name not in istr2, 'journal name leaked without accounting rights'
ok('the export omits the journal / receipt columns for that manager and says WHY '
   '("no Accounting access"), while the plan\'s own bank/MFS details — which are '
   'not accounting records — are still there')

mgr_html = env['ir.actions.report'].with_user(mgr)._render_qweb_html(
    'installment_management.report_investment_records_list', plans.ids,
    data={'group_by': 'project_id', 'show_funding': True})[0].decode()
assert 'AC-' in mgr_html and 'no Accounting access' in mgr_html
assert bank_journal.name not in mgr_html
mgr_chtml = env['ir.actions.report'].with_user(mgr)._render_qweb_html(
    'installment_management.report_commission_records_list', comms.ids,
    data={'group_by_levels': LEVELS})[0].decode()
assert 'Invoice No.' in mgr_chtml and 'no Accounting access' in mgr_chtml
ok('both PDFs render for that accounting-less manager, with the same explanatory note')

# Give that same manager Accounting > Billing and the columns fill in — no code
# change, exactly what "I will give it manually if needed" means.
mgr.sudo().write({'group_ids': [(4, REF('account.group_account_invoice').id)]})
mgr_html2 = env['ir.actions.report'].with_user(mgr)._render_qweb_html(
    'installment_management.report_investment_records_list', plans.ids,
    data={'group_by': 'project_id', 'show_funding': True})[0].decode()
assert bank_journal.name in mgr_html2, 'journal still missing after granting Accounting'
assert 'no Accounting access' not in mgr_html2
ok('granting that manager Accounting > Billing makes the Journal column appear and '
   'the note disappear — permission-driven, nothing hard-coded')

# the PDFs are gated server-side too, not only in the Print menu
for report_name in ('installment_management.report_commission_records_list',
                    'installment_management.report_investment_records_list'):
    try:
        env['ir.actions.report'].with_user(salesman)._render_qweb_html(
            report_name, comms.ids if 'commission' in report_name else plans.ids)
        raise AssertionError('%s rendered for a salesman' % report_name)
    except AccessError:
        pass
ok('hitting either report\'s /report/pdf/... URL directly raises AccessError for a '
   'salesman — a group_ids-only gate would NOT have stopped that')

# The menus are hidden without the right. Checked through Odoo's own visibility
# helper (_visible_menu_ids) rather than a plain search(), because a plain
# search on ir.ui.menu does not apply menu group filtering at all.
menu_comm = REF('installment_management.menu_commission_records_export')
menu_inv = REF('installment_management.menu_investment_records_export')
assert REF(G_EXP_COMM) in menu_comm.group_ids
assert REF(G_EXP_INV) in menu_inv.group_ids
ok('each new menu entry is tagged with its own download right')

visible_no = env['ir.ui.menu'].with_user(mgr_no_right)._visible_menu_ids()
assert menu_comm.id not in visible_no and menu_inv.id not in visible_no
ok('both menu entries are genuinely hidden from a manager without the right — no '
   'button that would only fail')

visible_yes = env['ir.ui.menu'].with_user(mgr)._visible_menu_ids()
assert menu_comm.id in visible_yes and menu_inv.id in visible_yes
ok('and both are visible to a manager who has it')

print()
print('=== BATCH EXPORTS (PDF + EXCEL): %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
