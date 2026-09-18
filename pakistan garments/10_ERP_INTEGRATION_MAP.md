# 10 — ERP Integration Map: how every module connects

Client requirement references (section and page of the client's file `Garments Manufactring Planning Module.docx`) are mapped in `01_CLIENT_REQUIREMENT_FLOW.md` §0 and per feature in `addons/dotbd_garment_planning/FEATURES.md` §16.

**One new module, `dotbd_garment_planning`**, holds every garment feature. It does not replace
standard apps; it **connects** them. Two records tie an order together:

1. **The order project** (`project.project`, created by standard `sale_project`) — the ERP hub.
   Every purchase, subcontract, stock and production document of the order carries its
   `project_id`, so analytic cost and profitability are standard.
2. **The Garment Plan** (`garment.plan`, new) — the control record: stages, calculations,
   approvals, status, and a `garment_plan_id` on every document it creates.

Edition: **Odoo 19 Enterprise** (confirmed). International by design: currency, taxes and chart of accounts come from the client's
standard localisation (`l10n_<country>`), never from the module.

All references: `odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons/…`, checked 2026-09-14.

---

## 1. Hub diagram

```mermaid
flowchart TB
    SO["Sales Order<br/>sale, sale_management, sale_product_matrix"]
    PRJ(("Order Project<br/>+ Garment Plan"))
    AA["Analytic account<br/>analytic, account"]
    TNA["T&A tasks<br/>project (+ project_enterprise Gantt)"]
    PO["Purchase Orders<br/>purchase, purchase_requisition"]
    SPO["Subcontract Orders<br/>mrp_subcontracting_purchase"]
    PK["Stock transfers<br/>stock, project_stock"]
    MO["Manufacturing Orders<br/>mrp, sale_mrp, project_mrp"]
    DEL["Delivery<br/>sale_stock"]
    INV["Invoices / Vendor bills<br/>account, account_3way_match"]
    LC["Landed costs<br/>stock_landed_costs, mrp_landed_costs"]
    QC["Quality checks<br/>quality_control, quality_mrp"]
    PROF["Project profitability<br/>project_account + bridges"]

    SO -->|sale_project: project from template| PRJ
    PRJ --> AA
    PRJ --> TNA
    PRJ -->|project_id| PO
    PRJ -->|project_id| SPO
    PRJ -->|project_id| PK
    PRJ -->|project_id| MO
    SO -->|sale_line_id, MTO| MO
    MO -->|move_dest_ids| DEL
    SPO -->|resupply picking + subcontract MO| PK
    PO --> INV
    SO --> INV
    LC --> PK
    LC --> MO
    QC --> PK
    QC --> MO
    PO --> PROF
    MO --> PROF
    PK --> PROF
    INV --> PROF
    AA --> PROF
```

## 2. Link table

| # | From → To | Standard link | Evidence | Set by |
|---|---|---|---|---|
| L1 | Sales order → Order project | `project.project.action_create_from_template` on the company T&A template with the values `sale_project` uses (`sale_line_id`, `reinvoiced_sale_order_id`, `partner_id`, `account_id`); `sale.order.project_id` written | `project/models/project_project.py:1433`, `sale_project/models/sale_order_line.py:183-245` | **Module** (`_garment_create_project`, AD-14 revised — no service line on the order) |
| L2 | Order project → Analytic account | `account_id` created from `order._prepare_analytic_account_data()` in the Project plan | `sale/models/sale_order.py:1992`, `analytic/models/analytic_plan.py:106` | **Module** creates it; export orders named `EXPORT/<CUSTOMER>/<SO>` (AD-11) |
| L3 | Project template → T&A tasks | Template tasks copied into the order project, `sale_line_id` written | `sale_project/models/sale_order_line.py:207-218` | **Standard**; module computes T&A dates and delay on the copied tasks |
| L4 | Sales order line → Garment MO | MTO + Manufacture procurement; `sale_line_id` on MO; SO smart button `mrp_production_ids` | `sale_mrp/models/stock_rule.py:9`, `sale_mrp/models/mrp_production.py:14`, `sale_mrp/models/sale_order.py:14` | **Standard**; module keeps MO draft (`mrp/models/stock_rule.py:35`) |
| L5 | Garment MO → Delivery | `move_dest_ids` from procurement → reservation on the SO delivery | `mrp/models/stock_rule.py:176-205` | **Standard** |
| L6 | MO → Order project | `mrp.production.project_id`; from procurement `values['project_id']` or BOM project | `project_mrp/models/mrp_production.py:9-15`, `project_mrp/models/stock.py` | **Module** writes the order project on garment, fabric and subcontract MOs |
| L7 | MO cost → Profitability | `_get_profitability_items` adds MO costs | `project_mrp_account/models/project_project.py:30` | **Standard** |
| L8 | Purchase order → Order project | `purchase.order.project_id`; PO line `analytic_distribution` computed from the project | `project_purchase/models/purchase_order.py:9`, `project_purchase/models/purchase_order_line.py:9-29` | **Module** sets `project_id` on yarn, accessory, knitting and dyeing POs |
| L9 | PO cost → Profitability | purchase items in profitability panel | `project_purchase/models/project_project.py:139` | **Standard** |
| L10 | Stock transfer → Order project | `stock.picking.project_id`; analytic entries if picking type `analytic_costs` | `project_stock/models/stock_picking.py:9`, `project_stock_account/models/stock_picking_type.py:9` | **Module** sets project on plan receipts, resupply and deliveries; config enables `analytic_costs` where wanted |
| L11 | Subcontract PO → Subcontract MO | Receipt creates and confirms subcontract MO, links references | `mrp_subcontracting/models/stock_picking.py:105-185` | **Standard** |
| L12 | Subcontract PO → Resupply transfer | `_get_subcontracting_resupplies()` | `mrp_subcontracting_purchase/models/purchase_order.py:22-25` | **Standard**; module reads it for sent/balance |
| L13 | MTO accessory PO → Sales order | SO/PO relation for MTO | `sale_purchase_stock` (auto-install) | **Standard** |
| L14 | Landed cost → Receipts / MOs | `stock.landed.cost.picking_ids`, `mrp_production_ids` | `stock_landed_costs/models/stock_landed_cost.py:41`, `mrp_landed_costs/models/stock_landed_cost.py:13` | **Standard** (config) |
| L15 | Vendor bill → Received quantity | `release_to_pay` 3-way match | `account_3way_match/models/account_move.py:23` | **Standard**, Enterprise (config) |
| L16 | Subcontract charge → BOM cost | vendor price of subcontracted product added to BoM Overview | `mrp_subcontracting/report/mrp_report_bom_structure.py:22-32` | **Standard**; module adds labour/other lines |
| L17 | Work-order labour → Analytic | employee analytic lines on work orders | `mrp_workorder_hr_account/models/mrp_workorder.py:18` | **Standard**, Enterprise |
| L18 | Quality point → Receipts / MOs | `quality.point.picking_type_ids`, `product_ids`, `failure_location_ids` | `quality/models/quality.py:45-70` | **Standard** (config, in scope): yarn, knitter, dye-mill receipts; final garment check |
| L19 | Customer invoice → Profitability | sale items in profitability | `sale_project/models/project_project.py:767` | **Standard** |
| L20 | Every garment document → Plan | `garment_plan_id` on SO, PO, MO, BOM, picking, project, task | new fields | **Module** |

## 3. Spec §39 traceability controls → links

| Control in client spec | Delivered by |
|---|---|
| Sales Order → Planning | L20 (`sale.order.garment_plan_id`, unique active plan) |
| Planning → MO | L4 + L20 |
| Planning → PO | L8 + L20 |
| Fabric → Yarn | fabric BOM components + yarn PO lines (L8, L11) |
| Grey Fabric → Dyeing | dyeing subcontract BOM + resupply transfer (L11, L12), lot on dyed fabric |
| Dyed Fabric → Cutting | cutting plan posts on MO raw move of the dyed lot |
| Cutting → Main MO | L20 on cutting lines + MO |
| Main MO → Finished Goods | standard MO finished moves |
| Finished Goods → Delivery | L5 |

## 4. What the module adds to connect (connector list)

| Connector | Where | Purpose |
|---|---|---|
| `_garment_ensure_skeleton_boms()` | `sale.order` before confirm | MTO needs a BOM to create L4 |
| `_should_auto_confirm_procurement_mo()` | `stock.rule` | L4 MOs stay draft until Final BOM |
| `_garment_create_plan()` / `_garment_create_project()` | `sale.order` after confirm | plan + lines, L1/L2/L3 order project from template, L6 project on MOs, plan + project on deliveries |
| `_garment_link_document(vals)` / `_garment_link_records(*recordsets)` | `garment.plan` | writes `project_id` + `garment_plan_id` on every PO and MO the plan creates, and on receipts, subcontract MOs and resupply transfers created when those POs are confirmed (`purchase.order.button_confirm`) (L6, L8, L10, L20). Stage BOMs get the plan only (AD-18) |
| `_prepare_analytic_account_data()` override | `sale.order` | L2 export naming |
| T&A date compute | `project.task` | L3 dates; writes `planned_date_begin`/`date_deadline` for the task Gantt |
| Delivery guard | `stock.picking.button_validate` | DEL-02 |

## 5. Result: management views that need no custom report

- **Project profitability** (L7, L9, L19): revenue vs purchases, subcontracting, production, stock costs per order.
- **Analytic reports** (L2, L8, L10, L17): costs by export order.
- **MO cost analysis** (`mrp_account_enterprise`, `mrp.report`) and **BoM Overview** (L16).
- Custom reports are only for garment-specific views (RPT-1…RPT-8).
