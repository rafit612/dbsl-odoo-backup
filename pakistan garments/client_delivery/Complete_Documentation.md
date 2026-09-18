# Garments Planning & Production — complete documentation

Odoo 19 Enterprise · module `dotbd_garment_planning` · compiled 18 September 2026

One file with every project document, in reading order. The client requirement references (**§N p.P**) point
to sections and pages of the client file `Garments Manufactring Planning Module.docx`; its full text is in
`CLIENT_SPEC_FULL.md`.

## Contents

1. **Client requirement flow and section map** — `01_CLIENT_REQUIREMENT_FLOW.md`
2. **Odoo module mapping: standard, customised, new** — `02_MODULE_MAPPING.md`
3. **Gap audit and open questions** — `03_GAP_AUDIT_AND_QUESTIONS.md`
4. **Architecture and design decisions** — `06_ARCHITECTURE.md`
5. **ERP integration map** — `10_ERP_INTEGRATION_MAP.md`
6. **Install and setup** — `11_INSTALL_AND_SETUP.md`
7. **User guide** — `client_delivery/User_Guide.md`
8. **How to use, step by step** — `addons/dotbd_garment_planning/HOW_TO_USE.md`
9. **Features** — `addons/dotbd_garment_planning/FEATURES.md`
10. **Detail Garments Development Project: point-by-point status** — `CLIENT_83_POINTS_STATUS.md`
11. **Demonstration guide (A to Z)** — `client_delivery/Demonstration_Guide.md`

---

# Document 1 — Client requirement flow and section map

*Source: `01_CLIENT_REQUIREMENT_FLOW.md`*

## 01 — Client Requirement & Garment Plan Flow

| | |
|---|---|
| Source | `Garments Manufactring Planning Module.docx` (42 sections), received via WhatsApp from the partner, 2026-09-14 |
| Target platform | Odoo 19 |
| Client | A software company acting as partner / middleman for the end client (garment manufacturer) |
| Commitment | Solution document + partner quotation **before 11:00 on 2026-09-15** |
| Delivery | End client promised 2 months → we commit **4 weeks build + 4 weeks acceptance support** |
| Module | One module `dotbd_garment_planning`, international version (no country-specific logic) |
| Status | Module built 2026-09-14, now v19.0.1.3.0 (2026-09-15): `addons/dotbd_garment_planning`, all requirement IDs implemented and tested (05_TODO), hands-on guide checked on new data with screenshots (`screenshots/`); client workshop answers pending |

### 0. Client document map (§ = section, p = page)

References in every project document use the form **Client spec §N p.P** = section N, page P of the client's file
**`Garments Manufactring Planning Module.docx`** (33 pages, Letter size). Pages checked 2026-09-15 by laying the file out with its own fonts — Calibri, shown by the
metric-compatible Carlito, and Times New Roman, shown by Liberation Serif — so they are the pages Word shows. A PDF
copy for sharing: `client_delivery/Client_Spec_Garments_Manufactring_Planning_Module.pdf`. The first check (before
Carlito was installed) had 6 sections one page off (§28, §34, §36, §37, §40, §41); corrected in every document.
Section numbers are the client's own and do not change.

| § | Client section | Page | Requirement IDs |
|---|---|---|---|
| 1 | Purpose of Customization | 1 | scope |
| 2 | Overall Business Process Flow | 1–2 | flow (section 2 below) |
| 3, 3.1 | Sales Order Integration / Sales Order Creation | 2–3 | SO-01…03 |
| 4 | Automatic BOM & Manufacturing Order Creation | 3–4 | SO-06, SO-07 |
| 5 | Garments Planning Module (links, five stages) | 4–5 | PLN-01, PLN-02 |
| 6, 6.1 | Stage 1 – Yarn / Grey Fabric Planning, Objective | 5 | YRN-01 |
| 7 | Yarn Requirement Calculation | 5–6 | YRN-02, YRN-03 |
| 8 | Automatic Yarn Purchase Order | 6–7 | YRN-04, YRN-05 |
| 9 | Fabric BOM Creation | 7–8 | YRN-06 |
| 10 | Fabric Subcontracting | 8 | YRN-07, YRN-08 |
| 11 | Stage 1 Reports | 8–9 | YRN-09 |
| 12 | Stage 2 – Time & Action Plan (project per SO) | 9–10 | TNA-01 |
| 13 | T&A Task Management | 10 | TNA-02, TNA-03 |
| 14 | T&A Automatic Date Calculation | 11 | TNA-04 |
| 15 | Project Plan Report (Gantt if required) | 11 | TNA-05 |
| 16 | Stage 3 – Dyeing Plan (process) | 12 | DYE-01 |
| 17 | Dyeing Plan by Variant & Color | 12 | DYE-01, DYE-02 |
| 18 | Dyeing Plan Fields (Fabric 1 / Fabric 2) | 13 | DYE-03, DYE-04 |
| 19 | Approved Lab Option | 13–14 | DYE-05 |
| 20 | Dyeing Subcontracting | 14 | DYE-06, DYE-07 |
| 21 | Dyeing Reports (planning, vendor) | 15 | DYE-08 |
| 22 | Stage 4 – Cutting Plan (process) | 15–16 | CUT-01 |
| 23 | Cutting Plan by Color & Size | 16 | CUT-01 |
| 24 | Size-wise Fabric Consumption | 16–17 | CUT-02, CUT-03 |
| 25 | Cutting Excess & Rejection | 17 | CUT-04 |
| 26 | Cutting Fabric Reconciliation | 17–18 | CUT-05 |
| 27 | Stage 5 – Final Bill of Material | 18 | BOM-01 |
| 28 | Accessory Consumption by Variant | 18–19 | BOM-02 |
| 29 | Accessory Calculation Properties | 19–20 | BOM-03 |
| 30 | Final Garment BOM Hierarchy | 20 | BOM-04 |
| 31 | Complete BOM Cost Report | 20–21 | BOM-05 |
| 32 | Main Manufacturing Order | 21 | MO-01 |
| 33 | Production Completion | 21–22 | MO-02, MO-03 |
| 34 | Delivery Logic (reserve, control) | 22 | DEL-01, DEL-02 |
| 35 | End-to-End Status Tracking | 23 | PLN-03 |
| 36 | Key Reports Required (8 reports) | 23–25 | RPT-1…8 |
| 37 | Recommended Approval Workflow | 25–26 | PLN-04, PLN-05 |
| 38 | Master Data Required | 26–27 | MST-01 |
| 39 | Important Business Controls (traceability) | 27–28 | PLN-06 |
| 40 | Proposed Final Architecture | 28 | architecture (06) |
| 41 | Key Development Principle (standard documents) | 28–29 | non-negotiable 1 (CLAUDE.md) |
| 42 | Analytical Account (export fields, analytic, profitability) | 29–33 | SO-04, SO-05 |

Every requirement below has an ID. The same IDs are used in
[02_MODULE_MAPPING.md](02_MODULE_MAPPING.md), [05_TODO.md](05_TODO.md) and
[07_IMPLEMENTATION.md](07_IMPLEMENTATION.md) so scope can be traced end to end.

---

### 1. What the client wants

A **Garments Planning & Control layer** on top of standard Odoo 19 (Sales,
Purchase, Inventory, MRP, Subcontracting, Project, Accounting). A confirmed
Sales Order for a style in several colours and sizes must drive five planning
stages — Yarn/Grey Fabric, Time & Action, Dyeing, Cutting, Final BOM — each
of which creates or updates *standard* Odoo documents (PO, MO, subcontract
PO, project task, BOM, delivery) instead of duplicating them. Management needs
one screen showing where every order is stuck, full traceability
Yarn → Grey → Dyed → Cut → Garment → Delivery, a multi-level BOM cost report
and export-order profitability via analytic accounting.

The client's own principle (spec §41) is the one we will hold to:
*"not a completely independent manufacturing system … create and update
standard Odoo documents rather than duplicate them."*

---

### 2. End-to-end flow

```mermaid
flowchart TD
    SO["Sales Order<br/>style x colour x size, qty, dozens, delivery date"] --> CONF{"Confirm SO"}
    CONF --> PLAN["Garment Plan created<br/>draft garment MO per colour/size<br/>project + analytic account"]
    PLAN --> S1["Stage 1: Yarn / Grey Fabric plan"]
    PLAN --> S2["Stage 2: Time and Action plan"]
    S1 --> RFQ["Yarn RFQ / PO"] --> YR["Yarn receipt"]
    YR --> KN{"Knitting"}
    KN -->|in-house| FMO["Fabric MO"]
    KN -->|subcontract| KPO["Knitting PO<br/>yarn sent to knitter"]
    FMO --> GF["Grey fabric in stock"]
    KPO --> GF
    S2 --> TASKS["Project tasks<br/>planned vs actual, delay days"]
    GF --> S3["Stage 3: Dyeing plan per colour<br/>approved lab dip"]
    S3 --> DPO["Dye-mill subcontract PO<br/>grey fabric sent"] --> DF["Dyed fabric in stock per colour"]
    DF --> S4["Stage 4: Cutting plan colour x size"]
    S4 --> S5["Stage 5: Final BOM<br/>fabric + accessories + packing"]
    S5 --> REL["Approve and release garment MOs"]
    REL --> PROD["Cutting, Sewing, QC, Packing"]
    PROD --> FG["Finished goods per colour / size"]
    FG --> DEL["Delivery order reserved per SO line"]
```

---

### 3. Requirements by area

#### 3.1 Sales Order (spec §3, §4, §42)

| ID | Requirement | § |
|---|---|---|
| SO-01 | Order lines by product variant: colour, size, other attributes, qty | 3.1 |
| SO-02 | Quantity in dozens shown alongside pieces | 3.1 |
| SO-03 | Delivery date per order | 3.1 |
| SO-04 | Export fields: export order Y/N, export customer, country, export reference, cost centre, shipment/container ref, LC/contract ref | 42 |
| SO-05 | Analytic account created/assigned on confirmation (e.g. `EXPORT/ABC-USA/SO0058`); optionally analytic plan with dimensions | 42 |
| SO-06 | On confirm: check garment configuration, prepare BOM, create main MO linked to SO/customer/variant/qty, create Garment Plan | 4 |
| SO-07 | Prevent duplicate plan/MO for the same SO unless authorised | 4 |

#### 3.2 Garment Plan (spec §5, §35, §37, §39)

| ID | Requirement | § |
|---|---|---|
| PLN-01 | Plan linked to SO, SO line, product, variant, main MO, customer, delivery date | 5 |
| PLN-02 | Five stages/tabs: Yarn-Grey Fabric, T&A, Dyeing, Cutting, Final BOM | 5 |
| PLN-03 | End-to-end status dashboard (SO → … → Delivery) | 35 |
| PLN-04 | Approval workflow per stage (Draft → Prepared → Submitted → Approved → In Progress → Completed; stage-specific variants listed in §37) | 37 |
| PLN-05 | Critical planning data locked after production starts unless authorised | 37 |
| PLN-06 | Traceability: SO→Plan, Plan→MO, Plan→PO, Fabric→Yarn, Grey→Dyeing, Dyed→Cutting, Cutting→MO, MO→FG, FG→Delivery; every transaction keeps its source reference | 39 |

#### 3.3 Stage 1 — Yarn / Grey Fabric (spec §6–§11)

| ID | Requirement | § |
|---|---|---|
| YRN-01 | Grey fabric plan header: number, SO, customer, fabric, fabric type, fabric requirement, planning date, yarn procurement date, procurement deadline, fabric production date, required completion date, related MO, subcontract option | 6 |
| YRN-02 | Multiple yarn lines: yarn, count, content, yield, KG/DZN, Qty DZN, Required KG (auto), Bags (auto), procurement date, deadline | 7 |
| YRN-03 | Yield/wastage formula configurable per company | 7 |
| YRN-04 | Check existing stock → procurement quantity | 8 |
| YRN-05 | Create RFQ/PO on approval (configurable): yarn, qty, UoM, vendor, required date, plan/SO/fabric-plan references | 8 |
| YRN-06 | Generate Fabric BOM: yarn components, consumption, yield, waste, qty, cost | 9 |
| YRN-07 | Knitting in-house (MO) or subcontracted (subcontract MO, yarn sent to vendor) | 10 |
| YRN-08 | Subcontract tracking: qty sent / expected / received / balance, vendor, dispatch date, expected return, actual receipt, rejection/wastage | 10 |
| YRN-09 | Reports: Fabric Planning, Yarn Requirement, Yarn Procurement | 11 |

#### 3.4 Stage 2 — Time & Action (spec §12–§15)

| ID | Requirement | § |
|---|---|---|
| TNA-01 | Project auto-created/linked per SO | 12 |
| TNA-02 | Activity list: yarn procurement, knitting, grey inspection, dyeing, fabric inspection, cutting, sewing, embroidery, printing, finishing, packing, final inspection, dispatch | 13 |
| TNA-03 | Task fields: description, required qty, plan/day, will start, will end, responsible, department, status, actual start, actual end | 13 |
| TNA-04 | Will End = Will Start + ⌈Required Qty ÷ Plan per Day⌉ working days, honouring calendar & holidays | 14 |
| TNA-05 | T&A report incl. delay days; Gantt view "if required" | 15 |

#### 3.5 Stage 3 — Dyeing (spec §16–§21)

| ID | Requirement | § |
|---|---|---|
| DYE-01 | Dyeing plan linked to SO, product, variant, colour, fabric, required qty | 17 |
| DYE-02 | Per colour: Qty DZN × KG/DZN = Required KG (auto) | 17 |
| DYE-03 | Header: planning date, dyeing deadline, dye mill/vendor, status | 18 |
| DYE-04 | Fabric 1, Fabric 2 details, add more fabrics | 18 |
| DYE-05 | Approved lab dip per colour, kept on the dyeing transaction | 19 |
| DYE-06 | Dyeing as subcontracting: send grey fabric, receive dyed fabric | 20 |
| DYE-07 | Track sent, received, expected, actual, shortage, rejection, dyeing wastage, send date, expected & actual receipt | 20 |
| DYE-08 | Reports: Dyeing Planning; Dye-mill vendor analysis (orders, KG sent/received, rejection, wastage, pending, avg completion time) | 21 |

#### 3.6 Stage 4 — Cutting (spec §22–§26)

| ID | Requirement | § |
|---|---|---|
| CUT-01 | Colour × size quantities fetched from SO; actual cutting recorded | 23 |
| CUT-02 | Size-wise fabric consumption per piece (configurable) | 24 |
| CUT-03 | Total fabric consumption = cutting pcs × consumption/pc | 24 |
| CUT-04 | Required, planned, actual, good, excess, rejected pcs; fabric consumed, remaining, waste — excess & rejection reported separately | 25 |
| CUT-05 | Fabric reconciliation: opening + received = available − consumed − wastage − rejection = remaining | 26 |

#### 3.7 Stage 5 — Final BOM & Cost (spec §27–§31)

| ID | Requirement | § |
|---|---|---|
| BOM-01 | Final BOM: dyed fabric (main/secondary/types), accessories (buttons, zippers, labels, thread, elastic, tags), packing (polybags, cartons, materials) | 27 |
| BOM-02 | Accessory consumption by variant | 28 |
| BOM-03 | Calculation property per accessory line: per piece, per dozen, percentage, fixed, per colour, per size, per order, consumption-based — configurable, not hard-coded | 29 |
| BOM-04 | Full hierarchy: Garment → Dyed fabric → Grey fabric → Yarn; accessories; packing; production cost | 30 |
| BOM-05 | Multi-level BOM cost report: Material + Subcontracting + Manufacturing + Other = Final cost | 31 |

#### 3.8 Main MO, Production, Delivery (spec §32–§34)

| ID | Requirement | § |
|---|---|---|
| MO-01 | Main MO linked to SO, plan, fabric plan, dyeing plan, cutting plan, final BOM, accessories, FG; uses final approved BOM | 32 |
| MO-02 | Cutting → Garment production → Quality inspection → Packing → FG → Inventory | 33 |
| MO-03 | FG stocked by product/colour/size/variant | 33 |
| DEL-01 | Each colour/size becomes available for delivery; delivery auto-reserves FG | 34 |
| DEL-02 | Delivery only against available FG unless authorised override | 34 |

#### 3.9 Reports (spec §36) and Master data (spec §38)

| ID | Report |
|---|---|
| RPT-1 | Garment Production Planning (SO, customer, product, variant, colour, size, qty, current stage, planned/actual completion, delay) |
| RPT-2 | Yarn Requirement (yarn, count, content, yield, KG/DZN, DZN, KG, bags, stock, procurement qty, PO, vendor) |
| RPT-3 | Fabric Planning (fabric, SO, required, produced, sent, received, balance, deadline) |
| RPT-4 | Time & Action (activity, start, end, required qty, daily plan, actual qty, delay) |
| RPT-5 | Dyeing (dye mill, fabric, colour, sent, received, rejection, balance, deadline) + vendor analysis |
| RPT-6 | Cutting (colour, size, required, cut, good, excess, rejection, fabric consumption, remaining, waste) |
| RPT-7 | BOM Cost (product, level, component, qty, unit cost, total, subcontract, manufacturing, final) |
| RPT-8 | Order Status (SO → Yarn → Fabric → Dyeing → Cutting → Production → Packing → FG → Delivery) |

Master data (MST-01): products (garment, fabric, grey fabric, yarn, accessories,
packing), attributes (colour, size, style, fabric type, yarn count, content),
production configuration (fabric & yarn consumption, KG/DZN, yield, waste %,
size-wise & accessory consumption), vendors (yarn suppliers, knitters, dye
mills, other subcontractors).

---

### 4. Worked scenario (used in the client document)

> Numbers are **illustrative** and internally consistent. The client's own
> examples are not (see [03_GAP_AUDIT_AND_QUESTIONS.md](03_GAP_AUDIT_AND_QUESTIONS.md) G-01), so the real
> loss formula must be confirmed.

**Order SO/2026/0058** — ABC USA, Polo Shirt, ship 2026-12-15, export, LC ref.

| Colour | S | M | L | Total pcs | Dozens |
|---|---|---|---|---|---|
| Black | 100 | 200 | 200 | 500 | 41.67 |
| White | 100 | 200 | 200 | 500 | 41.67 |
| **Total** | 200 | 400 | 400 | **1,000** | **83.33** |

1. **Confirm SO** → Plan `GP/2026/0012`, 6 draft garment MOs (one per colour/size),
   project "SO/2026/0058 – ABC USA", analytic account `EXPORT/ABC-USA/SO0058`.
2. **Cutting consumption** (dyed fabric, kg/pc): S 0.35, M 0.38, L 0.42 →
   per colour 100×0.35 + 200×0.38 + 200×0.42 = **195 kg**; both colours **390 kg**
   (= 4.68 kg/dozen).
3. **Dyeing** (process loss 8%) → grey fabric needed = 390 ÷ 0.92 = **423.9 kg**;
   two dyeing lines, Black 212.0 kg grey / White 212.0 kg grey, dye mill "ABC Dyeing",
   lab dips "Black – LD-001", "White – LD-002".
4. **Knitting** (loss 3%) → yarn = 423.9 ÷ 0.97 = **437.0 kg**; yarn lines
   Cotton 30/1 combed 95% = 415.2 kg → 17 bags of 25 kg (round up);
   Spandex 40D 5% = 21.9 kg → 5 cones of 5 kg. Stock has 100 kg cotton free →
   RFQ for 315.2 kg cotton + 21.9 kg spandex.
5. **T&A**: Sewing 1,000 pcs at 250/day → 4 working days; start Mon 2026-11-16
   → end Thu 2026-11-19 (a public holiday in between moves it one day later).
6. **Cutting**: Black M required 200, cut 204, good 200, excess 4, rejected 0;
   fabric consumed 204 × 0.38 = 77.5 kg.
7. **Final BOM** (per garment): dyed fabric by size; buttons 3/pc → 3,000;
   main label 1/pc; size label 1/pc (size-specific); polybag 1/pc;
   carton 20 pcs/carton → ⌈1,000 ÷ 20⌉ = **50 cartons**.
8. **Approve Final BOM** → 6 MOs confirmed with the approved BOM → work orders
   Cutting / Sewing / QC / Packing → 1,000 pcs FG by colour/size.
9. **Delivery** for SO/2026/0058 is reserved line by line; delivering more
   than produced is blocked unless a "Delivery Override" user validates.
10. **Profitability**: invoice value − (yarn PO + knitting PO + dye-mill PO +
    accessories + MO labour/overhead + freight & export bills) on the analytic account.

---

### 5. Stage status model (PLN-03/04)

| Stage | Statuses (from spec §37, normalised) |
|---|---|
| Yarn / Grey Fabric | Draft → Submitted → Approved → PO Created → Yarn Received → Fabric Ready → Completed |
| Time & Action | Not Started → In Progress → Completed (computed from tasks) |
| Dyeing | Draft → Approved → Fabric Sent → Processing → Received → Completed |
| Cutting | Draft → Approved → Cutting Started → Cutting Completed → Reconciled |
| Final BOM | Draft → Submitted → Approved → MO Released |
| Main MO / FG / Delivery | Computed from standard MO & picking states |

Open requirement questions and inconsistencies: [03_GAP_AUDIT_AND_QUESTIONS.md](03_GAP_AUDIT_AND_QUESTIONS.md).

---

# Document 2 — Odoo module mapping: standard, customised, new

*Source: `02_MODULE_MAPPING.md`*

## 02 — Odoo Module Mapping: Standard vs Customise vs New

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

### A. Inventory summary

| Verdict | Modules | Examples |
|---|---|---|
| Core — install | 58 | sale, purchase, stock, mrp, mrp_subcontracting, project, sale_project, project_purchase, project_stock, account, analytic; Enterprise: project_enterprise (Gantt), quality_control, quality_mrp, mrp_account_enterprise, account_accountant, account_reports, currency_rate_live, account_3way_match |
| Recommended | 4 | purchase_requisition, stock_picking_batch, mrp_workorder, mrp_workorder_hr_account |
| Optional | 15 | client-country `l10n_<country>`, mrp_subcontracting_dropshipping, mrp_plm, documents, stock_barcode, crm, account_budget, maintenance |
| Installed automatically | 119 | dependencies and auto-install bridges |
| Checked, not needed | 24 | mrp_mps, planning, approvals, repair, product_expiry, timesheets, payroll, web_studio |
| Not relevant | 1,231 | POS, website, marketing, helpdesk, rental, subscriptions, other-country localisations, tests, themes |
| **Total** | **1,451** | Community 693 · Enterprise 754 · other 4 |

### B. Modules used, by role

#### Customise (inherited by the one module)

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

#### Configure / Use (standard)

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

### C. Requirement → solution

Client references: **Client spec §N p.P** = section and page of the client's file `Garments Manufactring Planning Module.docx` (map in 01 §0).

#### Sales Order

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

#### Garment Plan

Client spec §5 p.4–5, §35 p.23, §37 p.25–26, §39 p.27–28.

| ID | Solution | Type |
|---|---|---|
| PLN-01 | `garment.plan` + `garment.plan.line` | New |
| PLN-02 | Plan form with five stage tabs | New |
| PLN-03 | Stored stage-status computes; Order Status kanban | New |
| PLN-04/05 | States per stage, group-gated buttons, `mail.thread`, field locks | New |
| PLN-06 | Order project on every document (L6, L8, L10) + `garment_plan_id` (L20) | Customise |

#### Stage 1 — Yarn / Grey Fabric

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

#### Stage 2 — Time & Action

Client spec §12–§15 p.9–11.

| ID | Solution | Type |
|---|---|---|
| TNA-01 | Order project from `sale_project` (L1) | Configure |
| TNA-02 | Activity list = standard **project template** tasks (L3), one template per buyer if needed | Configure |
| TNA-03 | T&A fields on `project.task` | Customise |
| TNA-04 | `resource.calendar.plan_days(..., compute_leaves=True)` | Customise |
| TNA-05 | Delay days, report; standard task Gantt (`planned_date_begin`/`date_deadline`) + Gantt views of plans | New + Use |

#### Stage 3 — Dyeing

Client spec §16–§21 p.12–15.

| ID | Solution | Type |
|---|---|---|
| DYE-01..04 | `garment.dyeing.plan` + lines | New |
| DYE-05 | `garment.lab.dip` register (files optionally in `documents`) | New |
| DYE-06 | Dyed fabric colour variants with subcontract BOM (dye mill); PO with `project_id`; grey resupply (L11, L12) | Use + Customise |
| DYE-07 | Computed tracking + rejection/shortage fields; dye-mill receipt quality checks (EE) | Customise |
| DYE-08 | Dyeing + vendor analysis reports | New |

#### Stage 4 — Cutting

Client spec §22–§26 p.15–18.

| ID | Solution | Type |
|---|---|---|
| CUT-01..04 | `garment.cutting.plan` + lines; `garment.size.consumption` | New |
| CUT-04 | Post actual fabric to MO raw move; rejects → `stock.scrap` | Customise |
| CUT-05 | Reconciliation from stock moves | New |

#### Stage 5 — Final BOM & cost

Client spec §27–§31 p.18–21.

| ID | Solution | Type |
|---|---|---|
| BOM-01/02 | Standard BOM with variant-specific lines, generated from plan | Customise |
| BOM-03 | `garment.accessory.rule` (8 methods) | New |
| BOM-04 | Standard multi-level BOM | Use |
| BOM-05 | BoM Overview (+subcontract cost L16) extended; landed costs; labour (L17); MO cost analysis (EE) | Customise + Use |

#### MO, production, delivery, profitability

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

### D. The one new module: `dotbd_garment_planning`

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

### E. What we do not build (standard already does it)

Gantt engine, quality checks, MO cost analysis, order project and analytic account creation, T&A template copy, stock valuation, landed
costs, subcontract resupply and subcontract MO, work-order costing, multi-level BOM explosion,
MO ↔ SO link, delivery reservation, vendor bills and 3-way match, analytic lines, project
profitability, Gantt, colour/size grid entry, live currency rates, localisation.

---

# Document 3 — Gap audit and open questions

*Source: `03_GAP_AUDIT_AND_QUESTIONS.md`*

## 03 — Requirement Gap Audit & Client Questions

Produced with the `requirements-gap-auditor` skill against
[01_CLIENT_REQUIREMENT_FLOW.md](01_CLIENT_REQUIREMENT_FLOW.md). Findings are
labelled **Absent** (not in spec), **Weak** (mentioned, not specified),
**Inconsistent** (spec contradicts itself) or **Deferred** (fine to decide later).

### Summary

The spec is strong on *what documents* and *what fields*; it is thin on
**formulas, process losses, who approves, what happens to leftovers,
change management and non-functional needs**. None of the gaps block a
quotation, but G-01, G-02, G-03, G-04 and G-12 change effort and must be
answered in the discovery workshop (Phase 0). The quotation states its
assumptions for each.

### Findings

| # | Type | Finding | Evidence | Impact | Assumption used in quote |
|---|---|---|---|---|---|
| G-01 | Inconsistent | Yarn KG/DZN = 2.50 (§7, §17) equals 0.21 kg/pc, but size-wise consumption is 0.35–0.46 kg/pc (§24) = 4.2–5.5 kg/dz. Both cannot be the same fabric basis. | §7, §17, §24 | Wrong yarn purchases | KG/DZN is entered by user; loss chain configurable; both methods supported |
| G-02 | Weak | "Yield/wastage formula configurable" but no formula; knitting, dyeing and cutting losses are not chained back to yarn | §7, §9 | Core calculation | Gross-up: need ÷ (1 − loss%) per stage, configurable |
| G-03 | Absent | Plan granularity: one plan per SO? multi-style SO? yarn bought for several SOs together? | §5 | Data model | One plan per SO, many styles/lines inside |
| G-04 | Absent | Sewing, embroidery, printing, washing: in-house or subcontracted (CMT)? Cut-panel stock between cutting and sewing? | §13, §33 | Stock flow | In-house as MO work orders; subcontracted ops = change request |
| G-05 | Absent | Excess pcs, rejected pcs, B-grade, remaining fabric — returned to stock, sold, scrapped? | §25, §26 | Stock/valuation | Excess → FG stock; rejects scrapped; remaining fabric back to stock |
| G-06 | Weak | Labour & overhead cost source: work-centre hourly cost, piece rate, or CM per dozen? | §30, §31 | Cost report | Work-centre hourly cost + fixed "other cost per dozen" |
| G-07 | Absent | Packing: solid vs assorted (ratio) cartons, packing list, carton marks; export documents | §27, §42 | Final BOM, delivery | Solid packing, carton = ⌈qty ÷ pcs per carton⌉; export docs out of scope |
| G-08 | Weak | Approvers per stage; editable fields after approval; buyer amendments (qty/colour change after planning) | §37 | Workflow | 2 roles (Planner, Planning Manager); amendments via "Revise" creating a new revision |
| G-09 | Inconsistent | "Manufactured Quantity ≤ Available Production Quantity" | §34 | Delivery guard | Read as: delivered qty ≤ produced qty per SO line |
| G-10 | Absent | T&A back-scheduling from ex-factory date; buyer-specific templates; delay alerts | §14 | T&A | Forward + backward scheduling; templates; daily delay activity |
| G-11 | Absent | Lab dip approval by buyer, fabric inspection (4-point), AQL final inspection — records or task status only? | §19, §33 | Quality | Lab dip register; standard quality points on receipts and final check; 4-point/AQL worksheets optional |
| G-12 | Absent | Deployment & edition (Odoo Online cannot run custom modules), users, companies/warehouses, sales vs company currency, country localisation, language | — | Feasibility | Odoo 19 Enterprise on Odoo.sh or on-premise; 1 company, 1 warehouse; English |
| G-13 | Absent | Data migration: products, variants, BOMs, open orders, opening stock | — | Effort | Import templates provided; client loads data (migration optional item) |
| G-14 | Absent | Report format: screen, PDF, Excel? Dashboards? | §36 | Effort | Screen (list/pivot/graph) + PDF for 8 reports; Excel via standard export |
| G-15 | Deferred | One analytic account per SO vs multi-dimension plan | §42 | Accounting | One account per export SO under plan "Export Orders"; extra dimensions later |
| G-16 | Absent | Yarn lot, dye lot / shade tracking (shade variation across dye lots affects cutting) | — | Traceability | Lot tracking on dyed fabric enabled (standard) |
| G-17 | Weak | "Unless specifically authorised" — who, and what does re-planning do to POs/MOs already created? | §4 | Controls | Planning Manager only; existing docs kept, new revision linked |
| G-18 | Absent | Knit only, or woven too (fabric in metres, GSM/width)? Yarn UoM kg vs lbs? | §6 | Scope | Knit fabrics in kg; yarn in kg |
| G-19 | Inconsistent | Cutting example: cut 1,020 = good 1,000 + excess 20, yet 5 rejected on top (would need 1,025 cut) | §25 | Cutting maths | good = cut − rejected; excess = good − required |

### Assumptions (stated in the quotation)

A1 Knit garments; fabric in kg. A2 Odoo 19 Enterprise on Odoo.sh or on-premise.
A3 One plan per SO. A4 English UI. A5 One company, one warehouse.
A6 Sewing/finishing in-house as MO work orders. A7 Reports on screen + PDF.
A8 Client prepares master data in our import templates.
A9 Two approval roles. A10 Solid carton packing.
A11 The partner's company coordinates the end client: answers within 2 working days, master data in week 1, UAT.
A12 4-week build: scope frozen at end of week 1. A13 International module; client-country localisation is configuration.

### Constraints

- Odoo Online (SaaS) **cannot** install custom modules → Odoo.sh or on-premise is mandatory.
- Client uses **Odoo 19 Enterprise** (confirmed 2026-09-14): Gantt, Quality, cost analysis and shop floor are available.
- Standard BOM lines scale linearly with quantity; fixed/per-order/rounded quantities need custom handling at MO release.

### Open questions for the client (go into the client document)

1. Edition confirmed: **Odoo 19 Enterprise**. Is it already running? Hosting on Odoo.sh or own server (Odoo Online cannot run custom modules)? How many users?
2. One garment plan per Sales Order — or do you plan by style, or combine several orders for yarn buying?
3. Please share your real yarn calculation: does KG/DZN refer to yarn, grey fabric or dyed fabric? What loss % do you use for knitting, dyeing, cutting?
4. Is knitting in-house, outsourced or both? Is sewing/embroidery/printing/washing in-house or outsourced?
5. Do you need to track cut panels / bundles between cutting and sewing?
6. What happens to excess pieces, rejected pieces, and leftover fabric?
7. How do you cost labour: per hour, piece rate, or CM per dozen? Which overheads?
8. Packing: solid or assorted cartons? Do you need a packing list from the system?
9. Who prepares and who approves each stage? What may change after approval?
10. How are buyer changes (qty, colour, size, date) handled after planning starts?
11. Should T&A be planned backwards from the shipment date?
12. Do you need inspection records (fabric 4-point, AQL) or only task status?
13. Do you track dye lots / shades?
14. Reports: on screen and PDF enough, or formatted Excel?
15. One analytic account per export order enough, or also by customer/country/style?
16. Currencies: which sales currency (e.g. USD) and which company/purchase currency? Which country localisation (chart of accounts, taxes)?
17. Existing data to migrate (products, BOMs, open orders, stock)?
18. Knit only, or woven fabrics (metres) as well?

### Recommended next skill

`requirements-interrogator` in the Phase 0 workshop to close G-01…G-18, then
`requirements-traceability-starter` to lock the ID set before build.

---

# Document 4 — Architecture and design decisions

*Source: `06_ARCHITECTURE.md`*

## 06 — Architecture: `dotbd_garment_planning` on Odoo 19

Client requirement references (section and page of the client's file `Garments Manufactring Planning Module.docx`) are mapped in `01_CLIENT_REQUIREMENT_FLOW.md` §0 and per feature in `addons/dotbd_garment_planning/FEATURES.md` §16.

All `file:line` references are to Odoo's standard source:
`odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons/…` (checked 2026-09-14).

---

### 1. Layers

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

### 2. Material & document chain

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

### 3. Data model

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

### 4. Key sequences

#### 4.1 Confirm Sales Order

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

#### 4.2 Release production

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

### 5. Architecture decisions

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

### 6. Security

| Group (privilege "Garments Planning") | Rights |
|---|---|
| User | Read all planning; update T&A actuals |
| Planner | Create/edit stage records in Draft; submit; generate RFQ/subcontract PO drafts |
| Planning Manager (implies Planner) | Approve, release MOs, re-plan, revise, edit locked fields |
| Delivery Override | Validate delivery above produced quantity |

Multi-company record rules on every model with `company_id`. Sudo only inside
procurement hooks, never around user-facing searches; every search scoped by
`company_id`.

### 7. Non-functional

- Up to ~50 SO lines × 10 stages per plan; computed status fields `store=True` with narrow `@api.depends`.
- Report SQL views indexed on `sale_order_id`, `garment_plan_id`.
- Audit: `mail.thread` + tracking on every state and quantity field.
- Upgrades: manifest version bump on every stored-field change.
- Translations: `.pot` generated; English delivered.

---

# Document 5 — ERP integration map

*Source: `10_ERP_INTEGRATION_MAP.md`*

## 10 — ERP Integration Map: how every module connects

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

### 1. Hub diagram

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

### 2. Link table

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

### 3. Spec §39 traceability controls → links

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

### 4. What the module adds to connect (connector list)

| Connector | Where | Purpose |
|---|---|---|
| `_garment_ensure_skeleton_boms()` | `sale.order` before confirm | MTO needs a BOM to create L4 |
| `_should_auto_confirm_procurement_mo()` | `stock.rule` | L4 MOs stay draft until Final BOM |
| `_garment_create_plan()` / `_garment_create_project()` | `sale.order` after confirm | plan + lines, L1/L2/L3 order project from template, L6 project on MOs, plan + project on deliveries |
| `_garment_link_document(vals)` / `_garment_link_records(*recordsets)` | `garment.plan` | writes `project_id` + `garment_plan_id` on every PO and MO the plan creates, and on receipts, subcontract MOs and resupply transfers created when those POs are confirmed (`purchase.order.button_confirm`) (L6, L8, L10, L20). Stage BOMs get the plan only (AD-18) |
| `_prepare_analytic_account_data()` override | `sale.order` | L2 export naming |
| T&A date compute | `project.task` | L3 dates; writes `planned_date_begin`/`date_deadline` for the task Gantt |
| Delivery guard | `stock.picking.button_validate` | DEL-02 |

### 5. Result: management views that need no custom report

- **Project profitability** (L7, L9, L19): revenue vs purchases, subcontracting, production, stock costs per order.
- **Analytic reports** (L2, L8, L10, L17): costs by export order.
- **MO cost analysis** (`mrp_account_enterprise`, `mrp.report`) and **BoM Overview** (L16).
- Custom reports are only for garment-specific views (RPT-1…RPT-8).

---

# Document 6 — Install and setup

*Source: `11_INSTALL_AND_SETUP.md`*

## 11 — Install & Setup: one module installs and configures everything

Client requirement references (section and page of the client's file `Garments Manufactring Planning Module.docx`) are mapped in `01_CLIENT_REQUIREMENT_FLOW.md` §0 and per feature in `addons/dotbd_garment_planning/FEATURES.md` §16.

**Goal (user requirement, 2026-09-14):** the client installs **one module, `dotbd_garment_planning`**,
and gets a working garment ERP: every required Odoo app installed, the right settings switched on,
starting data created, and users given the right access. Nothing to pick by hand in Apps or Settings.

Edition: **Odoo 19 Enterprise**. Hosting: Odoo.sh or own server (Odoo Online cannot run custom modules).
International: the client's country localisation is the only thing installed before our module.

Evidence paths are in `odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons/…`, checked 2026-09-14.

---

### 1. Install sequence

```mermaid
flowchart LR
    A["New Odoo 19 Enterprise DB"] --> B["Company country + l10n_&lt;country&gt;<br/>(chart of accounts, taxes)"]
    B --> C["Install dotbd_garment_planning"]
    C --> D["Odoo installs all dependencies<br/>58 core apps + technical links"]
    D --> E["Module data files<br/>groups, attributes, work centres,<br/>T&A template, sequences"]
    E --> F["post_init_hook<br/>settings, MTO route, locations,<br/>resupply, quality points per warehouse"]
    F --> G["Ready: Garments menu,<br/>admin = Planning Manager"]
```

Command (on-premise / Odoo.sh shell):
```bash
python -m odoo -c odoo.conf -d <db> -i dotbd_garment_planning --stop-after-init
```

### 2. Apps installed automatically (manifest `depends`)

One explicit list; Odoo resolves the rest. Checked with a closure script: this list covers **all 58
core modules** of [09_ODOO_MODULE_INVENTORY.md](09_ODOO_MODULE_INVENTORY.md) with no gaps.

```python
'depends': [
    # Sales
    'sale_management', 'sale_product_matrix', 'sale_mrp', 'sale_project', 'sale_margin',
    # Purchase
    'purchase_stock', 'purchase_mrp', 'purchase_product_matrix', 'account_3way_match',
    # Inventory & costs
    'stock_landed_costs', 'mrp_landed_costs',
    # Manufacturing & subcontracting
    'mrp_subcontracting_purchase', 'mrp_subcontracting_account', 'mrp_subcontracting_landed_costs',
    'mrp_account_enterprise',
    # Project hub & T&A
    'project_enterprise', 'project_mrp_account', 'project_purchase', 'project_stock_account',
    # Quality
    'quality_mrp', 'mrp_subcontracting_quality',
    # Accounting
    'accountant', 'account_reports', 'currency_rate_live',
    # People, contacts, dashboards
    'hr', 'contacts',
    'spreadsheet_dashboard_mrp_account', 'spreadsheet_dashboard_stock', 'spreadsheet_dashboard_purchase_stock',
],
'post_init_hook': 'post_init_hook',
```

**Not in `depends`, switched on where Odoo already offers them** (standard `module_*` fields on the Purchase,
Inventory and Manufacturing settings pages, `base/models/res_config.py:350`): purchase agreements,
batch transfers, PLM, quality worksheets. Supplier → knitter dropship (`mrp_subcontracting_dropshipping`) and
the shop-floor tablet (`mrp_workorder`) are installed from Apps if wanted. (As built: not repeated on the
Garments settings page, to avoid two copies of the same switch.)

### 3. Settings switched on at install

`post_init_hook` creates a `res.config.settings` record and calls `execute()`, exactly as if an admin
ticked the boxes (implied groups are added to all internal users).

| Setting field | Evidence | Why the garment flow needs it |
|---|---|---|
| `group_product_variant` | `product` settings | Colour × Size variants |
| `group_uom` | `uom` settings | Pieces, Dozens, kg, cones, cartons |
| `group_stock_production_lot` | `stock/models/res_config_settings.py:13` | Yarn / dye lots |
| `group_lot_on_delivery_slip` | `stock/models/res_config_settings.py:17` | Lots on dispatch documents |
| `group_stock_multi_locations` | `stock/models/res_config_settings.py:46` | Quarantine / Rejected locations |
| `group_stock_adv_location` | `stock/models/res_config_settings.py:23` | Multi-step routes (MTO, subcontract resupply) |
| `group_mrp_routings` | `mrp/models/res_config_settings.py:17` | Work orders: Cutting, Sewing, QC, Packing |
| `group_analytic_accounting` | `analytic` settings | Order analytic accounts, profitability |

Also in the hook:

| Action | Evidence | Why |
|---|---|---|
| Activate route **Replenish on Order (MTO)** | archived by default: `stock/data/stock_data.xml:42-46` (`active=False`) | Garment MOs per sales order line (L4) |
| Resupply subcontractor on every warehouse (`subcontracting_to_resupply`) | `mrp_subcontracting/models/stock_warehouse.py:11`; route `mrp_subcontracting_data.xml:7` only on `warehouse0` | Yarn and grey fabric sent to knitters / dye mills |
| Create **Rejected** internal location per warehouse | — | Dyeing/knitting rejections, quality failures |
| Create quality points per warehouse: yarn receipt, knitter receipt, dye-mill receipt, cutting, embroidery, printing, sewing, final garment and packing — nine in all | `quality.point` `picking_type_ids`, `product_ids`, `failure_location_ids` (`quality/models/quality.py:45-70`) | Standard inspections (L18); client blueprint point 53 |
| Create the **stage locations** per warehouse: Cutting, Embroidery / Printing, Sewing, Finishing, Packing, Leftover, Waste (field `garment_stage_code` on `stock.location`) | — | Cut panels, work in progress and leftover fabric are real stock in their own place (points 51, 78) |
| Receipt Quality Control = 3 steps (company option, default 1 step): set `reception_steps='three_steps'` on every warehouse; receipt points on `qc_type_id` (else `in_type_id`), moved by `garment_setup_code` | `stock/models/stock_warehouse.py:196-201` (write → `_update_location_reception`, routes), push Input→QC→Stock `:779` | Standard Receive, Quality Control, then Store for clients with an inspection area |
| Store company defaults (colour/size attributes, T&A template, loss formula) | `res.company` garment fields | Settings page ready |

The hook body is one idempotent method, `res.company._garment_apply_setup()`, also exposed as a
**"Re-apply garment setup"** button in Settings (new company or new warehouse later).

```python
def post_init_hook(env):
    env['res.config.settings'].create({
        'group_product_variant': True, 'group_uom': True,
        'group_stock_production_lot': True, 'group_lot_on_delivery_slip': True,
        'group_stock_multi_locations': True, 'group_stock_adv_location': True,
        'group_mrp_routings': True, 'group_analytic_accounting': True,
    }).execute()
    env.ref('stock.route_warehouse0_mto').active = True
    env['res.company'].search([])._garment_apply_setup()
```

### 4. Starting data (data files, `noupdate="1"`)

| Data | Records |
|---|---|
| Product attributes | Colour, Size (variants created always) |
| Product categories | Garments, Yarn, Grey Fabric, Dyed Fabric, Accessories, Packing |
| Work centres | Cutting, Sewing, Quality Check, Packing (hourly cost 0, client fills) |
| T&A project template | 13 tasks: yarn procurement, knitting, grey inspection, dyeing, fabric inspection, cutting, sewing, embroidery, printing, finishing, packing, final inspection, dispatch |
| Fabric types | Single Jersey, Pique, Rib, Fleece |
| Attribute Style | no-variant attribute for style references (spec §38) |
| Unit Dozens | standard `uom.product_uom_dozen` activated by setup |
| Import templates | 8 xlsx files offered in the Import dialog (User Guide §2.2) |
| Activity type | "T&A Delay" |
| Loss formula | Default: knitting 0%, dyeing 0%, cutting 0% (client sets real values) |
| Sequences | GP/, GFP/, GDP/, GCP/, GFB/ |
| Scheduled action | Daily T&A delay activities |
| Activity type | "T&A delay" |

No products, prices, taxes or currencies are created — those are client data (international module).

### 5. User access (`res.users`)

Privilege **"Garments Planning"** (`res.groups.privilege`, category Manufacturing — Odoo 19 pattern,
same as `mrp/security/mrp_security.xml:5-15`). Each garment role **implies the standard app groups**, so
assigning one role gives the person working access in every app the process touches.

| Group (xml id) | Implies (verified xml ids) | Can do |
|---|---|---|
| Garment User `group_garment_user` | `sales_team.group_sale_salesman`, `purchase.group_purchase_user`, `stock.group_stock_user`, `mrp.group_mrp_user`, `project.group_project_user`, `quality.group_quality_user` | Read all plans and reports; enter orders; update T&A actuals and cutting actuals |
| Planner `group_garment_planner` | Garment User | Create / edit stage plans in Draft, submit, generate RFQ / subcontract PO drafts |
| Planning Manager `group_garment_manager` | Planner + `mrp.group_mrp_manager`, `purchase.group_purchase_manager`, `stock.group_stock_manager`, `project.group_project_manager`, `quality.group_quality_manager` | Approve, release MOs, re-plan, revise, edit locked fields, Garments settings |
| Garment Costing `group_garment_costing` | Garment User + `account.group_account_readonly` | BOM cost report, MO cost analysis, order profitability |
| Delivery Override `group_garment_delivery_override` | `stock.group_stock_user` | Validate deliveries above produced quantity |
| Per-stage roles (client blueprint point 69): Yarn Procurement User, Fabric / Dyeing / Cutting / Embroidery / Production / Quality / Packing Manager, Garments Administrator | Garment User or Planner (Administrator: Planning Manager) | The same working access, named after the desk that uses it, so a factory can hand out one role per department |

Group xml ids verified in: `sales_team/security/sales_team_security.xml`, `purchase/security/purchase_security.xml`,
`stock/security/stock_security.xml`, `mrp/security/mrp_security.xml`, `project/security/project_security.xml`,
`quality/security/quality.xml:10,18`, `account/security/account_security.xml`.

- **Administrator** becomes Planning Manager + Garment Costing through `user_ids` on our group records
  (`base.user_admin` is `noupdate`, so never write the user record itself).
- **Model access** (`ir.model.access.csv`): User = read; Planner = read/write/create on stage models;
  Manager = full incl. unlink; Costing = read on report models.
- **Record rules**: multi-company (`company_id in company_ids`) on every garment model; sudo only inside
  procurement hooks.

### 6. Settings → Garments (`res.config.settings` section)

Company-dependent (`related='company_id.…'`, `readonly=False`). **No field may start with `default_`**
(reserved by Odoo; breaks the whole settings page).

| Field | Purpose |
|---|---|
| `garment_colour_attribute_id`, `garment_size_attribute_id` | Which attributes mean colour and size |
| `garment_tna_template_id` | Project template copied for every garment order |
| `garment_export_analytic_prefix` | Prefix of export order analytic accounts (default EXPORT) |
| `garment_loss_formula_id` | Default knitting / dyeing / cutting loss |
| `garment_rejected_location_id` | Where rejected goods go |
| `garment_auto_rfq_on_approval` | Create RFQs automatically when Stage 1 is approved (spec §8 "configurable option") |
| `garment_delivery_control` | Block / warn when delivering above produced quantity |
| `garment_bag_capacity_kg` | Default yarn bag size |
| Button | "Re-apply garment setup" → `_garment_apply_setup()` |

### 7. Upgrade and uninstall

- **Upgrade** (`-u dotbd_garment_planning`): data files are `noupdate`, client edits survive; the idempotent setup runs again (AD-22); bump the
  manifest version whenever a stored field is added (Odoo.sh `UndefinedColumn`). Stop the Odoo service before
  a one-off `-u`, start it after.
- **Uninstall** removes garment models, fields and menus. Standard documents (SO, PO, MO, pickings,
  projects, invoices) and the installed apps stay.

### 8. Verification after install (`tests/test_install.py` + manual)

Automated and green on a fresh Enterprise DB (2026-09-14): items 1–6 in `tests/test_install.py`, screens in `tests/test_ui.py`.

- [ ] Garments menu visible for admin; admin in Planning Manager and Garment Costing
- [ ] New user with only "Garment User" can open Sales, Purchase, Inventory, Manufacturing, Project, Quality
- [ ] Variants, UoM, lots, multi-step routes, work orders, analytic accounting enabled
- [ ] Route "Replenish on Order (MTO)" active; resupply subcontractor enabled on each warehouse
- [ ] Rejected location, the 7 stage locations and the 9 quality points exist per warehouse
- [ ] Colour/Size attributes, 4 work centres, T&A template (13 tasks), fabric types, sequences exist
- [ ] Settings → Garments opens without error; "Re-apply garment setup" runs twice without duplicates
- [ ] Fresh DB: localisation first, then `-i dotbd_garment_planning` — no traceback

---

# Document 7 — User guide

*Source: `client_delivery/User_Guide.md`*

## Garments Planning & Production — User Guide

Odoo 19 Enterprise · module "Garments Planning & Production" · version 19.0.1.3

This guide is for the people who set up and use the system: planners, planning managers, merchandisers,
store and production staff, and costing. It follows one order from sales order to delivery.
The example numbers are the sample order used in the Solution Document: 1,000 polo shirts in Black and
White, sizes S, M and L.

---

*References such as "§7 p.5–6" point to the section and page of your requirement file "Garments Manufactring Planning Module.docx" (33 pages).*

### 1. Who does what

| Role (Settings > Users) | What the person can do |
|---|---|
| **Garments Planning: User** | See all plans and reports, enter sales orders, record T&A actual dates and cutting quantities, record lab dips. Also gets working access to Sales, Purchase, Inventory, Manufacturing, Project and Quality. |
| **Garments Planning: Planner** | Everything a User does, plus prepare and submit stage plans, generate RFQs, BOMs, knitting and dye-mill orders, post cutting to production. |
| **Garments Planning: Planning Manager** | Everything a Planner does, plus approve stages, release production, re-plan an order, change data after approval, Garments settings. |
| **Garments Special Rights: Garment Costing** | BOM cost structure, cost report, profitability (read access to accounting). |
| **Garments Special Rights: Delivery Override** | Validate a delivery for more garments than production has finished. |

The administrator is Planning Manager and Garment Costing from the start.

---

### 2. One-time setup

*Your requirement document: §38 p.26–27 (master data), §41 p.28–29.*

> To learn first, load sample orders: **Garments → Configuration → Load Demo Data** (test databases only). Step-by-step
> walkthrough with the demo orders: `HOW_TO_USE.md` in the module folder.

#### 2.1 Settings (Garments > Configuration > Settings)

| Setting | What to enter |
|---|---|
| Colour and Size | Already set to the attributes *Colour* and *Size*. Change only if you use other attributes. |
| Time & Action Template | The project whose tasks are your T&A activities (see 2.4). Choose **Forward from the order date** or **Backward from the delivery date**. |
| Loss Formula | Your default knitting loss %, dyeing loss % and cutting allowance %. **They start at 0%: enter your real values before planning.** |
| Yarn Bags | Default bag or cone weight (25 kg). Each yarn can have its own size. |
| Create RFQs on yarn plan approval | On: approving a yarn plan creates the purchase requests. Tick *Confirm Yarn Purchase Orders* to confirm them straight away. |
| Delivery Control | **Block**: deliveries above produced quantity are stopped (Delivery Override users may still validate). |
| Rejected Goods | Location for rejected fabric and failed quality checks (created for you). |
| Receipt Quality Control | **Check on the receipt (1 step)**: inspect yarn and fabric on the receipt itself. **Receive, Quality Control, then Store (3 steps)**: goods go to Input, are inspected on a Quality Control transfer, then put into Stock — choose this if you have a separate inspection area. |
| Export Analytic Accounts | Prefix of export order accounts, e.g. `EXPORT/ABC-USA/S00058`. |
| Re-apply Garment Setup | Press after adding a new company or warehouse. Safe to press again. |

#### 2.2 Master data with the import templates

In each list, open the gear menu, choose **Import records**, then **Import Template** to download the file.
Replace the sample rows with your data, keeping the column headers, and import the files **in this order**:

| # | Where to import | Template | Contains |
|---|---|---|---|
| 1 | Inventory > Configuration > Attributes | Garment colour and size values | Your colours and sizes |
| 2 | Inventory > Products | Yarn, fabrics, accessories and packing | Yarns (count, content, bag size), grey fabrics, accessories, packing |
| 3 | Inventory > Products | Dyed fabrics and garments | Dyed fabrics (with their grey fabric and colours) and garments (colour × size) |
| 4 | Garments > Configuration > Yarn Composition | Yarn composition of grey fabrics | Yarn share % per grey fabric (must total 100%) |
| 5 | Garments > Configuration > Fabric Consumption | Size-wise fabric consumption | KG per piece per garment, dyed fabric and size |
| 6 | Garments > Configuration > Accessory Rules | Accessory and packing rules | Buttons, labels, polybags, cartons… |
| 7 | Garments > Configuration > Lab Dips | Lab dips | Lab dip references per colour |
| 8 | Garments > Configuration > Loss Formulas | Loss formulas | Losses per fabric type (optional) |

Add vendor prices on the products (Purchase tab): the yarn price for yarn suppliers, the **knitting charge on
the grey fabric** for the knitter and the **dyeing charge on the dyed fabric** for the dye mill. These prices go into
the purchase orders and the BOM cost.

#### 2.3 What each product needs

Open the product, tab **Garment**:

| Product | Garment Item Type | Also fill in |
|---|---|---|
| Yarn | Yarn | Yarn count, content, bag or cone size |
| Grey fabric | Grey Fabric | Fabric type; **Yarn Composition** (shares add up to 100%) |
| Dyed fabric | Dyed Fabric | Fabric type, **Grey Fabric**; attribute Colour with every colour you dye |
| Accessory / packing | Accessory / Packing Material | — |
| Garment | Garment | Attributes Colour and Size; **Size-wise Fabric Consumption**; **Accessory & Packing Rules** |

Choosing the item type makes the product storable; garments also get the routes *Replenish on Order (MTO)* and
*Manufacture*, so every sales order line gets its own production order.

**Accessory rules, how the calculation methods work**

| Calculation | Example | Result for 1,000 pcs |
|---|---|---|
| Per Piece | Button, factor 3 | 3,000 |
| Per Piece + Pieces per Pack 20 + Round Up | Carton | ⌈1,000 ÷ 20⌉ = 50 |
| Per Dozen | Tissue paper, factor 2 | 166.67 |
| Percentage | Spare labels, factor 2 | 20 |
| Fixed Quantity | Sample tag, factor 5 | 5 |
| Per Colour / Per Size | Colour card, factor 1 | 1 per colour / size in the order |
| Per Order | Shipping mark set | 1 |
| Consumption Based | Thread 120 m per piece, pack 5,000 m | ⌈120,000 ÷ 5,000⌉ = 24 cones |

*Only Colours* / *Only Sizes* limit a rule, e.g. the size label "M" only for size M.

#### 2.4 Time & Action template (Garments > Configuration > T&A Template)

13 activities are provided: Yarn Procurement, Knitting, Grey Fabric Inspection, Dyeing, Dyed Fabric Inspection,
Cutting, Sewing, Embroidery, Printing, Finishing, Packing, Final Inspection, Dispatch. For each one set:

- **Quantity Source**: where the required quantity comes from (order pieces, dozens, yarn kg, grey kg, dyed kg, or manual)
- **Start after (working days)**: offset from the order start
- **Plan per Day**: daily capacity; the end date is then *start + ⌈required ÷ plan per day⌉ working days*
- **Duration (working days)**: used when there is no daily plan
- Department and responsible person

Working days and public holidays come from the company's working schedule (Settings > Employees / Working Schedules).

#### 2.5 Work centres

Cutting, Sewing, Quality Check and Packing are created with hourly cost 0. Enter your hourly costs
(Manufacturing > Configuration > Work Centers) so labour appears in the BOM cost.

Also enter the **operation times** on each style's bill of materials (Manufacturing > Products > Bills of Materials >
tab *Operations*): minutes per 100 pieces for cutting, sewing, quality check and packing. Until you do, work orders
have no expected duration, so planning by capacity and the labour cost stay empty. The operations themselves already
work without it.

---

### 3. Order to delivery

**Sales order → Garment Plan → Yarn & Fabric → Dyeing → Cutting → Final BOM → Production → Delivery**, with
Time & Action running alongside from the day the order is confirmed.

#### Step 1 — Sales order

*Your requirement document: §3 p.2–3, §4 p.3–4, §42 p.29–33.*

1. Sales > Orders > New. Add one line per garment variant (colour and size). Ordering in **Dozens** is possible;
   the plan converts to pieces. The **Dozens** column shows the quantity in dozens.
2. For an export order, tab **Export**: tick *Export Order* and fill in country, reference, cost centre,
   shipment and LC/contract references.
3. **Confirm**.

On confirmation the system creates, automatically:

- the **Garment Plan** (smart button *Garment Plan* on the order)
- one **draft production order per colour and size**, linked to its order line; they stay draft until the final BOM is released
- the **order project** from the T&A template, with dated activities
- the **analytic account** of the order (export orders: `EXPORT/<CUSTOMER>/<ORDER>`)
- the links from the delivery order to the plan and project

If something is missing on the garment (consumption, rules, grey fabric, yarn composition), the plan gets a
**to-do activity** listing it. A second garment plan for the same order is not possible; a Planning Manager uses
**Re-plan** instead (step 9).

#### Step 2 — Garment Plan (Garments > Planning > Garment Plans)

*Your requirement document: §5 p.4–5, §35 p.23, §39 p.27–28.*

The plan shows the **stage strip** (Yarn, Grey Fabric, T&A, Dyeing, Cutting, Final BOM, Production,
Finished Goods, Delivery; each Not Started / In Progress / Completed), the current stage and delay, and tabs
per stage. Smart buttons open the sales order, production orders, purchases, transfers, T&A tasks and the order project.

Press **Generate Stage Plans**. From the size-wise consumption and the loss formula the system creates:

| Plan | Sample order result |
|---|---|
| Dyeing plan | Black 195 kg and White 195 kg dyed fabric; grey needed 195 ÷ 0.92 = 212.0 kg each |
| Yarn & fabric plan (one per grey fabric) | Grey 423.9 kg; yarn 437.0 kg (knitting loss 3%); Cotton 95% = 415.2 kg = 17 bags, Spandex 5% = 21.9 kg = 5 cones |
| Cutting plan | 6 lines colour × size with kg per piece |
| Final BOM | One per garment style |

Garments with a second fabric (e.g. rib collar) get *Fabric 1* and *Fabric 2* lines per colour.

#### Step 3 — Yarn & grey fabric (stage 1)

*Your requirement document: §6–§10 p.5–8, §37 p.25–26.*

Open the yarn & fabric plan.

1. Check dates (planning, yarn procurement, procurement deadline, fabric production, required completion) and the yarn lines.
   Required KG = KG/DZN × Qty DZN ÷ Yield %. Bags are always rounded up.
2. **Check Stock**: free stock is shown per yarn and the procurement quantity reduced.
3. **Submit** (Planner) → **Approve** (Planning Manager). With the setting on, approval creates one RFQ per vendor
   with the plan, sales order and fabric plan references (confirmed directly if chosen in Settings).
   Otherwise press **Create RFQs**.
4. Knitting:
   - **In-house**: leave *Subcontract Knitting* off, press **Start Knitting**. A knitting production order for the grey fabric is created and confirmed.
   - **Subcontracted**: tick *Subcontract Knitting*, choose the **Knitter**, press **Start Knitting**. A purchase order to the knitter is created.
   - Either way the **Fabric BOM** (yarn per 100 kg of fabric) is created for you and shown in the *Knitting* section; the *Generate Fabric BOM* and *Start Knitting* buttons then disappear.
     When it is confirmed, Odoo creates the subcontracting order and the transfer that **sends the yarn to the knitter**.
5. Tracking fills itself from the transfers: yarn sent, fabric expected, received, balance, dispatch date,
   expected return, actual receipt. Enter **Rejected** and **Wastage** when known.
   The status moves to *Yarn Received* and *Fabric Ready* when the goods arrive; press **Complete** at the end.

After approval, quantities are locked for Planners; a Planning Manager can still change them.

#### Step 4 — Time & Action (stage 2)

*Your requirement document: §12–§15 p.9–11.*

Garments > Planning > Time & Action (or the T&A tab on the plan). Every activity shows required quantity,
plan per day, *Will Start*, *Will End*, actual start and end, actual quantity, delay days and status.

- Enter **Actual Start** when work begins and **Actual End** when it finishes (the task is then marked done).
- **Gantt** view: drag an activity to move it; its Will Start and Will End follow.
- With **backward scheduling**, the last activity ends on the delivery date; if that would mean starting in
  the past, the plan starts today and a message warns that the delivery date is at risk.
- **Reschedule T&A** on the plan recalculates after quantities change.
- Once a day, late activities get a **T&A Delay** activity for the responsible person.

#### Step 5 — Dyeing (stage 3)

*Your requirement document: §16–§20 p.12–14.*

Open the dyeing plan.

1. Choose the **Dye Mill** and deadline.
2. For every colour line choose the **Approved Lab Dip** (only approved lab dips of that colour are accepted;
   register lab dips under Configuration > Lab Dips and press *Approve*).
3. **Approve** (Planning Manager) → **Create Dye-Mill Order**. The system creates the dyeing BOMs
   (grey fabric per kg of dyed fabric including the dyeing loss) and one purchase order to the dye mill.
4. Confirm the purchase order: the grey fabric is sent to the dye mill by a transfer.
5. Receive the dyed fabric on the purchase order receipt. Enter **Rejected** kg on the colour line.
   Sent, received, shortage, wastage, send and receipt dates and delay are calculated. Status moves through
   *Fabric Sent*, *Processing*, *Received*; press **Complete**.

#### Step 6 — Cutting (stage 4)

*Your requirement document: §22–§26 p.15–18.*

Open the cutting plan: one line per colour and size with the required pieces and kg per piece.

1. **Approve** (Planning Manager).
2. Record **Actual Cut** and **Rejected** per line (Users may do this). Good, excess and short pieces and
   fabric consumed are calculated. Example: Black M required 200, cut 204, rejected 4 → good 200, excess 0.
3. Enter **Opening Fabric** and **Cutting Wastage**. The reconciliation shows
   opening + received = available; available − consumed − wastage − rejection = remaining.
4. **Complete Cutting**. After the final BOM is released (step 7): **Post to Production Orders**. Good pieces'
   fabric is entered as consumption on each production order; rejected pieces' fabric is scrapped against it.
5. **Reconcile** (Planning Manager).

#### Step 7 — Final BOM and production release (stage 5)

*Your requirement document: §27–§32 p.18–21.*

Open the final BOM.

1. **Generate BOM**: dyed fabric lines per colour and size, accessory lines per rule (limited to colours or sizes
   where set) and the operations Cutting, Sewing, Quality Check, Packing. Quantities are per 100 pieces.
   **Order-level Components** shows cartons and other quantities calculated for the whole order (50 cartons).
2. Enter **Other Cost per Dozen** if needed, press **Compute Cost**: the **Cost Structure** tab shows the
   multi-level cost (garment → dyed fabric → grey fabric → yarn, accessories, subcontracting, labour) and
   material, subcontracting, manufacturing, other and final cost per piece and per dozen. **BoM Overview** opens Odoo's standard view.
3. **Submit** → **Approve** → **Release Production** (Planning Manager). All draft production orders of the
   garment take the BOM, receive their share of the order-level components in whole units and are confirmed.

#### Step 8 — Production and quality

*Your requirement document: §33 p.21–22.*

Your floor staff work operation by operation: **Manufacturing > Operations > Work Centers Overview** shows one card
per work centre with the jobs waiting; **Work Orders** (or the Shop Floor tablet view) is where an operator presses
Start and Done. Anyone with the *Garments Planning: User* role can do this; the planner and manager roles are not
needed. The office can also finish a whole order in one step with *Produce All*.

Standard Manufacturing: work orders Cutting → Sewing → Quality Check → Packing, the final garment quality
check, then **Produce**. Finished goods go into stock per colour and size and are reserved for the sales order's delivery.

Quality checks are also created on receipts of yarn, grey fabric and dyed fabric; failed goods go to the Rejected location.
With 3-step receipts the checks are on the Quality Control transfer instead, and goods can be used after the Storage transfer.

#### Step 9 — Delivery

*Your requirement document: §34 p.22.*

The delivery order of the sales order reserves the finished garments line by line. Validating more than has been
produced for a colour and size is **blocked** with a message showing delivered and produced quantities.
A **Delivery Override** user can validate anyway.

#### Re-plan and cancel

*Your requirement document: §4 p.4 ("unless specifically authorized"), §37 p.25–26.*

- **Re-plan** (Planning Manager, on the plan): the plan becomes *Superseded*, a new revision is created on the
  same order and project, and the stage plans, purchase orders, transfers and production orders move to it.
- Cancelling the sales order cancels its plan. Setting the order back to quotation and confirming again creates a new plan.

---

### 4. Reports (Garments > Reporting)

**Getting a PDF.** Every garment document (Garment Plan, Yarn & Fabric plan, Dyeing plan, Cutting plan, Final BOM) has
a **PDF** button at the top; the Garment Plan has *Plan PDF* and *T&A PDF*. From a report menu, switch to the list
view, tick the rows you want and use **Print**. Sales orders, purchase orders, delivery notes and invoices print as
standard Odoo PDFs, and any list exports to Excel.

*Your requirement document: §36 p.23–25, §11 p.8–9, §15 p.11, §21 p.15, §31 p.20–21.*

Every report opens as a list or pivot (filter, group, export to Excel) and can be printed as PDF
(select records → **Print**).

| Report | Menu | PDF |
|---|---|---|
| 1. Garment Production Planning | Production Planning | Garment Production Planning |
| 2. Yarn Requirement | Yarn Requirement | Yarn Requirement |
| Yarn Procurement | Yarn Procurement | Print on a yarn & fabric plan: Yarn Procurement |
| 3. Fabric Planning | Fabric Planning | Fabric Planning |
| 4. Time & Action | Time & Action | Print on a garment plan: Time & Action |
| 5. Dyeing | Dyeing | Print on a dyeing plan: Dyeing Planning |
| Dye-mill vendors | Dye-Mill Vendors | Dye-Mill Vendor Analysis |
| 6. Cutting | Cutting | Print on a cutting plan: Cutting (with reconciliation) |
| 7. BOM Cost | BOM Cost (Garment Costing) | Print on a final BOM: BOM Cost |
| 8. Order Status | Order Status | Order Status; Garment Plan Status (one plan in detail) |

**Order profitability**: smart button **Profitability** on the garment plan (Garment Costing) opens the order
project dashboard: revenue from the invoices and the costs of yarn, knitting and dyeing purchases, production
orders and other bills of the order.

---

### 5. Common messages

| Message | What to do |
|---|---|
| "Set the colour and size attributes in Settings > Garments first." | Settings > Garments > Colour and Size. |
| "No fabric consumption is configured for the garments of …" | Add size-wise fabric consumption on the garment (tab Garment). |
| "Dyed fabric … has no variant for colour …" | Add that colour to the dyed fabric's Colour attribute. |
| "Grey fabric … has no yarn composition." | Add yarn lines (shares = 100%) on the grey fabric. |
| "Approved lab dips are required for: …" | Choose an approved lab dip on every colour line. |
| "… is approved; planning quantities can only be changed by a Garment Planning Manager." | Ask a manager, or reset the plan to draft. |
| "… wait for their final BOM." | Approve and release the final BOM instead of confirming the production order by hand. |
| "… has no released production order. Release the final BOM first." | Release the final BOM, then post cutting. |
| "Garments can only be delivered against produced quantities." | Finish production, reduce the delivered quantity, or ask a Delivery Override user. |
| "An active garment plan already exists for this sales order." | Use Re-plan on the existing plan. |

---

# Document 8 — How to use, step by step

*Source: `addons/dotbd_garment_planning/HOW_TO_USE.md`*

## How to Use — Garments Planning & Production

**Business → process → module → code**, explained with scenarios and examples.
Odoo 19 Enterprise · module `dotbd_garment_planning` 19.0.1.4.0 · feature list: [FEATURES.md](FEATURES.md)

Written for a developer who does not know the garment business yet. Every stage answers the same questions:

| Question | Where you find it |
|---|---|
| What happens in a real factory, and why? | **Business** |
| What was going wrong before, and what the client gains | **Why the client wants it / Benefit** |
| A concrete order with real numbers | **Scenario** |
| Which buttons you press | **Do it** |
| Which Odoo documents are created and how they link | **What happens in Odoo** |
| What can go wrong in real life | **Exceptions** |
| Which model, method and test to read | **Developer notes** |

> Where this guide describes how garment factories usually work, that is common industry practice. The client
> confirms their own rules in the workshop (open questions in `03_GAP_AUDIT_AND_QUESTIONS.md`); formulas and
> percentages are therefore configuration, not code.

**Client references:** every part and step names the part of the client's requirement document it covers, as
> **Client spec §N p.P** — section N, page P of the client's file `Garments Manufactring Planning Module.docx`
(33 pages; map of all 42 sections in
`01_CLIENT_REQUIREMENT_FLOW.md` §0), followed by **Implemented as** — how the module does it. Screenshots of every step,
taken on a fresh database, are in `screenshots/` (one folder per part and step).

**Suggested path:** read Part 0 (20 min) → install and load demo data (Part 1) → read Part 2 stage by stage →
**do the hands-on exercise in Part 3 yourself (about 1 hour, every value given)** → read Part 4 before changing code.

---

## Part 0 — The business in 20 minutes

> **Client spec** §1 p.1 (purpose: Sales Order → Planning → Yarn → Fabric → T&A → Dyeing → Cutting → Final BOM →
> Manufacturing → FG → Delivery) · §2 p.1–2 (overall flow) · §40 p.28 (architecture) · §41 p.28–29 (planning layer over
> standard documents). The factory background in 0.1–0.4 is industry practice, not from the client document.

### 0.1 Who the client is

The end client is a **knit garment manufacturer and exporter**: it makes T-shirts, polo shirts, hoodies and similar
knitted clothes for **foreign buyers** (brands and retailers such as "ABC USA"). A typical factory:

- buys **yarn** (cotton, spandex, polyester) by the kilogram, delivered in bags or cones
- turns yarn into **grey fabric** (undyed knitted fabric) on knitting machines, its own or at a **knitter**
- sends grey fabric to a **dye mill** to colour it (black, navy…) → **dyed fabric**
- **cuts** dyed fabric into panels per size, **sews**, finishes, inspects and **packs** into cartons
- **ships** to the buyer, usually paid through a **letter of credit (LC)** against shipping documents

Our partner's software company resells our module to this manufacturer.

### 0.2 The journey of one order

```mermaid
flowchart LR
    B[Buyer's purchase order<br/>in the BUYER's system<br/>1,000 polos Black/White S-M-L] -->|factory records it as| SO[SALES ORDER<br/>in our Odoo - Sales app]
    SO --> Y[Buy yarn<br/>PURCHASE ORDER to yarn supplier<br/>437 kg]
    Y --> K[Knit grey fabric<br/>424 kg]
    K --> D[Dye per colour<br/>390 kg]
    D --> C[Cut per size]
    C --> S[Sew · finish · QC · pack]
    S --> FG[Finished garments<br/>per colour/size]
    FG --> SH[Ship to buyer]
    SO -.-> TA[Time & Action calendar<br/>watches every step]
```

**Sales order or purchase order?** The same order has two names depending on who looks at it:

| Who | Their document | In our Odoo (the factory's system) |
|---|---|---|
| Buyer (ABC USA, a clothing brand) | Their *purchase order*: "we buy 1,000 polos" | Not in our Odoo; it is in the buyer's system |
| Factory (our client) | Records the buyer's order as a sale | **Sales Order** (Sales app) — the garment flow starts here |
| Factory buying materials and services | Orders yarn, knitting, dyeing from vendors | **Purchase Orders** (Purchase app), created by the module's stages |

So in this module: **Sales Order = what the buyer ordered from the factory**; **Purchase Order = what the factory
orders from its own suppliers** (yarn supplier, knitter, dye mill, trims supplier).

**Why does the sale come before the purchase?** A trading shop buys stock first and sells later
(*purchase → inventory → sale*). A garment factory works **make-to-order**: every buyer wants their own style,
colours, sizes and ship date, so nothing can be bought before the buyer orders. The order of work is:

| # | What happens | Odoo app | Document |
|---|---|---|---|
| 1 | Buyer orders 1,000 T-shirts | **Sales** | Sales Order — confirmed, not delivered yet |
| 2 | Material calculated (yarn, fabric, trims) | Garments | Garment Plan |
| 3 | Stock checked, only the missing material bought | **Inventory → Purchase** | Purchase Order (yarn) |
| 4 | Yarn arrives | **Inventory** | Receipt |
| 5 | Knitting and dyeing (subcontractor or in-house) | **Purchase, Inventory, Manufacturing** | Subcontract PO, transfers out and back |
| 6 | Cut, sew, pack | **Manufacturing** | Manufacturing Orders per colour/size |
| 7 | Finished garments into stock | **Inventory** | Finished goods |
| 8 | Ship to the buyer | **Inventory** | Delivery of **the same sales order from step 1** |
| 9 | Bill the buyer | **Accounting** | Invoice |

The sales order exists from day 1; its delivery waits until the garments are made (route *Replenish on Order (MTO)*).
If material is already in stock, step 3 buys less or nothing (**Check Stock**: need 407 kg, stock 180 kg → buy 227 kg).

Material shrinks along the way. Knitting wastes some yarn; dyeing loses weight through washing and shrinkage.
So the factory must **calculate backwards**: from the garments the buyer wants, back to how much yarn to buy.

### 0.3 Words you will meet

| Term | Meaning | Where in the module |
|---|---|---|
| **Style** | A garment design, e.g. Polo Shirt PS-101 | Garment product template |
| **Variant** | One colour × size of a style (Polo Black M) | Product variant |
| **Dozen (DZN)** | 12 pieces. The trade prices and plans in dozens ("$78 per dozen", "4.68 kg per dozen") | Dozens columns, KG/DZN |
| **Yarn count** | Thickness of yarn, e.g. 30/1 (finer) or 20/1 (coarser) | Yarn product: Yarn Count |
| **Grey fabric** | Knitted fabric before dyeing (raw colour) | Item type *Grey Fabric* |
| **GSM** | Grams per square metre: fabric weight ("Pique 220 GSM") | Product name |
| **Pique, jersey, fleece, rib** | Knit structures: polo fabric, T-shirt fabric, hoodie fabric, stretchy collar/cuff fabric | Fabric Type |
| **Process loss** | Weight lost in a process: knitting 2–5 %, dyeing 6–10 % | Loss Formula |
| **Yield** | Usable share of input (yield 97 % = 3 % loss) | Yarn line Yield % |
| **Consumption** | Fabric needed for one garment, e.g. 0.38 kg for size M | Size-wise Fabric Consumption |
| **Lab dip** | Small fabric swatch the dye mill dyes to match the buyer's colour; the **buyer approves** it before bulk dyeing | Lab Dips |
| **Subcontracting** | Sending material to an outside factory that processes it and sends it back (knitter, dye mill) | Standard Odoo subcontracting |
| **T&A (Time & Action)** | The order calendar: every activity with planned and actual dates, from yarn to shipment | Order project tasks |
| **Ex-factory / ship date** | The day goods must leave. Missing it costs money | Sales order delivery date |
| **Marker, cutting** | Layout of panels on fabric; factories cut 1–3 % extra to cover rejects | Cutting plan |
| **Accessories / trims** | Buttons, labels, thread, zippers, drawcords | Accessory rules |
| **CM** | Cut & Make: the factory's labour cost per garment | Work-centre costs |
| **AQL / final inspection** | Buyer's statistical quality inspection before shipment | Final garment quality check |
| **Assorted / solid carton** | Carton with mixed sizes or one size; e.g. 20 pieces per carton | Carton rule (pack size) |
| **LC** | Letter of credit: the bank pays when correct shipping documents are presented | Sales order LC/Contract Ref |

### 0.4 Where the money is lost (why the client wants this module)

| Problem in a garment factory | Cost | What the module does |
|---|---|---|
| Fabric is **60–70 % of garment cost**; yarn is bought on rough estimates | Over-buying leaves dead yarn stock; under-buying stops production for weeks | Calculates yarn from garments through loss formulas, checks stock first, rounds to whole bags |
| Late shipments | Buyer discounts, air freight at the factory's cost, cancelled orders | T&A calendar with working days, delays and daily alerts |
| Knitter and dye mill hold the factory's material | Nobody knows how many kilos are out, back or lost | Standard subcontracting with sent / received / rejected / wastage per order |
| Wrong colour dyed | Whole lot rejected by the buyer | Dyeing blocked unless an **approved lab dip** is chosen per colour |
| Cutting uses more fabric than planned | Fabric runs out before the last size | Size-wise consumption, reconciliation of fabric in vs out |
| Accessories forgotten or over-ordered | Production stops for 200 labels, or trims pile up | Accessory rules calculate every item per variant and cartons per order |
| No real cost per order | Quoting blind, loss-making orders go unnoticed | Multi-level cost and profit per order through the order project |
| Shipping more than produced, or the wrong sizes | LC documents rejected, customer claims | Delivery reserved per colour/size and limited to produced quantity |
| Spreadsheets per department | Management cannot see where orders are stuck | One Garment Plan with a stage strip and an Order Status board |

The client's own principle (spec §41): **"not an independent system — create and update standard Odoo documents."**
That is why each stage creates purchase orders, subcontracting, manufacturing orders and project tasks rather than
private copies of them.

### 0.5 The system picture

```mermaid
flowchart TB
    SO[sale.order] -->|confirm| GP[garment.plan]
    SO -->|MTO procurement| MO[mrp.production<br/>per colour/size, draft]
    SO -->|creates| PRJ[project.project<br/>order project + analytic account]
    PRJ --> TASK[project.task<br/>T&A activities]
    GP --> FAB[garment.fabric.plan] -->|RFQ| POY[purchase.order yarn]
    FAB -->|subcontract PO| POK[purchase.order knitting] --> SUBK[subcontract MO + resupply transfer]
    GP --> DYE[garment.dyeing.plan] -->|subcontract PO| POD[purchase.order dyeing] --> SUBD[subcontract MO + resupply transfer]
    GP --> CUT[garment.cutting.plan] -->|post consumption + scrap| MO
    GP --> FB[garment.final.bom] -->|release: BOM + confirm| MO
    MO --> DEL[stock.picking delivery]
    POY & POK & POD & MO & DEL -.->|project_id| PRJ
```

Every document the plan creates carries **`garment_plan_id`** (traceability) and the order **`project_id`**
(profitability). That is the "hub" idea in `10_ERP_INTEGRATION_MAP.md`.

---

### 0.6 Why the factory controls material this hard — money, buyers, rules

Everything in Part 2 exists for three reasons. Say them in this order when you explain the module to anyone.

#### Money: the material is the business

| Fact | Consequence |
|---|---|
| Fabric and yarn are **60–70 % of a garment's cost** | A 5 % mistake in consumption can wipe out the profit of the order |
| The factory usually earns only the **CM** (cut & make) part, a thin margin | There is no room to absorb over-buying or lost fabric |
| Yarn is bought **weeks before** production | It is bought against a calculation, not against what is already cut |
| Most of the material spends weeks **outside the factory**, at the knitter and the dye mill, while still belonging to the factory | Kilos out and kilos back must be recorded per order and per supplier |
| Dyeing genuinely **loses weight**; knitting wastes yarn | Losses must be planned percentages, not surprises |
| Goods carry the **buyer's brand and labels** | Over-production cannot simply be sold elsewhere, so excess and rejects are separate, visible numbers |

Traditionally this is controlled with gate passes, challans and registers. The module keeps the same discipline inside
standard Odoo documents, so "how many kilos are at the dye mill today" has one answer.

#### Control: leakage, substitution and plain bad information

- **Leakage**: fabric, trims and finished pieces disappear; extra cutting and "B-grade" sales happen. Cut vs good vs
  rejected per colour and size, with the rejected fabric scrapped against the production order, makes it visible.
- **Supplier substitution or short weight**: sent vs received per mill, with rejection and wastage, is what exposes it
  (the dye-mill vendor report, client spec §21 p.15).
- **But most losses are honest**: wrong consumption, forgotten trims, late shipment. They cost more than theft in most
  factories. Present the module as *one version of the truth per order*, not as an accusation.

#### Buyers, banks and law: why documents must match

Checked against current sources on **16 September 2026** (list at the end of this section). Private buyer standards
change by contract and EU/US rules keep moving, so re-check before quoting a date to a client. This is background for
explaining the module, not legal advice.

| Area | Status on 16 September 2026 | What it asks from the factory |
|---|---|---|
| Buyer codes of conduct — amfori BSCI, SEDEX SMETA, WRAP, SA8000 | Private buyer requirements, not law; they change with the buyer's contract | Labour, safety and records; undeclared subcontracting is a serious audit failure, so knitters and dye mills must be declared and traceable |
| Letter of credit (UCP 600) | Long-standing banking practice | Shipped quantities, packing and dates must match the documents exactly — the reason delivery above produced quantity is blocked (§34 p.22) |
| **US UFLPA** (forced labour, cotton) | In force since 2022 and the most active rule for garment exporters. The Entity List grew to **187 entities on 3 August 2026** (43 added, the largest expansion so far); apparel and cotton are high-priority sectors; thousands of shipments detained since 2022 | Goods with Xinjiang links are presumed banned; to clear customs you must document cotton back through yarn and gin — the yarn purchase per order is that evidence |
| **EU CSDDD** (Directive 2024/1760, amended by "Omnibus I" Directive (EU) 2026/470, in force 18 March 2026) | **Delayed and narrowed**: member states transpose by **26 July 2028**, companies apply from **26 July 2029**; scope now companies above **5,000 employees and €1.5 bn turnover** | Few factories are in scope directly, but large buyers must do supply-chain due diligence and push documentation down to suppliers |
| **German LkSG** | **Not repealed.** A 2026 amendment removes the annual reporting obligation and eases fines; core due-diligence duties stay and will later be replaced by Germany's CSDDD implementation | German buyers keep asking for supplier documentation and remediation evidence |
| **EU ESPR / Digital Product Passport** (Regulation 2024/1781) | The law is in force, but the **textile delegated act is not published yet** — expected around **2027**, then roughly 18 months transition, so passports for clothing are expected from about **2028** | Product-level data on composition, origin and processing; a system that already knows yarn → fabric → dyeing → garment per order is what will feed it |
| **EU Deforestation Regulation (EUDR)** | Applies from **30 December 2026** (micro and small operators 30 June 2027). Commodities: cattle, cocoa, coffee, palm oil, rubber, soya, wood — **cotton and textiles are not in scope** | Nothing for a cotton knitwear factory today. Do not let anyone sell you "EUDR compliance" for cotton |
| **EU textile labelling** (Regulation 1007/2011) | In force; the Commission has announced a **revision** (single harmonised label, digital labelling), proposal expected around 2026 | The fibre composition you print (95 % cotton, 5 % elastane) must be true; it comes from the yarn composition in the master data |
| Rules of origin, GSP / EBA preferences | Customs law of the importing country | Duty-free access depends on where yarn and fabric were made and processed, and must be provable from purchase records |
| Chemicals — EU REACH, plus buyer standards ZDHC MRSL and OEKO-TEX | REACH is law; ZDHC and OEKO-TEX are buyer or certification requirements | Which mill dyed which lot, against which approved lab dip (§19 p.13–14) |
| Quality sampling — AQL (ISO 2859-1), 4-point fabric inspection | Buyer practice written into the order | The inspection activities in the T&A plan and the quality checks on receipts and the final garment |
| Organic / recycled claims — GOTS, Better Cotton, GRS | Certification schemes, not law | Chain-of-custody documents per lot: again yarn-to-garment traceability |

**How to use this when you present.** Two of these bite today for a knitwear exporter: **UFLPA** (US customs can hold a
shipment) and the **letter of credit** (the bank can refuse to pay). The EU rules are mostly *coming*, and the buyer —
not the factory — is the one in scope; the factory feels them as paperwork the buyer demands. Saying that honestly is
stronger than claiming the factory is legally obliged today.

**Sources, checked 16 September 2026:** Covington & Burling on the CSDDD/CSRD Omnibus in the Official Journal
(February 2026) and on the UFLPA Entity List expansion (August 2026) · European Commission pages on corporate
sustainability due diligence, the Digital Product Passport and the Deforestation Regulation · Fieldfisher and KPMG Law
updates on the LkSG amendment (January 2026) · Customs & International Trade Law Blog on the 43 additions to the UFLPA
Entity List · Mayer Brown on EUDR application from 30 December 2026 · EU Textiles Ecosystem Platform on the revision of
Regulation 1007/2011.

#### The one-paragraph version

> Fabric is two-thirds of the cost and most of it sits at the knitter and the dye mill, so every kilo is tracked out
> and back. European and US buyers now require proof of where the yarn came from, who dyed it and who inspected it,
> and the letter of credit pays only if the shipped quantities match the documents. Excess, rejection and wastage are
> separate numbers per order and per supplier, so nothing is hidden inside one total.

---

## Part 1 — Install and load demo data

> **Client spec** §38 p.26–27 (master data: products, attributes, production configuration, vendors) · §41 p.28–29
> (integrate with standard Sales, Purchase, Inventory, MRP, Project, Subcontracting). **Implemented as:** one module
> installing and configuring the apps; the demo data wizard is an addition for training (FEATURES §16).
> Screenshots: `screenshots/Part1_Install_and_Demo_Data/`.

### 1.1 Install

1. A **test database** on Odoo 19 Enterprise (Odoo.sh staging or your own server). Install the country localisation first if needed.
2. **Apps** → *Garments Planning & Production* → **Install**.

**What happens:** the module's `depends` installs Sales, Purchase, Inventory, Manufacturing, Subcontracting,
Project, Quality and Accounting. The `post_init_hook` switches on variants, units of measure, lots, routes, work
orders and analytic accounting; activates the make-to-order route, subcontractor resupply, the *Dozens* unit; creates
the Rejected location, 4 quality points, Colour/Size/Style attributes, work centres, the T&A template and the roles.

**Developer notes:** `hooks.py` → `res.company._garment_apply_setup()` (`models/res_company.py`), idempotent and
re-run on every upgrade from `data/garment_config_data.xml`. Proven by `tests/test_install.py`.

### 1.2 Load demo data

**Garments → Configuration → Load Demo Data** (Planning Manager).

| Option | Why it exists (what you learn from it) |
|---|---|
| Number of orders 9, *Spread over all stages* | See one order at every point of the journey on the Order Status board |
| Polo / T-shirt / Hoodie | Three fabric structures; the hoodie shows a **second fabric** (rib collar) |
| Colours per order, pieces per size | Order size; middle sizes get double quantity like real size ratios |
| Knitting subcontract / in-house / both | The two ways a factory gets grey fabric |
| Export orders | Export fields and `EXPORT/<CUSTOMER>/<ORDER>` analytic accounts |
| Rejections and wastage | Real life: kilos lost at knitting, dyeing and cutting |
| Late orders | Every third order runs late so you see delays and alerts |
| Demo loss % and work-centre costs | Knitting 3 %, dyeing 8 %, labour rates so costs are not zero |
| Demo users per role | `garment.user`, `garment.planner`, `garment.manager`, `garment.costing`, `garment.override` / password `demo` |

Tick *This is a test or training database* → **Load Demo Data** (about one minute).

**Result on Garments → Planning → Order Status:**

| Plan | Style, customer | Loaded up to | Board column |
|---|---|---|---|
| GP/2026/0001 | Polo, ABC USA | Sales order confirmed | Yarn |
| GP/2026/0002 | T-shirt, Nordic Apparel | Stage plans generated | Yarn |
| GP/2026/0003 | Hoodie, Berlin Fashion | Yarn bought and received | Grey Fabric |
| GP/2026/0004 | Polo, Tokyo Street | Grey fabric knitted | Dyeing |
| GP/2026/0005 | T-shirt, City Uniforms (local) | Fabric dyed | Final BOM |
| GP/2026/0006 | Hoodie, ABC USA | Final BOM released | Cutting |
| GP/2026/0007 | Polo, Nordic Apparel | Cutting posted | Production |
| GP/2026/0008 | T-shirt, Berlin Fashion | Produced, part delivered | Delivery |
| GP/2026/0009 | Hoodie, Tokyo Street | Delivered | Delivered |

> Document numbers depend on your database; quantities and formulas are the same. The examples below use
> **GP/2026/0007 — 1,000 polo shirts in Navy and Red for Nordic Apparel AB**.

**Developer notes:** `models/garment_demo.py` — `garment.demo.wizard.action_load()` →
`garment.demo.data._demo_load()`; each stage is a `_demo_step_*` method that presses the same buttons a user
presses. Reading those methods is the quickest way to see the whole flow in code. Test: `tests/test_demo_wizard.py`.

---

## Part 2 — Stage by stage

Screenshots of the demo order used below (GP/2026/0007): `screenshots/Part2_Stages_Demo_GP-2026-0007/`.

### Stage 1 · Buyer order → Sales order

> **Client spec** §3–§3.1 p.2–3 (order lines by variant, dozens, delivery date) · §4 p.3–4 (confirm → check configuration,
> BOM, main MO, planning record, no duplicates) · §42 p.29–33 (export fields, analytic account `EXPORT/ABC-USA/SO0058`).
> **Implemented as:** export tab and Dozens on the standard sales order; on Confirm a Garment Plan, one draft MO per
> colour/size, the order project and analytic account; unique active plan per order (SO-01…07).

#### Business
The buyer sends a purchase order: style, colours, sizes, quantity per colour/size, price per dozen, ship date, often
payment by LC. The factory enters it as its sales order. From this moment the clock runs to the ship date.

#### Why the client wants it / benefit
- Quantities per colour and size are the base of every calculation; they must be exact and in one place.
- Dozens are how the trade speaks; seeing both pieces and dozens avoids conversion mistakes.
- Export orders need their references (country, shipment, LC) for documents and for profit per export order.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | The price per dozen was quoted months earlier and cannot be changed. Quantity per colour and size decides every kilo bought afterwards, so an error here multiplies through the whole order. |
| **Control** | The buyer's own purchase order number is kept on the order (Customer Reference), so his documents and yours can always be matched. One active plan per sales order prevents two people planning the same order twice. |
| **Buyer, bank or law** | Export references (country, shipment, LC) are what the shipping documents and the letter of credit are built on. Traceability of a shipment back to its order is the first link of what buyers must prove under EU and US supply-chain rules (0.6). |
| **A CEO asks** | "Which orders are in hand, for how much money, and when must they ship?" |

#### Scenario
Nordic Apparel AB orders Polo PS-101: Navy S 100 / M 200 / L 100, Red S 150 / M 300 / L 150 = **1,000 pieces = 83.33
dozens**, export to Sweden, LC reference, delivery in 60 days.

#### Do it
Hands-on: **Part 3, Step 1** (every field and value).

#### What happens in Odoo
| Created | Why | Link |
|---|---|---|
| **Garment Plan** GP/… | One control record per order | `sale.order.garment_plan_id` |
| **6 manufacturing orders**, one per colour/size, **draft** | Each variant is produced for this order; draft because the recipe (final BOM) is not known yet | `mrp.production.sale_line_id`, `garment_plan_line_id` |
| **Order project** from the T&A template with 13 dated tasks | The order calendar | `sale.order.project_id`, `project.garment_plan_id` |
| **Analytic account** `EXPORT/NORDIC-APPAREL-AB/S00007` | Every cost and revenue of this order lands here | `project.account_id` |
| Delivery order | Already reserved against the manufacturing orders (make-to-order) | `stock.picking.garment_plan_id`, `project_id` |
| To-do on the plan (only if master data is missing) | Spec §4 "check garment configuration" | `mail.activity` |

#### Exceptions
| Situation | What happens |
|---|---|
| Confirming an order that already has an active plan | Blocked: one active plan per sales order (unique index) |
| Order cancelled | Plan cancelled; confirming again creates a new plan |
| Buyer changes quantities later | Planning Manager presses **Re-plan** (new revision, see Stage 9) |
| Non-garment product on the order | Ignored by the module |

#### Developer notes
- `models/sale_order.py`: `action_confirm()` → `_garment_ensure_skeleton_boms()` → `super()` → `_garment_create_plan()`
  → `_garment_create_project()` and `_prepare_analytic_account_data()`.
- MOs stay draft because `stock.rule._should_auto_confirm_procurement_mo` returns False for garments
  (`models/standard_documents.py`). Odoo only creates an MO when a BOM exists, hence the empty **skeleton BOM** (AD-4c).
- Tests: `tests/test_so_confirm.py`.

---

### Stage 2 · Garment Plan — the control tower

> **Client spec** §5 p.4–5 (planning record linked to SO, line, product, variant, MO, customer, delivery date; five
> stages/tabs) · §35 p.23 (end-to-end status dashboard) · §39 p.27–28 (traceability).
> **Implemented as:** `garment.plan` with a 9-stage status strip, current stage, tabs per stage, smart buttons, Order
> Status kanban; every generated document carries the plan and the order project (PLN-01…03, PLN-06).

#### Business
Merchandisers and planners follow dozens of orders at once. Management asks every morning: "where is order X
stuck, and which orders will ship late?"

#### Why the client wants it / benefit
One screen per order instead of spreadsheets per department; one board for all orders (spec §35).

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | Delay costs more than almost any other mistake: air freight, discounts, cancelled orders. Seeing the stuck stage early is what prevents it. |
| **Control** | One record per order holds every document created for it, so no purchase, transfer or production order can quietly belong to nobody. Re-planning creates a revision instead of silently changing history. |
| **Buyer, bank or law** | Buyers and auditors ask for traceability from order to shipment, including which subcontractor did what (client spec §39 p.27–28). Undeclared subcontracting is a serious audit failure. |
| **A CEO asks** | "Where is each order today, and which of them will be late?" |

#### Scenario
Open GP/2026/0007: stage strip *Yarn ✓ · Grey Fabric ✓ · T&A in progress · Dyeing ✓ · Final BOM ✓ · Cutting ✓ ·
Production in progress*; current stage **Production**; tabs per stage; smart buttons to sales order, production,
purchases, transfers, T&A, project and **Profitability**.

#### Do it
Hands-on: **Part 3, Step 2**.

#### What happens in Odoo
From size-wise consumption and loss formulas the plan creates: a **dyeing plan** (kg per colour), a **yarn & fabric
plan** per grey fabric (kg of yarn), a **cutting plan** (colour × size lines) and a draft **final BOM**.
The statuses are **computed** from those plans and from the standard documents (receipts, MOs, deliveries).
Current stage = the first stage not completed (stages the order does not use are skipped).

#### Developer notes
`models/garment_plan.py`: `_compute_stage_status()`, `_garment_current_stage()`, `action_generate_stage_plans()`,
`_garment_fabric_requirements()`. Hub helpers `_garment_link_document()` / `_garment_link_records()`.
Kanban view `garment_plan_view_kanban` (grouped by `current_stage`).

---

### Stage 3 · Yarn requirement and purchase

> **Client spec** §6 p.5 (grey fabric plan fields) · §7 p.5–6 (yarn lines, Required KG, bags, configurable yield) ·
> §8 p.6–7 (check stock → RFQ/PO with plan, SO and fabric plan references, configurable) · §11 p.8–9 (reports) · §37 p.25–26
> (Draft → Submitted → Approved → PO Created → Yarn Received → Completed).
> **Implemented as:** `garment.fabric.plan` + yarn lines, Check Stock (`free_qty`), RFQs per vendor on approval
> (setting), standard receipts with quality checks; KG/DZN derived from size-wise consumption and loss formulas
> instead of the typed 2.50 of the example (03 G-01) (YRN-01…05, YRN-09).

#### Business
Yarn is bought weeks before knitting. The planner works backwards: garments → dyed fabric → grey fabric → yarn,
adding process losses, splitting by yarn composition, rounding to whole bags, and buying only what is not already in stock.

#### Why the client wants it / benefit
- Correct kilos: no dead stock, no shortage (fabric is the biggest cost).
- Purchase orders carry the plan and order references, so receipts and invoices are traceable.
- Approval before money is spent (spec §37).

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | Fabric and yarn are 60–70 % of the garment cost and are bought weeks before production, against a calculation. Buying only the shortfall, in whole bags, is where the money is saved. |
| **Control** | Approval happens before money is spent, and the purchase order carries the plan and order references, so a receipt can always be traced to the order that needed it. |
| **Buyer, bank or law** | Cotton origin must be documentable for US enforcement and for organic or Better Cotton claims; the yarn purchase per order is that evidence. Banks financing yarn want reliable stock records. |
| **A CEO asks** | "Are we over-buying yarn, and how much money is committed to this order?" |

#### Scenario (GP/2026/0007)
| Step | Formula | Result |
|---|---|---|
| Dyed fabric | Σ pieces × kg/piece (S 0.35, M 0.38, L 0.42) | Navy 153.0 + Red 229.5 = **382.5 kg** |
| Grey fabric | ÷ (1 − 8 % dyeing loss) | **415.76 kg** |
| Yarn | ÷ (1 − 3 % knitting loss) | **428.62 kg** |

| Yarn | Share | KG/DZN | DZN | Required | Bag | **Bags** | Free stock | **Buy** |
|---|---|---|---|---|---|---|---|---|
| Cotton 30/1 Combed | 95 % | 4.8863 | 83.33 | 407.19 kg | 25 kg | **17** | 180.29 | **226.90** |
| Spandex 40D | 5 % | 0.2572 | 83.33 | 21.43 kg | 5 kg | **5** | 19.56 | **1.87** |

Required KG = KG/DZN × DZN ÷ Yield %. 407.19 ÷ 25 = 16.3 → **17 bags** (always up).

#### Do it
Hands-on: **Part 3, Step 3**.

#### What happens in Odoo
| Created | Link |
|---|---|
| RFQ per vendor (P00008 to Premier Yarn Traders), confirmed automatically if chosen in Settings | `purchase.order.garment_plan_id`, `garment_fabric_plan_id`, `project_id`; line `garment_yarn_line_id` |
| Receipt with **Yarn receipt inspection** | `stock.picking.garment_plan_id`, quality check |
| Plan status → **Yarn Received** when all yarn is in | set by `stock.move._action_done` hook |

#### Exceptions
| Situation | What happens |
|---|---|
| Enough yarn already in stock | Procurement quantity 0, no RFQ line |
| Planner edits quantities after approval | Blocked; only a Planning Manager can change them |
| Yield below 100 % (e.g. 97 %) | Required KG grows by 1 ÷ 0.97 |
| No vendor on the yarn | RFQ creation asks for a vendor |
| Receipt inspection not done | Odoo refuses to validate: "You still need to do the quality checks!" |
| Warehouse uses 3-step reception (Settings → Garments → *Receipt Quality Control*) | Receipt (to Input, no check) → **Quality Control** transfer (the inspection) → **Storage** transfer (to Stock). The PO counts as received at the first step; the yarn is usable only after Storage |

#### Developer notes
`models/garment_fabric_plan.py`: `action_generate_yarn_lines()`, `action_check_stock()` (`free_qty` per warehouse),
`action_create_rfq()`, `_garment_update_progress_state()`; pure formulas in `models/garment_calc.py`
(`required_kg`, `gross_up`, `units_needed`). Loss formula: `garment.loss.formula.gross_up()`.
Tests: `test_yarn_plan_figures`, `test_stock_check_and_rfq` in `tests/test_stages.py`; `tests/test_garment_calc.py`.

---

### Stage 4 · Knitting grey fabric (in-house or subcontract)

> **Client spec** §9 p.7–8 (fabric BOM: yarn components, consumption, yield, waste, cost) · §10 p.8 ("This Fabric MO is
> Subcontracted", send yarn, receive grey fabric, track sent/expected/received/balance/dates/rejection).
> **Implemented as:** fabric BOM per 100 kg (normal or subcontract), in-house knitting MO or a standard
> subcontracting PO to the knitter with resupply; tracking fields on the plan (YRN-06…08).

#### Business
Yarn becomes grey fabric on circular knitting machines. Many factories send yarn to a **knitter**: the yarn leaves
the factory but still belongs to it, the knitter charges per kg, and sends fabric back, never exactly the expected
weight.

#### Why the client wants it / benefit
- Know how many kilos are at the knitter, how many came back, how many were rejected or wasted.
- The knitting charge lands on the order cost; stock at the subcontractor stays valued.
- Fabric BOM documents the recipe: yarn share and knitting loss (spec §9).

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | The yarn stays the factory's property while it sits at the knitter, and the knitter charges per kilo returned. Kilos that never come back are pure loss. |
| **Control** | Sent, expected, received, rejected and wastage are separate figures, so short weight or substituted yarn shows up as a number you can claim against. |
| **Buyer, bank or law** | The knitter is a subcontractor the buyer expects to be declared and traceable; stock at his premises must still be visible in your books. |
| **A CEO asks** | "How many kilos are at the knitters right now, and how much came back short?" |

#### Scenario (GP/2026/0007, subcontracted to Knit Line Mills)
Yarn sent **428.62 kg** → fabric expected **415.76 kg** → received **409.52 kg**, rejected **6.24 kg**, wastage
**2.08 kg**, balance **0** → status *Completed*. Knitting PO P00009 at 0.45 per kg.
(GP/2026/0003, the hoodie, knits its rib fabric **in-house** with a manufacturing order instead.)

#### Do it
Hands-on: **Part 3, Step 4** (including the 420 kg rejection exercise).

#### What happens in Odoo
| Created | Link |
|---|---|
| **Fabric BOM** (subcontract type, per 100 kg: cotton 97.94 kg, spandex 5.15 kg) | `mrp.bom.garment_bom_role = fabric`, `garment_plan_id` |
| Knitting **purchase order** to the knitter | `garment_stage = knitting`, `project_id` |
| On PO confirm (standard subcontracting): **subcontract MO** + **resupply transfer** sending yarn | both linked to plan and project by `purchase.order.button_confirm` override |
| In-house instead: knitting **manufacturing order**, confirmed | `garment.fabric.plan.production_id` |
| Status **Fabric Ready** when received + rejected covers expected | computed from moves |

#### Exceptions
| Situation | What happens |
|---|---|
| Knitter returns less | Balance stays open until rejected / received cover it |
| Rejection entered after receipt | State re-evaluated immediately |
| A second knitting PO by mistake | Blocked: "A knitting purchase order already exists" |

#### Developer notes
`action_generate_fabric_bom()`, `action_create_knitting()`, `_compute_tracking()` (reads `purchase_line.move_ids.move_orig_ids.production_id`
and its `move_raw_ids.move_orig_ids` for yarn sent). BOMs per 100 units and no project on shared BOMs: AD-17, AD-18.
Tests: `test_subcontract_knitting_chain`, `test_inhouse_knitting`.

---

### Stage 5 · Time & Action calendar

> **Client spec** §12 p.9–10 (project per sales order) · §13 p.10 (13 activities; task fields) · §14 p.11 (Will End =
> Will Start + ⌈Required ÷ Plan per Day⌉ working days, calendars and holidays) · §15 p.11 (T&A report, Gantt if required).
> **Implemented as:** order project copied from the T&A template, T&A fields on standard tasks, working-day dates via
> the company calendar, Gantt, delay days; backward scheduling and daily delay alerts are additions (TNA-01…05).

#### Business
Buyers check the T&A calendar weekly: every activity from yarn booking to shipment with planned and actual dates.
One late activity (e.g. dyeing) pushes everything after it. Sewing lines have a daily capacity; the end date depends
on quantity ÷ capacity in **working days** (no Sundays, no public holidays).

#### Why the client wants it / benefit
- See delays early instead of at shipment.
- Automatic dates instead of manual calendar maths.
- Daily alerts to the responsible person; standard project Gantt for planners.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | The ship date is fixed by the buyer. Missing it means air freight at the factory's cost, a discount, or cancellation; one late activity pushes everything after it. |
| **Control** | Each activity has a responsible person and a department, planned dates and actual dates, so delay has an owner instead of an excuse. |
| **Buyer, bank or law** | Buyers ask for the T&A calendar weekly and use it to decide whether to keep the booking. The letter of credit also has a latest shipment date that cannot slip. |
| **A CEO asks** | "Will this order ship on time, and if not, at which step did we lose the days?" |

#### Scenario (GP/2026/0007, a late order)
| Activity | Required | Plan/day | Will Start | Will End | Actual End | Delay | Status |
|---|---|---|---|---|---|---|---|
| Yarn Procurement | 428.62 kg | — | 30 Jul | 07 Aug | 09 Aug | 2 | Completed |
| Dyeing | 382.50 kg | — | 21 Aug | 31 Aug | 02 Sep | 2 | Completed |
| Cutting | 1,000 pcs | — | 03 Sep | 07 Sep | 09 Sep | 2 | Completed |
| **Sewing** | 1,000 pcs | **250** | Tue 08 Sep | **Fri 11 Sep** | — | 3 | **Delayed** |

Sewing: ⌈1,000 ÷ 250⌉ = 4 working days (Tue, Wed, Thu, Fri). A holiday on Wednesday would move the end to Monday.

#### Do it
Hands-on: **Part 3, Step 5**. Also: drag activities in **Gantt**; **Reschedule T&A** on the plan after quantity
changes; Settings → forward from order date or **backward from delivery date**.

#### What happens in Odoo
Tasks of the order project get `tna_planned_start/end`; Enterprise Gantt fields `planned_date_begin` / `date_deadline`
are kept in sync both ways. A daily scheduled action adds a **T&A Delay** activity to late tasks (once).

#### Exceptions
| Situation | What happens |
|---|---|
| Backward schedule would start in the past | Starts today and posts "delivery date is at risk" |
| Plan per day 0 | Uses *Duration (working days)* |
| Actual end entered | Task marked done; delay = actual end − planned end |

#### Developer notes
`models/project_task.py`: `_garment_working_day()` (uses `resource.calendar.plan_days`), `_compute_tna_planned_end()`,
`_garment_schedule_tna()`, `_garment_sync_gantt_dates()` / `_garment_sync_from_gantt()`, `_cron_garment_tna_delays()`.
Template data: `data/project_template_data.xml`. Tests: `test_tna_*` in `tests/test_stages.py`.

---

### Stage 6 · Dyeing

> **Client spec** §16–§17 p.12 (dyeing by variant and colour, Required KG = Qty DZN × KG/DZN) · §18 p.13 (fields,
> Fabric 1 / Fabric 2) · §19 p.13–14 (approved lab option per colour) · §20 p.14 (subcontracting; sent, received,
> shortage, rejection, wastage, dates) · §21 p.15 (dyeing and vendor reports) · §37 p.25–26 (Draft → Approved → Fabric Sent
> → Processing → Received → Completed).
> **Implemented as:** `garment.dyeing.plan` with colour/fabric lines, lab dip register with a same-colour constraint,
> dyeing BOMs and one subcontracting PO to the dye mill, dye-mill SQL report (DYE-01…08).

#### Business
Grey fabric goes to a **dye mill** per colour. Before bulk dyeing, the mill dyes a small swatch (**lab dip**) that the
buyer approves; dyeing without it risks the whole lot. Dyeing loses 6–10 % weight, and the mill often returns less or
some off-shade fabric (**rejection**). A garment may use several fabrics: the hoodie body (fleece) and the collar (rib)
are dyed per colour as **Fabric 1** and **Fabric 2**.

#### Why the client wants it / benefit
- Correct colour guaranteed by the approved lab dip on every colour line.
- Kilos sent, received, short and wasted per colour and per dye mill: compare mills and claim losses.
- The dyeing charge lands in the order cost.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | Dyeing is paid per kilo and genuinely loses weight; a mis-shaded lot can be rejected by the buyer after the whole order is dyed. |
| **Control** | Dyeing cannot start without the buyer-approved lab dip for that colour, and every mill is compared on kilos sent, received, rejection, wastage and completion time. |
| **Buyer, bank or law** | Shade approval is a buyer requirement; dye chemistry falls under REACH and buyer chemical standards such as ZDHC and OEKO-TEX, so which mill dyed which lot must be recorded. |
| **A CEO asks** | "Which dye mill loses the most fabric and takes the longest?" |

#### Scenario (GP/2026/0007, ABC Dyeing)
| Colour | Fabric | Lab dip | DZN × KG/DZN | Required | Grey sent | Received | Rejected | Wastage |
|---|---|---|---|---|---|---|---|---|
| Navy | 1 Pique | LD-DEMO-NAVY | 33.33 × 4.59 | 153.0 kg | 166.32 kg | 150.70 kg | 2.30 kg | 13.32 kg |
| Red | 1 Pique | LD-DEMO-RED | 50.00 × 4.59 | 229.5 kg | 249.47 kg | 226.06 kg | 3.44 kg | 19.97 kg |

Wastage = grey sent − dyed received − rejected. *Reporting → Dye-Mill Vendors* compares ABC Dyeing with Coastal Dye House.

#### Do it
Hands-on: **Part 3, Step 6**.

#### What happens in Odoo
| Created | Link |
|---|---|
| Subcontract **dyeing BOM** per colour variant (per 100 kg dyed: 108.70 kg grey) | `garment_bom_role = dyeing` |
| One **purchase order** to the dye mill, one line per colour/fabric | `garment_stage = dyeing`, line `garment_dyeing_line_id` |
| Subcontract MOs + resupply transfer of grey fabric | plan + project |
| Status Fabric Sent → Processing → Received | from moves and rejections |
| Dye-mill analysis row per line | SQL view `garment.dye.mill.report` |

#### Exceptions
| Situation | What happens |
|---|---|
| Lab dip not approved, or of another colour | Refused (constraint) |
| Approve without lab dips | "Approved lab dips are required for: …" |
| Mill will not send the last kilos | Enter rejection, **Complete** from *Processing* |

#### Developer notes
`models/garment_dyeing_plan.py`: `action_generate_boms()`, `action_create_po()`, `_compute_tracking()`,
`_check_lab_dip()`, `_garment_record_sent()` (stores sent kg for the SQL report). Numbering of Fabric 1/2:
`garment.plan._garment_create_dyeing_plan()`. Tests: `test_dyeing_*`, `tests/test_two_fabrics.py`.

---

### Stage 7 · Final BOM, accessories and production release

> **Client spec** §27 p.18 (fabric, accessories, packing) · §28 p.18–19 (consumption by variant: button 3, labels 1,
> carton 20 pcs) · §29 p.19–20 (8 calculation properties, configurable) · §30 p.20 (hierarchy) · §31 p.20–21 (multi-level
> cost report: material + subcontracting + manufacturing + other) · §32 p.21 (main MO uses the final approved BOM) ·
> §37 p.25–26 (Draft → Submitted → Approved → MO Released).
> **Implemented as:** `garment.final.bom` generating a standard variant BOM per 100 pieces, accessory rule engine with
> order-level components, cost structure, release confirming the draft MOs (BOM-01…05, MO-01).

#### Business
Only when fabric and trims are known does the factory fix the **recipe** of each garment: fabric per size and colour,
buttons, labels (size labels only for that size), thread, polybags, cartons. Some items do not scale per piece:
cartons are whole cartons per order (1,000 ÷ 20 = 50), thread comes in 5,000 m cones.

#### Why the client wants it / benefit
- Every accessory calculated, nothing forgotten, nothing over-ordered.
- Different calculation methods without code (spec §29).
- Production starts only with an approved recipe; costs per piece and per dozen for quotations.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | This is where the real cost per piece appears — fabric, trims, subcontracting, labour and other costs — and where forgotten trims stop a sewing line for days. |
| **Control** | Production can only start from an approved recipe; after approval the planner cannot change it, only a Planning Manager. Cartons and thread are counted per order, not per piece, so packing is not guessed. |
| **Buyer, bank or law** | The fibre composition printed on the label must match the real recipe (EU labelling rules), and packing must match the buyer's packing list and the LC documents. |
| **A CEO asks** | "What does this style actually cost me, and is the quoted price still profitable?" |

#### Scenario (GP/2026/0007 → GFB/2026/0006)
BOM per 100 pieces: Navy S 35 kg / M 38 kg / L 42 kg dyed pique (same for Red), buttons 300, main label 100,
care label 100, polybag 100, **Size Label M 100 only for size M**. Order-level: **50 cartons**, **30 thread cones**
(1,000 × 150 m ÷ 5,000 m).
Cost per piece: material $1.45 + subcontracting $0.44 + labour $0.00 (no operation times yet) + other $0.40 =
**$2.29** (= **$27.48 per dozen**).

#### Do it
Hands-on: **Part 3, Step 7** (and Step 8 to buy the trims the BOM needs).

#### What happens in Odoo
| Created / changed | Link |
|---|---|
| `mrp.bom` for the style with variant-filtered lines and operations Cutting, Sewing, QC, Packing | `bom_product_template_attribute_value_ids` |
| Order-level components (cartons, thread) | `garment.final.bom.extra` |
| Release: the 6 draft MOs get the BOM, order-level components in whole units, and are **confirmed** | components reserved, work orders created |
| Cost structure lines | `garment.bom.cost.line` |

**Calculation methods:** per piece · per dozen · percentage · fixed · per colour · per size · per order ·
consumption. Pieces per pack + round up = cartons, cones.

#### Exceptions
| Situation | What happens |
|---|---|
| Someone confirms a garment MO by hand | Blocked: "… wait for their final BOM" |
| Dyed fabric has no variant for a colour | Clear error to add the colour |
| BOM changed after approval | Only a manager (reset to draft) |

#### Developer notes
`models/garment_final_bom.py`: `_garment_fabric_line_values()`, `_garment_rule_line_values()`,
`_garment_compute_order_extras()`, `action_release()` (writes `bom_id` + `project_id` in one write, AD-18),
`_garment_apply_order_extras()`, `_garment_cost_rows()` (multi-level, `round=False` conversions, AD-21).
Rules: `garment.accessory.rule._order_qty()`, `garment_calc.accessory_qty()`. Tests: `tests/test_final_bom_delivery.py`.

---

### Stage 8 · Cutting

> **Client spec** §22 p.15–16 (process) · §23 p.16 (quantities from the SO, actual cutting) · §24 p.16–17 (size-wise
> consumption, 200 × 0.38 = 76 kg) · §25 p.17 (required, planned, actual, good, excess, rejected, reported separately) ·
> §26 p.17–18 (reconciliation) · §37 p.25–26 (Draft → Approved → Cutting Started → Cutting Completed → Reconciled).
> **Implemented as:** `garment.cutting.plan` per colour × size, good = cut − rejected (the §25 example is inconsistent,
> 03 G-19), posting consumption to the MOs and scrapping rejects, reconciliation fields (CUT-01…05).

#### Business
Dyed fabric is laid in layers and cut into panels per size. Factories cut a few extra pieces to cover sewing rejects;
some cut pieces are rejected (holes, shade). Fabric must be reconciled: what came in, what was used, what was wasted,
what is left.

#### Why the client wants it / benefit
- Excess and rejected pieces reported separately (spec §25).
- Real fabric consumption goes onto the production orders, so garment cost uses actual kilos.
- Leftover fabric known for the next order.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | Cutting is where fabric is really consumed. A few percent of extra consumption on the biggest cost item decides whether the order earns or loses. |
| **Control** | Excess and rejected pieces are separate numbers, the actual consumption goes onto the production order, and rejected pieces' fabric is scrapped against that order — so leftovers and leakage are visible instead of hidden in one total. |
| **Buyer, bank or law** | Buyers watch the cut-to-ship ratio and reject lots by sampling (AQL), so cut, good and rejected quantities must be recorded honestly. |
| **A CEO asks** | "How much fabric is left, and are we short of pieces for any size?" |

#### Scenario (GP/2026/0007 → GCP/2026/0006)
| Colour | Size | Required | Cut | Rejected | Good | Excess | kg/pc | Fabric |
|---|---|---|---|---|---|---|---|---|
| Navy | M | 200 | 203 | 1 | 202 | 2 | 0.38 | 77.14 kg |
| Red | M | 300 | 303 | 0 | 303 | 3 | 0.38 | 115.14 kg |
| **All** | | **1,000** | **1,018** | **3** | **1,015** | **15** | | |

Reconciliation: opening 19.12 + received 376.76 = available 395.88 − consumed 388.39 − wastage 3.83 − rejection 1.15
= **remaining 2.51 kg**.

#### Do it
Hands-on: **Part 3, Step 9**.

#### What happens in Odoo
Posting writes the good pieces' fabric as consumed quantity on each MO's dyed-fabric component and creates a validated
**scrap** for rejected pieces' fabric against the MO. Posted lines are locked.

#### Exceptions
| Situation | What happens |
|---|---|
| Rejected > cut | Refused |
| Post before release | "has no released production order. Release the final BOM first." |
| Remaining fabric negative | Shown in red: fabric missing, investigate |

#### Developer notes
`models/garment_cutting_plan.py`: `_compute_split()` (`garment_calc.cutting_split`), `_compute_reconciliation()`,
`_garment_post()` (move quantity + `stock.scrap` with `production_id`). Tests: `test_cutting_*`.

---

### Stage 9 · Production, finished goods, delivery and profit

> **Client spec** §33 p.21–22 (cutting → production → quality inspection → packing → FG per colour/size) · §34 p.22
> (each colour/size available, delivery reserves FG, delivery only against available FG unless authorised) · §42
> p.29–33 (export order profit = revenue − allocated costs).
> **Implemented as:** standard MOs with work orders and the final quality check, make-to-order reservation, delivery
> guard with the Delivery Override role, profitability through the order project (MO-02, MO-03, DEL-01, DEL-02, SO-05).

#### Business
Sewing lines assemble the panels, then finishing, quality check and packing. Each of those is a **work order** on a
work centre, which an operator starts and finishes on the floor (Work Centers Overview, or the Shop Floor tablet
view); the office can also finish the whole order at once with *Produce All*. Finished garments are stocked per colour
and size and shipped. Shipping more than produced (or a size that was not made) makes the shipping documents wrong,
and the LC bank may refuse payment.

#### Why the client wants it / benefit
- Each colour/size ready for delivery the moment it is produced (spec §34).
- No shipment beyond produced quantity unless an authorised person decides.
- Profit per order: invoice value against all yarn, knitting, dyeing, trims, labour and other costs.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | Profit per order is only known here: invoice value against yarn, knitting, dyeing, trims, labour and other costs of that same order. |
| **Control** | Delivering more than was produced is blocked, and only an authorised user can override it — the difference between a clean shipment and a claim. |
| **Buyer, bank or law** | The bank pays against documents: quantities, packing and dates must match exactly (letter of credit practice). Finished goods per colour and size are what the packing list is built from. |
| **A CEO asks** | "Did we make money on this order, and did we ship exactly what the documents say?" |

#### Scenario
- GP/2026/0008 (T-shirts): all produced, first two lines shipped → board column *Delivery*.
- GP/2026/0009 (hoodies): fully delivered → *Delivered*.
- Trying to ship 80 Black S when 60 were produced: *"Garments can only be delivered against produced quantities… only
  60.0 produced"*. User `garment.override` can validate.

#### Do it
Hands-on: **Part 3, Steps 10–12** (produce, deliver with the control test, invoice and profit).

#### What happens in Odoo
Finished moves feed the delivery (make-to-order link). `stock.picking.button_validate` checks delivered + already
delivered ≤ produced per sales line. The project dashboard sums everything carrying the order's `project_id` /
analytic account.

#### Re-plan and changes
| Situation | What to do | What happens |
|---|---|---|
| Buyer changes the order | Manager: **Re-plan** | Old plan *Superseded*; new revision; stage plans, POs, transfers and MOs move to it |
| Order cancelled | Cancel the sales order | Plan cancelled |
| Delivery control not wanted | Settings → Delivery Control *No Control* | Guard off for the company |

#### Developer notes
`models/standard_documents.py`: `StockPicking._garment_check_delivery_against_production()`,
`MrpProduction.action_confirm()` guard; `garment.plan.action_replan()`, `action_view_profitability()`.
Tests: `test_delivery_guard`, `test_replan_manager_only`.

---

### Stage 3b · Yarn accountability — bags, allocation and returns

> **Client blueprint** points 9, 11, 13, 14, 18 (*Detail Garmnets Development Project.docx*).
> **Implemented as:** `garment.yarn.packaging`, `garment.yarn.bag`, `garment.yarn.allocation`, `garment.yarn.return`.

#### Business
Yarn is bought by weight and delivered in **bags**. A spinner quotes a bag of 100 **LBS**, the store weighs it and
finds 98.4 lbs; over a hundred bags that is a lorry-load of money. When yarn goes to a knitter, the factory must know
what it gave, what it should get back, and what actually came back — yarn is the easiest thing in a garment factory
to lose, and the hardest to prove.

#### Why the client wants it / benefit
- The **claim against the spinner** is a number on a document, not an argument.
- The **knitter's yield** is measured: allocated kilos against the fabric returned, against the rule.
- Leftover yarn comes back into stock with a transfer instead of quietly staying at the knitter.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | Short-weight bags and knitter losses are pure margin; a 2 % yarn loss on a 20 % margin order is a tenth of the profit. |
| **Control** | Bag numbers and actual weights make theft and substitution visible, because every bag has a name and a weight. |
| **Buyer, bank or law** | Buyers auditing a factory (BSCI, Sedex, buyer's own audit) ask how input material is controlled; a bag register is the usual answer. |
| **A CEO asks** | "Did we get the yarn we paid for, and did the knitter give back what he promised?" |

#### Do it
1. **Configuration → Yarn Packaging**: *Cotton bag 100 lbs*, weight **100**, unit **lb** (pick it from the list —
   installing the module activates lb and oz, which Odoo ships archived) → the module shows **45.36 kg**.
   Put the packaging on the yarn line of the plan: the bag size and the bag count follow.
2. On the Yarn & Fabric plan, press **Bag Register**: one row per expected bag with its standard weight.
   The store types the **actual kg**; the *Difference* column and the plan's *Bag Difference* total are the claim.
3. Press **Allocate Yarn**: a Yarn Allocation (GYA/2026/xxxx) with every yarn of the plan, the **allowed wastage** of
   the knitting rule and the **expected fabric**. Issue it, and type the actual fabric when it comes back: the
   **variance** per yarn is the knitter's real performance.
4. Press **Yarn Return** for leftover or bad yarn: reason, yarn, quantity, lot → **Create Transfer** makes the real
   receipt from the knitter's location; validate it in Inventory and the yarn is back in stock.

#### What happens in Odoo
The registers are planning documents; the stock stays standard. The return creates a normal incoming
`stock.picking` from the subcontractor location, carrying the garment plan and the order project.

---

### Stage 4b · Roll register and fabric inspection

> **Client blueprint** points 12, 20, 21, 23, 24, 30, 79.
> **Implemented as:** `garment.fabric.roll` (grey and dyed), `garment.fabric.quality`, lot tracking setting.

#### Business
Fabric is made, sold and inspected **roll by roll**. A roll that is 8 GSM light or two inches narrow gives fewer
garments than the marker assumed, and the shortage only shows up at cutting — when the fabric is already paid for.
Buyers require a **4-point** style inspection record and the ability to trace a finished garment back to its roll and
its dye lot.

#### Why the client wants it / benefit
- The mill is paid for what it delivered, measured, not for what the invoice says.
- Out-of-tolerance rolls are stopped **before** dyeing and cutting.
- One garment traces back to its roll, its dye lot and its yarn lot.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | GSM and width are money: 5 % heavier fabric is 5 % more kilos for the same garments. |
| **Control** | A roll number with a weight and a result is what makes a claim against a mill stick. |
| **Buyer, bank or law** | Buyer quality manuals (and EU product-safety expectations) ask for inspection records per lot; recalls and claims are traced through them. |
| **A CEO asks** | "Which mill gives me fabric inside specification, and can I prove which roll a faulty garment came from?" |

#### Do it
1. **Configuration → Fabric Qualities**: name, construction, GSM, width and the tolerances. Put it on the fabric
   product (and it appears on the mill's purchase order line, with construction, count, GSM and width).
2. On the Yarn & Fabric plan press **Roll Register**: rows are opened from the standard roll weight
   (Settings → Fabric Rolls). Type net kg, GSM, width, shrinkage and the defects; *Within Tolerance* is computed.
3. **Approve**, **Hold** or **Reject** each roll. The plan totals *Rolls Approved* and *Rolls Rejected*, and they are
   on the Fabric Planning report.
4. The dyeing plan has the same button for **dyed rolls**, with shade and lab dip per colour.
5. To trace a garment to its yarn, switch on **Settings → Track Yarn and Fabric by Lot**; receipts then ask for a lot.

---

### Stage 7b · Embroidery and printing (optional stage)

> **Client blueprint** points 36–39.
> **Implemented as:** `garment.embroidery.plan` with colour × size lines and a vendor purchase order.

#### Business
Cut panels often leave the factory again, to an embroidery or printing house. They leave as **pieces**, not kilos,
and they come back short, late or spoiled. Pieces that never come back cannot be sewn, and the order is short at the
end — which is when the buyer charges for it.

#### Why the client wants it / benefit
- Pieces sent and received per colour and size, with the balance still at the vendor.
- The cost per piece is on the order, so the price of embroidery is in the profit of that order.
- Rejected pieces and their defects are counted per vendor.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | Embroidery is paid per piece; without the count, the factory pays for pieces it never received. |
| **Control** | Panels outside the factory are the classic place for quiet losses; a sent/received document closes it. |
| **Buyer, bank or law** | Buyers require subcontractors to be declared and audited; an order document per vendor is the proof of the relationship. |
| **A CEO asks** | "Who has my panels right now, and how many of them?" |

#### Do it
1. **Garments → Embroidery / Printing → Embroidery / Printing Plans → New**: the order, the process (embroidery, printing, washing), the process
   type and the vendor.
2. **Add Colours & Sizes** → set the **rate per piece** → **Approve** → **Create Vendor Order** (the purchase order
   carries the plan, the order and the project).
3. Type **Sent** when the bundles leave and **Received / Rejected** when they come back; the plan moves
   Sent → In Process → Received by itself, and the stage strip on the Garment Plan follows.
4. **PDF** prints the sheet the vendor signs.

---

### Stage 9b · Packing and export documents

> **Client blueprint** points 48, 49, 50.
> **Implemented as:** `garment.packing.plan`, `garment.packing.carton`, the Packing List PDF.

#### Business
An export shipment is a set of **numbered cartons**. The forwarder needs weights and volume (CBM) to book space, the
buyer needs to know which carton holds which colours and sizes, and the bank pays against a packing list that matches
the invoice and the bill of lading exactly. A wrong carton count or gross weight delays payment.

#### Why the client wants it / benefit
- Cartons numbered automatically from the order quantity and the carton type.
- Net and gross weight and CBM per carton and for the shipment.
- The packing list is attached to the delivery, so the shipping documents come from the same numbers as production.

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | Freight is charged on weight or volume; the CBM on this document is what the forwarder quotes against. |
| **Control** | Carton numbers are what a buyer's inspector checks against the goods; assortment errors cause claims. |
| **Buyer, bank or law** | Under a letter of credit the packing list must agree with the invoice and the transport document; customs use the same figures. |
| **A CEO asks** | "Is the shipment ready, how many cartons, how heavy, how many cubic metres?" |

#### Do it
1. **Configuration → Carton Types**: size in cm (CBM is computed), empty weight and pieces per carton.
2. **Garments → Packing & Export → Packing Plans → New**: the order and the carton type → **Number the Cartons**.
3. Weigh the cartons: *Net KG* is the weight of the garments **inside one carton**. Either type the
   *Weight per Garment (kg)* in the Cartons tab and press **Estimate Weights**, or type each carton from the
   scale (gross = net + empty carton) → **Mark Packed** → **Packing List PDF**.
4. Put the delivery in *Delivery*, and the delivery shows the packing list.

---

### Rejected goods — the decision, not just the number

> **Client blueprint** point 52, with the nine checkpoints of point 53.
> **Implemented as:** `garment.rejection` with a real scrap, return or internal move.

#### Business
Every factory rejects material. What separates a controlled factory from a leaking one is what happens **next**:
reworked, sold as second quality, scrapped, or sent back to the supplier with a claim. Without that decision,
rejected goods sit in a corner, are quietly re-used, or disappear.

#### Do it
**Garments → Quality → Rejected Goods → New**: stage, item, quantity, lot or roll, supplier, defects and reason.
Then one of four buttons:

| Button | What the module does |
|---|---|
| **Rework** | Keeps the goods in stock and records the decision; repeat the stage that rejected them |
| **Downgrade** | Marks them second quality and moves them to the Leftover location |
| **Scrap** | Validates a standard stock scrap — the quantity and its value leave stock and hit the accounts |
| **Return to Supplier** | Creates the delivery back to the supplier; claim the value on the purchase order |

Every decision records **who decided and when**. The nine quality checkpoints (yarn, grey, dyed, cutting,
embroidery, printing, sewing, final garment, packing) are created at installation.

---

### Wastage and rejection — where every lost kilo and piece is recorded

Material is lost at every stage, and the client asked to see this as one method (client spec §10 p.8 knitting,
§20 p.14 dyeing, §25–§26 p.17–18 cutting). The rule in this module: **each loss is recorded where it happens, on the
document of that stage**, and it is either typed by the person who saw it or calculated from the transfers.

| Stage | Screen | Field | Typed or calculated | What it does |
|---|---|---|---|---|
| **Yarn receipt** | Receipt (Inventory) | short or failed quantity | typed on the receipt / quality check | Failed goods go to the **Rejected** location; the purchase shows what really arrived |
| **Knitting** | Yarn & Fabric plan → *Tracking* | **Rejected**, **Wastage** | typed | Rejected closes the balance (expected − received), so the plan can reach *Fabric Ready*; both are visible per knitter |
| **Dyeing** | Dyeing plan → colour line | **Rejected** typed · **Wastage** calculated | wastage = grey sent − dyed received − rejected | Per colour and per mill; feeds the Dye-Mill Vendor report that compares mills |
| **Cutting** | Cutting plan | **Rejected** pieces per colour/size · **Cutting Wastage** kg | typed | Rejected pieces' fabric is **scrapped against the production order** (a real stock scrap), wastage is end bits and marker loss |
| **Cutting reconciliation** | Cutting plan header | **Remaining** | calculated: opening + received − consumed − wastage − rejection | The kilos left for the next order; negative means fabric is missing — investigate |
| **Production** | Production order | standard **Scrap** button, and the final quality check | typed by the operator | Garments spoiled in sewing or finishing leave stock as scrap; failed inspections go to the Rejected location |

**The three formulas to say out loud when demonstrating**

1. **Knitting:** sent 437.01 → expected 423.91 → received 423.91 → *balance 0*. If the knitter returns 420, the balance
   is 3.91 kg until you type **Rejected 3.91**; then the plan becomes *Fabric Ready*.
2. **Dyeing:** grey sent 211.97, dyed received 200 → **wastage 11.97 kg** for that colour (the mill's process loss).
3. **Cutting:** available 395 − consumed 390 − wastage 2 − rejection 1.52 = **remaining 1.48 kg**.

**Demonstrate it in one pass (demo database)**

| # | Where | Type this | You see |
|---|---|---|---|
| 1 | Yarn & Fabric plan of an order at *Yarn Received* (Part 3 Step 4) | receive **420** instead of 423.91, then **Rejected 3.91** | Balance 0, status *Fabric Ready*; the loss stays visible against that knitter |
| 2 | Dyeing plan (Part 3 Step 6) | receive Black **200**, White **195** | Wastage **11.97** and **16.97** per colour, and the same numbers in *Reporting → Dye-Mill Vendors* |
| 3 | Cutting plan (Part 3 Step 9) | Black M: cut **204**, rejected **4**; Cutting Wastage **2** | Good 200, fabric consumed 77.52, remaining **1.48 kg**, and after *Post to Production Orders* a **1.52 kg scrap** on the Black M production order (Inventory → Operations → Scrap) |
| 4 | Reports | Dyeing, Cutting and Dye-Mill Vendor reports | The same losses per order and per supplier, printable as PDF |

**Allowed against actual (client blueprint points 17, 28, 34, 62, 67)**

Every process has a **wastage rule** (Configuration → Wastage Rules): a percentage per process, and optionally per
fabric type, product, **vendor** and **date range**; the most specific rule wins and the loss formula is the fallback.
*Reporting → Wastage Analysis* then puts the allowed kilos beside the actual ones:

| Column | Meaning |
|---|---|
| Base Quantity | what the stage started from (fabric requirement, grey sent, fabric issued to cutting) |
| Allowed % / Allowed Wastage | the rule for that process, vendor and date |
| Actual Wastage | what was really lost, from the documents |
| Variance | actual − allowed; a positive number is money lost above the agreed rule |

The same comparison is on the documents themselves: expected fabric on the yarn allocation, and *Allowed Wastage %*,
*Expected Wastage* and *Wastage Variance* on the cutting plan.

**What is still not a separate field (say this honestly)**

- **Sewing and finishing losses** are standard Odoo: scrap on the production order, or a failed final inspection.
  There is no per-operation "sewing waste" field; if the client wants one per operation, that is a change request.
- **Yarn wasted inside the knitter's factory** is not visible to us — only what went out, what came back, and how
  that compares with the rule.
- Wastage is **recorded and compared, not costed to a separate account**: the cost stays on the order because the
  material was consumed or scrapped against that order. A "loss account per stage" would be a change request.

---

### Reports — which question each answers

#### How to download a report as PDF

Odoo puts PDFs in the **Print** menu of the screen you are on. Two ways:

| From | What to do | What you get |
|---|---|---|
| **A document, by button** (Garment Plan, Yarn & Fabric plan, Dyeing plan, Cutting plan, Final BOM) | Open it → the **PDF** button in the header (the Garment Plan has **Plan PDF** and **T&A PDF**) | That document as PDF, in one click |
| **A document, by menu** | Open it → **Print** | The same PDFs, plus the other layouts of that document |
| **A report menu** (Garments → Reporting → …) | Switch to the **list** view if it opened as kanban or pivot → tick the rows you want (or the box in the header to take all) → **Print** | The same layout for the selected rows |
| **Standard documents** | Sales order, purchase order, delivery note, invoice → **Print** | Standard Odoo PDFs (quotation, RFQ, delivery slip, invoice) |
| **Excel** | Any list → the ⚙ / export icon → **Export** | Columns you choose, as xlsx |

The **Print** entry appears only after at least one row is selected; with nothing ticked Odoo shows no Print menu.
Since 19.0.1.4.0 every document has a **PDF button** and every report menu has its own Print entry (before that, five of them listed detail lines and Odoo
offered no Print there — reported by the client, fixed 2026-09-16).

> **Client spec** §36 p.23–25 (8 key reports) · §11 p.8–9 · §15 p.11 · §21 p.15 · §31 p.20–21 (RPT-1…8).

| Report | Question from management | Screen / PDF |
|---|---|---|
| Garment Production Planning | Which colour/size of which order is at which stage, is it late? | list, pivot / PDF |
| Yarn Requirement | How much yarn, how many bags, what to buy? | list, pivot / PDF |
| Yarn Procurement | Which yarn POs are open, received, overdue? | list / PDF |
| Fabric Planning | Grey fabric required vs sent vs received per order | list / PDF |
| Time & Action | Which activities are late, by how many days? | list, Gantt / PDF per plan |
| Dyeing + Dye-Mill Vendors | Which colours are short; which mill wastes most / is slowest? | list, pivot / PDF |
| Cutting | Excess, rejection, fabric left per colour/size | list, pivot / PDF |
| BOM Cost | What does one garment cost, by material / subcontract / labour? | pivot / PDF |
| Order Status | Where is every order pending? | kanban, list / PDF |
| **Dashboard** | Which orders are running, and what is each waiting for? | kanban, list, graph, pivot |
| **Production Tracking** | One row per order **and stage**: status, dates, delay — the stage-by-stage sheet | list, pivot / PDF |
| **Wastage Analysis** | Allowed wastage against actual, per process, vendor and order | list, pivot / PDF |
| **Vendor Performance** | Who delivers on time, how long they take, what is still pending | list, pivot / PDF |
| **Embroidery / Printing** | Pieces sent, received, rejected and their cost per vendor | list / PDF |
| **Cartons** | Every carton of every shipment, with weights and CBM | list / PDF |
| **Yarn Bag Register** | Standard against actual bag weights, and the claim against the spinner | list / PDF |
| **Fabric Roll Register** | Roll by roll: GSM, width, shrinkage, shade, defects, result | list / PDF |

#### Business rules and who asks for them

| | |
|---|---|
| **Money** | Each report answers a money question: what to buy, what is stuck, what a garment costs, where fabric was lost. |
| **Control** | The same numbers come from the documents themselves, so a report cannot disagree with stock or accounting. |
| **Buyer, bank or law** | Buyers, auditors and banks ask for evidence, not statements: consumption, subcontractor movements, inspections and shipment records, printable as PDF or exported to Excel. |
| **A CEO asks** | "Show me one page that tells me where every order stands." |

---

## Part 3 — Hands-on exercise: your first order, click by click

You enter a **new order yourself** in the demo database and take it from sales order to profit.
Every step says **exactly what to type** and **what you must see**. If what you see differs, stop and compare.

**Before you start**
- Open http://127.0.0.1:8171, log in `admin` / `admin` (demo database with demo data loaded).
- Document numbers (S000xx, GP/2026/00xx, P000xx…) will be different for you — that is normal.
- **Free stock** figures depend on earlier demo loads; the formulas are shown so you can check your own numbers.
- Example order used everywhere below: **1,000 polo shirts for ABC USA**, Black and White × S / M / L.

| Colour | S | M | L | Total |
|---|---|---|---|---|
| Black | 100 | 200 | 200 | 500 |
| White | 100 | 200 | 200 | 500 |
| **Total** | | | | **1,000 pcs = 83.33 dozens** |

---

### Step 0 — Understand the master data first (products and variants)
> **Client spec** §38 p.26–27 (product master, attributes Color/Size/Style, production configuration: KG/DZN, yield,
> waste %, size-wise and accessory consumption; vendor master) · §24 p.16–17 (size-wise consumption) · §28–§29 p.18–20
> (accessory consumption and calculation properties) · §19 p.13–14 (approved lab options).
> **Implemented as:** standard products with variants plus the *Garment* tab (item type, yarn composition, size-wise
> consumption, accessory rules), vendor roles, lab dip register, loss formulas.
> Screenshots: `screenshots/Part3_Step0_Master_Data/`.
> **Business purpose:** The master data is where the factory writes down how it really works: which yarns make a fabric, how much fabric a size takes, how many trims a garment needs. Every later calculation and every claim on a label comes from here.

**Why this comes first:** the grid in Step 1 only appears because the polo shirt was set up with colours and sizes,
and every calculation later (kg of fabric, yarn, buttons, cartons) reads this setup. In the demo database the
**Load Demo Data** wizard created all of it; in a real company you create it once (by hand or with the import templates).

#### 0.1 The chain of master data

Each record needs the one above it. Open each in the demo and look at the fields listed.

| # | Record in the demo | Where to open it | What to look at | Why it is needed |
|---|---|---|---|---|
| 1 | Attributes **Colour** (Black, White, Navy, Red) and **Size** (S, M, L, XL) | Inventory → Configuration → Attributes | the values | A garment is sold, stocked and produced per colour and size |
| 2 | Yarn **Cotton 30/1 Combed** | Inventory → Products → search `Cotton 30/1` | tab **Garment**: Item Type *Yarn*, Count 30/1, Content 100% Cotton, Bag Size 25 · tab **Purchase**: Premier Yarn Traders 3.10 | Yarn is bought in bags from a supplier |
| 3 | Grey fabric **Grey Pique 220 GSM** | Inventory → Products → `Grey Pique` | tab **Garment**: Item Type *Grey Fabric*, Fabric Type Pique, **Yarn Composition** Cotton 95 % + Spandex 5 % · tab **Purchase**: Knit Line Mills 0.45 | Tells which yarns make 1 kg of fabric; the price is the knitting charge |
| 4 | Dyed fabric **Dyed Pique 220 GSM** | Inventory → Products → `Dyed Pique` | tab **Garment**: Item Type *Dyed Fabric*, **Grey Fabric** = Grey Pique 220 GSM · tab **Attributes & Variants**: Colour Black, White, Navy, Red (**4 variants**) · tab **Purchase**: ABC Dyeing 1.25, Coastal Dye House 1.35 | Fabric is stocked per colour; the price is the dyeing charge |
| 5 | Trims **Button 18L, Main Label, Size Label S/M/L, Polybag, Export Carton 5-ply, Sewing Thread** | Inventory → Products | Item Type *Accessory* or *Packing Material* | Components of the final BOM |
| 6 | Garment **Polo Shirt PS-101** | Inventory → Products → `Polo Shirt` | see 0.2 | The product the buyer orders |
| 7 | Vendors **Premier Yarn Traders, Knit Line Mills, ABC Dyeing, Trims & Packaging Co** | Contacts | tab **Sales & Purchase** → Garment Vendor Role | Knitter / dye mill are chosen from these |
| 8 | Lab dips **LD-DEMO-BLACK … RED** (Approved) | Garments → Configuration → Lab Dips | Colour, status Approved | Dyeing is refused without an approved lab dip |
| 9 | Loss formula **Standard Loss** (knitting 3 %, dyeing 8 %) | Garments → Configuration → Loss Formulas | percentages | Turns dyed kg into grey kg and yarn kg |
| 10 | Work centres **Cutting, Sewing, Quality Check, Packing** | Manufacturing → Configuration → Work Centers | hourly cost (0 on a fresh install), capacity, working hours | Where the four production operations are done; the hourly cost is what makes labour appear in the garment cost |

#### 0.2 Look at Polo Shirt PS-101 — how its variants were built

Open **Inventory → Products → Products** → search `Polo Shirt` → **Polo Shirt PS-101**.

| Tab / area | What you see | What it means |
|---|---|---|
| Top | Sales Price **6.50**, Internal Reference `GDEMO-STYLE-polo` | Price per piece on the sales order |
| **Attributes & Variants** | Line *Colour*: Black, White, Navy, Red · line *Size*: S, M, L | Odoo creates one **variant** for every combination: 4 colours × 3 sizes = **12 variants** |
| Smart button **Variants** | **12** — Polo Shirt PS-101 (Black, S) … (Red, L) | Each variant has its own stock, its own production order and its own BOM lines |
| **Attributes & Variants → Sales Variant Selection** | **Order Grid Entry** | That is why a **grid** opens on the sales order instead of choosing one variant at a time (the module sets this for every garment) |
| **Garment → Garment Item Type** | *Garment* | Makes the product storable and adds the routes *Replenish on Order (MTO)* and *Manufacture* (tab **Inventory → Routes**): each sales order line gets its own production order. If *Manufacture* is not ticked on an older product, the warehouse still manufactures it (warehouse setting *Manufacture*) |
| **Garment → Size-wise Fabric Consumption** | Dyed Pique 220 GSM · S **0.35** · M **0.38** · L **0.42** kg per piece | The fabric recipe: 200 × Black M → 76 kg |
| **Garment → Accessory & Packing Rules** | Button per piece 3 · Main Label 1 · Care Label 1 · Size Label S/M/L only for that size · Polybag 1 · Carton per piece, **pieces per pack 20**, round up · Thread consumption 150 m, pack 5,000 m, round up | Every trim is calculated from the order: 1,000 pcs → 3,000 buttons, 50 cartons, 30 thread cones |

**Why Navy and Red rows are in the grid but empty in the exercise:** the style exists in 4 colours; this buyer
ordered only Black and White.

#### 0.3 Optional hands-on — create your own garment

Build a new style from scratch on the existing demo fabric, so you know how the polo was made.

1. **Inventory → Products → Products → New**.
2. **Product Name** `Tank Top TT-404` · **Sales Price** `2.10`.
3. Tab **Attributes & Variants** → **Add a line**:
   - **Attribute** `Colour` → **Values** `Black`, `White`
   - **Add a line** → **Attribute** `Size` → **Values** `S`, `M`, `L`
4. **Save**. **Check:** smart button **Variants = 6**; *Sales Variant Selection* shows **Order Grid Entry** after
   step 5 sets the item type (reload the page if it still shows the configurator).
5. Tab **Garment** → **Garment Item Type** `Garment`.
6. **Size-wise Fabric Consumption** → **Add a line** three times:

   | Dyed Fabric | Fabric Role | Size | KG per Piece |
   |---|---|---|---|
   | Dyed Single Jersey 160 GSM | Main Fabric | S | 0.14 |
   | Dyed Single Jersey 160 GSM | Main Fabric | M | 0.16 |
   | Dyed Single Jersey 160 GSM | Main Fabric | L | 0.18 |

7. **Accessory & Packing Rules** → **Add a line**:

   | Section | Component | Calculation | Factor | Pieces per Pack | Rounding |
   |---|---|---|---|---|---|
   | Accessory | Main Label | Per Piece | 1 | | No Rounding |
   | Packing | Polybag | Per Piece | 1 | | No Rounding |
   | Packing | Export Carton 5-ply | Per Piece | 1 | 40 | Round Up |

8. **Save**.

**You can now** order it in Step 1 instead of the polo (the grid shows Black/White × S/M/L). The numbers in the
exercise then differ, but every screen and button is the same. For 600 pieces (100 per colour and size): dyed fabric
Black = 100 × 0.14 + 100 × 0.16 + 100 × 0.18 = **48 kg**, cartons ⌈600 ÷ 40⌉ = **15**.

---

### Step 1 — Enter the buyer's order (Sales)
> **Client spec** §3.1 p.2–3 (customer, order date, product, variant, colour, size, quantity, dozens, delivery date; the
> same Polo Black/White S-M-L example) · §4 p.3–4 (confirm → check configuration → BOM → main MO → link → planning record)
> · §42 p.30–31 (export fields, analytic account `EXPORT/ABC-USA/SO0058`) · §12 p.10 (project per sales order).
> **Implemented as:** standard quotation with the variant grid, Export tab and Dozens; Confirm creates the Garment Plan,
> 6 draft MOs, the order project with 13 T&A tasks and the analytic account. Screenshots: `screenshots/Part3_Step1_Sales_Order/`.
> **Checked on new data (2026-09-15):** all 16 values below matched (S00010 → GP/2026/0010).
> **Business purpose:** The buyer's order fixes price, quantities per colour and size and the ship date; everything bought or made afterwards is derived from it, and the export and LC references start the paper trail.

**Business:** ABC USA emails purchase order *ABC-PO-7781*. You record it as a sales order.

1. Top menu **Sales → Orders → Quotations → New**.
2. **Top of the form → Customer**: type `ABC USA` → select **ABC USA** (the address *United States* appears under it).
   Leave *Expiration* and *Payment Terms* as they are.
3. **Tab Order Lines** → **Add a product** → type `Polo Shirt` → select **Polo Shirt PS-101**.
4. A window **Choose Product Variants** opens: a grid with colours in rows and sizes in columns (because of the
   Colour and Size attributes and *Order Grid Entry* — see Step 0.2). Type:
   - row **Black**: S `100`, M `200`, L `200`
   - row **White**: S `100`, M `200`, L `200`
   - leave Navy and Red empty → **Confirm**.
5. **Check:** 6 order lines appear, e.g. *Polo Shirt PS-101 (Black, M)* quantity 200, **Dozens** 16.67;
   **Untaxed Amount 6,500.00** (1,000 × 6.50).
6. **Tab Export**: tick **Export Order** →
   **Export Country** `United States` · **Export Reference** `EXP-7781` · **Cost Centre** `EXPORT-US` ·
   **Shipment / Container Ref.** `MSKU7781001` · **LC / Contract Ref.** `LC-7781`.
7. **Tab Other Info** (standard Odoo places these fields here, not at the top):
   - section **SALES** → **Customer Reference**: `ABC-PO-7781` — **typed by you**, not generated: it is the buyer's own
     purchase order number, printed on your quotation and invoice so the buyer can match them. The order number
     itself (S000xx) is generated automatically when you save.
   - scroll down to section **DELIVERY** → **Delivery Date**: pick a date **60 days from today**
   - section **INVOICING** → **Project**: **leave empty** — confirming creates the order project automatically
8. Click **Confirm** (top left).

| Field | Tab → section |
|---|---|
| Customer | top of the form |
| Products and quantities | Order Lines |
| Export fields | Export |
| Customer Reference | Other Info → SALES |
| Delivery Date | Other Info → DELIVERY |
| Project (leave empty) | Other Info → INVOICING |

**You must see**
| Where | Value |
|---|---|
| Smart buttons on the order | **Garment Plan**, **Manufacturing** (6), **Delivery** (1), **Project** |
| Garment Plan → header | GP/2026/00xx, **Pieces 1,000**, **Dozens 83.33**, **Current Stage Yarn** |
| Garment Plan → Analytic Account | `EXPORT/ABC-USA/S000xx` |
| Garment Plan → Production smart button | 6 orders, all **Draft** |
| Garment Plan → T&A Tasks | 13 activities; *Yarn Procurement* required **437.02**; *Sewing* required 1,000, plan/day 250 |

**Why draft production orders?** The recipe (final BOM) is not approved yet, so no material is reserved.

---

### Step 2 — Generate the stage plans (Garments)
> **Client spec** §5 p.4–5 (five planning stages/tabs) · §17 p.12 (kg per colour = Qty DZN × KG/DZN) · §24 p.16–17
> (size-wise consumption 0.35 / 0.38 / 0.42) · §7 p.6 ("yield and wastage formula configurable").
> **Implemented as:** one button creating the yarn & fabric, dyeing and cutting plans and the draft final BOM from
> consumption and the loss formula. Screenshots: `screenshots/Part3_Step2_Generate_Stage_Plans/`.
> **Checked on new data:** 11 values matched (195.00 / 211.96 kg per colour, 423.91 kg, 437.02 kg, 6 cutting lines).
> **Business purpose:** This is the backward calculation a factory does by hand today: from garments to dyed fabric, grey fabric and yarn, adding the process losses — done in one click so nobody buys on a rough estimate.

1. On the Garment Plan click **Generate Stage Plans**.

**What changes on the screen — and what does not**
- A green message **"Stage plans created"** appears at the top right for a few seconds, and the form reloads.
- The button **Generate Stage Plans** disappears (plans exist now).
- The chatter on the right gets a note **"Stage plans ready …"** with links to the four new records.
- The new records are **inside the tabs** below the header: **Yarn & Grey Fabric**, **Dyeing**, **Cutting**, **Final BOM**.
- The status badges at the top (*Yarn, Grey Fabric, Dyeing …*) **stay "Not Started"** and *Current Stage* stays **Yarn**.
  That is correct: the plans are only **Draft**. A stage becomes *In Progress* when real work starts
  (e.g. the yarn purchase order is created in Step 3).

**You must see** (open each tab)
| Tab | Record | Values |
|---|---|---|
| Dyeing | GDP/2026/00xx | Black: Qty DZN **41.67** × KG/DZN **4.68** = **195.00 kg**, grey **211.96 kg** · White: the same |
| Yarn & Grey Fabric | GFP/2026/00xx | Grey Pique 220 GSM, Fabric Requirement **423.91 kg**, Yarn Required **437.02 kg** |
| Cutting | GCP/2026/00xx | 6 lines (colour × size) |
| Final BOM | GFB/2026/00xx | state Draft |

**Check the maths yourself:** Black = 100 × 0.35 + 200 × 0.38 + 200 × 0.42 = **195 kg**;
both colours 390 kg ÷ (1 − 0.08) = **423.91 kg** grey; ÷ (1 − 0.03) = **437.02 kg** yarn.

---

### Step 3 — Buy the yarn (Yarn & Grey Fabric plan → Purchase → Inventory)
> **Client spec** §6 p.5 (planning fields and dates, subcontracting option) · §7 p.5–6 (yarn lines, Required KG, bags) ·
> §8 p.6–7 (check stock → procurement quantity → RFQ/PO with yarn, quantity, UoM, vendor, date and planning, SO and
> fabric planning references → receive yarn) · §37 p.25–26 (Draft → Submitted → Approved → PO Created → Yarn Received).
> **Implemented as:** `garment.fabric.plan` with Check Stock, approval creating the RFQ, standard purchase and receipt
> with the yarn quality check. Screenshots: `screenshots/Part3_Step3_Buy_Yarn/`.
> **Checked on new data (2026-09-15):** 23 values matched (S00010: Check Stock free 310.37 / 4.36 → buy 104.80 / 17.49,
> RFQ P00016, 2 checks, Yarn Received, Current Stage Grey Fabric). Corrected in the guide after the check: the
> inspection window button is **Validate**, not *Pass*; the Yarn Lines table must be scrolled sideways.
> **Business purpose:** The biggest cost is committed here. Checking free stock first and rounding to whole bags is what keeps money out of dead yarn stock, and the approval is the point where spending is authorised.

1. Plan → tab **Yarn & Grey Fabric** → open **GFP/2026/00xx**.
2. Fill the dates: **Yarn Procurement Date** today · **Procurement Deadline** today + 7 ·
   **Fabric Production Date** today + 14 · **Required Completion Date** today + 21.
3. Group *Knitting*: tick **Subcontract Knitting** → **Knitter** `Knit Line Mills`.
   (Do this now: after approval the knitting fields are locked for planners.)
4. Tab **Yarn Lines** — **check** (all columns are visible by default; on a normal screen *Bags*, *Free Stock*,
   *Procurement Qty* and *Vendor* are to the right: scroll the table sideways with the bar under it):

   | Yarn | Share | KG/DZN | Qty DZN | Required KG | Bag Size | Bags | Vendor |
   |---|---|---|---|---|---|---|---|
   | Cotton 30/1 Combed | 95 | 4.9820 | 83.33 | **415.17** | 25 | **17** | Premier Yarn Traders |
   | Spandex 40D | 5 | 0.2622 | 83.33 | **21.85** | 5 | **5** | Premier Yarn Traders |

5. Click **Check Stock** → a green message **"Stock checked"** shows free stock and what must be bought, and the
   columns **Free Stock** and **Procurement Qty** fill in.
   Example seen in the demo: cotton free 310.37 → buy **104.80**; spandex free 4.36 → buy **17.49**
   (Procurement Qty = Required KG − Free Stock).
6. Click **Submit** → status **Submitted**. Click **Approve** → a green message **"Approved — RFQs created: P000xx"**,
   status **PO Created**. The **Create RFQs** button is now **hidden**: approval already created the RFQs.
   It only appears again if a yarn line still has something to buy (e.g. after you add a yarn line).
7. Smart button **Purchases** → open the RFQ (P000xx):
   **Vendor** Premier Yarn Traders · lines Cotton 104.80 kg × 3.10, Spandex 17.49 kg × 8.40 ·
   **Source Document** `GP/2026/00xx / S000xx / GFP/2026/00xx` · **Project** `S000xx - ABC USA`.
8. Click **Confirm Order** → smart button **Receipt** → open WH/IN/000xx.
9. Click the **Quality Checks** button in the header (next to *Validate*; the *Quality Checks* smart button at the top
   only lists the checks). A window **"Yarn receipt inspection : Cotton 30/1 Combed"** opens with the instruction and
   **1 / 2** at the right. Its buttons are **Validate · Next · Discard** (there is no *Pass* button for instruction
   checks): click **Validate** in the window — this passes the check and shows the second one, **Spandex 40D, 2 / 2** —
   and click **Validate** again. The window closes and the header **Quality Checks** button disappears — the receipt
   is **not received yet** (status still *Ready*). (*Next* skips a check without passing it; *Discard* closes the window.)
10. Now click **Validate** (a separate click). **Check:** status **Done**. If you press Validate while a check is still
    open, the Quality Checks window opens first; pass it and press **Validate** again.

**You must see:** back on the fabric plan, status **Yarn Received**; on the Garment Plan the strip shows
**Yarn Completed** and **Current Stage: Grey Fabric**.

> **Receipt Quality Control = 3 steps?** Steps 9–10 above are for the default *Check on the receipt (1 step)*. The
> other option (Settings → Garments → *Receipt Quality Control*) is standard Odoo **Receive, Quality Control, then
> Store**; installing or upgrading with it switches every warehouse to 3 steps and moves the receipt inspections to
> the Quality Control operation. Then:
> 9. On WH/IN/000xx there are **no** Quality Checks: click **Validate** → goods are in **WH/Input**.
> 10. Menu **Inventory → Operations → Transfers** (or **Inventory → Overview → Quality Control**) → WH/QC/000xx →
>     **Quality Checks** → **Validate** in the window for each check → the transfer's **Validate** → goods are in **WH/Quality Control**.
> 11. WH/STOR/000xx (*Storage*) → **Validate** → goods are in **WH/Stock**.
>
> The fabric plan says **Yarn Received** after step 9 (the purchase is received), but yarn can be sent to the knitter
> only after step 11. The same three transfers apply to the knitter receipt (Step 4) and the dye-mill receipt (Step 6).

---

### Step 3b — Weigh the bags and allocate the yarn (optional, client blueprint 11, 13, 14, 18)
> **Business purpose:** prove what the spinner delivered and what the knitter must give back. Yarn is the easiest
> material to lose and the hardest to prove afterwards.

1. **Garments → Configuration → Yarn Packaging → New**: *Cotton bag 100 lbs*, Yarn `Cotton 30/1 Combed`,
   Standard Weight `100`, Unit **lb**. **Check:** *Standard Weight (kg)* shows **45.36**.
2. Open the Yarn & Fabric plan → tab *Yarn Lines* → column **Packaging** → pick it.
   **Check:** *Bag Size* becomes 45.36 and the **Bags** count drops.
3. Header button **Bag Register** → green message *"Bag register ready"* → tab **Bag Register**: one row per bag with
   its standard weight. Type **Actual KG** on two bags, one a kilo short.
   **Check:** *Difference* is negative on that row, and the header *Bag Difference* shows the total claim.
4. Header button **Allocate Yarn** → a **GYA/2026/xxxx** opens with every yarn, *Allowed Wastage* **3.00 %** and
   *Expected Fabric*. Press **Issue to Knitter**.
5. When the knitter reports back, type **Actual Fabric**. **Check:** *Variance* and *Actual Wastage %* against the
   allowed 3 %.
6. Leftover yarn: Yarn & Fabric plan → **Yarn Return** → line with the yarn and the kilos → **Confirm** →
   **Create Transfer** → validate it in Inventory. **Check:** the plan shows *Yarn Returned*.

---

### Step 4 — Knit the grey fabric at the knitter (subcontracting)
> **Client spec** §9 p.7–8 (fabric BOM with yarn components) · §10 p.8 (subcontracted fabric MO: send yarn, receive grey
> fabric; track sent, expected, received, balance, vendor, dates, rejection/wastage).
> **Implemented as:** Start Knitting → fabric BOM + subcontracting PO to the knitter → standard resupply transfer and
> receipt; tracking group on the plan. Screenshots: `screenshots/Part3_Step4_Knitting/`.
> **Checked on new data:** 24 values matched (BOM 97.94 / 5.15, PO P00017 423.91 × 0.45, resupply 415.18 / 21.84 with
> the 0.01 kg backorder window, sent 437.01, received 423.91, balance 0, Current Stage Dyeing).
> **Business purpose:** The factory's yarn leaves the building but stays its property. Sent, expected, received and rejected kilos are the record that lets you pay the knitter correctly and claim what is short.

1. On the fabric plan click **Start Knitting** → a green message **"Knitting started"** names the purchase order to the
   knitter (or the in-house knitting order).
2. **Check:** the buttons **Generate Fabric BOM** and **Start Knitting** disappear (their job is done). Scroll down to
   section **KNITTING** (left, under *Subcontract Knitting* and *Knitter*): field **Fabric BOM** now shows
   `GFP/2026/00xx: [GDEMO-GREY-pique] Grey Pique 220 GSM`. Click it: *BoM Type* **Subcontracting**, *Subcontractors*
   Knit Line Mills, *Quantity* **100 kg**, components Cotton **97.94 kg**, Spandex **5.15 kg**
   (= yarn required ÷ fabric required × 100: 415.17 ÷ 423.91 × 100 and 21.85 ÷ 423.91 × 100).
   *Generate Fabric BOM* on its own only creates or refreshes this BOM (e.g. after you change the yarn lines);
   *Start Knitting* generates it too if it is missing, so you normally click only *Start Knitting*.
3. Smart button **Purchases** → open the new PO to **Knit Line Mills**: Grey Pique 220 GSM **423.91 kg × 0.45**.
4. Click **Confirm Order**. Two smart buttons appear: **Receipt** and **Resupply**.
5. **Resupply** → open WH/RES/000xx (operation *Resupply Subcontractor*): Cotton 415.18 kg, Spandex 21.84 kg →
   **Validate**.
   - If a window **Backorder creation** appears (a difference of 0.01 kg from rounding) → click **No Backorder**.
6. Back on the knitting PO → **Receipt** → WH/IN/000xx: Grey Pique 423.91 kg → **Quality Checks** → **Validate** in the window (*Grey fabric inspection*) → then the receipt's
   **Validate** → status **Done**. (3-step reception: Validate here, then pass the check on WH/QC/000xx and validate
   WH/STOR/000xx, as in the note after Step 3.)

**You must see** (fabric plan, group *Tracking*): **Yarn Sent to Knitter ≈ 437.01**, **Fabric Expected 423.91**,
**Fabric Received 423.91**, **Balance 0** → status **Fabric Ready** → click **Complete**.
Garment Plan: **Grey Fabric Completed**, **Current Stage: Dyeing**.

**Try the exception (optional):** on the receipt type **420** instead of 423.91 → **Validate** → **No Backorder** →
Balance 3.91 and status stays *Yarn Received* → type **Rejected 3.91** → status becomes **Fabric Ready**.

---

### Step 4b — Inspect the grey fabric roll by roll (client blueprint 21, 23, 24)
> **Business purpose:** fabric is bought and claimed roll by roll; GSM and width decide how many garments the fabric
> really makes, and a rejected roll must be stopped before dyeing.

1. **Garments → Configuration → Fabric Qualities → New**: *Single Jersey 180*, construction `30s single jersey`,
   GSM `180`, Width `60`, tolerances `5` and `1`. Put it on the grey fabric product (Inventory → Products).
2. Yarn & Fabric plan → header **Roll Register** → the rolls open, one per standard roll weight (Settings → Fabric Rolls).
3. On roll `001` type GSM `182`, Width `60.5`. **Check:** *Within Tolerance* stays ticked.
   On roll `002` type GSM `200`. **Check:** *Within Tolerance* is now empty.
4. Press **✓** on the rolls you accept and **✗** on roll `002` (or set *Result* by hand: Approved / Rejected).
   A roll left as **To Inspect** is neither — and dyeing will refuse to start until at least one roll is approved.
   **Check:** the plan shows *Rolls Approved* and *Rolls Rejected*, and the **Fabric Planning** report has the same
   two columns.
5. Try the dyeing plan's **Create Dye-Mill Order** before approving any roll: the module refuses and tells you to
   inspect the rolls first (client blueprint point 26).

---

### Step 5 — Record Time & Action actuals
> **Client spec** §13 p.10 (activities; Required Qty, Plan Per Day, Will Start, Will End, Actual Start, Actual End,
> status) · §14 p.11 (Will End in working days) · §15 p.11 (T&A report with delay days; Gantt).
> **Implemented as:** Time & Action list on the order project tasks, editable actuals, delay in calendar days, Gantt.
> Screenshots: `screenshots/Part3_Step5_Time_and_Action/`.
> **Checked on new data:** 7 values matched (Sep 14 → Sep 22, actual end Sep 24, delay 2, task closed, 13 → 12 open,
> Sewing Oct 22 → Oct 27 = 4 working days, T&A In Progress).
> **Business purpose:** The buyer judges the factory on the ship date. Actual dates against planned dates show which step lost the days, early enough to recover them.

*Time & Action* (T&A) is the order's schedule: 13 activities from Yarn Procurement to Dispatch, each with the
dates it **will** start and end (planned) and the dates it **actually** started and ended. Here you type the actuals.

1. Menu **Garments → Planning → Time & Action**. The list opens with two search facets:
   **Open** (hides finished activities) and **Garment Plan** (one folded row per order, e.g. `GP/2026/0013 (13)` —
   13 is the number of activities, not a quantity).
2. Click the row of **your** plan, e.g. **GP/2026/0013 (13)** → it unfolds into its 13 activities.
   (The plan number is on your Garment Plan form, top left.)
3. The first line is **Yarn Procurement**, e.g. Required Qty **437.02** (kg of yarn) · Will Start **Sep 14** ·
   Will End **Sep 22** · Actual columns empty.
   **Why "Not Started" although the yarn is already received?** A T&A activity's status comes only from the actual
   dates typed here (Actual Start → *In Progress*, Actual End → *Completed*, past Will End without Actual End →
   *Delayed*). Purchases and receipts do not fill them: T&A is the merchandiser's calendar for the buyer, and the
   stage strip on the Garment Plan is where the system shows real progress (*Yarn Completed*, *Grey Fabric Completed*).
4. The list is editable: click the **Actual Start** cell of that line and pick **Sep 14** (same as Will Start).
5. Click **Actual End** and pick **Sep 24** (Will End + 2 days, to simulate a late delivery).
6. Click **Actual Qty** and type `437.02`, then click outside the line (or press Enter) to save.

**You must see:** before it disappears, the line turns green with **Delay (days) 2** (24 − 22, calendar days) and
**T&A Status Completed** — entering Actual End closes the activity. Because the **Open** facet hides finished
activities, the line then **leaves the list** (the group now reads `GP/2026/0013 (12)`). Click the **×** on
**Open** to see it again. On the Garment Plan the strip shows **T&A In Progress**.

Other ways to look at the same activities: the Garment Plan form → tab **Time & Action**, or switch this menu's
view to **Gantt** (bars per activity; drag a bar to change its dates).

**Why late?** Delay counts against *Will End*; an activity still open after its Will End shows red as **Delayed**,
and the daily job adds a *T&A Delay* activity for the responsible person.

**Check the date maths:** *Sewing* has Required 1,000 and Plan per Day 250 → ⌈1,000 ÷ 250⌉ = **4 working days** from
its Will Start (weekends and public holidays skipped).

---

### Step 6 — Dye the fabric at the dye mill
> **Client spec** §17 p.12 (per colour required kg) · §18 p.13 (dye mill, deadline, colour lines) · §19 p.13–14
> (approved lab option per colour, kept on the transaction) · §20 p.14 (send fabric, receive dyed fabric; shortage,
> rejection, wastage) · §37 p.25–26 (Draft → Approved → Fabric Sent → Processing → Received → Completed).
> **Implemented as:** dyeing plan with lab dips, dye-mill subcontracting PO, resupply and receipt; tracking per colour.
> Screenshots: `screenshots/Part3_Step6_Dyeing/`.
> **Checked on new data:** 31 values matched (wrong-colour lab dip refused, P00018 195 kg × 1.25 per colour, buttons
> hidden, resupply 211.97 + 211.97, received 200 / 195, wastage 11.97 / 16.97, Current Stage Final BOM).
> **Business purpose:** Colour is where whole orders are rejected. The approved lab dip per colour prevents dyeing against the wrong standard, and the kilo tracking shows which mill wastes most.

1. Plan → tab **Dyeing** → open **GDP/2026/00xx**.
2. **Dye Mill** `ABC Dyeing` · **Dyeing Deadline** today + 30.
3. Tab **Colours & Fabrics**: line Black → **Approved Lab Dip** `LD-DEMO-BLACK`; line White → `LD-DEMO-WHITE`.
   (Try `LD-DEMO-WHITE` on the Black line: refused — wrong colour.)
4. Click **Approve** → **Create Dye-Mill Order** → a green message **"Dye-mill order created"** names the purchase
   order (P000xx to ABC Dyeing); the smart button **Purchases** shows **1**. The buttons *Create Dye-Mill Order* and
   *Generate Dyeing BOMs* disappear (every colour is ordered). The status stays **Approved** until the grey fabric
   is sent in step 6.
5. Smart button **Purchases** → PO to ABC Dyeing: *Dyed Pique 220 GSM (Black)* **195 kg × 1.25**, *(White)* **195 kg × 1.25** →
   **Confirm Order**.
6. **Resupply** → WH/RES/000xx: Grey Pique 211.97 kg + 211.97 kg → **Validate** → dyeing plan status **Fabric Sent**.
7. **Receipt** → WH/IN/000xx: set quantities **Black 200**, **White 195** → **Quality Checks** → **Validate** in the window for each colour → then the receipt's
   **Validate** → status **Done**. (3-step reception: then WH/QC/000xx → Quality Checks → Validate in the window → Validate, and WH/STOR/000xx → Validate.)

**You must see** (tab *Colours & Fabrics*):
| Colour | Required | Grey Sent | Received | Shortage | Wastage |
|---|---|---|---|---|---|
| Black | 195.00 | 211.97 | 200.00 | 0.00 | **11.97** |
| White | 195.00 | 211.97 | 195.00 | 0.00 | **16.97** |

Status **Received** → click **Complete**. Wastage = grey sent − received − rejected.
Garment Plan: **Dyeing Completed**, **Current Stage: Final BOM**.

---

### Step 7 — Final BOM, cost and release
> **Client spec** §27 p.18 (fabric, accessories, packing) · §28–§29 p.18–20 (button 3/pc, labels, carton 20 pcs;
> calculation properties) · §30 p.20 (hierarchy incl. production cost) · §31 p.20–21 (Material + Subcontracting +
> Manufacturing + Other = final cost) · §32 p.21 (MO uses the final approved BOM) · §37 p.25–26 (Draft → Submitted →
> Approved → MO Released). "Other Cost per Dozen" implements the *Other Costs* term of §31 (costing basis: 03 G-06).
> **Implemented as:** final BOM form generating a standard variant BOM, cost structure, release confirming the MOs.
> Screenshots: `screenshots/Part3_Step7_Final_BOM/`.
> **Checked on new data:** 34 values matched (BOM lines, 50 cartons, 30 cones, cost 1.45 + 0.44 + 0.00 + 0.40 = 2.29 /
> 27.48 per dozen, 6 MOs confirmed, Black M components 76 kg / 600 / 200 / 200 / 6 / 10, 4 work orders, Current Stage
> Cutting). Note: the plan's *Production* smart button counts 9 here because it also lists the 3 knitting and dyeing
> subcontract orders; the Final BOM tab *Production Orders* shows the 6 garment orders.
> **Business purpose:** The recipe and the cost per piece are fixed here, and production may only start once it is approved — so no line runs on an unapproved consumption or an unknown cost.

**What you are doing:** the *Final BOM* is the recipe of one garment style for this order — how much dyed fabric per
colour and size, and which buttons, labels and cartons — plus its cost. Stage plans created one Final BOM per garment
style of the order, in state **Draft**, still empty (no *Bill of Materials*, *Final Cost / pc* 0.00).

1. Open your order's Final BOM — either way works:
   - **Garments → Production → Final BOMs**: the list (filter *Not Released*) has one line per order. Click the line whose
     **Garment Plan** is **yours**, e.g. **GFB/2026/0012** · GP/2026/0013 · S00012 · Polo Shirt PS-101.
   - or the Garment Plan **GP/2026/0013** → tab **Final BOM** → click the line **GFB/2026/0012**.
2. On the form, right-hand group (costing fields): click **Other Cost per Dozen** and type `4.80`, then save
   (cloud icon next to the title, or Ctrl+S).
   - *Why:* costs that are not material, subcontracting or work-centre time — buyer testing, inspection fees,
     courier samples, export documents, agent commission — are known per dozen in garment costing. 4.80 per dozen
     = **0.40 per piece**, which appears as *Other Cost / pc* after Compute Cost (step 4).
   - Only users with **Garments Planning: Costing** see this group and the *Cost Structure* tab (the administrator has it).
3. Click **Generate BOM** → green message **"BOM generated"**; field *Bill of Materials* is now filled. **Check** tab *BOM Lines* (per 100 pieces):

   | Component | Qty | Applies to |
   |---|---|---|
   | Dyed Pique 220 GSM (Black) | 35 / 38 / 42 | Black + S / M / L |
   | Dyed Pique 220 GSM (White) | 35 / 38 / 42 | White + S / M / L |
   | Button 18L | 300 | all |
   | Main Label, Care Label, Polybag | 100 each | all |
   | Size Label S / M / L | 100 | S / M / L only |

   Tab *Order-level Components*: **Export Carton 5-ply 50**, **Sewing Thread 5000 m Cone 30**.
4. Click **Compute Cost** → green message **"Cost computed"** with the cost per piece and per dozen → **Material 1.45 · Subcontracting 0.44 · Manufacturing 0.00 · Other 0.40 ·
   Final Cost / pc 2.29 · / dozen 27.48**. Tab *Cost Structure* shows the levels garment → dyed fabric → grey → yarn,
   calculated for **one piece of the first variant (Black, S)**. Its column total is **1.89** = material 1.45 +
   subcontracting 0.44; *Other Cost / pc* **0.40** is not a row, so 1.89 + 0.40 = **2.29**. The operations show the
   work-centre hourly rates but **0.00** total, because no operation times are entered yet.
5. **Submit** → **Approve** → **Release Production** → confirm → green message **"Production released"** lists the
   confirmed production orders.

**You must see:** tab *Production Orders* all **Confirmed**; open *Polo Shirt PS-101 (Black, M)*: components
Dyed Pique **76 kg**, Button **600**, Main Label **200**, Size Label M **200**, Thread **6**, Carton **10**;
work orders Cutting, Sewing, Quality Check, Packing. Plan: **Final BOM Completed**, **Current Stage: Cutting**.

---

### Step 8 — Buy the trims
> **Client spec** §27 p.18 (accessories and packing in the final BOM) · §42 p.30 (accessories cost on the order's
> analytic account). Buying trims is standard Purchase; the module links the PO to the plan through the project.
> Screenshots: `screenshots/Part3_Step8_Buy_Trims/`. **Checked on new data (2026-09-15):** 9 values matched (project
> S00010 - ABC USA among 3 ABC USA projects, linked to GP/2026/0010 automatically, untaxed 205.50, receipt done and
> carrying the plan, PO under the plan's Purchases).
> **Business purpose:** Trims are small money that stops big money: a missing label halts a sewing line. Buying them against the order project keeps their cost on that order's profit.

**Business:** buttons, labels, thread and cartons are bought for the order.

**Why the Project field matters:** every confirmed sales order got its own **project**, named
*sales order number - customer* (for your order: **S00012 - ABC USA**). The project is the order's "cost bucket":
everything bought or produced with that project counts in the order's profit (plan → **Profitability**) and, since
19.0.1.3, a purchase with that project is also linked to the Garment Plan (it appears under the plan's **Purchases**
smart button). The dropdown lists the projects of **all** orders — S00001, S00006… also belong to ABC USA — so pick the
one with **your sales order number**. It is on the Garment Plan form (field *Sales Order*, e.g. S00012).

1. **Purchase → Orders → Requests for Quotation → New** → **Vendor**: type `Trims` and pick `Trims & Packaging Co`.
2. Tab **Other Information** (next to *Products*) → field **Project**: type `S00012` and pick **S00012 - ABC USA**.
   Do not pick another S000xx line: the cost would go to another customer order.
3. Lines: Button 18L `3000` · Main Label `1000` · Care Label `1000` · Polybag `1000` · Size Label S `200` ·
   Size Label M `400` · Size Label L `400` · Sewing Thread 5000 m Cone `30` · Export Carton 5-ply `50`.
   (These are the totals of the 6 production orders.)
4. **Confirm Order** → **Receipt** → **Validate**. Untaxed amount **205.50**.

---

### Step 9 — Cutting
> **Client spec** §23 p.16 (colour × size from the SO, actual cutting) · §24 p.16–17 (consumption per piece) · §25 p.17
> (excess and rejection separately) · §26 p.17–18 (opening, received, available, consumed, wastage, rejection, remaining).
> Screenshots: `screenshots/Part3_Step9_Cutting/`. **Checked on new data:** 18 values matched (Black M good 200 /
> excess 0 / 77.52 kg, reconciliation 0 + 395 − 390 − 2 − 1.52 = 1.48, 6 lines posted, Black M fabric 76 kg, scrap
> 1.52 kg done, Reconciled, Current Stage Production).
> **Business purpose:** Cutting is the real consumption of the most expensive material. Excess, rejection and remaining fabric are recorded separately so the loss is visible and the next order can use the leftover.

1. Plan → tab **Cutting** → open **GCP/2026/00xx** → **Approve**.
2. Tab *Colour x Size*: line **Black M** → **Actual Cut** `204`, **Rejected** `4`; every other line → **Actual Cut** = Required.
   As soon as an actual cut is saved the status moves from *Approved* to **Cutting Started**.
3. **Check** Black M: **Good 200**, **Excess 0**, **Fabric Consumed 77.52** (204 × 0.38) — *Fabric Consumed* is the last
   column, right of *KG per Piece*: scroll the table sideways.
4. **Cutting Wastage** `2`. Click **Complete Cutting**.
5. **Check** the reconciliation: Opening 0 + Received **395.00** = Available 395.00 − Consumed **390.00** −
   Wastage 2.00 − Rejection **1.52** = **Remaining 1.48 kg**.
6. Click **Post to Production Orders** → green message **"Posted to production"** (how many colour/size lines, which
   production orders) → **Reconcile**.

**You must see:** status **Reconciled**; a scrap of **1.52 kg** Dyed Pique (Black) against the Black M production order
(*Inventory → Operations → Scrap*).

---

### Step 9b — Send the panels to embroidery or printing (optional, client blueprint 36–39)
> **Business purpose:** panels outside the factory are where pieces quietly disappear; the count that leaves and the
> count that comes back must both be on a document the vendor signs.

1. Cutting plan → header **Register Cut Pieces** → tab **Cut Pieces**: bundles per colour and size, sitting in the
   **Cutting** location. Select a few → *Location* → move them, or use the bundle's own buttons.
2. **Garments → Embroidery / Printing → Embroidery / Printing Plans → New**: the Garment Plan, Process **Embroidery**, Vendor `Star Embroidery`,
   Deadline.
3. **Add Colours & Sizes** → set **Rate per Piece** `0.35` on every line → **Approve** → **Create Vendor Order**.
   **Check:** the purchase order carries the Garment Plan, the Sales Order and the order Project.
4. Type **Sent** on each line when the bundles leave; **Received** and **Rejected** when they come back, with the
   **Defects** and the **Quality** result.
   **Check:** the plan moves *Sent → In Process → Received*, *Balance* shows what is still at the vendor, and
   *Process Cost* is the money owed.
5. **PDF** prints the sheet that goes with the bundles.

---

### Step 10 — Produce
> **Client spec** §32 p.21 (main MO) · §33 p.21–22 (production → quality inspection → packing → FG by colour/size).
> Screenshots: `screenshots/Part3_Step10_Produce/`. **Checked on new data:** 9 values matched (6 orders done with the
> final inspection passed, consumed = expected for every component, no negative stock, Production and Finished Goods
> Completed, Current Stage Delivery).
> **Business purpose:** Production turns panels into finished garments per colour and size, with the final inspection recorded — the stock that the packing list and the shipment are built from.

For each of the 6 production orders (Plan → smart button **Production**):

1. Open it → **Check availability** → components **Available**.
   If it says **Not Available**, look at the component lines: the dyed fabric is normally reserved already, and the
   missing items are the trims — they are only in stock after Step 8 (Buy the trims) has been received.
   (Demo order GP/2026/0006 shows this: its fabric is reserved but its labels, polybags and cartons were never bought.)
2. **Quality Checks** → **Validate** in the window (*Final garment inspection*).
3. **Produce All**. If **Consumption Warning** appears → **Confirm**.

**You must see:** all 6 **Done**; Plan: **Production Completed**, **Finished Goods Completed**, **Current Stage: Delivery**.

#### 10b — The same work, done by the floor (work orders)

*Produce All* above is the office shortcut: it finishes the whole order in one click. A factory floor normally works
the other way, operation by operation. Releasing the final BOM created **four work orders per production order** —
**Cutting → Sewing → Quality Check → Packing** — on the four work centres the module installs.

| Screen | Menu | What you do there |
|---|---|---|
| **Work Centers Overview** | Manufacturing → Operations → Work Centers Overview | One card per work centre (Cutting, Sewing, Quality Check, Packing) with the work orders waiting: *To Launch*, and the load per week |
| **Work Orders list** | the **Work Orders** button on a card, or Manufacturing → Operations → Work Orders | Start, pause and finish each operation; filter by work centre or by order |
| **Shop Floor** (tablet view) | the small screen icon next to *Work Orders* | Full-screen view for operators: one card per job, big Start / Pause / Done buttons |
| **The production order** | Plan → Production → open one → tab *Work Orders* | The same four operations with their state and recorded time |

**Do it (optional):** Manufacturing → Operations → Work Centers Overview → card **Cutting** → **Work Orders** →
open one that is *Ready* → **Start** → **Done**. The operation turns *Finished*, the production order goes
*In Progress*, and the next operation (Sewing) becomes ready.

**Who may do this:** anybody with the **Garments Planning: User** role — it includes Manufacturing User and Quality
User — so operators do not need the planner or manager role. Verified on the demo database: user `garment.user`
started and finished a Cutting work order, and the production order moved to *In Progress* with 1 of 4 operations done.

**What is not ready yet (configuration, not a missing feature)**

| Item | Today | Consequence | Who sets it |
|---|---|---|---|
| Operation times on the BOM (minutes per 100 pieces for Cutting, Sewing, QC, Packing) | **0** | Work orders show no expected duration, so scheduling, capacity planning and the OEE figures mean nothing yet, and **labour cost stays 0.00** in the BOM cost | The factory, per style: Manufacturing → Products → Bills of Materials → the style's BOM → tab *Operations* |
| Work-centre hourly cost | **0** on a fresh install (the demo data sets 4.00 / 3.50 / 3.00 / 2.50 so costs are not zero on screen) | Labour cost per garment is 0 until entered | The factory: Manufacturing → Configuration → Work Centers |

Until those two numbers are entered, work orders still **work** — operators can start and finish them and the quality
check is recorded — but the system cannot say how long a job should take or what the labour costs.

---

### Step 10b — Pack the shipment and print the packing list (client blueprint 48–50)
> **Business purpose:** the bank pays against documents. Carton numbers, weights and CBM must agree with the invoice
> and the transport document, and the forwarder quotes freight on exactly these figures.

1. **Garments → Configuration → Carton Types → New**: *Export 5-ply*, 60 × 40 × 30 cm, empty weight `0.8`,
   pieces per carton `60`. **Check:** *CBM* shows **0.072**.
2. **Garments → Packing & Export → Packing Plans → New**: the Garment Plan, Default Carton *Export 5-ply* → **Number the Cartons**.
   **Check:** the cartons cover every piece of the order; *Pieces Packed* equals *Pieces Ordered* and *To Pack* is 0.
3. Tab **Cartons**: type *Weight per Garment (kg)* **0.20** and press **Estimate Weights** (or type **Net KG**
   on each carton by hand). **Check:** *Gross KG* = net + 0.8, and the header totals
   *Net Weight*, *Gross Weight* and *Total CBM*.
4. **Mark Packed** → **Packing List PDF**: carton numbers, contents, weights, dimensions and CBM with the totals.
5. Set **Delivery** to the order's outgoing transfer. **Check:** the delivery shows the packing list.

---

### Step 11 — Deliver (and see the control)
> **Client spec** §34 p.22 (each colour/size available, delivery reserves FG, only against produced goods unless an
> authorised user overrides).
> Screenshots: `screenshots/Part3_Step11_Deliver/`. **Checked on new data:** 7 values matched (6 lines reserved, 210
> blocked with the message, delivered 100/200/200/100/200/200, Delivery Completed, Current Stage Delivered, Close Plan).
> **Business purpose:** Shipping more than was produced makes the documents wrong and the bank can refuse payment; the control blocks it unless an authorised user decides otherwise.

1. Sales order → smart button **Delivery** → WH/OUT/000xx: all 6 lines reserved.
2. **Test the control:** set Black M quantity **210** → **Validate** →
   message *"Garments can only be delivered against produced quantities…"*. Set it back to **200**.
3. **Validate**.

**You must see:** delivery **Done**; order lines Delivered 100/200/200/100/200/200; Plan **Delivery Completed**,
**Current Stage: Delivered** → click **Close Plan**.

> **Closed by mistake?** A Planning Manager sees a **Reopen Plan** button on a closed (or cancelled) plan and the
> order continues where it stopped. Nothing is deleted when a plan is closed. The module refuses only when the
> sales order itself is cancelled, or when that order already has another open plan — then use **Re-plan** instead.

---

### Step 12 — Invoice and profit
> **Client spec** §42 p.29–33 (revenue and allocated costs per export order: Export Order Profit = Revenue − Total
> Allocated Costs).
> Screenshots: `screenshots/Part3_Step12_Invoice_and_Profit/`. **Checked on new data:** all figures of the table matched
> exactly (6,500.00; −1,355.56 = 471.80 + 190.76 + 487.50 + 205.50; −1,676.02; margin 3,468.42).
> **Business purpose:** The order is only finished when you know what it earned: invoice value against every cost booked on the same order project.

1. Sales order → **Create Invoice** → **Create Draft** → **Confirm**. Invoice total untaxed **6,500.00**.
2. Garment Plan → smart button **Profitability**.

**You must see** (panel *Profitability*):
| | Amount |
|---|---|
| Revenue — invoiced | 6,500.00 |
| Costs — purchase orders (yarn 471.80 + knitting 190.76 + dyeing 487.50 + trims 205.50) | −1,355.56 |
| Costs — manufacturing orders | −1,676.02 |
| **Margin** | **≈ 3,468.42** |

Your purchase and production figures depend on your free stock and vendor prices; the structure is the same.
The purchase costs appear in the **To Bill** column until the vendor bills are entered (Purchase → *Create Bill*);
they then move to **Billed**. Manufacturing costs are **Billed** as soon as the production orders are done.

**Done.** You have used Sales, Garments, Purchase, Inventory, Subcontracting, Quality, Manufacturing, Project and
Accounting on one order — all linked by the Garment Plan.

---

## Part 4 — Working with the module as a developer

> **Client spec** §41 p.28–29 (create and update standard Odoo documents rather than duplicate them) · §39 p.27–28 (every
> transaction keeps its source reference) — the rules in 4.5 enforce both.

### 4.1 Where things are

| Path | Contents |
|---|---|
| `models/garment_calc.py` | All formulas as pure functions (no ORM) — start here |
| `models/sale_order.py` | Confirm flow, plan/project/analytic creation |
| `models/garment_plan.py` | Plan, lines, statuses, stage generation, hub links, re-plan |
| `models/garment_fabric_plan.py` | Stage mixin (sequence, locks, approval), yarn & fabric plan |
| `models/garment_dyeing_plan.py`, `garment_cutting_plan.py`, `garment_final_bom.py` | The other stages; cost structure |
| `models/project_task.py` | T&A |
| `models/standard_documents.py` | Overrides of standard models: stock rule, MO, BOM, PO, picking, move |
| `models/garment_config.py`, `product.py`, `res_company.py` | Configuration models, product fields, setup |
| `models/garment_demo.py` | Demo wizard: the whole flow in code |
| `report/`, `views/`, `data/`, `security/` | Reports, UI, starting data, roles and ACLs |
| `tests/` | 71 tests; `tests/common.py` builds the 1,000-polo scenario |
| Design docs (workspace root) | 06 architecture decisions (AD-1…24), 07 implementation, 10 integration links |

### 4.2 Link fields to follow an order

| From | Field | To |
|---|---|---|
| sale.order | `garment_plan_id`, `project_id` | plan, project |
| mrp.production | `sale_line_id` (standard), `garment_plan_id`, `garment_plan_line_id`, `project_id` | order line, plan |
| purchase.order | `garment_plan_id`, `garment_stage`, `garment_fabric_plan_id`, `garment_dyeing_plan_id`, `project_id` | plan, stage plan |
| purchase.order.line | `garment_yarn_line_id`, `garment_dyeing_line_id` | the planning line it fulfils |
| stock.picking | `garment_plan_id`, `project_id` | plan |
| mrp.bom | `garment_plan_id`, `garment_bom_role` (skeleton / fabric / dyeing / final) | plan |
| project.project / project.task | `garment_plan_id`; task `is_tna_activity`, `tna_*` | plan |

### 4.3 Explore an order in the Odoo shell

```bash
cd odoo_19.0+e.20260626/odoo-19.0+e.20260626
../venv/bin/python -m odoo shell -c ../odoo.conf -d garment_demo --db_port=5433 --db-filter=garment_demo \
  --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,./odoo/addons"
```

```python
plan = env['garment.plan'].search([('name', '=', 'GP/2026/0007')])
plan.current_stage, plan.qty_pcs, plan.qty_dozen
plan.sale_order_id.order_line.mapped(lambda l: (l.product_id.display_name, l.product_uom_qty))
plan.production_ids.mapped(lambda p: (p.name, p.product_id.display_name, p.state))
plan.purchase_order_ids.mapped(lambda po: (po.name, po.garment_stage, po.partner_id.name))
plan.fabric_plan_ids.yarn_line_ids.mapped(lambda y: (y.product_id.name, y.required_kg, y.bags, y.procure_qty))
plan.dyeing_plan_ids.line_ids.mapped(lambda d: (d.colour_value_id.name, d.required_kg, d.qty_received, d.wastage_kg))
plan.final_bom_ids.cost_line_ids.mapped(lambda r: (r.level, r.name, r.total))
env['purchase.order'].search([('garment_plan_id', '=', plan.id)])._garment_subcontract_productions()
```

### 4.4 Run the tests for what you change

```bash
# one stage (fast), e.g. dyeing / stages
... -u dotbd_garment_planning --test-enable --test-tags /dotbd_garment_planning:TestStages --stop-after-init
# everything on a fresh database: see CLAUDE.md "Environment"
```

| You change | Run |
|---|---|
| a formula | `TestGarmentCalc` + `TestStages` |
| sales order / plan creation | `TestSoConfirm`, `TestSecurity` |
| yarn, knitting, dyeing, T&A | `TestStages`, `TestTwoFabrics` |
| final BOM, cutting, delivery, cost | `TestFinalBomDelivery` |
| reports / views | `TestReports`, `TestUi` (Chrome) |
| demo loader | `TestDemoWizard` |
| setup, roles, settings | `TestInstall`, `TestImportTemplates` |

### 4.5 Rules to keep when extending

1. **Create standard documents, never copies** — and pass them through `plan._garment_link_document()` so they get
   `garment_plan_id` and `project_id`.
2. **Formulas are configuration** — new percentages go into `garment.loss.formula` or a rule, not constants.
3. **Round up physical units only** (`garment_calc.units_needed`); use `round=False` in unit conversions for planning maths.
4. **No project on shared BOMs** (fabric/dyeing BOMs serve many orders).
5. **New stored field → bump the manifest version.**
6. **International** — no country, currency or tax in code.
7. Add a test with real numbers for every business rule; `tests/common.py` has the scenario.

---

### Troubleshooting

| Message | Business meaning | Fix |
|---|---|---|
| No fabric consumption is configured for … | The recipe of the garment is missing | Garment product → Garment tab → consumption |
| Dyed fabric … has no variant for colour … | Nobody set up that colour of fabric | Add the colour to the dyed fabric |
| Grey fabric … has no yarn composition | Unknown which yarns make the fabric | Grey fabric → Yarn Composition (100 %) |
| Approved lab dips are required for … | Buyer has not approved the colour | Approve the lab dip, select it |
| … wait for their final BOM | Production cannot start without the approved recipe | Release the final BOM |
| You still need to do the quality checks! | Inspection not done on goods received | Header button **Quality Checks** → **Validate** in the window for each check (Pass/Fail buttons appear only on pass-fail checks) |
| Garments can only be delivered against produced quantities | Shipping what was not made | Produce first or use a Delivery Override user |
| An active garment plan already exists … | The order is already planned | Re-plan the existing plan |

---

# Document 9 — Features

*Source: `addons/dotbd_garment_planning/FEATURES.md`*

## Garments Planning & Production — Features

Module `dotbd_garment_planning` · Odoo 19 Enterprise · version 19.0.3.2.0

A planning and control layer for knit garment manufacturers. A confirmed sales order drives eight planning
stages (yarn, knitting, dyeing, cutting, embroidery / printing, production, packing and export), and every stage creates or follows **standard Odoo documents** (purchase orders, subcontracting,
manufacturing orders, project tasks, transfers, BOMs). Nothing duplicates stock or costing, so valuation,
reservation, traceability and accounting stay standard.

How to use it step by step: [HOW_TO_USE.md](HOW_TO_USE.md).

**Two client documents are implemented:** the original *Garments Manufactring Planning Module.docx* (42 sections)
and the detailed blueprint *Detail Garmnets Development Project.docx* (84 points, 16 September 2026). The
point-by-point status of the second is `CLIENT_83_POINTS_STATUS.md`.

**Client references:** every section names the part of the client's document it implements as
**Client spec §N p.P** (section and page of the client's file `Garments Manufactring Planning Module.docx`, 33 pages;
full map in `01_CLIENT_REQUIREMENT_FLOW.md` §0).
Features the client did not ask for, and places where the module differs from the document, are listed in section 16.

---

### 1. At a glance

| Area | What you get |
|---|---|
| Sales order | Export fields, quantity in dozens, automatic plan, project, analytic account and draft production orders |
| Garment Plan | One control record per order with a 9-stage status strip, current stage, delay and links to every document |
| Stage 1: Yarn & grey fabric | Yarn requirement with yield and bags, stock check, RFQs per vendor, fabric BOM, knitting in-house or subcontracted |
| Stage 2: Time & Action | 13-activity template, working-day dates, forward or backward scheduling, delays, Gantt, daily delay alerts |
| Stage 3: Dyeing | Colour lines (Fabric 1, 2…), approved lab dips, dye-mill subcontracting, shortage, rejection, wastage |
| Stage 4: Cutting | Colour × size cutting, size-wise consumption, good / excess / rejected pieces, fabric reconciliation, posting |
| Stage 5: Final BOM | Fabric per colour and size, 8 accessory calculation methods, cartons per order, release of production |
| Costing | Multi-level cost per piece and dozen: material, subcontracting, labour, other; order profitability |
| Delivery | Reservation per colour and size, delivery limited to produced quantity, override role |
| Yarn accountability | Packaging master in LBS or kg, bag register with actual weights, yarn allocation to the knitter with expected output, yarn return |
| Roll and lot tracking | Roll register for grey and dyed fabric (weight, GSM, width, shrinkage, shade, defects, result), lot tracking with one setting |
| Stage 5b: Embroidery / printing | Optional stage: vendor order, pieces sent and received, rejection, rate, cost, quality |
| Packing & export | Packing plan, automatic carton numbering, weights and CBM, export packing list linked to the delivery |
| Rejected goods | Rework, downgrade, scrap or return to supplier, with the real stock documents and a signed decision |
| Analysis | Dashboard, production tracking per stage, wastage analysis (allowed against actual), vendor performance |
| Reports | 16 screen reports (list, pivot, export) and 17 PDF layouts |
| Setup | One installation installs the apps, switches on settings, creates data and roles; Excel import templates |
| Demo data | Wizard loading orders at every stage with configurable options |

---

### 2. Sales order integration

Client spec §3–§3.1 p.2–3 (order lines, dozens, delivery date) · §4 p.3–4 (automatic MO and plan, no duplicates) ·
§42 p.29–33 (export fields, analytic account) — SO-01…07.

- **Dozens** column on order lines and total dozens on the order; orders can also be entered in the *Dozens* unit.
- **Export tab**: export order flag, export country, export reference, cost centre, shipment/container and LC/contract references.
- On **Confirm**, for orders containing garment products:
  - **Garment Plan** created and linked (smart button on the order).
  - **One draft production order per colour and size**, each linked to its sales order line. They stay draft
    until the final BOM is released, so no components are reserved too early.
  - **Order project** created from the Time & Action template, with all activities dated.
  - **Analytic account** of the order: export orders named `EXPORT/<CUSTOMER>/<ORDER>` with the cost centre as code.
  - Delivery orders linked to the plan and project.
  - **Configuration check**: missing consumption, accessory rules, grey fabric or yarn composition is listed as a to-do on the plan.
- **Duplicate protection**: one active plan per sales order (database-enforced). Managers use *Re-plan* for a new revision.
- Cancelling the order cancels its plan; confirming again creates a new plan.

### 3. Garment Plan

Client spec §5 p.4–5 (plan links, five stages) · §35 p.23 (status dashboard) · §37 p.25–26 (approval, locking) ·
§39 p.27–28 (traceability) — PLN-01…06.

- **Stage strip**: Yarn, Grey Fabric, T&A, Dyeing, Final BOM, Cutting, Production, Finished Goods, Delivery,
  each *Not Started / In Progress / Completed*, calculated from the stage plans and standard documents.
- **Current stage**: the first unfinished stage ("where is the order pending"); stages the order does not use are skipped.
- Quantities: pieces, dozens, cut, produced and delivered per colour and size.
- Planned and actual completion date, **delay days**.
- Tabs for every stage; smart buttons for sales order, production orders, purchases, transfers, T&A tasks,
  order project and **Profitability**.
- **Generate Stage Plans** creates the dyeing, yarn & fabric and cutting plans and the final BOM from configuration.
- **Reschedule T&A**, **Re-plan** (new revision, documents move with it), **Close Plan**, **Cancel**.
- Views: list, **Order Status kanban by current stage**, form, **Gantt** by customer.
- Chatter and activities on every plan.

### 4. Stage 1 — Yarn & grey fabric

Client spec §6 p.5 (header fields) · §7 p.5–6 (yarn lines, Required KG, bags, configurable yield) · §8 p.6–7
(stock check, automatic PO) · §9 p.7–8 (fabric BOM) · §10 p.8 (subcontracting and tracking) — YRN-01…08.

- One plan per grey fabric of the order, with planning, yarn procurement, deadline, fabric production and completion dates.
- **Yarn lines** from the grey fabric's yarn composition: count, content, share %, **yield %**, KG/DZN, Qty DZN,
  **Required KG = KG/DZN × DZN ÷ yield**, **bags always rounded up** (per-yarn bag or cone size).
- Fabric requirement grossed up by the **dyeing loss**, yarn grossed up by the **knitting loss** (configurable loss formulas).
- **Check Stock**: free stock per yarn; procurement quantity = required − free stock.
- **Approval workflow**: Draft → Submitted → Approved → PO Created → Yarn Received → Fabric Ready → Completed.
  Status moves automatically from receipts.
- **RFQs per vendor** on approval (or by button), with plan, sales order and fabric plan references and the order
  project; option to confirm them as purchase orders straight away.
- **Fabric BOM** (per 100 kg): yarn components with share and knitting loss, normal or **subcontract** type.
- **Knitting**: in-house knitting production order, or a **subcontract purchase order to the knitter**. Confirming
  it creates the subcontracting order and the transfer that sends yarn to the knitter.
- **Tracking**: yarn sent, fabric expected, received, rejected, wastage, balance, dispatch date, expected return, actual receipt.
- Quantities locked after approval except for Planning Managers.

### 5. Stage 2 — Time & Action

Client spec §12 p.9–10 (project per sales order) · §13 p.10 (13 activities, task fields) · §14 p.11 (Will End from
quantity ÷ plan per day, working days, holidays) · §15 p.11 (T&A report, Gantt) — TNA-01…05.

- Standard project template with **13 activities**: Yarn Procurement, Knitting, Grey Fabric Inspection, Dyeing,
  Dyed Fabric Inspection, Cutting, Sewing, Embroidery, Printing, Finishing, Packing, Final Inspection, Dispatch.
- Per activity: quantity source (pieces, dozens, yarn / grey / dyed kg, manual), start offset, plan per day,
  duration, department, responsible, required quantity.
- **Will End = Will Start + ⌈required ÷ plan per day⌉ working days**, using the company working schedule and public holidays.
- **Forward** scheduling from the order date or **backward** from the delivery date (warning when the start is already past).
- Actual start, actual end, actual quantity, **delay days**, status (Not Started / In Progress / Completed / Delayed).
- **Gantt**: standard Enterprise task Gantt; dragging an activity moves its T&A dates.
- **Daily delay activities** for late activities (no duplicates).

### 6. Stage 3 — Dyeing

Client spec §16–§17 p.12 (process, kg per colour) · §18 p.13 (fields, Fabric 1 / Fabric 2) · §19 p.13–14 (approved
lab option) · §20 p.14 (subcontracting, tracking) · §21 p.15 (dyeing and vendor reports) — DYE-01…08.

- Lines per **colour and dyed fabric** (Fabric 1, Fabric 2… for garments with several fabrics), Qty DZN,
  KG/DZN, **Required KG**, grey fabric required including the dyeing loss.
- **Approved lab dip per colour** (register with approve / reject; only approved dips of the same colour are accepted).
- Workflow: Draft → Approved → Fabric Sent → Processing → Received → Completed (automatic from transfers).
- **Dyeing BOMs** per colour variant (subcontract, grey fabric per 100 kg dyed incl. loss) and **one purchase
  order to the dye mill**; confirming sends the grey fabric.
- Tracking per colour: sent, expected, received, rejected, **shortage**, **dyeing wastage**, send date, expected
  and actual receipt, delay.
- **Dye-mill vendor analysis**: orders, KG sent, received, rejection, wastage, pending, average completion days.

### 7. Stage 4 — Cutting

Client spec §22 p.15–16 (process) · §23 p.16 (colour × size from the sales order) · §24 p.16–17 (size-wise
consumption) · §25 p.17 (excess and rejection separately) · §26 p.17–18 (reconciliation) — CUT-01…05.

- Lines per **colour × size** with order quantity, planned cut (incl. cutting allowance) and kg per piece
  (sum of all fabrics of the size).
- Record **actual cut** and **rejected** pieces (Garment Users may record).
- **Good = cut − rejected, excess = good − required, short = required − good**; fabric consumed = cut × kg/pc.
- **Reconciliation**: opening + received = available; available − consumed − wastage − rejection = remaining.
- Workflow: Draft → Approved → Cutting Started → Cutting Completed → Reconciled.
- **Post to Production Orders**: good pieces' fabric becomes the consumption on each production order; rejected
  pieces' fabric is scrapped against it. Posted lines are locked.

### 8. Stage 5 — Final BOM, release and production

Client spec §27 p.18 (fabric, accessories, packing) · §28 p.18–19 (consumption by variant) · §29 p.19–20 (calculation
properties) · §30 p.20 (hierarchy) · §32 p.21 (main MO with the approved BOM) · §33 p.21–22 (production, QC,
packing, FG per colour/size) — BOM-01…04, MO-01…03.

- **Generate BOM** (per 100 pieces) for the garment style:
  - dyed fabric lines per colour (and per size when consumption is size-specific), cutting allowance included
  - accessory and packing lines limited to colours or sizes where set
  - operations Cutting, Sewing, Quality Check, Packing on the garment work centres
- **8 accessory calculation methods**: per piece, per dozen, percentage, fixed, per colour, per size, per order,
  consumption-based; pieces per pack and round-up (cartons, thread cones).
- **Order-level components**: non-linear quantities (cartons, fixed items) calculated for the whole order and split
  over the production orders in whole units.
- Workflow: Draft → Submitted → Approved → **MO Released**: draft production orders take the BOM and are confirmed.
- Production in standard Manufacturing with work orders and the **final garment quality check**; finished
  goods per colour and size.

### 8b. Yarn accountability

Client blueprint points 9, 11, 13, 14, 18.

- **Yarn Packaging master**: standard bag or carton with its weight in **LBS**, kg or grams; the kilo weight
  becomes the bag size of the yarn line, so the bag count is right whatever unit the spinner quotes in.
- **Allowed wastage % per yarn line**, taken from the knitting wastage rule, with *Required + Wastage*.
- **Yarn Bag Register**: one row per expected bag — bag number, lot, spinner, standard weight, actual weight,
  the difference in kg and in %. The difference is what the buyer claims from the spinner, and it prints as a PDF.
- **Yarn Allocation (GYA)**: yarn issued to a knitter with the allowed wastage, the **expected fabric** it must
  give back, the actual output and the variance per yarn.
- **Yarn Return (GYR)**: leftover, excess or bad yarn coming back, with the reason, the lots and the bags;
  one button creates the real incoming transfer from the knitter's location.

### 8c. Roll and lot tracking

Client blueprint points 12, 20, 23, 24, 30, 79.

- **Fabric Roll Register** per plan and stage: roll number, lot, mill, net kg, length, **GSM, width, shrinkage,
  shade, lab dip**, defects and the result (Approved / Hold / Rejected).
- The **Fabric Quality master** (construction, composition, count, GSM, width and tolerances) decides whether a
  measured roll is *within tolerance*; out-of-tolerance rolls are flagged on the list.
- **Purchase order lines** for fabric carry fabric quality, construction, yarn count, GSM and width, so the mill
  reads the specification from the order itself.
- **Lot / batch tracking** for yarn, grey and dyed fabric is switched on with one setting, so a garment traces
  back to the yarn it was made from.
- Dyeing is **blocked while no grey roll is approved**, and the rejected and uninspected rolls are noted on the
  dyeing plan.

### 8d. Cutting detail

Client blueprint points 33, 34, 35, 51, 78.

- **Cutting Marker**: lay length, marker width, layers (plies), efficiency and the **size ratio**; pieces per
  layer, pieces cut and kg per piece are computed.
- **Cut piece bundles**: bundle number per colour and size, pieces, and the **stock location** they sit in;
  one button moves them to embroidery or to sewing.
- **Fabric issued, consumed, wastage, rejection, returned** and the issue variance, beside the **allowed** wastage
  of the cutting rule.
- **Stage locations** created at install: Cutting, Embroidery / Printing, Sewing, Finishing, Packing, Leftover,
  Waste — plus Rejected.

### 8e. Stage 5b — Embroidery / printing (optional)

Client blueprint points 36–39.

- A plan per order and process (**embroidery, printing, washing**), with the process type master and the vendor.
- Colour × size lines with planned, sent, received, rejected and balance pieces, **rate per piece** and cost.
- One button creates the **vendor purchase order**, carrying the garment plan, the sales order and the order
  project, so the cost lands in order profitability.
- Quality result and defects per line; the stage prints as a PDF and appears in the order's stage strip.
- Entirely optional: an order that is not embroidered simply has no such plan.

### 8f. Packing and export

Client blueprint points 48, 49, 50.

- **Packing Plan (PL)** per order with the carton type; **Number the Cartons** fills carton after carton from the
  order quantity, colour by colour and size by size.
- Per carton: contents, pieces, net weight, the empty carton weight, gross weight, dimensions and **CBM**.
- **Estimate Weights**: one *Weight per Garment (kg)* on the plan (or the weight on the product variant) fills
  the net weight of every carton not yet weighed — pieces × weight. A carton weighed on the real scale is
  never overwritten, and gross follows as net + the empty carton.
- **Export Packing List PDF**: carton number, shipping mark, contents, pieces, net and gross weight, dimensions
  and CBM, with the totals customs and the forwarder ask for.
- The packing list is linked to the **delivery**, and the delivery shows it.

### 8g. Rejected goods

Client blueprint points 52, 53.

- A rejection is not an end state: **Rework, Downgrade, Scrap or Return to supplier**, and the decision is signed
  and dated.
- **Scrap** validates a standard stock scrap, so the loss leaves stock and the accounts; **Return** creates the
  delivery back to the supplier; **Downgrade** moves the goods to the leftover location.
- Defects, lot, roll, stage and supplier are recorded, so the same fault can be counted per mill and per month.
- **Nine quality checkpoints** are created at install: yarn, grey fabric and dyed fabric receipts, cutting,
  embroidery, printing, sewing, final garment and packing.

### 9. Costing and profitability

Client spec §30 p.20 (production cost branch) · §31 p.20–21 (multi-level BOM cost report, final cost formula) ·
§42 p.29–33 (export order profitability) — BOM-05, SO-05.

- **Cost structure** on the final BOM: multi-level explosion garment → dyed fabric → grey fabric → yarn, with
  subcontracting charges (dye mill, knitter), labour from work-centre hourly costs, accessories and packing.
- Totals per piece and per dozen: **material + subcontracting + manufacturing + other = final cost**.
- Link to the standard BoM Overview; MO cost analysis from Manufacturing (Enterprise).
- **Profitability**: every purchase, subcontract, transfer and production order of the plan carries the order
  project, so the standard project dashboard shows revenue and costs per order.

### 10. Delivery control

Client spec §34 p.22 (availability per colour/size, automatic reservation, authorised override) — DEL-01, DEL-02.

- Deliveries reserve finished goods per colour and size (standard make-to-order links).
- **Delivery above produced quantity is blocked** per sales order line, with a clear message.
- **Delivery Override** role may validate anyway; the control can be switched off per company.

### 11. Quality

Client spec §13 p.10 (Grey Fabric / Fabric / Final Inspection activities) · §33 p.21–22 (quality inspection before
packing). The receipt inspections and the Receipt Quality Control option go beyond the document (section 16).

- Quality points created at install: **yarn receipt**, **grey fabric receipt**, **dyed fabric receipt** and
  **final garment inspection**, failed goods to the **Rejected** location.
- **Receipt Quality Control** setting: *Check on the receipt (1 step)* (default) or standard Odoo
  **Receive, Quality Control, then Store (3 steps)**. With 3 steps, install/upgrade switches every warehouse to
  3-step reception and the receipt inspections move to the Quality Control operation; switching back restores 1 step.
  A warehouse set to 3 steps by hand in Inventory also gets its inspections moved.

### 12. Reports

Client spec §36 p.23–25 (8 key reports) · §11 p.8–9 (Fabric Planning, Yarn Requirement, Yarn Procurement) ·
§15 p.11 (Project Plan / T&A) · §21 p.15 (Dyeing Planning, Dyeing Vendor) · §31 p.20–21 (BOM cost) — RPT-1…8, YRN-09, DYE-08.

| Report | Screen | PDF |
|---|---|---|
| Garment Production Planning | list, pivot | ✓ |
| Yarn Requirement | list, pivot | ✓ |
| Yarn Procurement | list, pivot | ✓ |
| Fabric Planning | list | ✓ |
| Time & Action | list, Gantt | ✓ |
| Dyeing | list | ✓ |
| Dye-Mill Vendor Analysis | pivot, list | ✓ |
| Cutting (with reconciliation) | list, pivot | ✓ |
| BOM Cost | pivot, list | ✓ |
| Order Status | kanban, list | ✓ (summary and per-plan detail) |

Every list exports to Excel.

**How users get the PDF:** every garment document has a **PDF button** in its header (the Garment Plan has
*Plan PDF* and *T&A PDF*). Or open a document (plan, yarn & fabric plan, dyeing plan, cutting plan, final BOM) and
use **Print**, or open a report menu, switch to the list view, tick the rows and use **Print**. Each of the ten
report menus has its own Print entry, including the ones that list detail lines (dyeing colours, cutting
colour × size, cost lines, T&A activities, yarn purchase lines).

#### Analysis screens added for the detailed blueprint

| Report | What it answers | Points |
|---|---|---|
| **Dashboard** (Garments → Dashboard) | Which orders are running and what stage each is waiting in | 58, 59 |
| **Production Tracking** | One row per order **and per stage**: status, current stage, planned and actual dates, delay | 61 |
| **Wastage Analysis** | Allowed % and kg against the actual wastage, with the variance, per knitting, dyeing and cutting document and per vendor | 62, 28, 17 |
| **Vendor Performance** | Ordered, received, pending, lead time, days late and on-time count per vendor and stage | 63 |
| **Embroidery / Printing** | Pieces sent, received, rejected, balance and cost per colour and size | 39, 60F |
| **Cartons** | Every carton of every shipment with weights and CBM | 49 |

Each of them prints as a PDF from its own Print menu.

### 13. Security

Client spec §4 p.4 ("unless specifically authorized") · §34 p.22 (authorised delivery override) · §37 p.25–26 (no changes
after production starts without authorisation). The role names are our design (03 G-08).

| Role | Can do |
|---|---|
| Garments Planning: **User** | read plans and reports, sales orders, T&A actuals, cutting actuals, lab dips; working access to Sales, Purchase, Inventory, Manufacturing, Project, Quality |
| **Planner** | prepare and submit stage plans, generate RFQs, BOMs, knitting and dyeing orders, post cutting |
| **Planning Manager** | approve, release production, re-plan, change locked data, settings, demo data |
| **Garment Costing** (the client's *Garments Accountant*) | cost structure, BOM Cost report, profitability |
| **Delivery Override** | validate deliveries above produced quantity |

Per-stage roles added for the detailed blueprint (point 69), each on top of User or Planner:
**Yarn Procurement User**, **Fabric Manager**, **Dyeing Manager**, **Cutting Manager**, **Embroidery Manager**,
**Production Manager**, **Quality Manager**, **Packing Manager** and **Garments Administrator** — thirteen roles
in all, matching the client's list.

**Audit trail** (point 71): every document tracks its changes in the chatter and carries **Approved by**,
**Approved on** and a **Reason for the last change**; a rejection records who decided, what was decided and when.

Multi-company record rules on every garment model.

### 14. Installation and configuration

Client spec §38 p.26–27 (master data: products, attributes, production configuration, vendors) · §41 p.28–29 (planning
layer over standard Sales, Purchase, Inventory, MRP, Project, Subcontracting) — MST-01.

- **One module installs everything**: Sales, Purchase, Inventory, Manufacturing, Subcontracting, Project (Enterprise),
  Quality, Accounting and their links.
- Switched on automatically: variants, units of measure, lots, multi-step routes, storage locations, work orders,
  analytic accounting; make-to-order route; subcontractor resupply per warehouse; **Dozens** unit.
- Created: Colour, Size and Style attributes; product categories; fabric types; work centres; T&A template;
  Rejected location; quality points; sequences; delay activity type and daily job.
- **Settings → Garments**: colour/size attributes, T&A template and scheduling mode, loss formula, bag size,
  RFQs on approval and auto-confirm, delivery control, rejected location, export analytic prefix, re-apply setup, demo data.
- **8 Excel import templates** (attributes, materials, garments, yarn composition, consumption, accessory rules,
  lab dips, loss formulas) offered in the standard Import dialog.
- Setup is idempotent and re-applied on every upgrade.
- **International**: no country, currency or tax built in.

### 15. Demo data wizard

*Garments → Configuration → Load Demo Data* (or Settings → Garments → Demo Data), Planning Managers, test databases.

| Option | Effect |
|---|---|
| Number of orders (1–30) | Sales orders created in this load |
| Order progress | **Spread over all stages** (confirmed → delivered) or **all orders to one stage** |
| Garment styles | Polo (pique, S–L), T-shirt (single jersey, S–XL), Hoodie (fleece + rib collar, M–XL) |
| Colours per order, pieces per colour and size | Order size; middle sizes get double quantity, second colour 1.5× |
| Knitting | subcontracted, in-house, or alternating |
| Export orders | export fields and EXPORT analytic accounts (one local customer stays domestic) |
| Rejections and wastage | realistic knitting, dyeing and cutting rejections |
| Late orders | every third order is back-dated so T&A activities are late and delay activities appear |
| Demo loss % and work-centre costs | knitting 3 %, dyeing 8 %, hourly costs, when still 0 |
| Demo users per role | `garment.user`, `garment.planner`, `garment.manager`, `garment.costing`, `garment.override` (password `demo`) |

Master data (5 customers, 5 vendors, 4 yarns, 4 grey and 4 dyed fabrics in 4 colours, trims, 3 styles, lab dips)
is created once and reused. Each load adds new orders and takes them through purchases, receipts with quality
checks, subcontracting, dyeing, BOM release, cutting, production and delivery.

Not in the client document: added for training and acceptance testing (section 16).

### 16. Traceability to the client document

#### Every client section and where it is implemented

| Client spec | Topic | Features section | Requirement IDs |
|---|---|---|---|
| §1–§2 p.1–2 | Purpose, overall flow | 1 | scope |
| §3–§4 p.2–4 | Sales order, automatic MO and plan | 2 | SO-01…03, SO-06, SO-07 |
| §5 p.4–5 | Garments Planning record, five stages | 3 | PLN-01, PLN-02 |
| §6–§10 p.5–8 | Yarn / grey fabric, yarn PO, fabric BOM, knitting subcontracting | 4 | YRN-01…08 |
| §11 p.8–9 | Stage 1 reports | 12 | YRN-09 |
| §12–§15 p.9–11 | Time & Action, dates, report, Gantt | 5, 12 | TNA-01…05 |
| §16–§21 p.12–15 | Dyeing, lab dips, subcontracting, reports | 6, 12 | DYE-01…08 |
| §22–§26 p.15–18 | Cutting, consumption, excess/rejection, reconciliation | 7 | CUT-01…05 |
| §27–§30 p.18–20 | Final BOM, accessories, calculation methods, hierarchy | 8 | BOM-01…04 |
| §31 p.20–21 | BOM cost report | 9, 12 | BOM-05 |
| §32–§33 p.21–22 | Main MO, production completion | 8, 11 | MO-01…03 |
| §34 p.22 | Delivery logic and control | 10 | DEL-01, DEL-02 |
| §35 p.23 | End-to-end status | 3 | PLN-03 |
| §36 p.23–25 | Key reports | 12 | RPT-1…8 |
| §37 p.25–26 | Approval workflow | 3, 4, 6, 7, 8, 13 | PLN-04, PLN-05 |
| §38 p.26–27 | Master data | 14 | MST-01 |
| §39 p.27–28 | Business controls, traceability | 3 | PLN-06 |
| §40–§41 p.28–29 | Architecture, standard documents principle | 1, 14 | 06_ARCHITECTURE |
| §42 p.29–33 | Analytic account, export fields, profitability | 2, 9 | SO-04, SO-05 |

#### Beyond the client document (added)

| Feature | Why |
|---|---|
| Demo data wizard (15) | Training and acceptance testing without typing orders |
| 8 Excel import templates (14) | Master data load (03 G-13) |
| Backward T&A scheduling from the delivery date, daily delay activities (5) | Spec §14 describes forward dates only (03 G-10) |
| Receipt inspections on yarn, grey and dyed fabric; Receipt Quality Control option 1 or 3 steps (11) | Spec §33 names only the garment inspection (03 G-11); user request 2026-09-15 |
| Re-plan with revisions (3) | "Unless specifically authorized" in §4 p.4 does not say what happens to existing documents (03 G-17) |
| Delivery control switch per company (10) | Lets a client run without the §34 control |
| Notifications and hidden buttons after each action | Usability: users must see that a button worked |

#### Where the module differs from, or interprets, the document

| Client spec | Document says | Module does | Reference |
|---|---|---|---|
| §7 p.6, §17 p.12 | Required KG = KG/DZN × Qty DZN, example 2.50 KG/DZN | KG/DZN derived from size-wise consumption (§24 p.16–17), grossed up by dyeing and knitting loss; yield % applied | 03 G-01, G-02 |
| §25 p.17 | Cut 1,020, good 1,000, excess 20, rejected 5 | Good = cut − rejected; excess = good − required | 03 G-19 |
| §34 p.22 | "Manufactured Quantity ≤ Available Production Quantity" | Delivered ≤ produced per sales order line | 03 G-09 |
| §37 p.25–26 | Generic Draft → **Prepared** → Submitted → … | Stage-specific workflows as in the document's examples; no separate *Prepared* state | 01 §5 |
| §42 p.33 | Optional analytic plan with several dimensions | One analytic account per order (`EXPORT/<CUSTOMER>/<ORDER>`); dimensions deferred | 03 G-15, AD-11 |
| §4 p.3–4 | Main MO created on confirmation | One draft MO per colour/size, confirmed only when the final BOM is released (§32 p.21 "use the final approved BOM") | AD-4a |

---

# Document 10 — Detail Garments Development Project: point-by-point status

*Source: `CLIENT_83_POINTS_STATUS.md`*

## Detail Garments Development Project — point-by-point status

| | |
|---|---|
| Document checked | *Detail Garmnets Development Project.docx*, received 16 September 2026 |
| Checked against | module `dotbd_garment_planning` 19.0.3.2.0 on a live database (models, screens, reports, 126 automated tests) |
| Prepared by | Rafiur Rahman Rafit · +8801558255612 |
| Date | 16 September 2026 |

### Summary

| Status | Points | Share |
|---|---|---|
| ✅ **Done** — working today, demonstrable | **84** | 100 % |
| 🟡 Partial | 0 | — |
| ❌ Not built | 0 | — |
| **Total points** | **84** | |

Every point of this document is built and covered by automated tests. The first requirement document
(*Garments Manufactring Planning Module.docx*, 42 sections) remains fully implemented as well.

### What was added for this document

| # | Area | Points | What it now does |
|---|---|---|---|
| 1 | **Yarn accountability** | 9, 11, 13, 14, 18 | Yarn packaging master (LBS), bag register with actual weights and the difference claimed from the spinner, yarn allocation with expected output, yarn return with a real transfer |
| 2 | **Roll and lot tracking** | 12, 20, 23, 24, 30, 79 | Roll register for grey and dyed fabric with weight, GSM, width, shrinkage, shade and defects; tolerances from the fabric quality master; lot tracking switched on with one setting |
| 3 | **Cutting detail** | 33, 34, 35, 51, 78 | Marker with lay length, layers and size ratio; cut piece bundles in their own stock locations; fabric issued, returned and the variance |
| 4 | **Embroidery / printing stage** | 36–39 | Optional stage with vendor order, pieces sent and received, rejection, rate, cost, quality and a PDF |
| 5 | **Packing & export** | 48–50 | Packing plan, automatic carton numbering, weights and CBM, export packing list PDF linked to the delivery |
| 6 | **Rejected goods** | 52, 53 | Rework, downgrade, scrap or return, with the real stock documents; nine quality checkpoints |
| 7 | **Analysis** | 58, 59, 61, 62, 63 | Dashboard, production tracking per stage, wastage analysis (allowed against actual) and vendor performance |
| 8 | **Masters, roles, audit** | 5, 42, 54, 66, 67, 69, 71 | Styles, seasons, brands, fabric qualities, defects, carton types, process types, wastage rules per vendor and date, thirteen roles, approved-by and change reason |
| 9 | **Structure** | 2, 6, 7, 56, 57, 84 | Menus per stage, quantities per stage on the variant matrix, the ten stage statuses, task dependencies and the client's task status list |

### Point by point

| # | Point | Status | Where it is in the system / what is missing |
|---|---|---|---|
| 1 | Overall architecture: one central Garment Plan linking everything | ✅ Done | `garment.plan`; every PO, transfer, MO, task and delivery carries Garment Plan + Sales Order + Project |
| 2 | Main menu structure (per-stage menus, dashboard) | ✅ Done | Garments → Dashboard, Planning, Yarn, Knitting, Dyeing, Cutting, Embroidery / Printing, Production, Quality, Packing & Export, Reporting, Configuration |
| 3 | Core data model on standard Sales Order + variants | ✅ Done | Standard `sale.order` with colour × size variants |
| 4 | Create Garment Plan from confirmed Sales Order | ✅ Done | Created automatically on Confirm, with variants copied |
| 5 | Garment Plan header fields | ✅ Done | Number, SO, customer, dates, quantity, project, status plus Style, Season, Brand, Production Manager and Customer PO |
| 6 | Variant planning matrix (colour × size quantities per stage) | ✅ Done | Plan lines: ordered, cut, embroidered / printed, produced, packed, delivered and balance per colour and size |
| 7 | Ten stage statuses (Not started … Cancelled) | ✅ Done | The ten statuses of the document (Not Started, Planning, Waiting, In Progress, Partially Completed, Quality Inspection, Quality Passed, Quality Failed, Completed, Cancelled); the module computes Not Started, Planning, Waiting, In Progress, Partially Completed and Completed from the stage documents |
| 8 | Yarn requirement calculated from fabric requirement | ✅ Done | Backward calculation with configurable losses |
| 9 | Separate Yarn Requirement document with allowed wastage % | ✅ Done | Yarn requirement lines carry the allowed wastage % of the knitting rule and Required + Wastage, and print as the Yarn Requirement PDF of the numbered Yarn & Fabric Plan |
| 10 | Create Purchase Order from yarn requirement | ✅ Done | Approval creates the RFQ with all references |
| 11 | Yarn weight in LBS, bag as configurable packaging | ✅ Done | Yarn Packaging master (Configuration → Yarn Packaging): standard weight in LBS, kg or grams; the kg weight becomes the bag size and the bag count |
| 12 | Yarn receipt → weight → lot → quality check | ✅ Done | Receipt, weight, quality check; lot / batch tracking for yarn and fabric is switched on with one setting (Settings → Track Yarn and Fabric by Lot) |
| 13 | Yarn Bag Register (bag no, standard vs actual lbs) | ✅ Done | Yarn Bag Register: bag number, lot, spinner, standard weight, actual weight, difference in kg and %, with a PDF |
| 14 | Yarn allocation to knitting with expected output | ✅ Done | Yarn Allocation document (GYA): yarn issued to the knitter, allowed wastage from the rule, expected fabric, actual fabric and variance, with a PDF |
| 15 | Knitting as standard subcontracting | ✅ Done | PO → resupply → grey fabric receipt |
| 16 | Knitting BoM with process loss | ✅ Done | Fabric BOM per 100 kg with the knitting loss |
| 17 | Knitting production report (expected vs actual waste, variance) | ✅ Done | Allocation variance per yarn plus the Wastage Analysis report: allowed % against actual, per process, vendor and order |
| 18 | Yarn return from subcontractor | ✅ Done | Yarn Return document (GYR): reason, yarn, lot, bags; creates the real incoming transfer from the knitter |
| 19 | Stage 2 flow (yarn → knitting → grey fabric → QC) | ✅ Done | — |
| 20 | Fabric development PO showing GSM, width, construction | ✅ Done | Purchase order lines carry Fabric Quality, construction, yarn count, GSM and width |
| 21 | Fabric Quality Master (code, construction, GSM, width, tolerances) | ✅ Done | Fabric Quality master: code, construction, composition, count, GSM, width and the GSM / width tolerances used at inspection |
| 22 | Partial grey fabric receipts aggregated against the plan | ✅ Done | Standard partial receipts; the plan shows expected, received and balance |
| 23 | Grey fabric QC (roll, GSM, width, shrinkage, defects, result) | ✅ Done | Fabric Roll Register on the Yarn & Fabric Plan: roll number, lot, net kg, length, GSM, width, shrinkage, defects, within-tolerance flag and Approved / Hold / Rejected |
| 24 | Fabric roll tracking | ✅ Done | Roll register per plan and stage, with its own Fabric Inspection PDF |
| 25 | Stage 2 reports (ordered, received, rejected, approved, waste) | ✅ Done | Fabric Planning report and PDF now show required, received, sent, approved, rejected and balance |
| 26 | Dyeing starts from approved grey fabric | ✅ Done | Creating the dye-mill order is blocked while no grey roll is approved, and the rejected and uninspected rolls are noted on the dyeing plan |
| 27 | Dyeing allocation table per colour | ✅ Done | Colour lines: required, sent, received, wastage, shortage, balance |
| 28 | Dyeing wastage: expected vs actual | ✅ Done | Wastage Analysis compares the dyeing rule with the actual loss per dyeing plan and dye mill |
| 29 | Dyeing purchase order | ✅ Done | One subcontracting PO per dyeing plan, one line per colour |
| 30 | Dyed fabric QC (shade, GSM, width, shrinkage) | ✅ Done | Dyed roll register per colour: shade, lab dip, GSM, width, shrinkage, defects and result |
| 31 | Cutting stage from approved dyed fabric | ✅ Done | — |
| 32 | Cutting plan from sales order variants | ✅ Done | Colour × size lines with required, planned, actual, good, excess, rejected |
| 33 | Cutting marker (lay length, layers, ratio) | ✅ Done | Cutting Marker: lay length, marker width, layers, efficiency, size ratio, pieces per layer, pieces cut and kg per piece |
| 34 | Cutting wastage: issued, consumed, scrap, return, variance | ✅ Done | Fabric issued, consumed, wastage, rejection, returned and the issue variance, plus allowed wastage against actual |
| 35 | Cut piece inventory with cutting locations | ✅ Done | Cut piece bundles with bundle number, colour, size, pieces and the stock location they are in; moved to embroidery or sewing with one button |
| 36 | Stage 5 Embroidery / Printing (optional stage) | ✅ Done | Embroidery / Printing plan (GEP), optional: an order without it simply has no plan |
| 37 | Embroidery / Printing purchase order | ✅ Done | Vendor order created from the plan, carrying plan, sales order and order project |
| 38 | Embroidery / Printing issue and receipt tracking | ✅ Done | Planned, sent, received, rejected, balance, rate and cost per colour and size, with sent and received dates |
| 39 | Embroidery / Printing quality | ✅ Done | Quality result and defects per line, and an Embroidery / Printing PDF |
| 40 | Stage 6 Garment manufacturing with real MOs | ✅ Done | One MO per colour/size, work orders Cutting → Sewing → QC → Packing |
| 41 | Garment BoM with fabric, trims, packing | ✅ Done | Generated per style, per 100 pieces |
| 42 | Accessories master with consumption and wastage % | ✅ Done | Accessory rules carry their own wastage % and lead time; the wastage is added to the BOM quantity |
| 43 | Dynamic BoM per style / colour / size | ✅ Done | Variant-specific BOM lines (size label only for its size, etc.) |
| 44 | MO creation with material reservation | ✅ Done | On Release of the final BOM |
| 45 | MO statuses | ✅ Done | Standard Odoo manufacturing states |
| 46 | Finished garment receipt into stock | ✅ Done | Per colour and size |
| 47 | Sales order smart button showing production status | ✅ Done | Garment Plan button on the order + 9-stage status strip |
| 48 | Final packing as a controlled process (packing plan) | ✅ Done | Packing Plan (PL): cartons numbered automatically from the carton type and the order quantity |
| 49 | Export packing list (carton no, weights, CBM) | ✅ Done | Export packing list PDF: carton number, shipping mark, contents, pieces, net and gross weight, dimensions and CBM |
| 50 | Export delivery with packing list and carton details | ✅ Done | The packing list is linked to the delivery, and the delivery shows it |
| 51 | Leftover stock locations with reason and user | ✅ Done | Cutting, Embroidery / Printing, Sewing, Finishing, Packing, Leftover and Waste locations created per warehouse, plus Rejected |
| 52 | Rejected stock workflow (rework, downgrade, scrap, return) | ✅ Done | Rejected Goods document: rework, downgrade, scrap or return to supplier; scrap and return create the real stock documents and the decision is signed and dated |
| 53 | Quality checkpoints at nine stages | ✅ Done | Nine checkpoints: yarn, grey fabric and dyed fabric receipts, cutting, embroidery, printing, sewing, final garment and packing |
| 54 | Defect master (fabric and garment defects) | ✅ Done | Defect master per category (yarn, fabric, dyeing, cutting, embroidery, garment, packing), used on rolls, embroidery lines and rejections |
| 55 | Project created per garment order | ✅ Done | Order project with 13 activities |
| 56 | Automatic task creation with dates | ✅ Done | Dates in working days and each T&A activity waits for the one before it (standard task dependency, visible in the Gantt) |
| 57 | Task status, planned/actual dates, completed quantity | ✅ Done | Planned and actual dates, actual and balance quantity, delay, plus the client's own status list including Blocked and Quality Hold with a reason |
| 58 | Project dashboard (pending per stage) | ✅ Done | Production Tracking report: one row per order and stage, with pending counts per stage in the pivot |
| 59 | Main management dashboard | ✅ Done | Garments → Dashboard: running orders by current stage, with list, graph and pivot |
| 60 | Reports A–G (yarn, knitting, grey, dyeing, cutting, embroidery, manufacturing) | ✅ Done | Yarn procurement, yarn requirement, fabric planning, dyeing, cutting, embroidery / printing, production planning, order status, tracking, wastage and vendor performance — every one of them prints as a PDF |
| 61 | Complete production tracking report (stage rows per order) | ✅ Done | Production Tracking: stage rows per order with status, current stage, planned and actual dates and delay |
| 62 | Wastage analysis: standard vs actual per process | ✅ Done | Wastage Analysis: allowed % and kg against actual, with the variance, per knitting, dyeing and cutting document |
| 63 | Vendor performance (on-time %, lead time, quality %) | ✅ Done | Vendor Performance over every garment purchase: ordered, received, pending, lead time, days late and on-time count, per vendor and stage |
| 64 | Sales order profitability | ✅ Done | Revenue against every cost through the order project |
| 65 | Analytic structure per order | ✅ Done | One analytic account per order; every stage document carries it through the order project |
| 66 | Configuration masters (styles, seasons, brands, qualities, types…) | ✅ Done | Colours, sizes, styles, seasons, brands, fabric types, fabric qualities, process types, defects, carton types, yarn packaging, wastage rules, loss formulas, lab dips, accessory rules, yarn composition and size consumption |
| 67 | Wastage rule master per process/vendor with effective date | ✅ Done | Wastage Rule master: per process, fabric type, product, vendor and effective date; the most specific rule wins and the loss formula is the fallback |
| 68 | Approval workflow at each stage | ✅ Done | Draft → Submitted → Approved … per stage, manager-gated |
| 69 | Thirteen security groups | ✅ Done | Thirteen roles: User, Planner, Yarn Procurement User, Fabric, Dyeing, Cutting, Embroidery, Production, Quality and Packing Manager, Planning Manager, Garments Administrator and Garment Costing (accountant), plus the Delivery Override right |
| 70 | Access restrictions per role | ✅ Done | Role-based access on every garment model, plus standard app rights |
| 71 | Audit trail (who changed what, reason for quantity change) | ✅ Done | Chatter on every document plus Approved by, Approved on and a Reason for the last change; rejections record who decided and when |
| 72 | Technical module architecture split by component | ✅ Done | models/, views/, report/, security/, data/, tests/ — one file per area |
| 73 | Core models list | ✅ Done | All twenty models exist: the stage plans plus yarn packaging, bag, allocation, return, fabric roll, marker, cut piece, embroidery plan, packing plan, carton, rejection, wastage rule, defect and the three analysis views |
| 74 | Relationships (every child carries plan, SO, line, variant) | ✅ Done | Enforced through one helper, tested per document type |
| 75 | Automation on sales order confirmation | ✅ Done | Plan, variants, requirements, project and tasks; procurement stays planner-controlled |
| 76 | Procurement automation (demand − stock = buy) | ✅ Done | Check Stock then RFQ |
| 77 | Subcontracting architecture on standard Odoo | ✅ Done | Knitting, dyeing and embroidery / printing on standard purchase and subcontracting |
| 78 | Inventory location structure per stage | ✅ Done | Per-stage location tree created at install: Cutting, Embroidery / Printing, Sewing, Finishing, Packing, Leftover, Waste and Rejected |
| 79 | Lot traceability yarn → fabric → cut → garment | ✅ Done | Lot tracking for yarn, grey and dyed fabric with one setting, roll numbers per stage and cut piece bundles per colour and size |
| 80 | Costing from yarn to garment | ✅ Done | Multi-level cost: material, subcontracting, labour, other; landed costs available |
| 81 | Recommended development sequence | ✅ Done | Phases 1 to 12 complete, in the order of the client's own sequence |
| 82 | End-to-end transaction chain | ✅ Done | Sales order → yarn → knitting → dyeing → cutting → embroidery → production → packing → export delivery → invoice |
| 83 | Design principle: planning as control tower over standard Odoo | ✅ Done | Exactly the architecture used |
| 84 | Final application structure (menus per stage) | ✅ Done | Garments → Dashboard, Planning, Yarn, Knitting, Dyeing, Cutting, Embroidery / Printing, Production, Quality, Packing & Export, Reporting, Configuration |

### What I suggest

1. **Everything in both requirement documents works today** and can be demonstrated end to end: sales order →
   yarn → knitting → dyeing → cutting → embroidery → production → packing → export delivery → invoice and profit,
   with wastage, quality and rejection handling at every stage and a PDF for every report.
2. Some points are **switches rather than fixed behaviour**, because a factory should decide them:
   lot tracking for yarn and fabric (Settings), the three-step receipt inspection (Settings), the standard roll
   and bag weights, and the wastage rules per process, vendor and date.
3. The embroidery / printing stage and the packing plan are **optional per order** — an order that does not need
   them simply has no such document.
4. Next step: a walkthrough on the client's own data — styles, fabric qualities, wastage rules and carton types —
   so the numbers on screen are theirs from day one.

---

# Document 11 — Demonstration guide (A to Z)

*Source: `client_delivery/Demonstration_Guide.md`*

## Garments Planning & Production — Demonstration Guide (A to Z)

| | |
|---|---|
| What this is | The full script for demonstrating the module: from an empty Odoo, through configuration and master data, to a finished export order with its money and its documents |
| Who presents it | The partner's team (and, with the same script, the end client's own demonstration to the factory) |
| Module | `dotbd_garment_planning` **19.0.3.7.0** · Odoo 19 Enterprise · 135 automated tests green |
| Client documents covered | *Garments Manufactring Planning Module.docx* (42 sections) and *Detail Garmnets Development Project.docx* (84 points) — **all implemented**, point-by-point sheet: `Garments_83_Points_Status.pdf` |
| Demo database | 9 orders, one at every stage, loaded by a wizard in two minutes (Part 2.7) |
| Every number in this guide | Read from a live database on 16 September 2026; if your screen shows different numbers, your data differs — the method is the same |

**How to use this guide**

| You have | Present | Sections |
|---|---|---|
| 20 minutes (owner / CEO) | The story and the money | Part 1, then the ready-made database (end of Part 4), Part 5 dashboard, Part 7 |
| 60 minutes (management) | The whole order built live | Part 1 (short), Part 4 ★ steps, Part 5, Part 7 |
| Half a day (workshop) | Setup and master data too, then the whole order built live, with their own styles | Parts 2, 3, 4 (all), 5, 6 |
| The client asks "is everything in our document there?" | The coverage tables | Part 6 + the status PDF |

---

## Part 1 — The business first (never open the screen before this)

### 1.1 What this factory actually does

A knit-garment exporter takes an order from a foreign buyer — say **1,000 hoodies, 2 colours, 4 sizes, delivery in 60 days**
— and then buys **yarn**, has it **knitted** into grey fabric, **dyed** to the buyer's colour, **cut**, sometimes
**embroidered or printed**, **sewn**, **finished**, **packed into numbered cartons** and **shipped** against a letter of
credit. Most of those steps happen at **other companies** (spinner, knitter, dye mill, embroidery house), and the
factory's material is sitting in their buildings for weeks.

### 1.2 Where the money is lost — say these six sentences

| # | Leak | Typical size | What the module does about it |
|---|---|---|---|
| 1 | Yarn bags weigh less than the invoice says | 0.5–2 % of yarn value | **Bag register**: standard weight against actual weight, per bag number |
| 2 | The knitter returns less fabric than the yarn should give | 2–6 % of yarn | **Yarn allocation**: expected output from the rule, actual output, variance per knitter |
| 3 | The dye mill returns less, or off-shade | 6–10 % weight, plus rejects | **Dyeing plan** per colour + **dyed roll inspection** (shade, GSM, width) |
| 4 | Fabric is cut badly, or leftovers disappear | 2–5 % of fabric | **Cutting reconciliation**: issued, consumed, wastage, rejection, returned, remaining |
| 5 | Panels sent for embroidery never all come back | 1–3 % of pieces | **Embroidery plan**: sent, received, rejected, balance, cost |
| 6 | Wrong carton count or weight on the shipping documents | payment delayed or refused | **Packing list** built from the same numbers as production |

Then the closing line: *"Nobody in this business loses money in one big event. It goes out in half-percents, at six
places, in other people's factories. This software puts a number and a name on each of those six places."*

### 1.3 Why the controls exist (for the CEO, and for buyer audits)

| Question the CEO asks | The answer the software gives |
|---|---|
| "Am I being cheated by my suppliers?" | Bag weights, roll GSM and width, knitter yield, dye-mill loss — each per supplier, per order, compared with the agreed rule |
| "Where is my material right now?" | Every stage has its own location and its own document: yarn at the knitter, panels at the embroidery house, cartons in packing |
| "What did this order really earn?" | Order profitability: invoice value against yarn, knitting, dyeing, embroidery, trims, labour and other costs booked on the same order |
| "Will the bank pay me?" | The packing list, carton numbers and weights come from production, not from a separate spreadsheet |
| "Can I prove it if the buyer complains?" | Roll numbers, lots, inspections, rejection decisions, and who approved what — all kept with the document |

Buyers and their auditors (and export-market product rules in Europe and the US) ask for exactly these:
**traceability of material, records of inspection, declared subcontractors, and documents that agree with each other**.
Everything in this module is one of those four things.

### 1.4 The one-sentence architecture

> *"This is a planning and control tower built on top of standard Odoo. Yarn buying is a normal purchase order,
> knitting and dyeing are normal subcontracting, garments are normal manufacturing orders, the calendar is a normal
> project, shipping is a normal delivery. We never store a quantity twice — we plan it, and the standard document
> proves it."*

Say this early. It answers three objections at once: *is it standard?*, *will the accounts match?*, *can we upgrade?*

---

## Part 2 — Setup from zero (Odoo and the module)

### 2.1 What you need before installing

| | |
|---|---|
| Odoo | **19 Enterprise** (the module uses Enterprise project, quality and cost analysis) |
| Hosting | Own server or Odoo.sh (Odoo Online cannot host custom modules) |
| Apps | None by hand — the module's dependencies install Sales, Purchase, Inventory, Manufacturing, Subcontracting, Project, Quality, Accounting |
| Localisation | Install the country's accounting localisation **first**, then the module (no country, currency or tax is hard-coded here) |
| Users | One administrator to run the setup |

### 2.2 Install the module — and what it does by itself

Apps → *Update Apps List* → search **Garments Planning & Production** → **Activate**. Installation alone
(no consultant work) leaves the database with:

| Created / switched on | Verified in the demo database |
|---|---|
| Odoo settings needed by the flow | Product **variants**, **units of measure**, **lots & serial numbers**, **storage locations**, **multi-step routes**, **work orders**, **subcontracting**, **analytic accounting**, **quality** |
| Route **Replenish on Order (MTO)** activated, **resupply subcontractor** on every warehouse | `WH`: resupply subcontractor = yes |
| Stock locations per stage | `WH/Cutting`, `WH/Embroidery / Printing`, `WH/Sewing`, `WH/Finishing`, `WH/Packing`, `WH/Leftover Fabric`, `WH/Waste`, `WH/Rejected` |
| **Nine quality checkpoints** | yarn receipt, grey fabric receipt, dyed fabric receipt, cutting, embroidery, printing, sewing, final garment, packing |
| Attributes **Colour** and **Size**, four work centres (Cutting, Sewing, Quality, Packing) | ready to use |
| **Time & Action template** with 13 activities | Yarn Procurement → Knitting → Grey Fabric Inspection → Dyeing → Dyed Fabric Inspection → Cutting → Sewing → Embroidery → Printing → Finishing → Packing → Final Inspection → Dispatch |
| Document numbers | GP (plan), GFP (yarn & fabric), GDP (dyeing), GCP (cutting), GFB (final BOM), GYA (yarn allocation), GYR (yarn return), GEP (embroidery), PL (packing list), REJ (rejected goods) |
| **14 access roles** | listed in 2.6 |

> **Demo line:** *"I have installed nothing else and configured nothing yet — and the factory's locations, inspections,
> calendar and document numbers already exist. That is one day of consultant work that the client does not pay for."*

Re-running is safe: **Settings → Settings → Garments → the **Re-apply Garment Setup** button** creates nothing twice.

### 2.3 Settings → Garments, field by field

Settings → **Garments** (the module's own section). Show every field and say what it decides:

| Setting | Demo value | What it decides |
|---|---|---|
| Colour attribute / Size attribute | Colour / Size | Which product attribute means colour and which means size — everything colour × size depends on this |
| Loss Formula | *Standard Loss*: knitting 3 %, dyeing 8 %, cutting 0 %, method **gross up** | The default losses when no wastage rule matches |
| Default Yarn Bag Size | 25 kg | Bag count when a yarn has no packaging of its own |
| Standard Fabric Roll | 20 kg | How many rows the roll register opens for a receipt |
| Track Yarn and Fabric by Lot | off (one click to switch on) | Lot / batch numbers on yarn, grey and dyed fabric → full traceability to the garment |
| Create RFQs on Yarn Plan Approval | on | Approving the yarn plan creates the purchase requests automatically |
| Confirm Yarn Purchase Orders | off | Leave them as requests for the buyer to confirm |
| Delivery above Produced Quantity | **Block** | Nobody can ship more than was produced (an authorised role can override) |
| Rejected Goods Location | `WH/Rejected` | Where failed inspections put the goods |
| Receipt Quality Control | **Check on the receipt (1 step)** | Or *Receive → Quality Control → Store* (3 steps) for factories with an inspection area |
| Export Analytic Prefix | `EXPORT` | Order cost centres are named e.g. `EXPORT/NORDIC-APPAREL-AB/S00002` |
| T&A Template | Garment Order Time & Action | The 13 activities copied into every order |

> **Demo line:** *"Everything the client's document called 'the rules of the factory' is a setting here, not code.
> Changing a loss percentage or the delivery control is a click, not a change request."*

### 2.4 Warehouse, stock and locations

Inventory → Configuration → Warehouses → `WH`:

- **Reception**: one step (or three steps if the factory inspects in a separate area — switch it in Garments settings,
  and the inspections move to the Quality Control transfer by themselves).
- **Resupply subcontractor: yes** — this is what sends yarn to the knitter and grey fabric to the dye mill automatically
  when their purchase order is confirmed.
- **Locations** (Inventory → Configuration → Locations): the eight garment locations above, plus the standard
  `WH/Stock`. Show the client that *Leftover Fabric* and *Waste* are real places, not notes.

### 2.5 Odoo configuration that matters (and why)

| Odoo feature | Why the garment flow needs it |
|---|---|
| **Product variants** | one product, colour × size variants — the whole plan is colour × size |
| **Order grid (matrix)** on garments | the salesperson types quantities in a colour × size grid on the sales order |
| **Units of measure** | yarn in kg, sold in dozens, bags in LBS — the module converts |
| **Lots & serial numbers** | one switch turns on yarn → fabric → garment traceability |
| **Storage locations & multi-step routes** | stage locations, subcontractor resupply, rejected goods |
| **Work orders** | Cutting → Sewing → Quality → Packing on the production order, started and finished on the floor |
| **Subcontracting** | knitting, dyeing and embroidery as standard subcontract purchases |
| **Analytic accounting** | one cost centre per order → real profit per order |
| **Quality** | the nine checkpoints, with pass / fail and a rejected location |

### 2.6 Users and access — 14 roles

Settings → Users → a user → **Garments Planning** section. One role gives working access in every app that the
garment process touches (Sales, Purchase, Inventory, Manufacturing, Project, Quality) — the client's document asked
for 13 roles; the module has those plus the delivery override right.

| Role | Typical person | Can do |
|---|---|---|
| **User** | store keeper, line supervisor | read plans and reports; type actuals: bag weights, roll inspection, cutting quantities, T&A dates |
| **Planner** | planning officer | create and submit stage plans, generate RFQs and subcontract orders, post cutting |
| **Yarn Procurement User** | yarn buyer | yarn requirement, RFQs, bag register, yarn receipts |
| **Fabric Manager** | knitting in-charge | yarn & fabric plans, knitter orders, grey roll register, yarn returns |
| **Dyeing Manager** | dyeing in-charge | dyeing plans, dye-mill orders, dyed roll register |
| **Cutting Manager** | cutting in-charge | cutting plans, markers, cut piece register |
| **Embroidery Manager** | embroidery in-charge | embroidery / printing plans and vendor orders |
| **Production Manager** | production in-charge | final BOMs, production orders, work orders |
| **Quality Manager** | QC head | quality checks, roll inspection, defects, decisions on rejected goods |
| **Packing Manager** | packing in-charge | packing plans, cartons, packing list |
| **Planning Manager** | factory manager | approves everything, releases production, re-plans, edits locked data |
| **Garments Administrator** | key user / IT | all configuration and masters |
| **Garment Costing** (the client's *Garments Accountant*) | accounts | BOM cost, production cost, order profitability |
| **Delivery Override** | commercial manager | validate a delivery above the produced quantity |

Demo logins in the demo database (password `demo`): `garment.user`, `garment.planner`, `garment.manager`,
`garment.costing`, `garment.override`.

> **Demo line (do this live):** log in as `garment.planner`, open an approved plan, press **Approve** → *"Only a
> Garment Planning Manager can approve."* Then log in as `garment.manager` and approve it. Two screens, and the
> client has seen that approval is not a decoration.

### 2.7 Demo data in two minutes

Garments → Configuration → **Load Demo Data** → tick *This is a test database* → **Load**. It creates 9 orders,
one at each stage (sales order confirmed → … → delivered), with bags weighed, rolls inspected, an embroidery job,
a packing list, a rejection, delays and rejections included.

> Use it for the tour. For the hands-on part (Part 4 of `HOW_TO_USE.md`) the client types one order themselves.

---

## Part 3 — Master data and the calculations behind it

This is the part that decides whether the numbers on screen are believable. Show it slowly: **every number the module
produces comes from one of these tables**, and the client can change all of them without a developer.

### 3.1 Attributes: colour and size

Inventory → Configuration → Attributes → **Colour** and **Size**. For the demonstration order you create two
colours (**Navy, White**) and three sizes (**S, M, L**). Sizes carry a sequence, so S → M → L stays in that order
everywhere — on the order grid, the cutting plan and the packing list.

### 3.2 Products — six kinds, each with its own job

| Item type | Example in the demo | What it must carry |
|---|---|---|
| **Yarn** | Cotton Yarn 24/1, Polyester Yarn 150D | count, content, bag or cone size, vendor price |
| **Grey fabric** | Grey Polo Fabric | **yarn composition** (%), fabric type, fabric quality, knitter price |
| **Dyed fabric** | Dyed Polo Fabric (one variant per colour) | the grey fabric it comes from, colour attribute, dye-mill price |
| **Accessory** | Main Label, Care Label, Size Label S/M/L, Sewing Thread | price, supplier, lead time |
| **Packing** | Polybag, Export Carton 5-ply | price, pieces per pack |
| **Garment** | Polo Shirt PS-100 | colour × size attributes, style, size-wise consumption, accessory rules |

Open the garment product and show:
- **16 variants** (4 colours × 4 sizes) created by Odoo, not typed by hand;
- **Sales Order Grid (matrix)** switched on — the salesperson types the size breakdown in a grid;
- route **Replenish on Order (MTO)** — every order line makes its own production order;
- tab **Garments**: style, size-wise consumption and accessory rules.

### 3.3 Yarn composition — grey fabric made of which yarns

Garments → Configuration → **Yarn Composition** (or the tab on the grey fabric):

> Grey Polo Fabric = **Cotton Yarn 24/1 – 90 %** + **Polyester Yarn 150D – 10 %**

The shares must add to 100 % — the module refuses to save otherwise. This is what turns *"I need 742 kg of fleece"*
into *"buy 612 kg cotton and 153 kg polyester"*.

### 3.4 Size-wise fabric consumption — kg per piece, per size

Garments → Configuration → **Fabric Consumption**:

| Garment | Size | Fabric | kg per piece | Role |
|---|---|---|---|---|
| Polo Shirt PS-100 | S | Dyed Polo Fabric | 0.18 | Main |
| | M | | 0.20 | Main |
| | L | | 0.22 | Main |

A garment can have **two fabrics** (a hoodie body in fleece, its collar in rib): add a second line with role
*Secondary*. That is the client document's *Fabric 1 / Fabric 2*, and such an order gets one fabric plan per fabric.

### 3.5 Accessory and packing rules — eight calculation methods

Garments → Configuration → **Accessory Rules** (or the tab on the garment). Demo values:

| Component | Method | Factor | Wastage % | Lead time | Pack size | Rounding |
|---|---|---|---|---|---|---|
| Main Label | per piece | 1 | 0 | 1 day | — | none |
| Care Label | per piece | 1 | 0 | 1 day | — | none |
| Size Label S / M / L | per piece, **only that size** | 1 | 0 | 1 day | — | none |
| Sewing Thread 5000 m cone | consumption (metres per piece) | 150 | 0 | 1 day | 5,000 | **round up** |
| Polybag | per piece | 1 | 0 | 1 day | — | none |
| Export Carton 5-ply | per piece → per pack | 1 | 0 | 1 day | **50** | **round up** |

The eight methods are: per piece, per dozen, per colour, per size, per order, percentage of another item,
consumption (per pack) and fixed quantity. **Wastage %** and **lead time** are per rule (client blueprint point 42):
2 % on buttons means the BOM asks for 1.02 buttons per garment, and the buyer knows to order them 10 days early.

> **Demo line:** *"Thread is bought in 5,000 m cones and cartons hold 30 pieces — the system always rounds those up,
> because you cannot buy 0.7 of a cone. That rounding is where planning software usually lies to you."*

### 3.6 The masters the second client document asked for

| Master | Menu | Demo content | Used by |
|---|---|---|---|
| **Fabric Quality** | Configuration → Fabric Qualities | *Polo Fabric 170 GSM*: construction 24s single jersey, **GSM 170 ± 5**, **width 62 ± 1 inch** | roll inspection (in / out of tolerance), fabric purchase orders |
| **Yarn Packaging** | Configuration → Yarn Packaging | *Yarn bag 100 lbs* = **45.36 kg**, 20 cones | bag size and bag count on the yarn plan |
| **Carton Type** | Configuration → Carton Types | *Export carton 60×40×30 cm* = **0.072 CBM**, 50 pcs, empty weight 0.8 kg | packing plan, packing list, CBM |
| **Defects** | Configuration → Defects | Hole, Oil stain, Shade variation, Miss stitch, Wrong size label | roll inspection, embroidery lines, rejections |
| **Process Types** | Configuration → Process Types | Reactive dyeing, Pigment printing, Flat embroidery, Enzyme wash | dyeing and embroidery plans |
| **Styles / Seasons / Brands** | Configuration → Styles, Seasons, Brands | the style, its season and the buyer's brand | plan header, reports grouped by style or season |
| **Fabric Types** | Configuration → Fabric Types | Single Jersey, Pique, Rib, Fleece | loss formulas per fabric type |
| **Lab Dips** | Configuration → Lab Dips | one approved lab dip per colour | dyeing lines (a colour cannot be dyed against another colour's lab dip) |

### 3.7 Losses: the formula and the rules (this is the heart of the costing)

Two levels, and the module always tells you which one it used:

1. **Loss Formula** (Configuration → Loss Formulas) — the company default: knitting 3 %, dyeing 8 %, cutting 0 %,
   method *gross up*.
2. **Wastage Rules** (Configuration → Wastage Rules) — the exception, per **process**, and optionally per
   **fabric type**, **product**, **vendor** and **date range**. Demo rules:

| Process | % | Vendor | Meaning |
|---|---|---|---|
| knitting | 3.0 | — | every knitter, unless a rule below matches |
| knitting | **5.0** | **Knit Point Ltd** | this knitter wastes more, and the plan says so from the start |
| dyeing | 8.0 | — | every dye mill |
| cutting | 2.0 | — | cutting allowance |

**The most specific rule wins** (vendor beats product beats fabric type), and rules can have effective dates — last
year's agreement stays on last year's orders.

**Gross up vs markup** — say this out loud, it is the most common costing mistake in this industry:

> To get 100 kg of fabric out of a knitter who loses 3 %, you do **not** send 103 kg. You send **100 ÷ 0.97 = 103.09 kg**.
> The module's *gross up* method does the division; *markup* (× 1.03) is available for factories that agreed that way.

**The rule is stored on the document when the plan is made.** If the factory changes a rule tomorrow, yesterday's
plan keeps the percentage it was planned with — so the Wastage Analysis compares actuals against what was *agreed at
the time*, not against a number somebody changed afterwards. New rules apply to plans saved after the change.

### 3.8 Time & Action template — the factory calendar

Garments → Configuration → **T&A Template**: 13 activities, each with *start after N working days* and *duration*,
and each waiting for the one before it. Copied into every order's project on confirmation, dated in **working days**
(holidays in the company calendar are skipped), and shown in a Gantt.

### 3.9 The calculation chain — the order you will build in Part 4

Order: **ABC Company — Polo Shirt PS-100, 600 pieces, 2 colours × 3 sizes, USD 3,900**. Small numbers on purpose:
the client can check every one of them in his head while you click.

**1 — Fabric needed** (from the consumption table: S 0.18, M 0.20, L 0.22 kg)

```
per colour:  100 × (0.18 + 0.20 + 0.22) = 60 kg      two colours = 120.00 kg of dyed fabric
```

**2 — Grey fabric needed** (dyeing loses 8 %, gross up)

```
grey = 120.00 ÷ 0.92 = 130.43 kg
```

**3 — Yarn needed** (this knitter is allowed 5 %, not the standard 3 %)

```
yarn = 130.43 ÷ 0.95 = 137.30 kg
by composition:  Cotton 90 % = 123.57 kg      Polyester 10 % = 13.73 kg
+ allowed wastage 5 %:        129.75 kg                      14.42 kg
bags: cotton 123.57 ÷ 45.36 (100 lbs) = 2.7 → 3 bags    polyester → 1 bag       (always rounded up)
```

**4 — Bags weighed at the gate**

```
4 bags, standard 137.30 kg, weighed 136.60 kg → difference −0.70 kg = the claim on the spinner
```

**5 — Knitter yield**

```
allocated 137.30 kg → expected at 5 % = 130.43 kg → actual 131.81 kg → variance +1.38 kg (better than the rule)
```

**6 — Dyeing**

```
grey sent 130.44 kg → dyed received 120.00 kg → wastage 10.44 kg
allowed 8 % of 130.44 = 10.44 kg → variance 0.00 (exactly the agreement)
```

**7 — Cutting**

```
cut 612 pieces for 600 ordered → good 610, excess 10, rejected 2
stock:  opening 6.40 + received 120.00 = 126.40 available
        − consumed 122.00 − wastage 2.40 − rejection 0.40 = 1.60 kg left in the store
issue:  126.40 issued − 122.00 − 2.40 − 0.40 − 1.60 returned = 0.00  (every kilo accounted for)
rule:   allowed 2 % of 126.40 = 2.53 kg, actual 2.40 → 0.13 kg better
```

**8 — Embroidery**

```
600 sent → 596 received, 4 rejected, rate 0.30 → cost 178.80
```

**9 — Packing**

```
600 ÷ 50 per carton = 12 cartons; net 120.0 kg, gross 129.6 kg (+0.8 kg per carton), 0.864 CBM
```

**10 — Money**

```
sold                3,900.00
yarn 461.38    knitting 78.26    dyeing 156.00    embroidery 180.00   (+ trims, labour, other)
cost per piece 2.13 against 6.50 sold
```

> **Demo line:** *"Ten steps, and not one of them is a spreadsheet. Every number sits on a document somebody
> approved, and every one of them prints."*

---

## Part 4 — The demonstration: create everything, step by step

**Start from an empty database.** Only the module installed. No products, no customers, nothing. You create
everything while they watch — that is what makes them believe the numbers.

**The order we will build:** customer **ABC Company** (Germany) orders **600 polo shirts** — 2 colours (Navy, White)
× 3 sizes (S, M, L) × 100 pieces — at 6.50 each = **USD 3,900**.

Every step below is: **where to click → what to type → why → what you will see.** Every number was produced on an
empty database on 17 September 2026 with module 19.0.3.7.0, and the same run is scripted in
`tools/demo_from_scratch.py` if you ever need to rebuild it in two minutes. Steps marked ★ are the ones to keep if
you only have 25 minutes.

---

### Step 1 — Create the customer ★

1. Go to **Contacts** → click **New**.
2. Tick **Company**.
3. Name: **ABC Company**. Country: **Germany**.
4. Click **Save**.

> **Why:** this is the buyer who sent the order. Every cost, every document and the profit at the end will hang on
> his name. Without him in the system, nothing else can be created.

**You will see:** a contact card for ABC Company.

### Step 2 — Create the five suppliers ★

Same screen, five more times. On each one open the **Garments** tab and set the **Vendor Role**:

| Name | Vendor Role | Why we need him |
|---|---|---|
| Star Yarn Traders | Yarn Supplier | sells the yarn |
| Knit Point Ltd | Knitter | turns yarn into grey fabric |
| Colour Dyeing Mills | Dye Mill | dyes the fabric |
| Fine Embroidery | — | does the embroidery on the cut panels |
| Trims House | Accessory Supplier | labels, thread, polybags, cartons |

> **Why the role:** the role is what makes a vendor appear in the right place — only knitters in the knitter field,
> only dye mills in the dyeing plan. It stops people picking the wrong supplier.

### Step 3 — Create the colours and sizes ★

1. Go to **Inventory → Configuration → Attributes**.
2. Open **Colour** → add values **Navy** and **White** → Save.
3. Open **Size** → add values **S**, **M**, **L** (in that order) → Save.

> **Why:** a garment order is always colour × size. Everything after this — the order grid, the dyeing plan, the
> cutting plan, the packing list — is built on these two lists.

**You will see:** Colour with 2 values, Size with 3 values.

### Step 4 — Create the fabric quality ★

1. Go to **Garments → Configuration → Fabric Qualities** → **New**.
2. Name: **Polo Fabric 170 GSM**. Construction: **24s single jersey**. Count: **24/1**.
3. GSM: **170**. Width: **62**. GSM tolerance: **5**. Width tolerance: **1**.
4. Save.

> **Why:** this is what "good fabric" means for this order. When the fabric arrives, the system compares each roll
> with these numbers and tells the inspector whether it is inside tolerance. Without it, everybody argues.

### Step 5 — Create the yarn packaging

1. **Garments → Configuration → Yarn Packaging** → **New**.
2. Name: **Cotton bag 100 lbs**. Standard weight: **100**. Unit: **lb** — **pick it from the list**, do not type a
   new one. Cones: **20**. Save.

**You will see:** the line shows **45.36 kg**.

> **Why:** the spinner quotes in pounds, the store weighs in kilos. The system converts once, here, and then counts
> bags correctly everywhere else.
>
> **Careful — the one trap in this screen:** Odoo ships the pound *archived*, so in a plain database the dropdown
> looks empty and Odoo offers *Create "lb"*. A unit created that way is not a weight and converts to nothing.
> Installing this module activates **lb** and **oz**, so the real unit is in the list. If you ever pick a unit that
> is not a weight, the system now refuses and tells you to choose kg, g, lb, oz or ton.

### Step 6 — Create the carton type

1. **Garments → Configuration → Carton Types** → **New**.
2. Name: **Export carton 60×40×30**. Length **60**, width **40**, height **30** cm. Empty weight: **0.8**.
   Pieces per carton: **50**. Save.

**You will see:** **0.072 CBM** calculated.

> **Why:** the forwarder charges on volume and the bank reads the carton count. Both come from this one line.

### Step 7 — Create three defects

1. **Garments → Configuration → Defects** → **New**, three times:
   **Hole** (Fabric), **Shade variation** (Dyeing), **Miss stitch** (Garment).

> **Why:** when something is rejected, the inspector picks a reason from this list instead of writing free text.
> Later you can count how many holes came from which mill.

### Step 8 — Set the losses ★

1. **Garments → Configuration → Loss Formulas** → open the one created at install.
2. Knitting **3 %**, Dyeing **8 %**, Cutting **2 %**, Method **Gross up**. Save.
3. **Garments → Configuration → Wastage Rules** → **New**: Process **Knitting**, Vendor **Knit Point Ltd**,
   Percentage **5**. Save.

> **Why:** every factory loses material at every stage. These numbers are the agreement. The rule on the second line
> says *this* knitter is allowed 5 % instead of the normal 3 % — and you will see the system use 5 % for him in
> Step 16, without anybody remembering it.
>
> **Why "gross up" and not "+3 %":** to get 100 kg out of a knitter who loses 3 %, you send 100 ÷ 0.97 = 103.09 kg,
> not 103 kg. Small difference, wrong every time, on every order.

### Step 9 — Set the work centre rates

1. **Manufacturing → Configuration → Work Centers**.
2. Cutting **4.00**/hour, Sewing **3.50**, Quality **3.00**, Packing **2.50**. Save.

> **Why:** without an hourly cost the labour in the garment cost is zero, and the client will ask about it.

---

### Step 10 — Create the two yarns ★

**Inventory → Products → New**, twice. Unit of measure **kg**, and on the **Garments** tab set **Garment Item
Type = Yarn**:

| Name | Count | Content | Cost | Purchase tab: vendor / price |
|---|---|---|---|---|
| Cotton Yarn 24/1 | 24/1 | 100% Cotton | 3.50 | Star Yarn Traders / 3.50 |
| Polyester Yarn 150D | 150D | 100% Polyester | 2.10 | Star Yarn Traders / 2.10 |

> **Why the item type:** it is the switch that tells the module "this is yarn". It decides where the product can be
> used and which plan it belongs to.

### Step 11 — Create the grey fabric ★

1. **Inventory → Products → New**. Name **Grey Polo Fabric**, unit **kg**.
2. Garments tab: Item Type **Grey Fabric**, Fabric Quality **Polo Fabric 170 GSM**.
3. In **Yarn Composition** add two lines: **Cotton Yarn 24/1 – 90 %**, **Polyester Yarn 150D – 10 %**.
4. Purchase tab: **Knit Point Ltd**, price **0.60** per kg. Save.

> **Why the composition:** this is what turns "I need 130 kg of fabric" into "buy 123.57 kg cotton and 13.73 kg
> polyester". It must add up to 100 % — the system refuses to save otherwise.

### Step 12 — Create the dyed fabric ★

1. **New** product **Dyed Polo Fabric**, unit **kg**.
2. Garments tab: Item Type **Dyed Fabric**, **Grey Fabric = Grey Polo Fabric**, Fabric Quality as above.
3. Attributes tab: **Colour → Navy, White**.
4. Purchase tab: **Colour Dyeing Mills**, price **1.30** per kg. Save.

**You will see:** Odoo creates **2 variants** — Navy and White.

> **Why link the grey fabric:** the dyeing plan needs to know what to send to the mill. This link is how it knows.

### Step 13 — Create the trims and packing

**New** product, unit **Units**, vendor **Trims House**, item type **Accessory** (last two: **Packing Material**):

| Name | Cost |
|---|---|
| Main Label | 0.03 |
| Care Label | 0.01 |
| Size Label S / M / L | 0.01 each |
| Sewing Thread 5000 m | 1.10 |
| Polybag | 0.02 |
| Export Carton 5-ply | 0.85 |

> **Why:** a garment is not only fabric. These are what the buyer's price includes and what the store must have
> ready before sewing starts.

### Step 14 — Create the garment ★

1. **Inventory → Products → New**. Name **Polo Shirt PS-100**, unit **Units**, sales price **6.50**.
2. Garments tab: Item Type **Garment**.
3. Attributes tab: **Colour → Navy, White** and **Size → S, M, L**.
4. Save.

**You will see:** **6 variants**, and the product switches itself to the **order grid** with the
**Replenish on Order (MTO) + Manufacture** routes.

> **Why:** one product, six variants. The salesman types a grid instead of six product codes, and each variant gets
> its own production order later.

5. Still on the **Garments** tab, fill **Fabric Consumption**:

| Fabric | Size | kg per piece |
|---|---|---|
| Dyed Polo Fabric | S | 0.18 |
| Dyed Polo Fabric | M | 0.20 |
| Dyed Polo Fabric | L | 0.22 |

> **Why:** this is the single most important table in the system. Everything — fabric, grey fabric, yarn, bags,
> money — is calculated backwards from these three numbers.

6. Fill **Accessory Rules**:

| Component | Method | Factor | Pack size | Rounding | Only size |
|---|---|---|---|---|---|
| Main Label | Per piece | 1 | | | |
| Care Label | Per piece | 1 | | | |
| Sewing Thread 5000 m | Consumption | 150 | 5000 | Round up | |
| Polybag (packing) | Per piece | 1 | | | |
| Export Carton 5-ply (packing) | Per piece | 1 | 50 | Round up | |
| Size Label S / M / L | Per piece | 1 | | | S / M / L |

> **Why the rounding:** thread comes in 5,000 m cones and cartons hold 50 pieces. You cannot buy 0.7 of a cone, so
> the system always rounds those up. **Why "only size":** the S label goes only on the S shirts.

---

### Step 15 — Enter the buyer's order ★

1. Go to **Sales** → **Orders → New**.
2. **Customer**: **ABC Company**.
   > **Why:** the whole order, its costs and its profit will sit under this customer.
3. **Customer Reference**: **ABC-PO-5501**.
   > **Why:** this is *his* PO number. He will quote it in every email; your invoice and packing list must show it.
4. **Delivery Date**: today + 45 days.
   > **Why:** the whole factory calendar is counted backwards from this date.
5. **Order Lines → Add a product → Polo Shirt PS-100**. The **colour × size grid** opens → type **100** in all six
   boxes → Confirm the grid.
   > **Why:** one line per colour and size. This grid is the order, and it becomes the cutting plan and the packing
   > list later.
6. Open the **Other Information** tab → tick **Export Order** → **Export Country: Germany**,
   **Export Reference: EXP-2026-014**, **Cost Centre: EXPORT-DE**, **Shipment / Container: MSKU7712345**,
   **LC Contract: LC-2026-0142**.
   > **Why the LC number here, on the order:** the letter of credit is the payment promise for *this* order. Keeping
   > it on the order means every later document — packing list, delivery, invoice — can carry the same reference, and
   > the bank pays without questions. It is not a company setting, because every order has its own LC.
7. Click **Confirm**.

**You will see:**

| | |
|---|---|
| Order | **S00001** — 6 lines × 100 = **600 pieces = 50 dozen** = **USD 3,900.00** |
| Created by itself | Garment Plan **GP/2026/0001**, project **S00001 - ABC Company** with **13 activities**, cost centre **EXPORT/ABC-COMPANY/S00001**, 6 draft manufacturing orders |

> **Say this:** *"I pressed Confirm once. The plan, the factory calendar, the cost centre and six production orders
> already exist. Nobody typed them."*

### Step 16 — Open the plan and generate the stage plans ★

1. On the order click the **Garment Plan** smart button.
2. Click **Generate Stage Plans**.

**You will see:** four documents — **GFP/2026/0001** (yarn & fabric), **GDP/2026/0001** (dyeing),
**GCP/2026/0001** (cutting), **GFB/2026/0001** (final BOM) — and the first calculation:

> dyed fabric needed **120.00 kg** → grey fabric needed **130.43 kg** (120 ÷ 0.92, the 8 % dyeing loss)

> **Why:** 600 shirts × their size consumption = 120 kg of dyed fabric. The dye mill loses 8 %, so the knitter must
> deliver 130.43 kg. The client sees his own arithmetic appear.

### Step 17 — Yarn requirement and purchase ★

1. Open **GFP/2026/0001**.
2. Tick **Subcontract Knitting** → **Knitter: Knit Point Ltd**.
3. Fill the dates: procurement today, deadline +10 days, production +15, completion +20.
4. Click **Recalculate from Yarn Composition**.

**You will see:**

| | |
|---|---|
| Knitting loss | **5 %** — the rule for this knitter, not the standard 3 % |
| Yarn required | **137.30 kg** (130.43 ÷ 0.95) |
| Cotton Yarn 24/1 (90 %) | **123.57 kg**, with wastage **129.75 kg**, bag 45.36 kg → **3 bags** |
| Polyester Yarn 150D (10 %) | **13.73 kg**, with wastage **14.42 kg** → **1 bag** |

5. On both yarn lines set **Vendor: Star Yarn Traders** and the deadline; on the cotton line set
   **Packaging: Cotton bag 100 lbs**.
6. Click **Check Stock** → free stock is 0, so the system says buy everything.
7. Click **Submit**, then **Approve** (as a manager).

**You will see:** purchase **P00001** to Star Yarn Traders, **461.38** before tax, for **123.58 kg** cotton and
**13.74 kg** polyester — a hundredth above the plan figures, because the module buys what the knitting BOM will
actually consume; buying the plan figure to the last decimal leaves the transfer to the knitter unreservable.

8. Open the purchase → **Confirm Order** → **Receive** → **Validate**.

**You will see:** 123.58 kg cotton and 13.74 kg polyester in stock.

> **Why the approval step:** a planner prepares, a manager approves. Try pressing Approve as the planner user —
> the system refuses. That is the control the client's document asks for.

### Step 18 — Weigh the bags, allocate the yarn ★

1. On the same plan click **Bag Register**.

**You will see:** **4 bags** with their standard weights (3 × 45.36 + 1 × 25).

2. Type the actual weights, and make one bag **0.7 kg short**.

**You will see:** standard 137.30, weighed **136.60**, difference **−0.70 kg**.

> **Why:** that 0.70 kg is money. Now it is on a document with the spinner's name, not in somebody's memory.

3. Click **Allocate Yarn** → a document **GYA/2026/0001** opens with every yarn → click **Issue to Knitter**.
4. When the knitter reports back, type the actual fabric he returned.

**You will see:** allocated **137.30**, expected **130.43** (at 5 %), actual **131.81** → variance **+1.38 kg**.

> **Why:** this is how you know whether a knitter is good, in kilos, per order.

### Step 19 — Knitting and the roll register ★

1. Click **Generate Fabric BOM** → then **Start Knitting**.

**You will see:** purchase **P00002** to Knit Point Ltd, **78.26** before tax.

2. **Confirm** it. Odoo creates the transfer that sends the yarn to the knitter — validate it.
3. Receive **130.44 kg** of grey fabric (what the order says — it covers both dyeing lots) and validate.
4. In the Tracking box type **Wastage 1.20 kg**.
5. Click **Roll Register** → **7 rolls** of 20 kg appear. Type GSM **171** and width **62** on six of them, and
   **GSM 196** on the last one.
6. **Now inspect them:** on the six good rolls press the **✓ (Approve)** button at the end of the row; on roll 007
   press **✗ (Reject)** and pick the defect **Hole**.

**You will see:** roll 007 shows **not within tolerance** (170 ± 5); the *Result* column goes from *To Inspect* to
**Approved** / **Rejected**, and the plan totals become approved **120.00 kg**, rejected **10.44 kg**.

> **Do not skip step 6.** A roll that stays *To Inspect* counts as neither approved nor rejected, and the dye mill
> order in Step 20 will refuse to start — that gate is the point of the roll register. The message tells you exactly
> which tab to go back to.

> **Why:** fabric is bought and claimed roll by roll. A light roll caught here is a claim; the same roll found at
> cutting is your loss.

### Step 20 — Dyeing ★

1. **Garments → Configuration → Lab Dips** → New, one per colour (LD-2026-NAVY, LD-2026-WHITE), dye mill
   **Colour Dyeing Mills** → **Approve** both.
   > **Why:** the buyer approves a small swatch before bulk dyeing. Dyeing 120 kg against an unapproved shade is how
   > factories lose an order.
2. Open **GDP/2026/0001** → Dye Mill **Colour Dyeing Mills**, deadline +28 days.
3. On each colour line pick its **Lab Dip** → **Approve** → **Create Dye-Mill Order**.

**You will see:** purchase **P00003**, **156.00** before tax.

> **If you get "No grey fabric roll … is approved yet":** you have not finished step 19.6 — go back to the
> Yarn & Fabric Plan → *Grey Fabric Rolls* and press **✓** on the rolls you accept. This is the module protecting
> you: fabric that failed inspection never reaches the dye mill. Show it to the client as a feature, then approve
> the rolls and press the button again.

4. **Confirm** it, validate the grey fabric going out, then receive the dyed fabric.

**You will see:** grey sent **130.44**, dyed received **120.00**, wastage **10.44 kg** against **10.44 allowed** —
exactly the 8 % agreed.

5. Click **Roll Register** again for the dyed rolls: **6 rolls**, type the shade per colour, all **Approved**.

### Step 21 — Final BOM and the cost ★

1. Open **GFB/2026/0001** → **Other Cost per Dozen: 3.60** → click **Generate BOM**.
2. On the BOM operations type the minutes per 100 pieces: Cutting **120**, Sewing **900**, Quality **120**,
   Packing **60**.
3. Click **Compute Cost**.

**You will see:**

| Cost per piece | |
|---|---|
| Material | 0.77 |
| Subcontracting | 0.36 |
| Labour | 0.70 |
| Other | 0.30 |
| **Total** | **2.13 per piece · 25.56 per dozen** — sold at 6.50 |

4. **Submit → Approve → Release**.

**You will see:** the **6 manufacturing orders** are confirmed and material reserved.

> **Why release:** until a manager releases, nothing starts on the floor. This is the gate between planning and
> production.

### Step 21b — Buy the trims and packing materials ★

The Final BOM now says exactly what each garment needs. Nothing of it is in your store yet — you created the
products in Step 13 but never bought them. **Without this step the production orders in Step 24 will say
*Not Available*.**

1. **Purchase → Orders → New** → Vendor **Trims House**.
2. Add the lines (these are the quantities the BOM asks for, for 600 shirts):

| Product | Quantity | Where the number comes from |
|---|---|---|
| Main Label | 600 | 1 per piece |
| Care Label | 600 | 1 per piece |
| Polybag | 600 | 1 per piece |
| Size Label S | 200 | 1 per S piece (100 Navy + 100 White) |
| Size Label M | 200 | |
| Size Label L | 200 | |
| Sewing Thread 5000 m | 18 | 150 m per piece → 90,000 m → 18 cones, rounded up |
| Export Carton 5-ply | 12 | 50 pieces per carton |

3. Open the tab **Other Information** → set **Project** = the order project *S00001 - ABC Company*.
   > **Why:** this is what makes a purchase typed by hand belong to this order. The plan picks it up, and the cost
   > appears in the order's profit in Step 26. Without it the trims are just "general purchases".
4. **Confirm Order** → **Receive** → **Validate**.

**You will see:** the purchase on the Garment Plan's *Purchases* button, and the trims in stock.

> **Faster, if you are short of time:** Inventory → Products → each trim → **Update Quantity**. It puts stock in
> without a purchase — fine for a demo, but then the client does not see the trim cost on the order.

### Step 22 — Cutting, marker and bundles ★

This screen has three boxes. Do them in this order and read the result out loud — this is the step the client's
document cares about most.

#### 22a. Open and approve

1. Open **GCP/2026/0001** → click **Approve**.

#### 22b. How many pieces were cut — tab *Colour x Size*

2. On **every** line type **Actual Cut = 102**.
   > **Why 102 and not 100:** a cutter always cuts a few extra, because some pieces will be spoiled later. The
   > system keeps *excess* separate from *good*, so nobody delivers 102 and bills 100.
3. On the two **M** lines type **Rejected = 1**.
   > **Why:** two pieces were cut wrong. Rejected is not the same as excess: rejected fabric is *lost*, excess is
   > still good fabric in the form of extra garments.

**You will see:** required **600**, cut **612**, good **610**, excess **10**, rejected **2**.

#### 22c. The fabric — the reconciliation box

Now four numbers to type. This is the part that catches missing fabric:

| Type this | Value | Why |
|---|---|---|
| **Opening Fabric** | **6.40** | fabric left over from the previous order, already in the store. Without it there are only 120 kg here, and 612 pieces need more than that |
| **Cutting Wastage** | **2.40** | end bits and marker loss — fabric that is gone, but not as garments |
| **Fabric Issued** | **126.40** | what the store actually handed to the cutting floor |
| **Fabric Returned** | **1.60** | what the cutting floor gave back when the job was finished |

**You will see** the system fill the rest:

| Line on screen | Value | What it means |
|---|---|---|
| Received from Dyeing | 120.00 | came from the dyeing plan by itself |
| Available | **126.40** | opening 6.40 + received 120.00 |
| Consumed (good pieces) | **122.00** | 610 good pieces × their size consumption |
| Rejection | **0.40** | the 2 rejected pieces × 0.20 kg |
| **Remaining** | **1.60** | available − consumed − wastage − rejection = what is still in the store |
| **Issue Variance** | **0.00** | issued − consumed − wastage − rejection − returned. **Zero means every kilo is accounted for** |
| Allowed Wastage / Expected | 2 % / **2.53** | the cutting rule applied to what was issued |
| **Wastage Variance** | **−0.13** | we wasted 0.13 kg *less* than the rule allows |

> **Say this:** *"Available minus consumed minus wastage minus rejection equals what is left — 1.60 kg. And what I
> issued equals what came back as garments, waste, rejects and returns: variance zero. If somebody walked out with
> 5 kg of fabric, this line would say −5."*

> **If Remaining goes red (negative):** the floor cut more pieces than the fabric on hand can make. That is the
> system telling the truth, not an error — either the opening fabric is missing, or somebody cut more than planned.

#### 22d. The marker — tab *Markers*   *(optional: skip it if you are short of time)*

**First explain what a marker is — in one breath:**

> *"Fabric is not cut piece by piece. The cutter spreads 40 layers of fabric on a long table, puts one paper
> pattern on top — that pattern is the marker — and cuts through all 40 layers at once. If the pattern holds
> 1 small + 2 medium + 1 large, then one cut gives 4 garments per layer, 160 garments in total."*

**Then create it. The marker screen has two parts: the fields at the top, and the size ratio table below them.**

This is what the form looks like — the names in **bold** are exactly the labels on your screen:

```
┌─ Marker ───────────────────────────────────────────────────────────────────────┐
│  Marker No.        MK-01          │  Layers (plies)          40                │
│  Colour            Navy           │  Marker Efficiency (%)   86.00             │
│  Fabric            Dyed Polo…     │  Pieces per Layer        4    (calculated) │
│  Lay Length (m)    6.00           │  Pieces Cut              160  (calculated) │
│  Marker Width (in) 62.00          │  Fabric Used (kg)        24.00             │
│                                   │  KG per Piece            0.1500 (calculated)│
├────────────────────────────────────────────────────────────────────────────────┤
│  Size Ratio of One Layer                                                       │
│    Size   Pieces of this Size                                                  │
│    S      1                                                                    │
│    M      2                                                                    │
│    L      1                                                                    │
└────────────────────────────────────────────────────────────────────────────────┘
```

1. Tab **Markers** → click **Add a line** → **the form above opens** (it does not fit in one row, which is why the
   ratio cannot be typed in the list).
2. Fill the fields at the top:

| Field label on screen | Type this | What it means |
|---|---|---|
| **Marker No.** | MK-01 | your own number for this lay |
| **Colour** | Navy | one lay is one colour |
| **Fabric** | Dyed Polo Fabric (Navy) | which fabric is on the table (optional) |
| **Lay Length (m)** | 6.00 | how long the fabric lay on the table is |
| **Marker Width (inch)** | 62.00 | the fabric width the pattern was made for |
| **Layers (plies)** | 40 | how many layers of fabric are spread on the table |
| **Marker Efficiency (%)** | 86.00 | how much of the fabric the pattern covers; the rest is the gaps between the pieces |
| **Fabric Used (kg)** | 24.00 | what this whole lay weighed |

3. Below them, in the table **Size Ratio of One Layer**, click *Add a line* three times:

| Size | Pieces of this Size |
|---|---|
| S | 1 |
| M | 2 |
| L | 1 |

4. Click **Save**.

**You will see three fields fill themselves:**

| Field label on screen | Value | How it is calculated |
|---|---|---|
| **Pieces per Layer** | **4** | 1 + 2 + 1 from the ratio table |
| **Pieces Cut** | **160** | 4 × 40 layers |
| **KG per Piece** | **0.1500** | 24.00 kg ÷ 160 pieces |

> **Why it matters:** 0.1500 kg is what this lay *really* used per piece. Your plan assumed 0.18–0.22 kg per piece.
> That comparison is how a cutting manager finds out whether his consumption figures are honest.

> **If the marker shows Pieces Cut 0:** the **Size Ratio of One Layer** table is empty. The list column *Size Ratio*
> will say **"no size ratio yet"** and the form shows an orange warning. Open the marker and add the three rows.

> **The list columns are narrow** — Odoo cuts the names (*Lay Length (…*, *Marker Widt…*, *Marker Effici…*). Hover
> over a column title to read the full name, or open the marker to see them all.

#### 22e. Close the stage

7. **Complete Cutting** → **Post to Production Orders** → **Reconcile** → **Register Cut Pieces**.

**You will see:** **36 bundles** holding **612 pieces**, each sitting in the **WH/Cutting** location; the rejected
pieces' fabric is scrapped against the production order.

> **Why bundles:** between cutting and sewing the panels are the most expensive thing in the factory and the easiest
> to lose. Now every bundle has a number and an address.

### Step 23 — Embroidery ★   *(optional stage — skip it if the garment has no embroidery)*

**What this stage is:** the cut panels leave your factory, go to an embroidery house, and come back embroidered.
They leave as **pieces**, not kilos. Everything here is about counting them out and counting them back in.

#### 23a. Create the plan

1. **Garments → Embroidery / Printing → Embroidery / Printing Plans → New**.
2. Fill the header:

| Field label on screen | Type this | Why |
|---|---|---|
| **Garment Plan** | GP/2026/0001 | which order these panels belong to. Sales Order and Customer fill themselves |
| **Process** | Embroidery | the same screen also handles Printing and Washing |
| **Process Type** | *(leave empty, or pick one)* | your own list from Configuration → Process Types, e.g. *Flat embroidery* |
| **Vendor** | Fine Embroidery | who does the work |
| **Service** | *(leave empty)* | the service product used on the purchase order; empty means the module uses one called *Embroidery* |
| **Deadline** | today + 32 days | when the panels must be back |

3. **Save** (the cloud icon, or Ctrl+S).

> **Why save first:** the next button reads the order lines of the plan, so the document must exist.

#### 23b. Fill the table with the order's colours and sizes

4. Press **Add Colours & Sizes** in the header.

**You will see:** the *Colour x Size* table fills with **6 lines** — Navy S/M/L and White S/M/L — each with
**Planned = 100**, taken from the order.

> **Do not add lines by hand.** Each line must point at a line of the order (the *Order Line* column). The button
> does that for you. If the table is empty, the blue box on the tab tells you which button to press.

5. In the **Rate per Piece** column type **0.30** on every line.
   > **Why:** this is what the vendor charges per piece. The *Cost* column and the purchase order come from it.

#### 23c. Send the vendor order

6. Press **Approve** (manager), then **Create Vendor Order**.

**You will see:** purchase **P00004** to Fine Embroidery, **180.00** before tax (600 pieces × 0.30), carrying the
Garment Plan, the Sales Order and the order Project — so this cost lands on this order's profit.

#### 23d. Count the panels out, and back in

7. When the bundles leave, type in each line:

| Column | Value | Meaning |
|---|---|---|
| **Sent** | 100 | pieces that physically left the factory |
| **Sent On** | today | the date they left |

**You will see:** the status bar moves from *Approved* to **Sent to Vendor**.

8. When they come back, the quickest way is the header button **Receive All**: it fills **Received = Sent −
   Rejected** on every open line and stamps today's date. Or type it by hand on each line:

| Column | Navy S / M / L, White S / M | White L (and the second L line) | Meaning |
|---|---|---|---|
| **Received** | 100 | **98** | good pieces that came back |
| **Rejected** | 0 | **2** | spoiled by the vendor |
| **Defects** | — | Miss stitch | what was wrong |
| **Quality** | Approved | Approved | your inspection result |
| **Received On** | today | today | when they came back |

**You will see:**

| | |
|---|---|
| Sent Pcs | **600** |
| Received Pcs | **596** |
| Rejected Pcs | **4** |
| Balance | **0** — nothing is still sitting at the vendor |
| Process Cost | **178.80** (596 good pieces × 0.30 — you pay for what came back) |
| Status | moves by itself to **Received** |

> **Received is the column between *Sent* and *Rejected*.** **Received + Rejected must equal Sent** — otherwise the
> difference stays in **Balance**, which means the system still believes those pieces are at the vendor. The blue
> box on the tab says the same thing while any line is still open.

> **Why Balance matters:** if you sent 600 and only 560 came back, Balance says **40**. That is 40 garments you
> cannot sew, found today instead of at packing time.

#### 23e. Print it

9. Press **PDF** — the sheet that travels with the bundles and that the vendor signs.

### Step 24 — Production ★

#### 24a. Find *your* six orders

The menu shows the manufacturing orders of **every** garment order in the database, so first find yours:

| Way | Where to click |
|---|---|
| **From the order (simplest)** | on the **Garment Plan**, the smart button **Production** at the top right. It opens only this order's orders |
| From the menu | **Garments → Production → Manufacturing Orders** — the list is **grouped by Garment Plan**, so open the group **GP/2026/0001**. There is a *Garment Plan* column and a *Garment Plan* filter in the search box too |
| Work orders only | **Garments → Production → Work Orders** |

> **Why your plan shows a bigger count than 6:** knitting and dyeing are subcontracting, and Odoo creates a
> manufacturing order at the subcontractor for each of them. Six of the orders are your garments; the others belong
> to the knitter and the dye mill. Say that before the client asks.

#### 24b. Why some orders say *Draft*

An order is **Draft** until its **Final BOM is released** (Step 21). Draft means "planned, not started": no work
orders yet, no material reserved.

- Orders from **your** plan are **Confirmed** — you released the BOM in Step 21.
- Orders you may see in Draft belong to other, unfinished plans in the database.

> **This is the gate the client asked for:** nothing starts on the floor until a manager releases it.

#### 24c. The list you are looking at is **orders**, not steps

This is the part everybody trips on, so say it out loud:

```
Garment Plan  GP/2026/0001
   ├── Manufacturing Order  Polo Shirt PS-100 (Navy, S)   ← one order per colour and size
   │        ├── Work order 1   Cutting
   │        ├── Work order 2   Sewing
   │        ├── Work order 3   Quality Check
   │        └── Work order 4   Packing
   ├── Manufacturing Order  Polo Shirt PS-100 (Navy, M)   → the same four steps
   ├── … four more …
   └── plus the knitting and dyeing orders at the subcontractors
```

**Cutting, Sewing, Quality Check and Packing are not six separate orders.** They are the four **work orders inside
each** manufacturing order. The list of orders shows colours and sizes; the four steps are one level down.

Two ways to see them:

| Way | What you get |
|---|---|
| Open one manufacturing order → tab **Work Orders** | the four steps of that one garment |
| **Garments → Production → Work Orders** | every step of every order, **grouped by manufacturing order**, so you read *Navy S: Cutting, Sewing, Quality Check, Packing*, then *Navy M: …* |

#### 24d. Look inside one order

1. Open one of your orders, for example **Polo Shirt PS-100 (Navy, M)**.
2. Tab **Work Orders**: **Cutting → Sewing → Quality Check → Packing**, each on its work centre.
   > **Why:** these are the four stations on the floor. An operator starts and finishes them on a tablet
   > (Manufacturing → Shop Floor), and the minutes they take become the labour cost you saw in Step 21.
3. Tab **Components**: the fabric, labels, thread and polybag from the Final BOM, reserved for this order.

#### 24e. The inspections — do them as a list, not one dialog at a time

When you press *Produce All*, Odoo opens the quality check of that order in a dialog (*Validate / Next*). With six
orders and several checkpoints that is a dozen dialogs, which looks terrible in a demonstration.

**Use a list instead.** Two ways:

| From | Where |
|---|---|
| One order | on the manufacturing order, the smart button **Inspections** — only that order's checks |
| All orders | **Garments → Quality → Quality Checks** |

1. The list opens on **To Do**, **grouped by manufacturing order**, so you see every inspection of the order in one
   place: what it is, which product, which order, who checked it and when. Filters: *To Do · Passed · Failed*, and
   group by status, order, transfer or checkpoint. (The Quality app's own list has the same filters now, plus a
   *Garment Orders* one to hide everything else.)
2. Tick the rows you have inspected (or the group's checkbox to take all of them).
3. **Actions → Pass selected checks** — or press **✓** on a single row, **✗** to fail one.

**You will see:** the rows turn green with your name and the date; failed ones turn red and the goods go to the
**Rejected** location.

> **Say it:** *"Every inspection is a record with a name and a date on it — not a tick in somebody's notebook.
> And the foreman can clear a whole order's checks in one action instead of twelve pop-ups."*

#### 24f. Produce them

4. In the order set **Quantity Produced = 100** and press **Produce All** (or start and finish each work order).
   The **final garment inspection** appears as a quality check before the order closes.
5. Repeat for the other five orders.

**You will see:** 6 orders **Done**; on the Garment Plan the *Order Lines* tab shows **Produced 100** for every
colour and size, and **Finished Goods** turns green in the status strip.

#### What *Not Available* means (you will see it, and it is not a bug)

**Component Status: Not Available** means Odoo cannot reserve everything the BOM asks for. Look at the
**Components** tab: each line says *Not Available* until that product is in stock.

| Line | Why it can be red | What to do |
|---|---|---|
| Main Label, Care Label, Size Label, Polybag, Thread, Carton | never bought | do **Step 21b** — buy them from Trims House and receive them |
| Dyed Polo Fabric | cutting already posted what it really consumed; the rest of the BOM quantity is still asked for | normal when you cut fewer pieces than the order quantity — produce the quantity you actually cut, or adjust the line |

After receiving the trims press **Check availability** on the order: the red turns to *Available* and **Produce All**
works.

> **Say it to the client:** *"The system refuses to pretend. It will not close a garment order while the labels are
> still at the supplier."*

### Step 25 — Packing and the export packing list ★

1. **Garments → Packing & Export → Packing Plans → New** → plan GP/2026/0001, carton **Export carton 60×40×30**,
   shipment date +44 days.
2. Click **Number the Cartons**. The 600 pieces are split colour by colour and size by size, 50 to a carton.
3. Now the weights. **Net KG is the weight of the garments inside one carton** — not the shipment. A polo shirt
   weighs 0.20 kg, so a carton of 50 holds 10 kg, and the 12 cartons together make 120 kg.
   You have two ways:
   - **the quick way (use this in the demonstration):** in the **Cartons** tab type **Weight per Garment (kg) =
     0.20**, then press **Estimate Weights** in the header. Every carton is filled at once (50 × 0.20 = 10.000).
   - **the store's way:** type the **Net KG** of each carton from the scale. The button never touches a carton
     that already has a weight, so a corrected carton stays corrected.

   **Gross KG** fills itself: net + the empty carton (0.8 kg) = 10.800.
4. **Mark Packed** → **Packing List PDF**.

**You will see:** **12 cartons** (600 ÷ 50), each net **10.0 kg** / gross **10.8 kg**, shipment net **120.0 kg**,
gross **129.6 kg** (12 × 0.8 kg of carton), **0.864 CBM**, and the PDF that goes to the bank and the forwarder.

> **Why the weight is not already on the product:** Odoo keeps `weight` on each **variant** — Black S, Black M,
> White L… For a polo in 2 colours × 3 sizes that is 6 products to edit before you can pack. The one number on
> the packing plan replaces them; if you do fill the variants (real garments differ by size), the button uses
> the variant weight and the plan number is only the fallback.

> **Why here and not in Excel:** these weights come from the same production data as everything else. An Excel
> packing list that disagrees with the invoice is how payment gets delayed.

### Step 26 — Delivery and invoice ★

Everything so far was in **Garments**. These last two documents are standard Odoo — the delivery lives in
**Inventory**, the invoice in **Sales / Accounting** — and you reach both **from the order**, without hunting in
those apps.

#### 26a. Open the delivery

Three ways in, all the same document:

| From | Where to click |
|---|---|
| **The Garment Plan** | smart button **Transfers** at the top right → open the one whose type is *Delivery Orders* (`WH/OUT/…`) |
| The sales order | **Sales → Orders → S00001** → smart button **Delivery** |
| Inventory | **Inventory → Overview → Delivery Orders → To Do** → `WH/OUT/…` for ABC Company |

#### 26b. Show the control (the part the client remembers)

1. On a line, set **Quantity** to **700** (more than the 600 you produced).
2. Press **Validate**.

**You will see:** the module refuses, and the message names the order, the colour and size, and how many were
really produced.

> **Why:** shipping more than you made makes the packing list, the invoice and the bill of lading disagree, and a
> letter of credit is paid against documents that agree. This block is the cheapest insurance in the whole system.

3. Put the quantity back to **100** per line (600 in total) and press **Validate**.

> **If a manager must ship anyway** (a genuine case: goods came back from another order), a user with the
> **Delivery Override** role can validate it. Log in as that user to show it — the block is a control, not a wall.

**You will see:** the delivery is **Done**, and on the Garment Plan *Delivery* turns green and the current stage
becomes **Delivered**.

#### 26c. Invoice the order

1. Go back to the **sales order** (Garment Plan → smart button **Sales Order**, or Sales → Orders → S00001).
2. Press **Create Invoice** → keep *Regular invoice* → **Create Draft Invoice**.
3. On the draft invoice press **Confirm**.

**You will see:** invoice **INV/2026/00001** for **3,900.00**, and the sales order marked *Fully Invoiced*.

#### 26d. The money, on one screen

On the Garment Plan press **Profitability** (or open the **Order Project**).

**You will see** the revenue of this order against everything you bought for it: yarn **461.38**, knitting
**78.26**, dyeing **156.00**, embroidery **180.00**, plus the trims from Step 21b, the labour of the work orders and
the *other cost per dozen* from the Final BOM.

> **Say it:** *"This is the number the factory usually finds out three months later from the accountant. Here it is
> the same day the order ships, per order, without anybody preparing a report."*

### Step 27 — The reports, with the numbers they just watched ★

**Garments → Reporting**:

| Open | They will see |
|---|---|
| **Wastage Analysis** | knitting allowed 6.52 kg, actual 1.20 → **−5.32**; dyeing allowed 10.44, actual 10.44 → **0.00**; cutting allowed 2.52, actual 2.40 → **−0.12** |
| **Production Tracking** | nine stage rows for this order, all **Completed** |
| **Vendor Performance** | Star Yarn 2 of 2 lines on time, Colour Dyeing 2 of 2, Knit Point 1 of 1 |
| **Yarn Bag Register** | the **−0.70 kg** claim on the spinner |
| **Fabric Roll Register** | roll 007 rejected at 196 GSM |
| Any of them | tick the rows → **Print** → PDF |

> **Say this:** *"Every number on these screens was typed by me in front of you, or calculated by the system from
> what I typed. Nothing came from a spreadsheet."*

---

### If you are short of time

- Do only the ★ steps: customer, vendors, colours/sizes, fabric quality, losses, the garment product, the order,
  the plan, yarn, bags, knitting + rolls, dyeing, cost, cutting, embroidery, packing, invoice, reports — about
  25 minutes.
- Or build the same order in two minutes with the script, then demonstrate on it:
  `tools/shell.sh <database> < tools/demo_from_scratch.py` — it types exactly the values in these steps.
- To start again: new database, install the module, back to Step 1.

### The five sentences to close with

1. *"Everything you saw came from an empty database — I typed it in front of you."*
2. *"Your yarn requirement was 137.30 kg because this knitter is allowed 5 %. Change the rule, the number changes."*
3. *"The short bag, the 196 GSM roll and the two rejected pieces all sit on documents with a supplier's name."*
4. *"The packing list your bank reads was built from production, not typed again."*
5. *"This order costs 2.13 a piece against 6.50 sold — and now you can see that for every order."*

---

### Alternative — if you must present on ready-made data

Twenty minutes only, or an audience that wants the wide view instead of the data entry? Load the demo database
(**Garments → Configuration → Load Demo Data**): nine orders, one at each stage, with bags, rolls, embroidery,
packing and a rejection already in place. Then walk the same stages on order **GP/2026/0009**:

| Open | Point at |
|---|---|
| Sales → S00009 | colour × size grid, export and LC fields, Garment Plan button |
| Garment Plan GP/2026/0009 | the nine-stage status strip, quantities per colour and size, smart buttons |
| Yarn & Fabric plan | yarn required, allowed wastage, bags, bag register, allocation variance |
| Roll register | GSM, width, tolerance, approved and rejected kilos |
| Dyeing plan | colour lines, lab dips, sent / received / wastage against the allowed % |
| Final BOM | cost per piece by material, subcontracting, labour, other |
| Cutting plan | cut, good, excess, rejected; issued / consumed / returned; markers; bundles |
| Embroidery plan | sent, received, rejected, cost |
| Packing plan | cartons, weights, CBM, packing list PDF |
| Reporting | Dashboard, Production Tracking, Wastage Analysis, Vendor Performance |

## Part 5 — Reports and dashboards (the last 15 minutes of the demo)

Every report opens as a **list** (export to Excel), most also as **pivot** or **graph**, and **all of them print as
PDF**: tick the rows → *Print*. Every document also has its own **PDF button** in the header.

| Menu | The question it answers | What to point at | Client reference |
|---|---|---|---|
| **Dashboard** | What is running and what is each order waiting for? | cards by current stage; switch to graph | point 59 |
| Order Status | Where is every order pending? | kanban by stage | spec §35 |
| Production Planning | Which colour/size of which order is at which stage, and is it late? | delay column | spec §36 RPT-1 |
| Yarn Requirement | How much yarn, how many bags, what to buy? | bags and procurement qty | spec §11, point 9 |
| Yarn Procurement | Which yarn orders are open, received, overdue? | balance and dates | spec §11 |
| Fabric Planning | Required vs sent vs received vs **approved / rejected** | the two new columns | spec §11, point 25 |
| **Yarn Bag Register** | Which bags were short, and by how much? | difference column, group by spinner | point 13 |
| **Fabric Roll Register** | Which rolls failed, and why? | GSM / width / tolerance / defects | points 23, 24, 30 |
| Time & Action | Which activities are late? | delay, Gantt | spec §15 |
| Dyeing · Dye-Mill Vendors | Which colours are short; which mill wastes most? | wastage per mill | spec §21 |
| Cutting | Excess, rejection, fabric left | reconciliation | spec §25–§26 |
| **Embroidery / Printing** | Pieces at the vendor, rejected, cost | balance column | points 38, 39 |
| **Cartons** | Every carton of every shipment | weights and CBM | point 49 |
| BOM Cost | What does one garment cost, by material / subcontract / labour? | cost per piece and dozen | spec §31 |
| **Production Tracking** | One row per order **and stage** — the tracking sheet | group by stage, filter *Pending* | point 61 |
| **Wastage Analysis** | Allowed wastage against actual, per process and vendor | the **Variance** column | points 17, 28, 62 |
| **Vendor Performance** | Who delivers on time, how long they take, what is pending | on time / received lines | point 63 |

**Wastage Analysis — the screen to finish the demo with.** For the tour order:

| Document | Process | Base | Allowed | Allowed kg | Actual kg | Variance |
|---|---|---|---|---|---|---|
| GFP/2026/0010 | knitting | 741.85 | 4.50 % | 33.38 | 3.71 | **−29.67** |
| GFP/2026/0011 | knitting | 65.22 | 3.00 % | 1.96 | 0.33 | −1.63 |
| GDP/2026/0008 | dyeing | 807.12 | 8.00 % | 64.57 | 64.62 | +0.05 |
| GCP/2026/0008 | cutting | 795.54 | 2.00 % | 15.91 | 7.58 | −8.33 |

> *"A negative variance is money you kept. A positive one is money that left the building, with the name of the
> process and the supplier beside it. This one screen is the reason the client's second document was written."*

**Vendor Performance — read it honestly.** *Lines* counts every purchase line; *Received Lines* counts the ones whose
goods actually arrived; on-time % = On Time ÷ Received Lines. Service orders (embroidery, printing) have no goods
receipt, so they show under *Lines* but not under *Received Lines* — their timing is measured on the
embroidery plan's own sent / received dates instead.

---

## Part 6 — "Is everything from our documents there?"

Two documents, two tables. Keep the status PDF (`Garments_83_Points_Status.pdf`) open beside you.

### 6.1 First document — *Garments Manufactring Planning Module.docx* (42 sections)

| Client sections | Subject | Where you showed it |
|---|---|---|
| §1–§2 | Purpose, overall flow | Part 1 + the Garment Plan status strip |
| §3–§4 | Sales order integration, automatic BOM and MO | Stage 1, Stage 7 |
| §5 | Planning module, five stages | Stage 2 |
| §6–§11 | Stage 1: yarn and grey fabric, calculation, purchase, fabric BOM, subcontracting, reports | Stage 3, 3b, 4 |
| §12–§15 | Stage 2: Time & Action, tasks, dates, Gantt | Stage 5 |
| §16–§21 | Stage 3: dyeing by variant and colour, lab dips, subcontracting, reports | Stage 6 |
| §22–§26 | Stage 4: cutting by colour and size, consumption, excess and rejection, reconciliation | Stage 9 |
| §27–§31 | Stage 5: final BOM, accessory rules, hierarchy, cost report | Stage 7 |
| §32–§33 | Manufacturing order, production completion | Stage 10 |
| §34 | Delivery logic and control | Stage 11 |
| §35 | End-to-end status tracking | Stage 2 + Order Status |
| §36 | The eight key reports | Part 5 |
| §37 | Approval workflow | Stage 3 (approve as manager) |
| §38 | Master data | Part 3 |
| §39 | Business controls and traceability | Stage 3b, 4, 13 |
| §40–§41 | Architecture, standard documents | Part 1.4 |
| §42 | Analytic account, export fields, profitability | Stage 1, Stage 12 |

### 6.2 Second document — *Detail Garmnets Development Project.docx* (84 points)

**All 84 points are built.** Grouped by where you demonstrate them:

| Points | Subject | Demonstrated in |
|---|---|---|
| 1–7 | Architecture, menus, data model, plan header, variant matrix, stage statuses | Part 2.2, Stage 1–2 |
| 8–10 | Yarn requirement and purchase | Stage 3 |
| 11, 13, 14, 18 | LBS packaging, bag register, allocation, yarn return | Stage 3b |
| 12, 79 | Lot tracking yarn → fabric → garment | Part 2.3 (setting) + Stage 4 |
| 15–17, 19–22, 25 | Knitting, fabric BOM, production report, partial receipts | Stage 4 + Wastage Analysis |
| 20, 21, 23, 24, 30 | Fabric development PO, quality master, roll inspection | Stage 4, Stage 6 |
| 26–29 | Dyeing from approved grey, allocation per colour, wastage, dye order | Stage 6 |
| 31–35 | Cutting plan, marker, wastage, cut piece inventory | Stage 9 |
| 36–39 | Embroidery / printing stage | Stage 9b |
| 40–47 | Manufacturing, BOM, variants, MO status, finished goods, SO status | Stage 7, 10 |
| 48–50 | Packing plan, packing list, export delivery | Stage 10b |
| 51, 78 | Leftover and stage locations | Part 2.4, Stage 9 |
| 52–54 | Rejected stock workflow, nine checkpoints, defect master | Stage 13, Part 3.6 |
| 55–57 | Project per order, automatic tasks, task status | Stage 5 |
| 58–63 | Dashboards, reports A–G, tracking, wastage, vendor performance | Part 5 |
| 64–65, 80 | Profitability, analytic structure, costing | Stage 12 |
| 66–67 | Configuration masters, wastage rule master | Part 3.6, 3.7 |
| 68–71 | Approval workflow, 13 roles, access, audit trail | Part 2.6 + Stage 3 |
| 72–77, 81–83 | Technical architecture, models, relationships, automation, subcontracting | Part 1.4 (say it, do not show code) |
| 84 | Final menu structure | Part 2.2 |

---

## Part 7 — Benefits, and what is honestly not there

### 7.1 The benefit in money, not adjectives

Use the client's own order size. A factory doing **USD 10 million** of export a year, with material at about 60 % of
sales (USD 6 million), gains this much from each control:

| Control | Realistic saving | On USD 6 m of material | Where it comes from |
|---|---|---|---|
| Bag weights checked and claimed | 0.3 % of yarn | ~ USD 7,000 | Bag register: the demo order alone showed −4.50 kg on 22 bags |
| Knitter yield measured against the rule | 0.5 % of yarn | ~ USD 12,000 | Yarn allocation variance per knitter |
| Dye-mill loss compared with the agreed % | 0.5 % of fabric | ~ USD 15,000 | Wastage Analysis, per mill |
| Cutting reconciliation and leftover kept | 0.5 % of fabric | ~ USD 15,000 | Issued / consumed / returned / remaining |
| Embroidery pieces counted out and in | 0.2 % of pieces | ~ USD 5,000 | Embroidery plan balance |
| Shipment documents right the first time | 1 delayed LC avoided | days of cash | Packing list from production data |
| **Orders costed individually** | pricing decisions | the largest of all | Order profitability |

> *"I am not promising a miracle. I am promising that six leaks get a number and an owner. If the factory closes half
> of them, the software has paid for itself in the first season."*

Plus the benefits that are not money but are the reason buyers stay:

- **Answering a buyer in five minutes** — "which roll, which lot, which inspection" — instead of two days of phone calls.
- **Passing a buyer's audit** with inspection records, declared subcontractors and rejection decisions.
- **One version of the truth**: the planning numbers and the accounting numbers are the same documents.

### 7.2 What the module does not do (say this before the client finds it)

| Not there | Why | What to do if the client wants it |
|---|---|---|
| Per-operation sewing waste field | Sewing losses are standard Odoo scrap on the production order plus the final inspection | Change request: a small model per operation |
| A separate "loss account" per stage in accounting | Losses stay on the order's cost, which is where they belong for profit | Change request: analytic distribution per stage |
| What happens **inside** the knitter's factory | We only see what went out and what came back | Nothing can fix this except the vendor's own system |
| Machine-level planning (which knitting machine, which needle) | Out of scope of both documents | Change request, or Odoo's own work-centre capacity |
| Payroll, HR, attendance | Different product | Odoo has its own apps |
| Barcode scanning on the floor | Not requested in either document | Odoo Barcode app + a small integration; quotable |
| Mobile app | Not requested; Odoo's web screens work on a tablet | — |
| Automatic buyer EDI / portal integration | Not requested | Quotable per buyer |

Two items are **settings, not gaps**, and it is worth saying so:
**lot tracking** is off until the factory switches it on (it makes every receipt ask for a lot), and the
**three-step receipt inspection** is off until the factory has an inspection area.

### 7.3 What the factory must bring for a real go-live

| # | What | Why it matters |
|---|---|---|
| 1 | Product list: yarns, fabrics, trims, packing, garments | nothing calculates without them |
| 2 | Yarn composition per fabric (%) | yarn requirement |
| 3 | Size-wise consumption (kg per piece per size) | fabric requirement and cutting |
| 4 | Accessory rules per style | BOM and trim buying |
| 5 | Agreed loss percentages, and any per-vendor exceptions | every plan and the wastage analysis |
| 6 | Fabric qualities with GSM and width tolerances | roll inspection |
| 7 | Carton types with sizes and pieces per carton | packing and CBM |
| 8 | Vendor list with roles (spinner, knitter, dye mill, embroidery, trims) | orders and vendor performance |
| 9 | Opening stock of yarn and fabric | first orders buy only the difference |
| 10 | Who approves what (the 14 roles) | approvals and audit trail |

Items 1–4 are the ones that take real time; the rest is an afternoon. The Excel **import templates** in the module
cover items 1–4.

---

## Part 8 — Questions you will be asked, and the answers

| Question | Answer |
|---|---|
| "Is this standard Odoo or your own software?" | Standard Odoo 19 Enterprise, plus one module that plans and controls. Purchases, transfers, manufacturing, accounting and quality are all standard — that is why the accounts always agree with the plan. |
| "Will it survive an Odoo upgrade?" | It follows Odoo's own patterns and stores nothing twice. An upgrade is a normal module upgrade, not a rebuild. |
| "Can we use it for woven, not knit?" | Yes for the planning, cutting, embroidery, packing and reporting. The yarn → knitting chain is knit-specific; a woven factory buys fabric instead and starts at dyeing or cutting. |
| "Can two fabrics be in one garment?" | Yes — Fabric 1 and Fabric 2 (body and rib in the demo hoodie), each with its own plan and consumption. |
| "Our losses are different for each vendor and they change every season." | That is exactly the wastage rule: per process, fabric type, product, vendor and **date range**. Old orders keep the rule they were planned with. |
| "We buy yarn in pounds." | The yarn packaging master takes LBS (100 lbs = 45.36 kg) and the module counts bags in kilos. |
| "Who can approve? Can a planner approve his own plan?" | No. Approval is a manager role, and the document records who approved and when. |
| "What if the buyer changes the order after we started?" | The plan can be **re-planned**: the old plan is superseded, a new revision takes over the documents, and the history stays. |
| "Can we see how much fabric is left after cutting?" | Yes — the reconciliation line, to the kilo, and the leftover has its own stock location. |
| "Can we print everything?" | Every document has a PDF button; every report screen prints the same layout for the rows you select; any list exports to Excel. |
| "How long to install at our factory?" | Installation and configuration: one day. Master data: the factory's own work, usually one to two weeks. Then a pilot on two or three live orders. |
| "How many users?" | Odoo Enterprise is licensed per user; the module itself has no per-user limit. |
| "Can it run on Odoo Online?" | No — custom modules need Odoo.sh or your own server. |
| "What about the data we already have?" | Excel import templates for products, compositions, consumption and accessory rules. |
| "What happens if the internet goes down in the factory?" | Odoo is a server application: the floor needs the network. Work orders can be recorded afterwards; the documents do not lose their sequence. |
| "Can we add a stage later, say washing?" | Washing is already a **process type** on the embroidery / printing plan. A genuinely new stage is a change request, and the structure is built to take one. |
| "What if we don't want to use the roll register / bag register?" | Then don't — they are optional documents. The flow works without them, you just lose those two claims. |
| "Do you give the source code?" | That is a commercial question for the licence, not a technical limit — the module is a normal Odoo addon folder. |
| "Who supports it after go-live?" | The agreed support terms — response and fix times are in the service agreement, separate from this demonstration. |

---

## Part 9 — Demo day: checklist, reset and troubleshooting

### 9.1 Thirty minutes before

- [ ] Server running, database `garment_demo` open, logged in as administrator in one tab and `garment.manager` in another
- [ ] Demo data loaded (9 orders — check Garments → Planning → Order Status shows all nine columns)
- [ ] PDFs on the desktop: **Garments_83_Points_Status.pdf**, **Garments_Planning_How_To_Use.pdf**, this guide
- [ ] The client's own two documents open, so you can point at the section you are showing
- [ ] Browser zoom at 80–90 % so wide tables fit; hide bookmarks bar
- [ ] One order ready at each stage you plan to show (list in Part 4 header)
- [ ] Printer / PDF viewer ready — you will print at least the packing list and the wastage analysis

### 9.2 Order of the room

1. Business first (Part 1) — no screen. 5 minutes.
2. The plan and the status strip (Stage 2) — the picture of the whole thing. 5 minutes.
3. The chain, stage by stage (Stages 3 → 13), at the speed the room wants.
4. Reports and the dashboard (Part 5) — finish on **Wastage Analysis**.
5. Coverage tables (Part 6) if the client asks "is everything there".
6. Benefits and honest gaps (Part 7). Never end on a feature; end on the money.

### 9.3 Resetting between demonstrations

The demo database can be rebuilt in about four minutes: drop it, copy the empty template, install the module,
run *Load Demo Data*. Never demonstrate on a database where somebody has been experimenting — half-finished orders
make the status strip look wrong.

### 9.4 If something goes wrong

| Symptom | Cause | What to do in front of the client |
|---|---|---|
| A button seems to do nothing | The result is in a tab, not on screen | Every action shows a green message naming what it created — read it out and open that tab |
| You closed a plan by mistake | *Close Plan* is one click away | As a Planning Manager press **Reopen Plan** on the closed plan; the order continues where it stopped |
| "Only a Garment Planning Manager can approve" | You are logged in as planner | Say *"that is the control working"*, switch user, continue |
| *Create Dye-Mill Order* refuses | No grey roll approved yet | Say *"the gate is doing its job"*, approve a roll, continue |
| Delivery blocked | Quantity above produced | Show the message, then the override user |
| A report menu opens a pivot and you wanted the PDF | Switch to list view first, tick rows, then Print | |
| Quality window has no *Pass* button | Odoo's instruction checks use **Validate / Next / Discard** | Press Validate |
| Numbers differ from this guide | Different data | Say so — the method is what you are demonstrating, not the digits |

---

### Where to go next

| You want | Open |
|---|---|
| The click-by-click exercise the client can repeat themselves | `Garments_Planning_How_To_Use.pdf` (Parts 1–4, Steps 0–12 with the new stages) |
| The recording script for a video | `Garments_Demo_Recording_Script.pdf` |
| The point-by-point answer to the second client document | `Garments_83_Points_Status.pdf` |
| Everything in one file | `Garments_Planning_Complete_Documentation.pdf` |
| What installing does, in detail | `11_INSTALL_AND_SETUP.md` |

*Prepared by Rafiur Rahman Rafit · +8801558255612 · module `dotbd_garment_planning` 19.0.3.7.0 · 17 September 2026.*
