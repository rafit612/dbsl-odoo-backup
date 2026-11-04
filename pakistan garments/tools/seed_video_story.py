"""Build the demonstration story in garment_demo and write its names to client_delivery/demo_story.json.

ORDER B  - City Uniforms, 360 pcs. Requirement 1: four revisions (increase, decrease, add, remove).
           The figures for all four are captured in a savepoint and rolled back, so the order is left at
           the start and the script can quote exactly what the video will show.
ORDER A  - Nordic Apparel AB, 600 pcs. Requirements 2 to 6.
           Yarn arrives on THREE challans, fabric comes back on THREE - the way the client's own register
           shows real deliveries. Every live step in the video is a single button press:
             yarn delivery 2   validated, bags NOT registered  -> press Register Yarn Bags
             yarn delivery 3   still open, challan blank       -> point at it, nothing to type
             fabric delivery 2 validated, rolls NOT registered -> press Register Fabric Rolls
           Fabric is lot-tracked (requirement 6: rolls come lot-wise with a lot number).

Then:  python3 tools/render_demo_script.py   (fills the script template from the JSON)

Run:   bash tools/shell.sh garment_demo < tools/seed_video_story.py
"""
import json
import os
import re

from odoo import fields

OUT = "/home/odoo-dbsl/Downloads/odoo/pakistan garments/client_delivery/demo_story.json"
S = {}   # everything the script quotes


class _Rollback(Exception):
    pass


def variant(colour, size, template='Polo Shirt PS-101'):
    tmpl = env['product.template'].search([('name', '=', template)], limit=1)
    for v in tmpl.product_variant_ids:
        names = set(v.product_template_attribute_value_ids.product_attribute_value_id.mapped('name'))
        if {colour, size} <= names:
            return v
    raise AssertionError(f"no Polo {colour}/{size}")


def _continue(series):
    """Numbers after the last one in a list - '10168' -> 10169..., 'DC-8660' -> DC-8661...

    The lists hold real numbers from the client's register so the first builds look like their
    paperwork; every rebuild uses some up (they are unique per supplier), so after the list runs out
    the series simply carries on in the same format.
    """
    prefix, digits = re.match(r"(.*?)(\d+)$", series[-1]).groups()
    n = int(digits)
    while True:
        n += 1
        yield f"{prefix}{n}"


def free(model_domain_fn, candidates, what):
    import itertools
    for c in itertools.chain(candidates, itertools.islice(_continue(candidates), 5000)):
        if not model_domain_fn(c):
            return c
    raise AssertionError(f"no free {what} left")


def free_challan(partner, candidates):
    return free(lambda n: env['stock.picking'].search_count([
        ('partner_id', '=', partner.id), ('garment_challan_no', '=', n), ('state', '!=', 'cancel')]),
        candidates, f"challan for {partner.name}")


def free_lot(product, candidates):
    return free(lambda n: env['stock.lot'].search_count([
        ('product_id', '=', product.id), ('name', '=', n)]), candidates, f"lot for {product.name}")


def pass_checks(picking):
    for check in picking.check_ids.filtered(lambda c: c.quality_state == 'none'):
        check.do_pass()


def receive(picking, quantities, challan, date, lots=None):
    """Validate `picking` for these quantities only; the rest becomes a backorder."""
    lots = lots or {}
    picking.write({'garment_challan_no': challan, 'garment_challan_date': date})
    for move in picking.move_ids:
        qty = min(quantities.get(move.product_id, 0.0), move.product_uom_qty)
        move.move_line_ids.unlink()
        if qty:
            vals = {'move_id': move.id, 'picking_id': picking.id, 'product_id': move.product_id.id,
                    'product_uom_id': move.product_uom.id, 'quantity': qty,
                    'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id}
            if move.product_id.tracking != 'none':
                vals['lot_name'] = lots[move.product_id]
            env['stock.move.line'].create(vals)
        move.picked = bool(qty)
    pass_checks(picking)
    action = picking.button_validate()
    if isinstance(action, dict) and action.get('res_model'):
        wizard = env[action['res_model']].with_context(action.get('context') or {}).create({})
        for method in ('process', 'action_confirm'):
            if hasattr(wizard, method):
                getattr(wizard, method)()
                break
    assert picking.state == 'done', f"{picking.name} is {picking.state}"
    return env['stock.picking'].search([('backorder_id', '=', picking.id)], limit=1)


def receive_fabric(picking, qty, challan, date, lot):
    """A knitter's subcontract receipt: one lot per delivery, rest left at the knitter."""
    picking.write({'garment_challan_no': challan, 'garment_challan_date': date})
    move = picking.move_ids[:1]
    move.move_line_ids.unlink()
    env['stock.move.line'].create({
        'move_id': move.id, 'picking_id': picking.id, 'product_id': move.product_id.id,
        'product_uom_id': move.product_uom.id, 'quantity': qty, 'lot_name': lot,
        'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id})
    move.picked = True
    pass_checks(picking)
    picking.with_context(cancel_backorder=False)._action_done()
    assert picking.state == 'done', f"{picking.name} is {picking.state}"
    return env['stock.picking'].search([('backorder_id', '=', picking.id)], limit=1)


def make_order(customer, colour, per_size, ref, template='Polo Shirt PS-101'):
    old = env['sale.order'].search([('client_order_ref', '=', ref)])
    retire(old)
    partner = env['res.partner'].search([('name', '=', customer)], limit=1)
    order = env['sale.order'].create({
        'partner_id': partner.id, 'client_order_ref': ref,
        'order_line': [fields.Command.create({'product_id': variant(colour, s, template).id,
                                              'product_uom_qty': q})
                       for s, q in per_size.items()]})
    order.action_confirm()
    return order, order.garment_plan_id


def retire(orders):
    """Take earlier demo builds out of play: every plan, every revision, cancelled.

    order.garment_plan_ids missed revisions made live after a build, so an old order could still be
    re-planned on camera. Searching by sales order catches all of them.
    """
    env['garment.plan'].search([('sale_order_id', 'in', orders.ids),
                                ('state', 'in', ('draft', 'running'))]).write({'state': 'cancel'})
    for o in orders:
        if not (o.client_order_ref or '').startswith('OLD-'):
            o.client_order_ref = f"OLD-{o.name}"


# anything left over from earlier builds - including revisions somebody made by hand
retire(env['sale.order'].search([('client_order_ref', '=like', 'OLD-%')]))


def buy_all_yarn(fab):
    """Approve and order the whole requirement (the demo warehouse already holds cotton)."""
    fab.action_check_stock()
    fab.action_submit()
    fab.action_approve()
    fab.yarn_line_ids.write({'stock_available_kg': 0.0})
    fab.action_create_rfq()
    po = fab.yarn_line_ids.purchase_line_ids.order_id
    po.button_confirm()
    return po


def figures(plan):
    fp = plan.fabric_plan_ids.filtered(lambda f: f.state != 'cancel')
    dl = plan.dyeing_plan_ids.filtered(lambda d: d.state != 'cancel').line_ids
    cp = plan.cutting_plan_ids.filtered(lambda c: c.state != 'cancel')
    cot = fp.yarn_line_ids.filtered(lambda l: 'Cotton' in l.product_id.name)
    spx = fp.yarn_line_ids - cot
    return {
        'spx': f"{sum(spx.mapped('required_kg')):.2f}",
        'spx_bags': f"{sum(spx.mapped('bags')):.0f}",
        'spx_name': ', '.join(spx.product_id.mapped('name')),
        'pcs': f"{sum(plan.line_ids.mapped('qty_pcs')):.0f}",
        'fabric': f"{sum(fp.mapped('fabric_requirement_kg')):.2f}",
        'cotton': f"{sum(cot.mapped('required_kg')):.2f}",
        'bags': f"{sum(cot.mapped('bags')):.0f}",
        'dyeing': str(len(dl)),
        'colours': ' + '.join(sorted(set(dl.colour_value_id.mapped('name')))),
        'cutting': str(len(cp.line_ids)),
    }


env.company.garment_auto_rfq_on_approval = False   # approval would re-run Check Stock otherwise
spinner = env['res.partner'].search([('name', '=', 'Premier Yarn Traders')], limit=1)
knitter = env['res.partner'].search([('name', '=', 'Knit Line Mills')], limit=1)
S['spinner'], S['knitter'] = spinner.name, knitter.name

SPIN = ['1305786', '1306322', '1306708', '1306824', '1308150', '1308439', '1306613', '1356485',
        '1369508', '1373578', '1366525', '1366579', '1366580', '1375513', '58312', '58358', '58446',
        '58647', '59000', '58450', '58785', '58999']
KNIT = ['9938', '9939', '9940', '9941', '9942', '9970', '9971', '9972', '9984', '9985', '9986', '9993',
        '9994', '10051', '10052', '10055', '10056', '10057', '10101', '10102', '10104', '10105',
        '10110', '10111', '10115', '10127', '10129', '10132', '10133', '10136', '10137', '10140',
        '10141', '10144', '10145', '10146', '10148', '10149', '10152', '10153', '10157', '10158',
        '10167', '10168']
OURS = ['DC-8406', 'DC-8427', 'DC-8428', 'DC-8439', 'DC-8440', 'DC-8442', 'DC-8446', 'DC-8448',
        'DC-8654', 'DC-8658', 'DC-8660']
FLOTS = ['KLM-1301', 'KLM-1302', 'KLM-1303', 'KLM-1304', 'KLM-1305', 'KLM-1306', 'KLM-1307',
         'KLM-1308', 'KLM-1309', 'KLM-1310']

# ===================================================================== ORDER B - requirement 1
order_b, plan_b = make_order('City Uniforms (local)', 'Navy', {'M': 240, 'L': 120}, 'PO-UNIFORM-77')
plan_b.action_generate_stage_plans()
fab_b = plan_b.fabric_plan_ids[:1]
for line in fab_b.yarn_line_ids:
    line.vendor_id = spinner
buy_all_yarn(fab_b)
S.update(so_b=order_b.name, gp_b=plan_b.name, gfp_b=fab_b.name, cust_b=order_b.partner_id.name,
         ref_b=order_b.client_order_ref)
S['b0'] = figures(plan_b)

# capture the four revisions, then roll them back so the video starts clean
try:
    with env.cr.savepoint():
        p = plan_b
        line_m = order_b.order_line.filtered(lambda l: l.product_id == variant('Navy', 'M'))
        line_l = order_b.order_line.filtered(lambda l: l.product_id == variant('Navy', 'L'))
        line_m.product_uom_qty = 480
        p.action_replan(); p = order_b.garment_plan_id; S['b1'] = figures(p)
        line_l.product_uom_qty = 60
        p.action_replan(); p = order_b.garment_plan_id; S['b2'] = figures(p)
        order_b.write({'order_line': [fields.Command.create(
            {'product_id': variant('Black', 'M').id, 'product_uom_qty': 120})]})
        p.action_replan(); p = order_b.garment_plan_id; S['b3'] = figures(p)
        order_b.order_line.filtered(lambda l: l.product_id == variant('Black', 'M')).product_uom_qty = 0
        p.action_replan(); p = order_b.garment_plan_id; S['b4'] = figures(p)
        raise _Rollback()
except _Rollback:
    pass
env.invalidate_all()

# ===================================================================== ORDER A - requirements 2 to 6
order_a, plan_a = make_order('Nordic Apparel AB', 'Navy', {'S': 150, 'M': 300, 'L': 150},
                             'PO-NORDIC-2026-14')
plan_a.action_generate_stage_plans()
fab_a = plan_a.fabric_plan_ids[:1]
fab_a.write({'is_subcontracted': True, 'knitter_id': knitter.id})
grey = fab_a.grey_product_id
grey.product_tmpl_id.tracking = 'lot'           # requirement 6: rolls arrive with the knitter's lot
for line in fab_a.yarn_line_ids:
    line.vendor_id = spinner
yarn_po = buy_all_yarn(fab_a)
cotton = fab_a.yarn_line_ids.filtered(lambda l: 'Cotton' in l.product_id.name).product_id
others = fab_a.yarn_line_ids.product_id - cotton
S.update(so_a=order_a.name, gp_a=plan_a.name, gfp_a=fab_a.name, cust_a=order_a.partner_id.name,
         ref_a=order_a.client_order_ref, po_yarn=yarn_po.name, grey=grey.name,
         cotton=cotton.name, pcs_a=f"{sum(plan_a.line_ids.mapped('qty_pcs')):.0f}")

# --- yarn delivery 1: five bags of cotton and all the spandex. Bags registered.
y1 = yarn_po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))[:1]
q1 = {cotton: 125.0}
q1.update({p: fab_a.yarn_line_ids.filtered(lambda l: l.product_id == p).required_kg for p in others})
y2 = receive(y1, q1, free_challan(spinner, SPIN), '2026-09-02')
y1.action_garment_register_bags()
S.update(y1=y1.name, y1_ch=y1.garment_challan_no, y1_cot='125.00', y1_bags=str(len(fab_a.bag_ids)))

# --- yarn delivery 2: three more bags of cotton. Validated, bags left for the video.
y3 = receive(y2, {cotton: 75.0}, free_challan(spinner, SPIN), '2026-09-09')
S.update(y2=y2.name, y2_ch=y2.garment_challan_no, y2_cot='75.00',
         y2_first_bag=f"{len(fab_a.bag_ids.filtered(lambda b: b.product_id == cotton)) + 1:03d}")
# --- yarn delivery 3: still on its way. Challan blank.
S.update(y3=y3.name, y3_cot=f"{sum(y3.move_ids.mapped('product_uom_qty')):.2f}")

# --- allotment, with delivery 1's bags ticked
allocation = env['garment.yarn.allocation'].browse(fab_a.action_create_allocation()['res_id'])
fab_a.bag_ids.with_context(garment_issue_allocation_id=allocation.id).action_garment_issue_to_allocation()
allocation.action_issue()

# --- knitting: the yarn of delivery 1 goes to the knitter ON THE SAME CHALLAN it arrived on.
# One receipt, one send, one number - that is what makes the number a trace key. The rest of the
# yarn is a later send and stays open, the way a knitter is really supplied in parts.
fab_a.action_generate_fabric_bom()
fab_a.action_create_knitting()
knit_po = fab_a.purchase_order_ids.filtered(lambda p: p.garment_stage == 'knitting')
knit_po.button_confirm()
resupply = knit_po._garment_subcontract_productions().move_raw_ids.move_orig_ids.picking_id
resupply.action_assign()
for move in resupply.move_ids:
    move.quantity = min(q1.get(move.product_id, 0.0), move.product_uom_qty)
    move.picked = bool(move.quantity)
resupply.write({'garment_source_picking_id': y1.id, 'garment_challan_date': '2026-09-03'})
resupply.with_context(cancel_backorder=False)._action_done()
assert resupply.state == 'done' and resupply.garment_challan_no == y1.garment_challan_no
allocation.picking_id = resupply
S.update(out=resupply.name, out_ch=resupply.garment_challan_no,
         out_kg=f"{sum(resupply.move_ids.mapped('quantity')):.2f}")

# --- fabric delivery 1: lot-wise, rolls registered
f1 = knit_po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))[:1]
need = fab_a.fabric_requirement_kg
f1_lot = free_lot(grey, FLOTS)
f2 = receive_fabric(f1, 70.0, free_challan(knitter, KNIT), '2026-09-20', f1_lot)
f1.action_garment_register_rolls()
S.update(f1=f1.name, f1_ch=f1.garment_challan_no, f1_lot=f1_lot, f1_kg='70.00',
         f1_rolls=str(len(env['garment.fabric.roll'].search([('picking_id', '=', f1.id)]))))

# --- fabric delivery 2: its own lot, validated, rolls left for the video
f2_lot = free_lot(grey, FLOTS)
f3 = receive_fabric(f2, 50.0, free_challan(knitter, KNIT), '2026-09-27', f2_lot)
S.update(f2=f2.name, f2_ch=f2.garment_challan_no, f2_lot=f2_lot, f2_kg='50.00')
S.update(f3=f3.name, f3_kg=f"{sum(f3.move_ids.mapped('product_uom_qty')):.2f}")

# --- the rest of the yarn: still to go to the knitter. Odoo drops this transfer when fabric starts
# coming back; the module puts it back, so there is always something to send the next yarn on.
out_rest = env['stock.picking'].search([
    ('garment_plan_id', '=', plan_a.id), ('picking_type_id', '=', resupply.picking_type_id.id),
    ('state', 'not in', ('done', 'cancel'))], limit=1)
assert out_rest, "no open transfer for the yarn still to be sent to the knitter"
S.update(out_rest=out_rest.name, out_rest_kg=f"{sum(out_rest.move_ids.mapped('product_uom_qty')):.2f}")

env.cr.commit()
for rec in (fab_a, allocation, plan_a):
    rec.invalidate_recordset()
allocation.line_ids.invalidate_recordset()
cot_line = fab_a.yarn_line_ids.filtered(lambda l: l.product_id == cotton)
S.update(
    gya=allocation.name, al_allotted=f"{allocation.allocated_kg:.2f}",
    al_expected=f"{allocation.expected_output_kg:.2f}", al_actual=f"{allocation.actual_output_kg:.2f}",
    al_variance=f"{allocation.variance_kg:.2f}", al_bags=str(allocation.bag_count),
    al_bags_kg=f"{allocation.bag_issued_kg:.2f}",
    fp_need=f"{fab_a.fabric_requirement_kg:.2f}",
    fp_sent=f"{fab_a.qty_sent:.2f}", fp_expected=f"{fab_a.qty_expected:.2f}",
    fp_received=f"{fab_a.qty_received:.2f}", fp_balance=f"{fab_a.qty_balance:.2f}",
    fp_challans=str(fab_a.challan_count),
    cot_req=f"{cot_line.required_kg:.2f}", cot_bags=f"{cot_line.bags}",
    cot_rec=f"{cot_line.qty_received:.2f}", cot_rec_bags=f"{cot_line.received_bags:.2f}",
    cot_bal_bags=f"{cot_line.balance_bags:.2f}",
    gp_allot_n=str(plan_a.allocation_count), gp_allot_bags=f"{plan_a.allocated_bags:.0f}",
    gp_allot_kg=f"{plan_a.allocated_kg:.2f}",
)

# ===================================================================== ORDER C - requirement 5, many fabrics
# A hoodie needs two fabrics - fleece for the body, rib for cuffs and hem. Each has its own yarn & fabric
# plan, so each keeps its own sent / received / balance. Both are knitted and part-delivered here.
order_c, plan_c = make_order('Berlin Fashion GmbH', 'Black', {'M': 200, 'L': 100}, 'PO-BERLIN-HD-09',
                             template='Fleece Hoodie HD-303')
plan_c.action_generate_stage_plans()
rows = []
for share, fab in zip((0.6, 0.35), plan_c.fabric_plan_ids.filtered(lambda f: f.state != 'cancel')):
    fab.write({'is_subcontracted': True, 'knitter_id': knitter.id})
    fab.grey_product_id.product_tmpl_id.tracking = 'lot'
    fab.action_submit()
    fab.action_approve()
    for yarn in fab.yarn_line_ids:            # yarn already in store for this one
        env['stock.quant']._update_available_quantity(
            yarn.product_id, env.ref('stock.warehouse0').lot_stock_id, yarn.required_kg * 1.2)
    fab.action_generate_fabric_bom()
    fab.action_create_knitting()
    kpo = fab.purchase_order_ids.filtered(lambda p: p.garment_stage == 'knitting')
    kpo.button_confirm()
    res = kpo._garment_subcontract_productions().move_raw_ids.move_orig_ids.picking_id
    res.action_assign()
    for move in res.move_ids:
        move.quantity = move.product_uom_qty
        move.picked = True
    res._action_done()
    rec = kpo.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))[:1]
    receive_fabric(rec, round(fab.fabric_requirement_kg * share, 2), free_challan(knitter, KNIT),
                   '2026-09-24', free_lot(fab.grey_product_id, FLOTS))
    fab.invalidate_recordset()
    rows.append({'gfp': fab.name, 'grey': fab.grey_product_id.name,
                 'need': f"{fab.fabric_requirement_kg:.2f}", 'expected': f"{fab.qty_expected:.2f}",
                 'received': f"{fab.qty_received:.2f}", 'balance': f"{fab.qty_balance:.2f}"})
S.update(so_c=order_c.name, gp_c=plan_c.name, cust_c=order_c.partner_id.name, multi_rows=rows)

# ===================================================================== after the live button presses
# The video registers delivery 2's bags and rolls live. Capture what those screens will then show,
# and roll back, so the script can quote the numbers before the button is pressed.
try:
    with env.cr.savepoint():
        y2.action_garment_register_bags()
        f2.action_garment_register_rolls()
        cot_line.invalidate_recordset()
        S.update(live_bags=str(len(fab_a.bag_ids.filtered(lambda b: b.picking_id == y2))),
                 live_last_bag=max(fab_a.bag_ids.filtered(lambda b: b.product_id == cotton).mapped('bag_no')),
                 live_cot_rec_bags=f"{cot_line.received_bags:.2f}",
                 live_cot_bal_bags=f"{cot_line.balance_bags:.2f}",
                 live_rolls=str(env['garment.fabric.roll'].search_count([('picking_id', '=', f2.id)])))
        raise _Rollback()
except _Rollback:
    pass
env.invalidate_all()
env.cr.commit()

with open(OUT, 'w') as fh:
    json.dump(S, fh, indent=2)
print("\n".join(f"  {k:<16} {v}" for k, v in S.items() if not isinstance(v, (dict, list))))
print(f"\nWROTE {OUT}")
