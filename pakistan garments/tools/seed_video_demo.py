"""Prepare garment_demo for the 19.0.3.33.0 demo video.

The demo data predates the delivery layer, so its bags and rolls carry no challan and every new
column reads empty on camera. This stamps real-looking challan numbers on the deliveries that already
exist, clears one fabric plan so the registers can be built live on camera, and seeds one of each new
document so nothing is an empty screen.

Challan numbers are taken from the client's own Ellesse JOB-24 register so the video matches the
paperwork they will recognise.
"""
from odoo import Command

SPINNER_CHALLANS = ['1305209', '1305786', '1306322', '1306708', '1306824',
                    '1308150', '1356485', '1369508', '58312', '58358', '2', '51', '16']
KNITTER_CHALLANS = ['9938', '9939', '9940', '9970', '9971', '10102', '10115', '9833']

plans = env['garment.plan'].search([], order='id')
print(f"plans: {len(plans)}")

# ---------------------------------------------------------------- challans on what already exists
done = env['stock.picking'].search([('state', '=', 'done'), ('picking_type_code', '=', 'incoming')],
                                   order='id')
spin, knit = iter(SPINNER_CHALLANS), iter(KNITTER_CHALLANS)
stamped = 0
for picking in done:
    if picking.garment_challan_no:
        continue
    types = picking.move_ids.product_id.mapped('garment_item_type')
    try:
        number = next(spin) if 'yarn' in types else next(knit)
    except StopIteration:
        break
    picking.write({'garment_challan_no': number,
                   'garment_challan_date': picking.date_done and picking.date_done.date()})
    stamped += 1
print(f"challans stamped on {stamped} receipts")

# the existing bags and rolls were built from the plan, so tie them to the receipt of their plan
for model, field in (('garment.yarn.bag', 'fabric_plan_id'), ('garment.fabric.roll', 'fabric_plan_id')):
    for record in env[model].search([('picking_id', '=', False)]):
        fabric_plan = record[field]
        receipt = fabric_plan.purchase_order_ids.picking_ids.filtered(
            lambda p: p.state == 'done' and p.garment_challan_no)[:1]
        if receipt:
            record.picking_id = receipt
    print(f"{model}: linked to receipts")

# ------------------------------------------------------- one plan left clear, to register on camera
clear = None
for fabric_plan in env['garment.fabric.plan'].search([('bag_ids', '!=', False)], order='id desc'):
    receipt = fabric_plan.purchase_order_ids.picking_ids.filtered(
        lambda p: p.state == 'done' and p.move_ids.filtered(
            lambda m: m.product_id.garment_item_type == 'yarn'))[:1]
    if receipt:
        clear = (fabric_plan, receipt)
        break
if clear:
    fabric_plan, receipt = clear
    fabric_plan.bag_ids.unlink()
    print(f"CLEARED for live demo: {fabric_plan.name}, receipt {receipt.name} "
          f"challan {receipt.garment_challan_no}")

# ------------------------------------------------------------------------- the direct-to-knitter route
subcontracted = env['garment.fabric.plan'].search([('is_subcontracted', '=', True)], limit=2)
subcontracted.write({'yarn_transfer_mode': 'direct'})
print(f"yarn delivery route set to direct on {len(subcontracted)} plans")

# ------------------------------------------------------------------------------ surplus to another job
# qty_received is computed, not stored, so it cannot be searched on - filter in Python
yarn_lines = env['garment.fabric.plan.yarn'].search([]).filtered(lambda l: l.qty_received > 0)[:1]
if yarn_lines and len(plans) > 1:
    source = yarn_lines.fabric_plan_id
    target = plans.filtered(lambda p: p != source.plan_id)[:1]
    if target and not env['garment.yarn.reassignment'].search_count([]):
        move = env['garment.yarn.reassignment'].create({
            'fabric_plan_id': source.id,
            'plan_id': source.plan_id.id,
            'target_plan_id': target.id,
            'reason': '90 plus receive, this bags use in FILA order',
            'line_ids': [Command.create({
                'product_id': yarn_lines.product_id.id,
                'qty_kg': 1.0, 'qty_bags': 1.0,
                'note': 'spare after the order closed'})],
        })
        print(f"reassignment created: {move.name} -> {target.name} (left in draft)")

# ------------------------------------------------------------------------------------ the rework cycle
rejection = env['garment.rejection'].search([], limit=1)
if rejection:
    dyer = env['res.partner'].search([('garment_vendor_role', '=', 'dye_mill')], limit=1)
    issued = min(rejection.qty, 197.0)
    rejection.write({
        'decision': 'rework',
        'reprocess_partner_id': dyer.id,
        'reprocess_challan_no': '8406',
        'reprocess_issue_date': '2026-09-15',
        'reprocess_issued_kg': issued,
        'reprocess_lot_ref': 'RP-61/26',
        'reprocess_received_kg': round(issued * 0.964, 2),
        'reprocess_receipt_date': '2026-09-17',
    })
    print(f"rework cycle filled on {rejection.name}: "
          f"{rejection.reprocess_loss_kg:.2f} kg lost, {rejection.reprocess_loss_pct:.2f}%")

# ------------------------------------------------------------------------------- bundle weight for cord
cord = env['product.template'].search([('garment_item_type', 'in', ('dyed_fabric', 'accessory'))], limit=1)
if cord:
    cord.garment_bundle_weight_kg = 0.73
    print(f"bundle weight set on {cord.name}")

env.cr.commit()
print("\nDONE - garment_demo is ready to record on")
