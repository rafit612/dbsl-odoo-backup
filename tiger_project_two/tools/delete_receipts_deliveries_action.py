# Body of a temporary server action (Python code, model stock.picking) run over the API on the client's TEST
# database (2026-11-16): delete every finished Receipt and Delivery, keep Internal Transfers, and give each
# product / lot / location back the stock it had before them. DRY = True only reports.
DRY = True
TYPES = ('incoming', 'outgoing')  # picking_type_code values to delete

pickings = env['stock.picking'].sudo().search([('picking_type_code', 'in', TYPES),
                                                ('state', 'in', ('done', 'cancel'))])
moves = pickings.move_ids
lines = moves.move_line_ids
report = ['Transfers: %s (%s)' % (len(pickings), ', '.join(sorted(pickings.mapped('name')))),
          'Moves %s, lines %s' % (len(moves), len(lines))]
if lines.filtered(lambda l: l.package_id or l.result_package_id or l.owner_id):
    raise UserError('Some lines use packages or owners: stopped, nothing done.')
net = {}
for ml in lines.filtered(lambda l: l.state == 'done'):
    for loc, sign in ((ml.location_dest_id, 1.0), (ml.location_id, -1.0)):
        key = (ml.product_id.id, ml.lot_id.id or False, loc.id)
        net[key] = net.get(key, 0.0) + sign * ml.quantity_product_uom
fixes = []
for (product_id, lot_id, location_id), qty in net.items():
    if abs(qty) < 0.0001:
        continue
    product = env['product.product'].browse(product_id)
    lot = env['stock.lot'].browse(lot_id) if lot_id else env['stock.lot']
    location = env['stock.location'].browse(location_id)
    quant = env['stock.quant'].sudo().search([('product_id', '=', product_id), ('lot_id', '=', lot_id),
                                              ('location_id', '=', location_id), ('package_id', '=', False),
                                              ('owner_id', '=', False)], limit=1)
    fixes.append((product, lot, location, qty))
    report.append('Stock back: %s / %s / %s: %s -> %s kg' % (
        product.display_name, lot.name or '-', location.complete_name, quant.quantity, quant.quantity - qty))
sale_lines = moves.sale_line_id
if not DRY:
    for product, lot, location, qty in fixes:  # Odoo's own stock update: creates the stock line when it is gone
        env['stock.quant'].sudo()._update_available_quantity(product, location, -qty, lot_id=lot or None)
    if lines:
        env.cr.execute('DELETE FROM stock_move_line WHERE id IN %s', [tuple(lines.ids)])
    if moves:
        env.cr.execute('DELETE FROM stock_move WHERE id IN %s', [tuple(moves.ids)])
    if pickings:
        env.cr.execute('DELETE FROM mail_message WHERE model = %s AND res_id IN %s', ['stock.picking', tuple(pickings.ids)])
        env.cr.execute('DELETE FROM stock_picking WHERE id IN %s', [tuple(pickings.ids)])
    env.cr.execute('DELETE FROM stock_quant WHERE quantity = 0 AND reserved_quantity = 0')
    env.invalidate_all()
    if sale_lines.exists():
        env.add_to_compute(env['sale.order.line']._fields['qty_delivered'], sale_lines.exists())
    env.flush_all()
    report.append('DELETED. Receipts/deliveries left: %s, internal transfers left: %s' % (
        env['stock.picking'].search_count([('picking_type_code', 'in', ('incoming', 'outgoing'))]),
        env['stock.picking'].search_count([('picking_type_code', '=', 'internal')])))
else:
    report.append('DRY RUN: nothing changed')
action = {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {'message': '\n'.join(report)}}
