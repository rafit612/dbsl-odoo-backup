# How to Use — Garments Planning & Production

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

# Part 0 — The business in 20 minutes

> **Client spec** §1 p.1 (purpose: Sales Order → Planning → Yarn → Fabric → T&A → Dyeing → Cutting → Final BOM →
> Manufacturing → FG → Delivery) · §2 p.1–2 (overall flow) · §40 p.28 (architecture) · §41 p.28–29 (planning layer over
> standard documents). The factory background in 0.1–0.4 is industry practice, not from the client document.

## 0.1 Who the client is

The end client is a **knit garment manufacturer and exporter**: it makes T-shirts, polo shirts, hoodies and similar
knitted clothes for **foreign buyers** (brands and retailers such as "ABC USA"). A typical factory:

- buys **yarn** (cotton, spandex, polyester) by the kilogram, delivered in bags or cones
- turns yarn into **grey fabric** (undyed knitted fabric) on knitting machines, its own or at a **knitter**
- sends grey fabric to a **dye mill** to colour it (black, navy…) → **dyed fabric**
- **cuts** dyed fabric into panels per size, **sews**, finishes, inspects and **packs** into cartons
- **ships** to the buyer, usually paid through a **letter of credit (LC)** against shipping documents

Our partner's software company resells our module to this manufacturer.

## 0.2 The journey of one order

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

## 0.3 Words you will meet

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

## 0.4 Where the money is lost (why the client wants this module)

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

## 0.5 The system picture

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

## 0.6 Why the factory controls material this hard — money, buyers, rules

Everything in Part 2 exists for three reasons. Say them in this order when you explain the module to anyone.

### Money: the material is the business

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

### Control: leakage, substitution and plain bad information

- **Leakage**: fabric, trims and finished pieces disappear; extra cutting and "B-grade" sales happen. Cut vs good vs
  rejected per colour and size, with the rejected fabric scrapped against the production order, makes it visible.
- **Supplier substitution or short weight**: sent vs received per mill, with rejection and wastage, is what exposes it
  (the dye-mill vendor report, client spec §21 p.15).
- **But most losses are honest**: wrong consumption, forgotten trims, late shipment. They cost more than theft in most
  factories. Present the module as *one version of the truth per order*, not as an accusation.

### Buyers, banks and law: why documents must match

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

### The one-paragraph version

> Fabric is two-thirds of the cost and most of it sits at the knitter and the dye mill, so every kilo is tracked out
> and back. European and US buyers now require proof of where the yarn came from, who dyed it and who inspected it,
> and the letter of credit pays only if the shipped quantities match the documents. Excess, rejection and wastage are
> separate numbers per order and per supplier, so nothing is hidden inside one total.

---

# Part 1 — Install and load demo data

> **Client spec** §38 p.26–27 (master data: products, attributes, production configuration, vendors) · §41 p.28–29
> (integrate with standard Sales, Purchase, Inventory, MRP, Project, Subcontracting). **Implemented as:** one module
> installing and configuring the apps; the demo data wizard is an addition for training (FEATURES §16).
> Screenshots: `screenshots/Part1_Install_and_Demo_Data/`.

## 1.1 Install

1. A **test database** on Odoo 19 Enterprise (Odoo.sh staging or your own server). Install the country localisation first if needed.
2. **Apps** → *Garments Planning & Production* → **Install**.

**What happens:** the module's `depends` installs Sales, Purchase, Inventory, Manufacturing, Subcontracting,
Project, Quality and Accounting. The `post_init_hook` switches on variants, units of measure, lots, routes, work
orders and analytic accounting; activates the make-to-order route, subcontractor resupply, the *Dozens* unit; creates
the Rejected location, 4 quality points, Colour/Size/Style attributes, work centres, the T&A template and the roles.

**Developer notes:** `hooks.py` → `res.company._garment_apply_setup()` (`models/res_company.py`), idempotent and
re-run on every upgrade from `data/garment_config_data.xml`. Proven by `tests/test_install.py`.

## 1.2 Load demo data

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

# Part 2 — Stage by stage

Screenshots of the demo order used below (GP/2026/0007): `screenshots/Part2_Stages_Demo_GP-2026-0007/`.

## Stage 1 · Buyer order → Sales order

> **Client spec** §3–§3.1 p.2–3 (order lines by variant, dozens, delivery date) · §4 p.3–4 (confirm → check configuration,
> BOM, main MO, planning record, no duplicates) · §42 p.29–33 (export fields, analytic account `EXPORT/ABC-USA/SO0058`).
> **Implemented as:** export tab and Dozens on the standard sales order; on Confirm a Garment Plan, one draft MO per
> colour/size, the order project and analytic account; unique active plan per order (SO-01…07).

### Business
The buyer sends a purchase order: style, colours, sizes, quantity per colour/size, price per dozen, ship date, often
payment by LC. The factory enters it as its sales order. From this moment the clock runs to the ship date.

### Why the client wants it / benefit
- Quantities per colour and size are the base of every calculation; they must be exact and in one place.
- Dozens are how the trade speaks; seeing both pieces and dozens avoids conversion mistakes.
- Export orders need their references (country, shipment, LC) for documents and for profit per export order.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | The price per dozen was quoted months earlier and cannot be changed. Quantity per colour and size decides every kilo bought afterwards, so an error here multiplies through the whole order. |
| **Control** | The buyer's own purchase order number is kept on the order (Customer Reference), so his documents and yours can always be matched. One active plan per sales order prevents two people planning the same order twice. |
| **Buyer, bank or law** | Export references (country, shipment, LC) are what the shipping documents and the letter of credit are built on. Traceability of a shipment back to its order is the first link of what buyers must prove under EU and US supply-chain rules (0.6). |
| **A CEO asks** | "Which orders are in hand, for how much money, and when must they ship?" |

### Scenario
Nordic Apparel AB orders Polo PS-101: Navy S 100 / M 200 / L 100, Red S 150 / M 300 / L 150 = **1,000 pieces = 83.33
dozens**, export to Sweden, LC reference, delivery in 60 days.

### Do it
Hands-on: **Part 3, Step 1** (every field and value).

### What happens in Odoo
| Created | Why | Link |
|---|---|---|
| **Garment Plan** GP/… | One control record per order | `sale.order.garment_plan_id` |
| **6 manufacturing orders**, one per colour/size, **draft** | Each variant is produced for this order; draft because the recipe (final BOM) is not known yet | `mrp.production.sale_line_id`, `garment_plan_line_id` |
| **Order project** from the T&A template with 13 dated tasks | The order calendar | `sale.order.project_id`, `project.garment_plan_id` |
| **Analytic account** `EXPORT/NORDIC-APPAREL-AB/S00007` | Every cost and revenue of this order lands here | `project.account_id` |
| Delivery order | Already reserved against the manufacturing orders (make-to-order) | `stock.picking.garment_plan_id`, `project_id` |
| To-do on the plan (only if master data is missing) | Spec §4 "check garment configuration" | `mail.activity` |

### Exceptions
| Situation | What happens |
|---|---|
| Confirming an order that already has an active plan | Blocked: one active plan per sales order (unique index) |
| Order cancelled | Plan cancelled; confirming again creates a new plan |
| Buyer changes quantities later | Planning Manager presses **Re-plan** (new revision, see Stage 9) |
| Non-garment product on the order | Ignored by the module |

### Developer notes
- `models/sale_order.py`: `action_confirm()` → `_garment_ensure_skeleton_boms()` → `super()` → `_garment_create_plan()`
  → `_garment_create_project()` and `_prepare_analytic_account_data()`.
- MOs stay draft because `stock.rule._should_auto_confirm_procurement_mo` returns False for garments
  (`models/standard_documents.py`). Odoo only creates an MO when a BOM exists, hence the empty **skeleton BOM** (AD-4c).
- Tests: `tests/test_so_confirm.py`.

---

## Stage 2 · Garment Plan — the control tower

> **Client spec** §5 p.4–5 (planning record linked to SO, line, product, variant, MO, customer, delivery date; five
> stages/tabs) · §35 p.23 (end-to-end status dashboard) · §39 p.27–28 (traceability).
> **Implemented as:** `garment.plan` with a 9-stage status strip, current stage, tabs per stage, smart buttons, Order
> Status kanban; every generated document carries the plan and the order project (PLN-01…03, PLN-06).

### Business
Merchandisers and planners follow dozens of orders at once. Management asks every morning: "where is order X
stuck, and which orders will ship late?"

### Why the client wants it / benefit
One screen per order instead of spreadsheets per department; one board for all orders (spec §35).

### Business rules and who asks for them

| | |
|---|---|
| **Money** | Delay costs more than almost any other mistake: air freight, discounts, cancelled orders. Seeing the stuck stage early is what prevents it. |
| **Control** | One record per order holds every document created for it, so no purchase, transfer or production order can quietly belong to nobody. Re-planning creates a revision instead of silently changing history. |
| **Buyer, bank or law** | Buyers and auditors ask for traceability from order to shipment, including which subcontractor did what (client spec §39 p.27–28). Undeclared subcontracting is a serious audit failure. |
| **A CEO asks** | "Where is each order today, and which of them will be late?" |

### Scenario
Open GP/2026/0007: stage strip *Yarn ✓ · Grey Fabric ✓ · T&A in progress · Dyeing ✓ · Final BOM ✓ · Cutting ✓ ·
Production in progress*; current stage **Production**; tabs per stage; smart buttons to sales order, production,
purchases, transfers, T&A, project and **Profitability**.

### Do it
Hands-on: **Part 3, Step 2**.

### What happens in Odoo
From size-wise consumption and loss formulas the plan creates: a **dyeing plan** (kg per colour), a **yarn & fabric
plan** per grey fabric (kg of yarn), a **cutting plan** (colour × size lines) and a draft **final BOM**.
The statuses are **computed** from those plans and from the standard documents (receipts, MOs, deliveries).
Current stage = the first stage not completed (stages the order does not use are skipped).

### Developer notes
`models/garment_plan.py`: `_compute_stage_status()`, `_garment_current_stage()`, `action_generate_stage_plans()`,
`_garment_fabric_requirements()`. Hub helpers `_garment_link_document()` / `_garment_link_records()`.
Kanban view `garment_plan_view_kanban` (grouped by `current_stage`).

---

## Stage 3 · Yarn requirement and purchase

> **Client spec** §6 p.5 (grey fabric plan fields) · §7 p.5–6 (yarn lines, Required KG, bags, configurable yield) ·
> §8 p.6–7 (check stock → RFQ/PO with plan, SO and fabric plan references, configurable) · §11 p.8–9 (reports) · §37 p.25–26
> (Draft → Submitted → Approved → PO Created → Yarn Received → Completed).
> **Implemented as:** `garment.fabric.plan` + yarn lines, Check Stock (`free_qty`), RFQs per vendor on approval
> (setting), standard receipts with quality checks; KG/DZN derived from size-wise consumption and loss formulas
> instead of the typed 2.50 of the example (03 G-01) (YRN-01…05, YRN-09).

### Business
Yarn is bought weeks before knitting. The planner works backwards: garments → dyed fabric → grey fabric → yarn,
adding process losses, splitting by yarn composition, rounding to whole bags, and buying only what is not already in stock.

### Why the client wants it / benefit
- Correct kilos: no dead stock, no shortage (fabric is the biggest cost).
- Purchase orders carry the plan and order references, so receipts and invoices are traceable.
- Approval before money is spent (spec §37).

### Business rules and who asks for them

| | |
|---|---|
| **Money** | Fabric and yarn are 60–70 % of the garment cost and are bought weeks before production, against a calculation. Buying only the shortfall, in whole bags, is where the money is saved. |
| **Control** | Approval happens before money is spent, and the purchase order carries the plan and order references, so a receipt can always be traced to the order that needed it. |
| **Buyer, bank or law** | Cotton origin must be documentable for US enforcement and for organic or Better Cotton claims; the yarn purchase per order is that evidence. Banks financing yarn want reliable stock records. |
| **A CEO asks** | "Are we over-buying yarn, and how much money is committed to this order?" |

### Scenario (GP/2026/0007)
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

### Do it
Hands-on: **Part 3, Step 3**.

### What happens in Odoo
| Created | Link |
|---|---|
| RFQ per vendor (P00008 to Premier Yarn Traders), confirmed automatically if chosen in Settings | `purchase.order.garment_plan_id`, `garment_fabric_plan_id`, `project_id`; line `garment_yarn_line_id` |
| Receipt with **Yarn receipt inspection** | `stock.picking.garment_plan_id`, quality check |
| Plan status → **Yarn Received** when all yarn is in | set by `stock.move._action_done` hook |

### Exceptions
| Situation | What happens |
|---|---|
| Enough yarn already in stock | Procurement quantity 0, no RFQ line |
| Planner edits quantities after approval | Blocked; only a Planning Manager can change them |
| Yield below 100 % (e.g. 97 %) | Required KG grows by 1 ÷ 0.97 |
| No vendor on the yarn | RFQ creation asks for a vendor |
| Receipt inspection not done | Odoo refuses to validate: "You still need to do the quality checks!" |
| Warehouse uses 3-step reception (Settings → Garments → *Receipt Quality Control*) | Receipt (to Input, no check) → **Quality Control** transfer (the inspection) → **Storage** transfer (to Stock). The PO counts as received at the first step; the yarn is usable only after Storage |

### Developer notes
`models/garment_fabric_plan.py`: `action_generate_yarn_lines()`, `action_check_stock()` (`free_qty` per warehouse),
`action_create_rfq()`, `_garment_update_progress_state()`; pure formulas in `models/garment_calc.py`
(`required_kg`, `gross_up`, `units_needed`). Loss formula: `garment.loss.formula.gross_up()`.
Tests: `test_yarn_plan_figures`, `test_stock_check_and_rfq` in `tests/test_stages.py`; `tests/test_garment_calc.py`.

---

## Stage 4 · Knitting grey fabric (in-house or subcontract)

> **Client spec** §9 p.7–8 (fabric BOM: yarn components, consumption, yield, waste, cost) · §10 p.8 ("This Fabric MO is
> Subcontracted", send yarn, receive grey fabric, track sent/expected/received/balance/dates/rejection).
> **Implemented as:** fabric BOM per 100 kg (normal or subcontract), in-house knitting MO or a standard
> subcontracting PO to the knitter with resupply; tracking fields on the plan (YRN-06…08).

### Business
Yarn becomes grey fabric on circular knitting machines. Many factories send yarn to a **knitter**: the yarn leaves
the factory but still belongs to it, the knitter charges per kg, and sends fabric back, never exactly the expected
weight.

### Why the client wants it / benefit
- Know how many kilos are at the knitter, how many came back, how many were rejected or wasted.
- The knitting charge lands on the order cost; stock at the subcontractor stays valued.
- Fabric BOM documents the recipe: yarn share and knitting loss (spec §9).

### Business rules and who asks for them

| | |
|---|---|
| **Money** | The yarn stays the factory's property while it sits at the knitter, and the knitter charges per kilo returned. Kilos that never come back are pure loss. |
| **Control** | Sent, expected, received, rejected and wastage are separate figures, so short weight or substituted yarn shows up as a number you can claim against. |
| **Buyer, bank or law** | The knitter is a subcontractor the buyer expects to be declared and traceable; stock at his premises must still be visible in your books. |
| **A CEO asks** | "How many kilos are at the knitters right now, and how much came back short?" |

### Scenario (GP/2026/0007, subcontracted to Knit Line Mills)
Yarn sent **428.62 kg** → fabric expected **415.76 kg** → received **409.52 kg**, rejected **6.24 kg**, wastage
**2.08 kg**, balance **0** → status *Completed*. Knitting PO P00009 at 0.45 per kg.
(GP/2026/0003, the hoodie, knits its rib fabric **in-house** with a manufacturing order instead.)

### Do it
Hands-on: **Part 3, Step 4** (including the 420 kg rejection exercise).

### What happens in Odoo
| Created | Link |
|---|---|
| **Fabric BOM** (subcontract type, per 100 kg: cotton 97.94 kg, spandex 5.15 kg) | `mrp.bom.garment_bom_role = fabric`, `garment_plan_id` |
| Knitting **purchase order** to the knitter | `garment_stage = knitting`, `project_id` |
| On PO confirm (standard subcontracting): **subcontract MO** + **resupply transfer** sending yarn | both linked to plan and project by `purchase.order.button_confirm` override |
| In-house instead: knitting **manufacturing order**, confirmed | `garment.fabric.plan.production_id` |
| Status **Fabric Ready** when received + rejected covers expected | computed from moves |

### Exceptions
| Situation | What happens |
|---|---|
| Knitter returns less | Balance stays open until rejected / received cover it |
| Rejection entered after receipt | State re-evaluated immediately |
| A second knitting PO by mistake | Blocked: "A knitting purchase order already exists" |

### Developer notes
`action_generate_fabric_bom()`, `action_create_knitting()`, `_compute_tracking()` (reads `purchase_line.move_ids.move_orig_ids.production_id`
and its `move_raw_ids.move_orig_ids` for yarn sent). BOMs per 100 units and no project on shared BOMs: AD-17, AD-18.
Tests: `test_subcontract_knitting_chain`, `test_inhouse_knitting`.

---

## Stage 5 · Time & Action calendar

> **Client spec** §12 p.9–10 (project per sales order) · §13 p.10 (13 activities; task fields) · §14 p.11 (Will End =
> Will Start + ⌈Required ÷ Plan per Day⌉ working days, calendars and holidays) · §15 p.11 (T&A report, Gantt if required).
> **Implemented as:** order project copied from the T&A template, T&A fields on standard tasks, working-day dates via
> the company calendar, Gantt, delay days; backward scheduling and daily delay alerts are additions (TNA-01…05).

### Business
Buyers check the T&A calendar weekly: every activity from yarn booking to shipment with planned and actual dates.
One late activity (e.g. dyeing) pushes everything after it. Sewing lines have a daily capacity; the end date depends
on quantity ÷ capacity in **working days** (no Sundays, no public holidays).

### Why the client wants it / benefit
- See delays early instead of at shipment.
- Automatic dates instead of manual calendar maths.
- Daily alerts to the responsible person; standard project Gantt for planners.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | The ship date is fixed by the buyer. Missing it means air freight at the factory's cost, a discount, or cancellation; one late activity pushes everything after it. |
| **Control** | Each activity has a responsible person and a department, planned dates and actual dates, so delay has an owner instead of an excuse. |
| **Buyer, bank or law** | Buyers ask for the T&A calendar weekly and use it to decide whether to keep the booking. The letter of credit also has a latest shipment date that cannot slip. |
| **A CEO asks** | "Will this order ship on time, and if not, at which step did we lose the days?" |

### Scenario (GP/2026/0007, a late order)
| Activity | Required | Plan/day | Will Start | Will End | Actual End | Delay | Status |
|---|---|---|---|---|---|---|---|
| Yarn Procurement | 428.62 kg | — | 30 Jul | 07 Aug | 09 Aug | 2 | Completed |
| Dyeing | 382.50 kg | — | 21 Aug | 31 Aug | 02 Sep | 2 | Completed |
| Cutting | 1,000 pcs | — | 03 Sep | 07 Sep | 09 Sep | 2 | Completed |
| **Sewing** | 1,000 pcs | **250** | Tue 08 Sep | **Fri 11 Sep** | — | 3 | **Delayed** |

Sewing: ⌈1,000 ÷ 250⌉ = 4 working days (Tue, Wed, Thu, Fri). A holiday on Wednesday would move the end to Monday.

### Do it
Hands-on: **Part 3, Step 5**. Also: drag activities in **Gantt**; **Reschedule T&A** on the plan after quantity
changes; Settings → forward from order date or **backward from delivery date**.

### What happens in Odoo
Tasks of the order project get `tna_planned_start/end`; Enterprise Gantt fields `planned_date_begin` / `date_deadline`
are kept in sync both ways. A daily scheduled action adds a **T&A Delay** activity to late tasks (once).

### Exceptions
| Situation | What happens |
|---|---|
| Backward schedule would start in the past | Starts today and posts "delivery date is at risk" |
| Plan per day 0 | Uses *Duration (working days)* |
| Actual end entered | Task marked done; delay = actual end − planned end |

### Developer notes
`models/project_task.py`: `_garment_working_day()` (uses `resource.calendar.plan_days`), `_compute_tna_planned_end()`,
`_garment_schedule_tna()`, `_garment_sync_gantt_dates()` / `_garment_sync_from_gantt()`, `_cron_garment_tna_delays()`.
Template data: `data/project_template_data.xml`. Tests: `test_tna_*` in `tests/test_stages.py`.

---

## Stage 6 · Dyeing

> **Client spec** §16–§17 p.12 (dyeing by variant and colour, Required KG = Qty DZN × KG/DZN) · §18 p.13 (fields,
> Fabric 1 / Fabric 2) · §19 p.13–14 (approved lab option per colour) · §20 p.14 (subcontracting; sent, received,
> shortage, rejection, wastage, dates) · §21 p.15 (dyeing and vendor reports) · §37 p.25–26 (Draft → Approved → Fabric Sent
> → Processing → Received → Completed).
> **Implemented as:** `garment.dyeing.plan` with colour/fabric lines, lab dip register with a same-colour constraint,
> dyeing BOMs and one subcontracting PO to the dye mill, dye-mill SQL report (DYE-01…08).

### Business
Grey fabric goes to a **dye mill** per colour. Before bulk dyeing, the mill dyes a small swatch (**lab dip**) that the
buyer approves; dyeing without it risks the whole lot. Dyeing loses 6–10 % weight, and the mill often returns less or
some off-shade fabric (**rejection**). A garment may use several fabrics: the hoodie body (fleece) and the collar (rib)
are dyed per colour as **Fabric 1** and **Fabric 2**.

### Why the client wants it / benefit
- Correct colour guaranteed by the approved lab dip on every colour line.
- Kilos sent, received, short and wasted per colour and per dye mill: compare mills and claim losses.
- The dyeing charge lands in the order cost.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | Dyeing is paid per kilo and genuinely loses weight; a mis-shaded lot can be rejected by the buyer after the whole order is dyed. |
| **Control** | Dyeing cannot start without the buyer-approved lab dip for that colour, and every mill is compared on kilos sent, received, rejection, wastage and completion time. |
| **Buyer, bank or law** | Shade approval is a buyer requirement; dye chemistry falls under REACH and buyer chemical standards such as ZDHC and OEKO-TEX, so which mill dyed which lot must be recorded. |
| **A CEO asks** | "Which dye mill loses the most fabric and takes the longest?" |

### Scenario (GP/2026/0007, ABC Dyeing)
| Colour | Fabric | Lab dip | DZN × KG/DZN | Required | Grey sent | Received | Rejected | Wastage |
|---|---|---|---|---|---|---|---|---|
| Navy | 1 Pique | LD-DEMO-NAVY | 33.33 × 4.59 | 153.0 kg | 166.32 kg | 150.70 kg | 2.30 kg | 13.32 kg |
| Red | 1 Pique | LD-DEMO-RED | 50.00 × 4.59 | 229.5 kg | 249.47 kg | 226.06 kg | 3.44 kg | 19.97 kg |

Wastage = grey sent − dyed received − rejected. *Reporting → Dye-Mill Vendors* compares ABC Dyeing with Coastal Dye House.

### Do it
Hands-on: **Part 3, Step 6**.

### What happens in Odoo
| Created | Link |
|---|---|
| Subcontract **dyeing BOM** per colour variant (per 100 kg dyed: 108.70 kg grey) | `garment_bom_role = dyeing` |
| One **purchase order** to the dye mill, one line per colour/fabric | `garment_stage = dyeing`, line `garment_dyeing_line_id` |
| Subcontract MOs + resupply transfer of grey fabric | plan + project |
| Status Fabric Sent → Processing → Received | from moves and rejections |
| Dye-mill analysis row per line | SQL view `garment.dye.mill.report` |

### Exceptions
| Situation | What happens |
|---|---|
| Lab dip not approved, or of another colour | Refused (constraint) |
| Approve without lab dips | "Approved lab dips are required for: …" |
| Mill will not send the last kilos | Enter rejection, **Complete** from *Processing* |

### Developer notes
`models/garment_dyeing_plan.py`: `action_generate_boms()`, `action_create_po()`, `_compute_tracking()`,
`_check_lab_dip()`, `_garment_record_sent()` (stores sent kg for the SQL report). Numbering of Fabric 1/2:
`garment.plan._garment_create_dyeing_plan()`. Tests: `test_dyeing_*`, `tests/test_two_fabrics.py`.

---

## Stage 7 · Final BOM, accessories and production release

> **Client spec** §27 p.18 (fabric, accessories, packing) · §28 p.18–19 (consumption by variant: button 3, labels 1,
> carton 20 pcs) · §29 p.19–20 (8 calculation properties, configurable) · §30 p.20 (hierarchy) · §31 p.20–21 (multi-level
> cost report: material + subcontracting + manufacturing + other) · §32 p.21 (main MO uses the final approved BOM) ·
> §37 p.25–26 (Draft → Submitted → Approved → MO Released).
> **Implemented as:** `garment.final.bom` generating a standard variant BOM per dozen, accessory rule engine with
> order-level components, cost structure, release confirming the draft MOs (BOM-01…05, MO-01).

### Business
Only when fabric and trims are known does the factory fix the **recipe** of each garment: fabric per size and colour,
buttons, labels (size labels only for that size), thread, polybags, cartons. Some items do not scale per piece:
cartons are whole cartons per order (1,000 ÷ 20 = 50), thread comes in 5,000 m cones.

### Why the client wants it / benefit
- Every accessory calculated, nothing forgotten, nothing over-ordered.
- Different calculation methods without code (spec §29).
- Production starts only with an approved recipe; costs per piece and per dozen for quotations.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | This is where the real cost per piece appears — fabric, trims, subcontracting, labour and other costs — and where forgotten trims stop a sewing line for days. |
| **Control** | Production can only start from an approved recipe; after approval the planner cannot change it, only a Planning Manager. Cartons and thread are counted per order, not per piece, so packing is not guessed. |
| **Buyer, bank or law** | The fibre composition printed on the label must match the real recipe (EU labelling rules), and packing must match the buyer's packing list and the LC documents. |
| **A CEO asks** | "What does this style actually cost me, and is the quoted price still profitable?" |

### Scenario (GP/2026/0007 → GFB/2026/0006)
BOM per dozen: Navy S 4.2 kg / M 4.56 kg / L 5.04 kg dyed pique (same for Red), buttons 36, main label 12,
care label 12, polybag 12, **Size Label M 12 only for size M**. Order-level: **50 cartons**, **30 thread cones**
(1,000 × 150 m ÷ 5,000 m).
Cost per piece: material $1.45 + subcontracting $0.44 + labour $0.00 (no operation times yet) + other $0.40 =
**$2.29** (= **$27.48 per dozen**).

### Do it
Hands-on: **Part 3, Step 7** (and Step 8 to buy the trims the BOM needs).

### What happens in Odoo
| Created / changed | Link |
|---|---|
| `mrp.bom` for the style with variant-filtered lines and operations Cutting, Sewing, QC, Packing | `bom_product_template_attribute_value_ids` |
| Order-level components (cartons, thread) | `garment.final.bom.extra` |
| Release: the 6 draft MOs get the BOM, order-level components in whole units, and are **confirmed** | components reserved, work orders created |
| Cost structure lines | `garment.bom.cost.line` |

**Calculation methods:** per piece · per dozen · percentage · fixed · per colour · per size · per order ·
consumption. Pieces per pack + round up = cartons, cones.

### Exceptions
| Situation | What happens |
|---|---|
| Someone confirms a garment MO by hand | Blocked: "… wait for their final BOM" |
| Dyed fabric has no variant for a colour | Clear error to add the colour |
| BOM changed after approval | Only a manager (reset to draft) |

### Developer notes
`models/garment_final_bom.py`: `_garment_fabric_line_values()`, `_garment_rule_line_values()`,
`_garment_compute_order_extras()`, `action_release()` (writes `bom_id` + `project_id` in one write, AD-18),
`_garment_apply_order_extras()`, `_garment_cost_rows()` (multi-level, `round=False` conversions, AD-21).
Rules: `garment.accessory.rule._order_qty()`, `garment_calc.accessory_qty()`. Tests: `tests/test_final_bom_delivery.py`.

---

## Stage 8 · Cutting

> **Client spec** §22 p.15–16 (process) · §23 p.16 (quantities from the SO, actual cutting) · §24 p.16–17 (size-wise
> consumption, 200 × 0.38 = 76 kg) · §25 p.17 (required, planned, actual, good, excess, rejected, reported separately) ·
> §26 p.17–18 (reconciliation) · §37 p.25–26 (Draft → Approved → Cutting Started → Cutting Completed → Reconciled).
> **Implemented as:** `garment.cutting.plan` per colour × size, good = cut − rejected (the §25 example is inconsistent,
> 03 G-19), posting consumption to the MOs and scrapping rejects, reconciliation fields (CUT-01…05).

### Business
Dyed fabric is laid in layers and cut into panels per size. Factories cut a few extra pieces to cover sewing rejects;
some cut pieces are rejected (holes, shade). Fabric must be reconciled: what came in, what was used, what was wasted,
what is left.

### Why the client wants it / benefit
- Excess and rejected pieces reported separately (spec §25).
- Real fabric consumption goes onto the production orders, so garment cost uses actual kilos.
- Leftover fabric known for the next order.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | Cutting is where fabric is really consumed. A few percent of extra consumption on the biggest cost item decides whether the order earns or loses. |
| **Control** | Excess and rejected pieces are separate numbers, the actual consumption goes onto the production order, and rejected pieces' fabric is scrapped against that order — so leftovers and leakage are visible instead of hidden in one total. |
| **Buyer, bank or law** | Buyers watch the cut-to-ship ratio and reject lots by sampling (AQL), so cut, good and rejected quantities must be recorded honestly. |
| **A CEO asks** | "How much fabric is left, and are we short of pieces for any size?" |

### Scenario (GP/2026/0007 → GCP/2026/0006)
| Colour | Size | Required | Cut | Rejected | Good | Excess | kg/pc | Fabric |
|---|---|---|---|---|---|---|---|---|
| Navy | M | 200 | 203 | 1 | 202 | 2 | 0.38 | 77.14 kg |
| Red | M | 300 | 303 | 0 | 303 | 3 | 0.38 | 115.14 kg |
| **All** | | **1,000** | **1,018** | **3** | **1,015** | **15** | | |

Reconciliation: opening 19.12 + received 376.76 = available 395.88 − consumed 388.39 − wastage 3.83 − rejection 1.15
= **remaining 2.51 kg**.

### Do it
Hands-on: **Part 3, Step 9**.

### What happens in Odoo
Posting writes the good pieces' fabric as consumed quantity on each MO's dyed-fabric component and creates a validated
**scrap** for rejected pieces' fabric against the MO. Posted lines are locked.

### Exceptions
| Situation | What happens |
|---|---|
| Rejected > cut | Refused |
| Post before release | "has no released production order. Release the final BOM first." |
| Remaining fabric negative | Shown in red: fabric missing, investigate |

### Developer notes
`models/garment_cutting_plan.py`: `_compute_split()` (`garment_calc.cutting_split`), `_compute_reconciliation()`,
`_garment_post()` (move quantity + `stock.scrap` with `production_id`). Tests: `test_cutting_*`.

---

## Stage 9 · Production, finished goods, delivery and profit

> **Client spec** §33 p.21–22 (cutting → production → quality inspection → packing → FG per colour/size) · §34 p.22
> (each colour/size available, delivery reserves FG, delivery only against available FG unless authorised) · §42
> p.29–33 (export order profit = revenue − allocated costs).
> **Implemented as:** standard MOs with work orders and the final quality check, make-to-order reservation, delivery
> guard with the Delivery Override role, profitability through the order project (MO-02, MO-03, DEL-01, DEL-02, SO-05).

### Business
Sewing lines assemble the panels, then finishing, quality check and packing. Each of those is a **work order** on a
work centre, which an operator starts and finishes on the floor (Work Centers Overview, or the Shop Floor tablet
view); the office can also finish the whole order at once with *Produce All*. Finished garments are stocked per colour
and size and shipped. Shipping more than produced (or a size that was not made) makes the shipping documents wrong,
and the LC bank may refuse payment.

### Why the client wants it / benefit
- Each colour/size ready for delivery the moment it is produced (spec §34).
- No shipment beyond produced quantity unless an authorised person decides.
- Profit per order: invoice value against all yarn, knitting, dyeing, trims, labour and other costs.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | Profit per order is only known here: invoice value against yarn, knitting, dyeing, trims, labour and other costs of that same order. |
| **Control** | Delivering more than was produced is blocked, and only an authorised user can override it — the difference between a clean shipment and a claim. |
| **Buyer, bank or law** | The bank pays against documents: quantities, packing and dates must match exactly (letter of credit practice). Finished goods per colour and size are what the packing list is built from. |
| **A CEO asks** | "Did we make money on this order, and did we ship exactly what the documents say?" |

### Scenario
- GP/2026/0008 (T-shirts): all produced, first two lines shipped → board column *Delivery*.
- GP/2026/0009 (hoodies): fully delivered → *Delivered*.
- Trying to ship 80 Black S when 60 were produced: *"Garments can only be delivered against produced quantities… only
  60.0 produced"*. User `garment.override` can validate.

### Do it
Hands-on: **Part 3, Steps 10–12** (produce, deliver with the control test, invoice and profit).

### What happens in Odoo
Finished moves feed the delivery (make-to-order link). `stock.picking.button_validate` checks delivered + already
delivered ≤ produced per sales line. The project dashboard sums everything carrying the order's `project_id` /
analytic account.

### Re-plan and changes
| Situation | What to do | What happens |
|---|---|---|
| Buyer changes the order | Manager: **Re-plan** | Old plan *Superseded*; new revision; stage plans, POs, transfers and MOs move to it |
| Order cancelled | Cancel the sales order | Plan cancelled |
| Delivery control not wanted | Settings → Delivery Control *No Control* | Guard off for the company |

### Developer notes
`models/standard_documents.py`: `StockPicking._garment_check_delivery_against_production()`,
`MrpProduction.action_confirm()` guard; `garment.plan.action_replan()`, `action_view_profitability()`.
Tests: `test_delivery_guard`, `test_replan_manager_only`.

---

## Stage 3b · Yarn accountability — bags, allocation and returns

> **Client blueprint** points 9, 11, 13, 14, 18 (*Detail Garmnets Development Project.docx*).
> **Implemented as:** `garment.yarn.packaging`, `garment.yarn.bag`, `garment.yarn.allocation`, `garment.yarn.return`.

### Business
Yarn is bought by weight and delivered in **bags**. A spinner quotes a bag of 100 **LBS**, the store weighs it and
finds 98.4 lbs; over a hundred bags that is a lorry-load of money. When yarn goes to a knitter, the factory must know
what it gave, what it should get back, and what actually came back — yarn is the easiest thing in a garment factory
to lose, and the hardest to prove.

### Why the client wants it / benefit
- The **claim against the spinner** is a number on a document, not an argument.
- The **knitter's yield** is measured: allocated kilos against the fabric returned, against the rule.
- Leftover yarn comes back into stock with a transfer instead of quietly staying at the knitter.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | Short-weight bags and knitter losses are pure margin; a 2 % yarn loss on a 20 % margin order is a tenth of the profit. |
| **Control** | Bag numbers and actual weights make theft and substitution visible, because every bag has a name and a weight. |
| **Buyer, bank or law** | Buyers auditing a factory (BSCI, Sedex, buyer's own audit) ask how input material is controlled; a bag register is the usual answer. |
| **A CEO asks** | "Did we get the yarn we paid for, and did the knitter give back what he promised?" |

### Do it
1. **Configuration → Yarn Packaging**: *Cotton bag 100 lbs*, weight **100**, unit **lb** (pick it from the list —
   installing the module activates lb and oz, which Odoo ships archived) → the module shows **45.36 kg**.
   Put the packaging on the yarn line of the plan: the bag size and the bag count follow.
2. When a yarn delivery arrives, validate the receipt in **Inventory**, write its **Challan No.**, then
   press **Register Yarn Bags** on that receipt. The bags of *that* delivery appear, stamped with its
   challan, date, spinner and lot. The store types the **actual kg**; the *Difference* column and the
   plan's *Bag Difference* total are the claim against the spinner.
   The next part-delivery gets its own challan and its own bags — numbering carries on from where the
   last one stopped, so bag 005 is always a different bag from bag 001.
   (The plan's own **Bag Register** button still exists for a plan where the paperwork came before the
   goods: it lays out the bags the plan *expects*.)
3. Press **Allocate Yarn**: a Yarn Allocation (GYA/2026/xxxx) with every yarn of the plan, the **allowed wastage** of
   the knitting rule and the **expected fabric**. Press **Select Bags** and tick the bags that are
   physically going — that is what ties the knitter's output back to a spinner and a challan. Then
   **Issue to Knitter**: the ticked bags go out with it.
   You do **not** type the actual fabric. When the knitter's receipt is validated, **Actual Fabric**
   fills itself from what that knitter sent back, shared over the yarns in proportion to the kilos
   issued, and the **variance** per yarn is the knitter's real performance. If the figure needs
   correcting, type over it — the correction stays until more fabric arrives.
4. When fabric comes back, validate the receipt, write the knitter's **Challan No.**, and press
   **Register Fabric Rolls**: one set of rolls for that challan, each with its lot number.
5. Press **Yarn Return** for leftover or bad yarn: reason, yarn, quantity, lot → **Create Transfer** makes the real
   receipt from the knitter's location; validate it in Inventory and the yarn is back in stock.

### Writing the challan number
Every movement arrives or leaves on a challan, and that number is how the store, the spinner and the
knitter all refer to the same goods. Type it on the transfer:

1. Open the receipt in **Inventory** and fill **Challan No.** and **Challan Date** — the spinner's own
   number, exactly as written on the paper that came with the yarn.
2. If you have already recorded that number against the same supplier, Odoo refuses it: *"This challan
   number is already recorded against this partner."* That is almost always the same delivery entered
   twice. Two *different* suppliers may use the same number — small series like 2, 51, 16 are common —
   and that is allowed. If you typed a number on the wrong transfer, cancel that transfer and the
   number is free again.
3. When you send that yarn on to the knitter, do **not** type a new number. On the transfer, pick the
   receipt it came in on under **From Receipt** - the **Challan No.** fills in with the same number. The
   number is a trace key: it follows the yarn from the spinner to the knitter. If you send one receipt's
   yarn in two trips, both trips carry that number.
4. The transfer's smart buttons show what hangs off that challan — **Yarn Bags**, **Fabric Rolls**,
   **Allocations**, and **Onward** for the transfers that draw on it.
5. *Garments → Planning → **Challan Register*** lists every transfer that has a challan. Type a number
   in the search box and it shows every step that yarn took - the receipt and each transfer onward.
6. The yarn & fabric plan's **Challans** tab is the one screen for a part-delivered plan: yarn sent and
   returned, fabric expected, received and still outstanding, over a list of every delivery in and out
   with its challan number.

> A partial delivery is two movements, so it needs two challans. When Odoo splits a transfer the
> backorder starts with an empty challan number on purpose — fill in the number on the second paper.

### What happens in Odoo
The registers are planning documents; the stock stays standard. The return creates a normal incoming
`stock.picking` from the subcontractor location, carrying the garment plan and the order project. The
challan number lives on that transfer, not on a document of its own, because one challan is one
movement — so nothing can drift out of step with what actually arrived.

---

## Stage 4b · Roll register and fabric inspection

> **Client blueprint** points 12, 20, 21, 23, 24, 30, 79.
> **Implemented as:** `garment.fabric.roll` (grey and dyed), `garment.fabric.quality`, lot tracking setting.

### Business
Fabric is made, sold and inspected **roll by roll**. A roll that is 8 GSM light or two inches narrow gives fewer
garments than the marker assumed, and the shortage only shows up at cutting — when the fabric is already paid for.
Buyers require a **4-point** style inspection record and the ability to trace a finished garment back to its roll and
its dye lot.

### Why the client wants it / benefit
- The mill is paid for what it delivered, measured, not for what the invoice says.
- Out-of-tolerance rolls are stopped **before** dyeing and cutting.
- One garment traces back to its roll, its dye lot and its yarn lot.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | GSM and width are money: 5 % heavier fabric is 5 % more kilos for the same garments. |
| **Control** | A roll number with a weight and a result is what makes a claim against a mill stick. |
| **Buyer, bank or law** | Buyer quality manuals (and EU product-safety expectations) ask for inspection records per lot; recalls and claims are traced through them. |
| **A CEO asks** | "Which mill gives me fabric inside specification, and can I prove which roll a faulty garment came from?" |

### Do it
1. **Configuration → Fabric Qualities**: name, construction, GSM, width and the tolerances. Put it on the fabric
   product (and it appears on the mill's purchase order line, with construction, count, GSM and width).
2. On the Yarn & Fabric plan press **Roll Register**: rows are opened from the standard roll weight
   (Settings → Fabric Rolls). Type net kg, GSM, width, shrinkage and the defects; *Within Tolerance* is computed.
3. **Approve**, **Hold** or **Reject** each roll. The plan totals *Rolls Approved* and *Rolls Rejected*, and they are
   on the Fabric Planning report.
4. The dyeing plan has the same button for **dyed rolls**, with shade and lab dip per colour.
5. To trace a garment to its yarn, switch on **Settings → Track Yarn and Fabric by Lot**; receipts then ask for a lot.

---

## Stage 7b · Embroidery and printing (optional stage)

> **Client blueprint** points 36–39.
> **Implemented as:** `garment.embroidery.plan` with colour × size lines and a vendor purchase order.

### Business
Cut panels often leave the factory again, to an embroidery or printing house. They leave as **pieces**, not kilos,
and they come back short, late or spoiled. Pieces that never come back cannot be sewn, and the order is short at the
end — which is when the buyer charges for it.

### Why the client wants it / benefit
- Pieces sent and received per colour and size, with the balance still at the vendor.
- The cost per piece is on the order, so the price of embroidery is in the profit of that order.
- Rejected pieces and their defects are counted per vendor.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | Embroidery is paid per piece; without the count, the factory pays for pieces it never received. |
| **Control** | Panels outside the factory are the classic place for quiet losses; a sent/received document closes it. |
| **Buyer, bank or law** | Buyers require subcontractors to be declared and audited; an order document per vendor is the proof of the relationship. |
| **A CEO asks** | "Who has my panels right now, and how many of them?" |

### Do it
1. **Garments → Embroidery / Printing → Embroidery / Printing Plans → New**: the order, the process (embroidery, printing, washing), the process
   type and the vendor.
2. **Add Colours & Sizes** → set the **rate per piece** → **Approve** → **Create Vendor Order** (the purchase order
   carries the plan, the order and the project).
3. Type **Sent** when the bundles leave and **Received / Rejected** when they come back; the plan moves
   Sent → In Process → Received by itself, and the stage strip on the Garment Plan follows.
4. **PDF** prints the sheet the vendor signs.

---

## Stage 9b · Packing and export documents

> **Client blueprint** points 48, 49, 50.
> **Implemented as:** `garment.packing.plan`, `garment.packing.carton`, the Packing List PDF.

### Business
An export shipment is a set of **numbered cartons**. The forwarder needs weights and volume (CBM) to book space, the
buyer needs to know which carton holds which colours and sizes, and the bank pays against a packing list that matches
the invoice and the bill of lading exactly. A wrong carton count or gross weight delays payment.

### Why the client wants it / benefit
- Cartons numbered automatically from the order quantity and the carton type.
- Net and gross weight and CBM per carton and for the shipment.
- The packing list is attached to the delivery, so the shipping documents come from the same numbers as production.

### Business rules and who asks for them

| | |
|---|---|
| **Money** | Freight is charged on weight or volume; the CBM on this document is what the forwarder quotes against. |
| **Control** | Carton numbers are what a buyer's inspector checks against the goods; assortment errors cause claims. |
| **Buyer, bank or law** | Under a letter of credit the packing list must agree with the invoice and the transport document; customs use the same figures. |
| **A CEO asks** | "Is the shipment ready, how many cartons, how heavy, how many cubic metres?" |

### Do it
1. **Configuration → Carton Types**: size in cm (CBM is computed), empty weight and pieces per carton.
2. **Garments → Packing & Export → Packing Plans → New**: the order and the carton type → **Number the Cartons**.
3. Weigh the cartons: *Net KG* is the weight of the garments **inside one carton**. Either type the
   *Weight per Garment (kg)* in the Cartons tab and press **Estimate Weights**, or type each carton from the
   scale (gross = net + empty carton) → **Mark Packed** → **Packing List PDF**.
4. Put the delivery in *Delivery*, and the delivery shows the packing list.

---

## Rejected goods — the decision, not just the number

> **Client blueprint** point 52, with the nine checkpoints of point 53.
> **Implemented as:** `garment.rejection` with a real scrap, return or internal move.

### Business
Every factory rejects material. What separates a controlled factory from a leaking one is what happens **next**:
reworked, sold as second quality, scrapped, or sent back to the supplier with a claim. Without that decision,
rejected goods sit in a corner, are quietly re-used, or disappear.

### Do it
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

## Wastage and rejection — where every lost kilo and piece is recorded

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

## Reports — which question each answers

### How to download a report as PDF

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
| **Dashboard** | Which orders are running, and what is each waiting for? Carries the **order status board** (every order, all 8 stages, one row each) and a **sidebar with a search box** that reaches any screen without using the menus | KPI cards, charts, board |
| **Production Tracking** | One row per order **and stage**: status, dates, delay — the stage-by-stage sheet | list, pivot / PDF |
| **Wastage Analysis** | Allowed wastage against actual, per process, vendor and order | list, pivot / PDF |
| **Vendor Performance** | Who delivers on time, how long they take, what is still pending | list, pivot / PDF |
| **Embroidery / Printing** | Pieces sent, received, rejected and their cost per vendor | list / PDF |
| **Cartons** | Every carton of every shipment, with weights and CBM | list / PDF |
| **Yarn Bag Register** | Standard against actual bag weights, and the claim against the spinner | list / PDF |
| **Fabric Roll Register** | Roll by roll: GSM, width, shrinkage, shade, defects, result | list / PDF |

### Business rules and who asks for them

| | |
|---|---|
| **Money** | Each report answers a money question: what to buy, what is stuck, what a garment costs, where fabric was lost. |
| **Control** | The same numbers come from the documents themselves, so a report cannot disagree with stock or accounting. |
| **Buyer, bank or law** | Buyers, auditors and banks ask for evidence, not statements: consumption, subcontractor movements, inspections and shipment records, printable as PDF or exported to Excel. |
| **A CEO asks** | "Show me one page that tells me where every order stands." |

---

# Part 3 — Hands-on exercise: your first order, click by click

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

## Step 0 — Understand the master data first (products and variants)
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

### 0.1 The chain of master data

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

### 0.2 Look at Polo Shirt PS-101 — how its variants were built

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

### 0.3 Optional hands-on — create your own garment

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

## Step 1 — Enter the buyer's order (Sales)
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

## Step 2 — Generate the stage plans (Garments)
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

## Step 3 — Buy the yarn (Yarn & Grey Fabric plan → Purchase → Inventory)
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

## Step 3b — Weigh the bags and allocate the yarn (optional, client blueprint 11, 13, 14, 18)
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

## Step 4 — Knit the grey fabric at the knitter (subcontracting)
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

## Step 4b — Inspect the grey fabric roll by roll (client blueprint 21, 23, 24)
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

## Step 5 — Record Time & Action actuals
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

## Step 6 — Dye the fabric at the dye mill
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

## Step 7 — Final BOM, cost and release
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
3. Click **Generate BOM** → green message **"BOM generated"**; field *Bill of Materials* is now filled. **Check** tab *BOM Lines* (Per Dozen column):

   | Component | Qty | Applies to |
   |---|---|---|
   | Dyed Pique 220 GSM (Black) | 4.2 / 4.56 / 5.04 | Black + S / M / L |
   | Dyed Pique 220 GSM (White) | 4.2 / 4.56 / 5.04 | White + S / M / L |
   | Button 18L | 36 | all |
   | Main Label, Care Label, Polybag | 12 each | all |
   | Size Label S / M / L | 12 | S / M / L only |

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

## Step 8 — Buy the trims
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

## Step 9 — Cutting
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

## Step 9b — Send the panels to embroidery or printing (optional, client blueprint 36–39)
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

## Step 10 — Produce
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

### 10b — The same work, done by the floor (work orders)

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
| Minutes per piece on the final BOM (Cutting, Sewing, QC, Packing) | **0** | Work orders show no expected duration, so scheduling, capacity planning and the OEE figures mean nothing yet, and **labour cost stays 0.00** in the BOM cost | The factory, per style: Manufacturing → Products → Bills of Materials → the style's BOM → tab *Operations* |
| Work-centre hourly cost | **0** on a fresh install (the demo data sets 4.00 / 3.50 / 3.00 / 2.50 so costs are not zero on screen) | Labour cost per garment is 0 until entered | The factory: Manufacturing → Configuration → Work Centers |

Until those two numbers are entered, work orders still **work** — operators can start and finish them and the quality
check is recorded — but the system cannot say how long a job should take or what the labour costs.

---

## Step 10b — Pack the shipment and print the packing list (client blueprint 48–50)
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

## Step 11 — Deliver (and see the control)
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

## Step 12 — Invoice and profit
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

# Part 4 — Working with the module as a developer

> **Client spec** §41 p.28–29 (create and update standard Odoo documents rather than duplicate them) · §39 p.27–28 (every
> transaction keeps its source reference) — the rules in 4.5 enforce both.

## 4.1 Where things are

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

## 4.2 Link fields to follow an order

| From | Field | To |
|---|---|---|
| sale.order | `garment_plan_id`, `project_id` | plan, project |
| mrp.production | `sale_line_id` (standard), `garment_plan_id`, `garment_plan_line_id`, `project_id` | order line, plan |
| purchase.order | `garment_plan_id`, `garment_stage`, `garment_fabric_plan_id`, `garment_dyeing_plan_id`, `project_id` | plan, stage plan |
| purchase.order.line | `garment_yarn_line_id`, `garment_dyeing_line_id` | the planning line it fulfils |
| stock.picking | `garment_plan_id`, `project_id` | plan |
| mrp.bom | `garment_plan_id`, `garment_bom_role` (skeleton / fabric / dyeing / final) | plan |
| project.project / project.task | `garment_plan_id`; task `is_tna_activity`, `tna_*` | plan |

## 4.3 Explore an order in the Odoo shell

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

## 4.4 Run the tests for what you change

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

## 4.5 Rules to keep when extending

1. **Create standard documents, never copies** — and pass them through `plan._garment_link_document()` so they get
   `garment_plan_id` and `project_id`.
2. **Formulas are configuration** — new percentages go into `garment.loss.formula` or a rule, not constants.
3. **Round up physical units only** (`garment_calc.units_needed`); use `round=False` in unit conversions for planning maths.
4. **No project on shared BOMs** (fabric/dyeing BOMs serve many orders).
5. **New stored field → bump the manifest version.**
6. **International** — no country, currency or tax in code.
7. Add a test with real numbers for every business rule; `tests/common.py` has the scenario.

---

## Troubleshooting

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
