# Garment Planning — update and testing guide

Farhan bhai, I am sending the videos one by one, eight short videos in sequence, each with a screenshot,
the same way you send them to me. This PDF supports them. **Part 1** explains what the system does now
for your six requirements. **Part 2** is a step-by-step list to check everything on your test server. If
anything does not match, send me a screenshot with the section and step number.

| Video | What it shows | Check it in |
|---|---|---|
| 1 | Sales order → garment plan → yarn purchase; yarn dates on yarn lines and T&A | A4 |
| 2 | Yarn delivery 1; Challan No. and Date read-only after Done | A2, B4 |
| 3 | Yarn to the knitter; what Delivery to Knitter is; Required, Issued, Remaining | A3 |
| 4 | Yarn deliveries 2 and 3; each issue shows its own value | A5 |
| 5 | Fabric received in three parts, rolls and lots | B5, B6 |
| 6 | The final summary: yarn and fabric, every challan | B3, B5 |
| 7 | Order update: more pieces and a new colour; Buy Extra Yarn | A1, A6, B1 |
| 8 | The extra yarn sent to the knitter, extra fabric back | A1 |

---

## Part 1 — Your six requirements: what the system does now

This note answers the six updating requirements you sent on 8 October, in your numbering. For each one
it says what the system does now, where to find it, and how to use it. Each section also says plainly
which part was **already in the module** and which part was **added now**.

The examples use one order all the way through: **600 polo shirts**, one fabric, yarn bought from one
spinner and knitted by one outside knitter. The numbers are from a real run of the system.

### Summary

| # | Your requirement | Status | Where to look |
|---|---|---|---|
| 1 | A revision must recalculate yarn and fabric | **Done** | Sales Order → *Create New Revision* |
| 2 | Actual Fabric must fill itself when fabric is received | **Done** | Garment Plan → *Yarn Allotted to Knitter* |
| 3 | Challan number on receipts, knitter deliveries, allotment, reports | **Done** | Every transfer → *Challan No.* |
| 4 | Bags for the quantity actually received; bags issued to the knitter | **Done** | Receipt → *Register Yarn Bags* |
| 5 | Yarn sent vs fabric received, roll-wise, balance per fabric | **Done** | Yarn & Fabric Plan → *Challans* |
| 6 | Partial deliveries both ways; rolls lot-wise | **Done** | Garment Plan → *Transfers* |

---

### Requirement 1 — A revision recalculates the yarn and fabric

**You reported:** after *Create New Revision*, the plan showed the new piece count but the yarn and
fabric stayed at the old figure.

**What it does now**

- When the sales order no longer matches its garment plan, **the sales order tells you**. A yellow
  banner appears at the top of the order, lists the lines that changed, and a **Create New Revision**
  button appears on the order. This shows as soon as you change a quantity.
- Pressing it creates the new revision and **recalculates everything by itself**: dyeing quantities,
  grey fabric requirement, every yarn with its bags, and cutting quantities. There is no second button
  to press.
- It works whichever way the order changes:

| Change to the order | Pieces | Grey fabric | Cotton yarn |
|---|---|---|---|
| Starting order | 360 | 153.91 kg | 150.74 kg / 7 bags |
| A size is **increased** | 600 | 253.04 kg | 247.83 kg / 10 bags |
| A size is **decreased** | 540 | 225.65 kg | 221.00 kg / 9 bags |
| A colour is **added** | 660 | 275.22 kg | 269.54 kg / 11 bags |
| That colour is **removed** | 540 | 225.65 kg | 221.00 kg / 9 bags |

- **Purchase orders already sent to suppliers are never changed.** Only the requirement changes. The
  Garment Plan then shows a blue bar with the yarn still to buy, and **Buy Extra Yarn** makes a purchase
  order for that shortage only. **Knit Extra Fabric** on the Yarn & Fabric Plan does the same for the
  knitter.
- **The chatter records what each revision changed**: the order lines, the total, the fabric, and each
  yarn with its bags. A later revision keeps the notes of the earlier ones, and the sales order's
  chatter holds the full history.
- The Garment Plan's **Yarn & Grey Fabric** tab now lists each yarn (kilos and bags) under the fabric,
  so you can read cotton and spandex on the plan itself.

**Good to know**

- A colour or size reduced to zero stays on the order line at zero, and its dyeing line is removed.
- *Generate Stage Plans* on a revision now updates the existing plans. It no longer creates a second
  yarn & fabric plan.
- *Recalculate from Yarn Composition* now also updates yarn lines that are already on a purchase order.
- **This replaces point 8 of the earlier answer document**, which told you to press *Generate Stage
  Plans* after a revision. That advice was wrong.

| Already in the module | Added now |
|---|---|
| *Create New Revision* moved the purchase orders and plans to the new revision | The recalculation; the banner and button on the sales order; the chatter history; the yarn list on the plan |

---

### Requirement 2 — Actual Fabric fills itself

**Your question:** *"Where should we record the Actual Fabric Received quantity/weight after the fabric
is received from the Knitter? We need to compare the planned/required quantity with the actual quantity
received."*

**The answer: you record it once, on the knitter's receipt, and nowhere else.**

| Step | Where | What you do |
|---|---|---|
| 1 | The knitter's receipt (Garment Plan → **Transfers** → the receipt) | Enter the kilos received in **Quantity**, write the knitter's **Challan No.**, press **Validate** |
| 2 (optional) | The same receipt → **Register Fabric Rolls** | Enter each roll's **Net KG** |

Nothing is typed on the Garment Plan or on the allotment. They read the receipt.

**Where you then see it and compare planned with actual — both on the Garment Plan:**

| Tab on the Garment Plan | Planned | Actual received | Difference |
|---|---|---|---|
| **Yarn & Grey Fabric** — one row per fabric | Fabric Requirement 249.46 kg | Fabric Received **120.00 kg** | Balance **129.47 kg** still to come |
| **Yarn Allotted to Knitter** — one row per allotment | Expected Fabric 245.60 kg | Actual Fabric **120.00 kg** | Variance -125.60 kg |

- **Balance** tells you how much fabric the knitter is still holding.
- **Variance** tells you whether the yarn you gave produced the fabric it should have. While fabric is
  still coming in, a negative variance is the part not yet received, not a loss.
- If a figure needs correcting, type over it. Your correction stays until more fabric is received.
- If one fabric goes to two knitters, each allotment receives only its own knitter's fabric.

**When you upgrade:** allotments you already have are refreshed from their receipts. Their Actual
Fabric was typed by hand before; after the upgrade it shows what the receipts say. If you had corrected
one by hand, enter that correction again.

| Already in the module | Added now |
|---|---|
| The allotment with Expected Fabric and Variance | Actual Fabric filled from the knitter's receipts |

---

### Requirement 3 — Challan number

**You asked for** a challan / reference number on receipts from the yarn vendor, on deliveries to the
knitter, on the yarn allotted to the knitter, and in the reports.

**The rule: one challan number follows the goods.** Yarn that arrives on challan 59002 goes on to
the knitter on challan 59002. No new number is created, so the number can be used to trace the yarn.

**How to use it**

| Where | What you do |
|---|---|
| **Receipt from the yarn vendor** | Type the spinner's **Challan No.** and the **Challan Date** written on the paper |
| **Transfer to the knitter** | In **From Receipt**, choose the receipt the yarn came in on. **Challan No. fills in by itself** with the same number |
| **Receipt from the knitter** | Type the knitter's **Challan No.** and date |

**Where you see it**

- **Garment Plan → Yarn Allotted to Knitter** tab: every allotment with its challan, bags, kilos
  allotted, fabric received and variance, and totals for bags and kilos.
- **Garment Plan → Transfers** button: every receipt and delivery of the order.
- **Garments → Planning → Challan Register**: every transfer that has a challan, across all orders.
  Search a number and it shows each step that yarn took, for example the receipt from the spinner and
  the transfer to the knitter.
- **On a transfer**: buttons for the **Yarn Bags**, **Fabric Rolls** and **Allocations** connected to
  that challan.
- **In the reports**: printed on the Yarn Allocation, the Yarn Bag Register and the Fabric Roll Register.

**Rules the system keeps**

- The same supplier cannot have the same challan number entered twice. That is the mistake that counts
  one delivery twice. Two different suppliers may use the same number; your own register has one
  spinner on numbers like 2, 51 and 16 and another on seven-digit numbers.
- If you correct the number on a receipt, the transfers sent on from it follow.
- One receipt's yarn may go to the knitter in more than one trip. Each trip carries that receipt's number.

| Already in the module | Added now |
|---|---|
| Nothing; there was no challan field | All of the above |

---

### Requirement 4 — Bags received, and bags issued to the knitter

**You asked** to register bags for the quantity actually received, linked to the challan, and to record
the bags when yarn is issued to the knitter.

**Receiving**

1. Validate the yarn receipt and write its challan number.
2. Press **Register Yarn Bags** on that receipt.

The system creates the bags **for that delivery only**. Each bag carries the challan, the date, the
spinner and the lot. The store enters each bag's **Actual KG**; the difference from the standard weight
is your claim against the spinner.

| Delivery | Challan | Cotton received | Bags created |
|---|---|---|---|
| First | 59002 | 125.00 kg | 001 to 005 |
| Second | 59003 | 75.00 kg | 006 to 008 |

Bag numbers continue from one delivery to the next. They do not restart for each challan, so a bag
number always means one physical bag. The bags of a receipt cannot be registered twice.

**Issuing to the knitter**

1. Open the allotment (**Garment Plan → Yarn Allotted to Knitter** → the row).
2. Press **Select Bags**. The list shows the bags in store and the bags already issued.
3. **Tick the box** at the left of each bag going to the knitter.
4. Press **Issue to this Allocation**.

The allotment then shows the number of bags and their weight (in the example, 8 bags,
137.86 kg), and the **Yarn Allocation PDF** lists every bag with its number, challan and lot,
for the knitter to sign.

- A bag cannot be issued on two allotments.
- **Take Back** returns a bag to the store if the wrong one was ticked.
- The **Garment Plan → Yarn Allotted to Knitter** tab totals the bags and kilos issued for the order.

**Yarn balance in bags and kilos.** Each yarn line shows required, received and balance in both bags and
kilos (in the example: 10 bags required, 8.00 received, balance
-2.00). Bags can be fractional, as in your register, so a part-bag shortfall is not
hidden by rounding.

| Already in the module | Added now |
|---|---|
| A Bag Register with standard and actual weight | Bags created from each receipt; challan on each bag; selecting and issuing bags to the knitter; bags on the PDF; balance in bags and kilos |

---

### Requirement 5 — Yarn sent, fabric received, roll-wise, balance per fabric

**Where to look:** **Yarn & Fabric Plan → Challans** tab.

| Figure | In the example |
|---|---|
| Yarn Sent to Knitter | 137.86 kg |
| Fabric Expected | 249.47 kg |
| Fabric Received | 120.00 kg |
| **Balance** | **129.47 kg** |

Under these figures the tab lists every delivery in and out with its challan number, so the totals and
the paperwork are on one screen.

**Roll-wise.** On a validated fabric receipt, press **Register Fabric Rolls**. It creates the rolls for
**that delivery only**, with its challan and lot. Enter each roll's net weight, GSM, width and shade.
The rolls of a receipt cannot be registered twice.

**Several fabrics.** Each fabric has its own Yarn & Fabric Plan, so each has its own received quantity
and balance. On the Garment Plan they appear as one row each:

| Fabric | Yarn & Fabric Plan | Expected | Received | **Balance** |
|---|---|---|---|---|
| Grey Fleece 280 GSM | GFP/2026/0084 | 208.71 kg | 125.22 kg | **83.49 kg** |
| Grey Rib 1x1 | GFP/2026/0085 | 19.57 kg | 6.85 kg | **12.72 kg** |

| Already in the module | Added now |
|---|---|
| Yarn Sent, Fabric Expected, Fabric Received and Balance; one plan per fabric | Rolls registered per delivery; the Challans tab; Actual Fabric on the allotment |

---

### Requirement 6 — Partial deliveries both ways, rolls lot-wise

**Yarn from the spinner in parts.** Receive what arrived and validate. The rest stays open as its own
receipt, with an **empty challan number**, because it will arrive on a different paper.

**Yarn to the knitter in parts.** Send what you have; the rest stays open as its own transfer. The
system now **always keeps a transfer open for the yarn still to be sent**, including after fabric has
started coming back. (Standard Odoo removes that transfer when the first fabric is received.)

**Fabric from the knitter in parts.** Each delivery is its own receipt with its own challan and lot.

In the example order:

| Movement | Done so far | Still open |
|---|---|---|
| Yarn from spinner | 125.00 kg + 75.00 kg, on two challans | 48.40 kg |
| Yarn to knitter | 137.86 kg, on challan 59002 | 123.47 kg |
| Fabric from knitter | 70.00 kg (lot KLM-1315) + 50.00 kg (lot KLM-1316) | 129.47 kg |

**All of them stay on the Garment Plan.** The **Transfers** button lists every part.

**Lot numbers on rolls.** Turn on **Garments → Configuration → Settings → Track Yarn and Fabric by
Lot**. Each receipt then asks for the lot number, and the rolls registered from it carry that lot.

**When you upgrade:** part-deliveries made before this version are put back on their Garment Plan.

| Already in the module | Added now |
|---|---|
| Partial receipts and deliveries; the lot-tracking setting | Own challan per part-delivery; every part stays on the plan; a transfer always open for yarn still to send; rolls carry their delivery's lot |

---

### Also added, from your JOB-24 register

These were not in your six requirements. They come from how your register is kept.

| In your register | In the system |
|---|---|
| Surplus yarn used on another job ("bags use in another order") | **Garments → Yarn → Yarn Used on Another Order** records which order took it, how much, and why. An order cannot give away yarn it still needs |
| Transfer: "Direct Knitting House" | **Yarn Delivery Route** on the Yarn & Fabric Plan: into your store first, or direct from spinner to knitter |
| Reprocess lots, issue and receive | On a **Rejected Goods** record with the decision *Rework*: who reworked it, challan, weight sent, the new lot, weight returned, and the loss |
| Dori issued in bundles | **Bundle Weight** on the product; the dyeing line shows bundles sent and received |
| Wastage % per lot | **Wastage (%)** on each dyeing line. It stays empty until fabric is received, so a lot still at the dyer does not show as 100% |

---

### Two points to confirm with you

1. **A total in your register.** In the JOB-24 yarn summary, 10/S PC shows 600 bags received, but the
   delivery rows for it add up to 700. The system adds up the deliveries, so it will not match that
   summary line. Please check which figure is right.
2. **Printing.** Your Cutting / Print sheet has *Issue Print* and *Receive Print* as a separate
   send-out. The system has an Embroidery / Printing stage for this. We would like to go through your
   sheet with you and confirm it covers what you need before changing anything.

---

## Part 2 — Testing checklist (version 19.0.3.52.0)

| | |
|---|---|
| Module version to check | **19.0.3.52.0** |
| Where | Your test server (the *testing* branch) |
| Takes | about 1 hour |
| Videos | Eight short ones, sent one by one — this PDF supports them |

---

### 0. Before you start

- ☐ **Version.** Apps → search *Garment* → open the module. The version must be **19.0.3.52.0**. If it
      is lower, press **Upgrade** on the module. A push alone does not apply the update.
- ☐ **Hard refresh** the browser once (**Ctrl + Shift + R**), so the new screens load.
- ☐ **Quality checks.** If your receipts have quality checks, press **Quality Checks → Pass** on each
      receipt before **Validate**. They are not part of this test.
- ☐ **Orders S00104 and S00121 (from your videos).** After the update, open their Garment Plans. The
      chatter has a note *"Requirement corrected by the upgrade"* and the fabric and yarn now cover
      **every colour**. Before, only the last colour was counted (my fault, see A6).

---

### A. Your points of 12 and 13 October

#### A1. Buying the remaining yarn after an order update

Use a **new** sales order, so the result is clear.

- ☐ Create and confirm a sales order (for example 2 colours × 3 sizes, 100 pcs each).
- ☐ Open its **Garment Plan** → **Generate Stage Plans**.
- ☐ If a **red bar** says *"No grey fabric is set for: …"*, set the Grey Fabric on those dyed fabric
      products and press **Create New Revision**. The red bar must disappear.
- ☐ Open the **Yarn & Fabric Plan** → tick **Subcontract Knitting** → choose the knitter →
      **Check Stock** → **Submit** → **Approve** → **Create RFQs** → confirm the purchase order.
- ☐ Receive the yarn (Challan No., Validate).
- ☐ Go back to the **sales order**, increase one line (for example 100 → 150), **Save**.
- ☐ A yellow bar and the button **Create New Revision** appear → press it.
- ☐ On the new Garment Plan, a **blue bar** shows *"The revision needs more yarn than was bought"*,
      with the kg per yarn.
- ☐ Press **Buy Extra Yarn**. A **new** purchase order is made for the shortage only.
- ☐ Open the **first** purchase order: its quantities have **not** changed.
- ☐ Yarn & Fabric Plan → **Yarn Lines** → column **Still to Order** is now 0.
- ☐ Press **Buy Extra Yarn** again → the system says there is nothing left to buy.

**Extra fabric from the knitter** (if knitting was already ordered):

- ☐ Yarn & Fabric Plan → **Knit Extra Fabric** → a new knitting order for the **extra fabric only**.
      The first knitting order is unchanged.

**Adding a new colour** works the same way: add the line on the sales order → Create New Revision →
Buy Extra Yarn.

---

#### A2. Challan No. and Date locked after Done

- ☐ Open a receipt that is **Ready** (not done). Type a Challan No., change it, save. → Allowed.
- ☐ **Validate** the receipt.
- ☐ Now try to change **Challan No.** or **Challan Date** → the fields are **grey (read-only)**.
- ☐ Same check on a delivery to the knitter (WH/RES) after Validate.
- ☐ Type a challan number that was **already used for the same vendor** on another receipt → the
      system refuses: *"This challan number is already recorded against this partner."*

---

#### A3. Delivery to Knitter, and Required / Issued / Remaining

**What it is:** the **Yarn Allotment** (GYA/…) is only the record of which yarn and which bags go to
the knitter. **Delivery to Knitter** (WH/RES/…) is the stock transfer that actually takes the yarn out
of the store. Validating that transfer is what issues the yarn.

- ☐ Yarn & Fabric Plan → **Allocate Yarn**. On the new allotment, **Delivery to Knitter** is
      **already filled** with a WH/RES transfer to your knitter.
- ☐ Click the field's list: it shows **only that knitter's transfers**, no WH/IN or other customers'
      WH/OUT.
- ☐ Tab **Yarn** shows four columns per yarn: **Required**, **Already Issued**, **Allocated KG**,
      **Remaining**.
- ☐ Type a smaller **Allocated KG** → **Remaining** shows what is still to send.
- ☐ **Select Bags** → tick the bags → **Issue to this Allocation** → back → **Issue to Knitter**.
- ☐ Open the WH/RES transfer → type the quantity sent → **From Receipt**: choose the yarn receipt →
      the **Challan No. fills itself** with the same number → **Validate**.
- ☐ Make a **second** allotment: **Already Issued** shows the first trip, and **Allocated KG**
      proposes only what is left.
- ☐ In the bag list, the column formerly called *Issued On* is now **Allotment**.

---

#### A4. Yarn dates on the yarn lines and in T&A

- ☐ Yarn & Fabric Plan → type **Yarn Procurement Date**, **Procurement Deadline**, **Fabric
      Production Date** and **Required Completion Date** → **Save**.
- ☐ Tab **Yarn Lines**: **Procurement Date** and **Deadline** show your dates on every line.
- ☐ Garment Plan → tab **Time & Action**: **Yarn Procurement** runs from your procurement date to your
      deadline; **Knitting** runs from fabric production date to completion date.
- ☐ Give **one** yarn line its own deadline, then change the plan's deadline → that line keeps its
      own date; the others follow the plan.
- ☐ Make a revision (A1) → the T&A still shows your dates.

---

#### A5. Partial yarn issue — each issue shows its own value (13 October)

- ☐ Receive **part** of the yarn (e.g. 250 kg of 967 kg) → **Register Yarn Bags**.
- ☐ **Start Knitting** first (so the transfer to the knitter exists), then **Allocate Yarn**.
- ☐ The allotment opens with the whole yarn still to send. **Select Bags** → tick the bags →
      **Issue to this Allocation**.
- ☐ Back on the allotment: **Allocated** is now the weight of the bags you ticked (250 kg), **Expected
      Fabric** is for that yarn only, and **Remaining** shows what is still to send.
- ☐ **Variance** is 0, not a red minus figure, until fabric comes back.
- ☐ Receive the rest → register bags → **Allocate Yarn** again: **Already Issued** shows 250, the new
      allotment proposes the rest and is **not zero**. Tick its bags → its own Allocated and Expected
      Fabric.
- ☐ **Take Back** a bag → its weight comes off the allotment.
- ☐ Your old allotments (GYA/2026/0086 and 0087) are corrected by the update to 250 kg and 717.58 kg.

#### A6. Create New Revision counts every colour (13 October)

This was a bug on my side: a dyed fabric that is **one product for all colours** was counted for the last
colour of the order only. That is why 14,200 → 29,200 pcs did not change the fabric.

- ☐ Open **S00121** → Garment Plan. After the update the fabric requirement is no longer 923.91 kg; it
      covers all four colours.
- ☐ Change a quantity of a colour that is **not** the last one (e.g. Black) → **Save** → **Create New
      Revision** → the fabric and yarn requirement change, and the chatter lists old → new.
- ☐ The blue bar shows the yarn still to buy → **Buy Extra Yarn** → one purchase order for the shortage.
- ☐ The three steps of the button: **change the order → Create New Revision → Buy Extra Yarn**.

---

### B. The six requirements

Use one order for all six (subcontracted knitting, two yarns if possible).

#### B1. Revision recalculates yarn and fabric — increase, decrease, add, remove

- ☐ **Increase** a line on the sales order → Save → **Create New Revision** → the plan's chatter shows
      *Order changed* and *Requirement recalculated* (pcs, fabric kg, yarn kg and bags, old → new).
- ☐ **Decrease** a line → revision → the yarn requirement goes down; nothing new is bought; the old
      purchase order is not cancelled.
- ☐ **Add** a colour → revision → a new dyeing line for it and more yarn (Buy Extra Yarn, see A1).
- ☐ **Remove** a colour (quantity 0) → revision → its dyeing line is gone.
- ☐ After two revisions, the latest plan's chatter shows **both** notes, not only the last one.
- ☐ The **Create New Revision** button shows on the sales order only when the order has a plan and was
      changed.

#### B2. Actual Fabric fills itself from the knitter's receipt

- ☐ Receive fabric from the knitter (part or all) → Garment Plan → **Yarn Allotted to Knitter** →
      **Actual Fabric** is filled without typing.
- ☐ With two allotments, the fabric is shared between them by the yarn each carried.

#### B3. Challan number everywhere

- ☐ **Yarn receipt** from the spinner: type the Challan No. and Challan Date.
- ☐ **Delivery to the knitter**: choose **From Receipt** → the **same** challan number fills itself
      (one number follows the yarn; no new number).
- ☐ **Yarn allotment** (GYA): shows the challan of its bags.
- ☐ **Garments → Planning → Challan Register**: every receipt and delivery with its challan.
- ☐ **PDFs**: the allotment PDF shows the challan and the bags issued.

#### B4. Bags for what actually arrived, and bags issued to the knitter

- ☐ Receive **part** of the yarn → Validate → **Create Backorder** → **Register Yarn Bags** → bags
      only for what came, each with that challan.
- ☐ Second delivery → its own challan → bag numbers **continue** (e.g. 005).
- ☐ The last bag of a delivery can be a **part bag** (e.g. 23.55 kg).
- ☐ Allotment → **Select Bags** → tick → **Issue to this Allocation** → the allotment shows the **bag
      count and kg**. **Take Back** returns a wrongly ticked bag to the store.
- ☐ A bag already issued cannot go on a second allotment.
- ☐ Yarn & Fabric Plan → **Yarn Lines**: **Bags Received** and **Bags Balance**.

#### B5. Yarn sent vs fabric received, roll-wise, balance per fabric

- ☐ Yarn & Fabric Plan → tab **Challans**: **Yarn Sent to Knitter**, **Fabric Expected**, **Fabric
      Received**, **Balance**, and every delivery in and out with its challan.
- ☐ Fabric receipt → **Register Fabric Rolls** → rolls only for what came; record GSM, width,
      shrinkage, shade; pass or hold each roll.
- ☐ An order with **two fabrics** (e.g. hoodie: fleece + rib): each has its own Yarn & Fabric Plan and
      its own balance.

#### B6. Partial deliveries both ways, rolls lot-wise with lot number

- ☐ Yarn **in** in parts: each part its own challan; the open remainder starts with a **blank** challan.
- ☐ Yarn **to the knitter** in parts: a transfer stays open for the yarn still to send, even after
      fabric starts coming back.
- ☐ Fabric **back** in parts: type the **Lot No.** once on the receipt (below Challan Date) → every roll
      carries that lot → **Garments → Knitting → Fabric Roll Register** shows lot and challan.
- ☐ On the fabric receipt, click the number under **Quantity** and type what came (e.g. 100 of 249).
      It is typed on the line, like a yarn receipt. (Before, it was locked and had to be entered in the
      **Details** window.)
- ☐ A delivery with **several lots**: open **Details** on the line and add one row per lot with its
      quantity, leaving Lot No. on the receipt empty. Rolls are registered per lot.
- ☐ All parts stay on the Garment Plan's **Transfers**. After a part receipt, go back to the Transfers
      list: the remaining delivery (the backorder) is there without reopening the list.
- ☐ A receipt validated without a challan: open it, type the Challan No. once, save. It then locks.
- ☐ After the last fabric delivery, **Balance** is 0.

---

### C. Demo data (optional)

**Garments → Configuration → Load Demo Data** has two new options, both on by default:

- **Deliveries in Parts** — demo orders run exactly the flow above (two challans each way, bags and
  rolls per delivery, lots).
- **Order Revision** — one knitted order is increased, and only the extra yarn and fabric are bought,
  sent and received.

- ☐ Load demo data on the test server only (tick *This is a test or training database*), then open
      **Garments → Planning → Order Status** and look at the knitted orders.

---

### Also fixed in this version (no action needed)

- Yarn bought for one order and still in the store is **no longer counted as free stock** for another
  order's Check Stock.
- The **Transfers** and **Purchases** lists of a Garment Plan always show every record of the plan,
  including a backorder created after the list was opened.
- The **Quantity** of a lot-tracked fabric receipt from the knitter can be typed on the line.
- A colour cut to 0 pcs on a revision drops its dyeing line.
- When the server is updated, allotments and rolls made before a revision are moved to the current
  revision automatically.

---

### When you send feedback

Please write the **section and step** (for example *"A3 — second allotment"* or *"B4 — Take Back"*)
with a screenshot. If
something is missing from this list, or still not clear after the videos, tell me and I will add it.
