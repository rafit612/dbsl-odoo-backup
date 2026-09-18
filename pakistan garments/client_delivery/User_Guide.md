# Garments Planning & Production — User Guide

Odoo 19 Enterprise · module "Garments Planning & Production" · version 19.0.1.3

This guide is for the people who set up and use the system: planners, planning managers, merchandisers,
store and production staff, and costing. It follows one order from sales order to delivery.
The example numbers are the sample order used in the Solution Document: 1,000 polo shirts in Black and
White, sizes S, M and L.

---

*References such as "§7 p.5–6" point to the section and page of your requirement file "Garments Manufactring Planning Module.docx" (33 pages).*

## 1. Who does what

| Role (Settings > Users) | What the person can do |
|---|---|
| **Garments Planning: User** | See all plans and reports, enter sales orders, record T&A actual dates and cutting quantities, record lab dips. Also gets working access to Sales, Purchase, Inventory, Manufacturing, Project and Quality. |
| **Garments Planning: Planner** | Everything a User does, plus prepare and submit stage plans, generate RFQs, BOMs, knitting and dye-mill orders, post cutting to production. |
| **Garments Planning: Planning Manager** | Everything a Planner does, plus approve stages, release production, re-plan an order, change data after approval, Garments settings. |
| **Garments Special Rights: Garment Costing** | BOM cost structure, cost report, profitability (read access to accounting). |
| **Garments Special Rights: Delivery Override** | Validate a delivery for more garments than production has finished. |

The administrator is Planning Manager and Garment Costing from the start.

---

## 2. One-time setup

*Your requirement document: §38 p.26–27 (master data), §41 p.28–29.*

> To learn first, load sample orders: **Garments → Configuration → Load Demo Data** (test databases only). Step-by-step
> walkthrough with the demo orders: `HOW_TO_USE.md` in the module folder.

### 2.1 Settings (Garments > Configuration > Settings)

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

### 2.2 Master data with the import templates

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

### 2.3 What each product needs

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

### 2.4 Time & Action template (Garments > Configuration > T&A Template)

13 activities are provided: Yarn Procurement, Knitting, Grey Fabric Inspection, Dyeing, Dyed Fabric Inspection,
Cutting, Sewing, Embroidery, Printing, Finishing, Packing, Final Inspection, Dispatch. For each one set:

- **Quantity Source**: where the required quantity comes from (order pieces, dozens, yarn kg, grey kg, dyed kg, or manual)
- **Start after (working days)**: offset from the order start
- **Plan per Day**: daily capacity; the end date is then *start + ⌈required ÷ plan per day⌉ working days*
- **Duration (working days)**: used when there is no daily plan
- Department and responsible person

Working days and public holidays come from the company's working schedule (Settings > Employees / Working Schedules).

### 2.5 Work centres

Cutting, Sewing, Quality Check and Packing are created with hourly cost 0. Enter your hourly costs
(Manufacturing > Configuration > Work Centers) so labour appears in the BOM cost.

Also enter the **operation times** on each style's bill of materials (Manufacturing > Products > Bills of Materials >
tab *Operations*): minutes per 100 pieces for cutting, sewing, quality check and packing. Until you do, work orders
have no expected duration, so planning by capacity and the labour cost stay empty. The operations themselves already
work without it.

---

## 3. Order to delivery

**Sales order → Garment Plan → Yarn & Fabric → Dyeing → Cutting → Final BOM → Production → Delivery**, with
Time & Action running alongside from the day the order is confirmed.

### Step 1 — Sales order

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

### Step 2 — Garment Plan (Garments > Planning > Garment Plans)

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

### Step 3 — Yarn & grey fabric (stage 1)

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

### Step 4 — Time & Action (stage 2)

*Your requirement document: §12–§15 p.9–11.*

Garments > Planning > Time & Action (or the T&A tab on the plan). Every activity shows required quantity,
plan per day, *Will Start*, *Will End*, actual start and end, actual quantity, delay days and status.

- Enter **Actual Start** when work begins and **Actual End** when it finishes (the task is then marked done).
- **Gantt** view: drag an activity to move it; its Will Start and Will End follow.
- With **backward scheduling**, the last activity ends on the delivery date; if that would mean starting in
  the past, the plan starts today and a message warns that the delivery date is at risk.
- **Reschedule T&A** on the plan recalculates after quantities change.
- Once a day, late activities get a **T&A Delay** activity for the responsible person.

### Step 5 — Dyeing (stage 3)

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

### Step 6 — Cutting (stage 4)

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

### Step 7 — Final BOM and production release (stage 5)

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

### Step 8 — Production and quality

*Your requirement document: §33 p.21–22.*

Your floor staff work operation by operation: **Manufacturing > Operations > Work Centers Overview** shows one card
per work centre with the jobs waiting; **Work Orders** (or the Shop Floor tablet view) is where an operator presses
Start and Done. Anyone with the *Garments Planning: User* role can do this; the planner and manager roles are not
needed. The office can also finish a whole order in one step with *Produce All*.

Standard Manufacturing: work orders Cutting → Sewing → Quality Check → Packing, the final garment quality
check, then **Produce**. Finished goods go into stock per colour and size and are reserved for the sales order's delivery.

Quality checks are also created on receipts of yarn, grey fabric and dyed fabric; failed goods go to the Rejected location.
With 3-step receipts the checks are on the Quality Control transfer instead, and goods can be used after the Storage transfer.

### Step 9 — Delivery

*Your requirement document: §34 p.22.*

The delivery order of the sales order reserves the finished garments line by line. Validating more than has been
produced for a colour and size is **blocked** with a message showing delivered and produced quantities.
A **Delivery Override** user can validate anyway.

### Re-plan and cancel

*Your requirement document: §4 p.4 ("unless specifically authorized"), §37 p.25–26.*

- **Re-plan** (Planning Manager, on the plan): the plan becomes *Superseded*, a new revision is created on the
  same order and project, and the stage plans, purchase orders, transfers and production orders move to it.
- Cancelling the sales order cancels its plan. Setting the order back to quotation and confirming again creates a new plan.

---

## 4. Reports (Garments > Reporting)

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

## 5. Common messages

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
