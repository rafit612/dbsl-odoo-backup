"""Build the demonstration order from nothing, exactly as a presenter types it in the screens.

    ../venv/bin/python -m odoo shell -c ../odoo.conf -d <db> ... < tools/demo_from_scratch.py

Every value here is a value the presenter types in Part 4 of the Demonstration Guide; the script prints
what the system computes, so the guide and the screen always say the same numbers.
"""
from datetime import timedelta

from odoo import fields

env = env  # noqa: F821
company = env.company
say = lambda step, text: print(f"[{step}] {text}")
ref = env.ref
Product = env['product.template']
Partner = env['res.partner']

# ----------------------------------------------------------------------------- 1. partners
def partner(name, country=None, role=None, customer=False):
    existing = Partner.search([('name', '=', name)], limit=1)
    if existing:
        return existing
    values = {'name': name, 'is_company': True}
    if country:
        values['country_id'] = ref(country).id
    if role:
        values['garment_vendor_role'] = role
    if customer:
        values['customer_rank'] = 1
    return Partner.create(values)

buyer = partner('ABC Company', 'base.de', customer=True)
spinner = partner('Star Yarn Traders', role='yarn_supplier')
knitter = partner('Knit Point Ltd', role='knitter')
dyer = partner('Colour Dyeing Mills', role='dye_mill')
embroiderer = partner('Fine Embroidery')
trims_vendor = partner('Trims House', role='accessory_supplier')
say('1. PARTNERS', f"buyer {buyer.name} ({buyer.country_id.name}); vendors: {spinner.name}, {knitter.name}, "
                   f"{dyer.name}, {embroiderer.name}, {trims_vendor.name}")

# ----------------------------------------------------------------------------- 2. attribute values
colour_attr, size_attr = company.garment_colour_attribute_id, company.garment_size_attribute_id
def value(attribute, name, sequence):
    Value = env['product.attribute.value']
    found = Value.search([('attribute_id', '=', attribute.id), ('name', '=', name)], limit=1)
    return found or Value.create({'attribute_id': attribute.id, 'name': name, 'sequence': sequence})

navy, white = value(colour_attr, 'Navy', 1), value(colour_attr, 'White', 2)
size_s, size_m, size_l = value(size_attr, 'S', 1), value(size_attr, 'M', 2), value(size_attr, 'L', 3)
say('2. ATTRIBUTES', f"{colour_attr.name}: Navy, White · {size_attr.name}: S, M, L")

# ----------------------------------------------------------------------------- 3. masters
uom_kg, uom_unit, uom_lb = ref('uom.product_uom_kgm'), ref('uom.product_uom_unit'), ref('uom.product_uom_lb')
quality = env['garment.fabric.quality'].search([('name', '=', 'Polo Fabric 170 GSM')], limit=1) or \
    env['garment.fabric.quality'].create({
        'name': 'Polo Fabric 170 GSM', 'code': 'SJ170', 'construction': '24s single jersey',
        'composition': '90 % cotton, 10 % polyester', 'yarn_count': '24/1',
        'gsm': 170.0, 'width_inch': 62.0, 'tolerance_gsm': 5.0, 'tolerance_width': 1.0})
packaging = env['garment.yarn.packaging'].search([('name', '=', 'Cotton bag 100 lbs')], limit=1) or \
    env['garment.yarn.packaging'].create({'name': 'Cotton bag 100 lbs', 'qty': 100.0, 'uom_id': uom_lb.id, 'cones': 20})
carton_type = env['garment.carton.type'].search([('name', '=', 'Export carton 60x40x30')], limit=1) or \
    env['garment.carton.type'].create({'name': 'Export carton 60x40x30', 'code': 'EXP', 'length_cm': 60.0,
                                       'width_cm': 40.0, 'height_cm': 30.0, 'tare_weight_kg': 0.8, 'max_pieces': 50})
for defect_name, category in (('Hole', 'fabric'), ('Shade variation', 'dyeing'), ('Miss stitch', 'garment')):
    env['garment.defect'].search([('name', '=', defect_name)], limit=1) or \
        env['garment.defect'].create({'name': defect_name, 'category': category})
formula = company.garment_loss_formula_id
formula.write({'knitting_loss_pct': 3.0, 'dyeing_loss_pct': 8.0, 'cutting_allowance_pct': 2.0, 'method': 'gross_up'})
Rule = env['garment.wastage.rule']
if not Rule.search_count([('process', '=', 'knitting'), ('partner_id', '=', knitter.id)]):
    Rule.create({'process': 'knitting', 'percentage': 5.0, 'partner_id': knitter.id, 'company_id': company.id})
say('3. MASTERS', f"quality {quality.name} GSM {quality.gsm}±{quality.tolerance_gsm}, width {quality.width_inch}±"
                  f"{quality.tolerance_width} · packaging {packaging.qty} {packaging.uom_id.name} = "
                  f"{packaging.weight_kg:.2f} kg · carton {carton_type.cbm:.3f} CBM, {carton_type.max_pieces} pcs, "
                  f"tare {carton_type.tare_weight_kg} kg")
for xmlid, rate in (('workcenter_cutting', 4.00), ('workcenter_sewing', 3.50),
                    ('workcenter_quality', 3.00), ('workcenter_packing', 2.50)):
    workcenter = ref('dotbd_garment_planning.%s' % xmlid, raise_if_not_found=False)
    if workcenter and not workcenter.costs_hour:
        workcenter.costs_hour = rate
say('3. MASTERS', "work centres per hour: Cutting 4.00, Sewing 3.50, Quality 3.00, Packing 2.50")
say('3. MASTERS', f"losses: knitting {formula.knitting_loss_pct} % (rule for {knitter.name}: 5 %), "
                  f"dyeing {formula.dyeing_loss_pct} %, cutting {formula.cutting_allowance_pct} %, method {formula.method}")

# ----------------------------------------------------------------------------- 4. products
def product(name, vals, sellers=()):
    found = Product.search([('name', '=', name)], limit=1)
    if found:
        return found
    if sellers:
        vals['seller_ids'] = [fields.Command.create({'partner_id': p.id, 'price': price}) for p, price in sellers]
    return Product.create(dict(vals, name=name))

cotton = product('Cotton Yarn 24/1', {
    'garment_item_type': 'yarn', 'uom_id': uom_kg.id, 'yarn_count': '24/1', 'yarn_content': '100% Cotton',
    'standard_price': 3.50}, [(spinner, 3.50)]).product_variant_id
poly = product('Polyester Yarn 150D', {
    'garment_item_type': 'yarn', 'uom_id': uom_kg.id, 'yarn_count': '150D', 'yarn_content': '100% Polyester',
    'standard_price': 2.10}, [(spinner, 2.10)]).product_variant_id
grey = product('Grey Polo Fabric', {
    'garment_item_type': 'grey_fabric', 'uom_id': uom_kg.id, 'garment_fabric_quality_id': quality.id,
    'garment_yarn_composition_ids': [
        fields.Command.create({'product_id': cotton.id, 'share_pct': 90.0}),
        fields.Command.create({'product_id': poly.id, 'share_pct': 10.0})]}, [(knitter, 0.60)]).product_variant_id
dyed_tmpl = product('Dyed Polo Fabric', {
    'garment_item_type': 'dyed_fabric', 'uom_id': uom_kg.id, 'garment_grey_fabric_id': grey.id,
    'garment_fabric_quality_id': quality.id,
    'attribute_line_ids': [fields.Command.create({
        'attribute_id': colour_attr.id, 'value_ids': [fields.Command.set([navy.id, white.id])]})]}, [(dyer, 1.30)])
trim = lambda name, price, item_type='accessory': product(
    name, {'garment_item_type': item_type, 'uom_id': uom_unit.id, 'standard_price': price},
    [(trims_vendor, price)]).product_variant_id
main_label, care_label = trim('Main Label', 0.03), trim('Care Label', 0.01)
labels = {s.name: trim('Size Label %s' % s.name, 0.01) for s in (size_s, size_m, size_l)}
thread = trim('Sewing Thread 5000 m', 1.10)
polybag, carton = trim('Polybag', 0.02, 'packing'), trim('Export Carton 5-ply', 0.85, 'packing')

tee = product('Polo Shirt PS-100', {
    'garment_item_type': 'garment', 'uom_id': uom_unit.id, 'list_price': 6.50,
    'attribute_line_ids': [
        fields.Command.create({'attribute_id': colour_attr.id,
                               'value_ids': [fields.Command.set([navy.id, white.id])]}),
        fields.Command.create({'attribute_id': size_attr.id,
                               'value_ids': [fields.Command.set([size_s.id, size_m.id, size_l.id])]})],
    'garment_size_consumption_ids': [fields.Command.create({
        'fabric_tmpl_id': dyed_tmpl.id, 'fabric_role': 'main', 'size_value_id': size.id, 'kg_per_piece': kg})
        for size, kg in ((size_s, 0.18), (size_m, 0.20), (size_l, 0.22))],
    'garment_accessory_rule_ids': [
        fields.Command.create({'component_id': main_label.id, 'calc_method': 'per_piece', 'factor': 1}),
        fields.Command.create({'component_id': care_label.id, 'calc_method': 'per_piece', 'factor': 1}),
        fields.Command.create({'component_id': thread.id, 'calc_method': 'consumption', 'factor': 150,
                               'pack_size': 5000, 'rounding': 'up'}),
        fields.Command.create({'component_id': polybag.id, 'calc_method': 'per_piece', 'factor': 1,
                               'section': 'packing'}),
        fields.Command.create({'component_id': carton.id, 'calc_method': 'per_piece', 'factor': 1,
                               'pack_size': 50, 'rounding': 'up', 'section': 'packing'}),
    ] + [fields.Command.create({'component_id': labels[s.name].id, 'calc_method': 'per_piece', 'factor': 1,
                                'size_value_ids': [fields.Command.set(s.ids)]}) for s in (size_s, size_m, size_l)]})
say('4. PRODUCTS', f"{tee.name}: {len(tee.product_variant_ids)} variants, add mode {tee.product_add_mode}, "
                   f"routes {', '.join(tee.route_ids.mapped('name'))}")
say('4. PRODUCTS', f"consumption S/M/L = 0.18 / 0.20 / 0.22 kg per piece of {dyed_tmpl.name}; "
                   f"composition {grey.name} = Cotton 90 % + Polyester 10 %")

# ----------------------------------------------------------------------------- 5. the order
def variant(colour, size):
    return tee.product_variant_ids.filtered(
        lambda v: {colour, size} <= set(v.product_template_attribute_value_ids.product_attribute_value_id))[:1]

order = env['sale.order'].create({
    'partner_id': buyer.id,
    'client_order_ref': 'ABC-PO-5501',
    'commitment_date': fields.Datetime.now() + timedelta(days=45),
    'is_export': True,
    'export_country_id': buyer.country_id.id,
    'export_reference': 'EXP-2026-014',
    'export_cost_center': 'EXPORT-DE',
    'shipment_ref': 'MSKU7712345',
    'lc_contract_ref': 'LC-2026-0142',
    'order_line': [fields.Command.create({'product_id': variant(colour, size).id, 'product_uom_qty': 100})
                   for colour in (navy, white) for size in (size_s, size_m, size_l)],
})
order.action_confirm()
plan = order.garment_plan_id
say('5. ORDER', f"{order.name}: {buyer.name}, 6 lines x 100 pcs = {order.garment_qty_dozen:.2f} dozen, "
                f"{order.amount_total:,.2f} {order.currency_id.name}, LC {order.lc_contract_ref}")
say('5. ORDER', f"plan {plan.name} created, project {plan.project_id.name}, "
                f"analytic {plan.project_id.account_id.name}, tasks {len(plan.project_id.task_ids)}")
env.cr.commit()
print('---- stage plans ----')

# ----------------------------------------------------------------------------- 6. stage plans
plan.action_generate_stage_plans()
fabric_plan = plan.fabric_plan_ids
dyeing = plan.dyeing_plan_ids
cutting = plan.cutting_plan_ids
say('6. STAGE PLANS', f"{fabric_plan.name} (yarn & fabric), {dyeing.name} (dyeing), {cutting.name} (cutting), "
                      f"{plan.final_bom_ids.name} (final BOM)")
say('6. STAGE PLANS', f"dyed fabric needed {dyeing.required_kg:.2f} kg -> grey needed {dyeing.grey_required_kg:.2f} kg "
                      f"(dyeing loss {dyeing.dyeing_loss_pct:.0f} %)")

# ----------------------------------------------------------------------------- 7. yarn requirement
today = fields.Date.context_today(env['res.company'])
fabric_plan.write({
    'is_subcontracted': True, 'knitter_id': knitter.id,
    'yarn_procurement_date': today, 'procurement_deadline': today + timedelta(days=10),
    'fabric_production_date': today + timedelta(days=15), 'required_completion_date': today + timedelta(days=20),
})
fabric_plan.action_generate_yarn_lines()
for line in fabric_plan.yarn_line_ids:
    line.write({'vendor_id': spinner.id, 'deadline': today + timedelta(days=10)})
    if line.product_id == cotton:
        line.packaging_id = packaging
say('7. YARN', f"fabric needed {fabric_plan.fabric_requirement_kg:.2f} kg, knitting loss "
               f"{fabric_plan.knitting_loss_pct:.0f} % (rule for {knitter.name}) -> yarn {fabric_plan.yarn_required_kg:.2f} kg")
for line in fabric_plan.yarn_line_ids:
    say('7. YARN', f"   {line.product_id.name}: share {line.share_pct:.0f} %, required {line.required_kg:.2f} kg, "
                   f"allowed wastage {line.allowed_wastage_pct:.0f} % -> {line.required_with_wastage_kg:.2f} kg, "
                   f"bag {line.bag_capacity:.2f} kg -> {line.bags} bags")
fabric_plan.action_check_stock()
fabric_plan.action_submit()
fabric_plan.action_approve()
yarn_po = fabric_plan.purchase_order_ids.filtered(lambda p: p.garment_stage == 'yarn')
yarn_po.button_confirm()
say('7. YARN', f"purchase {yarn_po.name} to {spinner.name}: {yarn_po.amount_untaxed:,.2f} before tax, "
               f"expected {yarn_po.order_line[0].date_planned.date()}")

def receive(pickings, quantities=None):
    for picking in pickings.filtered(lambda p: p.state not in ('done', 'cancel')):
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = quantities.get(move.product_id, move.product_uom_qty) if quantities else move.product_uom_qty
            move.picked = True
        picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=picking.ids)._action_done()

receive(yarn_po.picking_ids)
say('7. YARN', f"receipt validated; yarn in stock: "
               f"{', '.join('%s %.2f kg' % (l.product_id.name, l.product_id.qty_available) for l in fabric_plan.yarn_line_ids)}")

# ----------------------------------------------------------------------------- 8. bag register and allocation
fabric_plan.action_generate_bag_register()
bags = fabric_plan.bag_ids
for index, bag in enumerate(bags):
    bag.write({'vendor_id': spinner.id, 'actual_kg': round(bag.standard_kg - (0.7 if index == 0 else 0.0), 3)})
say('8. BAGS', f"{fabric_plan.bag_count} bags, standard {sum(bags.mapped('standard_kg')):.2f} kg, "
               f"weighed {fabric_plan.bag_actual_kg:.2f} kg, difference {fabric_plan.bag_variance_kg:.2f} kg")
action = fabric_plan.action_create_allocation()
allocation = env['garment.yarn.allocation'].browse(action['res_id'])
allocation.action_issue()
for line in allocation.line_ids:
    line.actual_output_kg = round(line.allocated_kg * 0.96, 2)
say('8. ALLOCATION', f"{allocation.name}: allocated {allocation.allocated_kg:.2f} kg, expected "
                     f"{allocation.expected_output_kg:.2f} kg, actual {allocation.actual_output_kg:.2f} kg, "
                     f"variance {allocation.variance_kg:.2f} kg")

# ----------------------------------------------------------------------------- 9. knitting and grey rolls
fabric_plan.action_generate_fabric_bom()
fabric_plan.action_create_knitting()
knit_po = fabric_plan.purchase_order_ids.filtered(lambda p: p.garment_stage == 'knitting')
knit_po.button_confirm()
productions = knit_po._garment_subcontract_productions()
receive(productions.move_raw_ids.move_orig_ids.picking_id)          # yarn goes to the knitter
receive(knit_po.picking_ids, {grey: knit_po.order_line.product_qty})   # the knitter delivers what was ordered,
                                                                      # which covers every dyeing lot's rounding
fabric_plan.write({'wastage_qty': 1.20})
say('9. KNITTING', f"{knit_po.name} to {knitter.name} {knit_po.amount_untaxed:,.2f} before tax; yarn sent "
                   f"{fabric_plan.qty_sent:.2f} kg, grey received {fabric_plan.qty_received:.2f} kg, "
                   f"wastage {fabric_plan.wastage_qty:.2f} kg")
fabric_plan.action_generate_rolls()
rolls = fabric_plan.roll_ids
for index, roll in enumerate(rolls):
    bad = index == len(rolls) - 1
    roll.write({'gsm': 196.0 if bad else 171.0, 'width_inch': 62.0, 'shrinkage_pct': 3.0,
                'result': 'fail' if bad else 'pass',
                'defect_ids': [fields.Command.set(env['garment.defect'].search([('name', '=', 'Hole')]).ids)] if bad else False})
say('9. ROLLS', f"{fabric_plan.roll_count} grey rolls of {company.garment_roll_weight_kg:.0f} kg; approved "
                f"{fabric_plan.roll_passed_kg:.2f} kg, rejected {fabric_plan.roll_rejected_kg:.2f} kg "
                f"(roll {rolls[-1].roll_no} at 196 GSM is outside {quality.gsm:.0f} ± {quality.tolerance_gsm:.0f})")
env.cr.commit()
print('---- dyeing onwards ----')

# ----------------------------------------------------------------------------- 10. dyeing
LabDip = env['garment.lab.dip']
dips = {}
for colour in (navy, white):
    dip = LabDip.search([('colour_value_id', '=', colour.id)], limit=1) or LabDip.create({
        'name': 'LD-2026-%s' % colour.name.upper(), 'colour_value_id': colour.id, 'dye_mill_id': dyer.id,
        'shade_reference': 'Pantone %s' % colour.name})
    if dip.state != 'approved':
        dip.action_approve()
    dips[colour] = dip
dyeing.write({'dye_mill_id': dyer.id, 'deadline': today + timedelta(days=28)})
for line in dyeing.line_ids:
    line.lab_dip_id = dips[line.colour_value_id]
dyeing.action_approve()
dye_po = dyeing._garment_create_dye_orders()
dye_po.button_confirm()
dye_productions = dye_po._garment_subcontract_productions()
receive(dye_productions.move_raw_ids.move_orig_ids.picking_id)      # grey fabric goes to the dye mill
received_per_product = {}
for line in dyeing.line_ids:
    received_per_product[line.dyed_product_id] = received_per_product.get(line.dyed_product_id, 0.0) + line.required_kg
receive(dye_po.picking_ids, received_per_product)
say('10. DYEING', f"{dye_po.name} to {dyer.name} {dye_po.amount_untaxed:,.2f} before tax; grey sent {dyeing.qty_sent:.2f} kg, "
                  f"dyed received {dyeing.qty_received:.2f} kg, wastage {dyeing.wastage_kg:.2f} kg "
                  f"(allowed {dyeing.dyeing_loss_pct:.0f} %)")
dyeing.action_generate_rolls()
for roll in dyeing.roll_ids:
    roll.write({'gsm': 172.0, 'width_inch': 62.0, 'shrinkage_pct': 3.5,
                'shade': 'Pantone %s' % (roll.colour_value_id.name or ''), 'result': 'pass'})
say('10. DYED ROLLS', f"{dyeing.roll_count} dyed rolls, approved {dyeing.roll_passed_kg:.2f} kg")

# ----------------------------------------------------------------------------- 11. final BOM and release
final_bom = plan.final_bom_ids
final_bom.other_cost_per_dozen = 3.60
final_bom.action_generate_bom()
# minutes per 100 pieces, typed on the BOM operations (Cutting 120, Sewing 900, Quality 120, Packing 60)
for operation, minutes in zip(final_bom.bom_id.operation_ids.sorted('sequence'), (120.0, 900.0, 120.0, 60.0)):
    operation.write({'time_mode': 'manual', 'time_cycle_manual': minutes})
final_bom.action_compute_cost()
final_bom.action_submit()
final_bom.action_approve()
final_bom.action_release()
say('11. FINAL BOM', f"{final_bom.name}: final cost {final_bom.final_cost:.2f} per piece / "
                     f"{final_bom.final_cost_dozen:.2f} per dozen (material {final_bom.material_cost:.2f}, "
                     f"subcontracting {final_bom.subcontract_cost:.2f}, manufacturing {final_bom.manufacturing_cost:.2f}, "
                     f"other {final_bom.other_cost:.2f})")
say('11. FINAL BOM', f"production orders released: {len(plan.production_ids.filtered(lambda p: p.product_id.garment_item_type == 'garment'))}")

# ----------------------------------------------------------------------------- 12. cutting
cutting.action_approve()
for line in cutting.line_ids:
    line.write({'actual_cut_qty': line.so_qty + 2, 'rejected_qty': 1 if line.size_value_id == size_m else 0})
marker = env['garment.cutting.marker'].create({
    'name': 'MK-01', 'cutting_plan_id': cutting.id, 'colour_value_id': navy.id,
    'fabric_product_id': dyed_tmpl.product_variant_ids[0].id, 'marker_length_m': 6.0, 'marker_width_inch': 62.0,
    'layers': 40, 'marker_efficiency': 86.0, 'fabric_kg': 24.0,
    'ratio_line_ids': [fields.Command.create({'size_value_id': s.id, 'pieces': p})
                       for s, p in ((size_s, 1), (size_m, 2), (size_l, 1))]})
# opening fabric = what was left over from the previous order, so the store really has enough for 612 pieces
cutting.write({'opening_kg': 6.40, 'issued_kg': 126.40, 'wastage_kg': 2.40, 'returned_kg': 1.60})
cutting.action_complete()
cutting.action_post_to_production()
cutting.action_reconcile()
cutting.action_generate_cut_pieces()
say('12. CUTTING', f"required {cutting.total_required:.0f} pcs, cut {cutting.total_cut:.0f}, good {cutting.total_good:.0f}, "
                   f"excess {cutting.total_excess:.0f}, rejected {cutting.total_rejected:.0f}")
say('12. CUTTING', f"stock: opening {cutting.opening_kg:.2f} + received {cutting.received_kg:.2f} = available "
                   f"{cutting.available_kg:.2f} - consumed {cutting.consumed_kg:.2f} - wastage {cutting.wastage_kg:.2f} "
                   f"- rejection {cutting.rejection_kg:.2f} = remaining {cutting.remaining_kg:.2f} kg")
say('12. CUTTING', f"issue: issued {cutting.issued_kg:.2f} - consumed {cutting.consumed_kg:.2f} - wastage "
                   f"{cutting.wastage_kg:.2f} - rejection {cutting.rejection_kg:.2f} - returned {cutting.returned_kg:.2f} "
                   f"= variance {cutting.variance_kg:.2f} kg")
say('12. CUTTING', f"rule: allowed {cutting.allowed_wastage_pct:.0f} % of {cutting.issued_kg:.2f} = "
                   f"{cutting.expected_wastage_kg:.2f} kg, actual {cutting.wastage_kg:.2f} -> variance "
                   f"{cutting.wastage_variance_kg:+.2f} kg")
say('12. CUTTING', f"marker {marker.name}: {marker.layers} layers x {marker.pieces_per_layer} pieces = "
                   f"{marker.total_pieces} pieces, {marker.kg_per_piece:.3f} kg per piece; "
                   f"{cutting.cut_piece_count} bundles holding {cutting.cut_piece_qty:.0f} pieces")
env.cr.commit()
print('---- embroidery onwards ----')

# ----------------------------------------------------------------------------- 13. embroidery
embroidery = env['garment.embroidery.plan'].create({
    'plan_id': plan.id, 'process_kind': 'embroidery', 'vendor_id': embroiderer.id,
    'deadline': today + timedelta(days=32)})
embroidery.action_generate_lines()
embroidery.line_ids.write({'rate': 0.30})
embroidery.action_approve()
emb_po = embroidery._garment_create_orders()
emb_po.button_confirm()
for line in embroidery.line_ids:
    line.write({'qty_sent': line.qty_planned, 'send_date': today + timedelta(days=25),
                'qty_received': line.qty_planned - (2 if line.size_value_id == size_l else 0),
                'qty_rejected': 2 if line.size_value_id == size_l else 0,
                'actual_receipt_date': today + timedelta(days=30), 'quality_result': 'pass'})
say('13. EMBROIDERY', f"{embroidery.name} at {embroiderer.name} ({emb_po.name} {emb_po.amount_untaxed:,.2f} before tax): sent "
                      f"{embroidery.qty_sent:.0f}, received {embroidery.qty_received:.0f}, rejected "
                      f"{embroidery.qty_rejected:.0f}, cost {embroidery.cost_total:.2f}, state {embroidery.state}")

# ----------------------------------------------------------------------------- 14. production
def produce(production):
    for move in production.move_raw_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
        missing = move.product_uom_qty - move.product_id.with_context(location=move.location_id.id).free_qty
        if missing > 0:
            env['stock.quant']._update_available_quantity(move.product_id, move.location_id, missing + 1)
    production.action_assign()
    posted = {move: move.quantity for move in production.move_raw_ids if move.picked}
    production.qty_producing = production.product_qty
    production._set_qty_producing()
    for move in production.move_raw_ids:
        if move in posted:
            move.quantity = posted[move]
        move.picked = True
    for check in production.check_ids.filtered(lambda c: c.quality_state == 'none'):
        check.do_pass()
    production.with_context(skip_backorder=True, skip_consumption=True, skip_redirection=True).button_mark_done()

garment_mos = plan.production_ids.filtered(lambda p: p.product_id.garment_item_type == 'garment')
for production in garment_mos:
    produce(production)
say('14. PRODUCTION', f"{len(garment_mos)} manufacturing orders done, work orders per order: "
                      f"{', '.join(garment_mos[0].workorder_ids.mapped('name')) or 'none'}")
say('14. PRODUCTION', f"produced per line: " + ", ".join(
    f"{l.colour_value_id.name} {l.size_value_id.name} {l.qty_produced:.0f}" for l in plan.line_ids))

# ----------------------------------------------------------------------------- 15. packing and export
packing = env['garment.packing.plan'].create({
    'plan_id': plan.id, 'carton_type_id': carton_type.id, 'shipment_date': today + timedelta(days=44)})
packing.action_generate_cartons()
packing.piece_weight_kg = 0.20             # one number instead of a weight per colour/size variant
packing.action_estimate_weights()          # net = pieces x the garment weight (0.20 kg)
for carton_row in packing.carton_ids:
    carton_row.shipping_mark = f"{buyer.name} / {order.name} / {order.export_reference}"
packing.action_packed()
delivery = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')[:1]
if delivery:
    delivery.garment_plan_id = plan
    packing.picking_id = delivery
say('15. PACKING', f"{packing.name}: {packing.carton_count} cartons of {carton_type.max_pieces} pcs, "
                   f"{packing.qty_packed:.0f} pieces, net {packing.net_kg:.1f} kg, gross {packing.gross_kg:.1f} kg, "
                   f"CBM {packing.cbm:.3f}, delivery {packing.picking_id.name or '-'}")

# ----------------------------------------------------------------------------- 16. delivery and invoice
if delivery:
    delivery.action_assign()
    for move in delivery.move_ids:
        move.quantity = move.product_uom_qty
        move.picked = True
    delivery.with_context(cancel_backorder=False)._action_done()
invoice = order._create_invoices()
invoice.action_post()
say('16. DELIVERY', f"{delivery.name if delivery else '-'} done; plan stage {plan.current_stage}, "
                    f"delivery status {plan.delivery_status}")
say('16. INVOICE', f"{invoice.name} posted {invoice.amount_total:,.2f} {invoice.currency_id.name}")
costs = {po.partner_id.name: po.amount_untaxed for po in plan.purchase_order_ids}
say('16. PROFIT', f"revenue {order.amount_untaxed:,.2f} against purchases (before tax): " +
                  ", ".join(f"{name} {amount:,.2f}" for name, amount in sorted(costs.items())))

# ----------------------------------------------------------------------------- 17. what the reports show
env.flush_all()      # the analysis screens are SQL views: they read what is written, not the cache
for row in env['garment.wastage.report'].search([('plan_id', '=', plan.id)]):
    say('17. WASTAGE REPORT', f"{row.document} {row.process}: base {row.base_kg:.2f}, allowed {row.allowed_pct:.0f} % = "
                              f"{row.expected_kg:.2f}, actual {row.actual_kg:.2f}, variance {row.variance_kg:+.2f}")
tracking = env['garment.tracking.report'].search([('plan_id', '=', plan.id)])
say('17. TRACKING REPORT', ", ".join(f"{r.stage}={r.status}" for r in tracking.sorted('sequence')))
for row in env['garment.vendor.performance'].read_group(
        [('plan_id', '=', plan.id)], ['qty_ordered:sum', 'on_time:sum', 'received_count:sum'], ['partner_id']):
    say('17. VENDOR REPORT', f"{row['partner_id'][1]}: ordered {row['qty_ordered']:.2f}, "
                             f"on time {row['on_time']} of {row['received_count']} received lines")
env.cr.commit()
print('---- done ----')
