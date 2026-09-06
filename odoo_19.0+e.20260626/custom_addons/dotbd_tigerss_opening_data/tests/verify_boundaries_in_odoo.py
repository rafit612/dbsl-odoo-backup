from odoo import api
from odoo.exceptions import UserError
from unittest.mock import patch
from pathlib import Path
assert env.cr.dbname == 'tigerss_revision_verify_final'
admin = env.ref('base.user_admin')
normal = api.Environment(env.cr, admin.id, {'allowed_company_ids': env.company.ids})
Wizard = normal['tigerss.opening.import.wizard']
w = Wizard.create({'do_customers': False, 'do_vendors': False, 'do_inventory': False, 'do_opening_balances': False, 'do_banks': False})
view = Wizard.get_view(view_id=env.ref('dotbd_tigerss_opening_data.view_tigerss_opening_import_wizard_form').id, view_type='form')
assert 'action_undo' in view['arch'] and 'action_fetch' in view['arch']
w.action_fetch()
w.accept_source_warnings = True
w.action_import()
w.batch_id.action_undo()
assert w.batch_id.state == 'undone'
print('PASS non-superuser administrator fetch/import/undo and compiled form view.', flush=True)
# Source/options freshness guard.
w.action_fetch()
w.do_banks = True
try:
    w.action_import()
    raise AssertionError('Changed options accepted')
except UserError:
    pass
w.do_banks = False
w.accept_source_warnings = True
original = type(w)._source
with patch.object(type(w), '_source', lambda self: dict(original(self), sources={'changed': 'test'})):
    try:
        w.action_import()
        raise AssertionError('Changed sources accepted')
    except UserError:
        pass
print('PASS stale options and changed source guard.', flush=True)
# Real stock usage blocks undo, with all mutations rolled back by this shell.
batch = normal['tigerss.opening.import.batch'].search([('state','=','done')], order='id desc', limit=1)
products = normal['product.template'].browse(batch.item_ids.filtered(lambda i: i.kind=='product').mapped('res_id'))
q = normal['stock.quant'].search([('product_id.product_tmpl_id','in',products.ids),('quantity','>',0)],limit=1)
q.reserved_quantity = 1
try:
    batch.action_undo()
    raise AssertionError('Reserved stock undo accepted')
except UserError:
    pass
print('PASS reserved inventory prevents undo.', flush=True)
env.cr.rollback()
