# Delete every done Receipt and Delivery (and their stock moves) of the test database, keeping Internal Transfers.
# Client request 2026-11-16. Run in an odoo shell (Odoo.sh: Shell tab -> `odoo-bin shell < this file`).
#
# It refuses to delete unless, for every product / lot / location, what the receipts brought in equals what the
# deliveries took out: then the stock on hand does not change and nothing has to be recounted.
# DRY_RUN = True only reports. Set it to False to delete; it commits only when everything went through.
DRY_RUN = True

from collections import defaultdict

Picking = env['stock.picking'].sudo()
# only finished ones: an open delivery still belongs to its sales order
pickings = Picking.search([('picking_type_code', 'in', ('incoming', 'outgoing')), ('state', 'in', ('done', 'cancel'))])
open_ones = Picking.search([('picking_type_code', 'in', ('incoming', 'outgoing')), ('state', 'not in', ('done', 'cancel'))])
moves = pickings.move_ids
lines = moves.move_line_ids
print('Transfers to delete (%s):' % len(pickings))
for p in pickings.sorted('name'):
    print('  %-20s %-9s %-10s %s' % (p.name, p.picking_type_code, p.state, p.origin or ''))
if open_ones:
    print('NOT touched, still open:', open_ones.mapped('name'))

# 1. stock must net to zero, else deleting them would leave quants that no move explains
net = defaultdict(float)
for ml in lines.filtered(lambda l: l.state == 'done'):
    key = (ml.product_id, ml.lot_id)
    net[key + (ml.location_dest_id,)] += ml.quantity_product_uom
    net[key + (ml.location_id,)] -= ml.quantity_product_uom
unbalanced = {k: v for k, v in net.items() if abs(v) > 0.0001}
for (product, lot, location), qty in unbalanced.items():
    print('  NOT BALANCED: %s / %s / %s: %+.2f kg' % (product.display_name, lot.name or '-', location.complete_name, qty))

# 2. what else is tied to them
valuation = moves.account_move_id if 'account_move_id' in moves._fields else env['account.move']
backorders_kept = Picking.search([('backorder_id', 'in', pickings.ids), ('id', 'not in', pickings.ids)])
returns_kept = Picking.search([('return_id', 'in', pickings.ids), ('id', 'not in', pickings.ids)])
print('Stock moves %s, move lines %s, valuation journal entries %s' % (len(moves), len(lines), len(valuation)))
print('Other transfers pointing at them (kept):', (backorders_kept | returns_kept).mapped('name') or 'none')
orders = moves.sale_line_id.order_id.mapped('name')
if 'purchase_line_id' in moves._fields:
    orders += moves.purchase_line_id.order_id.mapped('name')
print('Orders whose delivered / received quantity is recomputed:', orders or 'none')

if unbalanced:
    print('STOPPED: receipts and deliveries do not cancel out; deleting them would change the stock. Nothing done.')
elif DRY_RUN:
    print('DRY RUN: nothing deleted. Set DRY_RUN = False to delete.')
else:
    sale_lines = moves.sale_line_id
    purchase_lines = moves.purchase_line_id if 'purchase_line_id' in moves._fields else env['purchase.order.line']
    if valuation:
        posted = valuation.filtered(lambda m: m.state == 'posted')
        posted.button_draft()
        valuation.with_context(force_delete=True).unlink()
    cr = env.cr
    cr.execute('DELETE FROM stock_move_line WHERE id IN %s', [tuple(lines.ids) or (0,)])
    cr.execute('DELETE FROM stock_move WHERE id IN %s', [tuple(moves.ids) or (0,)])
    cr.execute('DELETE FROM mail_message WHERE model = %s AND res_id IN %s', ['stock.picking', tuple(pickings.ids)])
    cr.execute('DELETE FROM stock_picking WHERE id IN %s', [tuple(pickings.ids)])
    env.invalidate_all()
    env.registry.clear_cache()
    for line in sale_lines.exists():
        env.add_to_compute(line._fields['qty_delivered'], line)
    for line in purchase_lines.exists():
        env.add_to_compute(line._fields['qty_received'], line)
    env.flush_all()
    left = Picking.search_count([('picking_type_code', 'in', ('incoming', 'outgoing'))])
    print('Deleted %s transfers. Receipts and deliveries left (open ones): %s. Internal transfers kept: %s.' % (
        len(pickings), left, Picking.search_count([('picking_type_code', '=', 'internal')])))
    env.cr.commit()
    print('COMMITTED')
