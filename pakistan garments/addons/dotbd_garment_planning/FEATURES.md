# Garments Planning & Production — Features

Module `dotbd_garment_planning` · Odoo 19 Enterprise · version 19.0.3.46.0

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

## 1. At a glance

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
| Analysis | Dashboard with a dedicated **order status board** (8-stage pills, one row per order), production tracking per stage, wastage analysis (allowed against actual), vendor performance |
| Look and feel | Monochromatic indigo + glass (frosted) design across every screen — dashboard, lists, forms, kanban — instead of the stock Odoo look; light and dark both supported |
| Filters | Customer, style, season, manager and stage are type-to-find fields on the dashboard: type a few letters instead of scrolling a dropdown |
| Navigation | Dashboard sidebar listing every screen the user may open, grouped by stage, with a type-to-find search box — so nobody has to learn the menu tree to reach a screen. It hides and shows on a button, and while it is open Odoo's own menu row is hidden (it comes back when the sidebar is closed, so navigation is never lost) |
| Reports | 16 screen reports (list, pivot, export) and 17 PDF layouts |
| Setup | One installation installs the apps, switches on settings, creates data and roles; Excel import templates |
| Demo data | Wizard loading orders at every stage with configurable options |

---

## 2. Sales order integration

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

## 3. Garment Plan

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

## 4. Stage 1 — Yarn & grey fabric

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

## 5. Stage 2 — Time & Action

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

## 6. Stage 3 — Dyeing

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

## 7. Stage 4 — Cutting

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

## 8. Stage 5 — Final BOM, release and production

Client spec §27 p.18 (fabric, accessories, packing) · §28 p.18–19 (consumption by variant) · §29 p.19–20 (calculation
properties) · §30 p.20 (hierarchy) · §32 p.21 (main MO with the approved BOM) · §33 p.21–22 (production, QC,
packing, FG per colour/size) — BOM-01…04, MO-01…03.

- **Generate BOM** (per dozen; per 100 pieces before 19.0.3.69) for the garment style:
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

## 8b. Yarn accountability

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

### Challan — the paper number everything hangs off

Every physical movement travels on a challan, and the number written on that paper is the number the
storekeeper, the knitter and the spinner all argue about. The module records it on the transfer itself,
because one challan *is* one movement:

- **Challan No.** and **Challan Date** on every receipt and delivery, typed in by hand. On a receipt it
  is the supplier's number; on a delivery it is yours.
- **Entered once per supplier.** The same challan number against the same partner is refused, which
  is the mistake that double-counts a delivery. Two different suppliers *may* use the same number —
  their numbering is theirs, not yours — so that is allowed. Cancelling a transfer frees the number
  again, so a typo does not burn a number for good.
- **The same number follows the goods.** Yarn that came in on challan 58450 goes on to the knitter on
  challan 58450 - not a new number. On the transfer sending it on, pick the receipt under **From
  Receipt** and the challan number is filled in. One search then finds the yarn at every step. The same
  receipt may go to the knitter in more than one trip.
- **A partial delivery gets its own number.** When a transfer is split, the backorder starts blank
  rather than claiming the first half's challan.
- **Smart buttons** on the transfer show what is connected to that challan: the yarn bags registered
  against it, the fabric rolls, the allocations, and the onward transfers that draw on it.
- **Challan Register** (*Planning → Challan Register*) lists every transfer that has a challan. One
  search box finds a number at every step it travelled.
- The number prints on the bag register, the roll register and the yarn allocation PDF.

### Bags and rolls follow the delivery, not the plan

A spinner delivers yarn in part-loads and a knitter sends fabric back the same way, so the registers
are built from what each delivery actually brought:

- **Register Yarn Bags** on a validated receipt creates the bags for *that* challan, at the received
  quantity, stamped with the challan, its date, the spinner and the stock lot. Bag numbers continue
  across challans, so bag 005 is always a different physical bag from bag 001.
- **Register Fabric Rolls** does the same for grey or dyed fabric coming back: one set of rolls per
  challan, each carrying its lot number.
- **Select Bags** on a yarn allocation lets the storekeeper tick the bags that physically go to the
  knitter, instead of retyping kilos. Issuing the allocation sends those bags with it, and the
  allocation shows how many bags and what they weighed.
- A bag cannot go out on two allocations, and can be taken back if the wrong one was ticked.

### Actual fabric fills itself

The **Actual Fabric** on an allocation is worked out from the fabric that knitter actually sent back,
shared over the yarns in proportion to the kilos issued. Two knitters on one plan each get their own
share and never each other's. A supervisor can still correct the figure, and the correction stays
until more fabric arrives.

### Counted the way the yarn is actually bought

Cotton is bought in bags, filament in kilos, and the factory argues in whichever unit the delivery
came in. Every yarn line carries **both**: bags required, bags received, bags balance, and the same
in kilos. Received bags come from the register when the store has entered them, and are deliberately
**fractional** — rounding a part-bag up would hide a shortfall. A negative balance is still owed; a
positive one is over-received.

### Surplus yarn going to another order

An order that over-receives does not send the yarn back; the next order needing that count takes it.
**Yarn Used on Another Order** (GYX) records which order took what, and why, so the first order stops
carrying yarn it no longer has. An order cannot give away yarn it still needs — otherwise the shortage
turns up later as a stalled knitter instead of as a decision somebody took.

### Yarn that never reaches your store

A **Yarn Delivery Route** of *direct from the spinner to the knitter* says the spinner's challan
travels with the yarn and no delivery challan of yours exists for it — so nobody hunts for a gate pass
that was never raised.

### Rework that has to come back

A rework decision on rejected goods now records the whole cycle: who reworked it, the challan it went
out on, the weight sent, the **new lot** it came back under, the weight returned, and the loss in kg
and per cent. A lot sent for rework can no longer quietly never return, and the loss percentage stays
blank until it does.

### Cord and tape in bundles

Drawstring and tape are issued as a bundle count, not a weight. A **Bundle Weight** on the product
turns kilos into bundles and back, so the gate pass and the plan agree.

### Both directions on one screen

The yarn & fabric plan has a **Challans** tab: yarn sent and returned on one side, fabric expected,
received and still outstanding on the other, over a list of every delivery in and out with the
challan number each travelled on. A part-delivered plan shows every part, which is the point.

## 8c. Roll and lot tracking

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

## 8d. Cutting detail

Client blueprint points 33, 34, 35, 51, 78.

- **Cutting Marker**: lay length, marker width, layers (plies), efficiency and the **size ratio**; pieces per
  layer, pieces cut and kg per piece are computed.
- **Cut piece bundles**: bundle number per colour and size, pieces, and the **stock location** they sit in;
  one button moves them to embroidery or to sewing.
- **Fabric issued, consumed, wastage, rejection, returned** and the issue variance, beside the **allowed** wastage
  of the cutting rule.
- **Stage locations** created at install: Cutting, Embroidery / Printing, Sewing, Finishing, Packing, Leftover,
  Waste — plus Rejected.

## 8e. Stage 5b — Embroidery / printing (optional)

Client blueprint points 36–39.

- A plan per order and process (**embroidery, printing, washing**), with the process type master and the vendor.
- Colour × size lines with planned, sent, received, rejected and balance pieces, **rate per piece** and cost.
- One button creates the **vendor purchase order**, carrying the garment plan, the sales order and the order
  project, so the cost lands in order profitability.
- Quality result and defects per line; the stage prints as a PDF and appears in the order's stage strip.
- Entirely optional: an order that is not embroidered simply has no such plan.

## 8f. Packing and export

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

## 8g. Rejected goods

Client blueprint points 52, 53.

- A rejection is not an end state: **Rework, Downgrade, Scrap or Return to supplier**, and the decision is signed
  and dated.
- **Scrap** validates a standard stock scrap, so the loss leaves stock and the accounts; **Return** creates the
  delivery back to the supplier; **Downgrade** moves the goods to the leftover location.
- Defects, lot, roll, stage and supplier are recorded, so the same fault can be counted per mill and per month.
- **Nine quality checkpoints** are created at install: yarn, grey fabric and dyed fabric receipts, cutting,
  embroidery, printing, sewing, final garment and packing.

## 8b. After a revision: extra only, dates, challan lock (19.0.3.45–3.46)

- **Buy Extra Yarn** on the Garment Plan: one purchase order for the shortage only (requirement less what is already ordered). Earlier purchase orders are never changed. A blue bar lists the shortage per yarn.
- **Still to Order** column on the yarn lines; **Create RFQs** buys only this quantity.
- **Knit Extra Fabric** on the Yarn & Fabric Plan: a knitting order for the extra grey fabric only. Its yarn goes to the knitter on its own transfer and challan.
- **Grey fabric warning**: a dyed fabric with no Grey Fabric is named in a red bar on the Garment Plan instead of being skipped silently.
- **Removed colours** (quantity 0) drop their dyeing line on the next revision.
- **Dates**: Yarn Procurement Date and Procurement Deadline on the Yarn & Fabric Plan go to every yarn line (a line with its own date keeps it) and to the T&A *Yarn Procurement* activity. Fabric Production and Required Completion dates go to the T&A *Knitting* activity.
- **Challan lock**: Challan No., Challan Date and From Receipt are read-only once a transfer is Done.
- **Lot No.** on lot-tracked receipts: typed once, put on every fabric line.
- **Yarn allotment**: Delivery to Knitter fills itself with the open transfer to that knitter and lists only that knitter's transfers. Each yarn shows Required, Already Issued, Allocated and Remaining. A new allotment proposes only what is still to go. The bag column *Issued On* is renamed *Allotment*.

- **Check Stock** does not count yarn that was received for another open order and has not gone to its knitter yet.
- **Allotment Required** is what the knitting order consumes (the requirement rounded up as bought), so sending everything bought ends at Remaining 0.

## 8c. Points of 14 October (19.0.3.47–3.57)

- **Purchase orders from a plan stay RFQs** until Confirm Order (unless *Confirm Yarn Purchase Orders* is ticked).
- **Buy from Several Vendors** (Yarn & Fabric Plan and Garment Plan): one row per yarn and vendor for what is still to order; one RFQ per vendor. Splits one yarn between spinners and chooses the spinner for extra yarn. It does not buy more than is still to order. A yarn stays on a plan once (unique per plan).
- **Extra Fabric** and **Reason for Extra Fabric** on the Yarn & Fabric Plan: grey fabric on top of the order (wastage, a rejected lot) without changing the sales order. The yarn recalculates; a revision keeps it. Tracked in the chatter.
- **Challan correction**: a Garments Planning Planning Manager can change Challan No. and Date on a Done transfer; the chatter keeps the old value and the yarn bags follow.
- **Partially Completed** (red on the plan) when the plan needs more yarn or fabric than was bought, after a revision or Extra Fabric.
- **Allocate Yarn** on the Garment Plan, tab *Yarn Allotted to Knitter*.
- **Demo data** (Load Demo Data): one order buys its cotton from two spinners and has a challan corrected by a Planning Manager; the revised order adds Extra Fabric and runs the whole extra cycle; the order at the yarn stage keeps an open Extra Fabric shortage (Partially Completed).
- **Demo data**: *Deliveries in Parts* (default on) runs subcontracted orders the real way — yarn on two challans with bags per challan, yarn to the knitter in two trips on the same challans, fabric back in two lots with rolls per delivery, Actual Fabric filled by itself. *Order Revision* (default on) raises one knitted order afterwards and buys and knits only the extra.

## 9. Costing and profitability

Client spec §30 p.20 (production cost branch) · §31 p.20–21 (multi-level BOM cost report, final cost formula) ·
§42 p.29–33 (export order profitability) — BOM-05, SO-05.

- **Cost structure** on the final BOM: multi-level explosion garment → dyed fabric → grey fabric → yarn, with
  subcontracting charges (dye mill, knitter), labour from work-centre hourly costs, accessories and packing.
- Totals per piece and per dozen: **material + subcontracting + manufacturing + other = final cost**.
- Link to the standard BoM Overview; MO cost analysis from Manufacturing (Enterprise).
- **Odoo's own BOM Overview and MO cost match the garment cost** (19.0.3.68, client 23 October):
  - minutes per piece go on the BOM operations; the garment work centres make one piece per cycle (a capacity
    line set up by the module, 19.0.3.69), so Odoo times an order by its pieces - 100 pieces at 12 minutes are
    1,200 minutes, not 9 whole dozens;
  - order-level components (cartons, thread cones, per colour / size / order) are on the BOM as *Order-level*
    lines at the order's quantity per dozen; production orders still get the order's whole units;
  - garment material categories use **Average cost**, so received yarn and the knitting / dyeing receipts carry
    their cost into the fabric and the production order (with a standard price of 0 they reached it at 0).
    Stock already valued at 0 keeps that value until new receipts average it out.
  - **Update Odoo Costs** (Costing group) gives Odoo the prices the garment cost uses, where Odoo has none:
    the order's purchase price as product cost (stock on hand is revalued at it, so fabric or yarn sitting at 0
    gets its value), the order's knitting / dyeing price on the vendor price list, knitted / dyed fabric at
    Odoo's own BOM price, and embroidery / printing as a service line on the BOM at the order's rate
    (production orders skip services). A price already in Odoo is never changed; the list goes in the chatter.
  - Finished production orders keep the value they were closed with (Odoo does not revalue them).
- **Profitability**: every purchase, subcontract, transfer and production order of the plan carries the order
  project, so the standard project dashboard shows revenue and costs per order.

## 10. Delivery control

Client spec §34 p.22 (availability per colour/size, automatic reservation, authorised override) — DEL-01, DEL-02.

- Deliveries reserve finished goods per colour and size (standard make-to-order links).
- **Delivery above produced quantity is blocked** per sales order line, with a clear message.
- **Delivery Override** role may validate anyway; the control can be switched off per company.

## 11. Quality

Client spec §13 p.10 (Grey Fabric / Fabric / Final Inspection activities) · §33 p.21–22 (quality inspection before
packing). The receipt inspections and the Receipt Quality Control option go beyond the document (section 16).

- Quality points created at install: **yarn receipt**, **grey fabric receipt**, **dyed fabric receipt** and
  **final garment inspection**, failed goods to the **Rejected** location.
- **Receipt Quality Control** setting: *Check on the receipt (1 step)* (default) or standard Odoo
  **Receive, Quality Control, then Store (3 steps)**. With 3 steps, install/upgrade switches every warehouse to
  3-step reception and the receipt inspections move to the Quality Control operation; switching back restores 1 step.
  A warehouse set to 3 steps by hand in Inventory also gets its inspections moved.

## 12. Reports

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

### Analysis screens added for the detailed blueprint

| Report | What it answers | Points |
|---|---|---|
| **Dashboard** (Garments → Dashboard) | Which orders are running and what stage each is waiting in — including a dedicated **Order status board** with the same 8-stage pills as each order's own stage strip, one row per order | 58, 59 |
| **Production Tracking** | One row per order **and per stage**: status, current stage, planned and actual dates, delay | 61 |
| **Wastage Analysis** | Allowed % and kg against the actual wastage, with the variance, per knitting, dyeing and cutting document and per vendor | 62, 28, 17 |
| **Vendor Performance** | Ordered, received, pending, lead time, days late and on-time count per vendor and stage | 63 |
| **Embroidery / Printing** | Pieces sent, received, rejected, balance and cost per colour and size | 39, 60F |
| **Cartons** | Every carton of every shipment with weights and CBM | 49 |

Each of them prints as a PDF from its own Print menu.

## 13. Security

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

## 14. Installation and configuration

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

## 15. Demo data wizard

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

## 16. Traceability to the client document

### Every client section and where it is implemented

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

### Beyond the client document (added)

| Feature | Why |
|---|---|
| Demo data wizard (15) | Training and acceptance testing without typing orders |
| 8 Excel import templates (14) | Master data load (03 G-13) |
| Backward T&A scheduling from the delivery date, daily delay activities (5) | Spec §14 describes forward dates only (03 G-10) |
| Receipt inspections on yarn, grey and dyed fabric; Receipt Quality Control option 1 or 3 steps (11) | Spec §33 names only the garment inspection (03 G-11); user request 2026-09-15 |
| Re-plan with revisions (3) | "Unless specifically authorized" in §4 p.4 does not say what happens to existing documents (03 G-17) |
| Delivery control switch per company (10) | Lets a client run without the §34 control |
| Notifications and hidden buttons after each action | Usability: users must see that a button worked |

### Where the module differs from, or interprets, the document

| Client spec | Document says | Module does | Reference |
|---|---|---|---|
| §7 p.6, §17 p.12 | Required KG = KG/DZN × Qty DZN, example 2.50 KG/DZN | KG/DZN derived from size-wise consumption (§24 p.16–17), grossed up by dyeing and knitting loss; yield % applied | 03 G-01, G-02 |
| §25 p.17 | Cut 1,020, good 1,000, excess 20, rejected 5 | Good = cut − rejected; excess = good − required | 03 G-19 |
| §34 p.22 | "Manufactured Quantity ≤ Available Production Quantity" | Delivered ≤ produced per sales order line | 03 G-09 |
| §37 p.25–26 | Generic Draft → **Prepared** → Submitted → … | Stage-specific workflows as in the document's examples; no separate *Prepared* state | 01 §5 |
| §42 p.33 | Optional analytic plan with several dimensions | One analytic account per order (`EXPORT/<CUSTOMER>/<ORDER>`); dimensions deferred | 03 G-15, AD-11 |
| §4 p.3–4 | Main MO created on confirmation | One draft MO per colour/size, confirmed only when the final BOM is released (§32 p.21 "use the final approved BOM") | AD-4a |

## 8d. Requirements of 17 October (19.0.3.61)

- **GSM** on the sales order line (column after Quantity), carried to the Garment Plan's Order Lines and printed on
  the quotation / sales order PDF (only when the order has a GSM), the Garment Plan PDF and Production Planning.
- **Several dye mills**: each colour line of a Dyeing Plan has its own **Dye Mill**. It follows the plan's Dye Mill
  until the colour is ordered; change it to dye that colour elsewhere. Create Dye-Mill Order makes one order per mill,
  and each dyeing BOM names its own mill.
- **Dyeing wastage entered by hand**: column *Wastage (entered)* on the colour lines. When filled it replaces the
  calculated wastage (grey sent less dyed received and rejected) on the plan, the dye-mill analysis and the wastage
  analysis.
- **Challans to and from the dye mill**: the grey fabric's transfer to the dye mill picks the knitter's receipt in
  *From Receipt* and carries its challan; the dyed fabric receipt takes the dye mill's own challan number.
- **Cutting sessions** (Cutting → Cutting Sessions): on an approved cutting plan, **New Cutting Session** opens a
  session with its number (CS/year/nnnn), date and cutter. Choose the garment; the colours and sizes appear with
  Required, Good Before (earlier sessions) and Still to Cut. Record Cut Today and Rejected (Good, Excess and Short
  follow), add the marker in the session, and **Close Session**: its pieces are added to the cutting plan. One open
  session per cutting plan at a time; a closed session is locked (a Planning Manager can **Reopen** it, which takes
  its pieces off the plan again). **Register Cut Pieces** on a closed session makes bundles numbered with the session.
  Once a plan has sessions, its Actual Cut and Rejected are filled by the sessions only.
- **Demo data**: orders carry GSM, cutting runs in two daily sessions, one colour is dyed at a second mill and the
  first colour has an entered dyeing wastage.

## 8e. Production orders deleted by mistake (19.0.3.62, client 20 October)

- Only a **Garments Planning Manager** can delete a garment production order; other users are told to cancel it.
  A deletion is noted in the garment plan's chatter.
- The Garment Plan shows a red bar listing order lines with no production order (deleted or cancelled), and
  **Recreate Production Orders** makes them again: same variant and pieces, plan, project and sales order line,
  and the customer delivery waits for it again. Before the final BOM is released it waits in draft; after release
  it takes the released BOM and its share of the order-level components, and is confirmed.

## 8f. Assorted cartons by size and colour ratio (19.0.3.63, client 21 October)

- **Packing Method** on the packing list: *One colour and size per carton* (as before) or *Assorted by ratio*.
- **Carton Ratio** tab: Load Order Lines, then type the pieces of each article, colour and size in one carton
  (e.g. Black S 20, M 20, L 10, XL 10 and White S 20, M 10, L 20, XL 10). Number the Cartons makes as many ratio
  cartons as the order fills; the pieces left over are packed one colour and size per carton.
- Any carton's contents can be changed by hand (it is then marked *Changed by Hand*); **Apply Ratio to Cartons**
  puts a changed ratio into every carton not changed by hand.
- **Net Weight per Carton**: typed once, it goes to every carton (a part carton gets its share by pieces); a carton
  weighed or changed by hand keeps its own weight. Gross weight adds the empty carton as before.
- **Size & Colour Ratio PDF**: carton number (identical consecutive cartons as one range, e.g. 0001 - 0010),
  cartons, article, colour, one column per size, pieces per carton, total pieces, net and gross weight per carton
  and in total, and CBM, with a summary by article, colour and size.
- **Carton-wise PDF** (19.0.3.65): every carton on its own row - carton number, article, colour, one column per
  size, total pieces, net and gross weight and CBM. A carton holding several articles or colours shows one row per
  article and colour, with its carton number, total, weights and CBM once. Totals per size at the bottom. The
  Packing List and Size & Colour Ratio reports stay as they were.

## 8h. Enhancement requirements of 27 October (19.0.3.69)

- **PO #**: the order's Export Reference is called PO # on the order, the packing lists and their PDF / Excel.
- **Stages in working order** on the garment plan and its PDFs: T&A, Yarn, Grey Fabric, Dyeing, Cutting,
  Embroidery, Final BOM, Production, Finished Goods, Packing, Delivery. Packing is a stage of its own before
  Delivery (current stage and the kanban columns).
- **Per dozen**: a new final BOM is written for 12 pieces; the BOM Lines show Per Piece and Per Dozen (also for
  BOMs written per 100 pieces before). Garments are ordered in pieces or dozens only.
- **Remarks** on quality inspections (Notes renamed), in the inspection list, and a **Quality Inspection Report**
  PDF (Print menu of the inspections).
- **Ratio cartons, one colour per carton** (default): each colour's sizes make one carton (Black S 4, M 8, L 8,
  XL 4 = 24 pieces). *All colours in one carton* keeps the earlier way. A ratio carton above the carton type's
  pieces is refused. Lists numbered before keep the earlier way.
- Carton-wise and Size & Colour Ratio PDFs: the second row of a carton no longer shifts its columns.
- **Final BOM Excel**: components per piece, per dozen and for the order, operations, and the cost structure
  (Costing group) with formulas.
- **Total Garment Quantity** (pieces and dozens) under the order lines and on the order PDF.
- **Subcontract Knitting** is ticked on a new Yarn & Fabric Plan; unticking it warns that knitting is in house.
- **No. of Bags** on yarn purchase lines (kg ÷ bag size, rounded up), with the total kg, also on the printed PO.
- **Set values on many bags or rolls**: Set Actual KG on Many Bags / Set a Value on Many Rolls (and Set Values on
  the register lists) — Select All or some, type the value once, Apply to Selected. Rolls are also inspected in one
  go: **Approve Selected** / **Reject Selected** (19.0.3.70, client voice note of 27 October).
- **Ready to Pack**: export-ready garments (produced, in the store, in no carton yet) on the packing list, the
  ratio rows and the carton contents; numbering more than is ready warns.
- **Rejected at final inspection**: the order keeps the ordered pieces, the line shows Rejected and Deliverable,
  the open delivery is reduced to what is deliverable, and a delivery short only by rejected pieces makes no
  backorder (2,000 ordered, 200 rejected, 900 + 900 delivered).
- **Cutting session**: Required, Cut Today, Rejected, Total Cut (good pieces of all sessions) and Still to Cut =
  Required − Total Cut. Cutting above the planned cut needs a Garment Planning Manager.
- **Rejected Goods report** in PDF and Excel (selected records, or all), with totals by stage and decision; pivot
  and graph views.
