# 07 — Implementation Guide: `dotbd_garment_planning`

Build order = [04_PLAN.md](04_PLAN.md) phases. Decisions = [06_ARCHITECTURE.md](06_ARCHITECTURE.md).
Client references: **Client spec §N p.P** = section and page of `Garments Manufactring Planning Module.docx` (map in 01 §0). Model → client section:
`sale.order` §3–§4 p.2–4, §42 p.29–33 · `garment.plan` §5 p.4–5, §35 p.23, §39 p.27–28 · `garment.fabric.plan` §6–§10 p.5–8 ·
`project.task` T&A §12–§15 p.9–11 · `garment.dyeing.plan`, `garment.lab.dip` §16–§20 p.12–14 · `garment.cutting.plan`
§22–§26 p.15–18 · `garment.final.bom`, `garment.accessory.rule` §27–§31 p.18–21 · `mrp.production` release §32–§33 p.21–22 ·
`stock.picking` guard §34 p.22 · reports §11, §15, §21, §36 · stage workflows §37 p.25–26 · config models §38 p.26–27.
Calculations & recipes = [SKILL.md](.claude/skills/odoo19-garment-planning/SKILL.md).

---

## 1. Module layout (as built, 2026-09-14)

Source: [addons/dotbd_garment_planning](addons/dotbd_garment_planning). Deviations from the original design are
recorded in 06 (AD-4b, AD-8, AD-10, AD-11, AD-14 revised; AD-17…AD-19 new). In short: no service product line on
orders (the plan creates the project from the template), no "Export Orders" analytic plan, stage BOMs per 100 units,
reports as list/pivot on the planning models plus one SQL view.

```
dotbd_garment_planning/
├── __manifest__.py, __init__.py, hooks.py        # post_init_hook: settings + _garment_apply_setup()
├── data/        ir_sequence · product (Colour, Size, categories, fabric types) · mrp_workcenter (4)
│                project_template (T&A template, 13 tasks) · garment_config (T&A Delay activity) · ir_cron
├── security/    garment_security.xml (2 privileges, 5 groups, company rules) · ir.model.access.csv
├── models/
│   ├── garment_calc.py           pure formulas (required kg, gross-up, bags, T&A days, cutting, 8 accessory methods)
│   ├── garment_config.py         fabric type, loss formula, yarn composition, size consumption, accessory rule, lab dip
│   ├── product.py                garment_item_type (auto storable, MTO+Manufacture), yarn/fabric fields
│   ├── res_company.py            company + settings fields, _garment_apply_setup(), partner role, rejected location, quality point code
│   ├── garment_plan.py           garment.plan (+ stage statuses, hub helpers, stage generation, re-plan), garment.plan.line
│   ├── garment_fabric_plan.py    garment.stage.mixin, garment.fabric.plan, garment.fabric.plan.yarn
│   ├── garment_dyeing_plan.py    garment.dyeing.plan (+ line)
│   ├── garment_cutting_plan.py   garment.cutting.plan (+ line, posting, reconciliation)
│   ├── garment_final_bom.py      garment.final.bom (BOM generation, release, cost structure), extra, cost line
│   ├── sale_order.py             confirm flow, skeleton BOMs, plan + project creation, export analytic name
│   ├── standard_documents.py     stock.rule draft hold, mrp.bom/production, purchase links, delivery guard, stock.move state refresh
│   ├── project_task.py           T&A fields, working-day dates (forward/backward), Gantt sync both ways, delay cron
│   └── import_templates.py       get_import_templates() for the 8 xlsx templates
├── report/      garment_dye_mill_report.py (SQL view) · garment_report_views.xml (RPT-1, yarn procurement, DYE-08)
│                garment_plan_report.xml (plan status PDF) · garment_reports.xml (PDF layouts RPT-1…8, yarn procurement, dye mill)
├── static/      description (icon, index.html) · xlsx (8 import templates)
├── views/       plan (form, list, kanban, gantt) · fabric · dyeing · cutting · final BOM · config · product · T&A · SO · PO/picking/MO/BOM/partner · settings · menus
└── tests/       common (worked scenario) · test_garment_calc · test_install · test_so_confirm · test_stages
                 test_final_bom_delivery · test_two_fabrics · test_reports · test_import_templates
                 test_security · test_ui (25 screens + profitability dashboard in Chrome, real PDFs)
```

Workspace tools: `tools/build_import_templates.py` (regenerate xlsx), `tools/load_demo_scenario.py` (demo / training
database with the worked order taken to production), `tools/md_to_docx.py` (user guide docx).

```
```

## 2. Manifest

```python
{
    'name': 'Garments Planning & Production',
    'version': '19.0.1.3.0',   # as built 2026-09-15; bump on every new stored field
    'category': 'Manufacturing/Manufacturing',
    'summary': 'SO-driven yarn, knitting, T&A, dyeing, cutting and final BOM planning',
    'depends': [
        'sale_management', 'sale_product_matrix', 'sale_mrp', 'sale_project', 'sale_margin',
        'purchase_stock', 'purchase_mrp', 'purchase_product_matrix', 'account_3way_match',
        'stock_landed_costs', 'mrp_landed_costs',
        'mrp_subcontracting_purchase', 'mrp_subcontracting_account', 'mrp_subcontracting_landed_costs',
        'mrp_account_enterprise',
        'project_enterprise', 'project_mrp_account', 'project_purchase', 'project_stock_account',
        'quality_mrp', 'mrp_subcontracting_quality',
        'accountant', 'account_reports', 'currency_rate_live',
        'hr', 'contacts',
        'spreadsheet_dashboard_mrp_account', 'spreadsheet_dashboard_stock', 'spreadsheet_dashboard_purchase_stock',
    ],
    'data': [...],
    'post_init_hook': 'post_init_hook',
    'license': 'OPL-1',
    'application': True,
}
```
Targets **Odoo 19 Enterprise** (client edition). The three `OEEL-1` dependencies replace custom work
(Gantt, inspections, cost analysis); all others are `LGPL-3`. This is the **only** module.
No country, currency or tax logic (international version).
**Installing this one module installs all 58 core apps and configures settings, data and user access** —
see [11_INSTALL_AND_SETUP.md](11_INSTALL_AND_SETUP.md). The `depends` list was checked to cover every core module.

## 3. Models & fields

### 3.1 Configuration

**`garment.loss.formula`** — `name`, `company_id`, `fabric_type_id`(opt),
`knitting_loss_pct`, `dyeing_loss_pct`, `cutting_allowance_pct`,
`method` [`gross_up` need ÷ (1−loss) | `markup` need × (1+loss)], `active`.

**`garment.size.consumption`** — `product_tmpl_id` (garment), `fabric_tmpl_id`
(dyed fabric), `size_value_id` (`product.attribute.value`), `kg_per_piece`.
Unique `(product_tmpl_id, fabric_tmpl_id, size_value_id)`.

**`garment.accessory.rule`** — `product_tmpl_id`, `sequence`, `component_id`,
`calc_method` [per_piece, per_dozen, percentage, fixed, per_colour, per_size,
per_order, consumption], `factor`, `pack_size`, `rounding` [none, up],
`colour_value_ids`, `size_value_ids`, `section` [fabric, accessory, packing].

**`garment.lab.dip`** (mail.thread) — `name`, `colour_value_id`, `partner_id`
(buyer), `dye_mill_id`, `submitted_date`, `approved_date`, `state`
[submitted, approved, rejected].

**T&A template** — no new model: a standard project template (`is_template`) whose tasks carry
the T&A fields (default plan/day, department, offset/duration, qty source). The plan copies it per order on
confirmation (AD-14; the original service-line design was dropped).

**`res.company`** (+settings) — `garment_colour_attribute_id`, `garment_size_attribute_id`, `garment_tna_template_id`,
`garment_tna_schedule_mode`, `garment_loss_formula_id`, `garment_rejected_location_id`, `garment_auto_rfq_on_approval`,
`garment_auto_confirm_yarn_po`, `garment_delivery_control`, `garment_bag_capacity_kg`, `garment_export_analytic_prefix`,
`garment_receipt_quality` (AD-25).

### 3.2 Inherited

| Model | Fields / methods |
|---|---|
| `product.template` | `garment_item_type` Selection, `yarn_count`, `yarn_content`, `fabric_type_id`, `bag_capacity` (default 25) |
| `res.partner` | `garment_vendor_role` Selection |
| `sale.order` | `is_export`, `export_country_id`, `export_reference`, `export_cost_center`, `shipment_ref`, `lc_contract_ref`, `garment_plan_id`; `action_confirm()`, `_garment_ensure_skeleton_boms()`, `_garment_create_plan()`, `_garment_create_project()`, `_prepare_analytic_account_data()` override |
| `sale.order.line` | `garment_qty_dozen` (stored compute) |
| `stock.rule` | `_should_auto_confirm_procurement_mo(p)` |
| `mrp.bom` | `garment_plan_id`, `garment_bom_role` [skeleton, fabric, dyeing, final] |
| `mrp.production` | `garment_plan_id`, `garment_plan_line_id`; `project_id` (from `project_mrp`) = order project |
| `purchase.order` / `.line` | `garment_plan_id`, `garment_stage`, `garment_yarn_line_id`, `garment_dyeing_line_id`; `project_id` (from `project_purchase`) set by the plan → analytic automatic |
| `stock.picking` | `garment_plan_id`; `project_id` (from `project_stock`) set by the plan; `button_validate()` guard |
| `project.project` | `garment_plan_id` |
| `project.task` | `garment_plan_id`, `tna_qty_source`, `tna_offset_days`, `tna_required_qty`, `tna_plan_per_day`, `tna_planned_start`, `tna_planned_end` (compute, store, readonly=False), `tna_actual_start`, `tna_actual_end`, `department_id`, `tna_status`, `tna_delay_days` |

### 3.3 Planning

**`garment.plan`** (mail.thread, mail.activity.mixin) — `name`, `sale_order_id`,
`partner_id`(rel), `commitment_date`(rel), `company_id`, `revision`, `state`
[draft, running, done, superseded, cancel], `line_ids`, `project_id`,
`analytic_account_id`, `fabric_plan_ids`, `dyeing_plan_ids`, `cutting_plan_ids`,
`final_bom_ids`, `production_ids`(compute), `purchase_order_ids`, stage status
fields (`yarn_status`, `fabric_status`, `tna_status`, `dyeing_status`,
`cutting_status`, `bom_status`, `mo_status`, `fg_status`, `delivery_status`,
all stored computes), `current_stage`, `planned_completion_date`,
`actual_completion_date`, `delay_days`.

```python
_sale_order_active_uniq = models.UniqueIndex(
    "(sale_order_id) WHERE state NOT IN ('cancel', 'superseded')",
    "An active garment plan already exists for this sales order.",
)  # signature: odoo/orm/table_objects.py:185 — confirm before first install
```

**`garment.plan.line`** — `plan_id`, `sale_line_id`, `product_id`,
`colour_value_id`, `size_value_id` (computed from variant attributes using the
company attributes), `qty_pcs`, `qty_dozen`, `production_id`, `qty_cut`,
`qty_produced` (MO), `qty_delivered` (`sale_line_id.qty_delivered`).

**`garment.fabric.plan`** — header fields YRN-01, `is_subcontracted`,
`knitter_id`, `bom_id`, `production_id`, `purchase_order_ids`, `yarn_line_ids`,
computed `qty_sent/qty_expected/qty_received/qty_balance`, stored
`rejected_qty`, `wastage_qty`, dates, `state` [draft, submitted, approved,
po_created, yarn_received, fabric_ready, done, cancel].

**`garment.fabric.plan.yarn`** — `product_id`, `yarn_count`(rel), `yarn_content`(rel),
`share_pct`, `yield_pct` (default 100), `kg_per_dozen`, `qty_dozen`,
`required_kg`, `bag_capacity`, `bags`, `free_qty`, `procure_qty`, `vendor_id`,
`procurement_date`, `deadline`, `purchase_line_id`, `qty_ordered`, `qty_received`.

**`garment.dyeing.plan`** — `plan_id`, `dye_mill_id`, `planning_date`,
`deadline`, `state` [draft, approved, fabric_sent, processing, received, done, cancel],
`line_ids`, `purchase_order_ids`.

**`garment.dyeing.plan.line`** — `colour_value_id`, `lab_dip_id`
(constraint: approved and same colour), `fabric_seq`, `dyed_product_id`,
`grey_product_id`, `qty_dozen`, `kg_per_dozen`, `required_kg`,
`grey_required_kg`, `bom_id`, `purchase_line_id`, computed `qty_sent`,
`qty_received`, stored `qty_rejected`, computed `shortage_kg`, `wastage_kg`,
dates, `delay_days`.

**`garment.cutting.plan`** — `plan_id`, `state` [draft, approved, started,
completed, reconciled], `line_ids`, reconciliation computes
`opening_kg, received_kg, available_kg, consumed_kg, wastage_kg, rejection_kg, remaining_kg`.

**`garment.cutting.plan.line`** — `plan_line_id`, `colour_value_id`,
`size_value_id`, `production_id`, `so_qty`, `planned_cut_qty`, `actual_cut_qty`,
`rejected_qty`, `good_qty`, `excess_qty`, `kg_per_piece`, `fabric_consumed_kg`,
`posted`.

**`garment.final.bom`** — `plan_id`, `product_tmpl_id`, `bom_id`,
`state` [draft, submitted, approved, released], `other_cost_per_dozen`,
`rule_ids` (related template rules, copyable per plan).

## 4. Key methods (sketches)

```python
# stock_rule.py — AD-4a
class StockRule(models.Model):
    _inherit = 'stock.rule'

    def _should_auto_confirm_procurement_mo(self, p):
        if p.product_id.garment_item_type == 'garment':
            return False
        return super()._should_auto_confirm_procurement_mo(p)
```

```python
# sale_order.py — SO-05/06
def action_confirm(self):
    garment_orders = self.filtered(
        lambda o: any(p.garment_item_type == 'garment' for p in o.order_line.product_id))
    garment_orders._garment_ensure_plan_service_line()  # sale_project creates project + analytic + T&A tasks
    garment_orders._garment_ensure_skeleton_boms()   # AD-4c: MTO skips MO without BOM
    res = super().action_confirm()
    for order in garment_orders:
        order._garment_create_plan()                 # uses order.mrp_production_ids (sale_mrp)
    return res
```

```python
# final BOM release — MO-01
def action_release(self):
    self.ensure_one()
    mos = self.plan_id.line_ids.filtered(
        lambda l: l.product_id.product_tmpl_id == self.product_tmpl_id
    ).production_id.filtered(lambda m: m.state == 'draft')
    mos.write({'bom_id': self.bom_id.id})    # P0: confirm draft MO recomputes move_raw_ids
    self._apply_non_linear_rules(mos)
    mos.action_confirm()
    self.state = 'released'
```

```python
# stock_picking.py — DEL-02
def button_validate(self):
    if not self.env.user.has_group('dotbd_garment_planning.group_garment_delivery_override'):
        self._garment_check_delivery_against_production()   # UserError per line over produced
    return super().button_validate()
```

## 5. Views & menus

```
Garments
├── Planning: Garment Plans · Order Status (kanban by current_stage) · Yarn & Fabric Plans
│             · Dyeing Plans · Cutting Plans · Final BOMs · T&A Tasks
├── Reporting: Production Planning · Yarn Requirement · Yarn Procurement · Fabric Planning
│              · Time & Action · Dyeing · Dye-Mill Vendors · Cutting · BOM Cost · Order Status
└── Configuration: Settings · Loss Formulas · Size Consumption · Accessory Rules · Lab Dips · T&A Templates
```

Plan form: statusbar-style **stage strip** (9 badges), notebook tabs per stage,
smart buttons (SO, MOs, POs, Subcontract receipts, Project, Deliveries, Analytic).
Views use `<list>`, `<chatter/>`; search `<group>` without `expand`/`string`.
Gantt views (`web_gantt`): garment plans (confirmation → delivery date, grouped by customer), fabric and
dyeing plans (planning date → deadline, grouped by vendor), T&A tasks (standard project Gantt).
Quality: data file with quality points for yarn receipts, knitter/dye-mill receipts and final garment check.

## 6. Security

`res.groups.privilege` "Garments Planning" (category Manufacturing) with groups
`group_garment_user`, `group_garment_planner`, `group_garment_manager`, `group_garment_costing`,
`group_garment_delivery_override`; set `privilege_id`, never `category_id`. Each group implies the
standard app groups (table in 11 §5); admin added via `user_ids` on the group.
Record rules `company_id in company_ids` on all plan models.

### 3.4 Models added for the detailed blueprint (*Detail Garmnets Development Project.docx*, 84 points)

| Model | File | Holds | Points |
|---|---|---|---|
| `garment.season`, `garment.brand`, `garment.style` | `garment_masters.py` | Season, brand and style masters, linked to the plan and the product | 5, 66 |
| `garment.process.type` | `garment_masters.py` | Dyeing / printing / embroidery / washing types | 66 |
| `garment.fabric.quality` | `garment_masters.py` | Construction, composition, count, GSM, width and the inspection tolerances (`garment_in_tolerance`) | 21 |
| `garment.defect` | `garment_masters.py` | Defect master per category, used on rolls, embroidery lines and rejections | 54 |
| `garment.carton.type` | `garment_masters.py` | Carton size, computed CBM, empty weight, pieces per carton | 48, 49 |
| `garment.wastage.rule` | `garment_masters.py` | Wastage % per process, fabric type, product, vendor and date; `garment_allowed_pct()` scores specificity (vendor 4, product 2, fabric type 1) and the loss formula is the fallback | 67 |
| `garment.yarn.packaging` | `garment_yarn.py` | Standard bag in LBS/kg/g; `weight_kg` converts through the unit tree (Odoo 19 has no UoM categories: compare `parent_path` roots) | 11 |
| `garment.yarn.bag` | `garment_yarn.py` | Bag register: number, lot, spinner, standard and actual kg, difference | 13 |
| `garment.yarn.allocation` (+ line) | `garment_yarn.py` | Yarn issued to a knitter, allowed wastage, expected fabric, actual output, variance | 14 |
| `garment.yarn.return` (+ line) | `garment_yarn.py` | Yarn coming back, with a real incoming `stock.picking` | 18 |
| `garment.fabric.roll` | `garment_roll.py` | Roll register for grey and dyed fabric: weight, length, GSM, width, shrinkage, shade, defects, tolerance flag, result | 23, 24, 30, 79 |
| `garment.cutting.marker` (+ ratio line) | `garment_cutting_extra.py` | Lay length, layers, efficiency, size ratio, pieces per layer, kg per piece | 33 |
| `garment.cut.piece` | `garment_cutting_extra.py` | Cut bundles per colour and size with their stock location and stage | 35, 51 |
| `garment.embroidery.plan` (+ line) | `garment_embroidery_plan.py` | Optional embroidery / printing stage with the vendor order, sent / received / rejected pieces, rate, cost, quality | 36–39 |
| `garment.packing.plan`, `garment.packing.carton` (+ content line) | `garment_packing_plan.py` | Packing plan, numbered cartons, weights, CBM, link to the delivery | 48–50 |
| `garment.rejection` | `garment_rejection.py` | Rework / downgrade / scrap / return decision with the real stock documents and the signature | 52 |
| `garment.tracking.report`, `garment.wastage.report`, `garment.vendor.performance` | `report/garment_analysis_reports.py` | SQL views: stage rows per order, allowed against actual wastage, vendor on-time and lead time | 61, 62, 63 |

Extended existing models: `garment.plan` (style, season, brand, production manager, customer PO, embroidery and
packing plans, embroidery / packing status, ten stage statuses), `garment.plan.line` (embroidered, packed, balance),
`garment.fabric.plan.yarn` (packaging, allowed wastage %, required + wastage, bags), `garment.cutting.plan`
(issued, returned, variance, allowed against actual wastage, markers, cut pieces), `purchase.order.line`
(fabric quality, construction, count, GSM, width), `project.task` (client status list, hold reason, balance qty,
dependencies), `res.company` (roll weight, lot tracking, stage locations, nine quality points),
`stock.location` (`garment_stage_code`), and the stage mixin (approved by / on, change reason).

## 7. Reports

- SQL-view models: `_auto = False`, `init()` with `tools.drop_view_if_exists` + `CREATE OR REPLACE VIEW`.
- PDF: `ir.actions.report` with `group_ids`; keep `template_id` short (check 63-char identifier budget).
- RPT-7: inherit `report.mrp.report_bom_structure`, extend `_get_bom_data` to add labour (work-centre `costs_hour`) and `other_cost_per_dozen` lines; subcontract cost already provided by `mrp_subcontracting`.

## 8. Tests (Definition of done per phase)

| File | Must cover |
|---|---|
| `test_garment_calc.py` | required KG with yield; bags ceil (250/25=10, 208.3/25=9); gross-up vs markup; carton ceil 1010/20=51; T&A days ceil; zero/negative guards |
| `test_so_confirm.py` | confirm creates 1 plan, 6 draft MOs with `sale_line_id`; skeleton BOM created; second confirm/copy blocked; non-garment SO untouched |
| `test_fabric_plan.py` | stock covers part of need; RFQ grouped by vendor with refs; subcontract BOM & PO; received/balance from pickings |
| `test_tna.py` | template tasks copied to order project; holiday inside range extends end; backward schedule; delay days; `planned_date_begin`/`date_deadline` written for the task Gantt |
| `test_dyeing.py` | lab dip must be approved/same colour; PO to dye mill resupplies grey; partial receipt; rejection & wastage |
| `test_cutting.py` | good/excess/reject; posting updates MO raw move; scrap created; reconciliation = 0 |
| `test_final_bom.py` | variant lines per colour/size; each of 8 methods; release confirms MOs with final BOM |
| `test_delivery_guard.py` | block over-delivery; override group allowed |
| `test_order_hub.py` | every plan-created PO, subcontract PO, resupply/receipt transfer, MO and BOM has the order `project_id` and `garment_plan_id`; profitability panel lists them |
| `test_security.py` | planner cannot approve; locked fields after approval |
| `test_install.py` | fresh DB: settings groups active, MTO route active, resupply per warehouse, Rejected location + the nine quality points, attributes/work centres/T&A template/service product exist, admin is Manager, a Garment User can open Sales/Purchase/Inventory/MRP/Project/Quality, setup re-run creates no duplicates |
| `test_masters.py` | wastage rule fallback and specificity, date ranges, percentage constraint, fabric quality tolerance, carton CBM, style/season/brand on the plan, defect uniqueness |
| `test_yarn_accountability.py` | LBS packaging converted to kg and used as the bag size, allowed wastage per yarn line, bag register generated once with the difference, allocation expected output and variance, yarn return creates the transfer carrying the plan |
| `test_rolls.py` | roll register opened from the received quantity, tolerance from the fabric quality, unique roll numbers, dyed rolls per colour, lot tracking switch, fabric quality on the purchase order line |
| `test_cutting_detail.py` | stage locations created once, marker pieces and kg per piece, bundles in the cutting location and moved to sewing, issued/returned variance and wastage against the rule |
| `test_embroidery.py` | stage optional, lines from the order, vendor order with plan/SO/project, sent / received / rejected states, more back than sent refused |
| `test_packing.py` | carton CBM, cartons cover the order and are not duplicated, gross = net + tare, packed state needs weights, packing list on the delivery |
| `test_rejection.py` | decision required before closing, scrap validated, return creates the delivery, supplier required, nine checkpoints present and not duplicated |
| `test_analysis.py` | nine stage rows per order, wastage allowed against actual per process, vendor performance over every garment purchase, dashboard action |

Run on a **fresh** database each phase:

```bash
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
createdb garment_test
../venv/bin/python -m odoo -c ../odoo.conf -d garment_test \
  --addons-path=<parent_of_module>,./odoo/addons \
  -i dotbd_garment_planning --test-enable --test-tags /dotbd_garment_planning \
  --stop-after-init --without-demo=1
```

Done = code + fresh install clean + tests green + TODO ticked + new decisions in 06.
