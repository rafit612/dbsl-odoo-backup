"""Seed for parts 12-14: a West Coast warehouse; admin sees warehouses and
analytic accounting."""
from rpc_helpers import kw

west = kw('stock.warehouse', 'search', [[('code', '=', 'WWH')]])
if not west:
    kw('stock.warehouse', 'create', [{'name': 'West Coast WH', 'code': 'WWH'}])
for xmlid in ('stock.group_stock_multi_warehouses', 'stock.group_stock_multi_locations',
              'analytic.group_analytic_accounting', 'account.group_delivery_invoice_address'):
    module, name = xmlid.split('.')
    gid = kw('ir.model.data', 'check_object_reference', [module, name])[1]
    kw('res.users', 'write', [[2], {'group_ids': [(4, gid)]}])
print('seeded', kw('stock.warehouse', 'search_read', [[]], fields=['name']))
