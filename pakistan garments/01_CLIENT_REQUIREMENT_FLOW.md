# 01 — Client Requirement & Garment Plan Flow

| | |
|---|---|
| Source | `Garments Manufactring Planning Module.docx` (42 sections), received via WhatsApp from the partner, 2026-09-14 |
| Target platform | Odoo 19 |
| Client | A software company acting as partner / middleman for the end client (garment manufacturer) |
| Commitment | Solution document + partner quotation **before 11:00 on 2026-09-15** |
| Delivery | End client promised 2 months → we commit **4 weeks build + 4 weeks acceptance support** |
| Module | One module `dotbd_garment_planning`, international version (no country-specific logic) |
| Status | Module built 2026-09-14, now v19.0.1.3.0 (2026-09-15): `addons/dotbd_garment_planning`, all requirement IDs implemented and tested (05_TODO), hands-on guide checked on new data with screenshots (`screenshots/`); client workshop answers pending |

## 0. Client document map (§ = section, p = page)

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

## 1. What the client wants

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

## 2. End-to-end flow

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

## 3. Requirements by area

### 3.1 Sales Order (spec §3, §4, §42)

| ID | Requirement | § |
|---|---|---|
| SO-01 | Order lines by product variant: colour, size, other attributes, qty | 3.1 |
| SO-02 | Quantity in dozens shown alongside pieces | 3.1 |
| SO-03 | Delivery date per order | 3.1 |
| SO-04 | Export fields: export order Y/N, export customer, country, export reference, cost centre, shipment/container ref, LC/contract ref | 42 |
| SO-05 | Analytic account created/assigned on confirmation (e.g. `EXPORT/ABC-USA/SO0058`); optionally analytic plan with dimensions | 42 |
| SO-06 | On confirm: check garment configuration, prepare BOM, create main MO linked to SO/customer/variant/qty, create Garment Plan | 4 |
| SO-07 | Prevent duplicate plan/MO for the same SO unless authorised | 4 |

### 3.2 Garment Plan (spec §5, §35, §37, §39)

| ID | Requirement | § |
|---|---|---|
| PLN-01 | Plan linked to SO, SO line, product, variant, main MO, customer, delivery date | 5 |
| PLN-02 | Five stages/tabs: Yarn-Grey Fabric, T&A, Dyeing, Cutting, Final BOM | 5 |
| PLN-03 | End-to-end status dashboard (SO → … → Delivery) | 35 |
| PLN-04 | Approval workflow per stage (Draft → Prepared → Submitted → Approved → In Progress → Completed; stage-specific variants listed in §37) | 37 |
| PLN-05 | Critical planning data locked after production starts unless authorised | 37 |
| PLN-06 | Traceability: SO→Plan, Plan→MO, Plan→PO, Fabric→Yarn, Grey→Dyeing, Dyed→Cutting, Cutting→MO, MO→FG, FG→Delivery; every transaction keeps its source reference | 39 |

### 3.3 Stage 1 — Yarn / Grey Fabric (spec §6–§11)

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

### 3.4 Stage 2 — Time & Action (spec §12–§15)

| ID | Requirement | § |
|---|---|---|
| TNA-01 | Project auto-created/linked per SO | 12 |
| TNA-02 | Activity list: yarn procurement, knitting, grey inspection, dyeing, fabric inspection, cutting, sewing, embroidery, printing, finishing, packing, final inspection, dispatch | 13 |
| TNA-03 | Task fields: description, required qty, plan/day, will start, will end, responsible, department, status, actual start, actual end | 13 |
| TNA-04 | Will End = Will Start + ⌈Required Qty ÷ Plan per Day⌉ working days, honouring calendar & holidays | 14 |
| TNA-05 | T&A report incl. delay days; Gantt view "if required" | 15 |

### 3.5 Stage 3 — Dyeing (spec §16–§21)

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

### 3.6 Stage 4 — Cutting (spec §22–§26)

| ID | Requirement | § |
|---|---|---|
| CUT-01 | Colour × size quantities fetched from SO; actual cutting recorded | 23 |
| CUT-02 | Size-wise fabric consumption per piece (configurable) | 24 |
| CUT-03 | Total fabric consumption = cutting pcs × consumption/pc | 24 |
| CUT-04 | Required, planned, actual, good, excess, rejected pcs; fabric consumed, remaining, waste — excess & rejection reported separately | 25 |
| CUT-05 | Fabric reconciliation: opening + received = available − consumed − wastage − rejection = remaining | 26 |

### 3.7 Stage 5 — Final BOM & Cost (spec §27–§31)

| ID | Requirement | § |
|---|---|---|
| BOM-01 | Final BOM: dyed fabric (main/secondary/types), accessories (buttons, zippers, labels, thread, elastic, tags), packing (polybags, cartons, materials) | 27 |
| BOM-02 | Accessory consumption by variant | 28 |
| BOM-03 | Calculation property per accessory line: per piece, per dozen, percentage, fixed, per colour, per size, per order, consumption-based — configurable, not hard-coded | 29 |
| BOM-04 | Full hierarchy: Garment → Dyed fabric → Grey fabric → Yarn; accessories; packing; production cost | 30 |
| BOM-05 | Multi-level BOM cost report: Material + Subcontracting + Manufacturing + Other = Final cost | 31 |

### 3.8 Main MO, Production, Delivery (spec §32–§34)

| ID | Requirement | § |
|---|---|---|
| MO-01 | Main MO linked to SO, plan, fabric plan, dyeing plan, cutting plan, final BOM, accessories, FG; uses final approved BOM | 32 |
| MO-02 | Cutting → Garment production → Quality inspection → Packing → FG → Inventory | 33 |
| MO-03 | FG stocked by product/colour/size/variant | 33 |
| DEL-01 | Each colour/size becomes available for delivery; delivery auto-reserves FG | 34 |
| DEL-02 | Delivery only against available FG unless authorised override | 34 |

### 3.9 Reports (spec §36) and Master data (spec §38)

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

## 4. Worked scenario (used in the client document)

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

## 5. Stage status model (PLN-03/04)

| Stage | Statuses (from spec §37, normalised) |
|---|---|
| Yarn / Grey Fabric | Draft → Submitted → Approved → PO Created → Yarn Received → Fabric Ready → Completed |
| Time & Action | Not Started → In Progress → Completed (computed from tasks) |
| Dyeing | Draft → Approved → Fabric Sent → Processing → Received → Completed |
| Cutting | Draft → Approved → Cutting Started → Cutting Completed → Reconciled |
| Final BOM | Draft → Submitted → Approved → MO Released |
| Main MO / FG / Delivery | Computed from standard MO & picking states |

Open requirement questions and inconsistencies: [03_GAP_AUDIT_AND_QUESTIONS.md](03_GAP_AUDIT_AND_QUESTIONS.md).
