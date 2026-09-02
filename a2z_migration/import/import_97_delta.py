# -*- coding: utf-8 -*-
"""
Step 97 — everything the business entered after the dump was taken

The dump is dated 31 August 2026 and A2Z kept trading. Reading the live
application on 1 September found records that exist there and in neither the
dump nor Odoo:

    2 customers, 2 agents, 2 plots, 2 flats
    73 journal vouchers, 150 lines, BDT 48,883,708 — all balanced

They were harvested from the application's own screens (see
`webexport/README.md`) because there is no second dump. This step loads them.

The vouchers are created **draft**, exactly like the 48,553 legacy entries
already in Odoo: the migration's rule is that a legacy GL entry describing
money which an Odoo invoice also describes stays unposted, and these follow it.
The collection money inside them is applied to the schedule separately by step
98, which is what makes it reach the posted books.

**This step is a stopgap, not the answer.** Screen-scraping a one-day delta
proves the shape of the problem; the real cutover needs a fresh dump taken at
the moment of switchover. Say so to whoever plans the go-live.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean, as_float, as_date  # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True))

Partner = env['res.partner'].sudo()
Employee = env['hr.employee'].sudo()
Tmpl = env['product.template'].sudo()
Move = env['account.move'].sudo()
Account = env['account.account'].sudo()
Journal = env['account.journal'].sudo()
IMD = env['ir.model.data'].sudo()
company = env.company

made = defaultdict(int)


def upsert(key, model, vals):
    """Create once, keyed the same way every other step keys its records."""
    found = IMD.search([('module', '=', 'a2z'), ('name', '=', key),
                        ('model', '=', model)], limit=1)
    if found:
        rec = env[model].sudo().browse(found.res_id)
        if rec.exists():
            return rec, False
    rec = env[model].sudo().create(vals)
    IMD.create({'module': 'a2z', 'name': key, 'model': model, 'res_id': rec.id})
    return rec, True


# ── customers ────────────────────────────────────────────────────────────
for row in load('delta_customers', bizid=''):
    code = clean(row.get('Customer No'))
    if not code:
        continue
    if Partner.search_count([('maryland_customer_id', '=', code)]):
        continue
    _, new = upsert('cus_%s' % code, 'res.partner', {
        'name': clean(row.get('Name')) or code,
        'maryland_customer_id': code,
        'street': clean(row.get('Address')) or False,
        'phone': clean(row.get('Mobile')) or False,
        'company_type': 'person',
    })
    made['customers'] += new
    print('customer %s %s' % (code, 'created' if new else 'already there'))

# ── agents ───────────────────────────────────────────────────────────────
Job = env['hr.job'].sudo()
for row in load('delta_agents', bizid=''):
    code = clean(row.get('Agent No'))
    if not code:
        continue
    if Employee.search_count([('legacy_agent_code', '=', code)]):
        continue
    title = clean(row.get('Designation'))
    job = Job.search([('name', '=', title)], limit=1) if title else Job.browse()
    if title and not job:
        job = Job.create({'name': title})
    _, new = upsert('agent_%s' % code.replace('-', '_'), 'hr.employee', {
        'name': clean(row.get('Name')) or code,
        'legacy_agent_code': code,
        'work_phone': clean(row.get('Mobile')) or False,
        'job_id': job.id if job else False,
        'company_id': company.id,
    })
    made['agents'] += new
    print('agent %s %s' % (code, 'created' if new else 'already there'))

# ── plots and flats ──────────────────────────────────────────────────────
project = env['project.project'].sudo().search(
    [('is_real_estate', '=', True)], order='id', limit=1)


def make_product(code, name, price, kind):
    if Tmpl.search_count([('default_code', '=', code)]):
        return False
    vals = {
        'name': name or code,
        'default_code': code,
        'list_price': price or 0.0,
        'type': 'consu',
        'is_storable': True,
        'sale_ok': True,
        'purchase_ok': False,
        # Step 06 sets both of these on every plot and flat. Leaving them off
        # makes the product invisible to the installment plan's product picker,
        # which is the whole reason it exists.
        'is_installment_product': True,
        'real_estate_type': 'flat' if kind == 'flat' else 'residential_plot',
    }
    if project:
        vals['real_estate_project_id'] = project.id
    _, new = upsert('item_%s' % code.replace('-', '_'), 'product.template', vals)
    print('%s %s %s' % (kind, code, 'created' if new else 'already there'))
    return new


for row in load('delta_plots', bizid=''):
    made['plots'] += bool(make_product(
        clean(row.get('Item Code')), clean(row.get('Description')),
        as_float(row.get('Sales Price')), 'plot'))

for row in load('delta_flats', bizid=''):
    code = clean(row.get('xflatcode'))
    name = '%s, Level %s, Unit %s' % (clean(row.get('xbuilding')),
                                      clean(row.get('xflat_level')),
                                      clean(row.get('xflat_unit')))
    made['flats'] += bool(make_product(code, name, as_float(row.get('xrate')), 'flat'))

# ── the 73 journal vouchers ──────────────────────────────────────────────
acc_by_code = {}
for acc in Account.search([]):
    code = acc.with_company(company).code
    if code:
        acc_by_code[code] = acc.id

lines_by_voucher = defaultdict(list)
missing_acc = defaultdict(int)
for row in load('delta__voucher_lines', bizid=''):
    voucher = clean(row.get('voucher'))
    code = clean(row.get('account')).replace('-', '.')
    acc_id = acc_by_code.get(code)
    if not acc_id:
        missing_acc[code] += 1
        continue
    lines_by_voucher[voucher].append({
        'account_id': acc_id,
        'name': (clean(row.get('sub_desc')) or clean(row.get('account_desc')))[:120] or '/',
        'debit': as_float(row.get('debit')),
        'credit': as_float(row.get('credit')),
    })
if missing_acc:
    print('account codes not in Odoo: %s' % dict(missing_acc))

# The same doctype -> journal CODE map step 11 uses. Keying on the journal
# NAME instead looks like it works and silently does not: every unmatched
# voucher lands in whichever A2Z journal sorts first, which is how 24 payment
# vouchers ended up in Booking Extend.
DOC_TO_CODE = {
    'Sales Voucher': 'A2ZSA', 'Installment Collection': 'A2ZIC',
    'Payment Voucher': 'A2ZPV', 'Clearing Cheque': 'A2ZCC',
    'Down Payment Voucher': 'A2ZDP', 'Booking Payment': 'A2ZBP',
    'Booking Payment Extend Voucher': 'A2ZBE', 'Receipt Voucher': 'A2ZRC',
    'GL Voucher': 'A2ZGL', 'GL Single Entry': 'A2ZGL',
}
fallback = Journal.search([('code', '=', 'A2ZGL')], limit=1)
by_doctype = {}
for doc, code in DOC_TO_CODE.items():
    journal = Journal.search([('code', '=', code)], limit=1)
    if journal:
        by_doctype[doc] = journal

created = skipped = unbalanced = 0
for row in load('delta__voucher_headers', bizid=''):
    voucher = clean(row.get('voucher'))
    key = 'move_%s' % voucher
    if IMD.search_count([('module', '=', 'a2z'), ('model', '=', 'account.move'),
                         ('name', '=', key)]):
        skipped += 1
        continue
    lines = lines_by_voucher.get(voucher)
    if not lines:
        continue
    dr = sum(l['debit'] for l in lines)
    cr = sum(l['credit'] for l in lines)
    if abs(dr - cr) >= 0.02:
        unbalanced += 1
        print('   %s unbalanced dr %.2f cr %.2f — skipped' % (voucher, dr, cr))
        continue
    # the live list prints dd-mm-yyyy; as_date wants yyyy-mm-dd
    raw = clean(row.get('date'))
    parts = raw.split('-')
    date = '%s-%s-%s' % (parts[2], parts[1], parts[0]) if len(parts) == 3 else False
    journal = by_doctype.get(clean(row.get('doctype'))) or fallback
    move = Move.create({
        'journal_id': journal.id,
        'date': as_date(date) or '2026-08-31',
        'ref': ('%s %s' % (voucher, clean(row.get('narration'))))[:180],
        'move_type': 'entry',
        'company_id': company.id,
        'line_ids': [(0, 0, l) for l in lines],
    })
    IMD.create({'module': 'a2z', 'name': key, 'model': 'account.move',
                'res_id': move.id})
    created += 1

print('')
for what in ('customers', 'agents', 'plots', 'flats'):
    print('%-22s %s' % (what, made[what]))
print('%-22s %s created, %s already present, %s unbalanced'
      % ('journal vouchers', created, skipped, unbalanced))
print('all vouchers are DRAFT, like the rest of the legacy history')

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
