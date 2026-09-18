# 06 — Architecture: `dotbd_garment_planning` on Odoo 19

Client requirement references (section and page of the client's file `Garments Manufactring Planning Module.docx`) are mapped in `01_CLIENT_REQUIREMENT_FLOW.md` §0 and per feature in `addons/dotbd_garment_planning/FEATURES.md` §16.

All `file:line` references are to Odoo's standard source:
`odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons/…` (checked 2026-09-14).

---

## 1. Layers

```mermaid
flowchart TB
    subgraph NEW["NEW: dotbd_garment_planning (planning & control)"]
        GP[Garment Plan] --- FP[Yarn / Grey Fabric plan]
        GP --- TNA[T&A templates]
        GP --- DP[Dyeing plan + Lab dips]
        GP --- CP[Cutting plan + Size consumption]
        GP --- FB[Final BOM + Accessory rules]
        GP --- RP[Reports / SQL views]
    end
    subgraph CUST["CUSTOMISED standard models"]
        SO[sale.order / line] --- MO[mrp.production] --- BOM[mrp.bom]
        PO[purchase.order] --- PK[stock.picking] --- TK[project.task]
        SR[stock.rule hook] --- PT[product.template] --- BSR[BoM structure report]
    end
    subgraph STD["STANDARD Odoo 19 (unchanged)"]
        SALE[sale_stock] --- PUR[purchase_stock] --- STK[stock]
        MRP[mrp + sale_mrp + purchase_mrp] --- SUB[mrp_subcontracting_purchase]
        PRJ[project + project_mrp] --- ACC[mrp_account + analytic]
    end
    NEW --> CUST --> STD
    EE["Enterprise apps in depends: project_enterprise (Gantt), quality_mrp, mrp_account_enterprise"] -.-> STD
```

## 2. Material & document chain

```mermaid
flowchart LR
    Y[Yarn kg] -->|"PO (yarn supplier)"| YS[(Stock)]
    YS -->|"in-house: Fabric MO"| G[Grey fabric kg]
    YS -->|"subcontract: PO to knitter,<br/>yarn resupply route"| G
    G -->|"PO to dye mill (subcontract BOM<br/>per colour), grey resupply"| D[Dyed fabric kg / colour, lot]
    D -->|"consumed on garment MO,<br/>actuals posted by Cutting plan"| MOG[Garment MO per colour/size]
    A[Accessories & packing] -->|"PO"| MOG
    MOG -->|"work orders: Cutting, Sewing, QC, Packing"| FG[FG variant stock]
    FG -->|"MTO move_dest_ids"| DO[Delivery order]
```

## 3. Data model

```mermaid
erDiagram
    SALE_ORDER ||--o| GARMENT_PLAN : drives
    SALE_ORDER_LINE ||--|| GARMENT_PLAN_LINE : "one per variant line"
    GARMENT_PLAN ||--|{ GARMENT_PLAN_LINE : has
    GARMENT_PLAN_LINE ||--o| MRP_PRODUCTION : "garment MO"
    GARMENT_PLAN ||--o{ GARMENT_FABRIC_PLAN : "stage 1"
    GARMENT_FABRIC_PLAN ||--|{ GARMENT_FABRIC_PLAN_YARN : "yarn lines"
    GARMENT_FABRIC_PLAN_YARN }o--o| PURCHASE_ORDER_LINE : RFQ
    GARMENT_FABRIC_PLAN ||--o| MRP_BOM : "fabric BOM"
    GARMENT_PLAN ||--o| PROJECT_PROJECT : "T&A"
    PROJECT_PROJECT ||--o{ PROJECT_TASK : activities
    GARMENT_TNA_TEMPLATE ||--|{ GARMENT_TNA_TEMPLATE_LINE : activities
    GARMENT_PLAN ||--o{ GARMENT_DYEING_PLAN : "stage 3"
    GARMENT_DYEING_PLAN ||--|{ GARMENT_DYEING_PLAN_LINE : "colour x fabric"
    GARMENT_DYEING_PLAN_LINE }o--|| GARMENT_LAB_DIP : approved
    GARMENT_DYEING_PLAN_LINE }o--o| PURCHASE_ORDER_LINE : "dye-mill PO"
    GARMENT_PLAN ||--o{ GARMENT_CUTTING_PLAN : "stage 4"
    GARMENT_CUTTING_PLAN ||--|{ GARMENT_CUTTING_PLAN_LINE : "colour x size"
    GARMENT_CUTTING_PLAN_LINE }o--|| GARMENT_PLAN_LINE : cuts
    GARMENT_SIZE_CONSUMPTION }o--|| PRODUCT_TEMPLATE : "style x size"
    GARMENT_PLAN ||--o{ GARMENT_FINAL_BOM : "stage 5"
    GARMENT_FINAL_BOM ||--o| MRP_BOM : generates
    GARMENT_ACCESSORY_RULE }o--|| PRODUCT_TEMPLATE : "per style"
    GARMENT_PLAN ||--o| ACCOUNT_ANALYTIC_ACCOUNT : "export order"
    GARMENT_LOSS_FORMULA }o--|| RES_COMPANY : config
```

## 4. Key sequences

### 4.1 Confirm Sales Order

```mermaid
sequenceDiagram
    actor U as Merchandiser
    participant SO as sale.order
    participant R as stock.rule (MTO+Manufacture)
    participant MO as mrp.production
    participant GP as garment.plan
    U->>SO: action_confirm()
    SO->>SO: _garment_ensure_skeleton_boms()
    SO->>R: super() launches procurement per line
    R->>MO: create MO (sale_line_id, move_dest_ids, reference_ids)
    R->>R: _should_auto_confirm_procurement_mo(mo) -> False for garments
    Note over MO: MO stays DRAFT
    SO->>GP: _garment_create_plan(): plan + lines + project + analytic
    GP-->>SO: garment_plan_id
```

### 4.2 Release production

```mermaid
sequenceDiagram
    actor M as Planning Manager
    participant FB as garment.final.bom
    participant B as mrp.bom (final)
    participant MO as mrp.production (draft)
    M->>FB: action_approve()
    FB->>B: generate variant-specific lines
    M->>FB: action_release()
    FB->>MO: write bom_id = final BOM
    FB->>MO: apply non-linear accessory quantities
    FB->>MO: action_confirm()
    Note over MO: reservation, work orders, delivery chain are standard from here
```

## 5. Architecture decisions

| AD | Decision | Why / evidence | Alternatives rejected |
|---|---|---|---|
| AD-1 | Custom module is a **planning & control layer**; all physical and financial events are standard documents | Client principle spec §41; keeps valuation, subcontracting, reservation standard | Parallel yarn/fabric/dyeing ledgers — duplicates stock, breaks costing |
| AD-2 | **Product model**: `garment_item_type` on template. Yarn = product per count/content (kg). Grey fabric = product (kg). **Dyed fabric = template with Colour attribute** (variant per colour, lot tracked). **Garment = template with Colour × Size [× Style]** | Variant-specific BOM lines filter with `_skip_bom_line` (`mrp/models/mrp_bom.py:450`) | Colour as a text field — no stock per colour, no variant BOM |
| AD-3 | **One active `garment.plan` per SO**, enforced by `models.UniqueIndex` (`odoo/orm/table_objects.py:185`) on `sale_order_id` where not cancelled; "Re-plan" = new revision, manager only | SO-07; `_sql_constraints` is ignored in 19 | Python check only — race conditions |
| AD-4a | **Keep MTO + Manufacture on garments; hold MOs in draft** by overriding `stock.rule._should_auto_confirm_procurement_mo` (`mrp/models/stock_rule.py:35`), release on Final BOM approval | Procurement already sets `sale_line_id` (`sale_mrp/models/stock_rule.py:9`), `move_dest_ids`, `reference_ids` (`mrp/models/stock_rule.py:176-205`) → delivery reservation is standard (DEL-01) | Creating MOs by hand — must replicate `move_dest_ids`/references |
| AD-4b | ~~Fallback: garments MTS, plan creates MOs at release~~ **Not needed** — AD-4a proven in `tests/test_so_confirm.py` and `test_final_bom_delivery.py` (6 draft MOs with `sale_line_id`, released with the final BOM, delivery reserved) (2026-09-14) | — | — |
| AD-4c | **Skeleton BOM before confirm**: `_run_manufacture` skips MO creation when no BOM exists (`mrp/models/stock_rule.py`, "No BOM: skip MO creation"). `sale.order.action_confirm` ensures a skeleton BOM (routing only, role `skeleton`) per garment template before `super()` | Evidence in code | Requiring users to pre-build BOMs |
| AD-4d | MO merge is safe: `_make_mo_get_domain` (`mrp/models/stock_rule.py:153`) matches on `reference_ids` of the procurement, so MOs of two different SOs never merge | Evidence in code | — |
| AD-5 | **Knitting and dyeing use standard subcontracting**: BOM `type='subcontract'` + `subcontractor_ids` (`mrp_subcontracting/models/mrp_bom.py:12-14`); PO receipt creates & confirms subcontract MO (`mrp_subcontracting/models/stock_picking.py:143-185`); components sent via route `mrp_subcontracting.route_resupply_subcontractor_mto`. Dyeing loss = BOM component ratio `1 ÷ (1 − loss)` | Stock at subcontractor location stays valued; dye charge = vendor price, already in BoM cost (`mrp_subcontracting/report/mrp_report_bom_structure.py:22-32`) | Custom "fabric sent" documents |
| AD-6 | Sent/received/balance **computed** from pickings; only `rejected_qty`, `wastage_qty`, `shortage` explanations stored. Rejected goods received into a **Rejected** internal location | Rule 1 in CLAUDE.md | Stored duplicates of picking qty |
| AD-7 | **Cutting posts to the garment MO**: actual dyed-fabric consumption written on the MO raw move; rejects via `stock.scrap` with `production_id` (`mrp/models/stock_scrap.py:10`); excess pieces produced on the MO → FG stock | Costing and reconciliation from real moves | Separate cut-panel MO (only if bundle tracking is bought, G-04) |
| AD-8 | **Accessory rules** (as built): linear = per piece, per dozen, percentage, consumption **without** pack size or round-up → BOM lines, colour/size filter via `bom_product_template_attribute_value_ids` (`explode` multiplies `current_qty * line.product_qty`, `mrp/models/mrp_bom.py:453`). Non-linear = fixed, per colour, per size, per order, or any rule with pack size / round-up (cartons) → computed once per order (`garment.final.bom.extra`) and split over the matching MOs at release in whole units | BOM lines are linear by design; per colour/size counts are order-level | All-custom material list — loses BoM Overview and MO standard |
| AD-9 | **Approvals** = `state` Selection per stage, buttons gated by groups, `mail.thread` tracking, `write()` guard for locked fields per state; **revisions** by copy with `revision` + `superseded` state | PLN-04/05; simpler than `approvals` app | `approvals` (EE) — detached from plan data |
| AD-10 | **Reports** (as built): list/pivot views on the planning models themselves (RPT-1…6, 8); one SQL-view model `garment.dye.mill.report` (`_table_query`, pattern `purchase/report/purchase_report.py:55`) for DYE-08; QWeb PDF "Garment Plan Status". RPT-7 = multi-level cost structure stored on the final BOM (`garment.bom.cost.line`: material / subcontracting / manufacturing + other per dozen) plus a button to the standard BoM Overview | Fast, no stored duplicates of stock data | Stored report tables refreshed by cron; inheriting `_get_bom_data` (kept for the Complete package if the client wants it inside BoM Overview) |
| AD-11 | **Analytic via the order project**: the plan creates the order analytic account with the standard `sale.order._prepare_analytic_account_data` (`sale/models/sale_order.py:1992`), overridden only to name export orders `EXPORT/<CUSTOMER>/<SO>` with the cost centre as code. **No separate "Export Orders" plan**: a project's `account_id` must belong to the Project plan (`analytic/models/analytic_plan.py:106-118`). PO line distribution follows `purchase.order.project_id` (`project_purchase/models/purchase_order_line.py:9-29`) | SO-05, spec §42 | Writing distributions line by line |
| AD-12 | **One module, Odoo 19 Enterprise target**: all garment features in `dotbd_garment_planning`; client confirmed Enterprise (2026-09-14), so `depends` includes `project_enterprise` (task Gantt, `planned_date_begin` `project_enterprise/models/project_task.py:26`), `quality_mrp` (inspection points, `quality/models/quality.py:45-65`) and `mrp_account_enterprise` (`mrp.report` cost analysis, `mrp_account_enterprise/reports/mrp_report.py:8`). Gantt views on plan models need `date_start`/`date_stop` (`web_gantt/static/src/gantt_arch_parser.js:338`) | Less custom code, better UX; Odoo Online still excluded (custom module) | Community-compatible version — would need these three dependencies removed |
| AD-13 | **Order project is the ERP hub**: every PO, subcontract PO, transfer and MO the plan creates gets `project_id` (fields from `project_purchase`, `project_stock`, `project_mrp`) → standard profitability panel (`project/models/project_project.py:1053` + bridges). Full link list: [10_ERP_INTEGRATION_MAP.md](10_ERP_INTEGRATION_MAP.md) | Everything connected with standard fields | Custom profitability report |
| AD-14 | **T&A template = standard project template** (revised 2026-09-14): the plan calls the standard `project.project.action_create_from_template` (`project/models/project_project.py:1433`) on the company's T&A template and links it to the SO (`project_id`, `sale_line_id`, `reinvoiced_sale_order_id`) — the same values `sale_project` uses (`sale_project/models/sale_order_line.py:183-245`). Module adds T&A fields, working-day dates and delays | No zero-price service line on the client's quotation and invoice; no template model | Service product line added to every garment order (original design); `garment.tna.template` model |
| AD-15 | **International**: no country, currency or tax in code; client's `l10n_<country>` + multi-currency are configuration | User decision 2026-09-14 | Country-specific fields |
| AD-17 | **Stage BOMs are built per 100 units** (100 kg fabric, 100 garments): BOM line quantities are rounded to the unit's decimals, so per-kg ratios lost precision (1/0.92 → 1.09). Planning floats that feed other calculations are stored without `digits` (41.67 dz × 4.68 gave 195.02 kg instead of 195) | Found by `test_stages.py` | Per-1-unit BOMs |
| AD-18 | **Stage BOMs carry no `project_id`**; documents get it directly. `project_mrp` copies the BOM's project onto every MO using it (`project_mrp/models/mrp_production.py:11-15`), and fabric/dyed BOMs are shared between orders. Release writes `bom_id` and `project_id` in one `write` so the recompute cannot clear it | Hub stays correct across orders | Project on BOMs |
| AD-19 | **Plan workflow creates BOMs with `sudo()`** behind group-gated buttons: a Planner is not Manufacturing Administrator (`mrp.bom` create) | Found by `test_security.py` | Giving planners MRP admin rights |
| AD-20 | **Current stage = first unfinished stage** (spec §35 "where the order is pending"); a never-started stage is skipped only when a later stage is under way (fabric bought instead of knitted). A partial delivery does not hide unfinished production | Found with the demo scenario | Latest stage with activity |
| AD-21 | **No unit rounding in planning maths**: every `uom._compute_quantity` in plans, tracking and the cost explosion uses `round=False` (`uom/models/uom_uom.py:147` rounds UP to the unit's precision by default, which turned 0.3804 kg into 0.39 at every BOM level) | Found in the BOM Cost PDF review | Rounding per level |
| AD-22 | **Setup re-applied on every upgrade** through a `noupdate="0"` `<function>` (`res.company._garment_apply_setup_all`), so steps added in later versions reach existing databases; the method is idempotent | Upgrade of a 19.0.1.0 DB missed the Dozens unit | Migration scripts per version |
| AD-23 | **Import templates use field labels as headers**, one model per file, in dependency order: Odoo resolves many2one names before creating a file's rows, so a row cannot refer to a record created in the same file; labels must not contain "/" (sub-field separator) | Found by `test_import_templates.py` | Technical names as headers |
| AD-24 | **Demo data is a wizard in the module** (`garment.demo.wizard` + `garment.demo.data`), manager-only with a test-database confirmation, running the real stage actions (RFQs, receipts with quality checks, subcontracting, release, cutting post, production, delivery). Master data keyed by `GDEMO-` codes is reused; every load adds orders | Same code path as users → demo also exercises the module (it found 4 status bugs) | Static XML demo records |
| AD-25 | **Receipt quality control is a company option, not a module rule**: `garment_receipt_quality` = *Check on the receipt (1 step)* (default) or standard **Receive, Quality Control, then Store** (`stock.warehouse.reception_steps='three_steps'`). Setup (install/upgrade) switches warehouses to 3 steps only when chosen; switching the option back restores 1 step, an upgrade never does. Receipt quality points follow the warehouse: on `qc_type_id` when it has 3 steps (also when set by hand in Inventory, via `stock.warehouse.write`), else `in_type_id`; moved by `garment_setup_code`, never duplicated. PO `qty_received` counts at the Input step; stock is usable after Storage | User 2026-09-15: standard Odoo, configurable, skippable. Verified with yarn, knitter (subcontract) and dye-mill receipts; demo wizard follows QC and Storage transfers | Always 3 steps; custom QC state on receipts |
| AD-16 | **Installing the module = a working setup**: explicit `depends` covering all 58 core apps (closure-checked), `post_init_hook` applying `res.config.settings` + MTO route + per-warehouse locations/resupply/quality points, `noupdate` starting data, role groups implying standard app groups. Full list: [11_INSTALL_AND_SETUP.md](11_INSTALL_AND_SETUP.md) | User requirement 2026-09-14: one install, nothing by hand | Setup checklist done manually per client |

## 6. Security

| Group (privilege "Garments Planning") | Rights |
|---|---|
| User | Read all planning; update T&A actuals |
| Planner | Create/edit stage records in Draft; submit; generate RFQ/subcontract PO drafts |
| Planning Manager (implies Planner) | Approve, release MOs, re-plan, revise, edit locked fields |
| Delivery Override | Validate delivery above produced quantity |

Multi-company record rules on every model with `company_id`. Sudo only inside
procurement hooks, never around user-facing searches; every search scoped by
`company_id`.

## 7. Non-functional

- Up to ~50 SO lines × 10 stages per plan; computed status fields `store=True` with narrow `@api.depends`.
- Report SQL views indexed on `sale_order_id`, `garment_plan_id`.
- Audit: `mail.thread` + tracking on every state and quantity field.
- Upgrades: manifest version bump on every stored-field change.
- Translations: `.pot` generated; English delivered.
