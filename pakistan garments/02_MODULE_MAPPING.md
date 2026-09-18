# 02 — Odoo Module Mapping: Standard vs Customise vs New

Rechecked 2026-09-14 against **all 1,451 modules** of Odoo 19.0 Enterprise build 2026-06-26
(`odoo/addons`, every `__manifest__.py`). Full per-module verdicts:
[09_ODOO_MODULE_INVENTORY.md](09_ODOO_MODULE_INVENTORY.md) and `odoo19_module_inventory.csv`.
How the modules link to each other: [10_ERP_INTEGRATION_MAP.md](10_ERP_INTEGRATION_MAP.md).
What installing the module installs, switches on and grants: [11_INSTALL_AND_SETUP.md](11_INSTALL_AND_SETUP.md).

**Decisions**

- **One new module: `dotbd_garment_planning`.** All garment features live in it; no bridge modules.
- **International version.** No country, currency or tax logic in the module; the client's
  `l10n_<country>` localisation is configuration.
- **Odoo 19 Enterprise target** (client confirmed 2026-09-14). The module depends on Enterprise apps
  where they replace custom work: Gantt (`project_enterprise`/`web_gantt`), inspections (`quality_mrp`),
  production cost analysis (`mrp_account_enterprise`).

Legend: **Use** = works as is · **Configure** = settings/master data · **Customise** = inherited by
`dotbd_garment_planning` · **New** = new model in `dotbd_garment_planning`.

---

## A. Inventory summary

| Verdict | Modules | Examples |
|---|---|---|
| Core — install | 58 | sale, purchase, stock, mrp, mrp_subcontracting, project, sale_project, project_purchase, project_stock, account, analytic; Enterprise: project_enterprise (Gantt), quality_control, quality_mrp, mrp_account_enterprise, account_accountant, account_reports, currency_rate_live, account_3way_match |
| Recommended | 4 | purchase_requisition, stock_picking_batch, mrp_workorder, mrp_workorder_hr_account |
| Optional | 15 | client-country `l10n_<country>`, mrp_subcontracting_dropshipping, mrp_plm, documents, stock_barcode, crm, account_budget, maintenance |
| Installed automatically | 119 | dependencies and auto-install bridges |
| Checked, not needed | 24 | mrp_mps, planning, approvals, repair, product_expiry, timesheets, payroll, web_studio |
| Not relevant | 1,231 | POS, website, marketing, helpdesk, rental, subscriptions, other-country localisations, tests, themes |
| **Total** | **1,451** | Community 693 · Enterprise 754 · other 4 |

## B. Modules used, by role

### Customise (inherited by the one module)

| Module | Edition | What we add |
|---|---|---|
| `sale` / `sale_management` | CE | export fields, dozens, plan service line, plan creation on confirm, analytic naming |
| `product` | CE | `garment_item_type`, yarn count/content, fabric type, bag capacity |
| `purchase` | CE | plan references; POs created by the plan with `project_id` |
| `stock` | CE | `stock.rule` draft hold for garment MOs; delivery guard; plan refs on transfers |
| `mrp` | CE | plan refs on MO/BOM; generated fabric, dyeing and final BOMs; release |
| `project` | CE | T&A fields and date/delay computation on tasks |
| `project_mrp` | CE | order project written on every plan MO |
| `project_purchase` | CE | order project written on every plan PO → analytic automatic |
| `project_stock` | CE | order project written on every plan transfer |
| `mrp` BoM Overview report | CE | labour and other-cost lines in the cost hierarchy |

### Configure / Use (standard)

| Module | Edition | Role |
|---|---|---|
| `sale_stock`, `sale_mrp`, `purchase_stock`, `purchase_mrp`, `sale_purchase_stock` | CE | order → MO → delivery; PO ↔ MO/SO links |
| `product_matrix`, `sale_product_matrix`, `purchase_product_matrix` | CE | colour × size grids on sales and purchase orders |
| `sale_project` | CE | order project + analytic account from the T&A project template on confirmation |
| `mrp_subcontracting`, `mrp_subcontracting_purchase`, `mrp_subcontracting_account` | CE | knitting and dyeing subcontracting with valuation |
| `mrp_account`, `stock_account` | CE | MO cost, work-centre cost, valuation |
| `stock_landed_costs`, `mrp_landed_costs`, `mrp_subcontracting_landed_costs` | CE | freight/duties into yarn, fabric, MO cost |
| `project_account`, `project_mrp_account`, `project_stock_account` | CE | project profitability panel per order |
| `account`, `analytic` | CE | invoices, bills, multi-currency, analytic plan "Export Orders" |
| `uom`, `resource`, `hr`, `contacts`, `mail`, `base_import`, `spreadsheet_dashboard` | CE | dozens/kg, calendars/holidays, departments, vendors, chatter, imports, dashboards |
| `purchase_requisition` | CE | blanket orders with yarn suppliers / dye mills (recommended) |
| `stock_picking_batch` | CE | group deliveries per export shipment (recommended) |
| `project_enterprise` + `web_gantt` | EE | Gantt of T&A tasks and of garment / fabric / dyeing plans (**module depends**) |
| `quality_control`, `quality_mrp`, `mrp_subcontracting_quality` | EE | inspection points on yarn, knitter and dye-mill receipts and final garment check (**module depends** on `quality_mrp`) |
| `mrp_account_enterprise`, `mrp_subcontracting_account_enterprise` | EE | MO cost analysis used by the BOM cost report (**module depends**) |
| `mrp_workorder`, `mrp_workorder_hr_account` | EE | shop-floor work orders, labour cost (recommended) |
| `account_accountant`, `accountant`, `account_reports`, `currency_rate_live`, `account_3way_match` | EE | full accounting, live rates, bills only for received goods (configure) |
| `l10n_<country>` (+ `_reports`) | CE/EE | client country's chart of accounts & taxes (optional, per client) |

---

## C. Requirement → solution

Client references: **Client spec §N p.P** = section and page of the client's file `Garments Manufactring Planning Module.docx` (map in 01 §0).

### Sales Order

Client spec §3–§4 p.2–4, §42 p.29–33.

| ID | Solution | Type |
|---|---|---|
| SO-01 | Variants Colour × Size [× Style]; `sale_product_matrix` grid | Configure |
| SO-02 | `sale.order.line.garment_qty_dozen` (stored compute) | Customise |
| SO-03 | `commitment_date` | Use |
| SO-04 | Export fields on `sale.order` | Customise |
| SO-05 | Analytic account created with the order project (L2); module names it `EXPORT/<CUSTOMER>/<ORDER>` (no separate "Export Orders" analytic plan: AD-11, 03 G-15) | Configure + Customise |
| SO-06 | MTO + Manufacture → MO per SO line with `sale_line_id`/`move_dest_ids` (L4, L5); skeleton BOM before confirm; MOs held draft; plan created after confirm | Use + Customise |
| SO-07 | Unique active plan per SO (`models.UniqueIndex`); re-plan = manager revision | New |

### Garment Plan

Client spec §5 p.4–5, §35 p.23, §37 p.25–26, §39 p.27–28.

| ID | Solution | Type |
|---|---|---|
| PLN-01 | `garment.plan` + `garment.plan.line` | New |
| PLN-02 | Plan form with five stage tabs | New |
| PLN-03 | Stored stage-status computes; Order Status kanban | New |
| PLN-04/05 | States per stage, group-gated buttons, `mail.thread`, field locks | New |
| PLN-06 | Order project on every document (L6, L8, L10) + `garment_plan_id` (L20) | Customise |

### Stage 1 — Yarn / Grey Fabric

Client spec §6–§11 p.5–9.

| ID | Solution | Type |
|---|---|---|
| YRN-01..03 | `garment.fabric.plan` + yarn lines; loss formula configurable | New |
| YRN-04 | `product.free_qty` → procurement qty | New (reads standard) |
| YRN-05 | Standard POs grouped by vendor, `project_id` + refs; blanket order prices via `purchase_requisition` | Customise + Configure |
| YRN-06 | Standard fabric BOM generated | Customise |
| YRN-07 | In-house MO or subcontract BOM + PO to knitter (L11); optional supplier → knitter dropship | Use |
| YRN-08 | Sent/received/balance from transfers (L12); rejection/wastage fields; Rejected location | Customise |
| YRN-09 | Reports | New |

### Stage 2 — Time & Action

Client spec §12–§15 p.9–11.

| ID | Solution | Type |
|---|---|---|
| TNA-01 | Order project from `sale_project` (L1) | Configure |
| TNA-02 | Activity list = standard **project template** tasks (L3), one template per buyer if needed | Configure |
| TNA-03 | T&A fields on `project.task` | Customise |
| TNA-04 | `resource.calendar.plan_days(..., compute_leaves=True)` | Customise |
| TNA-05 | Delay days, report; standard task Gantt (`planned_date_begin`/`date_deadline`) + Gantt views of plans | New + Use |

### Stage 3 — Dyeing

Client spec §16–§21 p.12–15.

| ID | Solution | Type |
|---|---|---|
| DYE-01..04 | `garment.dyeing.plan` + lines | New |
| DYE-05 | `garment.lab.dip` register (files optionally in `documents`) | New |
| DYE-06 | Dyed fabric colour variants with subcontract BOM (dye mill); PO with `project_id`; grey resupply (L11, L12) | Use + Customise |
| DYE-07 | Computed tracking + rejection/shortage fields; dye-mill receipt quality checks (EE) | Customise |
| DYE-08 | Dyeing + vendor analysis reports | New |

### Stage 4 — Cutting

Client spec §22–§26 p.15–18.

| ID | Solution | Type |
|---|---|---|
| CUT-01..04 | `garment.cutting.plan` + lines; `garment.size.consumption` | New |
| CUT-04 | Post actual fabric to MO raw move; rejects → `stock.scrap` | Customise |
| CUT-05 | Reconciliation from stock moves | New |

### Stage 5 — Final BOM & cost

Client spec §27–§31 p.18–21.

| ID | Solution | Type |
|---|---|---|
| BOM-01/02 | Standard BOM with variant-specific lines, generated from plan | Customise |
| BOM-03 | `garment.accessory.rule` (8 methods) | New |
| BOM-04 | Standard multi-level BOM | Use |
| BOM-05 | BoM Overview (+subcontract cost L16) extended; landed costs; labour (L17); MO cost analysis (EE) | Customise + Use |

### MO, production, delivery, profitability

Client spec §32–§34 p.21–22, §42 p.29–33.

| ID | Solution | Type |
|---|---|---|
| MO-01 | Release: final BOM on draft MOs, non-linear accessory qty, confirm | New |
| MO-02 | Work centres Cutting/Sewing/QC/Packing; quality points on receipts and garment MOs (`quality.point` `product_ids`, `picking_type_ids`) | Configure |
| MO-03 | FG per variant | Use |
| DEL-01 | L5 reservation; shipments grouped with `stock_picking_batch` | Use |
| DEL-02 | Delivery guard + override group | Customise |
| ANA | Project profitability (L7, L9, L19) + analytic reports | Use |

---

## D. The one new module: `dotbd_garment_planning`

| Feature area | New models | Inherits |
|---|---|---|
| Configuration | `garment.loss.formula`, `garment.size.consumption`, `garment.accessory.rule`, `garment.lab.dip` | `product.template`, `res.partner`, `res.company`, `res.config.settings` |
| Order & plan | `garment.plan`, `garment.plan.line` | `sale.order`, `sale.order.line`, `stock.rule` |
| Stage 1 | `garment.fabric.plan`, `garment.fabric.plan.yarn` | `purchase.order(.line)`, `mrp.bom` |
| Stage 2 | — (standard project templates) | `project.project`, `project.task` |
| Stage 3 | `garment.dyeing.plan`, `garment.dyeing.plan.line` | `purchase.order(.line)`, `mrp.bom` |
| Stage 4 | `garment.cutting.plan`, `garment.cutting.plan.line` | `mrp.production`, `stock.scrap` usage |
| Stage 5 | `garment.final.bom` | `mrp.bom`, `mrp.production` |
| Controls & hub | — | `stock.picking` (guard, project), `mrp.production` (project, plan) |
| Reports | SQL-view report models (RPT-1…8) | `report.mrp.report_bom_structure` |

13 new business models + report views, 14 inherited models, one manifest, one install.

## E. What we do not build (standard already does it)

Gantt engine, quality checks, MO cost analysis, order project and analytic account creation, T&A template copy, stock valuation, landed
costs, subcontract resupply and subcontract MO, work-order costing, multi-level BOM explosion,
MO ↔ SO link, delivery reservation, vendor bills and 3-way match, analytic lines, project
profitability, Gantt, colour/size grid entry, live currency rates, localisation.
