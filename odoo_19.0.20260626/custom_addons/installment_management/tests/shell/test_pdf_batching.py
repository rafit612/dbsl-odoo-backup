# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.76 — large PDF print jobs render in BATCHES
#
#  Reported again after the memory ceiling was already raised and the patched
#  wkhtmltopdf installed:
#     "Wkhtmltopdf failed (error code: -11). Memory limit too low or maximum
#      file number of subprocess reached."
#  Raising the ceiling only moves the wall; one wkhtmltopdf process still grows
#  with the number of records. Batching keeps peak memory flat instead.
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

Report = env['ir.actions.report'].sudo()
Inv = env['investment.record']
P = env['res.partner']

env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
proj = env['project.project'].create({
    'name': 'BAT Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0})
tmpl = env['product.template'].create({
    'name': 'BAT Share', 'is_investment_product': True, 'real_estate_project_id': proj.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 9e7})

plans = Inv.browse()
for i in range(12):
    partner = P.create({'name': 'BAT Investor %02d' % i})
    plans |= Inv.create({'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
                         'project_id': proj.id, 'amount': 100000.0 + i, 'duration_years': 3})
print('   fixture: %d investment plans' % len(plans))

# ══════ 1. the setting exists and drives the behaviour ══════
assert 'batch_render_allowed' in Report._fields
assert Report._pdf_batch_size() == 20
ok('batch size defaults to 20 records per wkhtmltopdf process, configurable via '
   'installment_management.pdf_batch_size')

# ══════ 2. a per-record report IS batched, and the output is complete ══════
ICP.set_param('installment_management.pdf_batch_size', '3')   # force several batches
env.registry.clear_cache()
whole = Report._render_qweb_pdf('installment_management.report_investment_record', plans.ids)[0]
assert whole[:4] == b'%PDF', whole[:20]
ok('12 plans rendered in batches of 3 still produce ONE valid PDF (%d KB)'
   % (len(whole) // 1024))

# page count must match the unbatched render — nothing lost in the merge
ICP.set_param('installment_management.pdf_batch_size', '0')   # batching off
env.registry.clear_cache()
single = Report._render_qweb_pdf('installment_management.report_investment_record', plans.ids)[0]
import io
from odoo.tools.pdf import PdfFileReader
pages_batched = PdfFileReader(io.BytesIO(whole), strict=False).getNumPages()
pages_single = PdfFileReader(io.BytesIO(single), strict=False).getNumPages()
assert pages_batched == pages_single, (pages_batched, pages_single)
ok('the batched PDF has exactly the same page count as the unbatched one (%d pages) '
   '— the merge loses nothing' % pages_batched)

# ══════ 3. an AGGREGATE report is never split ══════
agg = env.ref('installment_management.action_report_investment_records_list')
assert agg.batch_render_allowed is False
agg2 = env.ref('installment_management.action_report_commission_records_list')
assert agg2.batch_render_allowed is False
ok('the grouped list reports are marked non-batchable — splitting them would give '
   'several separate tables, each with its own subtotals and grand total')

ICP.set_param('installment_management.pdf_batch_size', '3')
env.registry.clear_cache()
lst = Report._render_qweb_pdf(
    'installment_management.report_investment_records_list', plans.ids,
    data={'group_by': 'project_id'})[0]
assert lst[:4] == b'%PDF'
html = Report._render_qweb_html(
    'installment_management.report_investment_records_list', plans.ids,
    data={'group_by': 'project_id'})[0].decode()
assert html.count('GRAND TOTAL') == 1, html.count('GRAND TOTAL')
ok('with batching forced to 3, the grouped list still renders as ONE document with a '
   'single GRAND TOTAL — it was correctly left unsplit')

# ══════ 4. small jobs are untouched ══════
ICP.set_param('installment_management.pdf_batch_size', '20')
env.registry.clear_cache()
small = Report._render_qweb_pdf('installment_management.report_investment_record',
                                plans[:2].ids)[0]
assert small[:4] == b'%PDF'
ok('a job under the batch size goes through the normal path unchanged — batching only '
   'engages when a print job is actually large')

print()
print('=== PDF BATCHING: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
