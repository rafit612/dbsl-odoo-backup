# Testing checklist for Farhan bhai

Farhan bhai, I am sending the videos one by one, eight short videos in sequence, each with a screenshot,
the same way you send them to me. This PDF supports them: a step-by-step list to check, on your test
server, the points you sent on 12 and 13 October and the six requirements. Tick each box as you go. If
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

| | |
|---|---|
| Module version to check | **19.0.3.52.0** |
| Where | Your test server (the *testing* branch) |
| Takes | about 1 hour |
| Videos | Eight short ones, sent one by one — this PDF supports them |

---

## 0. Before you start

- ☐ **Version.** Apps → search *Garment* → open the module. The version must be **19.0.3.52.0**. If it
      is lower, press **Upgrade** on the module. A push alone does not apply the update.
- ☐ **Hard refresh** the browser once (**Ctrl + Shift + R**), so the new screens load.
- ☐ **Quality checks.** If your receipts have quality checks, press **Quality Checks → Pass** on each
      receipt before **Validate**. They are not part of this test.
- ☐ **Orders S00104 and S00121 (from your videos).** After the update, open their Garment Plans. The
      chatter has a note *"Requirement corrected by the upgrade"* and the fabric and yarn now cover
      **every colour**. Before, only the last colour was counted (my fault, see A6).

---

## A. Your points of 12 and 13 October

### A1. Buying the remaining yarn after an order update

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

### A2. Challan No. and Date locked after Done

- ☐ Open a receipt that is **Ready** (not done). Type a Challan No., change it, save. → Allowed.
- ☐ **Validate** the receipt.
- ☐ Now try to change **Challan No.** or **Challan Date** → the fields are **grey (read-only)**.
- ☐ Same check on a delivery to the knitter (WH/RES) after Validate.
- ☐ Type a challan number that was **already used for the same vendor** on another receipt → the
      system refuses: *"This challan number is already recorded against this partner."*

---

### A3. Delivery to Knitter, and Required / Issued / Remaining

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

### A4. Yarn dates on the yarn lines and in T&A

- ☐ Yarn & Fabric Plan → type **Yarn Procurement Date**, **Procurement Deadline**, **Fabric
      Production Date** and **Required Completion Date** → **Save**.
- ☐ Tab **Yarn Lines**: **Procurement Date** and **Deadline** show your dates on every line.
- ☐ Garment Plan → tab **Time & Action**: **Yarn Procurement** runs from your procurement date to your
      deadline; **Knitting** runs from fabric production date to completion date.
- ☐ Give **one** yarn line its own deadline, then change the plan's deadline → that line keeps its
      own date; the others follow the plan.
- ☐ Make a revision (A1) → the T&A still shows your dates.

---

### A5. Partial yarn issue — each issue shows its own value (13 October)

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

### A6. Create New Revision counts every colour (13 October)

This was a bug on my side: a dyed fabric that is **one product for all colours** was counted for the last
colour of the order only. That is why 14,200 → 29,200 pcs did not change the fabric.

- ☐ Open **S00121** → Garment Plan. After the update the fabric requirement is no longer 923.91 kg; it
      covers all four colours.
- ☐ Change a quantity of a colour that is **not** the last one (e.g. Black) → **Save** → **Create New
      Revision** → the fabric and yarn requirement change, and the chatter lists old → new.
- ☐ The blue bar shows the yarn still to buy → **Buy Extra Yarn** → one purchase order for the shortage.
- ☐ The three steps of the button: **change the order → Create New Revision → Buy Extra Yarn**.

---

## B. The six requirements

Use one order for all six (subcontracted knitting, two yarns if possible).

### B1. Revision recalculates yarn and fabric — increase, decrease, add, remove

- ☐ **Increase** a line on the sales order → Save → **Create New Revision** → the plan's chatter shows
      *Order changed* and *Requirement recalculated* (pcs, fabric kg, yarn kg and bags, old → new).
- ☐ **Decrease** a line → revision → the yarn requirement goes down; nothing new is bought; the old
      purchase order is not cancelled.
- ☐ **Add** a colour → revision → a new dyeing line for it and more yarn (Buy Extra Yarn, see A1).
- ☐ **Remove** a colour (quantity 0) → revision → its dyeing line is gone.
- ☐ After two revisions, the latest plan's chatter shows **both** notes, not only the last one.
- ☐ The **Create New Revision** button shows on the sales order only when the order has a plan and was
      changed.

### B2. Actual Fabric fills itself from the knitter's receipt

- ☐ Receive fabric from the knitter (part or all) → Garment Plan → **Yarn Allotted to Knitter** →
      **Actual Fabric** is filled without typing.
- ☐ With two allotments, the fabric is shared between them by the yarn each carried.

### B3. Challan number everywhere

- ☐ **Yarn receipt** from the spinner: type the Challan No. and Challan Date.
- ☐ **Delivery to the knitter**: choose **From Receipt** → the **same** challan number fills itself
      (one number follows the yarn; no new number).
- ☐ **Yarn allotment** (GYA): shows the challan of its bags.
- ☐ **Garments → Planning → Challan Register**: every receipt and delivery with its challan.
- ☐ **PDFs**: the allotment PDF shows the challan and the bags issued.

### B4. Bags for what actually arrived, and bags issued to the knitter

- ☐ Receive **part** of the yarn → Validate → **Create Backorder** → **Register Yarn Bags** → bags
      only for what came, each with that challan.
- ☐ Second delivery → its own challan → bag numbers **continue** (e.g. 005).
- ☐ The last bag of a delivery can be a **part bag** (e.g. 23.55 kg).
- ☐ Allotment → **Select Bags** → tick → **Issue to this Allocation** → the allotment shows the **bag
      count and kg**. **Take Back** returns a wrongly ticked bag to the store.
- ☐ A bag already issued cannot go on a second allotment.
- ☐ Yarn & Fabric Plan → **Yarn Lines**: **Bags Received** and **Bags Balance**.

### B5. Yarn sent vs fabric received, roll-wise, balance per fabric

- ☐ Yarn & Fabric Plan → tab **Challans**: **Yarn Sent to Knitter**, **Fabric Expected**, **Fabric
      Received**, **Balance**, and every delivery in and out with its challan.
- ☐ Fabric receipt → **Register Fabric Rolls** → rolls only for what came; record GSM, width,
      shrinkage, shade; pass or hold each roll.
- ☐ An order with **two fabrics** (e.g. hoodie: fleece + rib): each has its own Yarn & Fabric Plan and
      its own balance.

### B6. Partial deliveries both ways, rolls lot-wise with lot number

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

## C. Demo data (optional)

**Garments → Configuration → Load Demo Data** has two new options, both on by default:

- **Deliveries in Parts** — demo orders run exactly the flow above (two challans each way, bags and
  rolls per delivery, lots).
- **Order Revision** — one knitted order is increased, and only the extra yarn and fabric are bought,
  sent and received.

- ☐ Load demo data on the test server only (tick *This is a test or training database*), then open
      **Garments → Planning → Order Status** and look at the knitted orders.

---

## Also fixed in this version (no action needed)

- Yarn bought for one order and still in the store is **no longer counted as free stock** for another
  order's Check Stock.
- The **Transfers** and **Purchases** lists of a Garment Plan always show every record of the plan,
  including a backorder created after the list was opened.
- The **Quantity** of a lot-tracked fabric receipt from the knitter can be typed on the line.
- A colour cut to 0 pcs on a revision drops its dyeing line.
- When the server is updated, allotments and rolls made before a revision are moved to the current
  revision automatically.

---

## When you send feedback

Please write the **section and step** (for example *"A3 — second allotment"* or *"B4 — Take Back"*)
with a screenshot. If
something is missing from this list, or still not clear after the videos, tell me and I will add it.
