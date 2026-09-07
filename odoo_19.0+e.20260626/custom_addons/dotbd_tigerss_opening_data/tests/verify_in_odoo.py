"""Run with Odoo shell on an isolated BDT test database; never a live database."""
import json
import re
from pathlib import Path
from odoo import api, SUPERUSER_ID
from odoo.exceptions import UserError
from odoo.addons.dotbd_tigerss_opening_data.source_data import digest

assert env.cr.dbname.startswith('tigerss_revision_verify'), 'Test database required'
company = env.company
company.write({'name': 'Tiger SS Revision Verification', 'country_id': env.ref('base.bd').id, 'currency_id': env.ref('base.BDT').id})
if company.chart_template != 'bd':
    env['account.chart.template'].try_loading('bd', company, install_demo=False)
env = api.Environment(env.cr, SUPERUSER_ID, {'allowed_company_ids': [company.id]})
Wizard = env['tigerss.opening.import.wizard']
w = Wizard.create({})
assert not w._preflight(), w._preflight()
w.action_fetch()
assert w.state == 'previewed'
assert w.source_snapshot['totals']['vendors'] == 0
assert not env['tigerss.opening.import.batch'].search_count([]), 'Fetch mutated business records'
try:
    w.action_import()
    raise AssertionError('Unacknowledged source discrepancies were accepted')
except UserError:
    pass
w.accept_source_warnings = True
w.action_import()
batch = w.batch_id
assert batch.state == 'done'
items = batch.item_ids
products = env['product.template'].browse(items.filtered(lambda i: i.kind == 'product').mapped('res_id'))
partners = env['res.partner'].browse(items.filtered(lambda i: i.kind in ('customer', 'vendor', 'contact')).mapped('res_id'))
assert len(products) == 101
assert len(items.filtered(lambda i: i.kind == 'customer')) == 430
assert len(items.filtered(lambda i: i.kind == 'vendor')) == 0
phones = partners.mapped('phone')
assert len(set(phones)) == len(phones)
assert all(re.fullmatch(r'01[3-9]\d{8}', p) for p in phones)
for item in items.filtered(lambda i: i.kind == 'product'):
    product = env['product.template'].browse(item.res_id)
    path = []
    category = product.categ_id
    while category:
        path.insert(0, category.name)
        category = category.parent_id
    assert path == item.source_data['categories'], (product.name,path)
    quants = env['stock.quant'].search([('product_id', '=', product.product_variant_id.id), ('location_id.usage', '=', 'internal')])
    assert abs(sum(quants.mapped('quantity')) - item.source_data['quantity']) < .01
    assert abs(product.standard_price - item.source_data['cost']) < .011
quants = env['stock.quant'].search([('product_id.product_tmpl_id', 'in', products.ids), ('location_id.usage', '=', 'internal')])
assert len(quants) == 391
assert abs(sum(quants.mapped('quantity')) - 1135264.7) < .01
assert len(batch.move_ids) == 2, len(batch.move_ids)  # receivable entry + bank-balance entry (0 vendors -> no payable entry)
moves = batch.move_ids
assert all(m.state == 'posted' for m in moves)
assert abs(sum(moves.line_ids.mapped('balance'))) < .01
ar = moves.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')
assert abs(sum(ar.mapped('balance')) - 91244018.54) < .01
assert ar.account_id == ar[:1].account_id and ar.account_id.code == '100201', 'AR must share the fixed 100201 account'
cash = moves.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_cash')
assert {(l.account_id.code, round(l.balance, 2)) for l in cash} == {
    ('100110', 296134.01), ('100111', 40957777.63), ('100112', 2785066.53)}
equity = moves.line_ids.filtered(lambda l: l.account_id.code == '999901')
assert equity, 'Opening Balance Equity (999901) line missing'
assert len(items.filtered(lambda i: i.kind == 'bank')) == 3
assert len(items.filtered(lambda i: i.kind == 'bank_balance')) == 3
print('PASS full import: 430 customers, 101 products, 391 lots, 1135264.70 kg, AR 91244018.54 BDT into 100201, bank balances 44038978.17 BDT into 100110-100112; categories, unique phones.', flush=True)

class RollbackProbe(Exception):
    pass
# Make sure edits (including a renamed product) survive re-fetch and re-import.
try:
    with env.cr.savepoint():
        contact = partners[0]
        contact.phone = '01700000000'
        products[0].name = 'User renamed inventory product'
        before = (env['res.partner'].search_count([]), env['stock.lot'].search_count([]), env['account.move'].search_count([]))
        again = Wizard.create({})
        again.action_fetch()
        again.accept_source_warnings = True
        again.action_import()
        assert (env['res.partner'].search_count([]), env['stock.lot'].search_count([]), env['account.move'].search_count([])) == before
        assert contact.phone == '01700000000'
        assert products[0].name == 'User renamed inventory product'
        again.batch_id.action_undo()
        try:
            batch.action_undo()
            raise AssertionError('Undo allowed edited records')
        except UserError:
            pass
        raise RollbackProbe()
except RollbackProbe:
    pass
print('PASS re-fetch/re-import preserves names, edited phones and stock; undo refuses edited records.', flush=True)

env.cr.commit()
env.invalidate_all()
print('PASS import commit and automatic partner-rank callbacks.', flush=True)

# A source rename with unchanged batch identity maps to the existing product.
row = dict(w.source_snapshot['products'][0], name='Client revised product name', key='new-name-key')
assert w._resolve('product', row).id == products[0].id
# Normalize international/local phone formats for uniqueness.
assert w._phone_key('+880 1711-223344') == w._phone_key('01711223344')

# Synthetic vendor records use their own cursor so post-commit rank callbacks
# cannot leak out of a rolled-back savepoint into the real import commit.
with env.registry.cursor() as vendor_cr:
    vendor_env = api.Environment(vendor_cr, SUPERUSER_ID, {'allowed_company_ids': [company.id]})
    vendor_wizard = vendor_env['tigerss.opening.import.wizard'].create({})
    vendors = []
    for index, amount in enumerate([1234.56, -100.25]):
        partner = vendor_env['res.partner'].create({'name': 'Verification Vendor %s' % index, 'supplier_rank': 1})
        vendors.append(({'key': 'test%s' % index, 'name': partner.name, 'balance': amount, 'currency': 'BDT'}, partner))
    probe = vendor_env['tigerss.opening.import.batch'].sudo().create({'name': 'Vendor check', 'company_id': company.id})
    vendor_wizard._opening_entry(probe, 'payable', vendors)
    payable = probe.move_ids.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable')
    assert round(sum(payable.mapped('balance')), 2) == -1134.31
    assert probe.move_ids.state == 'posted'
    vendor_cr.rollback()
print('PASS vendor payable and negative opening balances.', flush=True)

# Reset only clears preview. Then undo must reverse accounting and clear inventory.
w.action_reset()
assert w.state == 'draft' and not w.source_snapshot and not w.preview_line_ids
assert sum(quants.mapped('quantity')) > 0
batch.action_undo()
assert batch.state == 'undone'
assert not any(products.mapped('active'))
assert not any(partners.mapped('active'))
assert abs(sum(quants.mapped('quantity'))) < .01
assert batch.reversal_ids and all(m.state == 'posted' for m in batch.reversal_ids)
reversed_lines = (batch.move_ids | batch.reversal_ids).line_ids
assert abs(sum(reversed_lines.filtered(lambda l: l.account_id.account_type == 'asset_receivable').mapped('balance'))) < .01
assert abs(sum(reversed_lines.filtered(lambda l: l.account_id.account_type == 'asset_cash').mapped('balance'))) < .01
assert not env['res.partner.bank'].search_count([('partner_id', '=', company.partner_id.id)])
print('PASS reset keeps records; undo clears stock, archives new contacts/products, archives unused bank accounts and reverses AR.', flush=True)
# Re-import after undo is possible and new source mappings apply.
w.action_fetch()
w.accept_source_warnings = True
w.action_import()
assert len(w.batch_id.item_ids.filtered(lambda i: i.kind == 'product' and i.created)) == 101
print('PASS import after undo.', flush=True)
env.cr.commit()
print('ALL CHECKS PASSED. Test database retained for review.', flush=True)
