# Graph Report - dotbd_garment_planning  (2026-10-11)

## Corpus Check
- 113 files · ~244,942 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 44 file(s) not represented in the graph (top: .xml 40, .scss 3, .csv 1)

## Summary
- 1491 nodes · 2720 edges · 85 communities (65 shown, 20 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 47 edges (avg confidence: 0.9)
- Token cost: 105,439 input · 0 output

## Community Hubs (Navigation)
- GarmentCommon
- GarmentYarnAllocation
- StockPicking
- TestChallanDelivery
- ProductProduct
- GarmentDyeingPlan
- TestYarnAccountability
- GarmentDemoData
- GarmentFinalBom
- SaleOrder
- GarmentDashboard
- GarmentEmbroideryPlan
- TestSoConfirm
- TestStages
- ProjectTask
- ResCompany
- GarmentTrackingReport
- GarmentLossFormula
- GarmentCuttingPlan
- GarmentFabricPlan
- GarmentPackingPlan
- Yarn accountability
- GarmentFabricPlanYarn
- GarmentLineReport
- TestUi
- GarmentRejection
- Garments Planning & Production - Feature
- How to Use - Garments Planning & Product
- garment_plan_views.xml
- GarmentCutPiece
- GarmentStageMixin
- GarmentFabricRoll
- TestRejection
- Features beyond the client document
- GarmentPlan
- ProductAttribute
- Stage 4 - Cutting
- Why the factory controls material this h
- App Store page: Garment Manufacturing ER
- TestManagementDashboard
- TestEmbroidery
- TestInstall
- GarmentManagementReport
- TestMasters
- TestFinalBomDelivery
- TestReports
- TestFabricRolls
- Garment Plan
- ._garment_notify()
- TestCuttingDetail
- GarmentAccessoryRule
- GarmentDashboard
- ._garment_resync_stage_plans()
- TestDemoWizard
- TestPacking
- TestGarmentCalc
- Reports: 16 screen reports and 17 PDF la
- logging
- Stage 1 - Yarn & grey fabric
- bom_demand_qty()
- ProductTemplate
- TestAnalysisReports
- TestSecurity
- TestTwoFabrics
- Stage 3 - Dyeing
- .action_garment_issue_to_allocation()
- TestImportTemplates
- GarmentDemoWizard
- .write()
- StockMove
- GarmentCuttingPlanLine
- ._garment_revision_message()
- .action_generate_bag_register()
- .garment_allowed_pct()
- ._check_quantities()
- .create()
- ._garment_current_stage()
- ._garment_link_document()
- ._garment_link_records()
- ._garment_requirement_snapshot()
- _status()

## God Nodes (most connected - your core abstractions)
1. `GarmentPlan` - 86 edges
2. `GarmentFabricPlan` - 56 edges
3. `GarmentCommon` - 43 edges
4. `ResCompany` - 36 edges
5. `GarmentDemoData` - 29 edges
6. `GarmentDashboard` - 29 edges
7. `Garments Planning & Production - Features` - 29 edges
8. `TestChallanDelivery` - 28 edges
9. `GarmentFabricRoll` - 28 edges
10. `TestStages` - 27 edges

## Surprising Connections (you probably didn't know these)
- `Confirming a garment sales order creates plan, MOs, project and analytic account` --semantically_similar_to--> `Sales order integration`  [INFERRED] [semantically similar]
  static/description/index.html → FEATURES.md
- `Client principle: not an independent system, create and update standard Odoo documents` --semantically_similar_to--> `Planning layer over standard Odoo documents`  [INFERRED] [semantically similar]
  HOW_TO_USE.md → FEATURES.md
- `Overview: every planned step becomes a standard Odoo document` --semantically_similar_to--> `Planning layer over standard Odoo documents`  [INFERRED] [semantically similar]
  static/description/index.html → FEATURES.md
- `Reports that answer a question` --semantically_similar_to--> `Reports: 16 screen reports and 17 PDF layouts`  [INFERRED] [semantically similar]
  static/description/index.html → FEATURES.md
- `Material accountability` --semantically_similar_to--> `Why the factory controls material this hard: money, control, buyers and law`  [INFERRED] [semantically similar]
  static/description/index.html → HOW_TO_USE.md

## Import Cycles
- 3-file cycle: `models/__init__.py -> models/garment_final_bom.py -> models/garment_fabric_plan.py -> models/__init__.py`
- 3-file cycle: `models/__init__.py -> models/garment_dashboard.py -> models/garment_plan.py -> models/__init__.py`

## Hyperedges (group relationships)
- **Documents created when a garment sales order is confirmed** — features_sales_order_integration, features_garment_plan, features_draft_production_order_per_colour_size, features_stage_2_time_and_action, features_analytic_account_per_order [EXTRACTED 1.00]
- **Challan-based yarn and fabric accountability chain** — features_challan, features_yarn_bag_register, features_yarn_allocation_gya, features_yarn_return_gyr, features_yarn_used_on_another_order_gyx, features_fabric_roll_register, features_challan_register [EXTRACTED 1.00]
- **Planning layer over standard Odoo documents, stated in all three documents** — features_standard_documents_principle, how_to_use_client_principle_standard_documents, static_description_index_overview, how_to_use_order_project_hub, how_to_use_rules_when_extending [INFERRED 0.85]

## Communities (85 total, 20 thin omitted)

### Community 0 - "GarmentCommon"
Cohesion: 0.06
Nodes (43): ast, collections, datetime, markupsafe, math, accessory_qty(), cutting_split(), delay_days() (+35 more)

### Community 1 - "GarmentYarnAllocation"
Cohesion: 0.05
Nodes (20): GarmentYarnAllocation, GarmentYarnAllocationLine, GarmentYarnReassignment, GarmentYarnReturn, depends, model_create_multi, Detach bags from their allocation — the storekeeper ticked the wrong ones., Yarn issued to a knitter with the output it should give back (point 14). (+12 more)

### Community 3 - "StockPicking"
Cohesion: 0.06
Nodes (19): MrpProduction, PurchaseOrder, PurchaseOrderLine, constrains, depends, model_create_multi, A purchase typed by hand (trims, packing) with the order project belongs to…, Receipts, subcontract MOs and resupply transfers created on confirmation get… (+11 more)

### Community 4 - "TestChallanDelivery"
Cohesion: 0.06
Nodes (20): tagged, Requirement 4: the allocation says how many kilos; the bags say which yarn went., It used to answer 'Bags issued - 0 bags attached' in green, and issue nothing., A reload drops the button's context; the allotment is then read from the active…, Run the subcontract knitting chain and take `received_kg` of grey fabric back., Requirement 2: nobody should have to type what the knitter sent back., D2: the split is per knitter, so a second knitter's allocation stays at zero., Requirements 5 and 6: rolls belong to a challan, and carry its lot number. (+12 more)

### Community 5 - "ProductProduct"
Cohesion: 0.08
Nodes (26): GarmentEmbroideryPlanLine, constrains, GarmentBomCostLine, GarmentFinalBomExtra, GarmentCartonType, Carton and packing types used by the packing plan (points 48, 49, 66)., GarmentPackingCartonLine, GarmentPlanLine (+18 more)

### Community 6 - "GarmentDyeingPlan"
Cohesion: 0.08
Nodes (11): GarmentDyeingPlan, GarmentDyeingPlanLine, constrains, depends, Close the dyeing plan; allowed from Processing when the dye mill will not send…, DYE-06: subcontract BOM per dyed colour variant: grey fabric grossed up by…, DYE-06: one subcontract PO to the dye mill; confirming it sends the grey fabric., Client spec point 26: grey fabric that failed inspection must not go to the dye… (+3 more)

### Community 7 - "TestYarnAccountability"
Cohesion: 0.06
Nodes (15): tagged, Bag register, LBS packaging, allocation to knitting and yarn return (client…, Client questionnaire, points 5 and 17: the wrong yarn must not reach stock. The…, Point 5: the user should not have to type the yarn at all., Requirement 3: the number is keyed in by hand, so the register has to catch a…, Odoo's date_planned is the expected arrival; using the order date made every…, An incoming challan number is the supplier's, not ours, and small series…, A mistyped challan must not burn the number for good. (+7 more)

### Community 8 - "GarmentDemoData"
Cohesion: 0.10
Nodes (9): GarmentDemoData, Create the demo product, or reuse the one that already carries this reference.…, Put back the fields the demo needs on a product that already existed under the…, Masters of the client's detailed blueprint: packaging, fabric qualities,…, Bag register with one short bag, and a yarn allocation with the knitter's real…, Roll register with measured GSM and width; one roll out of tolerance when…, Every second order goes through an embroidery vendor (the stage is optional)., Packing plan with numbered, weighed cartons and the export packing list. (+1 more)

### Community 9 - "GarmentFinalBom"
Cohesion: 0.09
Nodes (10): GarmentFinalBom, GarmentFinalBomCost, depends, Non-linear rules (cartons, fixed, per colour / size / order) are computed for…, MO-01: draft garment production orders take the approved BOM, order-level…, Split each order-level quantity over the matching production orders by pieces;…, RPT-7 multi-level cost per garment piece: Material + Subcontracting +…, Explode `bom` for `qty` of `product`; components with their own BOM are costed… (+2 more)

### Community 10 - "SaleOrder"
Cohesion: 0.10
Nodes (10): depends, MTO skips production orders for products without a BOM…, Garment plan, order project from the T&A template, links on MOs and deliveries., Spec section 4 "check garment manufacturing configuration": what is missing,…, Each T&A activity waits for the one before it (client spec point 56). Odoo's…, Order analytic account named e.g. EXPORT/ABC-USA/S00058 for export garment…, Where the order's pieces differ from what `plan` was made for, one readable…, Create New Revision from the order itself, where the change was made. (+2 more)

### Community 12 - "GarmentEmbroideryPlan"
Cohesion: 0.11
Nodes (7): GarmentEmbroideryPlan, depends, Fill Received with everything that is not rejected, on every line still open.…, One line per colour and size of the order (point 36)., One purchase order to the embroidery or printing vendor (point 37)., A service product for the process, created once per company., Stored totals only; screen-only fields have their own compute (Odoo warns when…

### Community 13 - "TestSoConfirm"
Cohesion: 0.07
Nodes (9): tagged, People close a plan by mistake and there was no way back (asked from a live…, Req 1: raising the order quantity must raise the yarn requirement, exactly once., A revision must say what changed, not only that it was created — client, 10…, The merchandiser reads 'cotton, kilos, bags' on the order, not inside each…, The Create New Revision button belongs on the order, where the change is made., Increase, then decrease: the plan in front of the user must still show the…, A late order, or one entered after the fact, must still confirm. The order… (+1 more)

### Community 14 - "TestStages"
Cohesion: 0.08
Nodes (3): tagged, The resupply to a subcontractor must be reservable to the last hundredth. A…, TestStages

### Community 15 - "ProjectTask"
Cohesion: 0.10
Nodes (11): ProjectTask, constrains, depends, depends_context, model, Date of the `days`-th working day counting `start_date` as day 1 when it is a…, Dragging an activity in the Gantt moves its T&A dates too., Planned T&A dates drive the standard Enterprise task Gantt (planned_date_begin… (+3 more)

### Community 16 - "ResCompany"
Cohesion: 0.10
Nodes (13): model, QualityPoint, Called from data on every install and upgrade, so new setup steps reach…, Idempotent setup run at install and from Settings (11_INSTALL_AND_SETUP.md…, One internal location per stage, plus leftover and waste (client spec points 51…, Quality points for yarn and fabric receipts and the final garment check (L18).…, Switch every yarn and fabric product to lot tracking (client spec points 12 and…, 3-step option: set the standard warehouse reception steps. The 1-step option… (+5 more)

### Community 17 - "GarmentTrackingReport"
Cohesion: 0.11
Nodes (18): GarmentBrand, GarmentDefect, GarmentFabricQuality, GarmentProcessType, GarmentSeason, GarmentStyle, GarmentWastageRule, constrains (+10 more)

### Community 18 - "GarmentLossFormula"
Cohesion: 0.13
Nodes (11): GarmentFabricType, GarmentLabDip, GarmentLossFormula, GarmentSizeConsumption, GarmentYarnComposition, constrains, model, {dyed fabric template: (kg per piece, role)} for one garment size; size-… (+3 more)

### Community 19 - "GarmentCuttingPlan"
Cohesion: 0.12
Nodes (8): GarmentCuttingPlan, depends, One bundle per colour, size and bundle size, sitting in the Cutting location…, CUT-01: colour x size quantities from the order; kg per piece from size…, Re-point the carried lines at the revision's own order lines and re-size them.…, Actual fabric consumption onto the released garment production orders; rejected…, CUT-05: opening + received = available; available - consumed - wastage -…, The cutting wastage rule this plan is measured against, stored so the Wastage…

### Community 20 - "GarmentFabricPlan"
Cohesion: 0.16
Nodes (4): GarmentFabricPlan, Yarn lines from the grey fabric's yarn composition (YRN-02): yarn kg =…, Open the roll register with one row per expected roll of the fabric received…, A yarn allocation to the knitter, with the expected output of every yarn.

### Community 21 - "GarmentPackingPlan"
Cohesion: 0.14
Nodes (7): GarmentPackingCarton, GarmentPackingPlan, constrains, depends, Fill the net weight of each carton from the garment's own weight, for the…, Stored shipment totals; what is only shown on screen is computed separately…, Number the cartons the order needs, filled colour by colour and size by size…

### Community 22 - "Yarn accountability"
Cohesion: 0.14
Nodes (21): Actual Fabric on allocation fills itself, Yarn counted in both bags and kilos, Bundle Weight for cord and tape, Challan No. and Challan Date on transfers, Challan Register, Challans tab on the yarn & fabric plan, Dyeing blocked while no grey roll is approved, Fabric Quality master and tolerances (+13 more)

### Community 23 - "GarmentFabricPlanYarn"
Cohesion: 0.12
Nodes (6): GarmentFabricPlanYarn, depends, Requirement 6: both directions of a partially delivered plan, on one screen. A…, Wastage rule for this knitter and fabric, else the loss formula (client spec…, What is still owed on this yarn, in whichever unit it is bought in. Bags come…, Point 9: the yarn requirement carries the wastage % it is allowed to lose in…

### Community 24 - "GarmentLineReport"
Cohesion: 0.10
Nodes (11): GarmentLineReport, model, Print the stage reports from the analysis menus. The Reporting menus open line…, Map selected lines to the parent documents the layout expects., ReportBomCostFromLines, ReportCuttingFromLines, ReportDyeingFromLines, ReportEmbroideryFromLines (+3 more)

### Community 25 - "TestUi"
Cohesion: 0.12
Nodes (9): HttpCase, tagged, The sidebar lists the garment screens by category, the search box narrows them,…, The customer / style / season / manager / stage filters are autocomplete…, Every garment screen renders in the web client without a JavaScript or server…, The Select Bags screen, driven the way the storekeeper drives it: tick a bag,…, wkhtmltopdf fetches the report assets from the running server, so this lives in…, TestUi (+1 more)

### Community 26 - "GarmentRejection"
Cohesion: 0.14
Nodes (7): GarmentRejection, constrains, depends, Back into the process: the goods stay in stock and the stage is repeated., Second quality: kept in stock, sold at a lower price, never mixed with the…, A real stock scrap, so the loss is in the accounts and not only in a comment., An outgoing transfer back to the supplier; the claim follows on the purchase…

### Community 27 - "Garments Planning & Production - Feature"
Cohesion: 0.15
Nodes (19): Garments Planning & Production - Features, 01_CLIENT_REQUIREMENT_FLOW.md, CLIENT_83_POINTS_STATUS.md, Client blueprint: Detail Garmnets Development Project.docx (84 points), Client spec: Garments Manufactring Planning Module.docx (42 sections), Module dotbd_garment_planning (Odoo 19 Enterprise), Estimate Weights: never overwrite a carton weighed on the scale, Export Packing List PDF (+11 more)

### Community 28 - "How to Use - Garments Planning & Product"
Cohesion: 0.15
Nodes (18): Wastage Analysis: allowed against actual, How to Use - Garments Planning & Production, 10_ERP_INTEGRATION_MAP.md, Client principle: not an independent system, create and update standard Odoo documents, Part 4 - Working with the module as a developer, models/garment_calc.py: all formulas as pure functions, plan._garment_link_document(), End client: knit garment manufacturer and exporter (+10 more)

### Community 29 - "garment_plan_views.xml"
Cohesion: 0.11
Nodes (6): Plan status PDF from a button (client spec §36 p.23–25 report 1 and 8)., Time & Action PDF from a button (client spec §15 p.11)., Create draft dyeing, yarn & fabric and cutting plans and final BOM drafts from…, Supersede this plan and start a new revision on the same order (managers only)., Put a closed or cancelled plan back to Running (managers only). Closing a plan…, Standard project dashboard: profitability panel of the order project (AD-13).

### Community 30 - "GarmentCutPiece"
Cohesion: 0.16
Nodes (8): GarmentCutPiece, GarmentCuttingMarker, GarmentCuttingMarkerLine, constrains, depends, Lay length, layers and the size ratio of one lay (point 33)., Move bundles to a stage and to that stage's location., Bundles of cut panels, with the location they are sitting in (points 35, 51,…

### Community 31 - "GarmentStageMixin"
Cohesion: 0.16
Nodes (7): GarmentStageMixin, depends_context, model, model_create_multi, Done resupply moves that sent components to the subcontractor for these PO…, Shared behaviour of the stage plans: sequence, company, locks after approval…, The PDF of this document, from a button — users do not have to find Odoo's…

### Community 32 - "GarmentFabricRoll"
Cohesion: 0.16
Nodes (9): GarmentFabricRoll, constrains, depends, model, The yarn & fabric plan, or dyeing plan, this received fabric belongs to., Create the missing rolls of a received quantity and open them. The standard…, The fabric quality master decides whether a measured roll is acceptable (point…, The next free roll number for this fabric on this order, continuing across… (+1 more)

### Community 33 - "TestRejection"
Cohesion: 0.15
Nodes (6): tagged, Clicking through a dialog per check is unusable; the order has a smart button…, Passing 12 inspections one dialog at a time is unusable in front of a client…, Rejected goods get a decision, and the decision moves stock (points 52 and 53)., One client database ended up with the nine checkpoints three times (27 control…, TestRejection

### Community 35 - "Features beyond the client document"
Cohesion: 0.15
Nodes (16): Audit trail: Approved by, Approved on, reason for last change, Features beyond the client document, Delivery control: delivery above produced quantity blocked, Delivery Override role, Demo data wizard, 8 Excel import templates, Idempotent setup re-applied on every upgrade, Installation and configuration (one module installs everything) (+8 more)

### Community 36 - "GarmentPlan"
Cohesion: 0.18
Nodes (3): GarmentPlan, depends, Style, season and brand come from the garment ordered; a planner may override…

### Community 37 - "ProductAttribute"
Cohesion: 0.24
Nodes (8): GarmentAccessoryRule, GarmentLabDip, GarmentLossFormula, GarmentSizeConsumption, GarmentYarnComposition, ProductAttribute, model, _template()

### Community 38 - "Stage 4 - Cutting"
Cohesion: 0.14
Nodes (15): Cutting Marker and cut piece bundles, Where the module differs from or interprets the document, One draft production order per colour and size, Cutting fabric reconciliation, Good = cut - rejected; excess = good - required, Final BOM workflow: Draft, Submitted, Approved, MO Released, Post cutting to production orders, Required KG = KG/DZN x DZN / yield, bags rounded up (+7 more)

### Community 39 - "Why the factory controls material this h"
Cohesion: 0.13
Nodes (15): Forward or backward T&A scheduling and daily delay activities, Stage 2 - Time & Action, Will End = Will Start + ceil(required / plan per day) working days, AQL quality sampling and 4-point fabric inspection, Buyer codes of conduct (amfori BSCI, SEDEX SMETA, WRAP, SA8000), EU CSDDD (Directive 2024/1760, Omnibus I), EU Deforestation Regulation (cotton not in scope), EU textile labelling (Regulation 1007/2011) (+7 more)

### Community 40 - "App Store page: Garment Manufacturing ER"
Cohesion: 0.17
Nodes (15): App Store page: Garment Manufacturing ERP for Odoo 19, Confirming a garment sales order creates plan, MOs, project and analytic account, Where it plugs into the standard apps, Dot BD Solutions Limited (publisher), Every other screen, Frequently asked questions, Garment Manufacturing ERP for Odoo 19 (store listing, USD 699, OPL-1), How an order flows through the factory (+7 more)

### Community 41 - "TestManagementDashboard"
Cohesion: 0.13
Nodes (6): tagged, Margin repeats the order value when the products have no cost; the screen must…, Each dashboard row carries the same 8-stage status pipeline as the order's own…, The dashboard sidebar is built from the web client's menu tree, keyed on the…, Odoo Enterprise ships a light and a dark scheme; the dashboard must be readable…, TestManagementDashboard

### Community 42 - "TestEmbroidery"
Cohesion: 0.13
Nodes (6): tagged, The Garment Plan list was empty on a new Embroidery / Printing document: the…, The Colour x Size table showed a blank row that could not be filled: colour and…, Optional embroidery / printing stage: vendor order, issue and receipt, quality…, Users typed Sent and Rejected but left Received at 0, so the balance stayed at…, TestEmbroidery

### Community 43 - "TestInstall"
Cohesion: 0.16
Nodes (4): tagged, TransactionCase, 11_INSTALL_AND_SETUP.md section 8: one install gives a working garment setup., TestInstall

### Community 44 - "GarmentManagementReport"
Cohesion: 0.19
Nodes (6): post_init_hook(), Installing the module must leave a working garment setup…, odoo_tools_sql, Analysis screens of the client blueprint: production tracking, wastage…, GarmentManagementReport, model

### Community 45 - "TestMasters"
Cohesion: 0.19
Nodes (3): tagged, Masters of the detailed blueprint: wastage rules, fabric quality, defects,…, TestMasters

### Community 47 - "TestReports"
Cohesion: 0.15
Nodes (6): tagged, Garments → Production had only Final BOMs, so nobody could find the…, A report only appears in Print on the model it is bound to, so every Reporting…, Every garment document offers its PDF from a button, not only from Odoo's Print…, RPT-1..8: every PDF layout renders with a plan that has gone through the stages., TestReports

### Community 48 - "TestFabricRolls"
Cohesion: 0.15
Nodes (4): tagged, Users measured the rolls but left Result on 'To Inspect', so dyeing stayed…, Roll register, roll QC and lot tracking (client blueprint 12, 20, 23, 24, 30,…, TestFabricRolls

### Community 49 - "Garment Plan"
Cohesion: 0.20
Nodes (12): 8 accessory calculation methods, Order analytic account EXPORT/<CUSTOMER>/<ORDER>, Costing and profitability, Duplicate protection: one active plan per sales order, Garment Plan, Multi-level cost structure: garment, dyed fabric, grey fabric, yarn, Re-plan with revisions, Sales order integration (+4 more)

### Community 50 - "._garment_notify()"
Cohesion: 0.18
Nodes (5): Visible feedback for buttons whose result is not obvious on screen;…, YRN-04: snapshot free stock per yarn; procurement quantity = required - free., YRN-05: one RFQ per vendor for the yarn still to procure, with plan / SO…, YRN-06: grey fabric BOM with yarn components per kg (share grossed up by…, YRN-07: in-house knitting MO, or a subcontract PO to the knitter (yarn is…

### Community 51 - "TestCuttingDetail"
Cohesion: 0.17
Nodes (5): tagged, Users added the marker in the list row, where the size ratio cannot be typed,…, The demonstration numbers: opening + received = available, and issued =…, Marker, cut piece inventory, stage locations and issue/return variance (points…, TestCuttingDetail

### Community 52 - "GarmentAccessoryRule"
Cohesion: 0.25
Nodes (5): GarmentAccessoryRule, depends, BOM line quantity for one garment (linear rules only), wastage included., 1 + the component's own wastage (client spec point 42)., Total component quantity for plan lines this rule applies to.

### Community 53 - "GarmentDashboard"
Cohesion: 0.20
Nodes (6): GarmentDashboard, model, ref_odoo_owl, ref_web_core, COLORS, GarmentChart

### Community 54 - "._garment_resync_stage_plans()"
Cohesion: 0.18
Nodes (5): Dyed fabric kg per (dyed fabric template, colour) for the whole order, from…, Quantities T&A activities can take as their required quantity., Dyeing line values keyed by dyed variant, one per fabric x colour. Shared by…, One yarn & grey fabric plan per grey fabric, sized from the dyeing plan's grey…, Re-size the stage plans this plan already has to its own current quantities.…

### Community 55 - "TestDemoWizard"
Cohesion: 0.27
Nodes (5): tagged, TransactionCase, A database can already hold a product with the demo code (earlier run, import,…, Load Demo Data: orders at every stage, master data reused, options respected., TestDemoWizard

### Community 56 - "TestPacking"
Cohesion: 0.18
Nodes (4): tagged, Typing the net weight of a dozen cartons by hand is the slowest part of the…, Packing plan, carton numbering and the export packing list (points 48, 49, 50)., TestPacking

### Community 57 - "TestGarmentCalc"
Cohesion: 0.20
Nodes (3): BaseCase, tagged, TestGarmentCalc

### Community 58 - "Reports: 16 screen reports and 17 PDF la"
Cohesion: 0.22
Nodes (10): Dashboard and order status board, Dashboard sidebar navigation with type-to-find, Dye-mill vendor analysis, Production Tracking report, Reports: 16 screen reports and 17 PDF layouts, Stage strip and current stage, Vendor Performance report, Reports: which question each answers (+2 more)

### Community 59 - "logging"
Cohesion: 0.20
Nodes (4): logging, Refresh Actual Fabric on existing allocations from the receipts they now…, Put part-deliveries back on their garment plan. Until 19.0.3.38.0 a backorder…, One challan per transfer: a transfer sent onward carries the challan of the…

### Community 61 - "Stage 1 - Yarn & grey fabric"
Cohesion: 0.25
Nodes (9): Check Stock: procure only required minus free stock, Fabric BOM (per 100 kg), Knitting in-house or subcontracted to the knitter, Stage 1 - Yarn & grey fabric, Worked scenario GP/2026/0007 (1,000 polos), Stage 3 - Yarn requirement and purchase, Stage 4 - Knitting grey fabric, Test suite and which tests to run per change (+1 more)

### Community 62 - "bom_demand_qty()"
Cohesion: 0.25
Nodes (5): bom_demand_qty(), How much of a component a BOM written per BOM_BASE_QTY will really ask for. Two…, Grey fabric to knit: enough for every dyeing lot. Each dyed colour is its own…, This yarn's quantity per BOM_BASE_QTY of grey fabric — the figure the fabric…, The yarn to have: the plan requirement, or what the knitting BOM will ask for…

### Community 63 - "ProductTemplate"
Cohesion: 0.29
Nodes (4): ProductTemplate, constrains, model_create_multi, Storable goods; garments are made to order (MTO + Manufacture), so each sales…

### Community 64 - "TestAnalysisReports"
Cohesion: 0.25
Nodes (3): tagged, Production tracking, wastage analysis and vendor performance (points 58, 59,…, TestAnalysisReports

### Community 66 - "TestTwoFabrics"
Cohesion: 0.25
Nodes (3): tagged, DYE-04 / BOM-01: a polo with a main pique body and a secondary rib collar (same…, TestTwoFabrics

### Community 67 - "Stage 3 - Dyeing"
Cohesion: 0.33
Nodes (7): Approved lab dip per colour, Stage 3 - Dyeing, garment.loss.formula: formulas are configuration, Words you will meet (garment glossary), Lab dip, Process loss and yield, Stage 6 - Dyeing

### Community 68 - ".action_garment_issue_to_allocation()"
Cohesion: 0.29
Nodes (4): model, The next free bag number for this yarn on this plan. Numbering continues across…, Attach the selected bags to the allocation they are being issued against.…, The allotment the Select Bags screen is open for. The screen is opened from the…

### Community 69 - "TestImportTemplates"
Cohesion: 0.33
Nodes (4): tagged, TransactionCase, Phase 1: the shipped xlsx templates import with the standard Import dialog, in…, TestImportTemplates

### Community 72 - "StockMove"
Cohesion: 0.33
Nodes (3): Keep a transfer open for the yarn (or grey fabric) a subcontractor has still to…, Receipts and resupplies move yarn, knitting and dyeing plans forward…, StockMove

## Knowledge Gaps
- **36 isolated node(s):** `QualityPoint`, `COLORS`, `Bundle Weight for cord and tape`, `Challan Register`, `Fabric Quality master and tolerances` (+31 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 567 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **20 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `GarmentPlan` connect `GarmentPlan` to `GarmentCommon`, `GarmentYarnAllocation`, `StockPicking`, `ProductProduct`, `GarmentDyeingPlan`, `GarmentFinalBom`, `SaleOrder`, `GarmentEmbroideryPlan`, `ProjectTask`, `ResCompany`, `GarmentTrackingReport`, `GarmentCuttingPlan`, `GarmentFabricPlan`, `GarmentPackingPlan`, `GarmentFabricPlanYarn`, `garment_plan_views.xml`, `GarmentCutPiece`, `GarmentStageMixin`, `GarmentFabricRoll`, `__manifest__.py`, `GarmentDashboard`, `._garment_resync_stage_plans()`, `garment_menus.xml`, `GarmentCuttingPlanLine`, `._garment_action()`, `._garment_revision_message()`, `.create()`, `._garment_current_stage()`, `._garment_link_document()`, `._garment_link_records()`, `._garment_requirement_snapshot()`?**
  _High betweenness centrality (0.158) - this node is a cross-community bridge._
- **Why does `GarmentCommon` connect `GarmentCommon` to `TestAnalysisReports`, `TestRejection`, `TestSecurity`, `TestTwoFabrics`, `TestChallanDelivery`, `TestYarnAccountability`, `TestManagementDashboard`, `TestEmbroidery`, `TestMasters`, `TestFinalBomDelivery`, `TestReports`, `TestFabricRolls`, `TestSoConfirm`, `TestStages`, `TestCuttingDetail`, `TestPacking`, `TestUi`?**
  _High betweenness centrality (0.098) - this node is a cross-community bridge._
- **Why does `GarmentFabricPlan` connect `GarmentFabricPlan` to `GarmentCommon`, `GarmentFabricRoll`, `GarmentYarnAllocation`, `StockPicking`, `GarmentPlan`, `ProductProduct`, `GarmentDyeingPlan`, `.write()`, `__manifest__.py`, `.action_generate_bag_register()`, `._check_quantities()`, `GarmentLossFormula`, `._garment_notify()`, `GarmentFabricPlanYarn`, `bom_demand_qty()`, `GarmentStageMixin`?**
  _High betweenness centrality (0.045) - this node is a cross-community bridge._
- **What connects `QualityPoint`, `COLORS`, `Bundle Weight for cord and tape` to the rest of the system?**
  _36 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `GarmentCommon` be split into smaller, more focused modules?**
  _Cohesion score 0.05925417524593914 - nodes in this community are weakly interconnected._
- **Should `GarmentYarnAllocation` be split into smaller, more focused modules?**
  _Cohesion score 0.050816696914700546 - nodes in this community are weakly interconnected._
- **Should `index.html` be split into smaller, more focused modules?**
  _Cohesion score 0.03773584905660377 - nodes in this community are weakly interconnected._