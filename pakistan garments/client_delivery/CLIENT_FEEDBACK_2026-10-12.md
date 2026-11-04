# Your points of 12 October — answers and changes

Thank you for the videos and screenshots. They show the problems clearly. Below, each point says
**what you saw**, **why it happened**, **what is changed**, and **how to do it now**, with an example.

| | |
|---|---|
| Module version with these changes | **19.0.3.46.0** |
| Your test server today | 19.0.3.44.0. The changes reach it when it is updated |
| Automatic tests | 201 tests pass |

---

## Your videos, screenshots and voice notes

So we both talk about the same file, each one has a number. Exact copies are listed once.

| No. | What you sent (12 October) | What it shows | Point |
|---|---|---|---|
| 01 | Video 10:52 PM (1 min 24 s) | Yarn Allocation → *Delivery to Knitter*: "what is this field?" | 3 |
| 02 | Video 10:52 PM (58 s), also sent at 11:20 PM | Receipt is Done, but the Challan No. can still be changed | 2 |
| 03 | Video 10:53 PM (4 min 52 s), also sent at 11:18 PM | Full flow. Dates do not reach the yarn lines. After the order went from 400 to 900 pcs and a new revision was created, the yarn did not increase | 1 and 4 |
| 04 | Video 11:24 PM (1 min 3 s) | T&A dates do not follow the dates typed on the plan | 4 |
| 05 | Screenshot 10:53 PM | Yarn lines: Procurement Date and Deadline are empty | 4 |
| 06 | Screenshot 10:53 PM | Receipt WH/IN/00184: "Once Receipt/Delivery confirmed, Challan # and Date read only" | 2 |
| 07 | Screenshot 11:22 PM (sent twice) | GYA/2026/0067: "Delivery to Knitter — need explanation" | 3 |
| 08 | Voice 10:54 PM | Thanks | — |
| 09 | Voice 10:56 PM (sent twice) | "I don't understand this point you wrote" | see the end |
| 10 | Voice 10:57 PM | The Warehouse In/Out list that appears when issuing yarn to the knitter | 3 |

---

## Point 1 — Order update and buying the remaining yarn

**What you saw (video 03, 3:00 to 4:50).** Order S00104 went from 400 to 900 pcs. You pressed
**Create New Revision**. The fabric stayed at **27.17 kg** and the yarn at **28.45 kg**. Pressing
*Recalculate from Yarn Composition* changed nothing either.

**Why — two separate reasons.**

1. **On your order, the yarn plan most likely covers only one colour.** (We worked this out from the
   video; we cannot see your database.) 27.17 kg is the grey fabric for exactly
   **100 pcs of size XL**. Your order had four lines: Black S, White S, Navy XL, Red XL. Only one Yarn & Fabric Plan appears. That is the **Red XL** line, and the revision did not change it
   (100 → 100). The colours you increased (Black, White, Navy) have **no Yarn & Fabric Plan at
   all**, so there was nothing to recalculate.
   The usual cause is that the dyed fabric of those colours has **no Grey Fabric** set on its
   product. The system skipped them without telling you. **It now tells you:** a red bar on the
   Garment Plan lists every colour whose fabric has no grey fabric.
   Your T&A shows the full figure (Yarn Procurement **224.68 kg** for 900 pcs), because T&A counts
   every colour. That is why the two screens disagreed.
2. **There was no button to buy only the shortage.** Your server's version did not have one.

**What is changed.**

- **Garment Plan:** after a revision, a blue bar appears: *"The revision needs more yarn than was
  bought"*. It lists each yarn and its shortage, and a **Buy Extra Yarn** button appears at the top.
  The button makes **one new purchase order for the difference only**. Purchase orders already
  placed are not changed.
- **Yarn & Fabric Plan → Yarn Lines:** a new column, **Still to Order** (red while above 0).
- **Yarn & Fabric Plan:** a **Knit Extra Fabric** button sends the knitter an order for the
  **extra fabric only**.
- Adding a new product or colour to the order works the same way: Create New Revision, then Buy
  Extra Yarn.

**Example (checked on our test system):**

| | Before revision | After revision (600 → 700 pcs) |
|---|---|---|
| Cotton required | 244.31 kg | 289.24 kg |
| Cotton already bought (P00106) | 248.18 kg | **248.18 kg — not changed** |
| **Still to Order** | 0 | **41.09 kg** → new purchase order P00108 |
| Spandex still to order | 0 | **2.16 kg** (same P00108) |
| Grey fabric ordered from knitter | 249.47 kg (P00107) | **249.47 kg — not changed** |
| **Knit Extra Fabric** | — | **41.31 kg** → new knitting order P00109 |

**How to do it now.**

1. Sales order → change the quantity or add a line → **Save**.
2. Press **Create New Revision** (yellow bar on the order).
3. Open the Garment Plan. If a **red bar** names colours with no grey fabric, set the **Grey Fabric**
   on those dyed fabric products, then press Create New Revision again.
4. Press **Buy Extra Yarn**. Confirm the new purchase order.
5. On the Yarn & Fabric Plan, press **Knit Extra Fabric** if the knitter must make more.

**Please check one thing for us:** on your test server, open the dyed fabric product of Black,
White and Navy for T-Shirt TS-202 FZ-4, and look at the **Grey Fabric** field. If it is empty,
that confirms reason 1.

---

## Point 2 — Challan No. and Date locked after Done

**What you saw (video 02, screenshot 06).** Receipt WH/IN/00204 was Done. Its Challan No. could
still be changed from 12345 to 1234509897.

**What is changed.** When a Receipt, Delivery or Internal Transfer is **Done**, these fields become
read-only: **Challan No.**, **Challan Date** and **From Receipt**. If somebody tries to change them
anyway (for example by import), the system refuses with *"… is done: its Challan No. and Challan
Date can no longer be changed."*

**How to correct a wrong number:** fix it **before** pressing Validate. After Validate, the number
is fixed, because the register, the bags and the onward transfers to the knitter are all traced by
it.

---

## Point 3 — "Delivery to Knitter" and the Warehouse In/Out list

**What you saw (video 01, screenshot 07, voice 10).** On the yarn allotment (GYA), the field
**Delivery to Knitter** opened a list of every transfer in the company: WH/OUT/00001, WH/IN/00002 …
It was not clear what it is for.

**What it is.** There are two different things:

| | What it is | What it does |
|---|---|---|
| **Yarn Allotment** (GYA/…) | Our **record** of which yarn and which bags go to the knitter, and how much fabric should come back | Counts bags, kilos, expected fabric, wastage. It **does not move stock** |
| **Delivery to Knitter** (WH/RES/…) | The **stock transfer** that physically takes the yarn out of our store to the knitter | **Validating it moves the stock.** Its challan is the gate-pass number |

The allotment's **Delivery to Knitter** field links the two, so the allotment knows which gate pass
carried its bags.

**What is changed.**

- **It fills itself.** A new allotment takes the open transfer to that knitter for this order
  (WH/RES/…). You no longer have to pick it.
- **The list is short.** It shows only transfers to **this knitter**, not receipts, and not other
  customers' deliveries. The WH/IN and WH/OUT entries you saw are gone.
- **Before issuing you now see, for each yarn (example figures):**

| Column | Meaning | Example |
|---|---|---|
| **Required** | Yarn the order needs for this fabric | Cotton 244.31 kg |
| **Already Issued** | Sent on earlier allotments of this plan | 125.00 kg (GYA/…0023) |
| **Allocated KG** | Going on this allotment | 119.31 kg |
| **Remaining** | Still to send after this one (red if negative) | 0.00 kg |

- A second allotment **proposes only what is still to go** (Required − Already Issued), not the
  full requirement again.
- **"Issued On" in the bag list is renamed "Allotment".** It always showed the allotment number
  (GYA/…), not a date, so the old name was misleading.

**The other fields on the allotment:**

| Field | Meaning |
|---|---|
| Yarn & Fabric Plan | The fabric this yarn is for (GFP/…) |
| Garment Plan | The order (GP/…) |
| Knitter | The knitting vendor receiving the yarn |
| Issued On | The date the yarn leaves for the knitter |
| Challan No. | Filled from the bags issued (the challan they arrived on) |
| Allocated / Expected Fabric / Actual Fabric / Variance | Yarn sent, fabric that should come back after allowed wastage, fabric that did come back (filled from the knitter's receipt), and the difference |

**How to issue yarn to the knitter, in order:**

1. Yarn & Fabric Plan → **Allocate Yarn**. The allotment opens with **Delivery to Knitter**
   already filled. Check **Remaining**.
2. **Select Bags** → tick the bags going on the truck → **Issue to this Allocation**.
3. Back on the allotment → **Issue to Knitter**.
4. Open the **Delivery to Knitter** transfer → **From Receipt**: pick the yarn receipt (the challan
   number fills itself) → **Validate**. This is the step that moves the yarn.

---

## Point 4 — Yarn dates on the yarn lines and in T&A

**What you saw (video 03 at 0:20, screenshot 05, video 04).** You typed the dates on the Yarn &
Fabric Plan:

| Date | You typed |
|---|---|
| Yarn Procurement Date | 13 Oct |
| Procurement Deadline | 14 Oct |
| Fabric Production Date | 15 Oct |
| Required Completion Date | 20 Oct |

The yarn lines' **Procurement Date** and **Deadline** stayed empty. T&A kept its own dates: Yarn
Procurement 12–20 Oct, Knitting 21–29 Oct.

**Why.** The yarn lines took the plan's dates only once, when they were created, and you typed the
dates afterwards. T&A was never linked to these dates.

**What is changed.**

| You change on the Yarn & Fabric Plan | It updates |
|---|---|
| Yarn Procurement Date | **Procurement Date** on every yarn line |
| Procurement Deadline | **Deadline** on every yarn line (a purchase order made after this uses it as its expected arrival; one already made is not changed) |
| Yarn dates (earliest date, latest deadline) | T&A **Yarn Procurement** → Will Start / Will End |
| Fabric Production Date and Required Completion Date | T&A **Knitting** → Will Start / Will End |

A yarn line you gave **its own date** (different from the plan) keeps it, so a yarn that arrives
later than the others is not overwritten.

**Example:** type Yarn Procurement Date **13 Oct**, Deadline **14 Oct**, Fabric Production **15 Oct**,
Completion **20 Oct**, then Save. All yarn lines show 13 Oct / 14 Oct. T&A shows Yarn Procurement
13–14 Oct and Knitting 15–20 Oct.

---

## About voice note 09 — "I don't understand this point"

The note does not say which point. **Please send a screenshot of the line you mean.** We will
answer it the same day.

---

## Summary

| Point | Status in 19.0.3.46.0 |
|---|---|
| 1. Revision → buy only the remaining yarn | **Done.** Buy Extra Yarn on the Garment Plan, Still to Order column, Knit Extra Fabric. Plus a warning when a colour has no grey fabric (the cause on your order) |
| 2. Challan No. and Date read-only after Done | **Done** |
| 3. Delivery to Knitter explained; Required / Issued / Remaining | **Done.** Field fills itself, short list, four new columns, clearer names |
| 4. Yarn dates on yarn lines and in T&A | **Done.** Yarn lines, T&A Yarn Procurement and Knitting follow the plan dates |

Once your test server is updated, please run video 03 again with a new order. If the red "no grey
fabric" bar appears, set the grey fabric first.
