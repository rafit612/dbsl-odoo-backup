---
name: odoo19-garment-planning
description: Playbook for building dotbd_garment_planning on Odoo 19 — garment formulas (yarn KG, bags, knitting/dyeing loss, size-wise consumption, accessory rules, T&A dates) and recipes for wiring plans to standard PO, subcontracting, MO, project and delivery, with greps to verify each against Odoo's standard source. Load when writing or reviewing code for this module.
---

# Odoo 19 Garment Planning — playbook

Source of truth for Odoo behaviour:
`/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons`.
Never use `custom_addons/` as a reference — unrelated projects.

## 1. Formulas — keep them in `models/garment_calc.py` (pure Python)

Pure functions, so `test_garment_calc.py` can test every edge case without ORM setup.

```python
import math

def required_kg(kg_per_dozen, qty_dozen, yield_pct=100.0):
    if yield_pct <= 0:
        raise ValueError("yield must be > 0")
    return kg_per_dozen * qty_dozen / (yield_pct / 100.0)

def gross_up(need, loss_pct, method="gross_up"):
    loss = loss_pct / 100.0
    if method == "markup":
        return need * (1 + loss)
    if loss >= 1:
        raise ValueError("loss must be < 100%")
    return need / (1 - loss)

def units_needed(qty, unit_size):
    """Bags, cones, cartons: always round up."""
    return math.ceil(round(qty / unit_size, 6)) if unit_size else 0

def tna_days(required_qty, plan_per_day):
    return math.ceil(required_qty / plan_per_day) if plan_per_day > 0 else 0

def cutting_split(required, actual_cut, rejected):
    good = max(actual_cut - rejected, 0)
    return {"good": good, "excess": max(good - required, 0), "short": max(required - good, 0)}
```

`round(…, 6)` before `ceil` stops `250/25 = 10.000000001` becoming 11 bags.

Chain for fabric need (worked scenario in 01 §4):
`dyed_kg = Σ pcs × kg_per_piece(size)` → `grey_kg = gross_up(dyed_kg, dyeing_loss)` →
`yarn_kg = gross_up(grey_kg, knitting_loss)` → per yarn line `× share_pct`.

## 2. Recipes

### Hold garment MOs in draft (AD-4a)
Hook: `mrp/models/stock_rule.py:35` `_should_auto_confirm_procurement_mo(self, p)`;
called from `_run_manufacture` after `create`. Return `False` for garments only.
**Trap:** `_run_manufacture` skips MO creation when no BOM → ensure a skeleton BOM before `super().action_confirm()`.

### Yarn RFQ
```python
self.env['purchase.order'].create({
    'partner_id': vendor.id,
    'origin': f"{plan.name} / {plan.sale_order_id.name}",
    'garment_plan_id': plan.id,
    'order_line': [Command.create({
        'product_id': line.product_id.id,
        'product_qty': line.procure_qty,
        'date_planned': line.procurement_date,
        'analytic_distribution': {str(plan.analytic_account_id.id): 100},
        'garment_yarn_line_id': line.id,
    }) for line in lines],
})
```
Stock check: `product.with_context(warehouse_id=wh.id).free_qty` (`stock/models/product.py:77`).
UoM field name on PO line: grep `purchase/models/purchase_order_line.py` before setting it — let it default from the product otherwise.

### Subcontract BOM (knitting or dyeing)
```python
self.env['mrp.bom'].create({
    'product_tmpl_id': dyed.product_tmpl_id.id,
    'product_id': dyed.id,                 # colour variant
    'type': 'subcontract',
    'subcontractor_ids': [Command.set(dye_mill.ids)],
    'product_qty': 1.0,
    'bom_line_ids': [Command.create({
        'product_id': grey.id,
        'product_qty': gross_up(1.0, dyeing_loss_pct),
    })],
    'garment_bom_role': 'dyeing',
})
```
Evidence: `mrp_subcontracting/models/mrp_bom.py:12-14`. Component product needs route
`mrp_subcontracting.route_resupply_subcontractor_mto` (`mrp_subcontracting/data/mrp_subcontracting_data.xml:7`).
Receiving the PO creates the subcontract MO: `mrp_subcontracting/models/stock_picking.py:143`.
Dyeing charge = vendor price on the dyed product (`seller_ids`) → PO price and BoM Overview cost.

### Variant-specific final BOM lines
`mrp.bom.line.bom_product_template_attribute_value_ids` = the **garment template's**
`product.template.attribute.value` records (colour and/or size). Explode skips
non-matching lines (`mrp/models/mrp_bom.py:450`). One line per colour×size for
dyed fabric (qty = kg/pc of that size, product = dyed variant of that colour).

### T&A dates
```python
calendar = task.company_id.resource_calendar_id
end_dt = calendar.plan_days(tna_days(qty, per_day), start_dt, compute_leaves=True)
```
Signature: `resource/models/resource_calendar.py:894`. Test with a public holiday inside
the range and assert whether day 1 counts — do not assume.

### Cutting post
Update the garment MO raw move of the dyed-fabric variant with actual consumption;
rejects → `stock.scrap` with `production_id` (`mrp/models/stock_scrap.py:10`), `scrap_qty`.

### SO ↔ MO links (read, don't rebuild)
`mrp.production.sale_line_id` (`sale_mrp/models/mrp_production.py:14`),
`sale.order.mrp_production_ids` (`sale_mrp/models/sale_order.py:14`),
`stock.reference` replaces `procurement.group` (`stock/models/stock_reference.py:5`).

### Order project hub (one helper for every document)
```python
def _garment_link_document(self, vals):
    """self = garment.plan; call on every create() of PO / picking / MO / BOM from the plan."""
    vals.setdefault('garment_plan_id', self.id)
    if self.project_id:
        vals.setdefault('project_id', self.project_id.id)   # PO, picking, MO have project_id
    return vals
```
Fields: `purchase.order.project_id` (`project_purchase/models/purchase_order.py:9`),
`stock.picking.project_id` (`project_stock/models/stock_picking.py:9`),
`mrp.production.project_id` (`project_mrp/models/mrp_production.py:9`).
`mrp.bom` has `project_id` too (`project_mrp/models/mrp_bom.py:9`) — setting it makes MOs of that BOM inherit it.
Project + analytic account: the plan calls `template.action_create_from_template(values)`
(`project/models/project_project.py:1433`) with `sale_line_id`, `reinvoiced_sale_order_id`, `account_id`
(AD-14 revised). Never put `project_id` on shared stage BOMs: `project_mrp` copies it to every MO (AD-18).
When releasing, write `bom_id` and `project_id` in the same `write()`.
Subcontract documents created by `purchase.order.button_confirm` are found with
`po.order_line.move_ids.move_orig_ids.production_id` and `production.move_raw_ids.move_orig_ids.picking_id`.

### Gantt (Enterprise target)
```python
vals.update(planned_date_begin=start_dt, date_deadline=end_dt)   # project_enterprise task Gantt
```
```xml
<gantt date_start="planning_date" date_stop="deadline" default_group_by="dye_mill_id"/>
```
`date_start`/`date_stop` are the required attributes (`web_gantt/static/src/gantt_arch_parser.js:338`).

### Quality points (data, not code)
`quality.point`: `product_ids`, `picking_type_ids`, `test_type_id`, `failure_location_ids`
(`quality/models/quality.py:45-70`). Ship points for yarn receipts, knitter/dye-mill receipts and the
final garment check (`quality_mrp`); failed goods go to a quarantine location.

### Install = full setup (see 11_INSTALL_AND_SETUP.md)
```python
def post_init_hook(env):                       # manifest: 'post_init_hook': 'post_init_hook'
    env['res.config.settings'].create({
        'group_product_variant': True, 'group_uom': True,
        'group_stock_production_lot': True, 'group_lot_on_delivery_slip': True,
        'group_stock_multi_locations': True, 'group_stock_adv_location': True,
        'group_mrp_routings': True, 'group_analytic_accounting': True,
    }).execute()                                # base/models/res_config.py:350
    env.ref('stock.route_warehouse0_mto').active = True   # archived by default
    env['res.company'].search([])._garment_apply_setup()  # idempotent, also a Settings button
```
Role groups imply standard app groups so one role = working access:
```xml
<record id="group_garment_user" model="res.groups">
    <field name="name">User</field>
    <field name="privilege_id" ref="privilege_garments"/>
    <field name="implied_ids" eval="[Command.link(ref('sales_team.group_sale_salesman')),
        Command.link(ref('purchase.group_purchase_user')), Command.link(ref('stock.group_stock_user')),
        Command.link(ref('mrp.group_mrp_user')), Command.link(ref('project.group_project_user')),
        Command.link(ref('quality.group_quality_user'))]"/>
</record>
<record id="group_garment_manager" model="res.groups">
    <field name="user_ids" eval="[Command.link(ref('base.user_admin'))]"/>   <!-- never write base.user_admin -->
</record>
```
Settings fields: company-related, never prefixed `default_`.

## 3. Verify before you claim

```bash
A=/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons
grep -n "def _should_auto_confirm_procurement_mo" -A4 $A/mrp/models/stock_rule.py
grep -n "No BOM" $A/mrp/models/stock_rule.py
grep -n "'subcontract'" $A/mrp_subcontracting/models/mrp_bom.py
grep -n "def plan_days" $A/resource/models/resource_calendar.py
python3 -c "import ast;print(ast.literal_eval(open('$A/<module>/__manifest__.py').read())['license'])"   # OEEL-1 = Enterprise
```

## 4. Traps

- `_sql_constraints` ignored in 19 → `models.Constraint` / `models.UniqueIndex`.
- `res.groups` has `privilege_id`, not `category_id`; users field `group_ids`.
- `domain=` on a Many2one (e.g. approved lab dips) is only a UI hint → add `@api.constrains`.
- `@api.onchange` won't run for plans created from `action_confirm` → compute/`create()`.
- `sudo()` searches ignore company rules → always add `company_id` to domains.
- Float compare quantities with `product_uom.compare(a, b)`.
- New stored field → bump `__manifest__.py` version.
- Enterprise target: only `project_enterprise`, `quality_mrp`, `mrp_account_enterprise` in `depends`; justify any other `OEEL-1` dependency. One module only.
- A plan-created PO/picking/MO without `project_id` drops out of profitability silently.
- No country, currency or tax hard-coded (international module).
- Re-run `python3 tools/module_inventory.py` after any Odoo source update; it fails loudly if a curated module disappeared.

## 5. Fresh-install loop

See CLAUDE.md "Environment". Run after every phase: fresh `-i`, `--test-enable`, 0 failures.
