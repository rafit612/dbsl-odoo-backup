# Garment Planning — your six updating requirements

**Module version 19.0.3.44.0**

This note answers the six updating requirements you sent on 8 October, in your numbering. For each one
it says what the system does now, where to find it, and how to use it. Each section also says plainly
which part was **already in the module** and which part was **added now**.

The examples use one order all the way through: **600 polo shirts**, one fabric, yarn bought from one
spinner and knitted by one outside knitter. The numbers are from a real run of the system.

## Summary

| # | Your requirement | Status | Where to look |
|---|---|---|---|
| 1 | A revision must recalculate yarn and fabric | **Done** | Sales Order → *Create New Revision* |
| 2 | Actual Fabric must fill itself when fabric is received | **Done** | Garment Plan → *Yarn Allotted to Knitter* |
| 3 | Challan number on receipts, knitter deliveries, allotment, reports | **Done** | Every transfer → *Challan No.* |
| 4 | Bags for the quantity actually received; bags issued to the knitter | **Done** | Receipt → *Register Yarn Bags* |
| 5 | Yarn sent vs fabric received, roll-wise, balance per fabric | **Done** | Yarn & Fabric Plan → *Challans* |
| 6 | Partial deliveries both ways; rolls lot-wise | **Done** | Garment Plan → *Transfers* |

---

## Requirement 1 — A revision recalculates the yarn and fabric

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
| Starting order | {{b0.pcs}} | {{b0.fabric}} kg | {{b0.cotton}} kg / {{b0.bags}} bags |
| A size is **increased** | {{b1.pcs}} | {{b1.fabric}} kg | {{b1.cotton}} kg / {{b1.bags}} bags |
| A size is **decreased** | {{b2.pcs}} | {{b2.fabric}} kg | {{b2.cotton}} kg / {{b2.bags}} bags |
| A colour is **added** | {{b3.pcs}} | {{b3.fabric}} kg | {{b3.cotton}} kg / {{b3.bags}} bags |
| That colour is **removed** | {{b4.pcs}} | {{b4.fabric}} kg | {{b4.cotton}} kg / {{b4.bags}} bags |

- **Purchase orders already sent to suppliers are never changed.** Only the requirement changes. Press
  *Check Stock* and it shows what is still to buy.
- **The chatter records what each revision changed**: the order lines, the total, the fabric, and each
  yarn with its bags. A later revision keeps the notes of the earlier ones, and the sales order's
  chatter holds the full history.
- The Garment Plan's **Yarn & Grey Fabric** tab now lists each yarn (kilos and bags) under the fabric,
  so you can read cotton and spandex on the plan itself.

**Good to know**

- A colour or size reduced to zero stays on the plan at zero. It adds nothing to the requirement, and
  the record shows it was dropped.
- *Generate Stage Plans* on a revision now updates the existing plans. It no longer creates a second
  yarn & fabric plan.
- *Recalculate from Yarn Composition* now also updates yarn lines that are already on a purchase order.
- **This replaces point 8 of the earlier answer document**, which told you to press *Generate Stage
  Plans* after a revision. That advice was wrong.

| Already in the module | Added now |
|---|---|
| *Create New Revision* moved the purchase orders and plans to the new revision | The recalculation; the banner and button on the sales order; the chatter history; the yarn list on the plan |

---

## Requirement 2 — Actual Fabric fills itself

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
| **Yarn & Grey Fabric** — one row per fabric | Fabric Requirement {{fp_need}} kg | Fabric Received **{{fp_received}} kg** | Balance **{{fp_balance}} kg** still to come |
| **Yarn Allotted to Knitter** — one row per allotment | Expected Fabric {{al_expected}} kg | Actual Fabric **{{al_actual}} kg** | Variance {{al_variance}} kg |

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

## Requirement 3 — Challan number

**You asked for** a challan / reference number on receipts from the yarn vendor, on deliveries to the
knitter, on the yarn allotted to the knitter, and in the reports.

**The rule: one challan number follows the goods.** Yarn that arrives on challan {{y1_ch}} goes on to
the knitter on challan {{y1_ch}}. No new number is created, so the number can be used to trace the yarn.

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

## Requirement 4 — Bags received, and bags issued to the knitter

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
| First | {{y1_ch}} | {{y1_cot}} kg | 001 to 005 |
| Second | {{y2_ch}} | {{y2_cot}} kg | {{y2_first_bag}} to {{live_last_bag}} |

Bag numbers continue from one delivery to the next. They do not restart for each challan, so a bag
number always means one physical bag. The bags of a receipt cannot be registered twice.

**Issuing to the knitter**

1. Open the allotment (**Garment Plan → Yarn Allotted to Knitter** → the row).
2. Press **Select Bags**. The list shows the bags in store and the bags already issued.
3. **Tick the box** at the left of each bag going to the knitter.
4. Press **Issue to this Allocation**.

The allotment then shows the number of bags and their weight (in the example, {{al_bags}} bags,
{{al_bags_kg}} kg), and the **Yarn Allocation PDF** lists every bag with its number, challan and lot,
for the knitter to sign.

- A bag cannot be issued on two allotments.
- **Take Back** returns a bag to the store if the wrong one was ticked.
- The **Garment Plan → Yarn Allotted to Knitter** tab totals the bags and kilos issued for the order.

**Yarn balance in bags and kilos.** Each yarn line shows required, received and balance in both bags and
kilos (in the example: {{cot_bags}} bags required, {{live_cot_rec_bags}} received, balance
{{live_cot_bal_bags}}). Bags can be fractional, as in your register, so a part-bag shortfall is not
hidden by rounding.

| Already in the module | Added now |
|---|---|
| A Bag Register with standard and actual weight | Bags created from each receipt; challan on each bag; selecting and issuing bags to the knitter; bags on the PDF; balance in bags and kilos |

---

## Requirement 5 — Yarn sent, fabric received, roll-wise, balance per fabric

**Where to look:** **Yarn & Fabric Plan → Challans** tab.

| Figure | In the example |
|---|---|
| Yarn Sent to Knitter | {{fp_sent}} kg |
| Fabric Expected | {{fp_expected}} kg |
| Fabric Received | {{fp_received}} kg |
| **Balance** | **{{fp_balance}} kg** |

Under these figures the tab lists every delivery in and out with its challan number, so the totals and
the paperwork are on one screen.

**Roll-wise.** On a validated fabric receipt, press **Register Fabric Rolls**. It creates the rolls for
**that delivery only**, with its challan and lot. Enter each roll's net weight, GSM, width and shade.
The rolls of a receipt cannot be registered twice.

**Several fabrics.** Each fabric has its own Yarn & Fabric Plan, so each has its own received quantity
and balance. On the Garment Plan they appear as one row each:

{{multi_table}}

| Already in the module | Added now |
|---|---|
| Yarn Sent, Fabric Expected, Fabric Received and Balance; one plan per fabric | Rolls registered per delivery; the Challans tab; Actual Fabric on the allotment |

---

## Requirement 6 — Partial deliveries both ways, rolls lot-wise

**Yarn from the spinner in parts.** Receive what arrived and validate. The rest stays open as its own
receipt, with an **empty challan number**, because it will arrive on a different paper.

**Yarn to the knitter in parts.** Send what you have; the rest stays open as its own transfer. The
system now **always keeps a transfer open for the yarn still to be sent**, including after fabric has
started coming back. (Standard Odoo removes that transfer when the first fabric is received.)

**Fabric from the knitter in parts.** Each delivery is its own receipt with its own challan and lot.

In the example order:

| Movement | Done so far | Still open |
|---|---|---|
| Yarn from spinner | {{y1_cot}} kg + {{y2_cot}} kg, on two challans | {{y3_cot}} kg |
| Yarn to knitter | {{out_kg}} kg, on challan {{out_ch}} | {{out_rest_kg}} kg |
| Fabric from knitter | {{f1_kg}} kg (lot {{f1_lot}}) + {{f2_kg}} kg (lot {{f2_lot}}) | {{f3_kg}} kg |

**All of them stay on the Garment Plan.** The **Transfers** button lists every part.

**Lot numbers on rolls.** Turn on **Garments → Configuration → Settings → Track Yarn and Fabric by
Lot**. Each receipt then asks for the lot number, and the rolls registered from it carry that lot.

**When you upgrade:** part-deliveries made before this version are put back on their Garment Plan.

| Already in the module | Added now |
|---|---|
| Partial receipts and deliveries; the lot-tracking setting | Own challan per part-delivery; every part stays on the plan; a transfer always open for yarn still to send; rolls carry their delivery's lot |

---

## Also added, from your JOB-24 register

These were not in your six requirements. They come from how your register is kept.

| In your register | In the system |
|---|---|
| Surplus yarn used on another job ("bags use in another order") | **Garments → Yarn → Yarn Used on Another Order** records which order took it, how much, and why. An order cannot give away yarn it still needs |
| Transfer: "Direct Knitting House" | **Yarn Delivery Route** on the Yarn & Fabric Plan: into your store first, or direct from spinner to knitter |
| Reprocess lots, issue and receive | On a **Rejected Goods** record with the decision *Rework*: who reworked it, challan, weight sent, the new lot, weight returned, and the loss |
| Dori issued in bundles | **Bundle Weight** on the product; the dyeing line shows bundles sent and received |
| Wastage % per lot | **Wastage (%)** on each dyeing line. It stays empty until fabric is received, so a lot still at the dyer does not show as 100% |

---

## Two points to confirm with you

1. **A total in your register.** In the JOB-24 yarn summary, 10/S PC shows 600 bags received, but the
   delivery rows for it add up to 700. The system adds up the deliveries, so it will not match that
   summary line. Please check which figure is right.
2. **Printing.** Your Cutting / Print sheet has *Issue Print* and *Receive Print* as a separate
   send-out. The system has an Embroidery / Printing stage for this. We would like to go through your
   sheet with you and confirm it covers what you need before changing anything.

---

## Quality of this update

The update is covered by 195 automated checks, including browser checks of the bag-selection screen.
They pass both when upgrading an existing database and on a new installation.
