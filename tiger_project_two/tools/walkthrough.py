"""Replays addons/dotbd_metal_trade/HOW_TO_USE.md on a fresh database and checks every number the guide quotes.

Run (the DB must have dotbd_metal_trade installed and nothing else created):
    cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
    ../venv/bin/python -m odoo shell -c ../odoo.conf -d tiger2_walk --db_port=5433 --db-filter=tiger2_walk \
        --addons-path=/home/odoo-dbsl/Downloads/odoo/tiger_project_two/addons,./odoo/addons --no-http \
        < /home/odoo-dbsl/Downloads/odoo/tiger_project_two/tools/walkthrough.py

The script commits at the end, so the database shows the finished scenario for manual browsing.
"""
from datetime import timedelta

from odoo import Command, fields

RESULTS = []
env = env(context=dict(env.context, skip_sms=False))


def check(step, label, actual, expected, places=2):
    ok = round(actual, places) == round(expected, places) if isinstance(expected, float) else actual == expected
    RESULTS.append(ok)
    print('%s  %-8s %s: %r (expected %r)' % ('PASS' if ok else 'FAIL', step, label, actual, expected))


def validate(picking, done=None, counts=None, backorder=True):
    """What the store user does: set Quantity (and Coil/Piece Qty) on each line, click Validate.
    done / counts are keyed by move (a product can be on two lines: coils and pieces)."""
    picking.action_assign()
    moves = picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
    for move in moves:
        if done and move in done:
            move.quantity = done[move]
        elif picking.picking_type_code == 'incoming' or not move.quantity:
            move.quantity = move.product_uom_qty
        if counts and move in counts:
            move.move_line_ids[:1].mt_count_qty = counts[move]
    moves.picked = True
    result = picking.button_validate()
    # the guide is asked which coil goes out when the order did not say -> it presses Skip
    if isinstance(result, dict) and result.get('res_model') == 'metal.lot.choice':
        result = env['metal.lot.choice'].with_context(result['context']).create({}).action_skip()
    # Enterprise/SMS installs ask once "send an SMS to the customer?" -> the guide clicks "Disable SMS"
    if isinstance(result, dict) and result.get('res_model') == 'confirm.stock.sms':
        result = env['confirm.stock.sms'].with_context(result['context']).create({
            'pick_ids': [Command.set(picking.ids)]}).dont_send_sms()
    if isinstance(result, dict) and result.get('res_model') == 'stock.backorder.confirmation':
        wizard = env['stock.backorder.confirmation'].with_context(result['context']).create({})
        wizard.process() if backorder else wizard.process_cancel_backorder()
    if picking.state != 'done':
        raise AssertionError('%s was not validated (state %s, popup %s)' % (
            picking.name, picking.state, isinstance(result, dict) and result.get('res_model')))
    return picking


def return_goods(picking, form, qty):
    wizard = env['stock.return.picking'].with_context(active_id=picking.id, active_ids=picking.ids,
                                                      active_model='stock.picking').create({})
    for line in wizard.product_return_moves:
        line.quantity = qty if line.move_id.mt_count_uom_id == form else 0.0
    returned = env['stock.picking'].browse(wizard.action_create_returns()['res_id'])
    validate(returned)
    return returned


def forms(product, warehouse, measure):
    env['metal.stock.form.report'].invalidate_model()  # rows are numbered on the fly: never reuse cached rows
    rows = env['metal.stock.form.report'].search([('product_id', '=', product.id), ('warehouse_id', '=', warehouse.id)])
    return {row.count_uom_id.name or 'loose': round(row[measure], 2) for row in rows if round(row[measure], 2)}


company = env.company
kg = env.ref('uom.product_uom_kgm')
mother_uom = env.ref('dotbd_metal_trade.uom_mother_coil')
coil_uom = env.ref('dotbd_metal_trade.uom_coil')
piece_uom = env.ref('dotbd_metal_trade.uom_piece')

# ---------------------------------------------------------------- Part 1: setup and access
check('1.1', 'lots enabled', env.user.has_group('stock.group_production_lot'), True)
check('1.1', 'multi-warehouse enabled', env.user.has_group('stock.group_stock_multi_warehouses'), True)
check('1.1', 'admin has every Metal Trade feature', all(env.user.has_group('dotbd_metal_trade.%s' % g) for g in (
    'group_lc_manager', 'group_process_user', 'group_sales_kiosk', 'group_stock_kiosk', 'group_customer_due',
    'group_source_stock', 'group_return_adjust', 'group_match_delivered', 'group_count_adjustment')), True)
wh = env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
mh = env['stock.warehouse'].create({'name': 'MH Store', 'code': 'MH'})
check('1.2', 'second warehouse code', mh.code, 'MH')

# ---------------------------------------------------------------- Part 2: products with forms
category = env['product.category'].create({'name': 'Metal Sheets', 'property_cost_method': 'average'})


def product(name, form_list, price):
    return env['product.product'].create({
        'name': name, 'type': 'consu', 'is_storable': True, 'tracking': 'lot', 'categ_id': category.id,
        'uom_id': kg.id, 'list_price': price, 'invoice_policy': 'delivery',
        'mt_form_ids': [Command.create({'count_uom_id': uom.id, 'weight': weight, 'sequence': index})
                        for index, (uom, weight) in enumerate(form_list)]})


alu = product('Aluminium Sheet 1.2 mm', [(mother_uom, 1000.0), (coil_uom, 82.5), (piece_uom, 5.0)], 330.0)
sheet = product('Mirror 1.20-4F-304-SS Sheet', [(piece_uom, 5.0), (coil_uom, 100.0)], 370.0)
check('2.1', 'aluminium forms', alu.product_tmpl_id.mt_form_ids.mapped('count_uom_id.name'), ['Mother Coil', 'Coil', 'Piece'])

# ---------------------------------------------------------------- Part 3: LC and purchase
vendor = env['res.partner'].create({'name': 'Shanghai Metals Co.', 'is_company': True})
lc = env['metal.lc'].create({'name': 'LC-0425-001', 'partner_id': vendor.id, 'amount': 705000.0})
po = env['purchase.order'].create({
    'partner_id': vendor.id, 'mt_lc_id': lc.id,
    'order_line': [
        Command.create({'product_id': alu.id, 'mt_count_qty': 2, 'product_qty': 2000.0, 'price_unit': 300.0}),
        Command.create({'product_id': sheet.id, 'mt_count_qty': 60, 'product_qty': 300.0, 'price_unit': 350.0}),
    ]})
check('3.2', 'PO forms default to the first form', po.order_line.mapped('mt_count_uom_id.name'), ['Mother Coil', 'Piece'])
po.button_confirm()
lc.action_open()
check('3.2', 'LC state', lc.state, 'open')
check('3.2', 'PO untaxed', po.amount_untaxed, 705000.0)
check('3.2', 'incoming mother coils', alu.with_context(warehouse_id=wh.id).mt_stock_incoming_text, '2 Mother Coil')
receipt = po.picking_ids
check('3.3', 'receipt lot name pre-filled', set(receipt.move_line_ids.mapped('lot_name')), {'LC-0425-001'})
validate(receipt)
lc.action_received()
lc.invalidate_recordset()
check('3.4', 'lots of the LC', lc.lot_count, 2)
check('3.4', 'LC received kg', lc.received_qty, 2300.0)
check('3.4', 'LC received coils/pieces', lc.received_count_text, '2 Mother Coil · 60 Piece')
check('3.4', 'LC stock value', lc.remaining_value, 705000.0)

# ---------------------------------------------------------------- Part 4: move 50 kg of sheet to MH Store
transfer = env['stock.picking'].create({
    'picking_type_id': wh.int_type_id.id, 'location_id': wh.lot_stock_id.id, 'location_dest_id': mh.lot_stock_id.id,
    'move_ids': [Command.create({'product_id': sheet.id, 'product_uom_qty': 50.0, 'mt_count_qty': 10, 'mt_count_uom_id': piece_uom.id,
                                 'location_id': wh.lot_stock_id.id, 'location_dest_id': mh.lot_stock_id.id})]})
transfer.action_confirm()
validate(transfer)
check('4.1', 'sheet hint', sheet._mt_stock_hint(company, wh), 'WH: 250 kg (50 Piece) · MH: 50 kg (10 Piece)')

# ---------------------------------------------------------------- Part 5: cutting a mother coil into coils and pieces of the same product
alu_lot = env['stock.lot'].search([('product_id', '=', alu.id), ('name', '=', 'LC-0425-001')])
process = env['metal.process.order'].create({
    'warehouse_id': wh.id, 'product_id': alu.id, 'lot_id': alu_lot.id, 'wastage_qty': 10.0,
    'output_ids': [Command.create({'product_id': alu.id, 'count_uom_id': coil_uom.id, 'count_qty': 8, 'weight_qty': 660.0}),
                   Command.create({'product_id': alu.id, 'count_uom_id': piece_uom.id, 'count_qty': 50, 'weight_qty': 250.0})]})
check('5.2', 'input form', process.count_uom_id, mother_uom)
check('5.2', 'available before', (process.available_qty, process.available_text), (2000.0, '2 Mother Coil'))
check('5.2', 'weight consumed / left', (process.consumed_qty, process.remaining_qty), (920.0, 1080.0))
process.action_process()
check('5.3', 'state', process.state, 'done')
check('5.3', 'input cost', process.input_value, 276000.0)
check('5.3', 'output cost per kg', round(process.unit_cost, 2), 303.3)
check('5.3', 'aluminium kg on hand', alu.qty_available, 1990.0)
check('5.4', 'on hand per form', forms(alu, wh, 'on_hand_count'), {'Mother Coil': 2.0, 'Coil': 8.0, 'Piece': 50.0})
check('5.4', 'weight per form', forms(alu, wh, 'on_hand_weight'), {'Mother Coil': 1080.0, 'Coil': 660.0, 'Piece': 250.0})
check('5.4', 'Stock report column', alu.mt_stock_on_hand_text, '8 Coil · 2 Mother Coil · 50 Piece')
check('5.4', 'aluminium hint', alu._mt_stock_hint(company, wh), 'WH: 1990 kg (8 Coil · 2 Mother Coil · 50 Piece)')

# ---------------------------------------------------------------- Part 6: customer with previous due
customer = env['res.partner'].create({'name': 'Rahman Steel House', 'is_company': True, 'phone': '+000 1700 000 001'})
journal = env['account.journal'].search([('type', '=', 'sale'), ('company_id', '=', company.id)], limit=1)
old_invoice = env['account.move'].create({
    'move_type': 'out_invoice', 'partner_id': customer.id, 'journal_id': journal.id, 'invoice_date': fields.Date.today(),
    'invoice_line_ids': [Command.create({'name': 'Earlier sale', 'quantity': 1, 'price_unit': 25000.0, 'tax_ids': [Command.clear()]})]})
old_invoice.action_post()
check('6.1', 'customer due', customer._mt_receivable_amounts(company)['due'], 25000.0)

# ---------------------------------------------------------------- Part 7: quotation with coils and pieces of the same product
order = env['sale.order'].create({
    'partner_id': customer.id, 'warehouse_id': mh.id,
    'order_line': [
        Command.create({'product_id': alu.id, 'mt_count_uom_id': coil_uom.id, 'mt_count_qty': 4, 'product_uom_qty': 330.0, 'price_unit': 330.0, 'tax_ids': [Command.clear()]}),
        Command.create({'product_id': alu.id, 'mt_count_uom_id': piece_uom.id, 'mt_count_qty': 20, 'product_uom_qty': 100.0, 'price_unit': 340.0, 'tax_ids': [Command.clear()]}),
        Command.create({'product_id': sheet.id, 'mt_count_qty': 20, 'product_uom_qty': 100.0, 'price_unit': 370.0, 'tax_ids': [Command.clear()]}),
    ]})
check('7.1', 'previous due banner', order.mt_previous_due, 25000.0)
check('7.1', 'aluminium line stock', order.order_line[0].mt_stock_hint, 'WH: 1990 kg (8 Coil · 2 Mother Coil · 50 Piece)')
check('7.1', 'sheet line stock', order.order_line[2].mt_stock_hint, 'MH: 50 kg (10 Piece) · WH: 250 kg (50 Piece)')
check('7.1', 'sheet line LC', order.order_line[2].mt_lc_hint, 'LC-0425-001: 300 kg')
check('7.1', 'order total', order.amount_total, 179900.0)
check('7.1', 'items summary', order.mt_count_summary, '4 Coil · 40 Piece')
check('7.2', 'customer invoices button', order.mt_customer_invoice_count, 1)
html = env['ir.actions.report']._render_qweb_html('sale.action_report_saleorder', order.ids)[0].decode()
check('7.3', 'quotation PDF', all(t in html for t in ('(4 Coil)', '(20 Piece)', 'Previous unpaid invoices', old_invoice.name, 'Total Due')), True)
check('7.3', 'quotation total due', order.mt_total_due, 204900.0)
order.action_confirm()
delivery = order.picking_ids
delivery.action_assign()
check('7.4', 'delivery from MH, 3 lines', (delivery.picking_type_id.warehouse_id, len(delivery.move_ids)), (mh, 3))

# ---------------------------------------------------------------- Part 8: delivery with stock from the other warehouse
check('8.1', 'shortage banner', delivery.mt_has_shortage, True)
wizard = env['metal.source.wizard'].with_context(default_picking_id=delivery.id).create({'mode': 'direct'})
by_form = {(l.product_id, l.move_id.mt_count_uom_id): l for l in wizard.line_ids}
check('8.2', 'coil line', (by_form[(alu, coil_uom)].source_warehouse_id, by_form[(alu, coil_uom)].qty, by_form[(alu, coil_uom)].count_qty), (wh, 330.0, 4.0))
check('8.2', 'piece line', (by_form[(alu, piece_uom)].qty, by_form[(alu, piece_uom)].count_qty), (100.0, 20.0))
check('8.2', 'sheet line missing', by_form[(sheet, piece_uom)].missing_qty, 50.0)
by_form[(sheet, piece_uom)].qty = 0.0
wizard.action_confirm()
direct = order.picking_ids - delivery
check('8.2', 'direct delivery from WH', (direct.picking_type_id.warehouse_id, len(direct.move_ids), direct.mt_count_summary), (wh, 2, '4 Coil · 20 Piece'))
check('8.2', 'WH outgoing per form', forms(alu, wh, 'outgoing_count'), {'Coil': 4.0, 'Piece': 20.0})
check('8.2', 'WH free per form', forms(alu, wh, 'free_count'), {'Mother Coil': 2.0, 'Coil': 4.0, 'Piece': 30.0})
wizard = env['metal.source.wizard'].with_context(default_picking_id=delivery.id).create({'mode': 'transfer'})
check('8.3', 'only sheet left missing', wizard.line_ids.product_id, sheet)
wizard.action_confirm()
supply = delivery.mt_supply_picking_ids
check('8.3', 'supply transfer', (supply.location_id, supply.move_ids.product_uom_qty, supply.move_ids.mt_count_qty), (wh.lot_stock_id, 50.0, 10.0))
validate(supply)
delivery.invalidate_recordset()
check('8.4', 'MH delivery ready after transfer', delivery.state, 'assigned')
validate(delivery)
validate(direct)
check('8.5', 'delivered', order.delivery_status, 'full')
check('8.5', 'coils / pieces delivered', order.order_line.mapped('mt_count_delivered'), [4.0, 20.0, 20.0])
check('8.5', 'WH on hand per form', forms(alu, wh, 'on_hand_count'), {'Mother Coil': 2.0, 'Coil': 4.0, 'Piece': 30.0})
html = env['ir.actions.report']._render_qweb_html('stock.action_report_delivery', direct.ids)[0].decode()
check('8.5', 'delivery slip prints both forms', '(4 Coil)' in html and '(20 Piece)' in html, True)

# ---------------------------------------------------------------- Part 9: return one coil and exchange (before invoicing)
return1 = return_goods(direct, coil_uom, 82.5)
check('9.1', 'return count pre-filled', (return1.move_ids.mt_count_qty, return1.move_ids.mt_count_uom_id), (1.0, coil_uom))
check('9.1', 'order waits for a decision', order.mt_return_pending, True)
adjust = env['metal.return.adjust.wizard'].with_context(default_sale_order_id=order.id).create({'decision': 'exchange'})
check('9.2', 'returned value', adjust.amount_total, 27225.0)
adjust.action_confirm()
replacement = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel'))
check('9.2', 'replacement delivery', (replacement.move_ids.product_uom_qty, replacement.move_ids.mt_count_qty, replacement.move_ids.mt_count_uom_id), (82.5, 1.0, coil_uom))
env['metal.source.wizard'].with_context(default_picking_id=replacement.id).create({'mode': 'direct'}).action_confirm()
replacement_wh = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel'))
validate(replacement_wh)
check('9.3', 'coil delivered again', order.order_line[0].qty_delivered, 330.0)

# ---------------------------------------------------------------- Part 10: invoice
invoice = order._create_invoices()
check('10.1', 'invoice coils / pieces', [(l.mt_count_qty, l.mt_count_uom_id.name) for l in invoice.invoice_line_ids],
      [(4.0, 'Coil'), (20.0, 'Piece'), (20.0, 'Piece')])
check('10.1', 'invoice previous due', invoice.mt_previous_due, 25000.0)
invoice.action_post()
check('10.2', 'total due', invoice.mt_total_due, 204900.0)
html = env['ir.actions.report']._render_qweb_html('account.account_invoices', invoice.ids)[0].decode()
check('10.2', 'invoice PDF', all(t in html for t in ('(4 Coil)', 'Previous unpaid invoices', old_invoice.name, 'This Invoice', 'Total Due')), True)
env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create({'amount': 100000.0})._create_payments()
order.invalidate_recordset()
check('10.3', 'partially paid', order.mt_payment_state, 'partial')

# ---------------------------------------------------------------- Part 11: return after invoice -> credit note
return_goods(replacement_wh, coil_uom, 82.5)
adjust = env['metal.return.adjust.wizard'].with_context(default_sale_order_id=order.id).create({'decision': 'credit'})
refund = env['account.move'].browse(adjust.action_confirm()['res_id'])
check('11.1', 'order line reduced', (order.order_line[0].product_uom_qty, order.order_line[0].mt_count_qty), (247.5, 3.0))
check('11.1', 'credit note', (refund.move_type, refund.state, refund.amount_total, refund.invoice_line_ids.mt_count_qty), ('out_refund', 'draft', 27225.0, 1.0))
refund.action_post()
check('11.2', 'order invoiced', order.invoice_status, 'invoiced')

# ---------------------------------------------------------------- Part 12: short delivery without backorder
order2 = env['sale.order'].create({
    'partner_id': customer.id, 'warehouse_id': wh.id,
    'order_line': [Command.create({'product_id': alu.id, 'mt_count_uom_id': piece_uom.id, 'mt_count_qty': 10, 'product_uom_qty': 50.0, 'price_unit': 340.0, 'tax_ids': [Command.clear()]})]})
order2.action_confirm()
move2 = order2.picking_ids.move_ids
validate(order2.picking_ids, done={move2: 40.0}, counts={move2: 8}, backorder=False)
check('12.1', 'Match button shown', (order2.mt_has_backorder, order2.mt_can_match_delivered), (False, True))
order2.action_mt_match_delivered()
check('12.2', 'order matched, price kept', (order2.order_line.product_uom_qty, order2.order_line.mt_count_qty, order2.order_line.price_unit), (40.0, 8.0, 340.0))

# ---------------------------------------------------------------- Part 13: kiosks
order3 = env['sale.order'].create({
    'partner_id': customer.id, 'warehouse_id': mh.id,
    'order_line': [Command.create({'product_id': sheet.id, 'mt_count_qty': 12, 'product_uom_qty': 60.0, 'price_unit': 370.0, 'tax_ids': [Command.clear()]})]})
check('13.0', 'new quotation banner (due, advance)', (order3.mt_previous_due, order3.mt_advance), (104900.0, 27225.0))
order3.action_confirm()
sales = env['metal.kiosk'].get_sales_data()
card = next(c for c in sales['today'] + sales['late'] + sales['upcoming'] if c['id'] == order3.picking_ids.id)
check('13.1', 'sales kiosk card', (card['weight'], card['items'], card['short']), ('60 kg', '12 Piece', True))
stock = env['metal.kiosk'].get_stock_data(warehouse_id=mh.id)
card = next((c for c in stock['deliveries'] if c['id'] == order3.picking_ids.id), None)
check('13.2', 'inventory kiosk line', card and (card['lines'][0]['status'], card['lines'][0]['elsewhere']), ('elsewhere', 'WH: 200 kg (40 Piece)'))

# ---------------------------------------------------------------- Part 14: reports and LC profit
check('14.2', 'aluminium on hand (WH)', forms(alu, wh, 'on_hand_count'), {'Mother Coil': 2.0, 'Coil': 5.0, 'Piece': 22.0})
lc.invalidate_recordset()
check('14.1', 'LC sold kg', lc.sold_qty, 487.5)
check('14.1', 'LC returned kg', lc.returned_qty, 165.0)
check('14.1', 'LC sold coils / pieces', lc.sold_count_text, '3 Coil · 48 Piece')
check('14.1', 'LC in stock coils / pieces', lc.remaining_count_text, '5 Coil · 2 Mother Coil · 62 Piece')
check('14.1', 'LC cut and wastage', (lc.processed_qty, lc.wastage_qty), (920.0, 10.0))
check('14.1', 'LC revenue', lc.revenue, 166275.0)
check('14.1', 'LC cost of goods sold', round(lc.cogs, 0), round(387.5 * 600000 / 1990 + 100 * 350, 0))
check('14.1', 'LC weight in stock', lc.remaining_qty, 2300.0 - 10.0 - 487.5)
print('LC figures: revenue %.2f cogs %.2f profit %.2f margin %.2f%% stock %.2f kg value %.2f' % (
    lc.revenue, lc.cogs, lc.gross_profit, lc.margin_pct, lc.remaining_qty, lc.remaining_value))

# ---------------------------------------------------------------- Part 15: users and access
store_user = env['res.users'].create({'name': 'Store Keeper', 'login': 'store_keeper'})
check('15.1', 'new user gets every feature', store_user.has_group('dotbd_metal_trade.group_sales_kiosk'), True)
store_user.write({'group_ids': [Command.unlink(env.ref('dotbd_metal_trade.group_sales_kiosk').id)]})
check('15.2', 'feature removed per user', store_user.has_group('dotbd_metal_trade.group_sales_kiosk'), False)

# ================================================================ Parts 16-21: demand, LC costing, operations
# A second product and a second LC, so every figure of Parts 1-15 stays as the guide shows it.

# ---------------------------------------------------------------- Part 16: short code, weight range, second LC
ss_categ = env['product.category'].create({'name': 'Stainless Coils', 'property_cost_method': 'average',
                                           'mt_code_prefix': 'SS'})
ss = env['product.product'].create({
    'name': 'SS 304 Coil 2.0 mm', 'type': 'consu', 'is_storable': True, 'tracking': 'lot', 'categ_id': ss_categ.id,
    'uom_id': kg.id, 'list_price': 290.0, 'invoice_policy': 'delivery',
    'mt_form_ids': [Command.create({'count_uom_id': coil_uom.id, 'weight': 1000.0, 'sequence': 0, 'mt_track_single': True}),
                    Command.create({'count_uom_id': piece_uom.id, 'weight': 5.0, 'sequence': 1,
                                    'min_weight': 4.6, 'max_weight': 5.4})]})
ss.action_mt_generate_short_code()
check('16.1', 'short code', ss.default_code, 'SS0001')
quote = env['sale.order'].create({'partner_id': customer.id, 'warehouse_id': wh.id, 'order_line': [Command.create({
    'product_id': ss.id, 'mt_count_uom_id': piece_uom.id, 'mt_count_qty': 20, 'product_uom_qty': 100.0,
    'price_unit': 300.0, 'tax_ids': [Command.clear()]})]})
check('16.2', 'allowed weight shown', quote.order_line.mt_weight_range, '92 – 108 kg')
try:
    with env.cr.savepoint():
        quote.order_line.product_uom_qty = 130.0
    refused = False
except Exception:
    refused = True
check('16.2', '130 kg for 20 pieces refused', refused, True)
quote.action_cancel()

lc2 = env['metal.lc'].create({'name': 'LC-0925-002', 'partner_id': vendor.id, 'amount': 750000.0})
po2 = env['purchase.order'].create({'partner_id': vendor.id, 'mt_lc_id': lc2.id, 'order_line': [Command.create({
    'product_id': ss.id, 'mt_count_qty': 3, 'product_qty': 3000.0, 'price_unit': 250.0})]})
po2.button_confirm()
lc2.action_open()
shipment = env['metal.lc.shipment'].create({
    'lc_id': lc2.id, 'supplier_invoice_ref': 'INV-7781', 'bl_number': 'BL-5521', 'bl_date': '2026-09-10',
    'line_ids': [Command.create({'product_id': ss.id, 'qty': 3000.0, 'price_unit': 250.0})]})
check('16.3', 'shipment code', shipment.code, 'S1')

# ---------------------------------------------------------------- Part 17: packing list, coil by coil
packing = env['metal.packing.list'].create({
    'name': 'PL-7781', 'lc_id': lc2.id, 'shipment_id': shipment.id, 'bl_number': 'BL-5521',
    'line_ids': [Command.create({'sequence': n, 'product_id': ss.id, 'purchase_line_id': po2.order_line.id,
                                 'size': '2.0*1219*COIL', 'net_weight': w, 'gross_weight': w + 20,
                                 'label_no': label, 'container': 'TGHU8812345'})
                 for n, w, label in ((1, 1010.0, 'K-2201'), (2, 995.0, 'K-2202'), (3, 990.0, 'K-2203'))]})
packing.line_ids[0].action_receive()
receipt2 = po2.picking_ids
check('17.1', 'first coil: list partly received', (packing.state, receipt2.state != 'done'), ('partial', True))
packing.line_ids[1:].action_receive()
check('17.2', 'last coil validates the receipt', (receipt2.state, packing.state), ('done', 'done'))
backorder2 = po2.picking_ids - receipt2
check('17.2', '5 kg the supplier did not ship waits as a backorder', backorder2.move_ids.product_uom_qty, 5.0)
backorder2.action_cancel()
check('17.2', 'one lot per coil', sorted(packing.line_ids.lot_id.mapped('name')), ['K-2201', 'K-2202', 'K-2203'])
check('17.2', 'received kg', ss.qty_available, 2995.0)
check('17.2', 'receipt belongs to the shipment', receipt2.mt_shipment_id, shipment)

# ---------------------------------------------------------------- Part 18: import costs into the goods
margin_type = env.ref('dotbd_metal_trade.cost_type_lc_margin')
duty_type = env.ref('dotbd_metal_trade.cost_type_customs_duty')
agent_type = env.ref('dotbd_metal_trade.cost_type_clearing_agent')
Cost = env['metal.lc.cost.line']
Cost.create({'lc_id': lc2.id, 'cost_type_id': margin_type.id, 'amount_fc': 75000.0}).action_confirm()
Cost.create({'lc_id': lc2.id, 'shipment_id': shipment.id, 'cost_type_id': duty_type.id, 'amount_fc': 60000.0}).action_confirm()
Cost.create({'lc_id': lc2.id, 'shipment_id': shipment.id, 'cost_type_id': agent_type.id, 'amount_fc': 15000.0,
             'payment_mode': 'cash'}).action_confirm()
shipment.invalidate_recordset()
check('18.1', 'costs waiting for the goods', shipment.cost_pending, 75000.0)
landed_action = shipment.action_generate_landed_cost()
landed = env['stock.landed.cost'].browse(landed_action['res_id'])
check('18.2', 'landed cost total (margin left out)', landed.amount_total, 75000.0)
landed.button_validate()
shipment.invalidate_recordset()
lc2.invalidate_recordset()
check('18.2', 'costs in the goods', (shipment.cost_capitalized, shipment.cost_pending), (75000.0, 0.0))
check('18.3', 'stock value after landed cost', round(lc2.remaining_value, 2), 823750.0)
check('18.3', 'cost per kg', round(ss.standard_price, 2), 275.04)
check('18.3', 'LC deposit', lc2.deposit_total, 75000.0)
check('18.6', 'booking in accounting is off by default', company.mt_lc_post_entries, False)

# ---------------------------------------------------------------- Part 19: order query and demand not served
buyer = env['res.partner'].search([('name', '=', 'Northside Builders')])
query = env['metal.order.query'].create({'warehouse_id': wh.id, 'line_ids': [Command.create({
    'product_id': ss.id, 'count_uom_id': coil_uom.id, 'asked_count': 4, 'asked_qty': 4000.0})]})
qline = query.line_ids
check('19.1', 'available / short', (qline.available_qty, qline.short_qty), (2995.0, 1005.0))
window = query.action_mt_quote_available()
customer_window = env['metal.query.customer'].with_context(window['context']).create({
    'mode': 'new', 'name': 'Northside Builders', 'phone': '+1 555 0100', 'partner_type': 'b2b'})
customer_window.action_confirm()
buyer = query.partner_id
check('19.2', 'new customer saved', (buyer.name, buyer.phone), ('Northside Builders', '+1 555 0100'))
order_q = query.sale_order_id
check('19.2', 'quotation for the stock', (order_q.order_line.product_uom_qty, order_q.order_line.mt_count_qty), (2995.0, 3.0))
check('19.3', 'demand not served', query.shortage_ids.short_qty, 1005.0)

# ---------------------------------------------------------------- Part 20: market demand, KPIs, LC planning
tower = env['res.partner'].create({'name': 'Harbour Tower Project', 'is_company': True})
rival = env['res.partner'].create({'name': 'Rival Steel Traders', 'is_company': True})
Request = env['metal.demand.request']
req1 = Request.create({'partner_id': buyer.id, 'party_type': 'customer', 'end_customer_id': tower.id,
                       'product_id': ss.id, 'quantity': 5000.0, 'confidence': 'high'})
req2 = Request.create({'partner_id': rival.id, 'party_type': 'competitor', 'end_customer_id': tower.id,
                       'product_id': ss.id, 'quantity': 5000.0})
check('20.1', 'same demand for both requests', req2.demand_id, req1.demand_id)
check('20.1', 'underlying vs asked', (req1.demand_id.quantity, req1.demand_id.asked_total), (5000.0, 10000.0))
board = env['metal.kpi.dashboard'].create({'product_id': ss.id})
check('20.2', 'KPIs: demands / requests / end customers', (board.demand_count, board.request_count, board.end_customer_count), (1, 2, 1))
check('20.2', 'KPIs: direct / competitor / duplicates', (board.direct_qty, board.competitor_qty, board.duplicate_count), (5000.0, 5000.0, 2))
check('20.2', 'KPIs: demand not served', board.lost_qty, 1005.0)
planning = env['metal.demand.planning'].create({'categ_id': ss_categ.id})
planning.action_compute()
pline = planning.line_ids
check('20.3', 'LC planning line', (pline.confirmed_qty, pline.stock_qty, pline.shortfall, pline.review), (5000.0, 2995.0, 2005.0, 'buy'))

# ---------------------------------------------------------------- Part 21: delivery, weighbridge, alerts, report
alert = env['metal.stock.alert'].create({'product_id': ss.id, 'warehouse_id': wh.id, 'count_uom_id': coil_uom.id,
                                         'min_count': 1})
alert._mt_check()
check('21.1', 'alert while 3 coils are free', alert.state, 'ok')
order_q.action_confirm()
validate(order_q.picking_ids)
delivery_q = order_q.picking_ids
check('21.2', 'delivered', order_q.order_line.qty_delivered, 2995.0)
ticket = env['metal.weighbridge.ticket'].create({'picking_id': delivery_q.id, 'vehicle': 'TRK-4471',
                                                 'partner_id': buyer.id, 'goods': 'SS coil',
                                                 'direction': 'out', 'weight_in': 11200.0})
check('21.3', 'ticket waits in stage Weighed In', ticket.state, 'in')
ticket.action_weigh_out()
ticket.weight_out = 14210.0
check('21.3', 'net weight / difference', (ticket.net_weight, ticket.difference), (3010.0, 15.0))
ticket.action_done()
html = env['ir.actions.report']._render_qweb_html('dotbd_metal_trade.action_report_metal_weighbridge', ticket.ids)[0].decode()
check('21.3', 'ticket prints two copies', 'FOR KEEPING' in html and 'FOR SUBMISSION' in html, True)
alert._mt_check()
check('21.4', 'alert after the delivery', (alert.state, alert.free_count), ('low', 0.0))
env['metal.delivery.report'].flush_model()
(rep_w, rep_c), = env['metal.delivery.report']._read_group(
    [('product_id', '=', ss.id), ('warehouse_id', '=', wh.id)], [], ['weight_qty:sum', 'count_qty:sum'])
check('21.5', 'delivery report WH', (rep_w, rep_c), (2995.0, 3.0))
board = env['metal.kpi.dashboard'].create({'product_id': ss.id})
check('21.5', 'KPIs: delivered / low alerts', (board.delivered_qty, board.low_alert_count), (2995.0, 1))

# Dashboard extension: the on-screen summary and PDF use the same filtered records.
board.analysis_source = 'request'
check('21.6', 'dashboard grouped requests', sum(r['qty'] for r in board._analysis_rows()), board.asked_qty)
check('21.6', 'dashboard renders chart and table', '<table' in board.analysis_html, True)
for grouping in ('customer', 'month', 'state'):
    board.group_by = grouping
    check('21.6', 'dashboard grouping ' + grouping, sum(r['qty'] for r in board._analysis_rows()), board.asked_qty)
report_html = env['ir.actions.report']._render_qweb_html('dotbd_metal_trade.action_report_metal_kpi', board.ids)[0]
check('21.6', 'dashboard PDF template', b'Metal Trade KPI Dashboard' in report_html, True)

# ---------------------------------------------------------------- Part 23: amendment, cash part, Incoterm, progress, expiry
lc2.planned_shipment_count = 3
check('23.1', 'shipment progress (S1 received)', lc2.shipment_progress, '1 / 3 received')
new_expiry = fields.Date.context_today(lc2) + timedelta(days=90)
amend_ctx = lc2.action_mt_amend()['context']
amendment = env['metal.lc.amendment'].with_context(amend_ctx).create({
    'reason': 'Second shipment delayed by the supplier', 'new_expiry_date': new_expiry, 'charge': 2500.0})
amendment.action_apply()
check('23.2', 'amendment applied, expiry extended', (amendment.name, lc2.expiry_date), ('LC-0925-002 / AMD-1', new_expiry))
check('23.2', 'amendment charge in LC costs', (amendment.charge_line_id.amount, amendment.charge_line_id.state), (2500.0, 'confirmed'))
lc2.non_lc_value = 50000.0
env['metal.lc.cash.payment'].create({'lc_id': lc2.id, 'amount': 30000.0, 'method': 'cash', 'reference': 'CASH-1'})
lc2.invalidate_recordset()
check('23.3', 'cash part paid / due', (lc2.cash_paid, lc2.cash_due), (30000.0, 20000.0))
shipment.incoterm_id = env.ref('account.incoterm_CIF')
freight_line = env['metal.lc.cost.line'].create({'lc_id': lc2.id, 'shipment_id': shipment.id,
                                                 'cost_type_id': env.ref('dotbd_metal_trade.cost_type_freight').id,
                                                 'amount_fc': 8000.0})
try:
    with env.cr.savepoint():
        freight_line.action_confirm()
    blocked = False
except Exception:
    blocked = True
check('23.4', 'CIF: sea freight refused (already in the price)', blocked, True)
freight_line.unlink()
lc2.expiry_date = fields.Date.context_today(lc2) + timedelta(days=10)
check('23.5', 'expiry within 30 days', lc2.expiry_status, 'soon')
lc2._cron_expiry_warning()
check('23.5', 'responsible gets a to-do', bool(lc2.activity_ids), True)

# ---------------------------------------------------------------- Step 19.4: Order Workspace
workspace = env['metal.trade.workspace']
found = workspace.search_products('SS0001', wh.id)['products']
check('19.4', 'workspace finds the product by short code', [p['code'] for p in found], ['SS0001'])
ws_query = env['metal.order.query'].browse(workspace.create_query(buyer.id, wh.id, [{'product_id': ss.id, 'qty': 500.0}])['id'])
check('19.4', 'workspace query with its demand request', (ws_query.partner_id, len(env['metal.demand.request'].search([('query_id', '=', ws_query.id)]))), (buyer, 1))

# ---------------------------------------------------------------- Steps 18.4-18.5 and 5.5: the accountant's rules
port_estimate = env['metal.lc.cost.line'].create({
    'lc_id': lc2.id, 'shipment_id': shipment.id, 'cost_type_id': env.ref('dotbd_metal_trade.cost_type_port_charges').id,
    'amount_fc': 5000.0, 'provisional': True})
port_estimate.action_confirm()
shipment._mt_landed_cost(port_estimate).button_validate()
port_estimate.final_amount_fc = 5600.0
port_estimate.action_mt_final_bill()
check('18.4', 'final bill difference into the goods', (port_estimate.provisional, port_estimate.variance_line_ids.amount,
                                                       port_estimate.variance_line_ids.state), (False, 600.0, 'capitalized'))
shipment.amount = 750000.0
check('18.5', 'margin share of S1 (whole LC value)', shipment.margin_share, 75000.0)
shipment.action_mt_release_margin()
lc2.invalidate_recordset()
check('18.5', 'margin released / still held', (lc2.margin_settled, lc2.refund_amount), (75000.0, 0.0))
check('5.5', 'bank fees are expenses', env.ref('dotbd_metal_trade.cost_type_bank_charge').capitalize, False)
check('5.5', 'wastage is normal unless said otherwise', env['metal.process.order'].new({}).wastage_kind, 'normal')

# ---------------------------------------------------------------- Part 24: variant selling price
thickness = env['product.attribute'].create({'name': 'Thickness', 'create_variant': 'always', 'value_ids': [
    Command.create({'name': '1.0 mm'}), Command.create({'name': '2.0 mm'})]})
sheet_tmpl = env['product.template'].create({
    'name': 'SS Sheet (variants)', 'type': 'consu', 'list_price': 100.0, 'uom_id': kg.id,
    'attribute_line_ids': [Command.create({'attribute_id': thickness.id, 'value_ids': [Command.set(thickness.value_ids.ids)]})]})
thin_v, thick_v = sheet_tmpl.product_variant_ids.sorted('id')
thick_v.product_template_attribute_value_ids.price_extra = 15.0
check('24.1', 'variants priced the old way', (thin_v.lst_price, thick_v.lst_price), (100.0, 115.0))
thick_v.mt_variant_price = 130.0
check('24.2', 'variant selling price replaces the sales price', (thick_v.lst_price, thick_v.price_extra, thin_v.lst_price), (130.0, 30.0, 100.0))
sheet_tmpl.list_price = 110.0
check('24.3', 'extra follows the base price', (thick_v.lst_price, thick_v.price_extra, thin_v.lst_price), (130.0, 20.0, 110.0))
thick_v.mt_variant_price = 0.0
check('24.3', 'emptied: back to base + attribute extra', thick_v.lst_price, 125.0)

# ---------------------------------------------------------------- Part 25: shipping lists, the LC at the port
crate_uom = env.ref('dotbd_metal_trade.uom_crate')
mother_uom = env.ref('dotbd_metal_trade.uom_mother_coil')
mc_prod = env['product.product'].create({
    'name': 'SS Mother Coil (Part 25)', 'type': 'consu', 'is_storable': True, 'tracking': 'lot', 'uom_id': kg.id,
    'categ_id': ss.categ_id.id, 'lot_valuated': True,
    'mt_form_ids': [Command.create({'count_uom_id': mother_uom.id})]})
cr_prod = env['product.product'].create({
    'name': 'SS Crate (Part 25)', 'type': 'consu', 'is_storable': True, 'tracking': 'lot', 'uom_id': kg.id,
    'categ_id': ss.categ_id.id, 'lot_valuated': True,
    'mt_form_ids': [Command.create({'count_uom_id': crate_uom.id, 'piece_count': 12})]})


def purchase(lines):
    order = env['purchase.order'].create({'partner_id': vendor.id, 'order_line': [
        Command.create({'product_id': p.id, 'product_qty': q, 'price_unit': 250.0}) for p, q in lines]})
    order.button_confirm()
    return order


def ship(orders, send=None):
    wizard = env['metal.shipping.wizard'].with_context(active_model='purchase.order', active_ids=orders.ids).create({})
    for row in wizard.line_ids:
        if send is not None:
            if row.purchase_line_id in send:
                row.qty = send[row.purchase_line_id]
            else:
                row.selected = False
    return env['metal.packing.list'].browse(wizard.action_create()['res_id'])


t1 = purchase([(mc_prod, 10000.0), (cr_prod, 600.0)])
t2 = purchase([(mc_prod, 6000.0)])
check('25.1', 'purchase orders carry no LC', (t1.mt_lc_id, t2.mt_lc_id), (env['metal.lc'], env['metal.lc']))
sl_a = ship(t1, {t1.order_line[0]: 6000.0, t1.order_line[1]: 600.0})
check('25.2', 'first shipment = order number + A', (sl_a.name, sl_a.goods_ids.mapped('sent_qty')), (t1.name + 'A', [6000.0, 600.0]))
sl_b = ship(t1 | t2, {t1.order_line[0]: 4000.0, t2.order_line: 6000.0})
check('25.2', 'two orders: combined number, each its own letter', sl_b.name, '%sB%sA' % (t1.name, t2.name))
goods_mc, goods_cr = sl_a.goods_ids.sorted('sequence')
rows = env['metal.packing.list.line'].create(
    [{'packing_id': sl_a.id, 'goods_id': goods_mc.id, 'net_weight': w, 'gross_weight': w + 30.0} for w in (3010.0, 2990.0)]
    + [{'packing_id': sl_a.id, 'goods_id': goods_cr.id, 'net_weight': 600.0, 'gross_weight': 640.0}])
check('25.3', 'labels made from the list number', rows.mapped('label_no'), [t1.name + 'A.01', t1.name + 'A.02', t1.name + 'A.03'])
check('25.3', 'coil / crate numbers per product, crate holds 12 pieces', (rows.mapped('item_ref'), rows.mapped('pieces')), (['Coil 1', 'Coil 2', 'Crate 1'], [0, 0, 12]))
try:
    sl_a.action_validate_delivery()
    blocked = False
except Exception:
    blocked = True
check('25.3', 'no validation without the LC', blocked, True)
sl_a.write({'lc_id': lc2.id, 'bl_number': 'BL-7001'})
sl_a.action_validate_delivery()
lots_a = env['stock.lot'].search([('name', '=like', t1.name + 'A.%')])
check('25.3', 'lots named after the labels', sorted(lots_a.mapped('name')), [t1.name + 'A.01', t1.name + 'A.02', t1.name + 'A.03'])
check('25.3', 'every lot is under the LC', set(lots_a.mapped('mt_lc_id').ids), {lc2.id})
check('25.3', 'order goes under the LC; shipment made with the B/L', (t1.mt_lc_id == lc2, sl_a.shipment_id.bl_number, sl_a.state), (True, 'BL-7001', 'done'))
rest = t1.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
check('25.3', 'the rest of the order waits for the next shipment', sorted(rest.move_ids.mapped('product_uom_qty')), [4000.0])

# Step 25.4: the supplier invoice is a vendor bill, paid by the LC and by TT; together they are the cost of the goods
sl_a.quality = '7K'
check('25.2', 'a quality follows the number after a dash', sl_a.name, t1.name + 'A-7K')
sl_a.invoice_no = 'INV-%s' % sl_a.name
sl_a.action_create_bill()
bill = sl_a.bill_id
bill.invoice_line_ids.tax_ids = [Command.clear()]
bill.action_post()
check('25.4', 'vendor bill from the goods sent', (bill.mt_packing_id == sl_a, bill.amount_total, sl_a.invoice_amount), (True, 1650000.0, 1650000.0))


def pay(kind, amount, rate=None):
    wizard = env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create(
        {'amount': amount, 'mt_payment_kind': kind})
    if rate:
        wizard.mt_rate = rate
    wizard._create_payments()
    sl_a.invalidate_recordset()


pay('lc', 1000000.0)
check('25.4', 'TT balance = invoice - LC payment', (sl_a.lc_paid_fc, sl_a.tt_balance_fc, sl_a.due_fc), (1000000.0, 650000.0, 650000.0))
pay('tt', 650000.0)
check('25.4', 'paid in full; LC and TT counted', (sl_a.due_fc, sl_a.paid_amount, sorted(sl_a.payment_ids.mapped('mt_payment_kind'))), (0.0, 1650000.0, ['lc', 'tt']))
check('25.4', 'fully paid and received: the cost went in by itself (paid equals the receipt value: nothing to add)', (sl_a.cost_in_goods, bool(sl_a.cost_line_id)), (True, False))

# ---------------------------------------------------------------- Part 26: landed charges as vendor bills
cnf_agent = env['res.partner'].create({'name': 'C&F Agent (Part 26)', 'is_company': True})
delivery_shipment = sl_a.shipment_id
charges = env['metal.lc.cost.line']
for xmlid, amount in (('cost_type_cnf_agent', 30000.0), ('cost_type_toll', 2000.0), ('cost_type_token', 1000.0)):
    charges |= env['metal.lc.cost.line'].create({
        'lc_id': lc2.id, 'shipment_id': delivery_shipment.id, 'cost_type_id': env.ref('dotbd_metal_trade.%s' % xmlid).id,
        'amount_fc': amount, 'partner_id': cnf_agent.id})
charges.action_create_vendor_bill()
charge_bill = charges.bill_id
check('26.1', 'one vendor bill for the supplier holds the three charges', (len(charge_bill), charge_bill.amount_total), (1, 33000.0))
charge_bill.action_post()
check('26.2', 'posted: the charges are in the cost of the received goods', set(charges.mapped('state')), {'capitalized'})
report_rows = env['metal.landed.cost.report'].search([('lc_id', '=', lc2.id), ('shipment_id', '=', delivery_shipment.id)])
check('26.3', 'the report adds up to the charges, product by product', (round(sum(report_rows.mapped('additional_cost')), 2), len(report_rows.product_id)), (33000.0, 2))

env.cr.commit()
print('WALKTHROUGH %s: %d checks, %d failed' % ('OK' if all(RESULTS) else 'FAILED', len(RESULTS), RESULTS.count(False)))
