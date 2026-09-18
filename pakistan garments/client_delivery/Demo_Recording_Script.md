# Demo Recording Script — Garments Planning & Production (Odoo 19)

For: Rafiur Rahman Rafit · recording for the partner and his client
Module: `dotbd_garment_planning` 19.0.1.3.0 · Length: about 35 minutes · Demo database: http://127.0.0.1:8171 (admin / admin)

The order of the recording follows the client's own requirement file **Garments Manufactring Planning Module.docx**,
so the client hears his own document being answered section by section. Section and page are given per scene.

---

## Before you press record

| # | Check | Why |
|---|---|---|
| 1 | Demo server running on 8171 and demo data loaded (9 orders at every stage) | Every screen has data; nothing looks empty |
| 2 | Log in as **admin**, switch the theme to **light** (avatar → My Profile → light) | Dark screens record badly on a projector |
| 3 | Browser zoom **100 %**, window **1600 × 900**, hide bookmarks bar | Text stays readable in the video |
| 4 | Close other tabs, silence chat and mail notifications | Nothing private appears on screen |
| 5 | Open these tabs in advance: Garments → Order Status · Sales → Orders · the guide PDF | Fast switching, no searching while recording |
| 6 | Keep this script on a second screen or printed | You never look for words |
| 7 | Record at 1080p, microphone tested, speak slowly | Client may replay it for his team |

**If a number on your screen differs from this script** (free stock, dates, document numbers), say the formula, not the
number: "required minus free stock equals what we buy". The formulas never change.

---

## Scene 1 · Opening (1 minute)

**Say:** "Assalamu Alaikum. I am Rafiur Rahman Rafit. This is the Garments Planning and Production module built on
Odoo 19 Enterprise. I will show one complete order, from the buyer's order to the finished garments, delivery and
profit. Everything you see follows your requirement document, section by section."

**Show:** the Garments menu, then Garments → Planning → Order Status.

**Say:** "This board answers the first question management always asks: where is each order today? Every card is one
buyer order; the column is the stage it is waiting in — Yarn, Grey Fabric, Dyeing, Final BOM, Cutting, Production,
Delivery." *(Client document §35, p.23)*

---

## Scene 2 · How the whole flow works (2 minutes)

**Say:** "Your document describes this chain: Sales Order → Garment Planning → Yarn → Fabric → Time and Action →
Dyeing → Cutting → Final BOM → Manufacturing → Finished Goods → Delivery. That is exactly the order I will follow.
One important point from your own section 41: this is not a separate manufacturing system. Every step creates normal
Odoo documents — purchase orders, subcontracting, manufacturing orders, project tasks, delivery orders — so your
stock, costing and accounting stay standard Odoo." *(§1–§2, p.1–2 and §41, p.28–29)*

**Background for your own preparation:** HOW_TO_USE section 0.6 explains why factories control material this
hard — the cost share of fabric, material sitting at the knitter and the dye mill, leakage, and what buyers,
banks and EU/US rules require. Read it before recording; do not quote legal dates to the client without
checking them first. Every stage in Part 2 of that guide also has a block **"Business rules and who asks for
them"** — money, control, buyer/bank/law, and the question a CEO asks — and every step in Part 3 has a one-line
**Business purpose**. Read the block for a stage before recording that scene; it gives you the answer if the
client or a CEO asks "why do we need this screen at all?".

**Show:** open one finished demo order (GP/2026/0009) and point at the smart buttons: Sales Order, Production,
Purchases, Transfers, T&A Tasks, Order Project, Profitability.

---

## Scene 3 · Master data (3 minutes) — §38, p.26–27

**Say:** "Before planning, the system needs your master data. It is entered once."

**Show and say, one by one:**
1. Inventory → Products → **Cotton 30/1 Combed** → tab **Garment**: "Yarn, count 30/1, 100 % cotton, bag size 25 kg,
   and the supplier price."
2. **Grey Pique 220 GSM** → tab **Garment**: "Grey fabric, and here the yarn composition: 95 % cotton, 5 % spandex.
   This is how the system knows which yarns make one kilo of fabric."
3. **Dyed Pique 220 GSM** → tab **Attributes & Variants**: "The dyed fabric exists in four colours, so stock is kept
   per colour." → tab **Purchase**: "The dye mill's charge per kilo."
4. **Polo Shirt PS-101** → **Attributes & Variants**: "Colour × Size gives 12 variants." → tab **Garment**:
   "Size-wise fabric consumption: S 0.35, M 0.38, L 0.42 kg per piece — this is your section 24 — and the accessory
   rules: 3 buttons per piece, one main label, one polybag, 20 pieces per carton, thread by consumption —
   your sections 28 and 29."
5. Garments → Configuration → **Lab Dips** and **Loss Formulas**: "Approved lab dips per colour, and the loss
   percentages: knitting 3 %, dyeing 8 %. These are settings, not fixed code, so you can change them any time."

---

## Scene 4 · The buyer's order (3 minutes) — §3 and §4, p.2–4

**Do it live.** Sales → Orders → New.
- Customer **ABC USA**
- Add a product → **Polo Shirt PS-101** → in the grid type Black S 100, M 200, L 200; White S 100, M 200, L 200 → Confirm
- Tab **Export**: tick Export Order, country United States, reference EXP-7781, LC reference LC-7781
- Tab **Other Info** → Customer Reference `ABC-PO-7781`, Delivery Date 60 days later
- **Confirm**

**Say while it saves:** "1,000 pieces, 83.33 dozens. The grid is your section 3: product, colour, size, quantity and
dozens. On confirmation the system did automatically what your section 4 asks: it checked the garment configuration,
created the planning record, created one production order per colour and size, created the order project, and created
the analytic account EXPORT/ABC-USA for profit tracking."

**Show:** the smart buttons — Garment Plan, Manufacturing (6), Delivery, Project.

**Say:** "The production orders are still draft on purpose. Material is reserved only after the final BOM is approved,
so nothing is blocked too early."

---

## Scene 5 · The Garment Plan (2 minutes) — §5, p.4–5 · §35, p.23 · §39, p.27–28

**Show:** the new plan (GP/2026/00xx).

**Say:** "This is the control record your section 5 asks for: linked to the sales order, the customer, the variants,
the production orders and the delivery date. The strip at the top is the live status of all nine stages, and
*Current Stage* tells you where the order is waiting. The tabs below are your five planning stages."

**Click** **Generate Stage Plans**.

**Say:** "One button calculated the whole material plan from the order and the master data."

**Show** each tab and read the numbers:
- Dyeing: "Black 195 kg, White 195 kg of dyed fabric" *(§17, p.12)*
- Yarn & Grey Fabric: "Grey fabric 423.91 kg, yarn 437.02 kg"
- Cutting: "Six colour-size lines"
- Final BOM: "Draft, ready for stage 5"

**Say the maths:** "Black: 100 × 0.35 + 200 × 0.38 + 200 × 0.42 = 195 kg. Both colours 390 kg. Dyeing loses 8 %, so
grey fabric is 390 ÷ 0.92 = 423.91 kg. Knitting loses 3 %, so yarn is 423.91 ÷ 0.97 = 437.02 kg. This is the
backward calculation your factory does by hand today."

---

## Scene 6 · Yarn requirement and purchase (4 minutes) — §6–§8, p.5–7

**Show:** plan → tab Yarn & Grey Fabric → open the plan.

**Say:** "Section 6 asks for these fields: planning number, sales order, customer, fabric, fabric requirement and the
dates. Section 7 asks for yarn lines with count, content, yield, KG per dozen, required KG and bags."

**Show** the yarn lines: "Cotton 95 % → 415.17 kg → 17 bags of 25 kg. Spandex 5 % → 21.85 kg → 5 cones. Bags are
always rounded up, because you cannot buy half a bag."

**Do:** fill the dates, tick **Subcontract Knitting**, choose **Knit Line Mills**, then click **Check Stock**.

**Say:** "Section 8: first check what is already in store. Free stock 310 kg cotton, so we buy only 104.80 kg. This
alone stops over-buying."

**Do:** **Submit** → **Approve**.

**Say:** "Approval created the purchase request automatically — your section 8 — with the yarn, quantity, vendor,
required date and the references back to this plan and the sales order."

**Show:** Purchases → the RFQ → **Confirm Order** → **Receipt** → Quality Checks → Validate the inspection → Validate
the receipt.

**Say:** "Receiving yarn is a normal Odoo receipt with a quality check. The plan status moved to Yarn Received by
itself, and on the Garment Plan the Yarn stage is now green."

---

## Scene 7 · Knitting at the subcontractor (3 minutes) — §9–§10, p.7–8

**Do:** on the fabric plan click **Start Knitting**.

**Say:** "Section 9 asks the system to create the fabric BOM. Here it is: for 100 kg of grey fabric, 97.94 kg cotton
and 5.15 kg spandex — the yarn shares plus the knitting loss. Section 10 asks for subcontracting: the system created a
purchase order to the knitter."

**Show:** the knitting PO → **Confirm Order** → the two smart buttons.

**Say:** "Confirming sent the yarn to the knitter — this transfer — and Odoo keeps that stock in your books while it
sits at his factory. When he returns the fabric we receive it here with an inspection."

**Do:** validate the resupply, then receive the grey fabric.

**Show** the Tracking group: "Sent 437.01, expected 423.91, received 423.91, balance zero. Rejection and wastage have
their own fields, exactly as section 10 lists." → **Complete**.

---

## Scene 8 · Time & Action (3 minutes) — §12–§15, p.9–11

**Show:** Garments → Planning → Time & Action, open your order's group.

**Say:** "Section 12 asks for a project per sales order; section 13 lists thirteen activities — yarn procurement,
knitting, inspections, dyeing, cutting, sewing, embroidery, printing, finishing, packing, final inspection, dispatch.
They are created for every order with dates already calculated."

**Show** the Sewing line: "Required 1,000 pieces, plan per day 250 → four working days. Section 14: the system counts
working days only, using your factory calendar and holidays."

**Do:** type an actual start and an actual end two days late on Yarn Procurement.

**Say:** "Delay two days, status Completed. Section 15's report shows planned against actual and the delay for every
activity, and the late ones raise a daily alert for the responsible person. You can also see it as a Gantt chart."

**Show:** the Gantt view for a moment.

---

## Scene 9 · Dyeing (4 minutes) — §16–§21, p.12–15

**Show:** plan → tab Dyeing → open the dyeing plan.

**Say:** "Section 17: quantity per colour, dozens × kg per dozen. Section 18: dye mill, deadline, and the colour lines,
with Fabric 1 and Fabric 2 when a garment uses two fabrics — for example a hoodie body and its rib collar."

**Do:** choose **ABC Dyeing**, set the deadline, then pick the **approved lab dip** per colour.
Try a White lab dip on the Black line to show the refusal.

**Say:** "Section 19 asks that dyeing runs only against the approved lab dip. The system refuses a wrong colour, so a
whole lot cannot be dyed against the wrong standard."

**Do:** **Approve** → **Create Dye-Mill Order** → open the PO → **Confirm Order** → validate the resupply →
receive Black 200 kg, White 195 kg with the inspection.

**Say:** "Section 20: grey fabric sent, dyed fabric received, and here is the tracking — sent 211.97 per colour,
received 200 and 195, shortage and wastage calculated: 11.97 and 16.97 kg. Section 21's vendor report compares dye
mills on kilos sent, received, rejection, wastage and average completion time."

**Show:** Garments → Reporting → Dye-Mill Vendors for a few seconds.

---

## Scene 10 · Final BOM and cost (4 minutes) — §27–§31, p.18–21

**Show:** plan → tab Final BOM → open it.

**Do:** enter **Other Cost per Dozen 4.80** → **Generate BOM**.

**Say:** "Section 27: the final BOM with fabric, accessories and packing. Look at the lines: dyed fabric per colour and
size — 35, 38, 42 kg per 100 pieces — buttons 300 per 100 pieces, main label, care label, polybag, and the size label
only for its own size. Section 28 and 29: every accessory is calculated by a rule you can change — per piece, per
dozen, percentage, fixed, per colour, per size, per order, or consumption based."

**Show:** the Order-level Components tab: "Cartons: 1,000 ÷ 20 = 50 cartons. Thread: 150 m per piece ÷ 5,000 m per
cone = 30 cones. These do not scale per piece, exactly as your section 29 example."

**Do:** **Compute Cost**.

**Say:** "Section 31, the cost report you asked for: material 1.45, subcontracting 0.44, manufacturing 0.00 because
work centre times are not entered yet, other costs 0.40 — total 2.29 per piece, 27.48 per dozen. And the Cost
Structure tab explodes it level by level: garment → dyed fabric → grey fabric → yarn, exactly the hierarchy in your
section 30."

**Do:** **Submit** → **Approve** → **Release Production**.

**Say:** "Section 32: the production orders now use the approved BOM and are confirmed, with work orders Cutting,
Sewing, Quality Check and Packing."

---

## Scene 11 · Buying the trims (1 minute) — §27, p.18 · §42, p.30

**Show:** a purchase order for buttons, labels, polybags, thread and cartons, with the order's **Project** selected.

**Say:** "Trims are bought with a normal purchase order. The only thing to remember is to select the order's project,
so the cost lands on this order's profit — and the purchase then also appears on the Garment Plan."

---

## Scene 12 · Cutting (3 minutes) — §22–§26, p.15–18

**Show:** plan → tab Cutting → open the cutting plan → **Approve**.

**Say:** "Section 23: the colour and size quantities come from the sales order. You record what was actually cut."

**Do:** Black M: actual cut **204**, rejected **4**; other lines as required; cutting wastage **2**.

**Say:** "Section 25 asks to separate excess and rejection: cut 204, rejected 4, good 200, excess 0, and the fabric
consumed 204 × 0.38 = 77.52 kg. Section 26 asks for reconciliation, and here it is: received 395, consumed 390,
wastage 2, rejection 1.52, remaining 1.48 kg. You always know how much fabric is left."

**Do:** **Complete Cutting** → **Post to Production Orders** → **Reconcile**.

**Say:** "Posting puts the real consumption on the production orders, and the rejected pieces' fabric is scrapped
against that order, so your costing shows the truth, not the plan."

---

## Scene 12b · Wastage and rejection, all stages in one pass (3 minutes) — §10 p.8 · §20 p.14 · §25–§26 p.17–18

The partner asked for this explicitly ("demonstrate waste method on stages"). Record it as one continuous pass, using the
orders already in the demo database. Full detail: HOW_TO_USE, section *Wastage and rejection*.

**Say first:** "Material is lost at every stage — yarn at the knitter, weight at the dye mill, fabric and pieces at
cutting. The rule here is simple: every loss is recorded where it happens, on that stage's own document, and it is
either typed by the person who saw it or calculated from the transfers. Nothing is hidden in one total."

| # | Screen | Show / type | Say |
|---|---|---|---|
| 1 | Yarn & Fabric plan, *Tracking* | Sent 437.01 · Expected 423.91 · Received 423.91 · Balance 0 — and the **Rejected** and **Wastage** fields | "If the knitter returns 420 kg instead of 423.91, the balance stays open at 3.91 kg until somebody types it as rejected. The plan cannot be completed while material is unaccounted for." |
| 2 | Dyeing plan, colour lines | Grey sent 211.97 · received Black 200 / White 195 · **Wastage 11.97 / 16.97** | "Wastage is calculated: grey sent minus dyed received minus rejected. Nobody types it, so nobody can hide it." |
| 3 | Reporting → Dye-Mill Vendors | the same kilos per mill | "And here the mills are compared: kilos sent, received, rejection, wastage, average days. This is how you choose who dyes your next order." |
| 4 | Cutting plan | Black M cut **204**, rejected **4**, Cutting Wastage **2** | "Cutting has two different losses: pieces rejected, and fabric wasted as end bits and marker loss. They are separate numbers because they have different causes." |
| 5 | Cutting plan header | available 395 − consumed 390 − wastage 2 − rejection 1.52 = **remaining 1.48** | "This is the fabric reconciliation your document asks for in section 26. At any moment you know how many kilos are left." |
| 6 | Inventory → Operations → Scrap | the **1.52 kg** scrap on the Black M production order | "The rejected pieces' fabric is really scrapped against that production order, so stock and cost tell the truth — it is not only a note in a report." |

**Close the scene:** "So three stages, three kinds of loss, all per order and per supplier, and all printable as PDF."

**If asked about sewing losses:** be honest — garments spoiled in sewing or finishing are handled by standard Odoo
scrap on the production order and by the final inspection; there is no separate 'sewing waste' field. If they want
one per operation, that is a change request.

---

## Scene 12c · The second document: bags, rolls, embroidery, packing and rejections (6 minutes)

These are the points of the client's *Detail Garments Development Project* document (84 points). Status sheet:
`client_delivery/Garments_83_Points_Status.pdf` — **all 84 points are built**. Show them in one pass.

**Say first:** "Your second document went deeper: bag by bag, roll by roll, carton by carton. That is exactly how a
factory loses or keeps its margin, so all of it is in the system."

| # | Screen | Show | Say |
|---|---|---|---|
| 1 | Configuration → Yarn Packaging | a bag of **100 lbs** = **45.36 kg** | "Your spinner quotes in pounds, your store weighs in kilos. The system converts, and the bag count follows." |
| 2 | Yarn & Fabric plan → **Bag Register** | rows per bag, actual weight typed, **Difference** | "Every bag has a number and two weights: what it should be and what it was. The difference is your claim against the spinner." |
| 3 | Yarn & Fabric plan → **Allocate Yarn** | allocated kg, allowed wastage 3 %, expected fabric, variance | "This is what the knitter must give back. When he gives less, the variance is on the document — not in an argument." |
| 4 | Yarn Returns | a return with its transfer | "Leftover yarn comes back into stock with a real transfer." |
| 5 | Yarn & Fabric plan → **Roll Register** | GSM, width, shrinkage, tolerance flag, Approved / Rejected | "Fabric is bought and claimed roll by roll. A roll outside your GSM tolerance is flagged before it is cut — and dyeing is blocked until a roll is approved." |
| 6 | Embroidery / Printing | pieces sent, received, rejected, balance, cost | "Panels that leave the factory come back on a document the vendor signs." |
| 7 | Packing & Export → **Number the Cartons** → Packing List PDF | carton numbers, contents, net and gross weight, CBM | "This is the document your bank and your forwarder read, and it comes from the same numbers as production." |
| 8 | Quality → Rejected Goods | the four buttons: rework, downgrade, scrap, return | "A rejection is not an end state. Somebody decides what happens to the goods, and the decision is signed and dated." |
| 9 | Reporting → Wastage Analysis | allowed % against actual, variance per process and vendor | "This is the answer to 'are my losses normal?' — the rule per process, vendor and date, against what really happened." |
| 10 | Reporting → Vendor Performance · Production Tracking · Dashboard | on-time %, lead time · stage rows per order · orders by stage | "Who delivers on time, where every order stands, and one screen for the whole floor." |

**Close the scene:** "Every point of that document is working today, and the status sheet lists all 84 of them."

---

## Scene 13 · Production and finished goods (2 minutes) — §32–§33, p.21–22

**Show:** one production order → components available → **Quality Checks** → Validate the final inspection →
**Produce All**.

**Say:** "Section 33: production, quality inspection, packing, and the finished garments go into stock per colour and
size. The plan's strip now shows Production and Finished Goods completed."

---

## Scene 14 · Delivery and the control (2 minutes) — §34, p.22

**Show:** the sales order → **Delivery**.

**Say:** "Every colour and size is reserved from the goods we just produced."

**Do:** set Black M to **210** → **Validate** → show the refusal message → set it back to **200** → **Validate**.

**Say:** "This is the important control in your section 34: you cannot deliver more than you produced. Only a user with
the Delivery Override right can force it. Shipping the wrong quantity is what makes LC documents fail."

---

## Scene 15 · Invoice and profit per order (2 minutes) — §42, p.29–33

**Do:** Sales order → **Create Invoice** → Confirm. Then the plan → **Profitability**.

**Say:** "Revenue 6,500. Costs: yarn, knitting, dyeing, trims — 1,355.56 — and manufacturing 1,676.02. Margin
3,468.42 on this one export order. Your section 42 asked exactly for this: one analytic account per export order,
with revenue and every cost attached, so you know the profit per order and not only per month."

---

## Scene 16 · Reports and control (3 minutes) — §36, p.23–25 · §37, p.25–26

**Show:** Garments → Reporting, open two or three quickly.

**Say:** "Section 36 asks for eight reports. They are all here: production planning, yarn requirement, fabric planning,
time and action, dyeing and dye-mill vendors, cutting, BOM cost, and the order status board. Each one is on screen —
you can filter, group and export to Excel — and each one prints as PDF."

**Say:** "Section 37 asks for approvals. Every stage has its own workflow: draft, submitted, approved, and so on, and
after approval the planner cannot change the key numbers; only a Planning Manager can. There are five roles: user,
planner, planning manager, costing, and delivery override."

---

## Scene 17 · Closing (1 minute)

**Say:** "So, from your document: sales order with variants and dozens, automatic planning, yarn requirement and
purchase, fabric BOM, knitting and dyeing as subcontracting, time and action with delays, cutting with reconciliation,
final BOM with accessories and cost, production, delivery control, and profit per export order — all on standard Odoo
documents, as your section 41 recommended.

The module is one installation: it installs the apps, creates the settings, the roles and the starting data. Master
data can be imported from Excel templates. Thank you — I am happy to answer questions or show any part again."

---

## Quick reference — numbers you will say

| Where | Number |
|---|---|
| Order | 1,000 pcs = 83.33 dozens, 2 colours × 3 sizes |
| Dyed fabric | 195 kg per colour, 390 kg total |
| Grey fabric | 423.91 kg (390 ÷ 0.92) |
| Yarn | 437.02 kg (423.91 ÷ 0.97): cotton 415.17 → 17 bags, spandex 21.85 → 5 cones |
| Fabric BOM | per 100 kg: cotton 97.94, spandex 5.15 |
| Dyeing | sent 211.97 per colour; received 200 / 195; wastage 11.97 / 16.97 |
| Final BOM | per 100 pcs: fabric 35 / 38 / 42, buttons 300, labels 100; order level 50 cartons, 30 cones |
| Cost | 1.45 + 0.44 + 0.00 + 0.40 = 2.29 per piece = 27.48 per dozen |
| Cutting | cut 204, rejected 4, good 200, fabric 77.52 kg; remaining 1.48 kg |
| Profit | revenue 6,500 − 1,355.56 − 1,676.02 = 3,468.42 |

## If something goes wrong while recording

| Problem | What to do |
|---|---|
| A button seems to do nothing | Look at the top right: every action shows a green message. Read it aloud |
| Quality check window | Its button is **Validate** (not Pass); after the checks, press the transfer's own **Validate** |
| "You still need to do the quality checks" | Open Quality Checks in the header first |
| Delivery refuses | That is the control in §34 — explain it, then correct the quantity |
| A screen is empty | You are on a different order; go back through Garments → Planning |
| Numbers differ from this script | Say the formula instead of the number |
